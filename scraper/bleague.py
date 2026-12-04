"""Bリーグ公式（www.bleague.jp）から、今季の試合結果を取る。

結果の一覧は JSON（{"topics": [HTMLの断片…], "index": 次の位置}）で20試合ずつ返る。
日付は、日付が変わる試合の前にだけ付く見出しにあるので、ページをまたいで引き継ぐ。間隔は10秒以上。
ただし、その日の試合には見出しが付かないことがある（2026-12-04 の夜。見出しが無いか、前の日の見出しが続いて見える）。
そこで、新しく見つけた試合のうち見出しの日付が7日以内のもの・日付の無いものは、公式の試合ページの題名で日付を確かめる。
保存済みの日付は変えない。
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

from bs4 import BeautifulSoup

import common

LEAGUES = {"premier": {"tab": 1, "event": 2, "name": "B.PREMIER"},
           "one": {"tab": 2, "event": 7, "name": "B.ONE"}}
URL = ("https://www.bleague.jp/schedule/?data_format=json&year={year}&mon={mon}&event={event}"
       "&club=&tab={tab}&ha=&fb=2&index={index}")
DETAIL_URL = "https://www.bleague.jp/game_detail/?ScheduleKey={key}"
MIN_INTERVAL = 10.0
TRUST_HEADING_DAYS = 7    # これより前の日付の見出しは、試合ページで確かめずに使う（今季をまとめて取る回に全部読まないため）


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


def fetch(league: str, year: int, mon: str) -> list[dict]:
    """その月（"all" なら今季すべて）の結果を、index を進めながら全部取る。"""
    lg = LEAGUES[league]
    sess = common.PoliteSession(MIN_INTERVAL)
    index, cur, out = 0, None, []
    while True:
        r = sess.get(URL.format(year=year, mon=mon, event=lg["event"], tab=lg["tab"], index=index))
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bリーグ公式の試合結果を取る")
    ap.add_argument("--league", choices=sorted(LEAGUES), required=True)
    ap.add_argument("--mon", default="", help="all か 2けたの月。省略時は今月（3日までは先月も）。今季の記録がまだ無ければ今季すべて")
    a = ap.parse_args(argv)
    today = common.now_jst().date()
    season = season_of(today)
    rel = f"bleague/{season}/{a.league}.json"
    cur = common.load_json(rel, default={})
    if a.mon:
        mons = [a.mon]
    elif not cur:
        mons = ["all"]      # 初めての回・季節の変わり目：今季すべて（チームの成績に、開幕からの試合が要るため）
    else:
        mons = [f"{today.month:02d}"]
        if today.day <= 3:
            prev = today.month - 1 or 12
            mons.insert(0, f"{prev:02d}")
    n = 0
    sess = None
    for mon in mons:
        for g in fetch(a.league, season, mon):
            key = g["key"]
            if not key:
                continue
            old = cur.get(key) or {}
            heading = _ymd(g["date"])
            if _ymd(old.get("date")):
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
    print(f"{LEAGUES[a.league]['name']}：{n} 試合を取得（保存済みの合計 {len(cur)}）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
