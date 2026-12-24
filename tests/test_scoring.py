"""採点の決まりのテスト。pytest でも、`python tests/test_scoring.py`（公開の前の点検）でも動く。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "scraper", ROOT / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pytest  # noqa: E402

import forecast  # noqa: E402
import score  # noqa: E402
from samples import GAME, OPTS, pred  # noqa: E402

ROW = {"date": "20261204", "honmei": 6, "taikou": 5, "tanana": 7, "status": "当せん", "win_no": 6, "payout_yen": 760}
# PRED：GAME（0440-51・20261204）の予報で marks は ◎6・〇5・▲7
PRED = {**pred(), "marks": {"◎": 6, "〇": 5, "▲": 7}, "confidence": "B"}


def test_hit_with_payout():
    assert score.stake_return(ROW) == (600, 760)
    assert score.stake_return(ROW, "◎") == (200, 760) and score.stake_return(ROW, "◎〇") == (400, 760)


def test_miss():
    assert score.stake_return(dict(ROW, win_no=12)) == (600, 0)


def test_special_payout():                     # 特払：買った口数の分だけ特払金
    assert score.stake_return(dict(ROW, status="特払", win_no=None, payout_yen=140)) == (600, 420)


def test_csv_strings_are_read():               # 台帳（CSV）から読んだ文字の値でも同じ
    assert score.stake_return({k: str(v) for k, v in ROW.items()}) == (600, 760)


def test_cancelled_excluded():
    rows = [ROW, dict(ROW, status="不成立", win_no=None, payout_yen=None)]
    assert score.stake_return(rows[1]) is None
    s = score.summary(rows, "◎〇▲", "20261201")
    assert (s["games"], s["cancelled"], s["stake"], s["ret"], s["roi"]) == (1, 1, 600, 760, 126.7)


@pytest.fixture
def tmp_root(tmp_path):
    """予報ファイルの無い試合（0440-52）と、ある試合（0440-51）を1つずつ置いたデータ。"""
    w = tmp_path / "data" / "winner"
    (w / "games").mkdir(parents=True)
    other = dict(GAME, gid="0440-52", commodity="52", home="三遠", away="北海道")
    (w / "games" / "20261204.json").write_text(json.dumps({"0440-51": GAME, "0440-52": other}, ensure_ascii=False), encoding="utf-8")
    res = {"0440-51": {"gid": "0440-51", "home": "横浜BC", "away": "島根", "status": "当せん", "label": "横浜BC勝利20～24点差",
                       "home_score": 91, "away_score": 67, "win_no": 6, "payout_yen": 760},
           "0440-52": {"gid": "0440-52", "home": "三遠", "away": "北海道", "status": "当せん", "label": "三遠勝利1～3点差",
                       "home_score": 80, "away_score": 78, "win_no": 1, "payout_yen": 900}}
    (w / "results.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (w / "basket_options.json").write_text(json.dumps(OPTS), encoding="utf-8")
    p = tmp_path / "predictions" / "20261204"
    p.mkdir(parents=True)
    (p / "0440-51.json").write_text(json.dumps({**forecast.finalize(pred(), OPTS), **PRED}, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_no_forecast_not_scored(tmp_root):   # 予報ファイルの無い試合と、ある試合を1つずつ置いたデータ
    rows = score.build_ledger(tmp_root)
    assert [r["gid"] for r in rows] == ["0440-51"]
    assert (rows[0]["win_no"], rows[0]["payout_yen"], rows[0]["honmei"], rows[0]["est"]) == (6, 760, 6, 0)


def test_broken_forecast_skips_only_that_game(tmp_root, capsys):
    """壊れた予報ファイルが1つあっても、ほかの試合の採点は止めない（監査 M1）。"""
    p = tmp_root / "predictions" / "20261204"
    good = (p / "0440-51.json").read_text(encoding="utf-8")
    for broken in ('{"gid": "0440-52", "ma', "[]", '{"gid": "0440-52"}', good):          # 途中で切れた・形が違う・欄が無い・別の試合の中身
        (p / "0440-52.json").write_text(broken, encoding="utf-8")
        assert [r["gid"] for r in score.build_ledger(tmp_root)] == ["0440-51"]
        assert "::error::" in capsys.readouterr().out


def test_no_estimate_without_usable_odds():
    """当たりの選択肢のオッズが 0（票が無い）・無いとき、同点のスコアのときは、推定で採点しない（監査 M5・L12）。"""
    bg = {"state": "FINAL", "home_score": 91, "away_score": 67}
    for o in (0.0, None):
        assert score.score_game(PRED, GAME, None, bg, {"odds": [2.0] * 5 + [o] + [2.0] * 10}, OPTS, today="20261207") is None
    assert score.score_game(PRED, GAME, None, dict(bg, away_score=91), {"odds": [2.0] * 16}, OPTS, today="20261207") is None


def test_estimated_payout():
    odds = {"odds": [2.0] * 5 + [3.8] + [2.0] * 10}
    bg = {"state": "FINAL", "home_score": 91, "away_score": 67}
    row = score.score_game(PRED, GAME, None, bg, odds, OPTS, today="20261207")
    assert (row["win_no"], row["payout_yen"], row["est"]) == (6, 760, 1)
    assert score.score_game(PRED, GAME, None, bg, odds, OPTS, today="20261205") is None   # まだ2日たっていない


def test_unknown_result_not_estimated():
    """くじ結果の文が読めなかった試合（不明）は、2日たっても推定の払戻で採点しない（レビュー M2）。"""
    odds = {"odds": [2.0] * 5 + [3.8] + [2.0] * 10}
    bg = {"state": "FINAL", "home_score": 91, "away_score": 67}
    assert score.score_game(PRED, GAME, {"gid": "0440-51", "status": "不明", "text": "x"}, bg, odds, OPTS, today="20261207") is None


def _ledger_check() -> int:
    """台帳が、予報と結果から計算し直したものと同じか（ずれは警告だけ）。"""
    path = ROOT / "results_ledger.csv"
    if not path.exists():
        print("台帳はまだ無い")
        return 0
    import csv
    saved = {r["gid"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}
    fresh = {r["gid"]: {k: ("" if v is None else str(v)) for k, v in r.items()} for r in score.build_ledger(ROOT)}
    diff = sorted(g for g in set(saved) | set(fresh) if saved.get(g) != fresh.get(g))
    if diff:
        print(f"::warning::台帳と計算し直した結果が {len(diff)} 試合ずれている（score.py を動かし直す）: {', '.join(diff[:10])}")
    else:
        print(f"台帳の照合: OK（{len(saved)} 試合）")
    return 0


if __name__ == "__main__":
    for t in (test_hit_with_payout, test_miss, test_special_payout, test_csv_strings_are_read, test_cancelled_excluded, test_estimated_payout):
        t()
    print("採点の決まり: OK")
    sys.exit(_ledger_check())
