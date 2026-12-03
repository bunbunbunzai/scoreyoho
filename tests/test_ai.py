import json

import ai


def test_count_today_counts_only_today_and_kind(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-04T12:00")
    rows = [{"at": "2026-12-04 09:00", "kind": "backup"}, {"at": "2026-12-04 11:30", "kind": "backup"},
            {"at": "2026-12-03 23:00", "kind": "backup"}, {"at": "2026-12-04 10:00", "kind": "other"}]
    (tmp_data / "ai_usage.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert ai.count_today("backup") == 2


def test_parse_json_takes_first_object():
    assert ai.parse_json('前置き {"mu": 4.0} 後ろ {"x": 1}') == {"mu": 4.0}


def test_ask_returns_none_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai.ask("backup", "sys", "user") is None


class _Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"content": [{"type": "text", "text": "こんにちは"}], "usage": {"input_tokens": 3, "output_tokens": 2}}


def test_ask_sends_workspace_header_when_set(monkeypatch, tmp_data):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_WORKSPACE_ID", "wrkspc_1")
    seen = {}

    def fake_post(url, json=None, timeout=None, headers=None):
        seen.update(headers)
        return _Resp()

    monkeypatch.setattr(ai.requests, "post", fake_post)
    assert ai.ask("backup", "sys", "user") == "こんにちは"
    assert seen["anthropic-workspace-id"] == "wrkspc_1" and seen["x-api-key"] == "k"
    assert "backup" in (tmp_data / "ai_usage.jsonl").read_text(encoding="utf-8")
