"""YouTube の説明欄の文章を組み立てる(台本の description + チャプター + リンク + 定型文)。"""
from __future__ import annotations

from pathlib import Path

from .check import ng_words
from .common import SHARED, Script, latest_stage, load_yaml, new_stage

LIMIT = 5000  # YouTube の説明欄の上限


def compose(ep: Path, script: Script) -> str:
    links, fixed = load_yaml(SHARED / "links.yaml"), load_yaml(SHARED / "description.yaml")
    meta, channel = script.meta, script.meta.get("type") == "channel"
    if not meta.get("description"):
        raise SystemExit("台本の先頭に description:(説明欄の最初の紹介文)を書いてください")
    build = latest_stage(ep, "build")
    if not build or not (build / "chapters.txt").exists():
        raise SystemExit("先に osmv build で動画を作ってください(チャプターの時刻が必要)")
    blocks = [str(meta["description"]).strip()]

    if not channel:  # この回の元ネタ
        rows = []
        for s in meta.get("source") or []:
            if not s.get("book"):
                continue
            book = next((b for b in links["books"] if b["title"] == s["book"]), {})
            rows.append(str(book.get("full") or s["book"]))
            rows += [u for u in (book.get("links") or {}).values() if u]
        if meta.get("info_as_of"):
            rows.append(f"紹介した内容は{meta['info_as_of']}の情報です。")
        if rows:
            blocks.append("\n".join(["▼この回の元ネタ", *rows]))
    blocks.append("▼チャプター\n" + (build / "chapters.txt").read_text(encoding="utf-8").strip())

    circle = links["circle"]
    shops = [f"{s['label']}: {s['url']}" for s in links["shops"] if s["status"] == "active" and s["url"]]
    head = circle.get("heading") or f"{circle['name']} の本"  # 枠の見出し(links.yaml の circle.heading)
    blocks.append("\n".join([f"▼{head}", fixed["doujin_note"], *shops,
                             f"サークルのサイト: {circle['site']}"]))

    # 商業誌は、扱っているOSを紹介した回とチャンネル紹介だけ
    names = {str(ln.show.get("name")) for ln in script.lines if ln.show and ln.show.get("slide") == "oscard"}
    books = [c for c in links["commercial"] if channel or names & set(map(str, c["covers"]))]
    if books:
        note = [] if channel else ["この回で紹介したOSも載っています。"]
        blocks.append("\n".join(["▼商業誌"] + [f"{c['title']}({c['publisher']})\n{c['url']}" for c in books] + note))

    blocks.append("\n".join(["▼この動画の作り方について", *("・" + c for c in fixed["credits"])]))
    blocks.append(" ".join("#" + t for t in fixed["hashtags"] + (meta.get("hashtags") or [])))
    return "\n\n".join(blocks) + "\n"


def run(ep: Path, script: Script) -> Path:
    text = compose(ep, script)
    errs = ng_words(text, script.meta.get("allow_words") or [])
    if len(text) > LIMIT:
        errs.append(f"{len(text)} 文字で、上限の {LIMIT} 文字を超えている")
    if "<" in text or ">" in text:
        errs.append("YouTube の説明欄では < と > が使えない")
    if errs:
        raise SystemExit("説明欄を直してください\n" + "\n".join("  ✗ " + e for e in errs))
    p = new_stage(ep, "description") / "description.txt"
    p.write_text(text, encoding="utf-8")
    print(f"説明欄 {len(text)} 文字 → {p}")
    return p
