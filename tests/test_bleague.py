import json
from datetime import date

import bleague
from conftest import raw

HEAD = '<div class="champion-box box-container" data-pc-mt="15"><span class="title">2026.11.01(日) </span></div> '
LI = ('<li class="list-item" id="{k}"><div class="inner"><a class="data-game click_schedule_report" href="/game_detail/?ScheduleKey={k}&tab=2">'
      '<div class="game "><span class="team home"><span class="team-name">{h}</span></span> <span class="point font-blg">'
      '<span class="number home-score gr"><span>{hs}</span></span> <span class="hifun"></span> <span class="number away-score "><span>{as_}</span></span></span>'
      '<span class="team away"><span class="team-name">{a}</span></span></div><div class="info"><div class="info-arena"><span class="setu-none"></span>'
      '<span>島根県 | BNアリ</span> <span>13:55</span></div><div class="info-scorestate"><span>{st}</span></div></div></a></div></li>')


def test_parse_topics_reads_game_and_carries_date():
    t1 = HEAD + LI.format(k="506543", h="島根", a="広島", hs="73", as_="74", st="FINAL")
    t2 = LI.format(k="506544", h="仙台", a="東京SR", hs="87", as_="79", st="FINAL")
    games, cur = bleague.parse_topics([t1, t2], "B.PREMIER", None)
    assert games[0] == {"key": "506543", "league": "B.PREMIER", "date": "20261101", "tipoff": "13:55", "home": "島根", "away": "広島",
                        "home_score": 73, "away_score": 74, "state": "FINAL", "pref": "島根県", "arena": "BNアリ"}
    assert games[1]["date"] == "20261101" and cur == "20261101"


def test_parse_topics_without_scores():
    g, _ = bleague.parse_topics([HEAD + LI.format(k="1", h="信州", a="茨城", hs="", as_="", st="中止")], "B.PREMIER", None)
    assert g[0]["home_score"] is None and g[0]["state"] == "中止"


def test_parse_topics_uses_carried_date():
    g, cur = bleague.parse_topics([LI.format(k="9", h="A", a="B", hs="80", as_="70", st="FINAL")], "B.ONE", "20261130")
    assert g[0]["date"] == "20261130" and cur == "20261130"


def test_season_of():
    assert bleague.season_of(date(2026, 12, 4)) == 2026 and bleague.season_of(date(2027, 2, 1)) == 2026
    assert bleague.season_of(date(2026, 7, 1)) == 2026


def test_fixture_page():
    d = json.loads(raw("bleague_premier.json"))
    games, _ = bleague.parse_topics(d["topics"], "B.PREMIER", None)
    assert len(games) == len(d["topics"]) and all(g["key"].isdigit() and len(g["date"]) == 8 for g in games)


def test_fixture_one_page():
    d = json.loads(raw("bleague_one.json"))
    games, _ = bleague.parse_topics(d["topics"], "B.ONE", None)
    assert games and all(g["home"] and g["away"] and g["state"] for g in games)


def test_first_run_takes_whole_season(tmp_data, monkeypatch):
    """今季の記録がまだ無いときは、月を指定しなくても今季すべてを取る（10月からのチームの成績が要るため）。"""
    calls = []

    def fake_fetch(league, year, mon):
        calls.append(mon)
        return [{"key": f"k-{mon}", "league": "B.PREMIER", "date": "20261204"}]
    monkeypatch.setattr(bleague, "fetch", fake_fetch)
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert bleague.main(["--league", "premier"]) == 0 and calls == ["all"]
    calls.clear()
    assert bleague.main(["--league", "premier"]) == 0 and calls == ["12"]       # 2回目からは今月だけ
