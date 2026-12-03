import teams

BG = [{"key": "1", "league": "B.PREMIER", "date": "20261204", "home": "横浜BC", "away": "島根"},
      {"key": "2", "league": "B.PREMIER", "date": "20261205", "home": "横浜BC", "away": "島根"}]


def test_match_same_day():
    assert teams.match({"date": "20261204", "home": "横浜BC", "away": "島根"}, BG)["key"] == "1"


def test_match_none_when_ambiguous():
    assert teams.match({"date": "20261204", "home": "横浜BC", "away": "島根"}, BG + [dict(BG[0], key="3")]) is None


def test_match_none_on_other_day():
    assert teams.match({"date": "20261206", "home": "横浜BC", "away": "島根"}, BG) is None


def test_unknown_team_listed():
    games = [{"league": "B.PREMIER", "home": "横浜BC", "away": "シマネ"}]
    assert teams.unknown_teams(games, BG) == ["シマネ"]


def test_norm_width_and_space():
    assert teams.norm(" Ａ千葉 ") == "A千葉"
