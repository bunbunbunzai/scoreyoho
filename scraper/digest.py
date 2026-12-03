"""予報の材料（AI が読む文）。数字は form.py が Bリーグ公式の試合結果から計算したものだけ。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

import bands
import bleague
import common
import form

CUTOFF = timedelta(minutes=20)  # 締切の20分前を過ぎたら予報を書かない・変えない


def _sign(x) -> str:
    return "—" if x is None else f"{x:+.1f}"


def _team_block(name: str, f: dict) -> list[str]:
    if f["n"] == 0:
        return [f"【{name}】今季の試合なし", f"データ不足：{name} の今季の試合が3試合未満"]
    rest = "" if f["rest_days"] is None else f"　前の試合から中{f['rest_days']}日" + ("（連戦）" if f["b2b"] else "")
    lines = [f"【{name}】今季 {f['w']}勝{f['l']}敗（ホーム {f['home_w']}勝{f['home_l']}敗・アウェイ {f['away_w']}勝{f['away_l']}敗）"
             f"　平均 {f['pf']}得点・{f['pa']}失点（点差 {_sign(f['margin'])}）　直近5試合の点差 {_sign(f['margin5'])}{rest}"]
    games = [f"{int(g['date'][4:6])}/{int(g['date'][6:])} {'ホーム' if g['home'] else 'アウェイ'} 対{g['opp']} "
             f"{'○' if g['margin'] > 0 else '●'} {g['pf']}-{g['pa']}（{g['margin']:+d}）" for g in f["last10"]]
    lines.append("  直近10試合：" + "、".join(games))
    if f["n"] < 3:
        lines.append(f"データ不足：{name} の今季の試合が3試合未満")
    return lines


def digest(game: dict, bgames: list[dict], options: list[dict]) -> str:
    """1試合の材料の文。"""
    day = game["date"]
    same = [b for b in bgames if b.get("league") == game["league"]]
    hf = form.team_form(same, game["home"], day)
    af = form.team_form(same, game["away"], day)
    base = form.league_baseline(same, day)
    mu0 = form.mu0(hf, af, base)
    league = game["league"] + (f" {game['section']}" if game.get("section") else "")
    dl = datetime.fromisoformat(game["deadline"]).strftime("%H:%M")
    lines = [f"■ {game['gid']}　{league}　{common.md_jp(day)}{game['tipoff']}　{game.get('venue', '')}（締切 {dl}）",
             f"ホーム：{game.get('home_full') or game['home']}（{game['home']}）／アウェイ：{game.get('away_full') or game['away']}（{game['away']}）"]
    lines += _team_block(game["home"], hf)
    lines += _team_block(game["away"], af)
    hh = form.h2h(same, game["home"], game["away"], day)
    lines.append("【直接対決（今季）】" + ("、".join(
        f"{int(b['date'][4:6])}/{int(b['date'][6:])} {b['home']} {b['home_score']}-{b['away_score']} {b['away']}" for b in hh) or "なし"))
    note = "（試合が少ないので決めた値）" if base["n"] < 30 else ""
    lines.append(f"【リーグの目安】今季 {base['n']}試合・ホームの平均点差 {base['hca']:+.1f}・点差のばらつき {base['sigma']}{note}")
    lines.append(f"【データからの目安】mu0 = {mu0:+.1f}　sigma の目安 {form.sigma_guide(same, day)}")
    lines.append("【選択肢】")
    lines += [f"{o['no']} {bands.label(o['no'], options, game['home'], game['away'])}" for o in options]
    return "\n".join(lines)


def pending(games: dict[str, dict], have: set[str], now: datetime) -> list[str]:
    """予報ファイルが無く、今が締切の20分前より前の試合（ティップオフ順）。"""
    todo = [g for g in games.values() if g["gid"] not in have and now < datetime.fromisoformat(g["deadline"]) - CUTOFF]
    return [g["gid"] for g in sorted(todo, key=lambda g: (g["tipoff"], g["gid"]))]


def load_bgames(league: str, day: str) -> list[dict]:
    """その試合のリーグの、今季の結果（BGame の並び）。"""
    season = bleague.season_of(datetime.strptime(day, "%Y%m%d").date())
    key = {"B.PREMIER": "premier", "B.ONE": "one"}.get(league, "")
    return list(common.load_json(f"bleague/{season}/{key}.json", default={}).values())


def have_preds(day: str) -> set[str]:
    d = common.pred_dir() / day
    return {p.stem for p in d.glob("*.json")} if d.exists() else set()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="予報の材料を出す")
    ap.add_argument("--date", required=True)
    ap.add_argument("--pending", action="store_true")
    ap.add_argument("--game")
    a = ap.parse_args(argv)
    games = common.load_json(f"winner/games/{a.date}.json", default={})
    if a.pending:
        for gid in pending(games, have_preds(a.date), common.now_jst()):
            g = games[gid]
            print(gid, g["league"], g["tipoff"], f"{g['home']} vs {g['away']}")
        return 0
    if a.game:
        g = games.get(a.game)
        if not g:
            print(f"{a.date} に {a.game} は無い", file=sys.stderr)
            return 1
        print(digest(g, load_bgames(g["league"], a.date), bands.load_options()))
        return 0
    print(json.dumps(sorted(games), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
