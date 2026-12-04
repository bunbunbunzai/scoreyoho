from datetime import datetime

import ai
import backup
from common import JST
from samples import GAME, NOW


def test_targets():
    now = datetime(2026, 12, 5, 9, 5, tzinfo=JST)
    g = lambda gid, dl: {"gid": gid, "tipoff": dl[11:16], "deadline": dl}  # noqa: E731
    games = [g("a", "2026-12-05T09:20:00+09:00"), g("b", "2026-12-05T11:55:00+09:00"), g("c", "2026-12-05T14:25:00+09:00"), g("d", "2026-12-05T11:55:00+09:00")]
    assert [x["gid"] for x in backup.targets(games, {"d"}, now)] == ["b"]     # a は締切間近、c は3時間より先、d は予報あり


def _run_main(monkeypatch, argv):
    """main を外の取得なしで動かし、targets に渡った hours を返す。"""
    import common
    import digest
    seen = {}
    monkeypatch.setattr(common, "now_jst", lambda: datetime(2026, 12, 5, 9, 50, tzinfo=JST))
    monkeypatch.setattr(common, "load_json", lambda rel, default=None: {})
    monkeypatch.setattr(digest, "have_preds", lambda day: set())
    monkeypatch.setattr(ai, "count_today", lambda kind: 0)
    monkeypatch.setattr(backup, "targets", lambda games, have, now, hours=3.0: seen.setdefault("hours", hours) and [])
    assert backup.main(argv) == 0
    return seen["hours"]


def test_main_hours_default_is_3(monkeypatch):
    assert _run_main(monkeypatch, ["--write"]) == 3.0


def test_main_hours_from_argument(monkeypatch):
    assert _run_main(monkeypatch, ["--write", "--hours", "14"]) == 14.0


def test_main_rejects_bad_hours(monkeypatch):
    import pytest
    for bad in (["--hours", "0"], ["--hours", "-1"], ["--hours", "x"], ["--hours", "25"]):
        with pytest.raises(SystemExit):
            backup.main(bad)


def test_make_reads_json(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *a, **k: '{"mu": 4.0, "sigma": 12.0, "summary": "横浜BCがやや上回る見込みだ。", "points": ["ホームで5勝2敗", "島根は連戦"]}')
    p = backup.make(GAME, "材料", NOW)
    assert (p["phase"], p["made_by"], p["mu"]) == ("予備", "予備", 4.0)
    assert (p["gid"], p["home"], p["away"]) == ("0440-51", "横浜BC", "島根") and p["updates"][0]["at"].startswith("2026-12-04T09:00")


def test_make_returns_none_on_bad_json(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *a, **k: "わかりません")
    assert backup.make(GAME, "材料", NOW) is None


def test_system_prompt_uses_predict_md():
    s = backup.system_prompt()
    assert "mu" in s and "だ・である調" in s and '"sigma"' in s
