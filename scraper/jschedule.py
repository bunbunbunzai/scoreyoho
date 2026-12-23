"""Jリーグ公式（www.jleague.jp）の日程から、これからのリーグ戦（J1〜J3）の試合を取り、data/fixtures/jleague.json に書く。

先出し予報のページ（site/preview_pages.py）が、くじの対象として発表される前の試合を出すのに使う。
新しいシーズンの日程が発表された日も、毎朝の取得（scripts/daily.sh の morn）で取り込まれ、その日のうちにページに出る。

公式の「日程・結果」（/j1/match/search-list/?startdate=…&enddate=…）のページは、試合の一覧をページの中のデータ
（self.__next_f.push の文字列をつないだもの）に "scheduleList" として持っている（2026-12-21 に確認）。
その中の、日付（matchDate）・節（seasonText）・キックオフ（time）・会場（stadiumName）・ホームとアウェイ（homeTeam.name・awayTeam.name）を使う。
チーム名は全角の英字を半角にそろえる（NFKC）と、くじの表記（data/soccer/hist.json）と同じになる（2026-12-21 に J1〜J3 の全チームで確認）。
取れなかったリーグは、前のファイルのその分を残す（ページから試合が消えないように）。間隔は10秒以上。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import timedelta
from pathlib import Path

import common

URL = "https://www.jleague.jp/{slug}/match/search-list/?startdate={start}&enddate={end}"
LEAGUES = {"j1": "J1リーグ", "j2": "J2リーグ", "j3": "J3リーグ"}
MIN_INTERVAL = 10.0
DAYS = 90
OUT = Path(__file__).resolve().parent.parent / "data" / "fixtures" / "jleague.json"


def _nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").strip()


def rsc_text(page: str) -> str:
    """ページの中の self.__next_f.push([1,"…"]) の文字列を、もとの文字にしてつないだもの。"""
    parts = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page)
    out = []
    for p in parts:
        try:
            out.append(json.loads(p))
        except ValueError:
            continue
    return "".join(out)


def parse(page: str, league: str) -> list[dict]:
    """その大会（league。例 "J1リーグ"）のリーグ戦の試合。ほかの大会（U-21・天皇杯など）は入れない。"""
    rsc = rsc_text(page)
    dec = json.JSONDecoder()
    seen, out = set(), []
    for m in re.finditer(r'"scheduleList":', rsc):
        try:
            arr, _ = dec.raw_decode(rsc, m.end())
        except ValueError:
            continue
        for blk in arr if isinstance(arr, list) else []:
            for s in blk.get("schedules") or []:
                if not _nfkc(s.get("leagueDisplayName", "")).endswith(league):
                    continue
                d = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(s.get("matchDate", "")))
                if not d:
                    continue
                for x in s.get("matches") or []:
                    home, away = _nfkc((x.get("homeTeam") or {}).get("name", "")), _nfkc((x.get("awayTeam") or {}).get("name", ""))
                    if not home or not away:
                        continue
                    row = {"date": "".join(d.groups()), "tipoff": _nfkc(x.get("time", "")), "league": league,
                           "section": _nfkc(s.get("seasonText", "")), "home": home, "away": away,
                           "venue": _nfkc(x.get("stadiumName", "")), "src": "jleague", "id": str(x.get("id", ""))}
                    key = (row["date"], home, away)
                    if key not in seen:
                        seen.add(key)
                        out.append(row)
    return sorted(out, key=lambda r: (r["date"], r["tipoff"], r["home"]))


def merge(old: list[dict], new: dict[str, list[dict]], today: str) -> list[dict]:
    """取れたリーグは新しい分に入れ替え、取れなかったリーグは前の分を残す。今日より前の試合は消す。"""
    keep = [r for r in old if r.get("league") not in new]
    rows = keep + [r for rs in new.values() for r in rs]
    return sorted((r for r in rows if r["date"] >= today), key=lambda r: (r["date"], r.get("tipoff", ""), r["league"], r["home"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    now = common.now_jst()
    today = now.strftime("%Y%m%d")
    start, end = now.strftime("%Y-%m-%d"), (now + timedelta(days=a.days)).strftime("%Y-%m-%d")
    sess = common.PoliteSession(MIN_INTERVAL)
    got: dict[str, list[dict]] = {}
    rc = 0
    for slug, league in LEAGUES.items():
        try:
            page = sess.get(URL.format(slug=slug, start=start, end=end)).text
        except Exception as e:      # noqa: BLE001  一つのリーグが取れなくても、ほかは続ける
            print(f"{league}の日程を取れなかった: {e}", file=sys.stderr)
            rc = 1
            continue
        rows = parse(page, league)
        if not rows and "scheduleList" not in rsc_text(page):
            print(f"{league}の日程のデータが見つからない（ページの形が変わったかもしれない）", file=sys.stderr)
            rc = 1
            continue
        got[league] = rows
        print(f"{league}: {len(rows)}試合（{start}〜{end}）")
    out = Path(a.out)
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    rows = merge(old, got, today)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return rc


if __name__ == "__main__":
    sys.exit(main())
