import form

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
