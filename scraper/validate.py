"""予報ファイルの点検と、締切後の書き換えの検出。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta

import bands
import common
import forecast

CUTOFF = timedelta(minutes=20)
BANNED = ["絶対", "必ず", "確実", "儲か", "鉄板"]
PHASES = {"前日夜", "当日朝", "予備"}
MAKERS = {"定期タスク", "予備"}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(pred: dict, game: dict, options: list[dict]) -> list[str]:
    """エラーの文の並び（無ければ空）。"""
    e = []
    for k in ("gid", "date", "league", "home", "away"):
        if pred.get(k) != game.get(k):
            e.append(f"{k} が試合と合わない（{pred.get(k)} / {game.get(k)}）")
    if pred.get("phase") not in PHASES:
        e.append(f"phase が不正: {pred.get('phase')}")
    if pred.get("made_by") not in MAKERS:
        e.append(f"made_by が不正: {pred.get('made_by')}")
    mu, sigma = pred.get("mu"), pred.get("sigma")
    if not _num(mu) or not -40 <= mu <= 40:
        e.append(f"mu は −40〜40 の数: {mu}")
    if not _num(sigma) or not 8 <= sigma <= 18:
        e.append(f"sigma は 8〜18 の数: {sigma}")
    summary = pred.get("summary")
    if not isinstance(summary, str) or not 10 <= len(summary) <= 200:
        e.append("summary は10〜200字")
    points = pred.get("points")
    if not isinstance(points, list) or not 2 <= len(points) <= 4 or not all(isinstance(p, str) and p.strip() for p in points):
        e.append("points は2〜4個の文")
    updates = pred.get("updates")
    if not isinstance(updates, list) or not updates or not all(isinstance(u, dict) and u.get("at") and u.get("text") for u in updates):
        e.append("updates は {at, text} の並び（1つ以上）")
        updates = []
    texts = [summary or ""] + (points if isinstance(points, list) else []) + [u.get("text", "") for u in updates]
    for w in BANNED:
        if any(w in str(t) for t in texts):
            e.append(f"使わない言葉「{w}」がある")
    if updates and game.get("deadline"):
        try:
            last = datetime.fromisoformat(updates[-1]["at"])
            if last > datetime.fromisoformat(game["deadline"]) - CUTOFF:
                e.append("最後の更新が締切の20分前を過ぎている")
        except ValueError:
            e.append("updates の時刻が読めない")
    if _num(mu) and _num(sigma) and sigma > 0:
        want = forecast.finalize({"mu": mu, "sigma": sigma}, options)
        if any(pred.get(k) != want[k] for k in ("probs", "marks", "confidence")):
            e.append("確率・印・自信度が mu・sigma と合わない（forecast.py --write をやり直す）")
    return e


def frozen_violations(items: list[tuple[str, str, str]]) -> list[str]:
    """（ファイル, 最後のコミット時刻 ISO, 締切 ISO）のうち、コミットが締切より後のもの。"""
    return [f"締切後に書き換えられた: {path}（{commit} / 締切 {deadline}）"
            for path, commit, deadline in items if datetime.fromisoformat(commit) > datetime.fromisoformat(deadline)]


def _games(day: str) -> dict:
    return common.load_json(f"winner/games/{day}.json", default={})


def cmd_date(day: str) -> int:
    d = common.pred_dir() / day
    games = _games(day)
    options = bands.load_options()
    bad = 0
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        pred = json.loads(p.read_text(encoding="utf-8"))
        game = games.get(p.stem)
        errs = ["試合が一覧に無い"] if game is None else check(pred, game, options)
        for err in errs:
            print(f"::error::{p.stem}: {err}", flush=True)
        bad += bool(errs)
    print(f"{day}：点検 {'OK' if not bad else f'{bad} 件にエラー'}", flush=True)
    return 1 if bad else 0


def cmd_frozen(days: int) -> int:
    """直近 days 日の予報ファイルの、最後のコミット（作者の時刻。リベースで変わらない）と締切を比べる。"""
    today = common.now_jst().date()
    items = []
    for day_dir in sorted(common.pred_dir().glob("*")):
        try:
            day = datetime.strptime(day_dir.name, "%Y%m%d").date()
        except ValueError:
            continue
        if (today - day).days > days:
            continue
        games = _games(day_dir.name)
        for p in sorted(day_dir.glob("*.json")):
            game = games.get(p.stem)
            if not game:
                continue
            out = subprocess.run(["git", "log", "-1", "--format=%aI", "--", str(p)], capture_output=True, text=True, cwd=common.ROOT)
            if out.stdout.strip():
                items.append((str(p.relative_to(common.ROOT)) if p.is_relative_to(common.ROOT) else str(p),
                              out.stdout.strip(), game["deadline"]))
    bad = frozen_violations(items)
    for b in bad:
        print(f"::error::{b}", flush=True)
    print(f"締切後の書き換えの点検：{len(items)} ファイル、違反 {len(bad)}", flush=True)
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="予報ファイルの点検")
    ap.add_argument("--date")
    ap.add_argument("--frozen", action="store_true")
    ap.add_argument("--days", type=int, default=3)
    a = ap.parse_args(argv)
    if a.frozen:
        return cmd_frozen(a.days)
    if a.date:
        return cmd_date(a.date)
    ap.error("--date か --frozen を指定する")
    return 2


if __name__ == "__main__":
    sys.exit(main())
