"""試合のあとの結果の取得（.github/workflows/results.yml から動く）。

その日の試合が終わる見込みの時刻（バスケは開始の2時間後、サッカーは1時間55分後）を過ぎたら、くじの結果を10分おきに取りに行き、
新しい結果を保存するたびにサイトの公開（pages）を起動する。全部の結果がそろうか、この回の受け持ちの時間（BUDGET_MIN）が
終わったらやめる。次の試合が終わるまで間があれば、そのあいだは待つ（受け持ちの時間のうちに終わる試合だけ）。
終わる見込みから GIVE_UP_MIN を過ぎても結果の出ない試合は、夜（22:50）と朝（6:50）の取得に任せる。

起動は Claude の定期タスク「スコア予報：取得の起動」（14:50 と 17:50）。同じ時間帯に2つ起動されたら、あとのものは
前のものが終わってから動く（results.yml の concurrency）。
使い方：python scripts/watch_results.py [--date YYYYMMDD]（空なら日本時間の今日）
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scraper"))
import common  # noqa: E402
from common import JST  # noqa: E402

END_MIN = {"basket": 120, "soccer": 115}   # 開始から、試合が終わる見込みまでの分
POLL = 600                                  # 結果を取りに行く間隔（秒）
BUDGET_MIN = 330                            # 1回の受け持ちの時間（分）。results.yml の timeout-minutes（350）より短く
GIVE_UP_MIN = 240                           # 終わる見込みからこれだけ過ぎても結果が出ない試合は、夜と朝の取得に任せる
FINAL = ("当せん", "不成立", "特払")         # これ以上は変わらない結果（「不明」は読めなかった結果なので、取り直す）


def end_at(g: dict) -> datetime | None:
    """試合が終わる見込みの時刻（日本時間）。開始の時刻が読めない試合は None。"""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(g.get("tipoff") or ""))
    if not m:
        return None
    try:
        start = datetime.strptime(f"{g['date']}{int(m.group(1)):02d}{m.group(2)}", "%Y%m%d%H%M").replace(tzinfo=JST)
    except ValueError:
        return None
    return start + timedelta(minutes=END_MIN["soccer" if g.get("sport") == "soccer" else "basket"])


def pending(games: dict, results: dict) -> list[dict]:
    """結果がまだ決まっていない試合（終わる見込みの早い順。開始の時刻が読めない試合は入れない）。"""
    gs = [g for gid, g in games.items() if (results.get(gid) or {}).get("status") not in FINAL and end_at(g)]
    return sorted(gs, key=lambda g: (end_at(g), g["gid"]))


def decide(now: datetime, games: dict, results: dict, deadline: datetime) -> tuple[str, float, str]:
    """次にすること：("fetch", 0, 説明)・("sleep", 待つ秒, 説明)・("stop", 0, やめる理由)。"""
    if not games:
        return "stop", 0, "今日はくじの対象の試合が無い"
    p = pending(games, results)
    if not p:
        return "stop", 0, "今日の試合の結果は全部そろった"
    give_up = timedelta(minutes=GIVE_UP_MIN)
    due = [g for g in p if end_at(g) <= now <= end_at(g) + give_up]
    if due:
        return "fetch", 0, f"終わったはずの試合 {len(due)} つの結果を取りに行く"
    later = [end_at(g) for g in p if end_at(g) > now]
    if not later:
        return "stop", 0, (f"結果の出ていない試合 {len(p)} つは、終わる見込みから{GIVE_UP_MIN // 60}時間を過ぎた"
                           "（夜と朝の取得に任せる）")
    nxt = min(later)
    wake = nxt + timedelta(minutes=1)
    if wake >= deadline:
        return "stop", 0, f"次に終わる見込みの試合（{nxt:%H:%M}）は、この回の受け持ち（{deadline:%H:%M}まで）より後なので、あとの回に任せる"
    return "sleep", (wake - now).total_seconds(), f"次の試合が終わる見込みの {nxt:%H:%M} まで待つ"


def loop(date: str, *, clock, sleep, load, fetch, save, budget_min: int = BUDGET_MIN, poll: int = POLL) -> int:
    """受け持ちの時間のあいだ、decide に従って取りに行く・待つ。取得が1回でも失敗していれば 1（最後まで続ける）。
    load(date) は (その日の試合, くじ結果)、fetch(date) は取得の成否、save(date) は保存して公開を起動したか。"""
    deadline = clock() + timedelta(minutes=budget_min)
    failed, last = False, None
    while True:
        now = clock()
        games, results = load(date)
        act, secs, msg = decide(now, games, results, deadline)
        if act == "fetch" and last is not None and (now - last).total_seconds() < poll:      # 前の取得から poll 秒あける
            wait = poll - (now - last).total_seconds()
            if now + timedelta(seconds=wait) >= deadline:
                print(f"{now:%H:%M} この回の受け持ちの時間（{deadline:%H:%M}まで）が終わるのでやめる", flush=True)
                break
            sleep(wait)
            continue
        print(f"{now:%H:%M} {msg}", flush=True)
        if act == "stop":
            break
        if act == "sleep":
            sleep(secs)
            continue
        if now >= deadline:
            break
        last = now
        if not fetch(date):
            failed = True
            print(f"{now:%H:%M} ::warning::取得か採点の途中で失敗した（取れた分は保存して続ける）", flush=True)
        save(date)
    return 1 if failed else 0


# ---- 本物の取得と保存（GitHub Actions の中で動く） ----

def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=True)


def load(date: str) -> tuple[dict, dict]:
    """最新の main にそろえてから、その日の試合とくじ結果を読む（ほかの回の保存を取り込む。
    保存できなかった分があっても、次の取得で取り直すので捨ててよい）。"""
    r = _git("fetch", "-q", "origin", "main", check=False)
    if r.returncode == 0:
        _git("reset", "-q", "--hard", "FETCH_HEAD")
    else:                                       # 一時的に取れなくても止めない（手元のデータで続け、次の回でそろえる）
        print(f"::warning::最新の main を取れなかった：{r.stderr.strip()[:200]}", flush=True)
    return (common.load_json(f"winner/games/{date}.json", default={}) or {},
            common.load_json("winner/results.json", default={}) or {})


def fetch(date: str) -> bool:
    """くじの結果を取り、締切の時点の予報にそろえて採点する（scripts/daily.sh の res）。"""
    return subprocess.run(["bash", "scripts/daily.sh", "res", date], cwd=ROOT).returncode == 0


def save(date: str) -> bool:
    """変わったデータを保存（push）し、サイトの公開を起動する。GITHUB_TOKEN の push では pages が動かないため、ここで起動する。"""
    _git("add", "data")
    if (ROOT / "results_ledger.csv").exists():
        _git("add", "results_ledger.csv")
    _git("add", "-A", "predictions", check=False)          # 締切の時点の内容に戻した予報（validate.py --freeze が直したもの）
    if _git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return False
    _git("commit", "-q", "-m", f"data {date} res")
    if subprocess.run(["bash", "scripts/push_retry.sh", "-X", "theirs"], cwd=ROOT).returncode != 0:
        print("::warning::保存（push）できなかった（次の取得で取り直す）", flush=True)
        return False
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        r = subprocess.run(["gh", "api", "-X", "POST", f"repos/{repo}/actions/workflows/pages.yml/dispatches", "-f", "ref=main"],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"::warning::公開（pages）を起動できなかった（この回が終わったときに公開される）：{r.stderr.strip()[:200]}", flush=True)
    print("新しい結果を保存して、公開を起動した", flush=True)
    return True


def target_date(arg: str, now: datetime) -> str:
    """対象日：指定が空なら日本時間の今日。"""
    if not arg:
        return now.strftime("%Y%m%d")
    try:
        if datetime.strptime(arg, "%Y%m%d").strftime("%Y%m%d") == arg:
            return arg
    except ValueError:
        pass
    raise SystemExit(f"日付は YYYYMMDD の実在する日（指定: {arg}）")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="試合のあとの結果の取得")
    ap.add_argument("--date", default="", help="対象日 YYYYMMDD（空なら日本時間の今日）")
    ap.add_argument("--budget", type=int, default=BUDGET_MIN, help="受け持ちの時間（分）")
    a = ap.parse_args(argv)
    date = target_date(a.date, common.now_jst())
    print(f"対象日 {date}：試合が終わる見込みの時刻を過ぎたら、{POLL // 60}分おきにくじの結果を取りに行く", flush=True)
    return loop(date, clock=common.now_jst, sleep=time.sleep, load=load, fetch=fetch, save=save, budget_min=a.budget)


if __name__ == "__main__":
    sys.exit(main())
