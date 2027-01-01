"""2027-01-01 に足した3つ：Bリーグの速報スコア（scraper/quick.py と、その表示）・試合カードの勝ち方の内訳・みんなの投票とAI。"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "site", ROOT / "scraper"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import build  # noqa: E402
import data_pages  # noqa: E402
import quick  # noqa: E402
import sitekit  # noqa: E402
import vote_pages  # noqa: E402
from common import JST  # noqa: E402

OPTIONS = json.loads((ROOT / "data" / "winner" / "basket_options.json").read_text(encoding="utf-8"))


def _g(gid="a", home="琉球", away="三河", tipoff="14:05", league="B.PREMIER", **kw):
    return {"gid": gid, "home": home, "away": away, "tipoff": tipoff, "league": league, "date": "20261230",
            "deadline": "2026-12-30T13:55:00+09:00", **kw}


def _b(home="琉球", away="三河", h=84, a=81, state="FINAL", date="20261230"):
    return {"key": "1", "home": home, "away": away, "home_score": h, "away_score": a, "state": state, "date": date, "league": "B.PREMIER"}


NOW = datetime(2026, 12, 30, 16, 10, tzinfo=JST)


def _collect(games, rows, results=None, have=None, ok=True, now=NOW):
    asked = []

    def fetch(key):
        asked.append(key)
        return rows
    return quick.collect("20261230", games, results or {}, have or {}, now, fetch=fetch, confirm=lambda r: ok), asked


def test_quick_takes_only_final_scores_of_the_right_day():
    new, asked = _collect({"a": _g()}, [_b()])
    assert asked == ["premier"] and new["a"]["home_score"] == 84 and new["a"]["away_score"] == 81
    assert _collect({"a": _g()}, [_b(state="試合終了")])[0]["a"]["home_score"] == 84    # 試合の直後は FINAL でなく「試合終了」
    for s in ("4Q", ""):
        assert _collect({"a": _g()}, [_b(state=s)])[0] == {}           # 試合中
    assert _collect({"a": _g()}, [_b(h=None, a=None)])[0] == {}
    assert _collect({"a": _g()}, [_b()], ok=False)[0] == {}            # 別の日の一覧かもしれない
    assert _collect({"a": _g()}, [_b(home="長崎")])[0] == {}


def test_quick_does_not_ask_when_there_is_nothing_to_learn():
    for kw in ({"results": {"a": {"status": "当せん"}}}, {"have": {"a": {}}}, {"now": datetime(2026, 12, 30, 15, 0, tzinfo=JST)}):
        assert _collect({"a": _g()}, [_b()], **kw) == ({}, [])
    assert _collect({"s": _g(league="天皇杯", sport="soccer"), "x": _g(tipoff="未定")}, [_b()]) == ({}, [])


def test_quick_score_is_shown_until_the_lottery_result_comes():
    g, data = _g(), {"quick": {"a": {"home_score": 78, "away_score": 84}}}
    q = sitekit.quick_of(data, g, None)
    assert sitekit.quick_line(g, q) == "速報 78-84（三河の6点差勝ち）"
    sec = build.result_section(g, None, True, quick=q)
    assert "速報 78-84" in sec and "くじの正式な結果が出てから" in sec and "的中" not in sec and "結果待ち" not in sec
    assert sitekit.quick_of(data, g, {"status": "当せん"}) is None and sitekit.quick_of({}, g, None) is None


def test_win_split_follows_the_side_of_the_honmei():
    probs = [8, 9, 10, 11, 9, 6, 4, 2, 9, 8, 7, 6, 5, 3, 2, 1]
    pred = {"probs": probs, "marks": {"◎": 4, "〇": 3, "▲": 2}}
    assert sitekit.win_split(pred, OPTIONS) == ("home", 27, 32)
    assert sum(sitekit.win_split(pred, OPTIONS)[1:]) == sitekit.win_pct(pred, OPTIONS)[0]
    assert sitekit.win_split({**pred, "marks": {"◎": 12}}, OPTIONS) == ("away", 24, 17)
    assert sitekit.win_split({"sport": "soccer", "probs": [5] * 18, "marks": {"◎": 1}}, OPTIONS) is None


def _vote_data(n):
    """n試合：AIはいつもホーム（59%）。投票は最後の4試合だけアウェイに多い（61%）。結果はいつもホームの勝ち。"""
    probs = [8, 9, 10, 11, 9, 6, 4, 2, 9, 8, 7, 6, 5, 3, 2, 1]
    gids = [f"g{i}" for i in range(n)]
    return {"options": OPTIONS, "now": NOW, "ledger": {x: {"gid": x, "status": "当せん", "home_score": 80, "away_score": 70} for x in gids},
            "preds": {x: {"gid": x, "league": "B.PREMIER", "probs": probs, "marks": {"◎": 4}} for x in gids},
            "votes": {x: [39, 61] if i >= n - 4 else [73, 27] for i, x in enumerate(gids)}}


def test_vote_page_counts_hits_and_never_shows_a_games_votes():
    d = _vote_data(40)
    d["ledger"]["g0"]["status"] = "不成立"
    d["votes"]["g1"] = [50, 50]
    xs = vote_pages.items(d, False)
    assert len(xs) == 38 and sum(x["ai"] for x in xs) == 38 and sum(x["crowd"] for x in xs) == 34
    body = vote_pages.page(d, data_pages._page, data_pages._tbl)["body"]
    assert "バスケの38試合" in body and "AIが4試合多く当てている" in body and "試合ごとの投票率は載せていない" in body
    assert "73%" not in body and "61%" not in body and "39%" not in body       # 試合の投票率そのものは出さない
    assert "サッカーの勝敗" not in body
    few = vote_pages.page(_vote_data(5), data_pages._page, data_pages._tbl)["body"]
    assert "バスケの勝敗" not in few and "ここに出す" in few


def test_votes_are_the_last_ones_before_the_deadline(tmp_path):
    p = tmp_path / "data" / "winner" / "odds" / "20261230" / "a.jsonl"
    p.parent.mkdir(parents=True)
    p.write_text("\n".join(json.dumps({"at": f"2026-12-30T{t}:00+09:00", "vote": v}) for t, v in
                           (("07:00", [60, 40]), ("13:50", [55, 45]), ("14:30", [10, 90]))), encoding="utf-8")
    assert vote_pages.load(tmp_path, {"20261230": {"a": _g(), "b": _g("b")}}) == {"a": [55, 45]}
