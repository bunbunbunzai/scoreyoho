"""YouTube の動画（video/）：出す試合の選び方、二重投稿を防ぐこと、題名と読み。"""
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "video"))
import material  # noqa: E402
import meta  # noqa: E402
import publish  # noqa: E402
import voice  # noqa: E402


def _root(tmp_path, done=()):
    for day, gid, tip in (("20270101", "a-1", "17:05"), ("20270101", "a-2", "13:05"), ("20270102", "b-1", "15:00"), ("20270102", "b-2", "")):
        for d in ("predictions/" + day, "data/winner/games", "data/youtube"):
            (tmp_path / d).mkdir(parents=True, exist_ok=True)
        (tmp_path / "predictions" / day / f"{gid}.json").write_text("{}")
        f = tmp_path / "data/winner/games" / f"{day}.json"
        f.write_text(json.dumps({**publish._load(f), gid: {"tipoff": tip}}))
    for day, gid in done:
        (tmp_path / "data/youtube" / f"{day}.json").write_text(json.dumps({gid: {"id": "x"}}))
    return tmp_path


def test_plan_takes_upcoming_games_only(tmp_path):
    now = datetime(2027, 1, 1, 12, 50, tzinfo=publish.JST)     # a-2 は開始の15分前
    assert [(g["gid"], g["when"]) for g in publish.plan(now, _root(tmp_path))] == [("a-1", "きょう"), ("b-1", "あす")]


def test_plan_skips_posted(tmp_path):
    now = datetime(2027, 1, 1, 9, 0, tzinfo=publish.JST)
    assert [g["gid"] for g in publish.plan(now, _root(tmp_path, [("20270101", "a-1")]))] == ["a-2", "b-1"]


def _fake_post(monkeypatch, tmp_path, seen, render=None):
    ups = []
    monkeypatch.setattr(publish, "LOG", tmp_path / "log")
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.setattr(publish, "access_token", lambda: "t")
    monkeypatch.setattr(publish, "channel", lambda t: {})
    monkeypatch.setattr(publish, "recent", lambda t, c: dict(seen))

    def _render(g, work):
        f = work / "v.mp4"
        f.write_text("v")
        return f, {"title": f"{g['gid']} スコア予報｜勝つ確率", "description": "", "tags": []}
    monkeypatch.setattr(publish, "render", render or _render)
    monkeypatch.setattr(publish, "upload", lambda t, f, m, p: ups.append((m["title"], p)) or "new")
    monkeypatch.delenv("YT_COMMIT", raising=False)
    return ups


def _games(*gids):
    return [{"day": "20990101", "gid": g, "when": "あす", "at": datetime(2099, 1, 1, tzinfo=publish.JST)} for g in gids]


def test_post_does_not_upload_twice(monkeypatch, tmp_path):
    ups = _fake_post(monkeypatch, tmp_path, {"a": "old"})
    assert publish.post(_games("a", "b"), "public") == 0
    assert [u[0].split()[0] for u in ups] == ["b"]
    log = json.loads((tmp_path / "log/20990101.json").read_text())
    assert log["a"]["id"] == "old" and log["b"]["id"] == "new"


def test_post_goes_on_after_one_failure_but_stops_at_limit(monkeypatch, tmp_path):
    ups = _fake_post(monkeypatch, tmp_path, {})
    ok = publish.render

    def one_bad(g, work):
        if g["gid"] == "a":
            raise RuntimeError("だめ")
        return ok(g, work)
    monkeypatch.setattr(publish, "render", one_bad)
    assert publish.post(_games("a", "b"), "public") == 1 and len(ups) == 1

    def limit(*_):
        raise publish.Stop("uploadLimitExceeded")
    monkeypatch.setattr(publish, "upload", limit)
    with pytest.raises(publish.Stop):
        publish.post(_games("c", "d"), "public")


def test_wrong_channel_stops(monkeypatch):
    import requests

    class R:
        status_code = 200

        def json(self):
            return {"items": [{"id": "x", "snippet": {"title": "ほかの人"}, "contentDetails": {}}]}
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    with pytest.raises(publish.Stop):
        publish.channel("t")


@pytest.mark.parametrize("day,gid", [("20261219", "0444-27"), ("20270101", "0448-52")])
def test_meta_from_real_prediction(tmp_path, day, gid):
    assert material.main(day, str(tmp_path), "あす", gid) == [gid]
    d = json.loads((tmp_path / f"{gid}.json").read_text(encoding="utf-8"))
    m = meta.meta(d)
    assert len(m["title"]) <= 100 and len(m["description"]) < 5000
    assert publish.match_key(m["title"]) == f"{d['home']} 対 {d['away']} {d['dateS']}"
    if d["sport"] == "soccer":      # 材料は ホーム・引き分け・アウェイ の順
        assert f"引き分け {round(d['wdl'][1])}%・{d['away']} {round(d['wdl'][2])}%" in m["description"]
    for w in ("当たるとは限りません", "19歳", "合成音声", "シミュレーション"):
        assert w in m["description"]


def test_every_team_has_a_reading():
    """予報に出たチームの漢字は、読み上げの前に全部ひらがなになる。"""
    names = set()
    for f in (Path(publish.ROOT) / "predictions").glob("*/*.json"):
        p = json.loads(f.read_text(encoding="utf-8"))
        names |= {p["home"], p["away"]}
    assert names and not {n for n in names if n not in voice.READ and any("一" <= c <= "鿿" for c in n)}


def test_reading():
    assert voice.reading("あすの<em>神戸 対 横浜FM</em>、<br>神戸がやや上回る見込みです", ["神戸", "横浜FM"]) == "あすのこうべ対よこはまエフ・マリノス、 こうべがややうわまわるみこみです"
    assert voice.reading("横浜FMの先制ゴール！0-1", ["神戸", "横浜FM"]) == "よこはまエフ・マリノスのせんせいゴール！ゼロ対1"
