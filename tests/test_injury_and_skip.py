"""けが人の補正（injury.py・form.injury_points）と、くもりの見送り（score.is_skip）。2026-12-27 の試合から。"""
from datetime import date, datetime

import pytest

import build
import common
import digest
import forecast
import form
import injury
import score
import sitekit
import xpost
from samples import BG, GAME, OPTS

ROWS = [("12月24日/", "B.PREMIER", "大阪エヴェッサ", "D. J. Stephens"), ("12月15日/", "B.PREMIER", "千葉ジェッツ", "ウィリアムス ニカ"),
        ("9月16日/12月23日", "B.ONE", "ライジングゼファー福岡", "Sage Tolbert III"), ("11月28日/", "B1", "アルティーリ千葉", "Brandon Ashley"),
        ("12月28日/", "B.ONE", "福井ブローウィンズ", "Old Season"), ("9月4日/8月28日", "B.PREMIER", "長崎ヴェルカ", "Old Season")]


def page(rows=ROWS, head="公示日/抹消日,リスト登録日,再登録不可期日,リーグ,所属クラブ,氏名,公示事由"):
    tr = lambda cs, t: "<tr>" + "".join(f"<{t}>{c}</{t}>" for c in cs) + "</tr>"   # noqa: E731
    return ("<table><tr><td>別の表</td></tr></table><table><thead>" + tr(head.split(","), "th") + "</thead><tbody>"
            + "".join(tr((d, "", "", lg, c, n, "右膝"), "td") for d, lg, c, n in rows) + "</tbody></table>")


def test_parse_reads_this_season_only_and_keeps_no_names():
    got = injury.parse(page(), 2026, "20261225")
    assert got == [{"league": "B.ONE", "team": "福岡", "from": "20260916", "to": "20261223", "foreign": True},
                   {"league": "B.PREMIER", "team": "千葉J", "from": "20261215", "to": None, "foreign": False},
                   {"league": "B.PREMIER", "team": "大阪", "from": "20261224", "to": None, "foreign": True}]
    assert injury.parse(page([("1月8日/", *ROWS[0][1:])]), 2026, "20270110")[0]["from"] == "20270108"


@pytest.mark.parametrize("html", ["<p>メンテナンス中</p>", page(head="日付/抹消日,a,b,リーグ,クラブ,名前,事由"), page(ROWS[3:4]),
                                  page([("12月1日/", "B.ONE", "知らないクラブ", "A B")])])
def test_parse_refuses_a_changed_page(html):
    with pytest.raises(ValueError):
        injury.parse(html, 2026, "20261225")


class _Sess:
    def __init__(self, text):
        self.text = text

    def __call__(self, _interval):
        return self

    def get(self, _url):
        if self.text is None:
            raise RuntimeError("503")
        return self


def test_fetch_failure_keeps_the_last_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SCORE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NOW_JST", "2026-12-25T17:50")
    monkeypatch.setattr(common, "PoliteSession", _Sess(None))
    assert injury.main() == 1 and injury.load("20261227")["list"] == []       # 一度も取れていない：知らせる。補正なし
    monkeypatch.setattr(common, "PoliteSession", _Sess(page()))
    assert injury.main() == 0 and len(injury.load("20261227")["list"]) == 3
    monkeypatch.setattr(common, "PoliteSession", _Sess(None))
    monkeypatch.setenv("NOW_JST", "2026-12-28T17:50")
    assert injury.main() == 0 and len(injury.load("20261228")["list"]) == 3   # 3日までは前の一覧で続ける
    monkeypatch.setenv("NOW_JST", "2026-12-29T17:50")
    assert injury.main() == 1 and len(injury.load("20261229")["list"]) == 3   # それより長いと知らせる（一覧は使い続ける）
    monkeypatch.setattr(common, "PoliteSession", _Sess(page(ROWS[:1])))
    assert injury.main() == 1 and len(injury.load("20261229")["list"]) == 3   # 急に減った一覧は使わない
    assert "離脱の一覧を取れない" in capsys.readouterr().out


def _season():
    teams = ["A", "B", "C", "D"]
    out = []
    for i in range(40):
        h, a = teams[i % 4], teams[(i + 1 + i // 4 % 3) % 4]
        if h != a:
            d = date(2026, 11, 1).toordinal() + i
            out.append({"date": date.fromordinal(d).strftime("%Y%m%d"), "tipoff": "", "home": h, "away": a, "home_score": 80 + i % 7,
                        "away_score": 78, "state": "FINAL", "league": "B.ONE"})
    return out


def _inj(team, start, end=None, foreign=True):
    return {"league": "B.ONE", "team": team, "from": start, "to": end, "foreign": foreign}


def test_a_new_absence_lowers_the_margin_and_a_return_raises_it():
    g, day = _season(), "20261227"
    base = form.rating_guide(g, "A", "B", day)
    new = [_inj("A", "20261226")]
    assert form.injury_points(g, new, "A", "B", day) == pytest.approx(-form.INJURY_PT)
    assert form.rating_guide(g, "A", "B", day, new) == pytest.approx(base - form.INJURY_PT, abs=.11)
    assert form.injury_points(g, new, "B", "A", day) == pytest.approx(form.INJURY_PT)          # 相手の離脱はプラス
    long_ = form.injury_points(g, [_inj("A", "20260901")], "A", "B", day)
    assert -form.INJURY_PT / 2 < long_ < 0                                                     # 長い離脱は強さにもう入っている
    assert form.injury_points(g, [_inj("A", "20260901", "20261226")], "A", "B", day) > 1       # 復帰すると上がる


def test_the_correction_uses_only_what_was_known_and_starts_on_the_switch_day():
    g = _season()
    assert form.injury_points(g, [_inj("A", "20261227")], "A", "B", "20261227") == 0           # 当日の公示は前の夜には分からない
    assert form.injury_points(g, [_inj("A", "20261220", foreign=False)], "A", "B", "20261227") == 0
    assert form.injury_points(g, [_inj("A", "20261220")], "A", "B", "20261226") == 0           # 切り替えの前の試合は動かさない
    assert form.rating_guide(g, "A", "B", "20261227", []) == form.rating_guide(g, "A", "B", "20261227")


def test_digest_shows_the_correction_from_the_switch_day():
    g27 = dict(GAME, date="20261227", deadline="2026-12-27T18:55:00+09:00")
    inj = [dict(_inj("横浜BC", "20261220"), league="B.PREMIER")]
    assert "離脱の一覧" not in digest.digest(GAME, BG, OPTS, inj)
    assert "外国籍選手：横浜BC 1人、島根 0人" in digest.digest(g27, BG, OPTS, inj)
    assert "けが人の補正なし" in digest.digest(g27, BG, OPTS)


def test_model_number_follows_the_game_day():
    assert [forecast.model_on(d) for d in ("20261226", "20261227", None)] == [3, 4, 4]
    assert forecast.finalize({"mu": 3.0, "sigma": 12.0, "date": "20261226"}, OPTS)["model"] == 3


def _row(gid, conf, win, day="20261227", pay=1200):
    return {"date": day, "gid": gid, "league": "B.ONE", "home": "香川", "away": "熊本", "status": "当せん", "win_no": str(win), "label": "香川勝利1～3点差",
            "home_score": "80", "away_score": "78", "payout_yen": str(pay), "est": "0", "honmei": "1", "taikou": "2", "tanana": "3",
            "confidence": conf, "sport": "basket"}


def test_skip_starts_on_the_switch_day_and_all_games_stay():
    rows = [_row("a", "A", 1), _row("b", "C", 9), _row("c", "C", 1, "20261226"), _row("d", "B", 9)]
    assert [score.is_skip(r) for r in rows] == [False, True, False, False] and not score.is_skip(None)
    names = [(n[:6], [r["gid"] for r in rs]) for n, rs in sitekit.skip_groups(rows)]
    assert names == [("見送りを除く", ["a", "d"]), ("見送り（くも", ["b"]), ("全試合", ["a", "b", "d"])]
    assert sitekit.kept_text(rows) == "見送り（くもり）の1試合を除くと、3試合のうち的中2試合・回収率133.3%。"
    assert sitekit.kept_text(rows[2:]) == "" and "とも見送り" in sitekit.kept_text(rows[1:2])
    html = build.skip_section(rows)
    assert 'id="skip"' in html and html.count("<tr>") == 4 and "全試合" in html
    assert "最初の試合が終わると" in build.skip_section(rows[2:3])
    assert score.summary(rows, score.DEFAULT, "0")["games"] == 4                                # 全試合の数え方は変えない


def test_x_result_post_shows_both_numbers():
    now = datetime(2026, 12, 27, 23, 30, tzinfo=common.JST)
    led = {r["gid"]: r for r in (_row("g1", "A", 1), _row("g2", "C", 9))}
    day = {g: dict(gid=g, home="香川", away="熊本", league="B.ONE", deadline="2026-12-27T14:00:00+09:00", tipoff="14:05", date="20261227") for g in led}
    data = {"now": now, "games": {"20261227": day}, "preds": {g: {"gid": g} for g in led}, "ledger": led, "options": OPTS}
    t = xpost.kekka_text(data, "20261227")
    assert "2試合" in t and "回収率（◎〇▲を各200円）：100.0%" in t and "くもり（見送り）を除く1試合：当たり1・回収率200.0%" in t
    assert xpost.weighted_len(t) <= xpost.LIMIT
