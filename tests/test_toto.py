import json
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


def test_parse_result_text_reads_the_text_shown_before_the_announcement():
    """試合のあと、くじの結果が発表されるまでの文（2026-12-11 の夜に、試合の終わった直後の取得で初めて見た形）。"""
    assert toto.parse_result_text("島根 vs 琉球 くじ結果発表前 結果発表日：2026年12月11日（金）") == \
        {"home": "島根", "away": "琉球", "status": "発表前"}


def test_results_before_the_announcement_are_not_errors_and_clear_an_earlier_unknown(tmp_data, monkeypatch):
    """発表前の試合は保存せず、失敗にもしない。前の取得で「不明」として残した同じ試合は消す（発表されたら、そのとき入る）。"""
    (tmp_data / "winner").mkdir(parents=True)
    known = {"gid": "0439-5P", "home": "A", "away": "B", "status": "当せん", "label": "A勝利1～3点差", "home_score": 80,
             "away_score": 78, "win_no": 1, "payout_yen": 500}
    stale = {"gid": "0439-5Q", "status": "不明", "text": "C vs D くじ結果発表前 結果発表日：2026年12月11日（金）"}
    (tmp_data / "winner/results.json").write_text(json.dumps({"0439-5P": known, "0439-5Q": stale}, ensure_ascii=False), encoding="utf-8")
    before = "{h} vs {a} くじ結果発表前 結果発表日：2026年12月11日（金）"
    _serve(monkeypatch, "<html><head><title>スポーツくじ「WINNER」</title></head><body>" + WEEK
           + LINK.format(c="5P", t="A vs B A勝利1～3点差 80 - 78 1 当せん金：500円")
           + LINK.format(c="5Q", t=before.format(h="C", a="D")) + LINK.format(c="5R", t=before.format(h="E", a="F")) + "</body></html>")
    res, unknown = toto.parse_results(LINK.format(c="5Q", t=before.format(h="C", a="D")))
    assert [(r["gid"], r["status"]) for r in res] == [("0439-5Q", "発表前")] and unknown == []
    assert toto.cmd_results(1) == 0
    saved = json.loads((tmp_data / "winner/results.json").read_text(encoding="utf-8"))
    assert saved == {"0439-5P": known}


def test_parse_result_text_rejects_unknown():
    with pytest.raises(ValueError):
        toto.parse_result_text("A vs B 特払 ー")


def test_unknown_text_kept_out():
    a = '<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x&commodityId={c}&holdCntId=0439">{t}</a>'
    html = a.format(c="5N", t="岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 3 当せん金：1,040円") + a.format(c="5P", t="A vs B 特払 ー")
    res, unknown = toto.parse_results(html)
    # 読めない文の試合も「不明」として残す（あとで推定の払戻で採点しないため。レビュー M2）
    assert [(r["gid"], r["status"]) for r in res] == [("0439-5N", "当せん"), ("0439-5P", "不明")]
    assert unknown == ["A vs B 特払 ー"]


def test_result_link_without_ids_is_unknown():
    """試合の番号が読めないリンクは、黙って捨てずに「読めない文」に数える。"""
    text = "岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 3 当せん金：1,040円"
    assert toto.parse_results(f'<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x">{text}</a>') == ([], [text])


WEEK = '<a class="SPIN067__select__week__btn--prev" href="WeekSubtract.form">前の週</a>'
LINK = '<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x&commodityId={c}&holdCntId=0439">{t}</a>'


def test_results_keep_known_and_record_unknown(tmp_data, monkeypatch):
    """前に読めた結果は、あとで読めなくなっても上書きしない。初めての読めない結果は「不明」で残し、失敗で終える。"""
    (tmp_data / "winner").mkdir(parents=True)
    known = {"gid": "0439-5P", "home": "A", "away": "B", "status": "当せん", "label": "A勝利1～3点差", "home_score": 80,
             "away_score": 78, "win_no": 1, "payout_yen": 500}
    (tmp_data / "winner/results.json").write_text(json.dumps({"0439-5P": known}, ensure_ascii=False), encoding="utf-8")
    _serve(monkeypatch, "<html><head><title>スポーツくじ「WINNER」</title></head><body>" + WEEK
           + LINK.format(c="5P", t="A vs B 特払 ー") + LINK.format(c="5Q", t="C vs D 特払 ー") + "</body></html>")
    assert toto.cmd_results(1) == 1
    saved = json.loads((tmp_data / "winner/results.json").read_text(encoding="utf-8"))
    assert saved["0439-5P"] == known and saved["0439-5Q"]["status"] == "不明"


def test_results_fixtures():
    res, unknown = toto.parse_results(raw("toto_results_cancel.html"))
    assert not unknown and any(r["status"] == "不成立" for r in res)
    assert "WeekSubtract.form" in toto.prev_week_url(raw("toto_results.html"), toto.RESULTS)


def _serve(monkeypatch, html: str) -> None:
    """cmd_* が取りに行くページを html にする（通信しない）。"""
    monkeypatch.setattr(toto, "_session", lambda: None)
    monkeypatch.setattr(toto.common, "follow", lambda sess, url: (url, html))


def test_list_keeps_only_bleague(tmp_data, monkeypatch):
    """くじの一覧に代表戦などBリーグ以外の試合があっても、予報・採点の対象にしない（レビュー I3）。"""
    html = raw("toto_list.html").replace('id="gameAssortment">B.PREMIER</p>', 'id="gameAssortment">男子日本代表</p>', 1)
    _serve(monkeypatch, html)
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert toto.cmd_list() == 0
    saved = [g for f in (tmp_data / "winner/games").glob("*.json") for g in json.loads(f.read_text(encoding="utf-8")).values()]
    every = toto.parse_list(html, date(2026, 12, 4))
    other = [g for g in every if g["league"] == "男子日本代表"]
    assert other and len(saved) == len(every) - len(other)
    assert {g["league"] for g in saved} <= {"B.PREMIER", "B.ONE"}


MAINT = "<html><head><title>メンテナンスのお知らせ</title></head><body>ただいまメンテナンス中です</body></html>"
WINNER_PAGE = '<html><head><title>スポーツくじ「WINNER」</title></head><body>{}</body></html>'


def test_list_fails_on_unexpected_page(tmp_data, monkeypatch):
    """くじのページでない（メンテナンス）・試合のかたまりがあるのに読めない（形の変更）ときは、0件の成功にせず失敗で終える（レビュー I2）。"""
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    _serve(monkeypatch, MAINT)
    assert toto.cmd_list() == 1
    _serve(monkeypatch, WINNER_PAGE.format("<button onclick=\"fwdVictoryForecast('0440','51')\">試合</button>"))
    assert toto.cmd_list() == 1
    assert not (tmp_data / "winner/games").exists()


def test_list_with_no_games_on_sale(tmp_data, monkeypatch):
    """くじのページで、販売中の試合が本当に無いときは成功（シーズンの合間など）。"""
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    _serve(monkeypatch, WINNER_PAGE.format("販売中のくじはありません"))
    assert toto.cmd_list() == 0


def test_results_fail_on_unexpected_page(tmp_data, monkeypatch):
    """くじ結果のページに週の切り替えが無い（メンテナンス・形の変更）ときは失敗で終え、何も書かない。"""
    _serve(monkeypatch, MAINT)
    assert toto.cmd_results(1) == 1 and not (tmp_data / "winner/results.json").exists()


@pytest.mark.parametrize("sport, name, want", [
    ("soccer", "明治安田J1リーグ", "J1リーグ"), ("soccer", "Ｊ２リーグ", "J2リーグ"), ("soccer", "J3", "J3リーグ"),
    ("soccer", "J1昇格プレーオフ", "J1昇格プレーオフ"), ("soccer", "天皇杯", "天皇杯"),
    ("basket", "Ｂ.PREMIER", "B.PREMIER"), ("basket", "B.ONEリーグ", "B.ONE"), ("basket", "男子日本代表", "男子日本代表")])
def test_league_name(sport, name, want):
    assert toto.league_name(name, sport) == want


def test_unknown_league_is_a_failure(tmp_data, monkeypatch, capsys):
    """知らないリーグの名前が出たら、ほかの試合は保存したうえで失敗にする（公式の表記が変わって対象が黙って0件にならないように。監査 H2）。"""
    html = raw("toto_list.html").replace('id="gameAssortment">B.PREMIER</p>', 'id="gameAssortment">B.NEWNAME</p>', 1)
    _serve(monkeypatch, html)
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    assert toto.cmd_list() == 1
    assert "B.NEWNAME" in capsys.readouterr().out and list((tmp_data / "winner/games").glob("*.json"))


def test_result_whose_number_does_not_fit_the_score_is_unknown():
    """スコアと当たりの番号・文が合わないバスケの結果は「不明」にする（監査 L19）。"""
    from samples import OPTS
    a = '<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x&commodityId=5N&holdCntId=0439">{t}</a>'
    ok, bad = "岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 3 当せん金：1,040円", "岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 4 当せん金：1,040円"
    assert toto.parse_results(a.format(t=ok), OPTS)[0][0]["status"] == "当せん"
    res, unknown = toto.parse_results(a.format(t=bad), OPTS)
    assert res[0]["status"] == "不明" and "合わない" in unknown[0]


def test_odds_go_on_after_a_network_error(tmp_data, monkeypatch):
    """1試合の通信の失敗で、残りの試合を飛ばさない（監査 L3）。"""
    import common
    import requests
    from samples import GAME
    common.save_json("winner/games/20261204.json", {g: dict(GAME, gid=g, commodity=g[-2:]) for g in ("0440-51", "0440-52")})
    monkeypatch.setenv("NOW_JST", "2026-12-04T07:10")
    monkeypatch.setattr(toto, "_session", lambda: None)
    tried = []

    def follow(sess, url):
        tried.append(url)
        raise requests.ConnectionError("x")
    monkeypatch.setattr(common, "follow", follow)
    assert toto.cmd_odds("20261204") == 1 and len(tried) == 2
