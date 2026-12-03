import re
from datetime import date, datetime, timedelta

import pytest

import bands
import toto
from common import JST
from conftest import capture_day, raw


def test_parse_onclick():
    s = "doFieldSetSubmitOnce('PGSPIN05401Form','fwdVictoryForecast','','52','0440');return false;"
    assert toto.parse_onclick(s) == ("0440", "52")


@pytest.mark.parametrize("mmdd,today,want", [("12/04", date(2026, 12, 3), "20261204"), ("01/02", date(2026, 12, 30), "20270102"), ("12/30", date(2027, 1, 2), "20261230")])
def test_infer_date(mmdd, today, want):
    assert toto.infer_date(mmdd, today) == want


def test_parse_list_fixture():
    games = toto.parse_list(raw("toto_list.html"), capture_day())   # capture_day：captured.txt の日付（Task 1 の conftest）
    assert games and len({g["gid"] for g in games}) == len(games)
    for g in games:
        assert re.fullmatch(r"\d{4}-[0-9A-Z]{2}", g["gid"]) and g["league"] in ("B.PREMIER", "B.ONE")
        tip = datetime.strptime(g["date"] + g["tipoff"], "%Y%m%d%H:%M").replace(tzinfo=JST)
        assert datetime.fromisoformat(g["deadline"]) == tip - timedelta(minutes=10)
        assert g["home"] != g["away"] and g["home_tid"].isdigit() and g["away_tid"].isdigit()


def test_parse_list_first_game_fields():   # 2026-12-04 に取った見本の最初の試合
    g = toto.parse_list(raw("toto_list.html"), capture_day())[0]
    assert (g["gid"], g["hold"], g["commodity"], g["league"], g["date"], g["tipoff"], g["venue"], g["home"], g["away"], g["home_tid"], g["away_tid"]) == \
        ("0440-51", "0440", "51", "B.PREMIER", "20261204", "19:05", "横浜BT", "横浜BC", "島根", "320", "343")


def test_parse_game_fixture():
    p = toto.parse_game(raw("toto_game.html"))
    assert p["kai"] > 0 and len(p["odds"]) == 16 and all(x > 1.0 for x in p["odds"])
    assert sum(p["vote"]) == 100 and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", p["odds_at"])
    o = bands.options_from_labels(p["labels"])
    assert [(x["lo"], x["hi"]) for x in o[:8]] == [(1, 3), (4, 6), (7, 9), (10, 14), (15, 19), (20, 24), (25, 29), (30, None)]


def test_parse_game_fixture_values():   # 同じ見本の正式名・開催回・時刻
    p = toto.parse_game(raw("toto_game.html"))
    assert (p["kai"], p["home_full"], p["away_full"], p["odds_at"]) == (440, "横浜ビー・コルセアーズ", "島根スサノオマジック", "2026-12-04T01:37:00+09:00")
    assert p["labels"][0] == "横浜BC勝利1～3点差" and p["vote"] == [37, 63]


@pytest.mark.parametrize("text,want", [
    ("福島 vs 山形 福島勝利20～24点差 91 - 67 6 当せん金：760円",
     {"home": "福島", "away": "山形", "status": "当せん", "label": "福島勝利20～24点差", "home_score": 91, "away_score": 67, "win_no": 6, "payout_yen": 760}),
    ("香川 vs 奈良 奈良勝利10～14点差 79 - 93 12 当せん金：1,600円",
     {"home": "香川", "away": "奈良", "status": "当せん", "label": "奈良勝利10～14点差", "home_score": 79, "away_score": 93, "win_no": 12, "payout_yen": 1600}),
    ("信州 vs 茨城 不成立 ー",
     {"home": "信州", "away": "茨城", "status": "不成立", "label": "不成立", "home_score": None, "away_score": None, "win_no": None, "payout_yen": None}),
])
def test_parse_result_text(text, want):
    assert toto.parse_result_text(text) == want


def test_parse_result_text_rejects_unknown():
    with pytest.raises(ValueError):
        toto.parse_result_text("A vs B 特払 ー")


def test_unknown_text_kept_out():
    a = '<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x&commodityId={c}&holdCntId=0439">{t}</a>'
    html = a.format(c="5N", t="岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 3 当せん金：1,040円") + a.format(c="5P", t="A vs B 特払 ー")
    res, unknown = toto.parse_results(html)
    assert [r["gid"] for r in res] == ["0439-5N"] and unknown == ["A vs B 特払 ー"]


def test_results_fixtures():
    res, unknown = toto.parse_results(raw("toto_results_cancel.html"))
    assert not unknown and any(r["status"] == "不成立" for r in res)
    assert "WeekSubtract.form" in toto.prev_week_url(raw("toto_results.html"), toto.RESULTS)
