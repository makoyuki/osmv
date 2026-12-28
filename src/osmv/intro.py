"""オープニング(起動画面 → ロゴとキャラ)と扉(その回のタイトル)の画面を作る。"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .common import SHARED, Script, load_yaml, new_stage
from .render import H, W, background, draw_center, font, tachie

FPS = 30
MONO = os.environ.get("OSMV_MONO_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
BOOT = 1.5        # 起動画面の長さ(秒)
CHAR_SCALE = 1.35  # オープニングの立ち絵は本編より大きめ


def config(script: Script) -> dict | None:
    """台本の opening: に対応する設定。none なら None。"""
    name = str(script.meta.get("opening", "default"))
    return None if name == "none" else load_yaml(SHARED / "bgm.yaml")["opening"][name]


def ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def boot(t: float, c: dict, chars: dict) -> Image.Image:
    """OS の起動画面風。1行ずつ出る。"""
    im = Image.new("RGB", (W, H), (8, 10, 14))
    d = ImageDraw.Draw(im)
    mono, jp = ImageFont.truetype(MONO, 44), font(44)
    green, gray = (110, 230, 130), (205, 210, 215)
    rows = [(0.05, None, f"Booting {c['logo']} ..."), (0.4, "OK", chars["A"].get("name", "A")),
            (0.65, "OK", chars["B"].get("name", "B")), (0.9, "OK", c.get("boot_last", c["tagline"]))]
    y = 110
    for at, tag, text in rows:
        if t < at:
            break
        x = 120
        if tag:
            d.text((x, y), f"[ {tag} ]", font=mono, fill=green)
            x += 200
        d.text((x, y - (8 if tag else 0)), text, font=jp if tag else mono, fill=gray)
        y += 78
    if int(t * 6) % 2 == 0:
        d.rectangle((120, y + 4, 146, y + 48), fill=gray)
    return im


def logo(t: float, c: dict, chars: dict) -> Image.Image:
    """ロゴが出て、2人が左右から入る。"""
    im = background().copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    k = ease(t / 0.45)
    draw_center(d, 250 + (1 - k) * 60, c["logo"], font(230, "Heavy"), (255, 255, 255), 0, W)
    if t > 0.35:
        draw_center(d, 560, c["sub"], font(56, "Bold"), (255, 214, 60), 0, W)
    if t > 0.7:
        draw_center(d, 660, c["tagline"], font(60, "Bold"), (220, 226, 240), 0, W)
    for who in ("A", "B"):
        cc = chars[who]
        pic = tachie(cc.get("image_dir", f"characters/{who}/"), "smile", "closed", bool(cc.get("flip")), False)
        if pic is None:
            continue
        pic = pic.resize((round(pic.width * CHAR_SCALE), round(pic.height * CHAR_SCALE)), Image.LANCZOS)
        m = ease((t - 0.3) / 0.6)
        left = cc.get("position") == "left"
        home = 60 if left else W - 60 - pic.width
        away = -pic.width if left else W
        x = round(away + (home - away) * m)
        im.paste(pic, (x, H - pic.height), pic)
    return im.convert("RGB")


def door(script: Script) -> Image.Image:
    """扉。題名は台本の title、左上の小さい文字は series(あれば)。"""
    im = background().copy().convert("RGB")
    d = ImageDraw.Draw(im)
    title = str(script.meta.get("title", ""))
    size = 130
    while size > 60 and d.textlength(title, font=font(size, "Heavy")) > W - 360:
        size -= 6
    d.rectangle((0, 380, W, 700), fill=(250, 248, 240))
    d.rectangle((0, 380, W, 392), fill=(240, 168, 60))
    d.rectangle((0, 688, W, 700), fill=(80, 180, 235))
    f = font(size, "Heavy")
    d.text((W / 2, 540), title, font=f, fill=(30, 34, 48), anchor="mm")
    if script.meta.get("series"):
        draw_center(d, 280, str(script.meta["series"]), font(54, "Bold"), (220, 226, 240), 0, W)
    return im


def run(ep: Path, script: Script) -> list[tuple[Path, float]]:
    """画面を書き出し、(画像, 秒) の並びを返す。付けない回は空。"""
    c = config(script)
    if not c:
        return []
    chars = load_yaml(SHARED / "characters.yaml")
    out = new_stage(ep, "opening")
    for old in out.glob("*.png"):
        old.unlink()
    entries = []
    for i in range(round(float(c["seconds"]) * FPS)):
        t = i / FPS
        im = boot(t, c, chars) if t < BOOT else logo(t - BOOT, c, chars)
        p = out / f"op_{i:04d}.png"
        im.save(p, compress_level=1)
        entries.append((p, 1 / FPS))
    p = out / "door.png"
    door(script).save(p)
    entries.append((p, float(c["door_seconds"])))
    return entries
