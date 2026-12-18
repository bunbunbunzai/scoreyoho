"""サッカーの予報の計算・点検・予備の予報・採点（バスケと同じ流れに乗ること）。"""
import json
from datetime import datetime

import pytest

import backup
import forecast
import score
import soccer
import validate
from common import JST
from samples import GAME as BGAME, OPTS, pred as bpred
from test_sform import GAME as SGAME, HIST


def spred(**kw) -> dict:
    """AI が書く、サッカーの予報。"""
    p = {"gid": SGAME["gid"], "date": SGAME["date"], "league": SGAME["league"], "home": "A", "away": "B", "phase": "前日夜",
         "lh": 1.7, "la": 0.8, "summary": "Aがやや上回る見込みだ。Bは得点が少ない。", "points": ["Aは今季2勝1分", "Bは1試合平均1.0得点"],
         "updates": [{"at": "2026-09-30T21:15:00+09:00", "text": "前日夜の予報"}], "made_by": "定期タスク"}
    p.update(kw)
    return p


def test_finalize_uses_the_soccer_model_for_a_soccer_game():
    p = forecast.finalize(spred(), OPTS, SGAME)
    assert p["sport"] == "soccer" and p["probs"] == soccer.probs(1.7, 0.8) and len(p["probs"]) == 18
    assert p["marks"] == forecast.marks_from(p["probs"]) and p["confidence"] == soccer.confidence(1.7, 0.8) == "C" and p["model"] == 3
    old = forecast.finalize(dict(spred(), probs=[], marks={}, confidence=""), OPTS, SGAME)          # 前の式で作った予報
    assert old["confidence"] == soccer.confidence_v1(old["probs"], old["marks"]) and "model" not in old


def test_finalize_keeps_the_basket_model_when_there_is_no_sport():
    p = forecast.finalize(bpred(), OPTS, BGAME)
    assert len(p["probs"]) == 16 and "sport" not in p
    assert forecast.finalize(bpred(), OPTS)["probs"] == p["probs"]              # 試合を渡さない古い呼び方でも同じ


def _write_day(tmp_path, monkeypatch, games: dict, preds: dict) -> None:
    monkeypatch.setenv("SCORE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SCORE_PRED_DIR", str(tmp_path / "predictions"))
    d = tmp_path / "data/winner/games"
    d.mkdir(parents=True)
    (d / "20261001.json").write_text(json.dumps(games, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "data/winner/basket_options.json").write_text(json.dumps(OPTS, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "data/soccer").mkdir()
    (tmp_path / "data/soccer/hist.json").write_text(json.dumps(HIST, ensure_ascii=False), encoding="utf-8")
    p = tmp_path / "predictions/20261001"
    p.mkdir(parents=True)
    for gid, pr in preds.items():
        (p / f"{gid}.json").write_text(json.dumps(pr, ensure_ascii=False), encoding="utf-8")


def test_forecast_command_writes_both_sports(tmp_path, monkeypatch):
    bgame = dict(BGAME, date="20261001", gid="0441-51")
    _write_day(tmp_path, monkeypatch, {SGAME["gid"]: SGAME, "0441-51": bgame}, {SGAME["gid"]: spred(), "0441-51": bpred(gid="0441-51", date="20261001")})
    assert forecast.main(["--date", "20261001", "--write"]) == 0
    s = json.loads((tmp_path / "predictions/20261001/0441-20.json").read_text(encoding="utf-8"))
    b = json.loads((tmp_path / "predictions/20261001/0441-51.json").read_text(encoding="utf-8"))
    assert s["sport"] == "soccer" and len(s["probs"]) == 18 and len(b["probs"]) == 16 and "sport" not in b
    assert validate.cmd_date("20261001") == 0


def test_forecast_command_reports_a_prediction_written_for_the_wrong_sport(tmp_path, monkeypatch, capsys):
    _write_day(tmp_path, monkeypatch, {SGAME["gid"]: SGAME}, {SGAME["gid"]: spred(lh=None, la=None, mu=3.0, sigma=12.0)})
    assert forecast.main(["--date", "20261001", "--write"]) == 1
    assert "0441-20" in capsys.readouterr().out


def _ok(**kw) -> dict:
    return forecast.finalize(spred(**kw), OPTS, SGAME)


def test_a_good_soccer_prediction_passes_the_check():
    assert validate.check(_ok(), SGAME, OPTS) == []


@pytest.mark.parametrize("change, word", [
    ({"lh": 5.0}, "lh"), ({"la": "1.2"}, "la"), ({"mu": 3.0}, "mu"), ({"probs": [6] * 16 + [2, 2]}, "合わない"), ({"sport": "basket"}, "sport")])
def test_soccer_prediction_errors(change, word):
    p = _ok()
    p.update(change)
    errs = validate.check(p, SGAME, OPTS)
    assert errs and any(word in e for e in errs)


def test_a_basket_prediction_with_soccer_numbers_is_rejected():
    p = forecast.finalize(bpred(), OPTS, BGAME)
    p["lh"] = 1.2
    assert any("lh" in e for e in validate.check(p, BGAME, OPTS))


def test_backup_for_a_soccer_game_uses_the_guide_without_the_api(tmp_path, monkeypatch):
    import ai
    import common
    _write_day(tmp_path, monkeypatch, {SGAME["gid"]: SGAME}, {})
    monkeypatch.setattr(common, "now_jst", lambda: datetime(2026, 10, 1, 15, 30, tzinfo=JST))
    monkeypatch.setattr(ai, "ask", lambda *a, **k: (_ for _ in ()).throw(AssertionError("サッカーの予備の予報は API を使わない")))
    assert backup.main(["--write"]) == 0
    p = json.loads((tmp_path / "predictions/20261001/0441-20.json").read_text(encoding="utf-8"))
    import sform
    gd = sform.guide(HIST, SGAME)
    assert (p["lh"], p["la"], p["phase"], p["made_by"], p["sport"]) == (gd["lh0"], gd["la0"], "予備", "予備", "soccer")
    assert validate.check(p, SGAME, OPTS) == [] and "予備の予報" in p["summary"] and 2 <= len(p["points"]) <= 4


def test_ledger_row_for_a_soccer_game(tmp_path, monkeypatch):
    _write_day(tmp_path, monkeypatch, {SGAME["gid"]: SGAME}, {SGAME["gid"]: _ok()})
    res = {SGAME["gid"]: {"gid": SGAME["gid"], "home": "A", "away": "B", "status": "当せん", "label": "A勝利 1-0", "home_score": 1,
                          "away_score": 0, "win_no": 1, "payout_yen": 1520, "sport": "soccer"}}
    (tmp_path / "data/winner/results.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    rows = score.build_ledger(tmp_path, "20261002")
    assert len(rows) == 1
    r = rows[0]
    assert (r["sport"], r["league"], r["label"], r["win_no"], r["payout_yen"], r["status"]) == ("soccer", "J1リーグ", "A勝利 1-0", 1, 1520, "当せん")
    assert score.COLUMNS[-1] == "sport"
    assert score.stake_return(r) == (600, 1520 if 1 in score.picks(r) else 0)


def test_a_soccer_game_without_a_lottery_result_waits(tmp_path, monkeypatch):
    _write_day(tmp_path, monkeypatch, {SGAME["gid"]: SGAME}, {SGAME["gid"]: _ok()})
    assert score.build_ledger(tmp_path, "20261010") == []          # サッカーは推定で採点しない


def test_api_prompt_for_basket_leaves_out_the_soccer_rules():
    s = backup.system_prompt()
    assert "mu" in s and "### バスケ" in s
    assert "### サッカー" not in s and "得点の見込み（90分）" not in s


def test_predict_md_explains_both_sports():
    from common import ROOT
    md = (ROOT / "PREDICT.md").read_text(encoding="utf-8")
    for w in ('"lh": 1.4, "la": 1.2', "### サッカー", "0.2〜4.5", "サッカー（90分の結果）", "## 5. 手順", "## 6. 文体"):
        assert w in md, w
