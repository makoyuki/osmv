"""ACE-Step 1.5 の REST API で歌なしの曲を作る。
使い方: uv run python scripts/bgm.py 出力フォルダ 名前 "曲の説明(英語)" --sec 90 --bpm 96 --seeds 11,12
API の場所は --url(既定 127.0.0.1:18001。別のマシンで動かすなら SSH のポート転送などでつなぐ)。
"""
import argparse
import json
import time
from pathlib import Path

import httpx

a = argparse.ArgumentParser()
a.add_argument("out"); a.add_argument("name"); a.add_argument("prompt")
a.add_argument("--sec", type=float, default=90); a.add_argument("--bpm", type=int, default=96)
a.add_argument("--key", default="C Major"); a.add_argument("--seeds", default="11,12")
a.add_argument("--url", default="http://127.0.0.1:18001")
o = a.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
log = out / "prompts.jsonl"
for seed in o.seeds.split(","):
    req = {"prompt": o.prompt, "lyrics": "[Instrumental]", "thinking": True, "audio_format": "wav",
           "bpm": o.bpm, "key_scale": o.key, "time_signature": "4", "audio_duration": o.sec,
           "inference_steps": 8, "use_random_seed": False, "seed": int(seed), "batch_size": 1}
    t = time.time()
    r = httpx.post(f"{o.url}/release_task", json=req, timeout=900); r.raise_for_status()
    tid = r.json()["data"]["task_id"]
    while True:
        q = httpx.post(f"{o.url}/query_result", json={"task_id_list": [tid]}, timeout=900).json()["data"][0]
        if q["status"] == 1:
            break
        if q["status"] == 2 or time.time() - t > 1500:
            raise SystemExit(f"生成に失敗: {q}")
        time.sleep(3)
    res = json.loads(q["result"])[0]
    dst = out / f"{o.name}_seed{seed}.wav"
    w = httpx.get(o.url + res["file"], timeout=300); w.raise_for_status()
    dst.write_bytes(w.content)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"file": dst.name, **req}, ensure_ascii=False) + "\n")
    print(dst.name, f"{time.time() - t:.0f}s", res.get("metas"), flush=True)
