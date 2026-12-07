"""Bリーグ公式（www.bleague.jp）から、今季の試合結果を取る。

結果の一覧は JSON（{"topics": [HTMLの断片…], "index": 次の位置}）で返る。間隔は10秒以上。取り方は3つある。
- 今季すべて（mon=all）：日付が変わる試合の前に、日付の見出しが付く。ページをまたいで引き継ぐ。初めての回と、長くあいたときに使う。
- 日を指定（mon と day）：その日の試合だけが返る。見出しは付かない。毎日の取得はこれ。
  ただし、その日に試合が無いと、別の試合日（その日より前のいちばん近い試合日。無ければその月の最初の試合日）の試合がそのまま返る
  （2026-12-08 に確認。12/8 を指定して返った 12/7 の試合の日付を、12/8 に書き換えてしまった）。
  そこで、返ってきた一覧の試合を1つ、公式の試合ページで確かめ、指定した日の試合のときだけ保存する。
- 月だけ（mon）：その月の最初の試合日の試合しか返らない（2026-12-06 に確認。12/5・12/6 の結果が抜けた原因）。毎日の取得には使わない。
見出しで日付を決める取り方（今季すべて・月だけ）では、新しく見つけた試合のうち見出しの日付が7日以内のもの・日付の無いものを、
公式の試合ページの題名で確かめ、保存済みの日付は変えない（2026-12-04 の夜、見出しの無い一覧で日付を取り違えたため）。
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta

from bs4 import BeautifulSoup

import common

LEAGUES = {"premier": {"tab": 1, "event": 2, "name": "B.PREMIER"},
           "one": {"tab": 2, "event": 7, "name": "B.ONE"}}
URL = ("https://www.bleague.jp/schedule/?data_format=json&year={year}&mon={mon}&event={event}"
       "&club=&tab={tab}&ha=&fb=2&index={index}")
DETAIL_URL = "https://www.bleague.jp/game_detail/?ScheduleKey={key}"
MIN_INTERVAL = 10.0
TRUST_HEADING_DAYS = 7    # これより前の日付の見出しは、試合ページで確かめずに使う（今季をまとめて取る回に全部読まないため）
MAX_DAYS = 10             # 日ごとに取るのはこの日数まで。これより長くあいたら、今季すべてを取り直す


def season_of(d: date) -> int:
    """シーズンの年（7月以降はその年、それより前は前の年）。"""
    return d.year if d.month >= 7 else d.year - 1


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el is not None else ""


def _score(el) -> int | None:
    t = _text(el)
    return int(t) if t.isdigit() else None


def parse_topics(topics: list[str], league: str, cur_date: str | None) -> tuple[list[dict], str | None]:
    """一覧の断片から BGame の並びと、最後に読んだ日付（次のページへ引き継ぐ）。"""
    games = []
    for t in topics:
        soup = BeautifulSoup(t, "html.parser")
        title = soup.select_one("div.champion-box span.title")
        if title is not None:
            m = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", _text(title))
            if m:
                cur_date = f"{int(m.group(1))}{int(m.group(2)):02d}{int(m.group(3)):02d}"
        for li in soup.select("li.list-item"):
            pref = arena = tipoff = ""
            for sp in li.select(".info-arena span"):
                s = _text(sp)
                if "|" in s:
                    pref, arena = (x.strip() for x in s.split("|", 1))
                elif re.fullmatch(r"\d{1,2}:\d{2}", s):
                    tipoff = s
            games.append({
                "key": li.get("id", ""), "league": league, "date": cur_date or "", "tipoff": tipoff,
                "home": _text(li.select_one(".team.home .team-name")), "away": _text(li.select_one(".team.away .team-name")),
                "home_score": _score(li.select_one(".home-score span")), "away_score": _score(li.select_one(".away-score span")),
                "state": _text(li.select_one(".info-scorestate span")), "pref": pref, "arena": arena,
            })
    return games, cur_date


def _ymd(v) -> date | None:
    """YYYYMMDD の文字列なら、その日付（違えば None）。"""
    if not (isinstance(v, str) and len(v) == 8 and v.isdigit()):
        return None
    try:
        return date(int(v[:4]), int(v[4:6]), int(v[6:8]))
    except ValueError:
        return None


def date_from_title(html: str) -> str | None:
    """試合ページの題名（<title> か og:title）の「2026/12/04」から YYYYMMDD。"""
    soup = BeautifulSoup(html, "html.parser")
    texts = [soup.title.get_text(" ", strip=True) if soup.title else ""]
    og = soup.select_one('meta[property="og:title"]')
    if og is not None:
        texts.append(og.get("content", ""))
    for s in texts:
        m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", s)
        if m:
            d = _ymd(f"{int(m.group(1))}{int(m.group(2)):02d}{int(m.group(3)):02d}")
            return d.strftime("%Y%m%d") if d else None
    return None


def detail_date(sess, key: str) -> str | None:
    """公式の試合ページから、その試合の日付（読めなければ None。次の回にまた確かめる）。"""
    try:
        return date_from_title(sess.get(DETAIL_URL.format(key=key)).text)
    except Exception as e:  # noqa: BLE001
        print(f"試合ページを読めない：{key}（{e}）", flush=True)
        return None


def fetch(league: str, year: int, mon: str, day: str = "") -> list[dict]:
    """結果の一覧を、index を進めながら全部取る。year は今季の年（1〜6月の試合も今季の年のまま）。
    - mon="all"：今季すべて（日付の見出しが付く）。
    - mon と day：その日の試合だけ（見出しは付かないので、その日の日付を入れて返す）。その日に試合が無いと別の日の試合が返るので、
      呼ぶ側が confirm_day で確かめる。
    - mon だけ：公式の一覧は、その月の最初の試合日の試合しか返さない（2026-12-06 に確認）。毎日の取得には使わない。"""
    lg = LEAGUES[league]
    sess = common.PoliteSession(MIN_INTERVAL)
    index, cur, out = 0, None, []
    if day:
        cur = f"{year + 1 if int(mon) < 7 else year}{mon}{day}"
    while True:
        url = URL.format(year=year, mon=mon, event=lg["event"], tab=lg["tab"], index=index)
        if day:
            url += f"&day={day}"
        r = sess.get(url)
        d = r.json()
        topics = d.get("topics") or []
        if not topics:
            break
        games, cur = parse_topics(topics, lg["name"], cur)
        out.extend(games)
        nxt = d.get("index")
        if nxt is None or int(nxt) <= index:
            break
        index = int(nxt)
    return out


def confirm_day(games: list[dict], want: str, detail) -> str:
    """日を指定して取った一覧が、ほんとうにその日（want：YYYYMMDD）の試合かを、試合ページ1つで確かめる。
    detail は「試合の番号 → その試合の日付（読めなければ None）」。同じ一覧の試合は同じ日なので、確かめるのは1試合。
    返すのは "ok"（その日の試合）・"other"（別の日の試合。その日は試合が無い）・"unknown"（確かめられない）。"""
    key = next((g["key"] for g in games if g.get("key")), None)
    if key is None:
        return "unknown"
    d = detail(key)
    return "unknown" if not d else "ok" if d == want else "other"


def days_to_fetch(cur: dict, today: date) -> list[date] | None:
    """日ごとに取る日の並び：最後に最終スコア（FINAL）を保存した日の次の日から今日まで。少なくとも前の日と今日は取り直す。
    MAX_DAYS より長くあいていれば None（今季すべてを取り直す）。"""
    finals = [d for d in (_ymd(g.get("date")) for g in cur.values() if g.get("state") == "FINAL") if d]
    start = today - timedelta(days=1)
    if finals:
        start = min(start, max(finals) + timedelta(days=1))
    n = (today - start).days + 1
    if n > MAX_DAYS:
        return None
    return [start + timedelta(days=i) for i in range(n)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bリーグ公式の試合結果を取る")
    ap.add_argument("--league", choices=sorted(LEAGUES), required=True)
    ap.add_argument("--mon", default="", help="all か 2けたの月。省略時は日ごと（最後に結果を取った日の次の日から今日まで）。"
                                              "今季の記録がまだ無いときと、長くあいたときは今季すべて")
    a = ap.parse_args(argv)
    today = common.now_jst().date()
    season = season_of(today)
    rel = f"bleague/{season}/{a.league}.json"
    cur = common.load_json(rel, default={})
    days = None if (a.mon or not cur) else days_to_fetch(cur, today)
    # 取り方の並び：（月, 日）。日が空なら、月や今季すべての指定（見出しの日付を使う）
    plan = [(f"{d.month:02d}", f"{d.day:02d}") for d in days] if days else [(a.mon or "all", "")]
    n = 0
    sess = None
    per_day = []
    for mon, day in plan:
        games = fetch(a.league, season, mon, day)
        if day and games:
            sess = sess or common.PoliteSession(MIN_INTERVAL)
            how = confirm_day(games, f"{season + 1 if int(mon) < 7 else season}{mon}{day}", lambda k: detail_date(sess, k))
            if how != "ok":       # その日の試合ではない（試合の無い日）か、確かめられない：保存済みの内容を変えない
                per_day.append(f"{int(mon)}/{int(day)} " + ("試合なし" if how == "other" else "確かめられず"))
                if how == "unknown":
                    print(f"{int(mon)}/{int(day)} の一覧は、その日の試合かを確かめられないので保存しない（次の回にまた確かめる）", flush=True)
                continue
        if day:
            per_day.append(f"{int(mon)}/{int(day)} {sum(1 for g in games if g.get('state') == 'FINAL')}/{len(games)}")
        for g in games:
            key = g["key"]
            if not key:
                continue
            old = cur.get(key) or {}
            heading = _ymd(g["date"])
            if day and heading:
                pass                              # 日を指定して取り、試合ページで確かめた一覧：その日の日付がいちばん確か（保存済みと違えば直す）
            elif _ymd(old.get("date")):
                g["date"] = old["date"]          # 保存済みの日付は変えない
            elif not (heading and (today - heading).days > TRUST_HEADING_DAYS):
                sess = sess or common.PoliteSession(MIN_INTERVAL)
                d = detail_date(sess, key)
                if not d:
                    cur.pop(key, None)
                    print(f"日付を確かめられないので保存しない（次の回にまた確かめる）：{key} {g.get('home', '')} vs {g.get('away', '')}",
                          flush=True)
                    continue
                g["date"] = d
            cur[key] = g
            n += 1
    common.save_json(rel, dict(sorted(cur.items())))
    how = f"日ごと（最終スコアのある試合/試合：{'、'.join(per_day)}）" if per_day else f"{a.mon or 'all'} の指定"
    print(f"{LEAGUES[a.league]['name']}：{n} 試合を取得（保存済みの合計 {len(cur)}）。{how}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
