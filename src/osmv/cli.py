"""osmv コマンド。

  osmv voice  <エピソード>   セリフの音声を作る(Irodori-TTS-Server、OSMV_TTS_URL)
  osmv slides <エピソード>   1行ごとの画面を作る
  osmv build  <エピソード>   音声と画面をつないで MP4・チャプター・字幕を書き出す
  osmv desc   <エピソード>   YouTube の説明欄の文章を作る(build のあと)
  osmv all    <エピソード>   上の4つを順に
  osmv check  <エピソード>   決まり(shared/rules.yaml)に合っているかだけ確かめる
  osmv sheet  <エピソード>   台本を読みやすい確認シート(sheet.md)に書き出す

<エピソード> は episodes/ の下のフォルダ名の一部(例: sample)。
作業フォルダは環境変数 OSMV_HOME、なければ今いるフォルダ。
"""
from __future__ import annotations

import argparse

from . import build, check, desc, render, sheet, voice
from .common import find_episode, latest_stage, load_script


def main() -> None:
    ap = argparse.ArgumentParser(prog="osmv", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["voice", "slides", "build", "desc", "all", "check", "sheet"])
    ap.add_argument("episode")
    ap.add_argument("--force", action="store_true", help="前に作った音声を使わず作り直す")
    a = ap.parse_args()

    ep = find_episode(a.episode)
    sdir = latest_stage(ep, "script")
    if not sdir or not (sdir / "script.yaml").exists():
        raise SystemExit(f"台本がありません: {ep}/YYYYMMDD_script/script.yaml")
    script = load_script(sdir / "script.yaml")
    print(f"{ep.name}: 台本 {sdir.name}、{len(script.lines)} 行")

    check.run(script, stop=a.command != "sheet")
    if a.command == "check":
        return
    if a.command == "sheet":
        sheet.run(ep, script, sdir)
        return
    if a.command in ("voice", "all"):
        voice.run(ep, script, force=a.force)
    if a.command in ("slides", "all"):
        render.run(ep, script)
    if a.command in ("build", "all"):
        build.run(ep, script)
    if a.command in ("desc", "all"):
        desc.run(ep, script)


if __name__ == "__main__":
    main()
