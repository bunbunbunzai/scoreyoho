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
