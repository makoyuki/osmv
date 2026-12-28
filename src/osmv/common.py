"""台本・設定の読み込みと、日付付きフォルダの扱い。"""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# 作業フォルダ(shared/ と episodes/ がある場所)。環境変数 OSMV_HOME、なければ今いるフォルダ
ROOT = Path(os.environ.get("OSMV_HOME") or Path.cwd()).resolve()
SHARED = ROOT / "shared"
EPISODES = ROOT / "episodes"
# Irodori-TTS-Server(OpenAI 互換の音声合成 API)の場所
TTS_URL = os.environ.get("OSMV_TTS_URL", "http://127.0.0.1:8088").rstrip("/")

DATE_DIR = re.compile(r"^(\d{8})_(.+)$")


def today() -> str:
    return dt.date.today().strftime("%Y%m%d")


def find_episode(name: str) -> Path:
    p = Path(name)
    if p.is_dir():
        return p.resolve()
    if not EPISODES.is_dir():
        raise SystemExit(f"episodes/ がありません: {ROOT}(OSMV_HOME を作業フォルダにしてください)")
    hits = sorted(d for d in EPISODES.iterdir() if d.is_dir() and name in d.name)
    if not hits:
        raise SystemExit(f"エピソードが見つかりません: {name}")
    return hits[-1]


def latest_stage(ep: Path, stage: str) -> Path | None:
    """その段階の一番新しい日付フォルダ(なければ None)。"""
    cands = sorted(d for d in ep.iterdir()
                   if d.is_dir() and (m := DATE_DIR.match(d.name)) and m.group(2) == stage)
    return cands[-1] if cands else None


def new_stage(ep: Path, stage: str) -> Path:
    """今日の日付のフォルダ(同じ日は上書き)。"""
    d = ep / f"{today()}_{stage}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_yaml(p: Path):
    return yaml.safe_load(p.read_text(encoding="utf-8"))


@dataclass
class Line:
    scene: str
    idx: int          # 動画全体での通し番号(1始まり)
    who: str
    text: str
    opts: dict
    show: dict | None  # この行で表示するもの(場面の show を引き継いだ結果)
    chapter: str | None = None  # 場面の最初の行だけ
    sign: str | None = None     # 場面の前に出す看板の文字(場面の最初の行だけ)


@dataclass
class Script:
    path: Path
    meta: dict
    lines: list[Line] = field(default_factory=list)


def load_script(path: Path) -> Script:
    data = load_yaml(path)
    if data.get("format") != "osmv-script/1":
        raise SystemExit(f"format が osmv-script/1 ではありません: {path}")
    sc = Script(path=path, meta={k: v for k, v in data.items() if k != "scenes"})
    n = 0
    for scene in data["scenes"]:
        cur = scene.get("show")
        first = True
        for raw in scene.get("lines") or []:
            who = next(k for k in raw if k in ("A", "B"))
            opts = {k: v for k, v in raw.items() if k != who}
            if "show" in opts:
                cur = opts["show"]  # 行の show は、その場面の終わりまで引き継ぐ
            n += 1
            sc.lines.append(Line(scene=scene["id"], idx=n, who=who, text=str(raw[who]),
                                 opts=opts, show=cur,
                                 chapter=scene.get("chapter") if first else None,
                                 sign=str(scene["sign"]) if first and scene.get("sign") else None))
            first = False
    return sc


def load_dict() -> list[tuple[str, str]]:
    d = load_yaml(SHARED / "dict.yaml") or {}
    return sorted(((str(k), str(v)) for k, v in d.items()), key=lambda kv: -len(kv[0]))


def apply_dict(text: str, entries: list[tuple[str, str]]) -> str:
    """長い言葉から先に置き換える(置き換えた所は二重に置き換えない)。"""
    out, i = [], 0
    while i < len(text):
        for k, v in entries:
            if text.startswith(k, i):
                out.append(v)
                i += len(k)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)
