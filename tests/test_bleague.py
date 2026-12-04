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
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20261204")
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert bleague.main(["--league", "premier"]) == 0 and calls == ["all"]
    calls.clear()
    assert bleague.main(["--league", "premier"]) == 0 and calls == ["12"]       # 2回目からは今月だけ


def test_date_from_title():
    """試合ページの題名（<title>・og:title）の「2026/12/04」から日付を取る。"""
    t = '<html><head><title>りそなグループ B.LEAGUE 2026-27 B1 リーグ戦 2026/12/04 横浜BC VS 島根 | B.LEAGUE</title></head></html>'
    assert bleague.date_from_title(t) == "20261204"
    og = '<html><head><meta property="og:title" content="B.LEAGUE リーグ戦 2026/1/9 横浜BC VS 島根"></head></html>'
    assert bleague.date_from_title(og) == "20260109"
    assert bleague.date_from_title("<html><title>B.LEAGUE</title></html>") is None


def _run(monkeypatch, tmp_data, saved, fetched, details, now="2026-12-04T22:50"):
    """保存済み saved のあと、一覧が fetched を返し、試合ページが details（key→日付）を返すときに保存されるもの。"""
    (tmp_data / "bleague" / "2026").mkdir(parents=True, exist_ok=True)
    (tmp_data / "bleague" / "2026" / "premier.json").write_text(json.dumps(saved), encoding="utf-8")
    asked = []

    def fake_detail(sess, key):
        asked.append(key)
        return details.get(key)
    monkeypatch.setattr(bleague, "fetch", lambda league, year, mon: [dict(g) for g in fetched])
    monkeypatch.setattr(bleague, "detail_date", fake_detail)
    monkeypatch.setenv("NOW_JST", now)
    assert bleague.main(["--league", "premier"]) == 0
    out = json.loads((tmp_data / "bleague" / "2026" / "premier.json").read_text(encoding="utf-8"))
    return {k: g["date"] for k, g in out.items()}, asked


def _g(key, d):
    return {"key": key, "league": "B.PREMIER", "date": d, "home": "横浜BC", "away": "島根", "state": "FINAL"}


def test_todays_games_take_the_date_from_their_game_page(tmp_data, monkeypatch):
    """公式の一覧は、その日の試合に日付の見出しを付けないことがある（2026-12-04 の夜）。
    見出しが無い試合も、前の日の見出しが続いて見える試合も、試合ページの日付で保存する。"""
    saved = {"old": _g("old", "20261202")}
    dates, asked = _run(monkeypatch, tmp_data, saved,
                        [_g("old", "20261202"), _g("a", ""), _g("b", "20261202")], {"a": "20261204", "b": "20261204"})
    assert dates == {"old": "20261202", "a": "20261204", "b": "20261204"}
    assert asked == ["a", "b"]                       # 保存済みの試合は確かめない


def test_saved_date_is_kept(tmp_data, monkeypatch):
    """保存済みの日付は、一覧で見出しが無くても、前の日の見出しが続いていても変えない。"""
    saved = {"a": _g("a", "20261204"), "b": _g("b", "20261204")}
    dates, asked = _run(monkeypatch, tmp_data, saved, [_g("a", ""), _g("b", "20261203")], {})
    assert dates == {"a": "20261204", "b": "20261204"} and asked == []


def test_old_heading_dates_are_trusted_without_asking(tmp_data, monkeypatch):
    """8日以上前の見出しの日付はそのまま使う（今季をまとめて取る初めての回に、試合ページを全部読まないため）。"""
    dates, asked = _run(monkeypatch, tmp_data, {}, [_g("a", "20261126"), _g("b", "20261128")], {"b": "20261128"})
    assert dates == {"a": "20261126", "b": "20261128"} and asked == ["b"]


def test_game_without_a_date_is_not_saved(tmp_data, monkeypatch):
    """日付を確かめられない新しい試合は保存しない（次の回にまた確かめる）。空の日付の行は残さない。"""
    saved = {"bad": _g("bad", "")}
    dates, asked = _run(monkeypatch, tmp_data, saved, [_g("bad", ""), _g("new", "20261203")], {})
    assert dates == {} and asked == ["bad", "new"]
