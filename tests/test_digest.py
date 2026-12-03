from datetime import datetime

import digest
from common import JST
from samples import BG, GAME, OPTS


def test_digest_lines():
    text = digest.digest(GAME, BG, OPTS)    # GAME：0440-51 横浜BC vs 島根 12/04 19:05 締切 18:55、BG：横浜BC 3勝0敗・島根 1勝2敗
    assert text.startswith("■ 0440-51　B.PREMIER　12月4日（金）19:05　横浜BT（締切 18:55）")
    assert "今季 3勝0敗" in text and "16 島根勝利30点差以上" in text
    assert "【データからの目安】mu0 = " in text and "sigma の目安 15.0" in text      # 試合が少ないので目安は 15.0。見出しは1回だけ


def test_digest_marks_thin_data():
    assert "データ不足" in digest.digest(GAME, BG[:2], OPTS)


def test_digest_has_head_to_head():
    assert "11/29 横浜BC 85-80 島根" in digest.digest(GAME, BG, OPTS)


def test_pending():
    now = datetime(2026, 12, 4, 18, 40, tzinfo=JST)
    games = {"0440-51": dict(GAME), "0440-52": dict(GAME, gid="0440-52", deadline="2026-12-04T19:25:00+09:00")}
    assert digest.pending(games, set(), now) == ["0440-52"]          # 51 は締切20分前を過ぎている
    assert digest.pending(games, {"0440-52"}, now) == []
