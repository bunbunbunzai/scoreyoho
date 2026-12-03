import pytest

import common

CC07 = """<html><body onload="javascript:document.CC07Form.submit();"> 画面が遷移しない場合は次へをクリックしてください。
<form name="CC07Form" method="post" action="/dcs/subos/screen/pl33/spsl019/PGSPSL01901InitSelectBuyUnitKuji.form">
<input type="hidden" name="REDIRECT_FLAG" value="REDIRECT_FLAG" /><input type="hidden" name="op" value="initSelectBuyUnitKuji" />
<input type="hidden" name="commodityId" value="51" /><input type="hidden" name="holdCntId" value="0440" /></form>
<form name="CC07Form_Manual_Redirect" method="post" action="/x?MANUAL_REDIRECT_FLAG=true"><button>次へ</button></form></body></html>"""
BASE = "https://store.toto-dream.com/dcs/subos/screen/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId=51&holdCntId=0440"
FINAL = "https://store.toto-dream.com/dcs/subos/screen/pl33/spsl019/PGSPSL01901InitSelectBuyUnitKuji.form"


def test_autopost_form_reads_cc07():
    assert common.autopost_form(CC07, BASE) == (FINAL, {"REDIRECT_FLAG": "REDIRECT_FLAG", "op": "initSelectBuyUnitKuji", "commodityId": "51", "holdCntId": "0440"})


def test_autopost_form_none_on_normal_page():
    assert common.autopost_form("<html><form name='x'></form></html>", BASE) is None


def test_follow_posts_then_returns_final(fake_session):   # get→CC07、post→"<html>本文</html>" を返す偽物（conftest に置く）
    assert common.follow(fake_session, BASE) == (FINAL, "<html>本文</html>")
    assert fake_session.calls == [("GET", BASE), ("POST", FINAL)]


def test_follow_raises_on_error_page(fake_session):
    fake_session.post_html = "<html>システムでエラーが発生しました。</html>"
    with pytest.raises(RuntimeError):
        common.follow(fake_session, BASE)


def test_save_and_load_json_use_data_dir(tmp_data):
    common.save_json("winner/x.json", {"a": 1})
    assert (tmp_data / "winner" / "x.json").exists()
    assert common.load_json("winner/x.json") == {"a": 1}
    assert common.load_json("winner/none.json", default={}) == {}


def test_now_jst_reads_env(monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-04T18:00")
    n = common.now_jst()
    assert (n.year, n.month, n.day, n.hour, n.minute) == (2026, 12, 4, 18, 0)
    assert n.utcoffset().total_seconds() == 9 * 3600


def test_polite_session_waits_before_first_request(monkeypatch):
    """前の工程（別のプロセス）の直後でも取得の間隔を守れるよう、最初のリクエストの前にも min_interval 待つ（レビュー M4）。"""
    slept = []
    monkeypatch.setattr(common.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(common.time, "sleep", lambda s: slept.append(s))
    common.PoliteSession(3)._wait()
    assert slept == [3]
