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


def test_oauth_signature_matches_documented_example():
    # X（旧Twitter）の開発者向け説明「Creating a signature」の例
    keys = {"api_key": "xvz1evFS4wEEPTGEFPHBog", "api_secret": "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
            "access_token": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
            "access_secret": "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE"}
    h = xpost.oauth_header("POST", "https://api.twitter.com/1.1/statuses/update.json",
                           {"include_entities": "true", "status": "Hello Ladies + Gentlemen, a signed OAuth request!"},
                           keys, nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", ts="1318622958")
    assert 'oauth_signature="hCtSmYh%2BiHYCEqBWrE7C7hYmtUk%3D"' in h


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
        xpost.post("見てね https://www.scoreyoho.com/", {"api_key": "a", "api_secret": "b", "access_token": "c", "access_secret": "d"})
