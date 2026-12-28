"""音声と画面をつないで MP4 にし、チャプター・字幕(SRT)も書き出す。"""
from __future__ import annotations

import array
import json
import math
import wave
from pathlib import Path

from . import intro, mix, render, sign, voice
from .common import SHARED, Script, latest_stage, load_yaml, new_stage

HEAD, TAIL = 0.6, 1.5  # 最初の無音・最後の無音(秒)。セリフの間は characters.yaml の pace.gap
FLAP = 1 / 15          # 口パクの判定の刻み(秒)。30fps の2コマ分


def mouth_track(frames: bytes, rate: int) -> list[bool]:
    """セリフの音声を FLAP 秒ずつ区切り、口を開けるか(True)を返す。

    声の大きい区切りを「開け」にする。開けが続くときは3つに1つ閉じて、口がパクパク動くようにする。
    """
    pcm = array.array("h", frames)[::8]  # ステレオの左だけ、4サンプルに1つ(速さ優先)
    step = max(1, int(rate * FLAP / 4))
    rms = [math.sqrt(sum(v * v for v in pcm[i:i + step]) / max(1, len(pcm[i:i + step])))
           for i in range(0, len(pcm), step)]
    if not rms:
        return []
    thr = max(0.22 * max(rms), 300)
    track, run = [], 0
    for r in rms:
        run = run + 1 if r > thr else 0
        track.append(r > thr and run % 3 != 0)
    return track


def ts(sec: float, srt: bool = False) -> str:
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"
    return f"{int(h)}:{int(m):02d}:{int(s):02d}" if h else f"{int(m)}:{int(s):02d}"


def video_overlays(timeline: list, mat: Path) -> tuple[list[str], str]:
    """録画(show の video)を画面に重ねる ffmpeg の入力とフィルタ。同じ show が続く間は1本として流す。

    録画がセリフより短いときは最後のコマで止め、長いときはセリフの終わりで切る。
    """
    spans: list[list] = []  # [show, 始まり, 終わり]
    for i, (ln, start, _end, nxt, _track) in enumerate(timeline):
        if not ln.show or "video" not in ln.show:
            continue
        if i and timeline[i - 1][0].show is ln.show:
            spans[-1][2] = nxt
        else:
            spans.append([ln.show, start, nxt])
    inputs, graph, prev = [], ["[0:v]fps=30[v0]"], "v0"
    for n, (show, t0, t1) in enumerate(spans, 1):
        p, begin = mat / show["video"], float(show.get("start", 0))
        x, y, w, h = render.video_box(render.first_frame(p, begin).size, show)
        inputs += ["-i", str(p)]
        cut = f"trim=start={begin}" + (f":end={show['end']}" if show.get("end") is not None else "")
        graph.append(f"[{n + 1}:v]{cut},setpts=(PTS-STARTPTS)/{float(show.get('speed', 1))},fps=30,"
                     f"scale={w}:{h}:flags=lanczos,setsar=1,tpad=stop=-1:stop_mode=clone,"
                     f"trim=duration={t1 - t0:.3f},setpts=PTS-STARTPTS+{t0:.3f}/TB[c{n}]")
        graph.append(f"[{prev}][c{n}]overlay={x}:{y}:eof_action=pass:"
                     f"enable='between(t,{t0:.3f},{t1:.3f})'[v{n}]")
        prev = f"v{n}"
    graph.append(f"[{prev}]format=yuv420p[vout]")
    return inputs, ";".join(graph)


def run(ep: Path, script: Script, out_name: str = "preview.mp4") -> Path:
    vdir = voice.latest(ep)
    sdir = latest_stage(ep, "slides")
    if not sdir:
        raise SystemExit("画面がまだありません。先に osmv slides を実行してください")
    rows = {r["idx"]: r for r in json.loads((vdir / "lines.json").read_text(encoding="utf-8"))}
    out = new_stage(ep, "build")
    pace = (load_yaml(SHARED / "characters.yaml").get("pace") or {})
    base_gap = float(script.meta.get("gap", pace.get("gap", 0.3)))

    # 1) 音声を1本につなぐ。同時に、各行の開始・終了時刻を記録する
    rate = voice.RATE
    silence = lambda sec: b"\x00\x00" * 2 * int(round(sec * rate))
    opening = intro.run(ep, script)  # オープニングと扉。付けない回は空
    intro_sec = sum(sec for _, sec in opening)
    timeline, t = [], intro_sec + HEAD
    begins: dict[int, float] = {}  # 看板のある行 → 看板が出る時刻(チャプターはここから)
    wav_path = out / "audio.wav"
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(silence(intro_sec + HEAD))
        for ln in script.lines:
            r = rows.get(ln.idx)
            if not r or r["text"] != ln.text:
                raise SystemExit(f"{ln.idx}行目の音声が台本と合いません。osmv voice をやり直してください")
            with wave.open(str(vdir / r["file"])) as src:
                frames = src.readframes(src.getnframes())
            if ln.sign:
                begins[ln.idx] = t
                w.writeframes(silence(sign.SECONDS))
                t += sign.SECONDS
            w.writeframes(frames)
            dur = len(frames) / 4 / rate
            gap = base_gap + float(ln.opts.get("pause", 0))
            w.writeframes(silence(gap))
            timeline.append((ln, t, t + dur, t + dur + gap, mouth_track(frames, rate)))
            t += dur + gap
        w.writeframes(silence(TAIL))
    total = t + TAIL
    sound = mix.run(script, wav_path, total, intro_sec)

    # 2) 画面の切り替え表(ffmpeg concat 形式)。最初の無音は1行目の画面、最後の無音は最終行の画面
    #    話している間は、音量に合わせて口を閉じた画面(line_NNN.png)と開けた画面(line_NNN_o.png)を切り替える
    entries: list[list] = []  # [画像, 秒]

    def put(img: Path, sec: float) -> None:
        if entries and entries[-1][0] == img:
            entries[-1][1] += sec
        else:
            entries.append([img, sec])

    for img, sec in opening:
        put(img, sec)
    for old in out.glob("sign_*.png"):
        old.unlink()
    for i, (ln, start, end, nxt, track) in enumerate(timeline):
        closed = sdir / f"line_{ln.idx:03d}.png"
        opened = sdir / f"line_{ln.idx:03d}_o.png"
        if not opened.exists():
            track = []
        if i == 0:
            put(closed, HEAD)
        if ln.sign:
            before = sdir / f"line_{timeline[i - 1][0].idx:03d}.png" if i else closed
            for img, sec in sign.frames(ln.sign, before, closed, out, f"{ln.idx:03d}"):
                put(img, sec)
        spoken = 0.0
        for k, is_open in enumerate(track):
            sec = min(FLAP, (end - start) - spoken)
            if sec <= 0:
                break
            put(opened if is_open else closed, sec)
            spoken += sec
        put(closed, (end - start) - spoken + (nxt - end) + (TAIL if i == len(timeline) - 1 else 0))
    lst = out / "frames.txt"
    with lst.open("w", encoding="utf-8") as f:
        for img, sec in entries:
            f.write(f"file '{img.as_posix()}'\nduration {sec:.4f}\n")
        f.write(f"file '{entries[-1][0].as_posix()}'\n")

    # 3) 1本の MP4 に(1920x1080 30fps H.264 / AAC 48kHz ステレオ)
    mp4 = out / out_name
    clips, graph = video_overlays(timeline, latest_stage(ep, "materials") or ep)
    voice.ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(sound), *clips,
                 "-filter_complex", graph, "-map", "[vout]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium",
                 "-tune", "stillimage", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart", "-shortest", str(mp4))

    # 4) チャプター(説明文に貼る)と字幕
    chap = [(0.0 if not out_lines else begins.get(ln.idx, st), ln.chapter)
            for out_lines, (ln, st, _e, _n, _t) in enumerate(timeline) if ln.chapter]
    (out / "chapters.txt").write_text("".join(f"{ts(s)} {c}\n" for s, c in chap), encoding="utf-8")
    srt = []
    for n, (ln, st, en, _n, _t) in enumerate(timeline, 1):
        srt.append(f"{n}\n{ts(st, True)} --> {ts(en, True)}\n{ln.text}\n")
    (out / "subtitles.srt").write_text("\n".join(srt), encoding="utf-8")
    print(f"動画 {ts(total)}({total:.1f}秒)→ {mp4}")
    return mp4
