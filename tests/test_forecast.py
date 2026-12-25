import json

import forecast
from test_bands import OPTS


def test_band_probs_values():
    assert forecast.band_probs(3.0, 12.0, OPTS) == [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
    assert forecast.band_probs(10.0, 12.0, OPTS) == [9, 9, 10, 16, 14, 10, 6, 5, 7, 5, 3, 3, 2, 1, 0, 0]
    assert forecast.band_probs(0.0, 12.0, OPTS) == [12, 9, 8, 10, 6, 3, 1, 1, 12, 9, 8, 10, 6, 3, 1, 1]


def test_marks():
    p = [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
    assert forecast.marks_from(p) == {"◎": 1, "〇": 4, "▲": 9}
    p = [10, 6, 5, 5, 2, 1, 0, 0, 12, 11, 11, 15, 11, 6, 3, 2]          # band_probs(-6.0, 11.0)
    assert forecast.marks_from(p) == {"◎": 12, "〇": 9, "▲": 10}
    p = [9, 9, 10, 16, 14, 10, 6, 5, 7, 5, 3, 3, 2, 1, 0, 0]
    assert forecast.marks_from(p) == {"◎": 4, "〇": 5, "▲": 3}


def test_confidence_thirds():
    """◎〇▲の確率の合計で決める。いまの式（model 3）の区切りは A 36以上・B 32〜35・C 31以下。
    model 2 は A 34以上・B 31〜33・C 30以下。前の式（model 1）は A 33以上・B 31〜32・C 30以下。"""
    assert (forecast.CONF_A, forecast.CONF_B) == (36, 32) and (forecast.CONF_A_V2, forecast.CONF_B_V2) == (34, 31)
    assert (forecast.CONF_A_V1, forecast.CONF_B_V1) == (33, 31)
    marks = {"◎": 1, "〇": 2, "▲": 3}
    probs = lambda a, b, c: [a, b, c] + [0] * 13  # noqa: E731
    assert [forecast.confidence(probs(*x), marks) for x in ((12, 12, 12), (12, 12, 11), (11, 11, 10), (11, 11, 9))] == ["A", "B", "B", "C"]
    assert [forecast.confidence(probs(*x), marks, 2) for x in ((12, 11, 11), (11, 11, 11), (11, 10, 10), (11, 10, 9))] == ["A", "B", "B", "C"]
    assert [forecast.confidence(probs(*x), marks, 1) for x in ((11, 11, 11), (11, 10, 10), (11, 10, 9))] == ["A", "B", "C"]


def test_finalize_fills_fields():
    """新しい予報は、いまの式（点差の帯ごとの補正つき）で計算し、model に 4 を書く（12/26 までの試合は 3）。"""
    p = forecast.finalize({"mu": 3.0, "sigma": 12.0}, OPTS)
    assert p["probs"] == [9, 11, 11, 12, 8, 5, 3, 1, 8, 9, 8, 8, 4, 2, 1, 0] and sum(p["probs"]) == 100
    assert p["marks"] == {"◎": 4, "〇": 2, "▲": 3} and p["confidence"] == "B" and p["model"] == 4     # 合計 34


def test_a_model2_forecast_keeps_its_correction_and_cuts():
    """model 2 の予報（2026-12-13〜18）は、その版の補正と区切りのまま計算し直す。"""
    p = forecast.finalize({"mu": 3.0, "sigma": 12.0, "model": 2}, OPTS)
    assert p["probs"] == [8, 11, 11, 12, 8, 5, 3, 2, 8, 9, 8, 8, 4, 2, 1, 0]
    assert p["confidence"] == "A" and p["model"] == 2                                                # 合計 34。版2の区切りで A


def test_band_correction_moves_weight_from_the_closest_band():
    """補正を掛けると、1～3点差が減り、7～9点差が増える。ホームとアウェイは同じ補正。"""
    plain, fixed = forecast.band_probs(0.0, 12.0, OPTS), forecast.band_probs(0.0, 12.0, OPTS, forecast.BAND_MULT)
    assert fixed == [8, 11, 9, 10, 6, 3, 2, 1, 8, 11, 9, 10, 6, 3, 2, 1]
    assert fixed[0] < plain[0] and fixed[2] > plain[2] and len(forecast.BAND_MULT) == 8
    assert abs(sum(forecast.raw_band_probs(4.0, 13.0, OPTS, forecast.BAND_MULT)) - 1) < 1e-9


def test_a_forecast_made_with_the_old_formula_is_not_rewritten():
    """確率がもう書いてあって model の無い予報（2026-12-13 より前の式で作ったもの）は、前の式のまま計算し直す。model も書かない。"""
    old = {"mu": 3.0, "sigma": 12.0, "probs": [0] * 16, "marks": {}, "confidence": "C"}
    p = forecast.finalize(old, OPTS)
    assert p["probs"] == [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0] and p["marks"] == {"◎": 1, "〇": 4, "▲": 9}
    assert p["confidence"] == "A" and "model" not in p                                                 # 合計 35。前の区切りで A
    again = forecast.finalize(forecast.finalize({"mu": 3.0, "sigma": 12.0}, OPTS), OPTS)               # いまの式の予報は、計算し直してもいまの式
    assert again["model"] == 4 and again["probs"][0] == 9


def test_cli_writes_day(tmp_path, monkeypatch):
    monkeypatch.setenv("SCORE_PRED_DIR", str(tmp_path))
    monkeypatch.setattr(forecast.bands, "load_options", lambda: OPTS)
    d = tmp_path / "20261204"
    d.mkdir()
    (d / "0440-51.json").write_text(json.dumps({"gid": "0440-51", "mu": 10.0, "sigma": 12.0}), encoding="utf-8")
    assert forecast.main(["--date", "20261204", "--write"]) == 0
    assert json.loads((d / "0440-51.json").read_text(encoding="utf-8"))["confidence"] == "A"
