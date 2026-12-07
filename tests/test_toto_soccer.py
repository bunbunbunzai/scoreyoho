"""くじ公式のサッカーのページ（見本は 2026-12-06 に取ったもの）。"""
from datetime import date

import pytest

import soccer
import toto
from conftest import raw

DAY = date(2026, 12, 6)


def test_han_makes_fullwidth_letters_halfwidth():
    assert [toto.han(s) for s in ("Ｇ大阪", "東京Ｖ", "Ｃ大阪", "川崎Ｆ", "横浜FM", "柏")] == ["G大阪", "東京V", "C大阪", "川崎F", "横浜FM", "柏"]


def test_soccer_list_reads_only_the_games_on_sale():
    games = toto.parse_list(raw("toto_soccer_list.html"), DAY, sport="soccer")
    assert len(games) == 8 and len({g["gid"] for g in games}) == 8          # 販売前の42試合は入らない
    assert {g["league"] for g in games} == {"天皇杯"} and {g["date"] for g in games} == {"20261209"}
    assert all(g["sport"] == "soccer" for g in games)
    g = games[0]
    assert (g["gid"], g["hold"], g["commodity"], g["league"], g["section"], g["tipoff"], g["venue"], g["home"], g["away"],
            g["home_tid"], g["away_tid"], g["deadline"]) == \
        ("0441-20", "0441", "20", "天皇杯", "", "18:00", "パナスタ", "G大阪", "浦和", "012", "022", "2026-12-09T17:50:00+09:00")
    assert [g["home"] + " vs " + g["away"] for g in games[1:3]] == ["町田 vs 東京V", "鹿島 vs C大阪"]


def test_basket_list_is_read_as_before_and_has_no_sport_field():
    g = toto.parse_list(raw("toto_list.html"), date(2026, 12, 4))[0]
    assert g["gid"] == "0440-51" and "sport" not in g


@pytest.mark.parametrize("sport, league, want", [
    (None, "B.PREMIER", True), (None, "B.ONE", True), (None, "国際強化試合", False),
    ("soccer", "J1リーグ", True), ("soccer", "J2リーグ", True), ("soccer", "J3リーグ", True), ("soccer", "天皇杯", True),
    ("soccer", "JリーグYBCルヴァンカップ", True), ("soccer", "リーグカップ戦", True), ("soccer", "国際親善試合", False),
    ("soccer", "B.PREMIER", False)])
def test_is_target(sport, league, want):
    g = {"league": league, **({"sport": sport} if sport else {})}
    assert toto.is_target(g) is want


def test_soccer_game_page_gives_the_18_choices_in_number_order():
    p = toto.parse_game(raw("toto_soccer_game.html"), sport="soccer")
    assert (p["kai"], p["home_full"], p["away_full"]) == (441, "ガンバ大阪", "浦和レッズ")
    assert len(p["labels"]) == 18 and len(p["odds"]) == 18 and all(isinstance(o, float) and o > 1 for o in p["odds"])
    assert p["labels"] == [soccer.official(no, "G大阪", "浦和") for no in range(1, 19)]
    assert p["labels"][14] == "0 - 0" and p["labels"][7] == "0 - 1"            # ページの並び（引き分けが先）でなく、番号の順
    assert len(p["vote"]) == 3 and 98 <= sum(p["vote"]) <= 102
    assert p["odds_at"].startswith("2026-12-06T") and p["odds_at"].endswith("+09:00")


def test_soccer_full_names_are_made_halfwidth_too():
    html = raw("toto_soccer_game.html").replace("ガンバ大阪", "横浜ＦＣ").replace("浦和レッズ", "ＦＣ東京")
    p = toto.parse_game(html, sport="soccer")
    assert (p["home_full"], p["away_full"]) == ("横浜FC", "FC東京")


def test_soccer_game_page_without_all_18_numbers_is_an_error():
    html = raw("toto_soccer_game.html").replace('id="serialNumImg"', 'id="x"', 1)
    with pytest.raises(ValueError):
        toto.parse_game(html, sport="soccer")


# ---- 取得（通信しない） ----

import json  # noqa: E402

MAINT = "<html><head><title>メンテナンスのお知らせ</title></head><body>ただいまメンテナンス中です</body></html>"


def _serve(monkeypatch, pages: dict) -> None:
    """アドレスに含まれる言葉で、返すページを決める（最初に合ったもの）。"""
    def follow(sess, url):
        for key, html in pages.items():
            if key in url:
                return url, html
        raise AssertionError(f"思っていないアドレス: {url}")
    monkeypatch.setattr(toto, "_session", lambda: None)
    monkeypatch.setattr(toto.common, "follow", follow)


def _saved(tmp_data) -> dict:
    return {g["gid"]: g for f in (tmp_data / "winner/games").glob("*.json") for g in json.loads(f.read_text(encoding="utf-8")).values()}


def test_list_saves_basket_and_soccer_games_together(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:30")
    _serve(monkeypatch, {"ScheduleSuccer": raw("toto_soccer_list.html"), "ScheduleBasket": raw("toto_list.html")})
    assert toto.cmd_list() == 0
    saved = _saved(tmp_data)
    soccer_games = [g for g in saved.values() if g.get("sport") == "soccer"]
    assert len(soccer_games) == 8 and {g["date"] for g in soccer_games} == {"20261209"}
    assert any(g["league"] == "B.PREMIER" and "sport" not in g for g in saved.values())
    day = json.loads((tmp_data / "winner/games/20261209.json").read_text(encoding="utf-8"))
    assert day["0441-20"]["home"] == "G大阪" and day["0441-20"]["sport"] == "soccer"


def test_list_keeps_the_basket_games_when_the_soccer_page_is_down(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:30")
    _serve(monkeypatch, {"ScheduleSuccer": MAINT, "ScheduleBasket": raw("toto_list.html")})
    assert toto.cmd_list() == 1                       # 失敗として知らせる
    saved = _saved(tmp_data)
    assert saved and all("sport" not in g for g in saved.values())


def _one_soccer_game(tmp_data, **over) -> dict:
    g = {**toto.parse_list(raw("toto_soccer_list.html"), DAY, sport="soccer")[0], **over}
    p = tmp_data / "winner/games/20261209.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({g["gid"]: g}, ensure_ascii=False), encoding="utf-8")
    return g


def test_odds_for_a_soccer_game_are_saved_in_number_order(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:30")
    _one_soccer_game(tmp_data)
    _serve(monkeypatch, {"ClosingGameSuccer.form?commodityId=20&holdCntId=0441": raw("toto_soccer_game.html")})
    assert toto.cmd_odds("20261209") == 0
    line = json.loads((tmp_data / "winner/odds/20261209/0441-20.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert len(line["odds"]) == 18 and len(line["vote"]) == 3 and line["at"].startswith("2026-12-06T")
    g = _saved(tmp_data)["0441-20"]
    assert (g["kai"], g["home_full"], g["away_full"]) == (441, "ガンバ大阪", "浦和レッズ")
    assert not (tmp_data / "winner/basket_options.json").exists()          # バスケの選択肢には触らない


def test_odds_stop_when_the_choices_are_not_the_official_18(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:30")
    _one_soccer_game(tmp_data, home="別のチーム")                  # 「○○が4得点以上で勝利」の文が合わなくなる
    _serve(monkeypatch, {"ClosingGameSuccer": raw("toto_soccer_game.html")})
    assert toto.cmd_odds("20261209") == 1
    assert not (tmp_data / "winner/odds/20261209/0441-20.jsonl").exists()


# ---- くじ結果（採点と、チームの材料のもと） ----

def _by(res, home):
    return next(r for r in res if r["home"] == home)


def test_soccer_results_of_this_week():
    res, unknown = toto.parse_soccer_results(raw("toto_soccer_results.html"))
    assert not unknown and len(res) == 30
    kinds = {}
    for r in res:
        kinds[r["status"]] = kinds.get(r["status"], 0) + 1
    assert kinds == {"当せん": 26, "発表前": 3, "不成立": 1}
    r = res[0]
    assert (r["gid"], r["date"], r["league"], r["section"], r["home"], r["away"], r["home_score"], r["away_score"], r["win_no"],
            r["payout_yen"], r["label"], r["sport"]) == \
        ("0440-28", "20261206", "J1リーグ", "第18節", "柏", "福岡", 1, 0, 1, 1520, "柏勝利 1-0", "soccer")
    assert _by(res, "G大阪")["away"] == "横浜FM" and _by(res, "G大阪")["win_no"] == 15          # 全角の英字は半角に
    r = _by(res, "山形")
    assert (r["home_score"], r["away_score"], r["win_no"], r["label"], r["payout_yen"]) == (3, 3, 18, "引き分け 3-3以上", 4320)
    r = _by(res, "愛媛")
    assert (r["status"], r["label"], r["win_no"], r["home_score"], r["league"], r["date"]) == ("不成立", "不成立", None, None, "J3リーグ", "20261206")
    assert _by(res, "今治")["status"] == "発表前"
    assert {r["date"] for r in res} == {"20261204", "20261205", "20261206"}


def test_soccer_results_of_the_week_before():
    res, unknown = toto.parse_soccer_results(raw("toto_soccer_results_prev.html"))
    assert not unknown and len(res) == 57 and {r["status"] for r in res} == {"当せん"}
    assert {r["date"] for r in res} == {"20261125", "20261128", "20261129"}
    r = _by(res, "町田")
    assert (r["away"], r["home_score"], r["away_score"], r["win_no"], r["label"]) == ("東京V", 4, 1, 7, "町田勝利 4得点以上")
    assert all(soccer.no_for(r["home_score"], r["away_score"]) == r["win_no"] for r in res)


def test_a_number_that_does_not_fit_the_score_is_not_guessed():
    html = raw("toto_soccer_results.html").replace('list__num u-font-number">1<', 'list__num u-font-number">2<', 1)
    res, unknown = toto.parse_soccer_results(html)
    assert len(unknown) == 1 and "柏" in unknown[0]
    assert res[0]["status"] == "不明" and res[0]["gid"] == "0440-28"


@pytest.mark.parametrize("text, week, want", [
    ("12月6日 (日)", (date(2026, 11, 30), date(2026, 12, 6)), "20261206"),
    ("1月2日 (土)", (date(2026, 12, 28), date(2027, 1, 3)), "20270102"),
    ("12月30日 (水)", (date(2026, 12, 28), date(2027, 1, 3)), "20261230")])
def test_result_dates_take_the_year_from_the_week(text, week, want):
    assert toto.date_in_week(text, week) == want


def test_a_date_outside_the_week_is_an_error():
    with pytest.raises(ValueError):
        toto.date_in_week("3月3日 (水)", (date(2026, 11, 30), date(2026, 12, 6)))


def test_results_command_saves_the_lottery_results_and_the_history(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:50")
    _serve(monkeypatch, {"PGSPIN058": raw("toto_results.html"), "ResultSoccer": raw("toto_soccer_results.html"),
                         "PGSPIN062": raw("toto_soccer_results_prev.html")})
    assert toto.cmd_results(1) == 0
    results = json.loads((tmp_data / "winner/results.json").read_text(encoding="utf-8"))
    r = results["0440-28"]
    assert (r["status"], r["win_no"], r["payout_yen"], r["label"], r["sport"]) == ("当せん", 1, 1520, "柏勝利 1-0", "soccer")
    assert any(v.get("sport") != "soccer" for v in results.values())                  # バスケの結果も入っている
    assert not any(v["status"] == "発表前" for v in results.values())
    hist = json.loads((tmp_data / "soccer/hist.json").read_text(encoding="utf-8"))
    assert len(hist) == 26 + 1 + 57                                                   # 初回はさかのぼる（発表前は入れない）
    h = hist["0440-28"]
    assert h == {"date": "20261206", "league": "J1リーグ", "section": "第18節", "home": "柏", "away": "福岡",
                 "home_score": 1, "away_score": 0, "status": "当せん"}
    assert hist["0440-2T"]["status"] == "不成立"


def test_results_command_fails_when_the_soccer_page_is_down_but_keeps_the_basket_results(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-06T22:50")
    _serve(monkeypatch, {"PGSPIN058": raw("toto_results.html"), "ResultSoccer": MAINT})
    assert toto.cmd_results(1) == 1
    results = json.loads((tmp_data / "winner/results.json").read_text(encoding="utf-8"))
    assert results and not (tmp_data / "soccer/hist.json").exists()
