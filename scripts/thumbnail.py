"""サムネイルを作る(1280x720 PNG)。紺地に黄色の大きな題字、画面写真を並べ、両側に2人を置く。

  uv run python scripts/thumbnail.py 出力.png "題字" "帯の文字" 名前=画像 [名前=画像 ...]

画像は3枚まで。立ち絵は shared/characters/A・B の {表情}_open.png を使う。
右下は YouTube の再生時間が重なるので、文字を置かない。
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from osmv.common import SHARED, load_yaml
from osmv.render import H, W, background, font

YELLOW, WHITE, INK = (255, 214, 60), (255, 255, 255), (24, 28, 44)


def chara(who: str, face: str, height: int, flip: bool = False) -> Image.Image:
    """立ち絵を拡大し、白いフチを付ける(height は全身の高さ。下は画面の外へはみ出してよい)。"""
    p = Image.open(SHARED / f"characters/{who}/{face}_open.png").convert("RGBA")
    p = p.resize((round(p.width * height / p.height), height), Image.LANCZOS)
    if flip:
        p = p.transpose(Image.FLIP_LEFT_RIGHT)
    m = 14
    out = Image.new("RGBA", (p.width + 2 * m, p.height + 2 * m), (255, 255, 255, 0))
    a = Image.new("L", out.size, 0)
    a.paste(p.getchannel("A").point(lambda v: 255 if v > 100 else 0), (m, m))
    a = a.filter(ImageFilter.MaxFilter(2 * m - 3)).filter(ImageFilter.GaussianBlur(1.5))
    out.paste(Image.new("RGBA", out.size, (255, 255, 255, 255)), (0, 0), a)
    out.alpha_composite(p, (m, m))
    return out


def text(d, xy, s, size, fill, stroke=INK, sw=16):
    d.text(xy, s, font=font(size, "Heavy"), fill=fill, anchor="mm", stroke_width=sw, stroke_fill=stroke)


def main() -> None:
    out, title, band, *shots = sys.argv[1:]
    cfg = load_yaml(SHARED / "characters.yaml")
    im = background().copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    for i in range(-H, W, 120):  # うすい斜めのしま
        d.polygon([(i, H), (i + 60, H), (i + 60 + H, 0), (i + H, 0)], fill=(46, 60, 96))
    size = 250
    while d.textlength(title, font=font(size, "Heavy")) > W - 120:
        size -= 6
    text(d, (W / 2, 170), title, size, YELLOW)
    if shots:
        gap, w = 36, (W - 120 - 36 * (len(shots) - 1)) // len(shots)
        for i, s in enumerate(shots):
            name, p = s.split("=", 1)
            x, y, h = 60 + i * (w + gap), 310, round(w * 0.62)
            a = Image.open(p).convert("RGB")
            r = max(w / a.width, h / a.height)
            a = a.resize((round(a.width * r), round(a.height * r)), Image.LANCZOS).crop((0, 0, w, h))
            d.rectangle((x - 8, y - 8, x + w + 8, y + h + 8), fill=WHITE)
            im.paste(a, (x, y))
            text(d, (x + w / 2, y + h + 20), name, 92, WHITE)
    for who, face in (("B", "surprise"), ("A", "doya")):
        left = cfg[who].get("position") == "left"
        p = chara(who, face, 640, bool(cfg[who].get("flip")))
        im.alpha_composite(p, (-20 if left else W - p.width + 10, 735))
    d = ImageDraw.Draw(im)
    text(d, (W / 2, 960), band, 104, WHITE)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").resize((1280, 720), Image.LANCZOS).save(out, optimize=True)
    print(out)


if __name__ == "__main__":
    main()
