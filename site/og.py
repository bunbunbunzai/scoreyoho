"""SNSで共有されたときの画像（OGP画像、1200×630）を作る（keiba-ai の site/og.py をもとに、絵柄を作り直した）。

- 試合ごと：日付・リーグ・対戦、16通りの確率の図、◎の選択肢と確率、結果（出ていれば）
- サイト共通（/og/default.png）：サイト名と説明、見本の確率の図
色はサイトと同じ：ホームの勝ち＝config.BRAND（青）、アウェイの勝ち＝config.ACCENT（橙）。
図は左端がホームの大差勝ち、真ん中が接戦、右端がアウェイの大差勝ち。◎〇▲を濃く、ほかを薄く描く（トップの小さな図と同じ）。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config

HERE = Path(__file__).resolve().parent
FONT_B = HERE / "fonts" / "NotoSansJP-Bold.otf"
FONT_R = HERE / "fonts" / "NotoSansJP-Regular.otf"
W, H = 1200, 630
X0, X1 = 64, W - 64
PAPER = (246, 248, 251)
INK = (20, 32, 46)
MUTED = (91, 107, 124)
MIST = (217, 226, 236)
WHITE = (255, 255, 255)
# 既定の画像の図に使う見本（ホームが3点ほど上回る見込み・ばらつき12のときの16通りの確率と◎〇▲）
SAMPLE_PROBS = [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
SAMPLE_MARKS = {"◎": 1, "〇": 4, "▲": 9}
_fonts: dict = {}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


SKY, SUN = _rgb(config.BRAND), _rgb(config.ACCENT)


def _tint(c: tuple[int, int, int], t: float = 0.7) -> tuple[int, ...]:
    """c を紙の色へ t だけ寄せた色（薄い棒）。"""
    return tuple(round(a * (1 - t) + b * t) for a, b in zip(c, PAPER))


def font(size: int, bold: bool = True):
    k = (size, bold)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(str(FONT_B if bold else FONT_R), size)
    return _fonts[k]


def fit(d: ImageDraw.ImageDraw, text: str, size: int, maxw: float, bold: bool = True):
    """maxw に収まるまで字を小さくする。"""
    while size > 18 and d.textlength(text, font=font(size, bold)) > maxw:
        size -= 2
    return font(size, bold)


def _mark(d: ImageDraw.ImageDraw, x: float, y: float, s: float) -> None:
    """サイトのマーク（site/build.py の MARK_SVG と同じ形）。s は一辺の大きさ。"""
    k = s / 24
    d.rounded_rectangle((x + 2 * k, y + 9 * k, x + 22 * k, y + 22 * k), radius=2 * k, fill=SKY)
    d.ellipse((x + 13 * k, y + 2 * k, x + 21 * k, y + 10 * k), fill=SUN)
    for bx in (5, 13):
        d.rounded_rectangle((x + bx * k, y + 13 * k, x + (bx + 5) * k, y + 18 * k), radius=k, fill=WHITE)


def _header(d: ImageDraw.ImageDraw, big: bool = False) -> None:
    """いちばん上にサイト名（マークつき）。"""
    if big:
        _mark(d, X0, 58, 88)
        d.text((X0 + 108, 102), config.SITE_NAME, font=font(76), fill=INK, anchor="lm")
        return
    _mark(d, X0, 46, 46)
    d.text((X0 + 60, 70), config.SITE_NAME, font=font(36), fill=INK, anchor="lm")
    x = X0 + 60 + d.textlength(config.SITE_NAME, font=font(36)) + 18
    d.text((x, 72), config.HEADER_SUB, font=font(24, False), fill=MUTED, anchor="lm")


def _chart(d: ImageDraw.ImageDraw, y: int, h: int, probs: list[int], marks: dict) -> None:
    """16通りの確率の図（幅いっぱい）。棒の高さは、いちばん高い確率を h とした割合。"""
    marked = set(marks.values())
    gap, mid = 10, 28
    bw = (X1 - X0 - 14 * gap - mid) / 16
    top = max(probs) or 1
    x = float(X0)
    for i, no in enumerate(list(range(8, 0, -1)) + list(range(9, 17))):
        if i == 8:                                   # ホームの1～3点差とアウェイの1～3点差のあいだ（0点差）に線
            cx = x - gap + mid / 2
            d.line((cx, y - 10, cx, y + h), fill=MIST, width=3)
            x += mid - gap
        bh = max(4, round(probs[no - 1] / top * h))
        col = SKY if no <= 8 else SUN
        d.rectangle((round(x), y + h - bh, round(x + bw), y + h), fill=col if no in marked else _tint(col))
        x += bw + gap
    d.line((X0, y + h, X1, y + h), fill=MIST, width=2)


def _domain(d: ImageDraw.ImageDraw, y: int) -> None:
    d.text((X1, y), config.DOMAIN.removeprefix("www."), font=font(26, False), fill=MUTED, anchor="rm")


def _game_image(out: Path, date_txt: str, league: str, home: str, away: str, top_label: str, top_pct: int,
                result: str | None, probs: list[int] | None, marks: dict | None) -> None:
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    _header(d)
    d.text((X0, 146), f"{date_txt}　{league}", font=font(30, False), fill=MUTED, anchor="lm")
    # 対戦（ホームは青、アウェイは橙。図の色と同じ）。入りきらなければ字を小さくする
    size = 88
    while True:
        f, fv = font(size), font(round(size * 0.45), False)
        wv = d.textlength("vs", font=fv)
        if size <= 40 or d.textlength(home, font=f) + d.textlength(away, font=f) + wv + 56 <= X1 - X0:
            break
        size -= 4
    x = float(X0)
    for text, ft, col in ((home, f, SKY), ("vs", fv, MUTED), (away, f, SUN)):
        d.text((x, 262), text, font=ft, fill=col, anchor="ls")
        x += d.textlength(text, font=ft) + 28
    if probs:
        _chart(d, 300, 126, probs, marks or {})
    # ◎ の選択肢と確率
    d.text((X0, 492), "◎", font=font(46), fill=INK, anchor="ls")
    fl = fit(d, top_label, 46, 800)
    d.text((X0 + 62, 492), top_label, font=fl, fill=INK, anchor="ls")
    d.text((X0 + 62 + d.textlength(top_label, font=fl) + 22, 492), f"{top_pct}%", font=font(46), fill=INK, anchor="ls")
    # 結果（的中は橙の地）。まだなら案内
    if result:
        txt = f"結果　{result}"
        fr = fit(d, txt, 30, 700)
        box = (X0, 522, X0 + d.textlength(txt, font=fr) + 44, 578)
        if "的中" in result:
            d.rounded_rectangle(box, radius=28, fill=SUN)
        else:
            d.rounded_rectangle(box, radius=28, fill=PAPER, outline=MUTED, width=3)
        d.text((X0 + 22, 550), txt, font=fr, fill=INK, anchor="lm")
    else:
        d.text((X0, 550), "16通りの点差の確率を公開中", font=font(30, False), fill=MUTED, anchor="lm")
    _domain(d, 550)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG", optimize=True)


def _site_image(out: Path, title: str, lines: list[str]) -> None:
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    _header(d, big=True)
    d.text((X0, 222), title, font=fit(d, title, 46, X1 - X0), fill=INK, anchor="ls")
    y = 280
    for ln in lines[:2]:
        d.text((X0, y), ln, font=fit(d, ln, 30, X1 - X0, False), fill=MUTED, anchor="ls")
        y += 46
    _chart(d, 372, 150, SAMPLE_PROBS, SAMPLE_MARKS)
    _domain(d, 574)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG", optimize=True)


_SIG = ""


def _sig() -> str:
    """このファイル（絵の描き方）と、絵に使う設定が変わったら作り置きを使わない。"""
    global _SIG
    if not _SIG:
        import imgutil
        _SIG = "|".join([imgutil.file_sig(Path(__file__).resolve()), config.BRAND, config.ACCENT, config.SITE_NAME,
                         config.HEADER_SUB, config.DOMAIN])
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
