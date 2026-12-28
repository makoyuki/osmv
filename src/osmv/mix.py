"""声に BGM とオープニング曲を重ねる。"""
from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

from . import intro, voice
from .common import SHARED, Script, load_yaml

XFADE = 2.0  # BGM を繰り返すときに重ねる秒数


def loudness(p: Path) -> float:
    """曲や声の平均の大きさ(LUFS)。"""
    r = subprocess.run([voice.FFMPEG, "-hide_banner", "-i", str(p), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, check=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])


def run(script: Script, voice_wav: Path, total: float, intro_sec: float) -> Path:
    """voice_wav(オープニング分の無音を含む)に曲を重ねた mix.wav を返す。曲がなければそのまま返す。"""
    name = str(script.meta.get("bgm", "none"))
    bgm = None if name == "none" else load_yaml(SHARED / "bgm.yaml")["bgm"][name]
    op = intro.config(script) if intro_sec else None
    if not bgm and not (op and op.get("file")):
        return voice_wav
    base = loudness(voice_wav)
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
            "silenceremove=start_periods=1:start_threshold=-45dB,areverse,")
    fmt = f"aresample={voice.RATE},aformat=sample_fmts=fltp:channel_layouts=stereo"
    args, graph, labels = ["-i", str(voice_wav)], [f"[0:a]{fmt}[v]"], ["[v]"]
    n = 1
    if op and op.get("file"):
        p = SHARED / op["file"]
        gain = base - float(op["below_voice"]) - loudness(p)
        args += ["-i", str(p)]
        # 扉が終わる所から1秒で消す
        graph.append(f"[{n}:a]{trim}{fmt},volume={gain:.2f}dB,afade=t=out:st={intro_sec - 0.2:.2f}:d=1[op]")
        labels.append("[op]")
        n += 1
    if bgm:
        p = SHARED / bgm["file"]
        gain = base - float(bgm["below_voice"]) - loudness(p)
        # 終わりの無音を詰めた長さを測り、足りる回数だけ重ねながらつなぐ
        tmp = voice_wav.with_name("bgm_trim.wav")
        voice.ffmpeg("-i", str(p), "-af", f"{trim}{fmt}", "-c:a", "pcm_s16le", str(tmp))
        length = voice.wav_seconds(tmp)
        need = total - intro_sec
        reps = max(1, math.ceil((need - XFADE) / (length - XFADE)))
        prev = None
        for _ in range(reps):
            args += ["-i", str(tmp)]
            if prev is None:
                prev = f"[{n}:a]"
            else:
                graph.append(f"{prev}[{n}:a]acrossfade=d={XFADE}:c1=qsin:c2=qsin[x{n}]")
                prev = f"[x{n}]"
            n += 1
        delay = int(intro_sec * 1000)
        graph.append(f"{prev}atrim=0:{need:.3f},volume={gain:.2f}dB,afade=t=in:d=1.0,"
                     f"afade=t=out:st={max(0, need - 3):.3f}:d=3,adelay={delay}:all=1[bgm]")
        labels.append("[bgm]")
    graph.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95:level=0[out]")
    out = voice_wav.with_name("mix.wav")
    voice.ffmpeg(*args, "-filter_complex", ";".join(graph), "-map", "[out]",
                 "-ar", str(voice.RATE), "-c:a", "pcm_s16le", str(out))
    return out
