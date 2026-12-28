"""台本(YAML)を、人が読んで直しやすい確認シート(Markdown)に書き出す。

シートのセリフを直接書き換えてもらい、その差分を台本に戻す使い方を想定している。
"""
from __future__ import annotations

from pathlib import Path

from .common import SHARED, Script, load_yaml


def describe_show(show: dict | None) -> str:
    if not show:
        return ""
    if "slide" in show:
        kind = show["slide"]
        if kind == "title":
            return f"タイトル「{show.get('heading', '')}」{show.get('sub', '')}"
        if kind == "bullets":
            items = " / ".join(str(i) for i in show.get("items", []))
            return f"箇条書き「{show.get('heading', '')}」: {items}"
        if kind == "oscard":
            return f"OSカード: {show.get('name', '')}(現在: {show.get('status', '?')})"
        if kind == "ending":
            return "エンディング"
        return f"スライド {kind}"
    if "image" in show:
        return f"画像 {show['image']}" + (f"「{show['caption']}」" if show.get("caption") else "")
    if "video" in show:
        return f"録画 {show['video']} {show.get('start', 0)}〜{show.get('end', '')}秒"
    return str(show)


def run(ep: Path, script: Script, script_dir: Path) -> Path:
    cfg = load_yaml(SHARED / "characters.yaml")
    names = {k: cfg[k].get("name", k) for k in ("A", "B")}
    total_chars = sum(len(ln.text) for ln in script.lines)
    out = [f"# 台本確認シート: {script.meta.get('title', '')}", "",
           f"- もとの台本: `{script.path.relative_to(ep.parent.parent)}`",
           f"- セリフ {len(script.lines)} 行、{total_chars} 文字(目安 約{total_chars / 300:.1f}分)",
           "- セリフはこのシートの上で直接書き換えてかまいません。行を足す・消す・入れ替えるのも可。",
           "  「〔〕」の中は画面やメモの説明です。直したいときは〔〕の中に書き込んでください。", ""]
    scene = None
    for ln in script.lines:
        if ln.scene != scene:
            scene = ln.scene
            head = ln.chapter or scene
            out += ["", f"## {head}", ""]
            if ln.sign:
                out += [f"〔看板: {ln.sign}〕", ""]
        prev_show = None
        idx = script.lines.index(ln)
        if idx > 0 and script.lines[idx - 1].scene == ln.scene:
            prev_show = script.lines[idx - 1].show
        if ln.show is not prev_show:
            out += [f"〔画面: {describe_show(ln.show)}〕", ""]
        extra = []
        if ln.opts.get("telop"):
            extra.append(f"テロップ「{ln.opts['telop']}」")
        if ln.opts.get("face") and ln.opts["face"] != "normal":
            extra.append(f"表情 {ln.opts['face']}")
        if ln.opts.get("note"):
            extra.append(f"メモ: {ln.opts['note']}")
        tail = f" 〔{'、'.join(extra)}〕" if extra else ""
        out.append(f"{ln.idx:03d} **{names[ln.who]}**: {ln.text}{tail}  ")
    path = script_dir / "sheet.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"確認シート → {path}")
    return path
