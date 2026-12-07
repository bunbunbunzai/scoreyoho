"""サッカーのチームの材料。もとは data/soccer/hist.json（くじ公式のくじ結果のページに載る、90分のスコア）。

勝ち分けと平均得失点は、そのチームのリーグ（J1〜J3）のリーグ戦だけで数える。直近の試合と、前の試合からの日数はカップ戦も入れる。
「データからの目安」は、リーグの平均得点 × そのチームの攻撃の強さ × 相手の守備の弱さ。
強さは（1試合平均の得点 ÷ リーグの1チーム1試合の平均得点）を、試合数が少ないうちは 1 に寄せた値。
"""
from __future__ import annotations

from datetime import date

LEAGUES = ("J1リーグ", "J2リーグ", "J3リーグ")
PRIOR_HOME, PRIOR_AWAY = 1.45, 1.15     # リーグの試合が MIN_LEAGUE 未満のあいだ使う、ホーム・アウェイの平均得点
MIN_LEAGUE = 30
# 強さを 1 に寄せる重み（試合数）。2026-12-08 に、今季のリーグ戦443試合（両チームとも5試合以上を終えた試合）に、その試合より前の記録だけで
# 目安を当てはめて決めた。6 だと強いチームの得点を大きく見積もりすぎ（◎〇▲の確率の合計が上位3分の1の試合で、見込み41%に対して実際29%）、
# 20 だと見込みと実際がそろい（29%・36%・37%）、当たった選択肢に付けていた確率（対数尤度）も 10〜30 のあいだでほぼ最良だった。
SHRINK = 20
LO, HI = 0.3, 3.5                       # 目安の下限と上限


def _d(ymd: str) -> date:
    return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))


def finals(hist: dict, before: str, league: str | None = None) -> list[dict]:
    """before（YYYYMMDD）より前の、結果のある試合（古い順）。league を渡すと、その大会だけ。"""
    out = [g for g in hist.values() if g.get("status") == "当せん" and g["date"] < before
           and g.get("home_score") is not None and g.get("away_score") is not None and (league is None or g["league"] == league)]
    return sorted(out, key=lambda g: (g["date"], g["home"]))


def team_games(hist: dict, team: str, before: str, league: str | None = None) -> list[dict]:
    """そのチームの試合（新しい順）。gf・ga はそのチームの得点・失点。"""
    out = []
    for g in finals(hist, before, league):
        if g["home"] == team:
            out.append({"date": g["date"], "league": g["league"], "opp": g["away"], "home": True, "gf": g["home_score"], "ga": g["away_score"]})
        elif g["away"] == team:
            out.append({"date": g["date"], "league": g["league"], "opp": g["home"], "home": False, "gf": g["away_score"], "ga": g["home_score"]})
    return out[::-1]


def team_league(hist: dict, team: str, before: str) -> str | None:
    """そのチームのリーグ（今季いちばん多く試合をした J1〜J3）。リーグ戦が無ければ None。"""
    n = {lg: len(team_games(hist, team, before, lg)) for lg in LEAGUES}
    best = max(LEAGUES, key=lambda lg: n[lg])
    return best if n[best] else None


def _avg(xs: list[int]) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def team_form(hist: dict, team: str, before: str) -> dict:
    """今季のリーグ戦の勝ち分け・ホーム／アウェイ別・1試合平均の得失点、直近5試合（カップ戦も）、前の試合からの日数。"""
    league = team_league(hist, team, before)
    gs = team_games(hist, team, before, league) if league else []
    every = team_games(hist, team, before)

    def wdl(xs):
        return (sum(1 for g in xs if g["gf"] > g["ga"]), sum(1 for g in xs if g["gf"] == g["ga"]), sum(1 for g in xs if g["gf"] < g["ga"]))
    w, d, l = wdl(gs)
    hw, hd, hl = wdl([g for g in gs if g["home"]])
    aw, ad, al = wdl([g for g in gs if not g["home"]])
    return {"league": league, "n": len(gs), "w": w, "d": d, "l": l, "home_w": hw, "home_d": hd, "home_l": hl,
            "away_w": aw, "away_d": ad, "away_l": al, "gf": _avg([g["gf"] for g in gs]), "ga": _avg([g["ga"] for g in gs]),
            "gf_sum": sum(g["gf"] for g in gs), "ga_sum": sum(g["ga"] for g in gs),
            "rest_days": (_d(before) - _d(every[0]["date"])).days - 1 if every else None, "last5": every[:5]}


def baseline(hist: dict, league: str | None, before: str) -> dict:
    """リーグの目安：試合数、ホーム・アウェイの平均得点、引き分けの割合。試合が少ないうちは決めた値（thin=True）。"""
    gs = finals(hist, before, league) if league else []
    n = len(gs)
    if n < MIN_LEAGUE:
        return {"league": league, "n": n, "thin": True, "home_goals": PRIOR_HOME, "away_goals": PRIOR_AWAY, "draw_rate": None}
    return {"league": league, "n": n, "thin": False, "home_goals": round(sum(g["home_score"] for g in gs) / n, 2),
            "away_goals": round(sum(g["away_score"] for g in gs) / n, 2),
            "draw_rate": round(sum(1 for g in gs if g["home_score"] == g["away_score"]) / n * 100)}


def strength(form: dict, base: dict) -> tuple[float, float]:
    """（攻撃の強さ, 守備の弱さ）。1 が平均。試合数が少ないうちは 1 に寄せる。"""
    per_team = (base["home_goals"] + base["away_goals"]) / 2
    n = form["n"]
    return (form["gf_sum"] / per_team + SHRINK) / (n + SHRINK), (form["ga_sum"] / per_team + SHRINK) / (n + SHRINK)


def _clip(x: float) -> float:
    return round(min(HI, max(LO, x)), 2)


def guide(hist: dict, game: dict) -> dict:
    """データからの目安 {"lh0", "la0", "note"}。note は、目安をそのまま使えない事情（データ不足・リーグの違い）。"""
    day = game["date"]
    hf, af = team_form(hist, game["home"], day), team_form(hist, game["away"], day)
    hb, ab = baseline(hist, hf["league"], day), baseline(hist, af["league"], day)
    notes = [f"データ不足：{name} の今季のリーグ戦が3試合未満（平均的な強さとして計算した）"
             for name, f in ((game["home"], hf), (game["away"], af)) if f["n"] < 3]
    if hf["league"] and af["league"] and hf["league"] != af["league"]:
        notes.append(f"リーグが違う（{game['home']}は{hf['league']}、{game['away']}は{af['league']}）："
                     "目安は、それぞれのリーグの中での強さをそのまま使った値。リーグの差は入っていない")
    h_att, h_def = strength(hf, hb)
    a_att, a_def = strength(af, ab)
    home_goals = (hb["home_goals"] + ab["home_goals"]) / 2
    away_goals = (hb["away_goals"] + ab["away_goals"]) / 2
    return {"lh0": _clip(home_goals * h_att * a_def), "la0": _clip(away_goals * a_att * h_def), "note": "\n".join(notes)}


def h2h(hist: dict, home: str, away: str, before: str) -> list[dict]:
    """今季の、この2チームの対戦（新しい順）。"""
    return [g for g in finals(hist, before) if {g["home"], g["away"]} == {home, away}][::-1]
