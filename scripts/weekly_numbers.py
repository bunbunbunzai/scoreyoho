"""スコア予報の「先週（月〜日、日本時間）の数字」を GA4 とサーチコンソールの API から読み、5行以内の週報を作る。

GA4 とサーチコンソールは読むだけで、設定は変えない（Data API の runReport と searchAnalytics.query だけを使う）。
結果は、非公開の Google スプレッドシートに1週1行で書く。このリポジトリは公開で、ファイル・Issue・Actions のログは誰でも読めるので、
数字・検索された言葉・API の返事は、画面（ログ）にもファイルにも出さない。書き先が未設定なら、何も読まずに終わる。
ログインは要らない。読めなかった数字は「読めなかった」と書き、推測で埋めない。

  python scripts/weekly_numbers.py                  # 先週の分をシートに書く（同じ週がもうあれば書き直す）
  python scripts/weekly_numbers.py --today 20261228 # 日付を決めて動かす（確認用）

鍵：GA_SA_KEY（Google のサービスアカウントの鍵。JSON の中身そのもの。競馬全頭ログと同じ鍵でよい）
書き先：WEEKLY_SHEET_ID（スプレッドシートの ID。鍵のアドレスに「編集者」で共有しておく）
設定：GA4_PROPERTY（GA4 のプロパティ ID の数字。必須）/ GSC_SITE（既定 sc-domain:scoreyoho.com）
     FORMULA_SWITCH（予報の式を切り替えた日 YYYYMMDD。既定 20261227）
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

JST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]

GA4_PROPERTY = (os.environ.get("GA4_PROPERTY") or "").strip()
GSC_SITE = os.environ.get("GSC_SITE") or "sc-domain:scoreyoho.com"
FORMULA_SWITCH = os.environ.get("FORMULA_SWITCH") or "20261227"
FORMULA_NEED = 100      # 切り替えのあと、結果が出た試合がこの数を超えたら比べる
AD_EVENT = "sy_pr_click"  # 広告のリンクを押したときのイベント（site/assets/app.js が送る）

NA = "読めなかった"


class SourceError(Exception):
    """API が読めなかった（鍵が無い・権限が無い・通信の失敗など）。"""


# ---------------------------------------------------------------- 日付と書き方（テストあり）

def d2s(d: date) -> str:
    return d.isoformat()


def md(d: date) -> str:
    return f"{d.month}/{d.day}"


def last_week(today: date) -> tuple[date, date]:
    """today の前の週の月曜〜日曜。"""
    mon = today - timedelta(days=today.weekday() + 7)
    return mon, mon + timedelta(days=6)


def parse_day(s: str) -> date:
    return datetime.strptime(s.replace("-", ""), "%Y%m%d").date()


def num(n) -> str:
    return NA if n is None else f"{n:,}"


def pct_change(cur: int | None, prev: int | None) -> str:
    if cur is None or prev is None:
        return ""
    if prev == 0:
        return "（前の週は0人）" if cur else "（前の週も0人）"
    p = round((cur - prev) / prev * 100)
    return f"（前の週{prev:,}人から{p:+d}%）"


def top_list(rows: list[tuple[str, int]] | None, n: int = 5) -> str:
    if rows is None:
        return NA
    if not rows:
        return "まだ無い"
    return "、".join(f"{k}（{v:,}）" for k, v in rows[:n])


def formula_check(ledger: Path, switch: str = FORMULA_SWITCH, need: int = FORMULA_NEED) -> dict:
    """切り替えの前と後で、結果が出た試合の ◎ の的中率と ◎〇▲ のどれかの的中率を比べる材料を作る。"""
    s = {"before": [0, 0, 0], "after": [0, 0, 0]}
    if not ledger.exists():
        return {"error": "results_ledger.csv が無い"}
    with ledger.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            w, h = r.get("win_no", ""), r.get("honmei", "")
            if not w or not h:
                continue
            k = "after" if r.get("date", "") >= switch else "before"
            s[k][0] += 1
            s[k][1] += w == h
            s[k][2] += w in (h, r.get("taikou", ""), r.get("tanana", ""))
    n = s["after"][0]
    return {"switch": switch, "before": s["before"], "after": s["after"], "need": need,
            "left": max(need + 1 - n, 0)}


def formula_line(fc: dict) -> str:
    if "error" in fc:
        return f"式の見直し：{NA}（{fc['error']}）"
    n_a, hon_a, any_a = fc["after"]
    if fc["left"] > 0:
        return f"式の見直し：あと{fc['left']}試合（切り替え後に結果が出たのは{n_a}試合。見送りのくもりも数える）"
    n_b, hon_b, any_b = fc["before"]
    r = lambda a, b: f"{a / b * 100:.1f}%" if b else "—"
    return (f"式の見直し：切り替え後{n_a}試合で ◎的中 {r(hon_a, n_a)}・◎〇▲のどれか {r(any_a, n_a)}"
            f"（前は{n_b}試合で {r(hon_b, n_b)}・{r(any_b, n_b)}）。見送りのくもりも入れた全試合。数がまだ少ないので言い切れない")


# ---------------------------------------------------------------- Google

_session = None


def google_session():
    global _session
    if _session is not None:
        return _session
    raw = os.environ.get("GA_SA_KEY", "").strip()
    if not raw:
        raise SourceError("鍵が未設定（GA_SA_KEY）")
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import AuthorizedSession
    except ImportError as e:  # pragma: no cover
        raise SourceError(f"google-auth が入っていない（{e}）")
    try:
        info = json.loads(raw)
    except json.JSONDecodeError:
        raise SourceError("GA_SA_KEY が JSON として読めない（鍵ファイルの中身をそのまま入れる）")
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/analytics.readonly",
                      "https://www.googleapis.com/auth/webmasters.readonly",
                      "https://www.googleapis.com/auth/spreadsheets"])
    _session = AuthorizedSession(creds)
    return _session


def _call(method: str, url: str, body: dict | None = None) -> dict:
    s = google_session()
    try:
        r = s.request(method, url, json=body, timeout=60)
    except Exception as e:  # 通信の失敗
        raise SourceError(f"通信に失敗（{type(e).__name__}）")
    if r.status_code != 200:
        raise SourceError(f"HTTP {r.status_code}: {r.text[:200]}")
    return r.json()


def _post(url: str, body: dict) -> dict:
    return _call("POST", url, body)


def f_and(*fs: dict) -> dict:
    return {"andGroup": {"expressions": list(fs)}}


def f_str(field: str, value: str, match: str = "EXACT") -> dict:
    return {"filter": {"fieldName": field, "stringFilter": {"value": value, "matchType": match}}}


class GA4:
    def __init__(self, prop: str = GA4_PROPERTY):
        if not prop:
            raise SourceError("GA4 のプロパティ ID が未設定（GitHub の Variables の GA4_PROPERTY）")
        self.base = f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}"

    def report(self, start: date, end: date, metrics: list[str], dims: list[str] | None = None,
               filt: dict | None = None, order: str | None = None, limit: int = 1000) -> list[dict]:
        body = {"dateRanges": [{"startDate": d2s(start), "endDate": d2s(end)}],
                "metrics": [{"name": m} for m in metrics], "limit": limit}
        if dims:
            body["dimensions"] = [{"name": d} for d in dims]
        if filt:
            body["dimensionFilter"] = filt
        if order:
            body["orderBys"] = [{"metric": {"metricName": order}, "desc": True}]
        res = _post(f"{self.base}:runReport", body)
        out = []
        for row in res.get("rows", []):
            rec = {d: v["value"] for d, v in zip(dims or [], row.get("dimensionValues", []))}
            for m, v in zip(metrics, row.get("metricValues", [])):
                rec[m] = int(float(v["value"] or 0))
            out.append(rec)
        return out

    def total(self, start: date, end: date, metric: str = "totalUsers", filt: dict | None = None) -> int:
        rows = self.report(start, end, [metric], filt=filt)
        return rows[0][metric] if rows else 0


class GSC:
    def __init__(self, site: str = GSC_SITE):
        self.url = f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query"

    def query(self, start: date, end: date, dims: list[str], limit: int = 100) -> list[dict]:
        res = _post(self.url, {"startDate": d2s(start), "endDate": d2s(end), "dimensions": dims, "rowLimit": limit})
        return [{**{d: k for d, k in zip(dims, r.get("keys", []))},
                 "clicks": int(r.get("clicks", 0)), "impressions": int(r.get("impressions", 0))}
                for r in res.get("rows", [])]


def safe(errors: dict, name: str, fn, *a, **k):
    try:
        return fn(*a, **k)
    except SourceError as e:
        errors[name] = str(e)
        return None


# ---------------------------------------------------------------- 週報

def weekly(today: date, ledger: Path = ROOT / "results_ledger.csv") -> dict:
    start, end = last_week(today)
    pstart, pend = start - timedelta(days=7), start - timedelta(days=1)
    err: dict[str, str] = {}

    ga = safe(err, "ga4", GA4)
    users = prev = landing = game_users = ad_users = ad_any = None
    if ga:
        users = safe(err, "ga4", ga.total, start, end)
        if users is not None:
            prev = safe(err, "ga4", ga.total, pstart, pend)
            lp = safe(err, "ga4", ga.report, start, end, ["sessions"], ["landingPage"], order="sessions", limit=5)
            landing = None if lp is None else [(r["landingPage"] or "(not set)", r["sessions"]) for r in lp]
            game_users = safe(err, "ga4_ad", ga.total, start, end, filt=f_and(
                f_str("eventName", "page_view"), f_str("pagePath", "/game/", "BEGINS_WITH")))
            ad_users = safe(err, "ga4_ad", ga.total, start, end, filt=f_and(
                f_str("eventName", AD_EVENT), f_str("pagePath", "/game/", "BEGINS_WITH")))
            # 広告のリンクのイベントが、直近28日にサイトのどこでも1回も無いなら、数える仕組みがまだ動いていない
            ad_any = safe(err, "ga4_ad", ga.total, end - timedelta(days=27), end, "eventCount",
                          f_str("eventName", AD_EVENT))

    gsc = GSC()
    q = safe(err, "gsc", gsc.query, start, end, ["query"], 5)
    tot = safe(err, "gsc", gsc.query, start, end, ["date"], 10) if q is not None else None
    queries = None if q is None else sorted(((r["query"], r["clicks"], r["impressions"]) for r in q),
                                            key=lambda x: (-x[1], -x[2]))
    gsc_imp = None if tot is None else sum(r["impressions"] for r in tot)
    gsc_clicks = None if tot is None else sum(r["clicks"] for r in tot)
    gsc_days = None if tot is None else len(tot)

    fc = formula_check(ledger)

    if ad_any == 0:
        ad_line = (f"広告リンクを押した割合：読めない（GA4 に {AD_EVENT} の記録がまだ1回も無い。"
                   "GTM のタグの公開と、GA4 のキーイベントの設定を確かめると数えられる）")
    elif game_users is None or ad_users is None:
        ad_line = f"広告リンクを押した割合：{NA}"
    elif game_users == 0:
        ad_line = "広告リンクを押した割合：試合ページを見た人が0人"
    else:
        ad_line = (f"広告リンクを押した割合：試合ページを見た{game_users:,}人のうち{ad_users:,}人"
                   f"（{ad_users / game_users * 100:.1f}%）")

    if queries is None:
        q_line = f"検索：{NA}"
    else:
        days = f"（数字が出ている{gsc_days}日分）" if gsc_days is not None and gsc_days < 7 else ""
        q_line = (f"検索：Googleで{num(gsc_imp)}回表示・{num(gsc_clicks)}回クリック{days}。言葉の上位："
                  + ("まだ無い" if not queries else "、".join(f"{k}（{c}クリック・{i}表示）" for k, c, i in queries[:5])))

    report = [
        f"スコア予報 先週（{md(start)}〜{md(end)}）の数字：来た人 {NA if users is None else f'{users:,}人'}{pct_change(users, prev)}",
        f"入口の上位：{top_list(landing)}",
        q_line,
        ad_line,
        formula_line(fc),
    ]
    if err:
        report.append("読めなかった理由：" + " / ".join(f"{k}: {v}" for k, v in err.items()))
    return {
        "generated_at": datetime.now(JST).isoformat(timespec="minutes"),
        "week": {"start": d2s(start), "end": d2s(end)},
        "ga4": {"users": users, "users_prev": prev, "landing_top": landing,
                "game_users": game_users, "ad_users": ad_users, "ad_events_28d": ad_any},
        "gsc": {"impressions": gsc_imp, "clicks": gsc_clicks, "days": gsc_days, "queries_top": queries},
        "formula": fc,
        "errors": err,
        "report": report,
    }


# ---------------------------------------------------------------- 書き先（非公開のスプレッドシート）

HEAD = ["週の始まり", "来た人", "前の週", "Googleの表示", "Googleのクリック", "試合ページを見た人", "広告を押した人", "週報", "書いた日時"]


def sheet_row(d: dict) -> list:
    ga, gsc = d["ga4"], d["gsc"]
    cells = [d["week"]["start"], ga["users"], ga["users_prev"], gsc["impressions"], gsc["clicks"], ga["game_users"], ga["ad_users"],
             "\n".join(d["report"]), d["generated_at"]]
    return ["" if c is None else c for c in cells]


def write_sheet(d: dict, sheet_id: str) -> None:
    """1枚目のシートに1週1行で書く。同じ週の行があれば書き直し、無ければ下に足す（空のシートには見出しも書く）。
    検索された言葉は他人の書いた文字なので、RAW（式として読ませない）で入れる。"""
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{quote(sheet_id, safe='')}/values/"
    weeks = [(r[0] if r else "") for r in _call("GET", base + quote("A1:A")).get("values", [])]
    row = sheet_row(d)
    rows, at = [row], len(weeks) + 1
    if not weeks:
        rows, at = [HEAD, row], 1
    elif row[0] in weeks:
        at = weeks.index(row[0]) + 1
    rng = f"A{at}:I{at + len(rows) - 1}"
    _call("PUT", base + quote(rng) + "?valueInputOption=RAW", {"range": rng, "values": rows})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--today", help="今日の日付 YYYYMMDD（空なら日本時間の今日）")
    ap.add_argument("--notice", help="数字の入らない知らせの文を書き出すファイル（書けたときだけ作る）")
    a = ap.parse_args(argv)
    sheet = os.environ.get("WEEKLY_SHEET_ID", "").strip()
    if not os.environ.get("GA_SA_KEY", "").strip() or not sheet:
        print("鍵（GA_SA_KEY）か書き先（WEEKLY_SHEET_ID）が未設定なので、何も読まずに終わる。")
        return 0
    d = weekly(parse_day(a.today) if a.today else datetime.now(JST).date())
    # ここから先に print する文は公開される。数字・言葉・API の返事を入れない
    try:
        write_sheet(d, sheet)
    except SourceError as e:
        code = str(e).split(":")[0] if str(e).startswith("HTTP ") else "通信か鍵"
        print(f"::error::スプレッドシートに書けなかった（{code}）。シートの共有と、Google Sheets API が有効かを確かめる")
        return 1
    start, end = (date.fromisoformat(d["week"][k]) for k in ("start", "end"))
    msg = f"先週（{md(start)}〜{md(end)}）の数字をスプレッドシートに書きました。"
    if d["errors"]:
        msg += f"読めなかったもの：{'・'.join(d['errors'])}（理由はシートにあります）。"
    print(msg)
    if d["ga4"]["users"] is None and d["gsc"]["queries_top"] is None:
        print("::error::GA4 もサーチコンソールも読めなかった（鍵か権限を確かめる）")
        return 1
    if a.notice:
        Path(a.notice).write_text(msg + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
