"""2026-12-20 に足したページと部品：買う前の箱、共有の欄、リーグ（強さランキング）、買い方、週のまとめ、運営者情報の直し。"""
import re

import pytest

from test_site import _build_site


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return _build_site(tmp_path_factory)


def _games(site):
    return [f.read_text() for f in (site / "game").glob("*/index.html")]


def test_buy_box_is_under_the_table_with_pr_and_age_note(site):
    boxes = [t for t in _games(site) if 'class="buybox' in t]
    assert boxes
    for t in boxes:
        box = re.search(r'<aside class="buybox.*?</aside>', t, re.S).group(0)
        assert "キック" not in box and "ダンク" not in box          # ふたごは出さない
        if "data-deadline" in box:
            assert 'data-place="game-top"' in box and '<span class="pr">PR</span>' in box and "19歳未満" in box
        assert t.index('class="buybox') < t.index("<h2>見立て</h2>")


def test_buy_box_is_not_shown_after_result(site):
    for t in _games(site):
        if 'class="result' in t.split("<h2>スコア予報</h2>")[0]:
            assert 'class="buybox' not in t


def test_share_box_on_game_pages(site):
    # 予報の出ている試合ページで確かめる（予報待ちのページにも「スコア予報」の見出しはあるが、共有の欄は無い。ファイルの並び順に頼らない）
    t = next(t for t in _games(site) if "<h2>スコア予報</h2>" in t and "<h2>見立て</h2>" in t)
    assert 'data-go="share-x"' in t and "https://x.com/intent/post?" in t and 'data-go="share-line"' in t
    assert "data-copy=\"https://www.scoreyoho.com/game/" in t


def test_howto_page_has_sources_and_rules(site):
    t = (site / "howto" / "index.html").read_text()
    for s in ("1口200円", "試合開始の10分前", "19歳未満", "rakuten-bank.co.jp/toto/winner/", "smbc.co.jp/kojin/toto/winner/details.html",
              '<span class="pr">PR</span>'):
        assert s in t


def test_league_pages_exist_and_are_linked(site):
    for slug in ("b-premier", "b-one"):
        t = (site / "league" / slug / "index.html").read_text()
        assert "強さランキング" in t
    assert 'href="/league/b-premier/"' in (site / "index.html").read_text()
    assert 'href="/league/b-premier/"' in (site / "teams" / "index.html").read_text()


def test_week_page(site):
    t = (site / "week" / "index.html").read_text()
    assert "週のまとめ" in t and "回収率" in t


def test_operator_page_says_how_forecasts_are_made(site):
    t = (site / "operator" / "index.html").read_text()
    assert "Jリーグ・Bリーグ" in t and "式で計算" in t
    for h in ("運営の方針", "予報の作り方", "訂正のしかた", "免責事項"):
        assert f"<h2>{h}</h2>" in t, h


def test_new_pages_in_sitemap(site):
    sm = (site / "sitemap.xml").read_text()
    for p in ("/howto/", "/week/", "/league/b-premier/"):
        assert f"https://www.scoreyoho.com{p}<" in sm
