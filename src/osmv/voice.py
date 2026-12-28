"""セリフごとの音声を Irodori-TTS-Server で作り、加工する。"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
import wave
from pathlib import Path

import httpx
import imageio_ffmpeg

from .common import (SHARED, TTS_URL, Script, apply_dict, latest_stage, load_dict,
                     load_yaml, new_stage)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
RATE = 48000

# ゆっくりっぽさの加工(声の高さを上げ、少し機械っぽくする)。名前は characters.yaml の voice.effect。
EFFECTS = {
    "none": "",
    # 高さを約1.5半音上げる(長さは変えない)+ 少しだけ平坦にする
    "yukkuri": "asetrate={r}*1.09,aresample={r},atempo=1/1.09,"
               "acompressor=threshold=0.1:ratio=3:attack=5:release=60,"
               "equalizer=f=3000:t=q:w=1:g=3",
}


def ffmpeg(*args: str) -> None:
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def registered_voices() -> dict[str, str]:
    """登録済みの声と、そのお手本ファイルの版(大きさ・登録日時)。お手本を差し替えたら音声を作り直すため。"""
    r = httpx.get(f"{TTS_URL}/v1/audio/voices", timeout=30)
    r.raise_for_status()
    data = r.json()
    items = data.get("data", data) if isinstance(data, dict) else data
    out = {}
    for v in items:
        vid = isinstance(v, dict) and (v.get("id") or v.get("voice_id"))
        if not vid or vid == "none":
            continue
        m = httpx.get(f"{TTS_URL}/v1/audio/voices/{vid}", timeout=30)
        out[vid] = f"{m.json().get('bytes')}:{m.json().get('created_at')}" if m.status_code == 200 else ""
    return out


def build_request(line, chars: dict, face_tone: dict, entries, voices: dict[str, str]) -> dict:
    c = chars[line.who]["voice"]
    text = line.opts.get("read") or apply_dict(line.text, entries)
    tone = line.opts.get("tone") or face_tone.get(line.opts.get("face", "normal"), "")
    base_cap = c.get("caption", "")
    if "未定" in base_cap:
        base_cap = ""
    caption = "".join(s for s in (base_cap, (f"{tone}話す。" if tone else "")) if s)
    vid = c.get("voice_id") if c.get("voice_id") in voices else "none"
    irodori = {"seed": int(c.get("seed", 1234))}
    if caption:
        irodori["caption"] = caption
    return {"model": "irodori-tts", "input": text, "voice": vid, "response_format": "wav",
            "speed": float(c.get("speed", 1.0)), "irodori": irodori}


def req_hash(req: dict, effect: str) -> str:
    s = json.dumps([req, effect], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(s.encode()).hexdigest()[:10]


def find_cached(ep: Path, name: str) -> Path | None:
    for d in sorted(ep.glob("*_voice"), reverse=True):
        p = d / name
        if p.exists():
            return p
    return None


def process(raw: Path, out: Path, effect: str) -> None:
    """48kHz ステレオにし、前後の無音を詰め、加工する。"""
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse")
    fx = EFFECTS.get(effect, "").format(r=RATE)
    chain = ",".join(s for s in (trim, fx, f"aresample={RATE}") if s)
    ffmpeg("-i", str(raw), "-af", chain, "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(out))


def run(ep: Path, script: Script, force: bool = False) -> Path:
    cfg = load_yaml(SHARED / "characters.yaml")
    chars, face_tone = {k: cfg[k] for k in ("A", "B")}, cfg.get("face_tone", {})
    entries = load_dict()
    voices = registered_voices()
    out = new_stage(ep, "voice")
    rows = []
    for ln in script.lines:
        req = build_request(ln, chars, face_tone, entries, voices)
        effect = chars[ln.who]["voice"].get("effect", "none")
        effect = effect if effect in EFFECTS else "none"
        h = req_hash({**req, "ref": voices.get(req["voice"], "")}, effect)
        name = f"{h}_{ln.who}.wav"
        dst = out / name
        cached = None if force else find_cached(ep, name)
        if cached and cached != dst:
            dst.write_bytes(cached.read_bytes())
        if not dst.exists() or force:
            t = time.time()
            r = httpx.post(f"{TTS_URL}/v1/audio/speech", json=req, timeout=900)
            if r.status_code != 200:
                raise SystemExit(f"音声の生成に失敗({ln.idx}行目): {r.status_code} {r.text[:300]}")
            raw = out / f"{h}_{ln.who}.raw.wav"
            raw.write_bytes(r.content)
            process(raw, dst, effect)
            print(f"  {ln.idx:3d} {ln.who} {time.time() - t:5.1f}s {ln.text}", flush=True)
        else:
            print(f"  {ln.idx:3d} {ln.who} (前に作った音声を使う) {ln.text}", flush=True)
        rows.append({"idx": ln.idx, "who": ln.who, "text": ln.text, "read": req["input"],
                     "voice": req["voice"], "caption": req["irodori"].get("caption", ""),
                     "file": name, "seconds": round(wav_seconds(dst), 3)})
    (out / "lines.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(r["seconds"] for r in rows)
    print(f"音声 {len(rows)} 行、合計 {total:.1f} 秒 → {out}")
    return out


def latest(ep: Path) -> Path:
    d = latest_stage(ep, "voice")
    if not d or not (d / "lines.json").exists():
        raise SystemExit("音声がまだありません。先に osmv voice を実行してください")
    return d
