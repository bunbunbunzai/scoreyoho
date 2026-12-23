"""Bリーグ公式（www.bleague.jp）の日程から、これからの試合（B.PREMIER・B.ONE）を取り、data/schedule/bleague.json に書く。

順位予報（/season/b-premier/・/season/b-one/）の「残りの試合」のもとになる。先出し予報（/preview/）が読む data/fixtures/ には置かない
（Bリーグはくじの対象の試合が多く、先出し予報の中身が大きく変わるため。入れるなら別に決める）。
公式の一覧（scraper/bleague.py と同じ JSON）は、fb=1 を付けて mon=all で頼むと、まだ終わっていない試合を、
日付の見出しつきで近い順に返す（index を進めて次のページ。2026-12-24 に GitHub Actions から確かめた。
fb=2 は終わった試合だけ、fb=1 で月だけを指定すると、その月の一部しか返らない）。
試合の番号（ScheduleKey）は結果のファイル（data/bleague/<季>/<リーグ>.json）のキーと同じなので、
結果が入った試合は、順位予報の側で残りの試合から外す。間隔は10秒以上。

日程のファイルは、先出し予報の日程と同じ形（1試合1行）：
  {"date": "20261227", "tipoff": "15:05", "league": "B.PREMIER", "home": "川崎", "away": "秋田", "venue": "とどろき",
   "src": "bleague", "id": "506731"}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import bleague
import common

OUT = common.data_dir() / "schedule" / "bleague.json"
URL = ("https://www.bleague.jp/schedule/?data_format=json&year={year}&mon=all&event={event}"
       "&club=&tab={tab}&ha=&fb=1&index={index}")
MAX_PAGES = 80          # 1ページ20試合ほど。1リーグの1季（780試合）でも足りる数
GAMES_PER_TEAM = 60     # 2026-27 季はどちらのリーグも1チーム60試合（リーグ戦試合実施要項 第2条）


CANCELED = re.compile(r'<li class="list-item" id="(\d+)".*?</li>', re.S)


def canceled_keys(topics: list[str]) -> set[str]:
    """「試合中止」と出ている試合の番号（一覧には残るが、行われない）。"""
    return {m.group(1) for t in topics for m in CANCELED.finditer(t) if "試合中止" in m.group(0)}


def rows_from(games: list[dict], skip: set[str] = frozenset(), teams: set[str] | None = None) -> list[dict]:
    """一覧から読んだ試合（bleague.parse_topics の形）を、日程の行にする。番号・日付・チーム名の欠けたもの、
    中止の試合（skip）、リーグのチーム（teams。オールスターなどの催しや「未定」を除くため）でない試合は捨てる。"""
    out, seen = [], set()
    for g in games:
        key = g.get("key") or ""
        if not key or key in seen or key in skip or not g.get("home") or not g.get("away") or not bleague._ymd(g.get("date")):
            continue
        if teams is not None and not (g["home"] in teams and g["away"] in teams):
            continue
        if g.get("home_score") is not None and g.get("away_score") is not None and g.get("state") == "FINAL":
            continue                          # 終わった試合（念のため）
        seen.add(key)
        out.append({"date": g["date"], "tipoff": g.get("tipoff", ""), "league": g["league"], "home": g["home"], "away": g["away"],
                    "venue": g.get("arena", ""), "src": "bleague", "id": key})
    return sorted(out, key=lambda r: (r["date"], r["tipoff"], r["home"]))


def fetch(league: str, year: int, sess=None, teams: set[str] | None = None) -> list[dict]:
    """そのリーグの、まだ終わっていない試合を全部（ページをまたいで日付の見出しを引き継ぐ）。teams はリーグのチーム（無ければ絞らない）。"""
    lg = bleague.LEAGUES[league]
    sess = sess or common.PoliteSession(bleague.MIN_INTERVAL)
    index, cur, games, skip = 0, None, [], set()
    for _ in range(MAX_PAGES):
        d = sess.get(URL.format(year=year, event=lg["event"], tab=lg["tab"], index=index)).json()
        topics = d.get("topics") or []
        if not topics:
            break
        got, cur = bleague.parse_topics(topics, lg["name"], cur)
        games.extend(got)
        skip |= canceled_keys(topics)
        nxt = d.get("index")
        if nxt is None or int(nxt) <= index:
            break
        index = int(nxt)
    return rows_from(games, skip, teams)


def check(rows: list[dict], played: list[dict]) -> list[str]:
    """終わった試合と残りの試合を足して、1チーム60試合にならないチーム（取りこぼし・重複の目安）。"""
    n: dict[str, int] = {}
    keys = {g.get("key") for g in played}
    for g in played:
        for side in ("home", "away"):
            n[g[side]] = n.get(g[side], 0) + 1
    for r in rows:
        if r["id"] in keys:
            continue
        for side in ("home", "away"):
            n[r[side]] = n.get(r[side], 0) + 1
    return [f"{t} {c}試合" for t, c in sorted(n.items()) if c != GAMES_PER_TEAM]


def merge(old: list[dict], new: dict[str, list[dict]]) -> list[dict]:
    """取れたリーグは新しい分に入れ替え、取れなかったリーグは前の分を残す。"""
    keep = [r for r in old if r.get("league") not in new]
    rows = keep + [r for rs in new.values() for r in rs]
    return sorted(rows, key=lambda r: (r["date"], r.get("tipoff", ""), r["league"], r["home"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    today = common.now_jst().date()
    season = bleague.season_of(today)
    sess = common.PoliteSession(bleague.MIN_INTERVAL)
    got: dict[str, list[dict]] = {}
    rc = 0
    for key, lg in bleague.LEAGUES.items():
        played = list(common.load_json(f"bleague/{season}/{key}.json", default={}).values())
        teams = {g[side] for g in played for side in ("home", "away")} or None
        try:
            rows = fetch(key, season, sess, teams)
        except Exception as e:      # noqa: BLE001  一つのリーグが取れなくても、ほかは続ける
            print(f"{lg['name']}の日程を取れなかった: {e}", file=sys.stderr)
            rc = 1
            continue
        if not rows:
            print(f"{lg['name']}の日程が0試合だった（シーズンが終わったか、一覧の形が変わったかもしれない）。前の分を残す", file=sys.stderr)
            continue
        bad = check(rows, played)
        if bad:
            print(f"::warning::{lg['name']}：終わった試合と残りの試合を足して{GAMES_PER_TEAM}試合にならないチーム："
                  + "、".join(bad[:10]), flush=True)
        got[lg["name"]] = rows
        print(f"{lg['name']}: これからの試合 {len(rows)}（{rows[0]['date']}〜{rows[-1]['date']}）", flush=True)
    out = Path(a.out)
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    rows = merge(old, got)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return rc


if __name__ == "__main__":
    sys.exit(main())
