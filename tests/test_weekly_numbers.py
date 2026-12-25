"""先週の数字（scripts/weekly_numbers.py）：日付・書き方・式の見直し・API の結果のまとめ方。API には実際にはつながない。"""
import importlib.util
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("weekly_numbers", ROOT / "scripts" / "weekly_numbers.py")
wn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wn)


def test_last_week_is_previous_monday_to_sunday():
    assert wn.last_week(date(2026, 12, 21)) == (date(2026, 12, 14), date(2026, 12, 20))
    assert wn.last_week(date(2026, 12, 23)) == (date(2026, 12, 14), date(2026, 12, 20))


def test_pct_change_and_lists():
    assert wn.pct_change(27, 6) == "（前の週6人から+350%）"
    assert wn.pct_change(5, 0) == "（前の週は0人）"
    assert wn.pct_change(None, 3) == ""
    assert wn.top_list(None) == "読めなかった"
    assert wn.top_list([]) == "まだ無い"
    assert wn.top_list([("/", 16), ("/game/a/", 3)]) == "/（16）、/game/a/（3）"


def _ledger(tmp_path, rows):
    p = tmp_path / "ledger.csv"
    head = "date,gid,win_no,honmei,taikou,tanana\n"
    p.write_text(head + "".join(",".join(r) + "\n" for r in rows), encoding="utf-8")
    return p


def test_formula_check_counts_and_left(tmp_path):
    p = _ledger(tmp_path, [
        ("20261218", "a", "4", "4", "5", "6"),   # 前・◎的中
        ("20261219", "b", "5", "4", "5", "6"),   # 後・〇的中
        ("20261220", "c", "9", "4", "5", "6"),   # 後・外れ
        ("20261220", "d", "", "4", "5", "6"),    # 結果なし：数えない
    ])
    fc = wn.formula_check(p, "20261219", 100)
    assert fc["before"] == [1, 1, 1] and fc["after"] == [2, 0, 1] and fc["left"] == 99
    assert wn.formula_line(fc) == "式の見直し：あと99試合（切り替え後に結果が出たのは2試合。見送りのくもりも数える）"
    done = wn.formula_check(p, "20261219", 1)
    assert done["left"] == 0 and "言い切れない" in wn.formula_line(done)
    assert "読めなかった" in wn.formula_line(wn.formula_check(tmp_path / "none.csv"))


class FakeResp:
    def __init__(self, data, code=200):
        self.status_code, self._d, self.text = code, data, json.dumps(data)

    def json(self):
        return self._d


class FakeSession:
    """GA4 の runReport とサーチコンソールの query に、決まった答えを返す。"""

    def __init__(self, gsc_code=200, ad_any=3, weeks=(), sheet_code=200):
        self.weeks, self.sheet_code, self.sheet_calls = weeks, sheet_code, []
        self.gsc_code, self.ad_any = gsc_code, ad_any

    def request(self, method, url, json=None, timeout=None):
        if "sheets.googleapis" in url:
            self.sheet_calls.append((method, url, json))
            if self.sheet_code != 200:
                return FakeResp({"error": "秘密の返事"}, self.sheet_code)
            return FakeResp({"values": [[w] for w in self.weeks]} if method == "GET" else {})
        if "searchconsole" in url:
            if self.gsc_code != 200:
                return FakeResp({"error": "no permission"}, self.gsc_code)
            if json["dimensions"] == ["query"]:
                return FakeResp({"rows": [{"keys": ["秋田 試合"], "clicks": 2, "impressions": 30},
                                          {"keys": ["スコア予報"], "clicks": 3, "impressions": 10}]})
            return FakeResp({"rows": [{"keys": [f"2026-12-{d}"], "clicks": 1, "impressions": 20} for d in range(14, 19)]})
        dims = [d["name"] for d in json.get("dimensions", [])]
        if dims == ["landingPage"]:
            return FakeResp({"rows": [{"dimensionValues": [{"value": "/"}], "metricValues": [{"value": "16"}]},
                                      {"dimensionValues": [{"value": "/game/x/"}], "metricValues": [{"value": "4"}]}]})
        f = json.get("dimensionFilter")
        start = json["dateRanges"][0]["startDate"]
        if f is None:
            n = 27 if start == "2026-12-14" else 6
        elif json["metrics"][0]["name"] == "eventCount":
            n = self.ad_any
        else:
            ev = f["andGroup"]["expressions"][0]["filter"]["stringFilter"]["value"]
            n = 10 if ev == "page_view" else 1
        return FakeResp({"rows": [{"metricValues": [{"value": str(n)}]}]})


def _run(monkeypatch, tmp_path, **kw):
    monkeypatch.setattr(wn, "_session", FakeSession(**kw))
    monkeypatch.setattr(wn, "GA4_PROPERTY", "123")
    monkeypatch.setattr(wn.GA4.__init__, "__defaults__", ("123",))
    return wn.weekly(date(2026, 12, 21), _ledger(tmp_path, []))


def test_weekly_report_lines(monkeypatch, tmp_path):
    d = _run(monkeypatch, tmp_path)
    r = d["report"]
    assert r[0] == "スコア予報 先週（12/14〜12/20）の数字：来た人 27人（前の週6人から+350%）"
    assert r[1] == "入口の上位：/（16）、/game/x/（4）"
    assert r[2].startswith("検索：Googleで100回表示・5回クリック（数字が出ている5日分）。言葉の上位：スコア予報（3クリック・10表示）")
    assert r[3] == "広告リンクを押した割合：試合ページを見た10人のうち1人（10.0%）"
    assert r[4].startswith("式の見直し：")
    assert len(r) == 5 and d["errors"] == {}


def test_weekly_says_unreadable_instead_of_guessing(monkeypatch, tmp_path):
    d = _run(monkeypatch, tmp_path, gsc_code=403, ad_any=0)
    assert d["report"][2] == "検索：読めなかった"
    assert "まだ1回も無い" in d["report"][3]
    assert "gsc" in d["errors"] and d["report"][-1].startswith("読めなかった理由：")


def test_no_property_id_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(wn, "_session", FakeSession())
    monkeypatch.setattr(wn.GA4.__init__, "__defaults__", ("",))
    d = wn.weekly(date(2026, 12, 21), _ledger(tmp_path, []))
    assert d["ga4"]["users"] is None and "GA4_PROPERTY" in d["errors"]["ga4"]
    assert d["report"][0].endswith("来た人 読めなかった")


def _main(monkeypatch, tmp_path, env=("GA_SA_KEY", "WEEKLY_SHEET_ID"), **kw):
    sess = FakeSession(**kw)
    monkeypatch.setattr(wn, "_session", sess)
    monkeypatch.setattr(wn.GA4.__init__, "__defaults__", ("123",))
    for k in ("GA_SA_KEY", "WEEKLY_SHEET_ID"):
        monkeypatch.setenv(k, "SHEET" if k in env else "")
    notice = tmp_path / "notice.txt"
    return wn.main(["--today", "20261221", "--notice", str(notice)]), sess, notice


def test_numbers_go_only_to_the_sheet(monkeypatch, tmp_path, capsys):
    rc, sess, notice = _main(monkeypatch, tmp_path)
    public = capsys.readouterr().out + notice.read_text(encoding="utf-8")
    assert rc == 0
    for private in ("27", "350", "秋田 試合", "クリック", "/game/x/", "SHEET"):     # 公開される文に、数字も言葉も出さない
        assert private not in public
    method, url, body = sess.sheet_calls[-1]
    assert method == "PUT" and url.endswith("?valueInputOption=RAW") and "/SHEET/" in url
    assert body["range"] == "A1:I2" and body["values"][0] == wn.HEAD
    row = body["values"][1]
    assert row[:7] == ["2026-12-14", 27, 6, 100, 5, 10, 1] and "秋田 試合" in row[7] and len(row) == len(wn.HEAD)


def test_sheet_same_week_is_rewritten_and_new_week_is_added(monkeypatch, tmp_path):
    _, sess, _ = _main(monkeypatch, tmp_path, weeks=("週の始まり", "2026-12-07", "2026-12-14"))
    assert sess.sheet_calls[-1][2]["range"] == "A3:I3"
    _, sess, _ = _main(monkeypatch, tmp_path, weeks=("週の始まり", "2026-12-07"))
    assert sess.sheet_calls[-1][2]["range"] == "A3:I3" and len(sess.sheet_calls[-1][2]["values"]) == 1


def test_nothing_is_read_without_key_or_sheet(monkeypatch, tmp_path):
    for env in (("GA_SA_KEY",), ("WEEKLY_SHEET_ID",)):
        monkeypatch.setattr(wn, "weekly", lambda *a: 1 / 0)
        rc, sess, notice = _main(monkeypatch, tmp_path, env=env)
        assert rc == 0 and sess.sheet_calls == [] and not notice.exists()


def test_sheet_failure_does_not_leak(monkeypatch, tmp_path, capsys):
    rc, _, notice = _main(monkeypatch, tmp_path, sheet_code=403)
    out = capsys.readouterr().out
    assert rc == 1 and "HTTP 403" in out and "秘密の返事" not in out and "27" not in out and not notice.exists()


def test_workflow_does_not_publish_numbers():
    y = (ROOT / ".github" / "workflows" / "weekly_numbers.yml").read_text(encoding="utf-8")
    assert "GITHUB_STEP_SUMMARY" not in y and "git add" not in y and "contents: read" in y
