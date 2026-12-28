# osmv

台本(YAML)から、スライドとキャラクター2人の掛け合いで進む解説動画(いわゆる「ゆっくり解説」風)を作るツールです。

- 声は音声合成 [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) の API サーバー(Irodori-TTS-Server)で作り、ffmpeg で軽く加工します
- 画面(スライド、画像、録画、字幕、立ち絵、口パク)は Python(Pillow)で描きます
- 組み立ては ffmpeg です。生成AIは「部品」を作るのに使い、組み立ては普通のプログラムで行うので、同じ台本からは毎回同じ動画ができます
- YouTube の説明欄・チャプター・字幕(SRT)のテキストも一緒に作ります

もとは、マイナーOSの紹介動画を作るために作ったツールです(名前は OS Maniacs Video の略)。キャラクターの絵、声のお手本、BGM などはチャンネル固有のものなので、このリポジトリには入れていません。自分で用意してください。

## 必要なもの

- Python 3.12 以上と [uv](https://docs.astral.sh/uv/)
- 原ノ味角ゴシック(`HaranoAjiGothic-Medium.otf` / `Bold` / `Heavy`)。既定の置き場所は `~/.local/share/fonts/haranoaji/`
- 等幅フォント(オープニングの起動画面用)。既定は `/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf`
- 音声: Irodori-TTS-Server(OpenAI 互換の `/v1/audio/speech`)。GPU のある別のマシンで動かしてかまいません
- ffmpeg は `imageio-ffmpeg` に入っているものを使うので、システムに入れなくても動きます

立ち絵づくり(任意)には、Stable Diffusion WebUI Forge の API と rembg、BGM づくり(任意)には ACE-Step 1.5 の API を使います。

## 設定(環境変数)

| 変数 | 内容 | 既定値 |
|---|---|---|
| `OSMV_HOME` | 作業フォルダ(`shared/` と `episodes/` がある場所) | 今いるフォルダ |
| `OSMV_TTS_URL` | Irodori-TTS-Server の場所 | `http://127.0.0.1:8088` |
| `OSMV_FONT_DIR` | 原ノ味角ゴシックのフォルダ | `~/.local/share/fonts/haranoaji` |
| `OSMV_MONO_FONT` | 等幅フォントのファイル | DejaVu Sans Mono |
| `OSMV_FORGE_URL` | Forge の API(`scripts/inpaint.py`) | `http://127.0.0.1:7860` |

## 試してみる

`example/` に、動作確認用の作業フォルダと短い台本があります。

```bash
git clone https://github.com/makoyuki/osmv.git
cd osmv
cp -r example ~/osmv-work
export OSMV_HOME=~/osmv-work
export OSMV_TTS_URL=http://192.168.x.x:8088
uv run osmv sheet sample    # 確認シート(sheet.md)を書き出す
uv run osmv all sample      # チェック → 声 → 画面 → 動画 → 説明欄
```

できあがった動画は `episodes/20260101_sample/YYYYMMDD_build/preview.mp4` です。立ち絵がないあいだは、名前入りの仮の枠が出ます。

## コマンド

| コマンド | すること |
|---|---|
| `osmv check <回>` | 決まり(`shared/rules.yaml`)に合っているか、画面の文字が枠に収まるかを確かめる |
| `osmv sheet <回>` | 台本を、人が読んで直しやすい確認シート(Markdown)に書き出す |
| `osmv voice <回>` | セリフ1行ずつ音声を作る。変わっていない行は前に作ったものを使う(`--force` で作り直し) |
| `osmv slides <回>` | 1行ごとに、口を閉じた画面と開けた画面の PNG を作る |
| `osmv build <回>` | 音声と画面をつないで MP4 にする。BGM・オープニング・看板・録画を重ね、チャプターと字幕も書き出す |
| `osmv desc <回>` | YouTube の説明欄の文章を作る(build のあと) |
| `osmv all <回>` | check → voice → slides → build → desc |

`<回>` は `episodes/` の下のフォルダ名の一部です。

## 作業フォルダの形

```
作業フォルダ/
  shared/                 … 回をまたいで使うもの
    characters.yaml       … キャラの名前・声・速さ・立ち絵の場所・位置
    characters/A/, B/     … 立ち絵 {表情}_{closed,open}.png(背景透過)
    dict.yaml             … 読み辞書
    rules.yaml            … 使わない言葉(見つけると止まる)
    bgm.yaml, bgm/        … BGM とオープニング
    description.yaml      … 説明欄の定型文
    links.yaml            … 説明欄に載せるリンク
    inpaint.yaml          … scripts/inpaint.py のプロンプト
    templates/            … 台本のひな形
  episodes/
    YYYYMMDD_名前/        … 1本分
      YYYYMMDD_script/    … script.yaml(台本)
      YYYYMMDD_materials/ … 画面写真・録画
      YYYYMMDD_voice/ など … osmv が書き出すもの
```

作業の段階ごとのフォルダには日付を付けます。別の日にやり直すと新しい日付のフォルダができ、古いものは残ります。osmv は、指定がなければ一番新しい日付のフォルダを使います。

## 台本の書き方

```yaml
format: osmv-script/1
title: "動画のタイトル"
bgm: default        # shared/bgm.yaml の名前。none で付けない
scenes:
  - id: os1
    chapter: "チャプターの見出し"
    sign: "1. 看板の文字"           # 場面の前に吊り下げ看板を出す(任意)
    show: {image: screen.png, caption: "画像の説明"}
    lines:
      - A: "セリフ"
        face: smile                 # 表情(characters.yaml の faces)
      - B: "セリフ"
        read: "読みだけ変えたいとき"
        telop: "テロップ"
      - A: "セリフ"
        show: {video: demo.mp4, start: 0, end: 30}   # 録画を流す
```

- 話し手は `A` / `B` と書きます。名前は `characters.yaml` で決めます
- `show` は、その場面の終わりまで引き継ぎます。スライドは `slide: title` / `bullets` / `oscard` / `ending`
- 読み間違いは、辞書(`dict.yaml`)か、その行だけの `read:` で直します
- ひな形は `example/shared/templates/` にあります

## 補助スクリプト(`scripts/`)

| スクリプト | すること |
|---|---|
| `inpaint.py` | Forge で、絵の一部(楕円の範囲)だけを描き直す。表情・口の差分づくり用 |
| `cutout.py` | 立ち絵の背景を rembg(isnet-anime)で抜き、`shared/characters/A・B` に置く |
| `thumbnail.py` | サムネイル(題字、画面写真、2人の立ち絵) |
| `bgm.py` | ACE-Step 1.5 の API で歌なしの曲を作る |
| `transcribe_check.py` | 作った声を faster-whisper で書き起こし、台本と比べる(読み間違い探し) |

## 注意

- 音声合成で人の声をまねるときは、その人の許可を取ってください。声のお手本も、音声合成で作った架空の声にするのが無難です
- 画像生成のモデルには、それぞれ配布の条件(クレジットの表記など)があります。説明欄の定型文(`description.yaml`)に書いておくと、毎回の書き忘れを防げます
- 作った動画を公開するときは、使った素材(画面写真、録画、BGM など)の権利を確かめてください

## ライセンス

MIT License
