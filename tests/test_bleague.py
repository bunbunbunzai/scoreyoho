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

    def fake_fetch(league, year, mon, day=""):
        calls.append((mon, day))
        return [{"key": f"k-{mon}{day}", "league": "B.PREMIER", "date": "20261204", "state": "FINAL"}]
    monkeypatch.setattr(bleague, "fetch", fake_fetch)
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20261204")
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert bleague.main(["--league", "premier"]) == 0 and calls == [("all", "")]
    calls.clear()
    assert bleague.main(["--league", "premier"]) == 0 and calls == [("12", "03"), ("12", "04")]   # 2回目からは日ごと（前の日と今日）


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
    monkeypatch.setattr(bleague, "fetch", lambda league, year, mon, day="": [dict(g) for g in fetched])
    monkeypatch.setattr(bleague, "detail_date", fake_detail)
    monkeypatch.setenv("NOW_JST", now)
    assert bleague.main(["--league", "premier", "--mon", "12"]) == 0      # 月を指定して取る回（見出しの日付を使う）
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


# ---- 日ごとに取る（公式の一覧は、月だけを指定すると、その月の最初の試合日の試合しか返さない）----

def _saved(tmp_data, games, league="premier"):
    (tmp_data / "bleague" / "2026").mkdir(parents=True, exist_ok=True)
    (tmp_data / "bleague" / "2026" / f"{league}.json").write_text(json.dumps(games), encoding="utf-8")


def _final(key, d, home="横浜BC", away="島根"):
    return {"key": key, "league": "B.PREMIER", "date": d, "home": home, "away": away, "home_score": 80, "away_score": 70, "state": "FINAL"}


def test_days_to_fetch_covers_every_day_after_the_last_final():
    """最後に最終スコアを保存した日の次の日から今日まで。少なくとも前の日と今日は取り直す。"""
    cur = {"a": _final("a", "20261204")}
    assert bleague.days_to_fetch(cur, date(2026, 12, 6)) == [date(2026, 12, 5), date(2026, 12, 6)]
    assert bleague.days_to_fetch(cur, date(2026, 12, 8)) == [date(2026, 12, d) for d in (5, 6, 7, 8)]
    done = {"a": _final("a", "20261206")}
    assert bleague.days_to_fetch(done, date(2026, 12, 7)) == [date(2026, 12, 6), date(2026, 12, 7)]
    assert bleague.days_to_fetch(done, date(2027, 1, 1)) is None            # 長くあいたら None（今季すべてを取り直す）
    assert bleague.days_to_fetch({"x": {"key": "x", "date": "20261204", "state": ""}}, date(2026, 12, 6)) == [date(2026, 12, 5), date(2026, 12, 6)]


def test_later_runs_fetch_day_by_day_and_date_the_games_by_the_day(tmp_data, monkeypatch):
    """2026-12-06：月だけの指定では 12/4 の試合しか返らず、12/5 と 12/6 の結果が抜けた。日を指定して取り、その日付で保存する。"""
    _saved(tmp_data, {"506612": _final("506612", "20261204")})
    by_day = {"05": [dict(_final("506621", "", "神戸", "A千葉"))], "06": [dict(_final("506626", "", "佐賀", "島根"))]}
    calls, asked = [], []

    def fake_fetch(league, year, mon, day=""):
        calls.append((year, mon, day))
        return [dict(g, date=f"2026{mon}{day}") for g in by_day.get(day, [])]      # fetch は、取った日の日付を入れて返す
    pages = {"506621": "20261205", "506626": "20261206"}
    monkeypatch.setattr(bleague, "fetch", fake_fetch)
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: asked.append(key) or pages[key])
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:50")
    assert bleague.main(["--league", "premier"]) == 0
    assert calls == [(2026, "12", "05"), (2026, "12", "06")]
    out = json.loads((tmp_data / "bleague" / "2026" / "premier.json").read_text(encoding="utf-8"))
    assert {k: g["date"] for k, g in out.items()} == {"506612": "20261204", "506621": "20261205", "506626": "20261206"}
    assert asked == ["506621", "506626"]              # 取った日ごとに、試合ページ1つでその日の試合かを確かめる


def test_day_fetch_corrects_a_wrongly_saved_date(tmp_data, monkeypatch):
    """日を指定して取った試合の日付は、保存済みの日付より確かなので、違っていれば直す。"""
    _saved(tmp_data, {"506621": _final("506621", "20261204"), "z": _final("z", "20261204")})
    monkeypatch.setattr(bleague, "fetch", lambda league, year, mon, day="": [_final("506621", f"2026{mon}{day}")] if day == "05" else [])
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20261205")
    monkeypatch.setenv("NOW_JST", "2026-12-05T22:50")
    assert bleague.main(["--league", "premier"]) == 0
    out = json.loads((tmp_data / "bleague" / "2026" / "premier.json").read_text(encoding="utf-8"))
    assert out["506621"]["date"] == "20261205" and out["z"]["date"] == "20261204"


def _same_games_for_any_day(keys):
    """公式の一覧の実際の動き（2026-12-08 に確認）：試合の無い日を指定すると、前の試合日の試合がそのまま返る。
    fetch は、返ってきた試合に「指定した日」の日付を入れて返す。"""
    def fake_fetch(league, year, mon, day=""):
        return [_final(k, f"2026{mon}{day}") for k in keys]
    return fake_fetch


def _dates(tmp_data):
    out = json.loads((tmp_data / "bleague" / "2026" / "premier.json").read_text(encoding="utf-8"))
    return {k: g["date"] for k, g in out.items()}


def test_a_day_without_games_does_not_move_the_last_games_to_that_day(tmp_data, monkeypatch, capsys):
    """2026-12-08：12/8（試合なし）を指定したら 12/7 の試合が返り、その5試合の日付を 12/8 に書き換えてしまった。
    試合ページで日付を確かめ、指定した日と違えば「その日は試合なし」として何も変えない。"""
    keys = ["506628", "506629"]
    _saved(tmp_data, {k: _final(k, "20261207") for k in keys})
    monkeypatch.setattr(bleague, "fetch", _same_games_for_any_day(keys))
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20261207")
    monkeypatch.setenv("NOW_JST", "2026-12-08T01:50")
    assert bleague.main(["--league", "premier"]) == 0
    assert _dates(tmp_data) == {"506628": "20261207", "506629": "20261207"}
    out = capsys.readouterr().out
    assert "12/7 2/2" in out and "12/8 試合なし" in out


def test_games_that_were_moved_to_the_wrong_day_are_put_back(tmp_data, monkeypatch):
    """書き換えてしまった日付（12/7 の試合が 12/8 になっている）は、次の回に 12/7 を取り直して元に戻る。"""
    keys = ["506628", "506629"]
    _saved(tmp_data, {k: _final(k, "20261208") for k in keys})
    monkeypatch.setattr(bleague, "fetch", _same_games_for_any_day(keys))
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20261207")
    monkeypatch.setenv("NOW_JST", "2026-12-08T06:50")
    assert bleague.main(["--league", "premier"]) == 0
    assert _dates(tmp_data) == {"506628": "20261207", "506629": "20261207"}


def test_a_day_that_cannot_be_checked_is_left_as_it_is(tmp_data, monkeypatch, capsys):
    """試合ページが読めないときは、その日の一覧は保存しない（保存済みの内容は変えない。次の回にまた確かめる）。"""
    _saved(tmp_data, {"506628": _final("506628", "20261207")})
    monkeypatch.setattr(bleague, "fetch", _same_games_for_any_day(["506628", "new"]))
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: None)
    monkeypatch.setenv("NOW_JST", "2026-12-08T06:50")
    assert bleague.main(["--league", "premier"]) == 0
    assert _dates(tmp_data) == {"506628": "20261207"}
    assert "確かめられ" in capsys.readouterr().out


def test_confirm_day():
    games = [_final("a", "20261208"), _final("b", "20261208")]
    assert bleague.confirm_day(games, "20261208", lambda key: "20261208") == "ok"
    assert bleague.confirm_day(games, "20261208", lambda key: "20261207") == "other"
    assert bleague.confirm_day(games, "20261208", lambda key: None) == "unknown"
    asked = []
    bleague.confirm_day(games, "20261208", lambda key: asked.append(key) or "20261208")
    assert asked == ["a"]                             # 確かめるのは1試合だけ（同じ一覧の試合は同じ日）


def test_january_days_use_the_season_year_in_the_request(tmp_data, monkeypatch):
    """1月の試合も、年の指定は今季の年（2026）のまま。保存する日付は実際の年（2027）。"""
    _saved(tmp_data, {"a": _final("a", "20261231")})
    calls = []

    def fake_fetch(league, year, mon, day=""):
        calls.append((year, mon, day))
        return [_final("n", f"2027{mon}{day}")] if (mon, day) == ("01", "02") else []
    monkeypatch.setattr(bleague, "fetch", fake_fetch)
    monkeypatch.setattr(bleague, "detail_date", lambda sess, key: "20270102")
    monkeypatch.setenv("NOW_JST", "2027-01-02T22:50")
    assert bleague.main(["--league", "premier"]) == 0
    assert calls == [(2026, "01", "01"), (2026, "01", "02")]
    out = json.loads((tmp_data / "bleague" / "2026" / "premier.json").read_text(encoding="utf-8"))
    assert out["n"]["date"] == "20270102"


def test_long_gap_takes_the_whole_season_again(tmp_data, monkeypatch):
    """最後の最終スコアから長くあいたら、日ごとではなく今季すべてを取り直す（抜けを残さない）。"""
    _saved(tmp_data, {"a": _final("a", "20261118")})
    calls = []
    monkeypatch.setattr(bleague, "fetch", lambda league, year, mon, day="": calls.append((mon, day)) or [])
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert bleague.main(["--league", "premier"]) == 0 and calls == [("all", "")]


class _Resp:
    def __init__(self, d):
        self._d = d

    def json(self):
        return self._d


def test_fetch_asks_for_the_day_and_dates_the_games(monkeypatch):
    """日を指定した取得は、URL に day を入れ、見出しの無い一覧の試合に、その日の日付を入れる。"""
    urls = []

    class Sess:
        def __init__(self, interval):
            pass

        def get(self, url):
            urls.append(url)
            return _Resp({"topics": [LI.format(k="506621", h="神戸", a="A千葉", hs="77", as_="74", st="FINAL")], "index": None})
    monkeypatch.setattr(bleague.common, "PoliteSession", Sess)
    games = bleague.fetch("premier", 2026, "12", "05")
    assert len(urls) == 1 and "mon=12" in urls[0] and "day=05" in urls[0] and "year=2026" in urls[0]
    assert [(g["key"], g["date"], g["state"]) for g in games] == [("506621", "20261205", "FINAL")]
    urls.clear()
    assert bleague.fetch("premier", 2026, "01", "09")[0]["date"] == "20270109"      # 1〜6月は次の年
    urls.clear()
    bleague.fetch("premier", 2026, "all")
    assert "day=" not in urls[0]                       # 月や今季すべての指定のときは、これまでどおり day を付けない
