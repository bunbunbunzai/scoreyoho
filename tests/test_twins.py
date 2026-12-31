"""案内役のふたご（キャラクター）：サイト用の絵、絵を出す部品（site/twins.py）、ふたごが出るページ。

設計メモ：docs/superpowers/specs/2026-12-07-twins-on-site-design.md
"""
import re

import pytest
from PIL import Image

import build
import config
import imgutil
import twins
from samples import GAME
from test_site import ROW
from test_site_soccer import soccer_root, ssite  # noqa: F401  （見本のサイト＋サッカーの試合。バスケの的中・不成立と、サッカーの的中がある）

IMG = build.ASSETS / "img"
# サイトで使う絵（site/assets/img/<名前>.png）
SITE_PICTURES = ["twins-wave", "twins-pair", "twins-lost", "twin-basket-happy", "twin-basket-sad", "twin-soccer-happy", "twin-soccer-sad",
                 "twin-soccer", "twin-basket", "twins-sleep"]


@pytest.fixture
def out(tmp_path, monkeypatch):
    """絵の出力先（twins.OUT_DIR）と画像の作り置きを、一時フォルダにする。"""
    monkeypatch.setattr(twins, "OUT_DIR", tmp_path / "img")
    monkeypatch.setattr(imgutil, "CACHE", tmp_path / "cache")
    return tmp_path / "img"


def _page(site, rel):
    return (site / rel).read_text(encoding="utf-8")


def _main(site, rel):
    return re.search(r"<main.*?</main>", _page(site, rel), re.S).group(0)


# ---- サイト用の元の絵 ----

def test_site_pictures_are_trimmed_and_transparent():
    """背景が透明で、絵のある部分だけに切りつめてある（長い辺は640px）。重すぎない。"""
    for name in SITE_PICTURES:
        p = IMG / f"{name}.png"
        assert p.exists(), name
        with Image.open(p) as im:
            a = im.convert("RGBA").getchannel("A")
        assert max(a.size) == 640, name
        x0, y0, x1, y1 = a.point(lambda v: 255 if v > 8 else 0).getbbox()
        assert x0 <= 2 and y0 <= 2 and a.width - x1 <= 2 and a.height - y1 <= 2, name      # まわりに余白が無い
        assert a.getpixel((0, 0)) == 0 and a.getpixel((a.width - 1, 0)) == 0, name          # 上の角は透明
        assert p.stat().st_size <= 60_000, name


# ---- 絵を出す部品 ----

def test_img_tag_and_webp_files(out):
    """<img> は、表示の幅とその2倍の幅の webp を指す。高さは元の絵の縦横比から。webp の背景は透明のまま。"""
    with Image.open(IMG / "twins-pair.png") as im:
        h = round(100 * im.height / im.width)
    tag = twins.img("twins-pair", 100)
    assert tag.startswith('<img class="twin" src="/img/twins-pair-100.webp?v=')
    assert re.search(r'srcset="/img/twins-pair-100\.webp\?v=\w{8} 1x, /img/twins-pair-200\.webp\?v=\w{8} 2x"', tag)
    assert f'width="100" height="{h}"' in tag and 'alt=""' in tag and 'decoding="async"' in tag
    for w in (100, 200):
        with Image.open(out / f"twins-pair-{w}.webp") as im:
            assert im.width == w and im.convert("RGBA").getpixel((0, 0))[3] == 0


def test_img_without_a_picture_is_empty(out):
    """元の絵が無ければ空文字（ページは絵なしで出る）。ファイルも作らない。"""
    assert twins.img("nope", 64) == ""
    assert not out.exists() or not list(out.iterdir())


def test_img_alt_is_escaped(out):
    assert 'alt="&lt;&quot;ふたご&quot;&gt;"' in twins.img("twins-pair", 100, alt='<"ふたご">')


# ---- 試合ページの結果：的中ならよろこぶ顔、外れならしょんぼり顔 ----

@pytest.mark.parametrize("row, face", [
    (ROW, "twin-basket-happy"),
    (dict(ROW, win_no=12), "twin-basket-sad"),
    (None, None),                                  # 試合前・結果待ち
    (dict(ROW, status="不成立"), None),
    (dict(ROW, status="特払"), None),
])
def test_result_faces(out, row, face):
    h = build.result_section(GAME, row, True)
    assert h.startswith('<section class="sec result') and "<h2>結果</h2>" in h
    assert build.esc(build.sitekit.result_line(row, True)) in re.sub(r"</?(b|span)[^>]*>", "", h)   # 文は今までどおり（的中・外れの札のタグを除いて）
    if row and row.get("status") == "当せん":
        assert ('<b class="v-hit">' if face and "happy" in face else '<span class="v-miss">外れ</span>') in h
    if face:
        assert f'src="/img/{face}-80.webp?v=' in h and 'alt=""' in h
    else:
        assert 'class="twin"' not in h


def test_result_face_follows_the_sport(out):
    """サッカーの試合はサッカーボールの子。sport の無い試合（今のバスケ）はバスケットボールの子。"""
    assert "/img/twin-soccer-happy-80.webp" in build.result_section(dict(GAME, sport="soccer"), ROW, True)
    assert "/img/twin-soccer-sad-80.webp" in build.result_section(dict(GAME, sport="soccer"), dict(ROW, win_no=12), True)


def test_game_pages_show_the_face(ssite):
    def res(gid):
        a = _page(ssite, f"game/{gid}/index.html")
        return re.search(r'<section class="sec result[^"]*">.*?</section>', a, re.S).group(0)
    assert "/img/twin-basket-happy-80.webp" in res("0440-51")          # バスケの的中
    assert "/img/twin-soccer-happy-80.webp" in res("0440-2A")          # サッカーの的中（引き分け 1-1）
    assert 'class="twin"' not in res("0440-52")                        # 不成立


# ---- トップ：ふたごのあいさつ ----

def test_top_has_the_twins_greeting(ssite):
    """ふたごの「ふきだし」に今日のひとこと（サイトの説明は「はじめての方へ」に任せる）。ふきだしから「はじめての方へ」に行ける。見出し画像のすぐ下。"""
    m = _main(ssite, "index.html")
    g = re.search(r'<div class="greet">.*?</div></div>', m, re.S).group(0)
    assert re.search(r'<a class="greet-pic" href="/twins/"><img class="twin" src="/img/twins-wave-180\.webp\?v=\w{8}"[^>]*'
                     r'alt="キックとダンクのプロフィール"', g)                           # 絵はプロフィールへのリンク
    assert re.search(r'<div class="bubble"><p class="lead top-lead"><b>(キック|ダンク)</b>「[^」]{5,40}」</p>', g)   # 短いひとこと
    assert build.esc(config.DESC) not in g
    assert '<a href="/guide/">はじめての方へ' in g
    assert m.index('class="banner"') < m.index('class="greet"') < m.index("<section")


# ---- はじめての方へ：案内役のふたごの紹介 ----

def test_greet_line_follows_the_next_forecast_day():
    """今日のひとことは、次の試合日の予報の数から決まった形で作る（作り話を入れない）。"""
    from datetime import datetime
    now = datetime.fromisoformat("2026-12-17T22:00:00+09:00")
    def g(gid):
        return {"gid": gid, "deadline": "2026-12-18T18:55:00+09:00"}
    games = {"20261218": {"a": g("a"), "b": g("b"), "c": g("c")}}
    assert build.greet_line({"now": now, "games": {}, "preds": {}})[0] == "キック"
    assert build.greet_line({"now": now, "games": games, "preds": {}}) == ("キック", "明日の3試合の予報は、前の日の夜（21時台）に出ます")
    assert build.greet_line({"now": now, "games": games, "preds": {"a": {"confidence": "A"}}}) == ("ダンク", "明日の3試合のうち、1試合の予報が出たよ！")
    full = {k: {"confidence": c} for k, c in zip("abc", "ACA")}
    assert build.greet_line({"now": now, "games": games, "preds": full}) == ("ダンク", "明日の3試合、予報がそろったよ！晴れは2試合！")
    none_sunny = {k: {"confidence": "C"} for k in "abc"}
    assert build.greet_line({"now": now, "games": games, "preds": none_sunny})[1] == "明日の3試合、予報がそろったよ！"


def test_guide_introduces_the_twins(ssite):
    m = _main(ssite, "guide/index.html")
    s = re.search(r'<section class="sec twins-intro" id="twins">.*?</section>', m, re.S).group(0)
    assert "<h2>案内役のふたご：キックとダンク</h2>" in s                 # 名前は 2026-12-11 にユーザーが決めた
    img = re.search(r'<img class="twin" src="/img/twins-pair-220\.webp[^>]*>', s).group(0)
    assert re.search(r'alt="[^"]*キック[^"]*ダンク[^"]*"', img)          # 何の絵かを、名前で書く（飾りではない）
    assert "キックはサッカーボールの子" in s and "ダンクはバスケットボールの子" in s
    for w in ("雨つぶ", "太陽", "当たる", "外れる"):
        assert w in s, w
    assert m.index('class="lead"') < m.index('id="twins"') < m.index("<h2>どんなくじか</h2>")


# ---- 見つからないページ ----

def test_404_shows_the_puzzled_twins(ssite):
    m = _main(ssite, "404.html")
    assert re.search(r'</h1><img class="twin" src="/img/twins-lost-220\.webp', m)
    for href in ('href="/"', 'href="/results/"', 'href="/about/"'):
        assert href in m


# ---- 公開するファイル ----

def test_only_the_pictures_on_the_pages_are_published(ssite):
    """ページに出した絵は、どれもサイトにある。ページに出していない絵と、元の PNG は出さない。"""
    used = set()
    for f in ssite.rglob("*.html"):
        used |= set(re.findall(r"/img/(twins?-[a-z-]+-\d+\.webp)", f.read_text(encoding="utf-8")))
    have = {p.name for p in (ssite / "img").glob("twin*")}
    assert used and used == have
    assert not [p for p in ssite.rglob("twin*.png") if "og" not in p.relative_to(ssite).parts]    # /og/page/twins.png は共有画像


# ---- 見た目 ----

def test_twin_css_keeps_the_outline_on_dark_screens():
    """紺の線は暗い画面で背景に溶けるので、暗い画面のときだけ白いふちを付ける（2つの書き方の両方）。"""
    css = (build.ASSETS / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.twin \{[^}]*\}", css)
    media = re.search(r'@media \(prefers-color-scheme: dark\) \{ :root:not\(\[data-theme="light"\]\) \.twin \{[^}]*drop-shadow', css)
    forced = re.search(r':root\[data-theme="dark"\] \.twin \{[^}]*drop-shadow', css)
    assert media and forced
