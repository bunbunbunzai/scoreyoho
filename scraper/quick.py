"""Bリーグの試合の速報スコア（data/quick/<YYYYMMDD>.json）。

くじの結果は試合終了の1時間ほどあとに出るので、それまでのあいだ、Bリーグ公式の最終スコアを「速報」としてサイトに出す。
- 使うのは表示だけ。採点・成績・台帳・予報の材料には使わない（どれも、これまでどおりくじの結果と夜と朝の取得で決まる）。
- 取るのは、終わる見込みを過ぎて、くじの結果も速報もまだ無い試合のあるリーグだけ。無ければ何も取りに行かない。
- 公式の一覧は終わった試合だけを返す（fb=2）。状態は試合の直後が「試合終了」で、しばらくすると「FINAL」に変わる
  （2027-01-01 に確認。くじの結果が出たあとに FINAL になることもある）。どちらかになったものだけを、日付を公式の試合ページで確かめてから保存する。
保存の形：{"<gid>": {"home_score": 84, "away_score": 81, "at": "2027-01-01T16:10+09:00"}}
使い方：python scraper/quick.py --date YYYYMMDD（scripts/daily.sh の res から呼ぶ）
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

import bleague
import common
import teams
from common import JST

END_MIN = 105                                # 開始から、早ければ試合が終わっている分（取りに行くのは watch_results の時刻から）
FINAL = ("当せん", "不成立", "特払")
ENDED = ("試合終了", "FINAL")                # 公式の一覧で、試合が終わったことを表す状態


def waiting(games: dict, results: dict, quick: dict, now: datetime) -> list[dict]:
    """速報を取りに行く試合：バスケで、終わっていそうで、くじの結果も速報もまだ無いもの。"""
    names = {lg["name"] for lg in bleague.LEAGUES.values()}
    out = []
    for gid, g in games.items():
        if g.get("league") not in names or gid in quick or (results.get(gid) or {}).get("status") in FINAL:
            continue
        try:
            start = datetime.strptime(f"{g['date']} {g.get('tipoff', '')}", "%Y%m%d %H:%M").replace(tzinfo=JST)
        except ValueError:
            continue
        if now >= start + timedelta(minutes=END_MIN):
            out.append(g)
    return out


def finals(games: list[dict], bgames: list[dict]) -> dict[str, tuple[int, int]]:
    """公式の最終スコアがある試合：{gid: (ホーム, アウェイ)}。"""
    out = {}
    for g in games:
        b = teams.match(g, bgames)
        if not b or b.get("state") not in ENDED:
            continue
        h, a = b.get("home_score"), b.get("away_score")
        if h is not None and a is not None and h != a:
            out[g["gid"]] = (h, a)
    return out


def collect(date: str, games: dict, results: dict, quick: dict, now: datetime, *, fetch, confirm) -> dict:
    """新しく分かった速報 {gid: {...}}。fetch(リーグの鍵) はその日の公式の一覧、confirm(一覧) は本当にその日の試合か。"""
    want = waiting(games, results, quick, now)
    new = {}
    for key, lg in bleague.LEAGUES.items():
        gs = [g for g in want if g["league"] == lg["name"]]
        if not gs:
            continue
        rows = fetch(key)
        hit = finals(gs, rows)
        if not hit or not confirm(rows):
            continue
        for gid, (h, a) in hit.items():
            new[gid] = {"home_score": h, "away_score": a, "at": now.isoformat(timespec="minutes")}
    return new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bリーグの試合の速報スコアを取る")
    ap.add_argument("--date", required=True, help="対象日 YYYYMMDD")
    date = ap.parse_args(argv).date
    d = datetime.strptime(date, "%Y%m%d").date()
    season, mon, day = bleague.season_of(d), f"{d.month:02d}", f"{d.day:02d}"
    rel = f"quick/{date}.json"
    quick = common.load_json(rel, default={}) or {}

    def confirm(rows: list[dict]) -> bool:
        sess = common.PoliteSession(bleague.MIN_INTERVAL)
        return bleague.confirm_day(rows, date, lambda k: bleague.detail_date(sess, k)) == "ok"
    new = collect(date, common.load_json(f"winner/games/{date}.json", default={}) or {},
                  common.load_json("winner/results.json", default={}) or {}, quick, common.now_jst(),
                  fetch=lambda key: bleague.fetch(key, season, mon, day), confirm=confirm)
    if new:
        common.save_json(rel, {**quick, **new})
    print(f"速報：新しく {len(new)} 試合（{date}）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
