"""場面の前に出す看板(台本の場面に sign: "1. BugOS" と書く)。

上から吊り下げ看板が降りてきて、少し揺れて止まり、上へ引き上げられて消える。
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

from .intro import FPS, ease
from .render import W, background, font

DROP, HOLD, LIFT = 0.5, 1.4, 0.4  # 降りる・止まる・上がる(秒)
SECONDS = DROP + HOLD + LIFT
TOP = 330                          # 止まったときの板の上端
BOARD_H = 340


def board(text: str) -> Image.Image:
    """ひも付きの看板(背景は透明)。板の上に TOP ぶんのひもが付く。"""
    size = 190
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    while size > 80 and probe.textlength(text, font=font(size, "Heavy")) > W - 480:
        size -= 6
    bw = max(1000, round(probe.textlength(text, font=font(size, "Heavy"))) + 240)
    im = Image.new("RGBA", (bw + 20, TOP + BOARD_H + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in (150, bw - 150):
        d.rectangle((x - 5, 0, x + 5, TOP + 40), fill=(214, 190, 140))
    d.rounded_rectangle((14, TOP + 14, bw + 14, TOP + BOARD_H + 14), 36, fill=(8, 10, 20, 150))  # 影
    d.rounded_rectangle((0, TOP, bw, TOP + BOARD_H), 36, fill=(240, 168, 60))
    d.rounded_rectangle((16, TOP + 16, bw - 16, TOP + BOARD_H - 16), 24, fill=(250, 248, 240))
    for x in (150, bw - 150):
        d.ellipse((x - 14, TOP + 30, x + 14, TOP + 58), fill=(80, 180, 235))
    d.text((bw / 2, TOP + BOARD_H / 2 + 6), text, font=font(size, "Heavy"), fill=(30, 34, 48), anchor="mm")
    return im


def frames(text: str, before: Path, after: Path, out: Path, key: str) -> list[tuple[Path, float]]:
    """before(前の画面)から after(次の画面)へ、看板をはさんで切り替える (画像, 秒) の並び。"""
    old, new = (Image.open(p).convert("RGB") for p in (before, after))
    plain = background().convert("RGB")  # 看板の間は無地にする(前後の画面の文字が透けると読みにくい)
    brd = board(text)
    x, hidden = (W - brd.width) // 2, -brd.height
    entries: list[tuple[Path, float]] = []

    def save(i: int, im: Image.Image, sec: float) -> None:
        p = out / f"sign_{key}_{i:03d}.png"
        im.save(p, compress_level=1)
        entries.append((p, sec))

    n = 0
    for i in range(round(DROP * FPS)):
        t = (i + 1) / round(DROP * FPS)
        im = Image.blend(old, plain, ease(t * 1.5))
        # 行き過ぎてから戻る、軽いはずみ
        y = hidden * (1 - ease(t)) + 26 * math.sin(math.pi * t) * t
        im.paste(brd, (x, round(min(y, 26))), brd)
        save(n, im, 1 / FPS)
        n += 1
    im = plain.copy()
    im.paste(brd, (x, 0), brd)
    save(n, im, HOLD)
    n += 1
    for i in range(round(LIFT * FPS)):
        t = (i + 1) / round(LIFT * FPS)
        im = Image.blend(plain, new, t)
        im.paste(brd, (x, round(hidden * t * t)), brd)
        save(n, im, 1 / FPS)
        n += 1
    return entries
