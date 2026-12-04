"""予備の予報：締切の3時間前になっても定期タスクの予報が無い試合を、API（Sonnet）で同じ手順書に沿って予報する。
--hours で「締切が何時間先までの試合か」を変えられる（定期タスクの9:50の起動は14で、その日の残りの全試合）。

1日の上限は MAX_PER_DAY 試合（data/ai_usage.jsonl の今日の件数で数える）。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

import ai
import bands
import common
import digest
import forecast
import validate

MAX_PER_DAY = 40
CUTOFF = timedelta(minutes=20)


def _section(md: str, num: str) -> str:
    out, on = [], False
    for line in md.splitlines():
        if line.startswith("## "):
            on = line.startswith(f"## {num}.")
        if on:
            out.append(line)
    return "\n".join(out)


def system_prompt() -> str:
    """PREDICT.md の「決めること」と「文体」に、返してほしい JSON の形を足したもの。"""
    md = (common.ROOT / "PREDICT.md").read_text(encoding="utf-8")
    return ("あなたはBリーグの試合のスコア予報を書く。ユーザーが渡す材料（digest）に出たものだけを根拠にし、"
            "表示されていない数値は作らない。\n\n" + _section(md, "3") + "\n\n" + _section(md, "6") +
            '\n\n返答は次の JSON だけ：{"mu": 数, "sigma": 数, "summary": "10〜200字", "points": ["根拠", "根拠"]}')


def targets(games: list[dict], have: set[str], now: datetime, hours: float = 3.0) -> list[dict]:
    """予報が無く、締切が「今＋20分」より後で「今＋hours」以内の試合（ティップオフ順）。"""
    lo, hi = now + CUTOFF, now + timedelta(hours=hours)
    out = [g for g in games if g["gid"] not in have and lo < datetime.fromisoformat(g["deadline"]) <= hi]
    return sorted(out, key=lambda g: (g["tipoff"], g["gid"]))


def make(game: dict, digest_text: str, now: datetime) -> dict | None:
    """API に1試合の予報を頼む。失敗や欄の欠けは None。"""
    text = ai.ask("backup", system_prompt(), digest_text, max_tokens=3000)
    if not text:
        return None
    try:
        j = ai.parse_json(text)
    except ValueError:
        return None
    if not isinstance(j, dict) or not all(k in j for k in ("mu", "sigma", "summary", "points")):
        return None
    return {"gid": game["gid"], "date": game["date"], "league": game["league"], "home": game["home"], "away": game["away"],
            "phase": "予備", "mu": j["mu"], "sigma": j["sigma"], "summary": j["summary"], "points": j["points"],
            "updates": [{"at": now.isoformat(timespec="seconds"), "text": "予備の予報（定期の予報が間に合わなかったため）"}],
            "made_by": "予備"}


def _hours(text: str) -> float:
    """--hours の値：0より大きく24以下の時間。"""
    try:
        h = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"時間は数で書く（指定: {text}）") from None
    if not 0 < h <= 24:
        raise argparse.ArgumentTypeError(f"時間は0より大きく24以下（指定: {text}）")
    return h


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="締切が近いのに予報の無い試合を、API で予報する")
    ap.add_argument("--write", action="store_true", help="予報ファイルを書く（無ければ数えるだけ）")
    ap.add_argument("--hours", type=_hours, default=3.0, help="締切が今から何時間先までの試合を対象にするか（既定3）")
    args = ap.parse_args(argv if argv is not None else sys.argv[1:])
    write = args.write
    now = common.now_jst()
    day = now.strftime("%Y%m%d")
    games = list(common.load_json(f"winner/games/{day}.json", default={}).values())
    todo = targets(games, digest.have_preds(day), now, args.hours)
    room = MAX_PER_DAY - ai.count_today("backup")
    if todo and room <= 0:
        print(f"::warning::予備の予報は今日の上限（{MAX_PER_DAY}試合）に達した。残り {len(todo)} 試合は予報なし", flush=True)
    options = bands.load_options() if todo else []
    made = 0
    for g in todo[:max(room, 0)]:
        p = make(g, digest.digest(g, digest.load_bgames(g["league"], day), options), now)
        if p is None:
            print(f"::warning::{g['gid']} の予備の予報を作れなかった", flush=True)
            if ai.too_many_failures():
                break
            continue
        p = forecast.finalize(p, options)
        errs = validate.check(p, g, options)
        if errs:
            print(f"::warning::{g['gid']} の予備の予報が点検を通らない: {' / '.join(errs)}", flush=True)
            continue
        if write:
            path = common.pred_dir() / day / f"{g['gid']}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        made += 1
    print(f"予備の予報：対象 {len(todo)}・作成 {made}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
