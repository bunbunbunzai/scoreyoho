"""stock/ の README.md・index.json・見本の一覧画像（sheet-*.jpg）を作り直す：python stock/tools/build.py [絵のある場所]

一覧（manifest.py）に書いてある絵を stock/<種類>/<名前>.jpg から読む。絵のある場所を渡したときは、そこから stock/ に写してから作る。
一覧にある絵が1枚でも無いとき、一覧に無い絵が置いてあるときは、何も書かずに止まる。
"""
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as M  # noqa: E402

STOCK = Path(__file__).resolve().parent.parent
FINAL = Path(sys.argv[1]) if len(sys.argv) > 1 else STOCK
FONTS = STOCK.parent / "site" / "fonts"            # サイトと同じ字（Noto Sans JP）
FONT_B, FONT_R = str(FONTS / "NotoSansJP-Bold.otf"), str(FONTS / "NotoSansJP-Regular.otf")
PAPER, INK, MUTED, MIST = (246, 248, 251), (20, 32, 46), (91, 107, 124), (217, 226, 236)
SHEET = {"banners": (3, 520), "columns": (4, 390), "sns": (4, 390), "twins": (5, 310), "icons": (8, 190), "bg": (2, 790), "chara": (5, 310)}   # 列の数・1枚の幅


def fname(name: str) -> str:
    """一覧の名前からファイル名。拡張子の無い名前は JPG（背景の透けた絵は .png まで書いてある）。"""
    return name if "." in name else f"{name}.jpg"


def flat(im: Image.Image) -> Image.Image:
    """背景の透けた絵は、白の上に置いて見せる。"""
    if im.mode == "P" or "A" in im.mode:              # 256色の PNG も、透けている所を持っている
        im = im.convert("RGBA")
    if im.mode != "RGBA":
        return im.convert("RGB")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def sheet(group: str, title: str, rows: list, out: Path) -> None:
    cols, cw = SHEET[group]
    fb, fr, ft = ImageFont.truetype(FONT_B, 17), ImageFont.truetype(FONT_R, 14), ImageFont.truetype(FONT_B, 26)
    cells = []
    for name, use, sport, _tags, _note in rows:
        im = flat(Image.open(STOCK / group / fname(name)))
        th = im.resize((cw, round(im.height * cw / im.width)), Image.LANCZOS)
        cell = Image.new("RGB", (cw, th.height + 52), PAPER)
        cell.paste(th, (0, 0))
        d = ImageDraw.Draw(cell)
        d.rectangle([0, 0, cw - 1, th.height - 1], outline=MIST)
        f, size = fb, 17
        while d.textlength(use, font=f) > cw - 4 and size > 11:      # 長い説明は、枠に収まるまで字を小さくする
            size -= 1
            f = ImageFont.truetype(FONT_B, size)
        d.text((2, th.height + 5), use, fill=INK, font=f)
        d.text((2, th.height + 29), f"{fname(name)}　{M.SPORT_JA[sport]}", fill=MUTED, font=fr)
        cells.append(cell)
    gap, pad, head = 18, 28, 64
    rows_h = [max(c.height for c in cells[r:r + cols]) for r in range(0, len(cells), cols)]   # 段ごとの高さ（縦長の絵がある段だけ高くする）
    W = pad * 2 + cols * cw + (cols - 1) * gap
    H = pad + head + sum(rows_h) + (len(rows_h) - 1) * gap + pad
    s = Image.new("RGB", (W, H), PAPER)
    ImageDraw.Draw(s).text((pad, pad - 4), f"スコア予報　ためてある絵：{title}（{len(cells)}枚）", fill=INK, font=ft)
    for i, c in enumerate(cells):
        r = i // cols
        s.paste(c, (pad + (i % cols) * (cw + gap), pad + head + sum(rows_h[:r]) + r * gap))
    s.save(out, "JPEG", quality=84, optimize=True)
    print(out.name, s.size, f"{out.stat().st_size // 1024}KB")


def main() -> None:
    index, missing = [], []
    for group, _title, _about, rows in M.GROUPS:
        (STOCK / group).mkdir(parents=True, exist_ok=True)
        for name, use, sport, tags, note in rows:
            src = FINAL / group / fname(name)
            if not src.exists():
                missing.append(str(src))
                continue
            if src.resolve() != (STOCK / group / fname(name)).resolve():
                shutil.copyfile(src, STOCK / group / fname(name))
            with Image.open(src) as im:
                w, h = im.size
            index.append({"file": f"{group}/{fname(name)}", "kind": group, "width": w, "height": h,
                          "use": use, "sport": sport, "tags": tags, "note": note})
    if missing:
        sys.exit("絵が無い：\n" + "\n".join(missing))
    extra = sorted(str(p.relative_to(STOCK)) for g, *_ in M.GROUPS for p in (STOCK / g).glob("*")
                   if f"{g}/{p.name}" not in {e["file"] for e in index})
    if extra:
        sys.exit("一覧に無い絵が置いてある：\n" + "\n".join(extra))
    (STOCK / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for group, title, _about, rows in M.GROUPS:
        sheet(group, title, rows, STOCK / f"sheet-{group}.jpg")

    lines = [README_HEAD.format(n=len(index))]
    for group, title, about, rows in M.GROUPS:
        lines.append(f"## {title}（`{group}/`、{len(rows)}枚）\n\n{about}。見本：[sheet-{group}.jpg](sheet-{group}.jpg)\n")
        lines.append("| ファイル | 使いみち | 競技 | 気をつけること |\n|---|---|---|---|")
        for name, use, sport, _tags, note in rows:
            lines.append(f"| `{fname(name)}` | {use} | {M.SPORT_JA[sport]} | {note} |")
        lines.append("")
    lines.append(README_TAIL)
    (STOCK / "README.md").write_text("\n".join(lines), encoding="utf-8")
    total = sum(p.stat().st_size for p in STOCK.rglob("*") if p.is_file())
    print(f"{len(index)} 枚、合計 {total / 1e6:.1f}MB")


README_HEAD = """# ためてある絵（stock）

<!-- このファイルは stock/tools/build.py が作る。直すときは stock/tools/manifest.py（絵の一覧）か build.py（前後の文）を直して、作り直す -->

Codex（パソコンの ChatGPT アプリ）で作りためた、スコア予報の絵です。サイトで使っているのは、双子の絵の一部（下の「キャラクター（双子）の決まり」）と、見出し画像の15枚（表の「気をつけること」に「サイトで使っている」と書いたもの。2026-12-11 から）です。
サイトを作るプログラム（`site/build.py`）はこのフォルダーを見ないので、ここに置いただけではサイトは変わりません。

- 作った日：2026-12-06〜11（全部で {n} 枚）
- 何がどれかは、下の表と `index.json`（プログラムから選ぶとき用。競技と、探すときの言葉が入っている）
- 表の「競技」：「両方」はサッカーとバスケの両方（ボールや会場）が絵に入っている。「問わない」はどちらも入っておらず、どの競技のページにも使える
- 見本の一覧：`sheet-banners.jpg`・`sheet-columns.jpg`・`sheet-sns.jpg`・`sheet-twins.jpg`・`sheet-icons.jpg`・`sheet-bg.jpg`・`sheet-chara.jpg`
- 切り出す前の元の画像（PNG）：パソコンの `ドキュメント\\Codex\\2026-12-04\\new-chat\\stock\\original`（2026-12-11 に作った分は、その中の `1211`）

## 使い方

- **見出し画像**：`banners/ban-<名前>.jpg` を `site/assets/img/ban-<役目>.jpg` に写す（役目はページの名前。どの絵をどの役目に写したかは `tests/test_site.py` の `SITE_BANNERS_FROM_STOCK` に書いてあり、テストが中身の一致を確かめる）。`site/build.py` の `banner("<名前>")` が、
  その絵を見出しの下に出す（webp も自動で作る）。パソコンでは上下の端が7%ずつ切れ、スマホでは右側の7割だけが見える。
- **記事の絵**：`columns/col-<題材>.jpg` を、記事の上の絵と、その記事の共有画像（og:image）に使う。題材は `index.json` の `tags` で探せる。
- **SNS用の下地**：真ん中に文字や図を重ねて使う（`site/og.py` と同じやり方）。
- **キャラクター（双子）**：`twins/` の PNG は背景が透けているので、ページのどこにでも置ける。夜の画面や色のついた場所では、
  紺の線が背景に溶けるので、白いふちを付ける。ページでは CSS の
  `filter: drop-shadow(2px 0 0 #fff) drop-shadow(-2px 0 0 #fff) drop-shadow(0 2px 0 #fff) drop-shadow(0 -2px 0 #fff)`、
  画像に焼き込むなら `stock/tools/cutout.py` の「白いふち」。
- **アイコン**：`icons/<名前>.png` は 256×256 の背景の透けた PNG（天気と競技・サイトの小さな印）。見出しの横や表の中に、24〜48px くらいで置く。
- **背景**：`bg/` の絵は、ページの区切りや画面いっぱいの地に敷く（主題は無い）。`bg-isobar` は並べて敷きつめられる。
- 使った絵は、ここから消さなくてよい（同じ絵を別の記事でも使う）。

## 絵柄の決まり

- 「天気予報 × スポーツ」。天気図の等圧線・前線の記号・晴れや雲のマークと、ボール・コート・スタジアムの組み合わせ
- 色：空色 #0b5cad、オレンジ #f26b1d、紙の白 #f6f8fb、紺 #14202e、淡い灰青 #d9e2ec。芝の緑は使わない
- 平面的なイラスト。文字・数字・ロゴ・エンブレム・実在のクラブや選手を思わせるものは入れない。人は後ろ姿か小さなシルエット

## キャラクター（双子）の決まり

- サイトの案内役は、サッカーボールの子とバスケットボールの子の双子（2026-12-07 にユーザーが決めた。`chara/chara-q-tenki.jpg` がもと）
- 2人とも、おもちのようにやわらかい丸い体（真ん丸ではなく、下が少し広い）。手足はごく短い。線は細い紺（#14202e）
- 顔：小さな点の目を、低めに、左右を離して置く。口はごく小さい。ほほに丸い赤み。まゆ毛は無い
- 目印は頭のてっぺんの「しるし」だけ。天気予報の雨つぶと太陽
  - サッカーボールの子：白い体に紺の五角形。足は青、手は白。頭に青い雨つぶ
  - バスケットボールの子：オレンジ（#f26b1d）の体に紺の線。足は白、手はオレンジ。頭にオレンジの太陽
- しるしは気持ちに合わせて少し動く（うれしいときはぴんと立ち、かなしいときは少ししおれる）
- 小道具は持たない（傘・旗・ボールなど）。文字・数字・記号（！・？・ハートなど）・ロゴは入れない。地面の影も描かない
  - ただし「場面」の絵（2026-12-11 に足した `twins-cheer` 〜 `twins-news` の12枚）は、場面を伝えるための小道具（傘・天気図・望遠鏡・トロフィー・工具・棒グラフなど）を持つ。小道具の色もサイトの色の中で描いた
- 名前：サッカーボールの子は**キック**、バスケットボールの子は**ダンク**（2026-12-11 にユーザーが決めた）
- 性格・口ぐせ・好きなものなどの設定は `site/characters.py`（サイトの /twins/ のページはここから作る）。キックは心配性でていねい、ダンクは楽天家で元気。絵の表情や場面も、この設定に合わせる
- サイトで使っているところ（2026-12-11 から）：トップのあいさつ（`twins-wave`）、試合ページの結果（的中は `-happy`、外れは `-sad`。
  サッカーの試合はサッカーボールの子）、「はじめての方へ」の紹介（`twins-pair`）、見つからないページ（`twins-lost`）
- サイトに出す絵は `site/assets/img/<名前>.png` に置く（下の「作り足すとき」の4）。ページへの出し方は `site/twins.py`
"""

README_TAIL = """## 作り足すとき

パソコンの ChatGPT アプリ（Codex）の、プロジェクト「スコア予報」の会話「イラスト作成依頼」に続けて頼むと、タッチがそろう。
頼むときに書くこと：

- 上の「絵柄の決まり」
- 大きさ：見出し画像は 2172×724（主題は右側6割、左4割は余白。上下の端にも余白）。記事の絵は 1730×909（主題は真ん中）。正方形は 1254×1254
- 双子の絵：上の「キャラクター（双子）の決まり」と、「基本の絵（twins-pair・twin-soccer・twin-basket）とまったく同じ2人で」と書き、正方形 1254×1254、背景は透明（透過PNG）、影や地面は無し
- 「切り出し・縮小は不要。PNG のまま、作業フォルダーの `stock\\original` に、指定のファイル名で保存」
- 「保存したあと、確かめるためにパソコンの画面を操作しないでください」（書かないと、Codex がパソコンの操作の許可を求めて止まることがある）
- アイコン：「1枚の正方形（透過PNG）に、横4列×縦3段で12個。マスの線は描かず、十分に離す。同じ大きさ・同じ線の太さ」と書き、左上から順に名前を並べる
- 1回に頼むのは10〜14枚まで（1回あたり10〜20分かかる。Codex が JS の道具を使うときに「一度だけ許可」の確認が出ることがある）

できた PNG は、パソコンの `ドキュメント\\Codex\\<日付>\\<会話の名前>\\stock\\original` に入る。取り込んでから、次の順で足す。

1. 切り出す（どれも JPG・品質85 で保存される）
   - 見出し画像：`python stock/tools/cut.py <元.png> stock/banners/ban-<名前>.jpg 1600 580 1.0`（最後の数は左右の寄せ。1.0＝右寄せ、0.5＝真ん中）
   - 記事の絵：`python stock/tools/autoframe.py <元.png> stock/columns/col-<題材>.jpg 1200 630`（主題のまわりに余白を残して切る。numpy が要る）
   - SNS用：`python stock/tools/cut.py <元.png> stock/sns/<名前>.jpg 1200 630`（正方形は `1080 1080`、X のヘッダーは `1500 500`）
   - 双子：`python stock/tools/cutout.py <元.png> stock/twins/<名前>.png`（背景を透明にして 1024×1024 にそろえる。numpy が要る）
   - アイコン：`python stock/tools/split.py <元.png> stock/icons <名前1> <名前2> ...`（すき間で区切って、左上から順に 256×256 の透過 PNG にする）
   - 背景：`python stock/tools/cut.py <元.png> stock/bg/<名前>.jpg 1920 640`（地紋の正方形は `1024 1024`）
2. 見出し画像は、サイトでの見え方（パソコンとスマホ）を見る：`python stock/tools/site_view.py <確認用.jpg> stock/banners/ban-<名前>.jpg`
3. `stock/tools/manifest.py` に1行足して、`python stock/tools/build.py` を動かす（この README・`index.json`・見本の一覧が作り直される）
4. 双子の絵をサイトに出すときは、`python stock/tools/sitetwin.py <元.png> site/assets/img/<名前>.png`（絵のある部分だけに切りつめ、長い辺を640pxにする）。ページには `site/twins.py` の `img(名前, 表示の幅)` で出す
"""

if __name__ == "__main__":
    main()
