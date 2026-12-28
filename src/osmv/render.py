"""1行ごとの画面(PNG)を作る。スライド・画像・字幕・キャラの立ち絵を重ねる。"""
from __future__ import annotations

import io
import subprocess
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .common import SHARED, Line, Script, latest_stage, load_yaml, new_stage

W, H = 1920, 1080
# 原ノ味角ゴシック(HaranoAjiGothic-*.otf)の置き場所。環境変数 OSMV_FONT_DIR で変えられる
FONT_DIR = Path(os.environ.get("OSMV_FONT_DIR") or Path.home() / ".local/share/fonts/haranoaji")
COLORS = {"A": (240, 168, 60), "B": (80, 180, 235)}
BG_TOP, BG_BOTTOM = (24, 30, 48), (40, 52, 82)
PANEL = (160, 86, 1760, 786)  # 中央の表示枠(スライド・画像)


@lru_cache(maxsize=None)
def font(size: int, weight: str = "Medium") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / f"HaranoAjiGothic-{weight}.otf"), size)


PUNCT = "、。,.!?!?」)』"


@lru_cache(maxsize=1)
def _parser():
    import budoux  # 日本語の文を文節に分ける(Google 製、Apache-2.0)
    return budoux.load_default_japanese_parser()


def _phrase_bounds(text: str) -> set[int]:
    """BudouX が返す文節の切れ目(文字の位置)。英単語の途中は含まれない。"""
    out, pos = set(), 0
    for chunk in _parser().parse(text):
        pos += len(chunk)
        out.add(pos)
    return out


def _break_score(text: str, i: int, bounds: set[int]) -> int | None:
    """text[i] の前で改行してよいか。None は不可、数が大きいほど切れ目として自然。"""
    prev, cur = text[i - 1], text[i]
    if cur in PUNCT or cur == " ":
        return None  # 句読点や空白で行を始めない
    if prev in PUNCT:
        return 3
    if prev == " ":
        return 2  # 英語の単語の間
    if "\u4e00" <= prev <= "\u9fff" and "\u4e00" <= cur <= "\u9fff":
        return None  # 熟語の途中では切らない(BudouX が「紹|介」と分けることがある)
    if i in bounds:
        return 1  # BudouX の文節の切れ目
    return None


def wrap(draw: ImageDraw.ImageDraw, text: str, f, width: int) -> list[str]:
    """日本語向けの折り返し。行数を最小にしたうえで、句読点や文節(BudouX)の切れ目で切り、
    行の長さがそろうように改行位置を選ぶ。どうしても入らないときは1文字単位で切る。"""
    if draw.textlength(text, font=f) <= width:
        return [text]
    n = len(text)
    bounds = _phrase_bounds(text)
    cands = [(i, s) for i in range(1, n) if (s := _break_score(text, i, bounds)) is not None]

    def tl(a: int, b: int) -> float:
        return draw.textlength(text[a:b].strip(), font=f)

    # best[i] = (行数, 罰点, 改行位置のリスト):text[:i] までを折り返した最良の形
    best: dict[int, tuple[int, float, list[int]]] = {0: (0, 0.0, [])}
    for end in [i for i, _ in cands] + [n]:
        for start, (k, pen, brk) in list(best.items()):
            if start >= end:
                continue
            w = tl(start, end)
            if w > width:
                continue
            score = 0 if end == n else dict(cands)[end]
            slack = (width - w) / width  # 最後の行も含めて、行の長さがそろうほうを選ぶ
            cand = (k + 1, pen + slack ** 2 - score * 0.15, brk + [end])
            if end not in best or cand[:2] < best[end][:2]:
                best[end] = cand
    if n in best:
        cuts = [0] + best[n][2]
        return [text[a:b].strip() for a, b in zip(cuts, cuts[1:])]
    return _wrap_chars(draw, text, f, width)


def _wrap_chars(draw: ImageDraw.ImageDraw, text: str, f, width: int) -> list[str]:
    """1文字単位の折り返し(行頭の句読点は前の行へ)。"""
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) > width and cur:
            if ch in "、。,.!?!?」)":
                cur += ch
                lines.append(cur)
                cur = ""
                continue
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


@lru_cache(maxsize=1)
def background() -> Image.Image:
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    return im


def draw_center(d, y, text, f, fill=(255, 255, 255), x0=PANEL[0], x1=PANEL[2]):
    w = d.textlength(text, font=f)
    d.text(((x0 + x1 - w) / 2, y), text, font=f, fill=fill)


def slide(d: ImageDraw.ImageDraw, im: Image.Image, show: dict, meta: dict) -> None:
    kind = show.get("slide")
    x0, y0, x1, y1 = PANEL
    d.rounded_rectangle(PANEL, 24, fill=(250, 248, 240))
    ink, sub = (30, 34, 48), (90, 96, 120)
    if kind == "title":
        draw_center(d, y0 + 210, show.get("heading", ""), font(104, "Heavy"), ink)
        draw_center(d, y0 + 380, show.get("sub", ""), font(64, "Bold"), (200, 110, 30))
    elif kind == "oscard":
        d.text((x0 + 70, y0 + 50), show.get("name", ""), font=font(88, "Heavy"), fill=ink)
        st = show.get("status")
        if st:
            badge = f"現在: {st}"
            if show.get("status_checked"):
                badge += f"({show['status_checked']} 時点)"
            f = font(34, "Bold")
            bw = d.textlength(badge, font=f) + 48
            d.rounded_rectangle((x1 - 60 - bw, y0 + 70, x1 - 60, y0 + 130), 30, fill=(200, 70, 60))
            d.text((x1 - 60 - bw + 24, y0 + 80), badge, font=f, fill="white")
        rows = [("公式サイト", "url"), ("系統", "lineage"), ("試した版", "version"),
                ("起動・導入", "media"), ("試した環境", "tested_on"), ("メモ", "note")]
        y = y0 + 190
        for label, key in rows:
            if not show.get(key):
                continue
            d.text((x0 + 170, y), label, font=font(38, "Bold"), fill=sub)  # 左下は B の立ち絵が重なるので右に寄せる
            for i, ln in enumerate(wrap(d, str(show[key]), font(40), x1 - x0 - 530)[:2]):
                d.text((x0 + 460, y + i * 50), ln, font=font(40), fill=ink)
            y += 82
    elif kind == "bullets":
        d.text((x0 + 70, y0 + 50), show.get("heading", ""), font=font(72, "Heavy"), fill=ink)
        y = y0 + 180
        for item in show.get("items", []):
            d.text((x0 + 90, y), "・" + str(item), font=font(48), fill=ink)
            y += 80
    elif kind == "ending":
        # heading: で文字を変えられる(改行 \\n で2行まで)
        heads = str(show.get("heading") or "ご視聴ありがとうございました").split("\n")
        for i, h in enumerate(heads):
            draw_center(d, y0 + 170 - (len(heads) - 1) * 60 + i * 120, h, font(84, "Heavy"), ink)
        y0 += (len(heads) - 1) * 60  # 2行のときは下の文字も下げる
        # sub: があればそれを出す。なければ元ネタの本の名前(チャンネル紹介には付けない)
        books = [] if meta.get("type") == "channel" else [s.get("book") for s in meta.get("source", []) if s.get("book")]
        if show.get("sub"):
            draw_center(d, y0 + 330, str(show["sub"]), font(48, "Bold"), sub)
            books = []
        if books:
            draw_center(d, y0 + 330, "元ネタ: " + "、".join(books), font(48, "Bold"), sub)
        if meta.get("info_as_of"):
            draw_center(d, y0 + 420, f"紹介した内容は{meta['info_as_of']}の情報です", font(40), sub)
    else:
        draw_center(d, y0 + 300, f"(スライド {kind} は未対応)", font(48), sub)


def picture(im: Image.Image, d: ImageDraw.ImageDraw, show: dict, mat: Path) -> None:
    x0, y0, x1, y1 = PANEL
    d.rounded_rectangle(PANEL, 24, fill=(10, 12, 18))
    name = show.get("image")
    p = mat / name if name else None
    if not p or not p.exists():
        draw_center(d, y0 + 300, f"(画像がありません: {name or show})", font(44), (255, 120, 120))
        return
    src = Image.open(p).convert("RGB")
    pad = 30
    bw, bh = x1 - x0 - pad * 2, y1 - y0 - pad * 2 - (60 if show.get("caption") else 0)
    s = min(bw / src.width, bh / src.height)
    # 文字画面は小さいので、くっきり見えるよう「最近傍」で拡大する
    resample = Image.NEAREST if src.width <= 1024 and s >= 1.5 else Image.LANCZOS
    img = src.resize((int(src.width * s), int(src.height * s)), resample)
    im.paste(img, (x0 + (x1 - x0 - img.width) // 2, y0 + pad + (bh - img.height) // 2))
    if show.get("caption"):
        draw_center(d, y1 - 70, show["caption"], font(38), (230, 230, 230))


VIDEO_MAX_W = 1240  # 録画は後から上に重ねるので、左右の立ち絵にかからない幅まで


def video_box(size: tuple[int, int], show: dict) -> tuple[int, int, int, int]:
    """録画を置く場所 (x, y, 幅, 高さ)。画面づくりと動画づくりの両方で使う。"""
    x0, y0, x1, y1 = PANEL
    pad = 30
    bh = y1 - y0 - pad * 2 - (60 if show.get("caption") else 0)
    s = min(VIDEO_MAX_W / size[0], bh / size[1])
    w, h = int(size[0] * s) // 2 * 2, int(size[1] * s) // 2 * 2
    return x0 + (x1 - x0 - w) // 2, y0 + pad + (bh - h) // 2, w, h


@lru_cache(maxsize=None)
def first_frame(p: Path, start: float) -> Image.Image:
    from .voice import FFMPEG
    png = subprocess.run([FFMPEG, "-v", "error", "-ss", str(start), "-i", str(p), "-frames:v", "1",
                          "-f", "image2pipe", "-c:v", "png", "-"], check=True, capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGB")


def video_still(im: Image.Image, d: ImageDraw.ImageDraw, show: dict, mat: Path) -> None:
    """録画の最初の1コマを置く。動く部分は build が同じ場所に重ねる。"""
    d.rounded_rectangle(PANEL, 24, fill=(10, 12, 18))
    p = mat / show["video"]
    if not p.exists():
        draw_center(d, PANEL[1] + 300, f"(録画がありません: {show['video']})", font(44), (255, 120, 120))
        return
    src = first_frame(p, float(show.get("start", 0)))
    x, y, w, h = video_box(src.size, show)
    im.paste(src.resize((w, h), Image.LANCZOS), (x, y))
    if show.get("caption"):
        draw_center(d, PANEL[3] - 70, show["caption"], font(38), (230, 230, 230))


CHAR_H = 520  # 立ち絵の高さ(画面の下端にそろえる)


@lru_cache(maxsize=None)
def tachie(image_dir: str, face: str, mouth: str, flip: bool, dim: bool) -> Image.Image | None:
    """立ち絵(背景透過 PNG)を読み、高さをそろえる。なければ None(仮の枠を出す)。"""
    d = SHARED / image_dir
    p = d / f"{face}_{mouth}.png"
    if not p.exists():
        p = d / f"normal_{mouth}.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGBA")
    im = im.resize((round(im.width * CHAR_H / im.height), CHAR_H), Image.LANCZOS)
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if dim:  # 話していない方は少し暗く
        rgb = im.convert("RGB").point(lambda v: int(v * 0.62))
        rgb.putalpha(im.getchannel("A"))
        im = rgb
    return im


def character(im: Image.Image, d: ImageDraw.ImageDraw, who: str, cfg: dict, speaking: bool,
              face: str = "normal", mouth_open: bool = False) -> None:
    """立ち絵を左右の下に置く。話している方は明るく、表情と口の開け閉じを反映する。"""
    c = cfg[who]
    left = c.get("position") == "left"
    pic = tachie(c.get("image_dir", f"characters/{who}/"), face if speaking else "normal",
                 "open" if (speaking and mouth_open) else "closed", bool(c.get("flip")), not speaking)
    if pic is None:
        placeholder(d, who, cfg, speaking)
        return
    cx = 165 if left else W - 165
    im.alpha_composite(pic, (cx - pic.width // 2, H - pic.height))


def placeholder(d: ImageDraw.ImageDraw, who: str, cfg: dict, speaking: bool) -> None:
    """立ち絵の画像がないときの仮の枠。"""
    left = cfg[who].get("position") == "left"
    x0 = 20 if left else W - 300
    lift = 0 if speaking else 14
    box = (x0, 806 + lift, x0 + 280, 1060)
    col = COLORS[who] if speaking else tuple(c // 3 for c in COLORS[who])
    d.rounded_rectangle(box, 40, fill=col)
    d.text((x0 + 140, 930 + lift), cfg[who].get("name", who), font=font(48, "Bold"),
           fill=(255, 255, 255) if speaking else (150, 150, 150), anchor="mm")


def subtitle(d: ImageDraw.ImageDraw, ln: Line) -> None:
    box = (320, 816, 1600, 1056)
    d.rounded_rectangle(box, 28, fill=(16, 18, 28), outline=COLORS[ln.who], width=6)
    f = font(54, "Bold")
    rows = wrap(d, ln.text, f, box[2] - box[0] - 100)[:3]
    lh = 70
    y = (box[1] + box[3]) / 2 - lh * len(rows) / 2
    for r in rows:
        draw_center(d, y, r, f, (255, 255, 255), box[0], box[2])
        y += lh


TELOP_RIGHT = 1580  # 右の立ち絵(中心 W-165、幅 約290)の髪にかからない位置


def telop(d: ImageDraw.ImageDraw, text: str) -> None:
    size = 40
    while size > 28 and d.textlength(text, font=font(size, "Bold")) > TELOP_RIGHT - 400:
        size -= 2  # 長いテロップは少し小さく
    f = font(size, "Bold")
    w = d.textlength(text, font=f)
    x, y = TELOP_RIGHT - (w + 50), PANEL[3] - 90  # 表示枠の右下、立ち絵の手前
    d.rounded_rectangle((x, y, x + w + 50, y + 66), 12, fill=(255, 214, 60))
    d.text((x + 25, y + 10), text, font=f, fill=(30, 30, 30))


def frame(ln: Line, script: Script, cfg: dict, mat: Path, mouth_open: bool = False) -> Image.Image:
    im = background().copy().convert("RGBA")
    d = ImageDraw.Draw(im)
    show = ln.show or {}
    if "slide" in show:
        slide(d, im, show, script.meta)
    elif "image" in show:
        picture(im, d, show, mat)
    elif "video" in show:
        video_still(im, d, show, mat)
    d.text((40, 22), script.meta.get("title", ""), font=font(32, "Bold"), fill=(200, 205, 225))
    if ln.opts.get("telop"):
        telop(d, str(ln.opts["telop"]))
    for who in ("A", "B"):
        character(im, d, who, cfg, who == ln.who, str(ln.opts.get("face") or "normal"), mouth_open)
    d = ImageDraw.Draw(im)
    subtitle(d, ln)
    return im.convert("RGB")


def run(ep: Path, script: Script) -> Path:
    cfg = load_yaml(SHARED / "characters.yaml")
    mat = latest_stage(ep, "materials") or ep
    out = new_stage(ep, "slides")
    for old in out.glob("line_*.png"):
        old.unlink()
    for ln in script.lines:
        # 口パク用に、話している方の口を閉じた画面と開けた画面の2枚を作る
        frame(ln, script, cfg, mat).save(out / f"line_{ln.idx:03d}.png")
        frame(ln, script, cfg, mat, mouth_open=True).save(out / f"line_{ln.idx:03d}_o.png")
    print(f"画面 {len(script.lines)} 行 × 口の開け閉じ2枚 → {out}")
    return out
