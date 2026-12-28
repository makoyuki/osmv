"""立ち絵の白い背景を透明にして、shared/characters/A・B に置く。

  uv run --with "rembg[cpu]" python scripts/cutout.py 元の絵のフォルダ [--chars A=up,B=ko]

元の絵のフォルダには「頭_表情_口.png」(例: up_normal_closed.png、up_smile_open.png)を置く。
--chars は、キャラ(A/B)と、ファイル名の頭の対応。

背景の形(マスク)は rembg のアニメ絵用モデル isnet-anime で求める(初回にモデルを ~/.u2net へダウンロード)。
白い背景を縁から塗りつぶすやり方では、脚の間などの囲まれた白や地面の影が残るので、こちらにした。
キャラごとに「普通・口閉じ」の絵で1回だけマスクを求め、同じマスクを全表情に使う。
差分は顔の中だけを描き直している前提なので、輪郭は全部同じ。マスクをそろえると、表情や口を切り替えても縁がちらつかない。
最後に、人物の範囲で切り抜いて余白を落とす。
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageFilter

from osmv.common import SHARED

FACES = ["normal", "smile", "surprise", "trouble", "think", "doya", "sad"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path, help="元の絵のフォルダ")
    ap.add_argument("--chars", default="A=up,B=ko", help="キャラとファイル名の頭の対応")
    ap.add_argument("--faces", default=",".join(FACES))
    a = ap.parse_args()

    from rembg import new_session, remove
    session = new_session("isnet-anime")
    faces = a.faces.split(",")
    for pair in a.chars.split(","):
        who, pre = pair.split("=", 1)
        base = Image.open(a.src / f"{pre}_normal_closed.png").convert("RGB")
        alpha = remove(base, session=session, only_mask=True).convert("L").filter(ImageFilter.GaussianBlur(0.6))
        bbox = alpha.point(lambda v: 255 if v > 16 else 0).getbbox()
        out = SHARED / "characters" / who
        out.mkdir(parents=True, exist_ok=True)
        n = 0
        for f in faces:
            for m in ("closed", "open"):
                p = a.src / f"{pre}_{f}_{m}.png"
                if not p.exists():
                    continue
                rgba = Image.open(p).convert("RGB")
                rgba.putalpha(alpha)
                rgba.crop(bbox).save(out / f"{f}_{m}.png")
                n += 1
        print(f"{who}: {n} 枚 → {out}(切り抜き {bbox})")


if __name__ == "__main__":
    main()
