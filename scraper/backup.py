"""予備の予報：締切の3時間前になっても定期タスクの予報が無い試合を、API（Sonnet）で同じ手順書に沿って予報する。
API が使えない・上限に達した・返事が点検を通らないときは、データからの目安（form.rating_guide・sigma_guide）と決まった文で作る。
サッカーの試合は API を使わず、データからの目安（sform.guide）そのままで作る。
それでも作れない試合が残ったら、終了コード 1（alert が知らせる）。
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
import form
import injury
import sform
import soccer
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


def _without(text: str, heading: str) -> str:
    """heading（### の見出し）から次の見出しの前までを除く。"""
    out, skip = [], False
    for line in text.splitlines():
        if line.startswith("#"):
            skip = line.strip() == heading
        if not skip:
            out.append(line)
    return "\n".join(out)


def system_prompt() -> str:
    """PREDICT.md の「決めること」（バスケの分）と「文体」に、返してほしい JSON の形を足したもの。"""
    md = (common.ROOT / "PREDICT.md").read_text(encoding="utf-8")
    return ("あなたはBリーグの試合のスコア予報を書く。ユーザーが渡す材料（digest）に出たものだけを根拠にし、"
            "表示されていない数値は作らない。\n\n" + _without(_section(md, "3"), "### サッカー") + "\n\n" + _section(md, "6") +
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


def make_basket(game: dict, bgames: list[dict], now: datetime, injuries: list[dict] | None = None) -> dict:
    """バスケの予備の予報：API を使わず、データからの目安の数と、今季の成績の決まった文だけで作る。"""
    home, away, day = game["home"], game["away"], game["date"]
    mu, sigma = form.rating_guide(bgames, home, away, day, injuries), form.sigma_guide(bgames, day)

    def line(name: str) -> str:
        f = form.team_form(bgames, name, day)
        if not f["n"]:
            return f"{name}は今季の試合の記録が無い"
        gap = f"{abs(f['margin']):.1f}点の{'プラス' if f['margin'] >= 0 else 'マイナス'}"
        return f"{name}は今季{f['w']}勝{f['l']}敗、1試合平均の点差は{gap}"
    pts = int(abs(mu) + 0.5)
    look = f"{home if mu > 0 else away}が{pts}点ほど上回る見込みだ。" if pts else "ほぼ五分の見込みだ。"
    return {"gid": game["gid"], "date": day, "league": game["league"], "home": home, "away": away,
            "phase": "予備", "mu": mu, "sigma": sigma,
            "summary": f"{look}予備の予報なので、今季の試合の点差から出した強さとホームの有利さ{'、けが人の補正' if injuries and day >= form.INJURY_FROM else ''}だけで計算している。",
            "points": [line(home), line(away)],
            "updates": [{"at": now.isoformat(timespec="seconds"), "text": "予備の予報（定期の予報が間に合わなかったため）"}],
            "made_by": "予備"}


def make_soccer(game: dict, hist: dict, now: datetime) -> dict:
    """サッカーの予備の予報：データからの目安（リーグの平均得点と、両チームの今季の得失点）だけで作る。"""
    home, away = game["home"], game["away"]
    gd = sform.guide(hist, game)
    h, d, a = soccer.wdl(soccer.probs(gd["lh0"], gd["la0"]))

    def line(name: str) -> str:
        f = sform.team_form(hist, name, game["date"])
        return (f"{name}は今季のリーグ戦で1試合平均{f['gf']}得点・{f['ga']}失点" if f["n"] else f"{name}は今季のリーグ戦の記録が無い")
    points = [line(home), line(away), f"得点の見込みは{home} {gd['lh0']:.1f}点・{away} {gd['la0']:.1f}点"]
    if "リーグが違う" in gd["note"]:
        points.append("リーグの違うチームどうしで、リーグの差は計算に入っていない")
    return {"gid": game["gid"], "date": game["date"], "league": game["league"], "home": home, "away": away,
            "phase": "予備", "lh": gd["lh0"], "la": gd["la0"],
            "summary": f"{home}の勝ち{h}%・引き分け{d}%・{away}の勝ち{a}%の見込みだ。予備の予報なので、今季の得点と失点だけで計算している。",
            "points": points,
            "updates": [{"at": now.isoformat(timespec="seconds"), "text": "予備の予報（定期の予報が間に合わなかったため）"}],
            "made_by": "予備"}


def _finish(p: dict, options: list[dict], game: dict) -> tuple[dict, list[str]]:
    """確率・印・自信度を入れて点検する。（予報, エラーの並び）。数が読めないものもエラーとして返す。"""
    try:
        p = forecast.finalize(p, options, game)
    except (TypeError, ValueError, ZeroDivisionError) as e:
        return p, [f"予報の数が読めない（{e}）"]
    return p, validate.check(p, game, options)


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
    basket = [g for g in todo if not digest.is_soccer(g)]
    room = MAX_PER_DAY - ai.count_today("backup")
    if basket and room <= 0:
        print(f"::warning::API での予備の予報は今日の上限（{MAX_PER_DAY}試合）に達した。残り {len(basket)} 試合は目安の数だけで作る", flush=True)
    options = bands.load_options() if basket else []
    hist = common.load_json("soccer/hist.json", default={}) if len(basket) < len(todo) else {}
    made = 0
    stop_api = False
    for g in todo:
        if digest.is_soccer(g):
            p, errs = _finish(make_soccer(g, hist, now), options, g)
        else:
            bgames, injuries = digest.load_bgames(g["league"], day), injury.load(day)["list"]
            p, errs = None, []
            if ai.enabled() and not stop_api and room > 0:
                room -= 1
                p = make(g, digest.digest(g, bgames, options, injuries), now)
                if p is None:
                    stop_api = ai.too_many_failures()
                else:
                    p, errs = _finish(p, options, g)
            if p is None or errs:
                print(f"::warning::{g['gid']} は API で作れなかったので、目安の数だけで作る{'：' + ' / '.join(errs) if errs else ''}", flush=True)
                p, errs = _finish(make_basket(g, bgames, now, injuries), options, g)
        if errs:
            print(f"::warning::{g['gid']} の予備の予報が点検を通らない: {' / '.join(errs)}", flush=True)
            continue
        if write:
            common.write_text(common.pred_dir() / day / f"{g['gid']}.json", json.dumps(p, ensure_ascii=False, indent=1) + "\n")
        made += 1
    print(f"予備の予報：対象 {len(todo)}・作成 {made}", flush=True)
    if made < len(todo):
        print(f"::error::予備の予報を作れない試合が {len(todo) - made} 件ある", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
