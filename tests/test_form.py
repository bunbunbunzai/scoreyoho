import json
from pathlib import Path

import form

FIX = Path(__file__).resolve().parent / "fixtures"

G = [{"date": "20261101", "home": "A", "away": "B", "home_score": 80, "away_score": 70, "state": "FINAL"},
     {"date": "20261102", "home": "B", "away": "A", "home_score": 75, "away_score": 77, "state": "FINAL"},
     {"date": "20261105", "home": "A", "away": "C", "home_score": 60, "away_score": 66, "state": "FINAL"},
     {"date": "20261106", "home": "C", "away": "A", "home_score": None, "away_score": None, "state": "中止"}]


def test_team_form():
    f = form.team_form(G, "A", "20261106")
    assert (f["n"], f["w"], f["l"], f["home_w"], f["home_l"], f["away_w"], f["away_l"]) == (3, 2, 1, 1, 1, 1, 0)
    assert (f["pf"], f["pa"], f["margin"], f["margin5"], f["rest_days"], f["b2b"]) == (72.3, 70.3, 2.0, None, 0, True)
    assert f["last10"][0] == {"date": "20261105", "opp": "C", "home": True, "pf": 60, "pa": 66, "margin": -6}


def test_team_form_without_games():
    f = form.team_form(G, "Z", "20261106")
    assert (f["n"], f["margin"], f["rest_days"], f["b2b"], f["last10"]) == (0, None, None, False, [])


def test_baseline_defaults_when_few_games():
    assert form.league_baseline(G, "20261106") == {"n": 3, "hca": 2.0, "sigma": 12.0}


def test_baseline_from_games():
    many = [{"date": "20261001", "home": "A", "away": "B", "home_score": 80 + (i % 2) * 10, "away_score": 76, "state": "FINAL"} for i in range(30)]
    assert form.league_baseline(many, "20261106") == {"n": 30, "hca": 9.0, "sigma": 5.0}


def test_mu0():
    assert form.mu0({"n": 5, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 6.4
    assert form.mu0({"n": 2, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 2.4


def test_h2h():
    assert [x["date"] for x in form.h2h(G, "A", "B", "20261106")] == ["20261102", "20261101"]


def test_sigma_guide_defaults_when_few_games():
    """目安を出せるだけの試合（両チームとも3試合以上たってからの30試合）が無いときは 15.0。"""
    assert form.sigma_guide(G, "20261106") == 15.0


def test_sigma_guide_from_season():
    """sigma の目安は、それまでの試合で「データからの目安」が実際の点差から外れた大きさ（標準偏差）。生の点差のばらつきより狭い。"""
    bg = list(json.loads((FIX / "bleague_premier_20261204.json").read_text(encoding="utf-8")).values())   # 2026年12月4日までの B.PREMIER
    assert form.sigma_guide(bg, "20261204") == 15.0
    assert form.league_baseline(bg, "20261204")["sigma"] == 16.9


def test_rows_without_a_date_are_ignored():
    """日付の読めなかった結果（2026-12-04 の夜、その日の試合が日付なしで入った）は、どこにも数えない。"""
    bad = G + [{"date": "", "home": "A", "away": "B", "home_score": 50, "away_score": 90, "state": "FINAL"},
               {"date": "2026", "home": "B", "away": "A", "home_score": 50, "away_score": 90, "state": "FINAL"}]
    assert form.team_games(bad, "A", "20261110") == form.team_games(G, "A", "20261110")
    assert form.last_final_date(bad, "20261110") == "20261105"
    assert form.team_form(bad, "A", "20261110") == form.team_form(G, "A", "20261110")


def test_expected_total_and_league_total():
    """試合シミュレーションの合計点の目安：両チームの平均得点・失点から。試合が少ないときはリーグの平均（30試合未満は決めた値）。"""
    hf = {"n": 5, "pf": 82.0, "pa": 78.0}
    af = {"n": 4, "pf": 76.0, "pa": 80.0}
    assert form.expected_total(hf, af, 165.0) == 158.0          # (82+80)/2 + (76+78)/2 = 81 + 77
    assert form.expected_total({**hf, "n": 2}, af, 163.4) == 163.4
    assert form.league_total(G, "20261110") == form.DEFAULT_TOTAL   # 30試合未満
    many = [{"date": "202611%02d" % (1 + i % 9), "home": "A", "away": "B", "home_score": 80, "away_score": 85 + i % 2,
             "state": "FINAL"} for i in range(40)]
    assert form.league_total(many, "20261120") == 165.5
