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
    assert wn.formula_line(fc) == "式の見直し：あと99試合（切り替え後に結果が出たのは2試合）"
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

    def __init__(self, gsc_code=200, ad_any=3):
        self.gsc_code, self.ad_any = gsc_code, ad_any

    def post(self, url, json=None, timeout=None):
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
