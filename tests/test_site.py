import os
import re
from pathlib import Path

import pytest

import build
import config
import sitekit

FIX = Path(__file__).resolve().parent / "fixtures" / "site"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """fixtures/site で build.main() を走らせた出力（今は 2026-12-05 10:00）。"""
    out = tmp_path_factory.mktemp("site")
    old = os.environ.get("NOW_JST")
    os.environ["NOW_JST"] = "2026-12-05T10:00"
    try:
        build.main(root=FIX, out=out)
    finally:
        if old is None:
            os.environ.pop("NOW_JST", None)
        else:
            os.environ["NOW_JST"] = old
    return out


# ---- 小さな関数 ----

def test_fmt_md_and_roi_text():
    assert sitekit.fmt_md("20261204") == "12月4日（金）"
    assert sitekit.roi_text(600, 760) == "126.7%" and sitekit.roi_text(0, 0) == "—"


ROW = {"status": "当せん", "win_no": 1, "label": "横浜BC勝利1～3点差", "home_score": 80, "away_score": 78, "payout_yen": 1040,
       "est": 0, "honmei": 1, "taikou": 4, "tanana": 9}


def test_result_line_variants():
    assert sitekit.result_line(None, False) == "試合前" and sitekit.result_line(None, True) == "結果待ち"
    assert sitekit.result_line(dict(ROW, status="不成立"), True) == "不成立（試合中止）"
    assert sitekit.result_line(ROW, True) == "80-78　横浜BC勝利1～3点差　◎的中（◎〇▲を各200円：購入600円・払戻1,040円）"
    assert sitekit.result_line(dict(ROW, win_no=9), True).endswith("▲的中（◎〇▲を各200円：購入600円・払戻1,040円）")
    assert "外れ（◎〇▲を各200円：購入600円・払戻0円）" in sitekit.result_line(dict(ROW, win_no=12), True)
    assert sitekit.result_line(dict(ROW, est=1), True).endswith("※払戻は推定")


def test_lead_text():
    import json
    from samples import GAME, OPTS
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    assert sitekit.lead_text(GAME, pred, OPTS) == "12月4日（金）19:05ティップオフ（横浜BT）。AIの予報では「横浜BC勝利1～3点差」が最も起きやすく、12%。"


# ---- できたページ ----

def test_footer_has_required_notes(site):     # site：fixtures/site で build.main() を走らせた出力
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert config.FOOT_TM in t and config.FOOT_AGE in t and config.HELP_URL in t


def test_no_deep_links_to_official(site):
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert "store.toto-dream.com" not in t and not re.search(r'href="https://www\.toto-dream\.com/[^"]', t)


def test_header_has_no_product_names(site):
    head = re.search(r"<header.*?</header>", (site / "index.html").read_text(), re.S).group(0)
    assert not re.search("WINNER|toto|BIG|DUNK|スポーツくじ", head)


def test_game_page_shows_forecast_and_result(site):
    t = (site / "game/0440-51/index.html").read_text()
    assert "スコア予報" in t and "見立て" in t and "◎的中" in t and "払戻1,040円" in t
    assert "<title>横浜BC vs 島根の予報（12月4日（金）・B.PREMIER）｜スコア予報</title>" in t


def test_game_page_cancelled(site):
    assert "不成立（試合中止）" in (site / "game/0440-52/index.html").read_text()


def test_day_page_no_forecast(site):
    assert "予報なし" in (site / "day/20261204/index.html").read_text()
    assert not (site / "game/0440-53").exists()


def test_no_odds_or_votes_shown(site):         # fixtures の odds に入れた 26.1 と、投票率の「44 %」
    t = (site / "game/0440-51/index.html").read_text()
    assert "26.1" not in t and "投票率" not in t
