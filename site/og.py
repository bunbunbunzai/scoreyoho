"""SNSで共有されたときの画像（OGP画像、1200×630）を作る。

- 試合ごと：日付・リーグ・対戦、16通りの確率の図、◎の選択肢と確率、結果（出ていれば）
- サイト共通（/og/default.png）：ロゴと説明、見本の確率の図、キックとダンク
- ページごと（/og/page/…）：ページの題と、そのページの数字（順位予報の確率の棒、答え合わせの数字、その日の試合の勝つ確率）
見た目は画面（style.css の明るい画面）とそろえる：白いカード、ロゴの天気マーク、ホーム＝青・アウェイ＝橙。
図は左端がホームの大差勝ち、真ん中が接戦、右端がアウェイの大差勝ち。◎〇▲を濃く、ほかを薄く描く（トップの小さな図と同じ）。
ふちをなめらかにするため、2倍の大きさで描いてから縮める。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config

HERE = Path(__file__).resolve().parent
FONT_B = HERE / "fonts" / "NotoSansJP-Bold.otf"
FONT_R = HERE / "fonts" / "NotoSansJP-Regular.otf"
TWINS = HERE / "assets" / "img" / "twins-pair.png"
W, H = 1200, 630
S = 2                                   # 描くときの倍率
X0, X1 = 84, W - 84
# 色は style.css の明るい画面の変数と同じ（--paper・--card・--ink・--muted・--mist・--tint・--sky・--track・--sun・--orange）
PAPER = (243, 247, 252)
CARD = (255, 255, 255)
INK = (16, 39, 65)
MUTED = (88, 108, 130)
MIST = (223, 232, 241)
TINT = (234, 244, 255)
SKY = (8, 103, 209)
TRACK = (38, 130, 237)
SUN = (255, 140, 61)
ORANGE = (217, 90, 13)
# 既定の画像の図に使う見本（ホームが3点ほど上回る見込み・ばらつき12のときの16通りの確率と◎〇▲）
SAMPLE_PROBS = [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
SAMPLE_MARKS = {"◎": 1, "〇": 4, "▲": 9}
_fonts: dict = {}


def _tint(c: tuple[int, int, int], t: float = 0.72) -> tuple[int, ...]:
    """c を白へ t だけ寄せた色（薄い棒）。"""
    return tuple(round(a * (1 - t) + b * t) for a, b in zip(c, CARD))


def font(size: float, bold: bool = True):
    k = (round(size), bold)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(str(FONT_B if bold else FONT_R), k[0])
    return _fonts[k]


class Canvas:
    """1200×630 の座標で描く紙（中では S 倍の大きさ）。"""

    def __init__(self) -> None:
        self.im = Image.new("RGB", (W * S, H * S), PAPER)
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def _b(box) -> tuple:
        return tuple(round(v * S) for v in box)

    def text(self, x: float, y: float, t: str, size: float, fill=INK, bold: bool = True, anchor: str = "ls") -> None:
        self.d.text((x * S, y * S), t, font=font(size * S, bold), fill=fill, anchor=anchor)

    def tw(self, t: str, size: float, bold: bool = True) -> float:
        return self.d.textlength(t, font=font(size * S, bold)) / S

    def fit(self, t: str, size: float, maxw: float, bold: bool = True, least: float = 18) -> float:
        """maxw に収まるまで字を小さくした大きさ。"""
        while size > least and self.tw(t, size, bold) > maxw:
            size -= 2
        return size

    def box(self, box, fill=None, outline=None, width: float = 0, r: float = 0) -> None:
        self.d.rounded_rectangle(self._b(box), radius=round(r * S), fill=fill, outline=outline, width=round(width * S))

    def oval(self, box, fill=None, outline=None, width: float = 0) -> None:
        self.d.ellipse(self._b(box), fill=fill, outline=outline, width=round(width * S))

    def line(self, pts, fill, width: float) -> None:
        self.d.line(self._b(pts), fill=fill, width=round(width * S))

    def paste(self, path: Path, x: float, y: float, w: float) -> None:
        """絵を、幅 w で (x, y) を左上に貼る。絵が無ければ何もしない。"""
        try:
            pic = Image.open(path).convert("RGBA")
        except OSError:
            return
        pic = pic.resize((round(w * S), round(w * S * pic.height / pic.width)), Image.LANCZOS)
        self.im.paste(pic, (round(x * S), round(y * S)), pic)

    def save(self, out: Path) -> None:
        out.parent.mkdir(parents=True, exist_ok=True)
        im = self.im.resize((W, H), Image.LANCZOS)
        # 色の数を256にしぼる（平らな色の絵なので見た目はほぼ同じで、ファイルが3分の1ほどになる）
        im.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, "PNG", optimize=True)


def _mark(c: Canvas, x: float, y: float, s: float) -> None:
    """ロゴの天気マーク（晴れときどきくもり。ui.logo_mark と同じ形）。s は一辺の大きさ。"""
    k = s / 36
    sun_line, sun_fill, cloud_line, cloud_fill = (255, 144, 26), (255, 174, 35), (64, 143, 225), (237, 248, 255)
    p = lambda vx, vy: (x + vx * k, y + vy * k)   # noqa: E731
    for (ax, ay), (bx, by) in (((14, 1), (14, 4)), ((1, 14), (4, 14)), ((24, 14), (27, 14)), ((4.8, 4.8), (6.8, 6.8)),
                               ((4.8, 23.2), (6.8, 21.2)), ((21.2, 6.8), (23.2, 4.8))):
        c.line(p(ax, ay) + p(bx, by), sun_line, 2.3 * k)
        for ex, ey in ((ax, ay), (bx, by)):          # 線の端を丸く
            c.oval(p(ex - 1.15, ey - 1.15) + p(ex + 1.15, ey + 1.15), fill=sun_line)
    c.oval(p(6.15, 6.15) + p(21.85, 21.85), fill=sun_line)
    c.oval(p(8.45, 8.45) + p(19.55, 19.55), fill=sun_fill)
    # 雲：3つの円と下の四角を重ねる。先にふちの色で少し大きく、あとから中の色で少し小さく描く
    parts = ((13, 24.5, 5.5), (21.5, 21.5, 8), (29.1, 25, 5))
    for grow, col in ((1.1, cloud_line), (-1.1, cloud_fill)):
        for cx, cy, r in parts:
            c.oval(p(cx - r - grow, cy - r - grow) + p(cx + r + grow, cy + r + grow), fill=col)
        c.box(p(13, 24) + p(29.1, 30 + grow), fill=col)


def mark_image(size: int, bg: tuple | None = None, pad: float = 0.0):
    """ロゴの天気マークだけの、size×size の画像（タブやホーム画面のアイコン用）。bg が None なら背景は透明。pad は余白の割合。"""
    k = 8                                        # 大きく描いてから縮める（縁をなめらかにする）
    c = Canvas.__new__(Canvas)
    c.im = Image.new("RGBA", (size * k, size * k), bg + (255,) if bg else (0, 0, 0, 0))
    c.d = ImageDraw.Draw(c.im)
    n = size * k / S                             # Canvas の座標での一辺
    s = n * (1 - 2 * pad)
    _mark(c, n * pad, n * pad + s * 2.3 / 36, s)     # マークは 36×36 の上から 31 ほどに描いてあるので、少し下げて真ん中に
    return c.im.resize((size, size), Image.LANCZOS)


def _name(c: Canvas, x: float, y: float, size: float) -> float:
    """サイト名（「予報」だけ青。画面のロゴと同じ）。y は字の真ん中。右端の位置を返す。"""
    n = config.SITE_NAME
    head, tail = (n[:-2], n[-2:]) if n.endswith("予報") else (n, "")
    c.text(x, y, head, size, INK, anchor="lm")
    x += c.tw(head, size)
    if tail:
        c.text(x, y, tail, size, SKY, anchor="lm")
        x += c.tw(tail, size)
    return x


def _frame(label: str = "") -> Canvas:
    """白いカードと、左上のロゴ、右上のしるし（label）、右下のドメイン。"""
    c = Canvas()
    c.box((28, 28, W - 28, H - 28), fill=CARD, outline=MIST, width=2, r=30)
    _mark(c, X0, 62, 56)
    _name(c, X0 + 66, 91, 38)
    if label:
        w = c.tw(label, 24) + 44
        c.box((X1 - w, 68, X1, 114), fill=TINT, r=23)
        c.text(X1 - w / 2, 91, label, 24, SKY, anchor="mm")
    c.text(X1, 556, config.DOMAIN.removeprefix("www."), 24, MUTED, bold=False, anchor="rm")
    return c


def _chart(c: Canvas, y: float, h: float, probs: list[int], marks: dict, x0: float = X0, x1: float = X1) -> None:
    """16通りの確率の図。棒の高さは、いちばん高い確率を h とした割合。"""
    marked = set(marks.values())
    gap, mid = 9, 26
    bw = (x1 - x0 - 14 * gap - mid) / 16
    top = max(probs) or 1
    x = float(x0)
    for i, no in enumerate(list(range(8, 0, -1)) + list(range(9, 17))):
        if i == 8:                                   # ホームの1～3点差とアウェイの1～3点差のあいだ（0点差）に線
            cx = x - gap + mid / 2
            c.line((cx, y - 8, cx, y + h), MIST, 3)
            x += mid - gap
        bh = max(5, probs[no - 1] / top * h)
        col = TRACK if no <= 8 else SUN
        c.box((x, y + h - bh, x + bw, y + h + 6), fill=col if no in marked else _tint(col), r=6)
        x += bw + gap
    c.box((x0, y + h, x1, y + h + 8), fill=CARD)     # 棒の下の丸みを隠す
    c.line((x0, y + h + 1, x1, y + h + 1), MIST, 2)


def _wrap(c: Canvas, text: str, size: float, maxw: float, max_lines: int, least: float) -> tuple[float, list[str]]:
    """maxw の幅・max_lines 行に収まるよう、字を小さくしながら折り返す。収まらなければ最後を「…」にする。"""
    close = "、。）」』・：！？ー"
    while True:
        lines, cur = [], ""
        for ch in text:
            if cur and c.tw(cur + ch, size) > maxw and ch not in close:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
        if len(lines) <= max_lines or size <= least:
            break
        size -= 2
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return size, lines


def _game_image(out: Path, date_txt: str, league: str, home: str, away: str, top_label: str, top_pct: int,
                result: str | None, probs: list[int] | None, marks: dict | None) -> None:
    c = _frame(league)
    c.text(X0, 172, date_txt, 28, MUTED, bold=False, anchor="lm")
    # 対戦（ホームは青、アウェイは橙。図の色と同じ）。入りきらなければ字を小さくする
    size = 84
    while size > 40 and c.tw(home, size) + c.tw(away, size) + c.tw("vs", size * 0.42, False) + 52 > X1 - X0:
        size -= 4
    x = float(X0)
    for text, sz, col, bold in ((home, size, SKY, True), ("vs", size * 0.42, MUTED, False), (away, size, ORANGE, True)):
        c.text(x, 278, text, sz, col, bold=bold)
        x += c.tw(text, sz, bold) + 26
    if probs:
        _chart(c, 314, 112, probs, marks or {})
    # ◎ の選択肢と確率
    c.text(X0, 494, "◎", 40, SKY)
    sz = c.fit(top_label, 40, 700)
    c.text(X0 + 54, 494, top_label, sz)
    c.text(X0 + 54 + c.tw(top_label, sz) + 20, 494, f"{top_pct}%", 40, SKY)
    # 結果（的中は橙の地）。まだなら案内
    if result:
        txt = f"結果　{result}"
        sz = c.fit(txt, 27, 640)
        box = (X0, 528, X0 + c.tw(txt, sz) + 44, 582)
        hit = "的中" in result
        c.box(box, fill=SUN if hit else PAPER, outline=None if hit else MIST, width=2, r=27)
        c.text(X0 + 22, 555, txt, sz, INK, anchor="lm")
    else:
        c.text(X0, 556, "16通りの点差の確率を公開中", 26, MUTED, bold=False, anchor="lm")
    c.save(out)


def _site_image(out: Path, title: str, lines: list[str]) -> None:
    c = Canvas()
    c.box((28, 28, W - 28, H - 28), fill=CARD, outline=MIST, width=2, r=30)
    _mark(c, X0, 66, 96)
    _name(c, X0 + 112, 116, 76)
    c.text(X0, 244, title, c.fit(title, 46, X1 - X0))
    y = 298
    for ln in lines[:2]:
        c.text(X0, y, ln, c.fit(ln, 28, X1 - X0, False), MUTED, bold=False)
        y += 44
    _chart(c, 400, 124, SAMPLE_PROBS, SAMPLE_MARKS, x1=X0 + 640)
    c.paste(TWINS, X1 - 330, 384, 330)
    c.text(X0, 566, config.DOMAIN.removeprefix("www."), 24, MUTED, bold=False, anchor="lm")
    c.save(out)


def _bars(c: Canvas, y: float, head: str, bars: list[tuple[str, float]]) -> None:
    """名前・棒・％の行（順位予報の上位など）。bars は（名前, ％）で、多くて5行。"""
    bars = bars[:5]
    if head:
        c.text(X0, y, head, 24, MUTED, bold=False, anchor="lm")
        y += 26
    row = min(50.0, (526 - y) / max(len(bars), 1))
    namew = min(300.0, max(c.tw(n, 28) for n, _ in bars) + 24)
    bx0, bx1 = X0 + namew, X1 - 120
    top = max(max(p for _, p in bars), 1)
    for i, (name, pct) in enumerate(bars):
        cy = y + row * i + row / 2
        c.text(X0, cy, name, c.fit(name, 28, namew - 16), INK, anchor="lm")
        c.box((bx0, cy - 11, bx1, cy + 11), fill=TINT, r=11)
        c.box((bx0, cy - 11, bx0 + max(22, (bx1 - bx0) * pct / top), cy + 11), fill=TRACK if i == 0 else _tint(TRACK, 0.45), r=11)
        c.text(X1, cy, f"{pct:.0f}%" if pct >= 10 else f"{pct:.1f}%", 30, SKY if i == 0 else INK, anchor="rm")


def _stats(c: Canvas, y: float, stats: list[tuple[str, str]]) -> None:
    """数字のタイル（答え合わせなど）。stats は（見出し, 数字）で、多くて4つ。"""
    stats = stats[:4]
    gap = 20
    w = (X1 - X0 - gap * (len(stats) - 1)) / len(stats)
    for i, (label, value) in enumerate(stats):
        x = X0 + (w + gap) * i
        c.box((x, y, x + w, y + 170), fill=PAPER, outline=MIST, width=2, r=20)
        c.text(x + w / 2, y + 48, label, c.fit(label, 26, w - 28, False), MUTED, bold=False, anchor="mm")
        c.text(x + w / 2, y + 112, value, c.fit(value, 60, w - 28), SKY if i == 0 else INK, anchor="mm")


def _games(c: Canvas, y: float, games: list[tuple[str, int | None, str, int | None]], more: int) -> None:
    """その日の試合の行：ホーム・勝つ確率の帯・アウェイ。games は（ホーム, ％, アウェイ, ％）で、多くて4行。％が無ければ「vs」。"""
    games = games[:4]
    row = 56
    namew = 230
    bx0, bx1 = X0 + namew + 84, X1 - namew - 84
    for i, (home, hp, away, ap) in enumerate(games):
        cy = y + row * i + row / 2
        c.text(X0 + namew, cy, home, c.fit(home, 30, namew), INK, anchor="rm")
        c.text(X1 - namew, cy, away, c.fit(away, 30, namew), INK, anchor="lm")
        if hp is None or ap is None:
            c.text((bx0 + bx1) / 2, cy, "vs", 24, MUTED, bold=False, anchor="mm")
            continue
        c.text(bx0 - 14, cy, f"{hp}%", 28, SKY, anchor="rm")
        c.text(bx1 + 14, cy, f"{ap}%", 28, ORANGE, anchor="lm")
        tot = max(hp + ap, 1)
        draw = 100 - hp - ap if hp + ap < 100 else 0        # サッカーの引き分けは、あいだの灰色
        full = bx1 - bx0
        hx = bx0 + full * hp / 100
        ax = bx1 - full * ap / 100
        if not draw:
            hx = ax = bx0 + full * hp / tot
        c.box((bx0, cy - 9, bx1, cy + 9), fill=(159, 177, 197), r=9)
        c.box((bx0, cy - 9, hx - 2, cy + 9), fill=TRACK, r=9)
        c.box((ax + 2, cy - 9, bx1, cy + 9), fill=SUN, r=9)
    if more > 0:
        c.text(X0, y + row * len(games) + 24, f"ほか{more}試合", 24, MUTED, bold=False, anchor="lm")


def _page_image(out: Path, label: str, title: str, sub: str, bars_head: str, bars: tuple, stats: tuple, games: tuple, more: int) -> None:
    c = _frame(label)
    if not (bars or stats or games):                # 題だけのカード：題を大きく、右下にキックとダンク
        size, lines = _wrap(c, title, 62, X1 - X0, 3, 40)
        y = 214 if len(lines) < 3 else 196
        for ln in lines:
            c.text(X0, y, ln, size)
            y += size * 1.36
        if sub:
            c.text(X0, y + 6, sub, c.fit(sub, 28, X1 - X0 - 300, False), MUTED, bold=False)
        c.paste(TWINS, X1 - 250, 456, 250)
        c.box((X1 - 260, 540, X1, 572), fill=CARD)   # ドメインは左下へ（絵と重ねない）
        c.paste(TWINS, X1 - 250, 456, 250)
        c.text(X0, 556, config.DOMAIN.removeprefix("www."), 24, MUTED, bold=False, anchor="lm")
        c.save(out)
        return
    size, lines = _wrap(c, title, 54, X1 - X0, 2, 36)
    y = 196
    for ln in lines:
        c.text(X0, y, ln, size)
        y += size * 1.32
    y -= size * 1.32
    if sub:
        y += 44
        c.text(X0, y, sub, c.fit(sub, 26, X1 - X0, False), MUTED, bold=False)
    y += 30
    if bars:
        _bars(c, y + 8, bars_head, list(bars))
    elif stats:
        _stats(c, max(y, 330), list(stats))
    else:
        _games(c, y, list(games), more)
    c.save(out)


_SIG = ""


def _sig() -> str:
    """このファイル（絵の描き方）と、絵に使う設定・絵が変わったら作り置きを使わない。"""
    global _SIG
    if not _SIG:
        import imgutil
        _SIG = "|".join([imgutil.file_sig(Path(__file__).resolve()), imgutil.file_sig(TWINS), config.SITE_NAME, config.HEADER_SUB,
                         config.DOMAIN])
    return _SIG


def game_image(out: Path, date_txt: str, league: str, home: str, away: str, top_label: str, top_pct: int,
               result: str | None, probs: list[int] | None = None, marks: dict | None = None) -> None:
    """試合の共有画像（1200×630）。probs・marks があれば16通りの確率の図も描く。"""
    import imgutil
    key = ("game", _sig(), date_txt, league, home, away, top_label, top_pct, result, tuple(probs or ()),
           tuple(sorted((marks or {}).items())))
    imgutil.cached(out, key, lambda o: _game_image(o, date_txt, league, home, away, top_label, top_pct, result, probs, marks))


def site_image(out: Path, title: str, lines: list[str]) -> None:
    """サイト共通の共有画像（1200×630）。"""
    import imgutil
    imgutil.cached(out, ("site", _sig(), title, tuple(lines)), lambda o: _site_image(o, title, lines))


def page_image(out: Path, label: str, title: str, sub: str = "", bars_head: str = "", bars: list | None = None,
               stats: list | None = None, games: list | None = None, more: int = 0) -> None:
    """ページの共有画像（1200×630）。label は右上のしるし、title は題、sub は題の下のひとこと。
    bars（名前と％の棒）・stats（数字のタイル）・games（その日の試合）のどれか1つを描く。どれも無ければ題だけのカード。"""
    import imgutil
    b, s, g = tuple(map(tuple, bars or ())), tuple(map(tuple, stats or ())), tuple(map(tuple, games or ()))
    imgutil.cached(out, ("page", _sig(), label, title, sub, bars_head, b, s, g, more),
                   lambda o: _page_image(o, label, title, sub, bars_head, b, s, g, more))
