"""キャラ絵の一部(楕円の範囲)だけを Forge で描き直す。

  uv run python scripts/inpaint.py 元画像 出力の頭 --char A \
      --box 190,360,530,600 --add "smile, closed eyes" --seed 6001 --denoise 0.6 [-n 4]

楕円の外は元の絵のまま残る(表情の差分や口パクで、ほかの部分を変えないため)。
出力は「出力の頭_シード.png」。
Forge(Stable Diffusion WebUI Forge の API)の場所は環境変数 OSMV_FORGE_URL(既定 http://127.0.0.1:7860)。
プロンプトとチェックポイントは、作業フォルダの shared/inpaint.yaml に書く(example/shared/inpaint.yaml を参照)。
部分を描き直すときも、キャラの色(目・髪・服)の指定は毎回入れること。入れないと色が変わる。
"""
from __future__ import annotations

import argparse
import base64
import io
import os

import httpx
from PIL import Image, ImageDraw

from osmv.common import SHARED, load_yaml

FORGE = os.environ.get("OSMV_FORGE_URL", "http://127.0.0.1:7860").rstrip("/")


def b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def main() -> None:
    cfg = load_yaml(SHARED / "inpaint.yaml")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out_prefix")
    ap.add_argument("--char", choices=list(cfg["chars"]), required=True)
    ap.add_argument("--box", required=True, help="楕円 x0,y0,x1,y1")
    ap.add_argument("--add", default="", help="描き直す部分の指定(表情など)")
    ap.add_argument("--neg", default="")
    ap.add_argument("--seed", type=int, default=6001)
    ap.add_argument("--denoise", type=float, default=0.6)
    ap.add_argument("-n", type=int, default=4)
    a = ap.parse_args()

    im = Image.open(a.src).convert("RGB")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse(tuple(map(int, a.box.split(","))), fill=255)
    req = {
        "init_images": [b64(im)], "mask": b64(mask), "mask_blur": 8, "inpainting_fill": 1,
        "inpaint_full_res": True, "inpaint_full_res_padding": 64, "denoising_strength": a.denoise,
        "prompt": cfg.get("head", "") + cfg["chars"][a.char] + a.add,
        "negative_prompt": cfg.get("negative", "") + (", " + a.neg if a.neg else ""),
        "seed": a.seed, "steps": int(cfg.get("steps", 28)), "cfg_scale": float(cfg.get("cfg_scale", 4.5)),
        "sampler_name": cfg.get("sampler", "Euler a"),
        "width": im.width, "height": im.height, "batch_size": a.n}
    if cfg.get("checkpoint"):
        req["override_settings"] = {"sd_model_checkpoint": cfg["checkpoint"]}
    r = httpx.post(f"{FORGE}/sdapi/v1/img2img", timeout=900, json=req)
    r.raise_for_status()
    for k, img in enumerate(r.json()["images"][:a.n]):
        p = f"{a.out_prefix}_{a.seed + k}.png"
        open(p, "wb").write(base64.b64decode(img))
        print(p)


if __name__ == "__main__":
    main()
