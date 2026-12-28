"""作った声を文字起こしして、台本の読みと並べて出す(読み間違い探し用。最後は耳で確かめる)。
使い方: uv run --with faster-whisper python scripts/transcribe_check.py 音声フォルダ [行番号 ...]
一致度が低い順に印を付ける。固有名詞は文字起こし側が間違えることも多い。"""
import json
import sys
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from osmv.voice import ffmpeg

d = Path(sys.argv[1])
tmp = tempfile.mkdtemp()
only = set(map(int, sys.argv[2:]))
m = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2)
for r in json.loads((d / "lines.json").read_text(encoding="utf-8")):
    if only and r["idx"] not in only:
        continue
    pcm = Path(tmp) / "a.raw"  # faster-whisper の読み込みは PyAV の版で落ちるので、ffmpeg で 16kHz にして渡す
    ffmpeg("-i", str(d / r["file"]), "-ar", "16000", "-ac", "1", "-f", "f32le", str(pcm))
    segs, _ = m.transcribe(np.fromfile(pcm, dtype=np.float32), language="ja", beam_size=1)
    t = "".join(s.text for s in segs)
    q = SequenceMatcher(None, r["text"], t).ratio()
    print(f"{'△' if q < .6 else '  '}{r['idx']:3d} {r['who']} {r['seconds']:4.1f}s {r['text']}\n        → {t}", flush=True)
