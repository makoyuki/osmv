"""台本と説明欄が決まり(shared/rules.yaml)に合っているか、画面の文字が枠に収まるかを確かめる。"""
from __future__ import annotations

from PIL import Image, ImageDraw

from .common import SHARED, Script, load_yaml
from .render import PANEL, font


def ng_words(text: str, allow: list[str]) -> list[str]:
    rules = load_yaml(SHARED / "rules.yaml")["ng_words"]
    return [f"「{w}」: {why}" for w, why in rules.items() if w in text and w not in allow]


def _strings(v) -> list[str]:
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return [str(v)] if v is not None else []


def _overflow(show: dict) -> list[str]:
    """箇条書き・題名の画面は折り返さないので、枠からはみ出す文字を見つける。"""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    x0, y0, x1, y1 = PANEL
    kind, todo, out = show.get("slide"), [], []
    if kind == "bullets":
        items = show.get("items", [])
        todo = [(show.get("heading", ""), font(72, "Heavy"), x1 - x0 - 110)]
        todo += [("・" + str(i), font(48), x1 - x0 - 130) for i in items]
        if y0 + 180 + 80 * len(items) > y1:
            out.append(f"箇条書きが多すぎて枠の下にはみ出す({len(items)} 個)")
    elif kind == "title":
        todo = [(show.get("heading", ""), font(104, "Heavy"), x1 - x0 - 80),
                (show.get("sub", ""), font(64, "Bold"), x1 - x0 - 80)]
    elif kind == "ending":
        todo = [(show.get("sub", ""), font(48, "Bold"), x1 - x0 - 80)]
        todo += [(h, font(84, "Heavy"), x1 - x0 - 80) for h in str(show.get("heading") or "").split("\n")]
    for text, f, width in todo:
        over = d.textlength(str(text), font=f) - width
        if over > 0:
            out.append(f"画面の文字が枠より {over:.0f}px 長い: {text}")
    return out


def script_errors(script: Script) -> list[str]:
    allow = script.meta.get("allow_words") or []
    errs: list[str] = []

    def add(where: str, msgs: list[str]) -> None:
        errs.extend(f"{where}: {m}" for m in msgs)

    for key in ("title", "series", "description", "info_as_of"):
        add(key, ng_words(str(script.meta.get(key) or ""), allow))
    seen: list[dict] = []
    for ln in script.lines:
        add(f"{ln.idx} 行目", ng_words("\n".join([ln.text, str(ln.opts.get("telop") or "")]), allow))
        if ln.show and "video" in ln.show:
            if ln.opts.get("telop"):
                add(f"{ln.idx} 行目", ["録画の場面ではテロップが録画に隠れる。show の caption を使う"])
            if ln.show.get("fit", "lines") != "lines":
                add(f"{ln.idx} 行目", ["録画の fit: video はまだ使えない(セリフの長さに合わせる lines だけ)"])
        if ln.chapter:
            add(f"場面 {ln.scene} の見出し", ng_words(ln.chapter, allow))
        if ln.sign:
            add(f"場面 {ln.scene} の看板", ng_words(ln.sign, allow))
        if ln.show and ln.show not in seen:
            seen.append(ln.show)
            add(f"場面 {ln.scene} の画面", ng_words("\n".join(_strings(ln.show)), allow) + _overflow(ln.show))
    return errs


def run(script: Script, stop: bool = True) -> None:
    errs = script_errors(script)
    if not errs:
        print("決まりの確認: 問題なし")
        return
    print(f"決まりの確認: {len(errs)} 件\n" + "\n".join("  ✗ " + e for e in errs))
    if stop:
        raise SystemExit("直してからもう一度実行してください(決まりは shared/rules.yaml)")
