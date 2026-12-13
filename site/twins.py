"""案内役のふたご（キャラクター）の絵を、ページに出す。

元の絵は site/assets/img/<名前>.png（背景が透明。stock/twins/ の絵から stock/tools/sitetwin.py で作る）。
見出し画像（build.banner）と同じく、ページで使った絵だけを webp にしてサイトに出す。
出す先（OUT_DIR）は build.main がサイトの出力先に合わせて決める。
絵の決まりは stock/README.md の「キャラクター（双子）の決まり」、出す場所は docs/superpowers/specs/2026-12-07-twins-on-site-design.md。
"""
from __future__ import annotations

import html
from pathlib import Path

import imgutil
import sitekit

SRC = Path(__file__).resolve().parent / "assets" / "img"
OUT_DIR = Path(__file__).resolve().parent.parent / "_site" / "img"


def _webp(src: Path, out: Path, w: int) -> None:
    """幅 w に縮めた webp。平らな塗りの絵なので、256色にしぼって劣化なしで保存する（ふつうの webp や PNG より軽い）。"""
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGBA")
        size = (w, max(1, round(im.height * w / im.width)))
        im = im.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")    # ふちが黒ずまないよう、透明度を掛けた色で縮める
        im = im.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).convert("RGBA")
        im.save(out, "WEBP", lossless=True, quality=100, method=6)


def img(name: str, w: int, alt: str = "", cls: str = "twin") -> str:
    """ふたごの絵の <img>。表示の幅 w と、その2倍の幅（画素の細かい画面用）の webp を OUT_DIR に作る（作り置きを使う）。
    元の絵（長い辺が640px）が無ければ空文字を返す（ページは絵なしで出る）。alt は、飾りなら空のまま。"""
    src = SRC / f"{name}.png"
    if not src.exists():
        return ""
    from PIL import Image
    with Image.open(src) as im:
        h = max(1, round(w * im.height / im.width))
    sig = imgutil.file_sig(src)
    v = sig.rsplit(":", 1)[-1][:8]
    for px in (w, 2 * w):
        imgutil.cached(OUT_DIR / f"{name}-{px}.webp", ("twin", sig, px), lambda o, px=px: _webp(src, o, px))
    return (f'<img class="{cls}" src="/img/{name}-{w}.webp?v={v}" '
            f'srcset="/img/{name}-{w}.webp?v={v} 1x, /img/{name}-{2 * w}.webp?v={v} 2x" '
            f'width="{w}" height="{h}" alt="{html.escape(alt, quote=True)}" decoding="async">')


def face(g: dict, hit: bool) -> str:
    """試合の結果に添える顔の絵の名前。サッカーの試合はサッカーボールの子、ほか（今のバスケ）はバスケットボールの子。"""
    who = "soccer" if sitekit.is_soccer(g) else "basket"
    return f"twin-{who}-{'happy' if hit else 'sad'}"


def wx(conf: str | None, w: int = 18) -> str:
    """読みやすさ（天気の絵とことば）。自信度（A・B・C）から作る。絵は飾りなので alt は空（ことばを並べて書く）。分からないものは空文字。"""
    label = sitekit.wx_label(conf)
    if not label:
        return ""
    return f'<span class="wx">{img("wx-" + sitekit.WX[conf][0], w, cls="wx-ic")}{html.escape(label)}</span>'
