"""X への投稿（site/xpost.py）：文の長さ・URLの見張り・署名・二重投稿の防止。"""
import json

import pytest

import xpost


def test_weighted_len_counts_japanese_as_two():
    assert xpost.weighted_len("abc") == 3
    assert xpost.weighted_len("予報") == 4
    assert xpost.weighted_len("◎〇▲") == 6
    assert xpost.weighted_len("☀") == 2


@pytest.mark.parametrize("text", ["https://example.com", "www.scoreyoho.com を見て", "scoreyoho.com", "a.jp"])
def test_has_url(text):
    assert xpost.has_url(text)


@pytest.mark.parametrize("text", ["【12月20日（日）のスコア予報】", "#Bリーグ #WINNER", "広島勝利 1-0", "J1リーグ11試合"])
def test_no_url(text):
    assert not xpost.has_url(text)


def test_token_encrypt_roundtrip():
    blob = xpost.encrypt("refresh-abc", "secret1")
    assert "refresh-abc" not in blob
    assert xpost.decrypt(blob, "secret1") == "refresh-abc"
    with pytest.raises(Exception):
        xpost.decrypt(blob, "wrong")


class _Resp:
    def __init__(self, code, j):
        self.status_code, self._j, self.text = code, j, json.dumps(j)

    def json(self):
        return self._j


def test_access_token_rotates_and_falls_back(tmp_path, monkeypatch):
    import requests
    monkeypatch.setattr(xpost, "LOG", tmp_path)
    monkeypatch.setattr(xpost, "TOKEN_FILE", tmp_path / "token.enc")
    monkeypatch.delenv("X_COMMIT", raising=False)
    keys = {"client_id": "cid", "client_secret": "cs", "refresh_secret": "r0"}
    seen = []

    def fake_post(url, auth=None, data=None, timeout=None, **kw):
        seen.append(data["refresh_token"])
        assert auth == ("cid", "cs") and data["grant_type"] == "refresh_token"
        if data["refresh_token"] == "stale":
            return _Resp(400, {"error": "invalid_request"})
        return _Resp(200, {"access_token": "a-" + data["refresh_token"], "refresh_token": "next-" + data["refresh_token"]})

    monkeypatch.setattr(requests, "post", fake_post)
    assert xpost.access_token(keys) == "a-r0"                      # 保存が無ければ secrets
    assert xpost.decrypt((tmp_path / "token.enc").read_text().strip(), "cs") == "next-r0"
    assert xpost.access_token(keys) == "a-next-r0"                 # 次は保存したもの
    (tmp_path / "token.enc").write_text(xpost.encrypt("stale", "cs"))
    assert xpost.access_token(keys) == "a-r0"                      # 保存したものが使えなければ secrets
    assert seen[-2:] == ["stale", "r0"]


def _data(now, preds, ledger=None):
    games = {"20261220": {
        "g1": {"gid": "g1", "date": "20261220", "league": "B.PREMIER", "home": "広島", "away": "信州", "deadline": "2026-12-20T14:55:00+09:00"},
        "g2": {"gid": "g2", "date": "20261220", "league": "B.ONE", "home": "香川", "away": "熊本", "deadline": "2026-12-20T13:55:00+09:00"},
        "g3": {"gid": "g3", "date": "20261220", "league": "J1リーグ", "sport": "soccer", "home": "千葉", "away": "C大阪", "deadline": "2026-12-20T09:00:00+09:00"},
    }}
    options = [{"side": "home", "lo": 1, "hi": 3}] * 16
    return {"games": games, "preds": preds, "ledger": ledger or {}, "options": options, "now": now}


def _pred(gid, conf, top=1, p=20, soccer=False):
    probs = [1] * (18 if soccer else 16)
    probs[top - 1] = p
    d = {"gid": gid, "confidence": conf, "probs": probs, "marks": {"◎": top, "〇": 2, "▲": 3}}
    if soccer:
        d["sport"] = "soccer"
    return d


def test_yoho_picks_sunny_open_games(monkeypatch):
    from datetime import datetime
    import common
    monkeypatch.setattr(xpost.sitekit, "olabel", lambda pred, no, opts, h, a: f"{h}勝利1～3点差")
    now = datetime(2026, 12, 20, 10, 0, tzinfo=common.JST)
    preds = {"g1": _pred("g1", "A", p=15), "g2": _pred("g2", "B", p=30), "g3": _pred("g3", "A", p=40, soccer=True)}
    t = xpost.yoho_text(_data(now, preds), "20261220")
    assert t.startswith("【12月20日（日）のスコア予報】")
    assert "Bリーグ2試合・J1リーグ1試合" in t
    assert "晴れ" in t and "広島-信州 ◎広島勝利1～3点差" in t
    assert "千葉-C大阪" not in t          # 締切を過ぎた試合は出さない
    assert "香川-熊本" not in t           # 晴れの試合があれば、晴れだけ
    assert not xpost.has_url(t) and xpost.weighted_len(t) <= xpost.LIMIT


def test_kekka_waits_for_all_results():
    from datetime import datetime
    import common
    now = datetime(2026, 12, 20, 23, 30, tzinfo=common.JST)
    preds = {"g1": _pred("g1", "A"), "g2": _pred("g2", "B")}
    base = {"date": "20261220", "honmei": "1", "taikou": "2", "tanana": "3", "est": "0", "sport": "basket"}
    led = {"g1": {**base, "gid": "g1", "home": "広島", "away": "信州", "status": "当せん", "win_no": "1", "label": "広島勝利1～3点差",
                  "payout_yen": "1200", "confidence": "A"}}
    assert xpost.kekka_text(_data(now, preds, led), "20261220") is None
    led["g2"] = {**base, "gid": "g2", "home": "香川", "away": "熊本", "status": "当せん", "win_no": "9", "label": "熊本勝利1～3点差",
                 "payout_yen": "800", "confidence": "B"}
    t = xpost.kekka_text(_data(now, preds, led), "20261220")
    assert "【12月20日（日）の答え合わせ】2試合" in t
    assert "当たり：1試合（◎は1試合）" in t
    assert "回収率（◎〇▲を各200円）：100.0%" in t       # 1200 / 1200
    assert "晴れの試合：1試合のうち1試合が当たり" in t
    assert "広島-信州 ◎広島勝利1～3点差（200円が1,200円に）" in t
    assert xpost.weighted_len(t) <= xpost.LIMIT


def test_plan_skips_already_posted(tmp_path, monkeypatch):
    from datetime import datetime
    import common
    monkeypatch.setattr(xpost, "LOG", tmp_path)
    monkeypatch.setattr(xpost.sitekit, "olabel", lambda pred, no, opts, h, a: "x")
    now = datetime(2026, 12, 20, 10, 0, tzinfo=common.JST)
    data = _data(now, {"g1": _pred("g1", "A")})
    assert [k for _, k, _ in xpost.plan(data, "auto", None)] == ["yoho"]
    (tmp_path / "20261220-yoho.json").write_text(json.dumps({"id": "1", "at": "2026-12-20T10:00:00+09:00"}))
    assert xpost.plan(data, "auto", None) == []
    assert xpost._posted_today(now) == 1


def test_plan_yoho_only_in_morning_window():
    from datetime import datetime
    import common
    now = datetime(2026, 12, 20, 8, 0, tzinfo=common.JST)
    data = _data(now, {"g1": _pred("g1", "A")})
    assert xpost.plan(data, "auto", None) == []


def test_post_refuses_url():
    with pytest.raises(ValueError):
        xpost.post("見てね https://www.scoreyoho.com/", "token")


def test_check_mode_reports_account(monkeypatch, capsys):
    monkeypatch.setattr(xpost, "oauth2_env", lambda: {})
    monkeypatch.setattr(xpost, "access_token", lambda keys: "tok")
    monkeypatch.setattr(xpost, "whoami", lambda tok: "@scoreyoho（スコア予報）")
    assert xpost.main(["--kind", "check"]) == 0
    assert "@scoreyoho" in capsys.readouterr().out


def _b64(s):
    import base64
    return base64.b64encode(s.encode()).decode().rstrip("=")


def test_old_names_are_recognized_by_shape(monkeypatch):
    for n in ("X_CLIENT_ID", "X_CLIENT_SECRET", "X_REFRESH_TOKEN"):
        monkeypatch.delenv(n, raising=False)
    cid, rt, at = _b64("abcdefghijklmnop:1:ci"), _b64("xyzxyzxyzxyz:1700000000000:1:0:rt:1"), _b64("qqqqqqqqqqqq:1700000000000:1:0:at:1")
    monkeypatch.setenv("X_API_KEY", cid)
    monkeypatch.setenv("X_API_SECRET", "s3cr3t-Value_xyz")
    monkeypatch.setenv("X_ACCESS_TOKEN", at)
    monkeypatch.setenv("X_ACCESS_SECRET", rt)
    k = xpost.oauth2_env()
    assert (k["client_id"], k["client_secret"], k["refresh_secret"]) == (cid, "s3cr3t-Value_xyz", rt)


def test_old_names_without_refresh_token_fail(monkeypatch):
    for n in ("X_CLIENT_ID", "X_CLIENT_SECRET", "X_REFRESH_TOKEN", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setenv("X_API_KEY", _b64("abcdefghijklmnop:1:ci"))
    monkeypatch.setenv("X_API_SECRET", "s3cr3t")
    with pytest.raises(SystemExit):
        xpost.oauth2_env()


def test_old_names_unknown_client_id_tries_both_orders(monkeypatch):
    for n in ("X_CLIENT_ID", "X_CLIENT_SECRET", "X_REFRESH_TOKEN", "X_ACCESS_TOKEN"):
        monkeypatch.delenv(n, raising=False)
    rt = _b64("xyzxyzxyzxyz:1700000000000:1:0:rt:1")
    monkeypatch.setenv("X_API_KEY", "AAAA")
    monkeypatch.setenv("X_API_SECRET", "BBBB")
    monkeypatch.setenv("X_ACCESS_SECRET", rt)
    k = xpost.oauth2_env()
    tried = []

    def fake(keys):
        if keys.get("pairs"):
            return real(keys)
        tried.append((keys["client_id"], keys["client_secret"]))
        if keys["client_id"] == "BBBB":
            return "tok"
        raise RuntimeError("401")

    real = xpost.access_token
    monkeypatch.setattr(xpost, "access_token", fake)
    assert real(k) == "tok"
    assert tried == [("AAAA", "BBBB"), ("BBBB", "AAAA")]


# ---- アカウントのロック：最初の1回だけ失敗にして、その日はもう試さない ----

def _locked_setup(monkeypatch, tmp_path, now, post):
    import build
    monkeypatch.setattr(xpost, "LOG", tmp_path)
    monkeypatch.setattr(xpost, "LOCK_FILE", tmp_path / "locked.txt")
    monkeypatch.setattr(build, "load", lambda root: {"now": now})
    monkeypatch.setattr(xpost, "plan", lambda data, kind, date: [("20261230", "yoho", "予報です")])
    monkeypatch.setattr(xpost, "oauth2_env", lambda: {})
    calls = []
    monkeypatch.setattr(xpost, "access_token", lambda keys: calls.append("token") or "tok")
    monkeypatch.setattr(xpost, "post", lambda text, tok: calls.append("post") or post())
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return calls


def test_locked_reply_is_told_apart_from_other_refusals():
    body = '{"detail":"Your account is temporarily locked. Please log in to https://x.com to unlock your account.","status":403}'
    assert xpost.is_locked_reply(403, body)
    assert not xpost.is_locked_reply(403, '{"detail":"You are not permitted to perform this action."}')
    assert not xpost.is_locked_reply(429, body)


def test_a_lock_fails_once_and_is_not_tried_again_that_day(monkeypatch, tmp_path, capsys):
    from datetime import datetime
    from common import JST

    def locked():
        raise xpost.XLocked("X のアカウントがロックされている")
    calls = _locked_setup(monkeypatch, tmp_path, datetime(2026, 12, 30, 9, 50, tzinfo=JST), locked)
    with pytest.raises(xpost.XLocked):                       # 最初の1回は失敗にして知らせる
        xpost.main(["--post"])
    assert calls == ["token", "post"] and (tmp_path / "locked.txt").read_text(encoding="utf-8").startswith("2026-12-30T09:50")
    assert xpost._posted_today(datetime(2026, 12, 30, 12, tzinfo=JST)) == 0     # ロックの記録は投稿に数えない
    del calls[:]
    _locked_setup(monkeypatch, tmp_path, datetime(2026, 12, 30, 21, 0, tzinfo=JST), locked)
    assert xpost.main(["--post"]) == 0                       # 同じ日は、鍵も取りに行かず、失敗にもしない
    assert "試さない" in capsys.readouterr().out


def test_the_next_day_tries_once_and_a_post_clears_the_lock(monkeypatch, tmp_path):
    from datetime import datetime
    from common import JST
    (tmp_path / "locked.txt").write_text("2026-12-30T09:50:00+09:00\nlocked\n", encoding="utf-8")
    calls = _locked_setup(monkeypatch, tmp_path, datetime(2026, 12, 31, 9, 50, tzinfo=JST), lambda: "123")
    assert xpost.main(["--post"]) == 0
    assert calls == ["token", "post"] and not (tmp_path / "locked.txt").exists()
    assert json.loads((tmp_path / "20261230-yoho.json").read_text(encoding="utf-8"))["id"] == "123"
