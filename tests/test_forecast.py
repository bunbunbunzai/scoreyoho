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
    """◎〇▲の確率の合計で決める。今季の試合（sigma の目安のとき）でおよそ3分の1ずつになる区切り：A 33以上・B 31〜32・C 30以下。"""
    assert (forecast.CONF_A, forecast.CONF_B) == (33, 31)
    marks = {"◎": 1, "〇": 2, "▲": 3}
    probs = lambda a, b, c: [a, b, c] + [0] * 13  # noqa: E731
    assert [forecast.confidence(probs(*x), marks) for x in ((11, 11, 11), (11, 10, 10), (11, 10, 9))] == ["A", "B", "C"]


def test_finalize_fills_fields():
    p = forecast.finalize({"mu": 3.0, "sigma": 12.0}, OPTS)
    assert p["probs"][0] == 12 and p["marks"] == {"◎": 1, "〇": 4, "▲": 9} and p["confidence"] == "A"     # 合計 35


def test_cli_writes_day(tmp_path, monkeypatch):
    monkeypatch.setenv("SCORE_PRED_DIR", str(tmp_path))
    monkeypatch.setattr(forecast.bands, "load_options", lambda: OPTS)
    d = tmp_path / "20261204"
    d.mkdir()
    (d / "0440-51.json").write_text(json.dumps({"gid": "0440-51", "mu": 10.0, "sigma": 12.0}), encoding="utf-8")
    assert forecast.main(["--date", "20261204", "--write"]) == 0
    assert json.loads((d / "0440-51.json").read_text(encoding="utf-8"))["confidence"] == "A"
