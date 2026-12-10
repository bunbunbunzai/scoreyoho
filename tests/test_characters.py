"""案内役のふたご「キックとダンク」の設定と、プロフィールのページ（/twins/。site/characters.py）。

設計メモ：docs/superpowers/specs/2026-12-11-twins-profile-design.md
"""
import re

import characters
from test_site_soccer import soccer_root, ssite  # noqa: F401  （見本のサイト＋サッカーの試合）

# プロフィールの項目（ふたりとも同じ項目を同じ順に。ほかのサイトのキャラクター紹介によくある項目）
FIELDS = ["名前", "担当", "頭のしるし", "誕生日", "年齢", "背番号", "身長", "体重", "性格", "一人称と話し方", "口ぐせ",
          "好きなもの", "好きな食べ物", "苦手なもの", "特技", "趣味", "チャームポイント", "好きな言葉", "夢", "できないこと", "ひみつ"]


def _main(site, rel):
    t = (site / rel).read_text(encoding="utf-8")
    return re.search(r"<main.*?</main>", t, re.S).group(0)


def test_both_twins_have_the_same_fields():
    """ふたごなので、同じ項目を同じ順にそろえて、並べて比べられるようにする。どの項目も空にしない。"""
    assert [f for f, _, _ in characters.PROFILE] == FIELDS
    for f, kick, dunk in characters.PROFILE:
        assert kick.strip() and dunk.strip(), f


def test_profile_page(ssite):
    m = _main(ssite, "twins/index.html")
    h1 = re.search(r"<h1>(.*?)</h1>", m).group(1)
    assert re.sub(r"<[^>]+>", "", h1) == "案内役のふたご：キックとダンク"
    assert '<span class="keep">キックとダンク</span>' in h1               # 狭い画面でも、名前の途中で折り返さない
    for who, pic, name in (("kick", "twin-soccer", "キック"), ("dunk", "twin-basket", "ダンク")):
        card = re.search(rf'<article class="profile {who}" id="{who}">.*?</article>', m, re.S).group(0)
        assert f"<h3>{name}</h3>" in card
        assert re.search(rf'<img class="twin" src="/img/{pic}-120\.webp[^>]*alt="[^"]*{name}[^"]*"', card)
        assert re.findall(r"<dt>(.*?)</dt>", card) == FIELDS
    for w in ("12月7日", "約430g", "約600g", "「念のため、もう一回見ておきましょう」", "「だいじょうぶ、あしたは晴れ！」"):
        assert w in m, w


def test_profile_page_shows_how_they_talk(ssite):
    m = _main(ssite, "twins/index.html")
    s = re.search(r'<section class="sec talk">.*?</section>', m, re.S).group(0)
    for w in ("予報が出たとき", "当たったとき", "外れたとき", "試合の無い日"):
        assert f"<h3>{w}</h3>" in s, w
    for pic in ("twin-basket-happy-48", "twin-soccer-happy-48", "twin-basket-sad-48", "twin-soccer-sad-48", "twins-sleep-160"):
        assert f"/img/{pic}.webp" in s, pic


def test_profile_page_states_their_promises(ssite):
    """ふたりは「必ず当たる」と言わない、外れもかくさない、くじを買うことをすすめない。予報を作るのは AI。"""
    m = _main(ssite, "twins/index.html")
    s = re.search(r'<section class="sec promise">.*?</section>', m, re.S).group(0)
    for w in ("「必ず当たる」「もうかる」とは言わない", "外れた予報も、かくさない", "買うことをすすめない", "19歳未満", "予報を作るのはAI"):
        assert w in s, w


def test_profile_page_is_linked_from_the_site(ssite):
    assert '<a href="/twins/">' in _main(ssite, "guide/index.html")                       # はじめての方への紹介から
    top = _main(ssite, "index.html")
    assert re.search(r'<div class="greet"><a class="greet-pic" href="/twins/"><img class="twin" src="/img/twins-wave-180', top)  # トップのふたごの絵から
    foot = (ssite / "about/index.html").read_text(encoding="utf-8")
    assert re.search(r'<p class="foot-links">.*?<a href="/twins/">キックとダンク</a>', foot)   # どのページでもフッターから
    assert "/twins/" in (ssite / "sitemap.xml").read_text(encoding="utf-8")
    assert "/twins/" in (ssite / "llms.txt").read_text(encoding="utf-8")
