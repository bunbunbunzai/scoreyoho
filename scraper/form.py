"""チームの調子・リーグの目安・点差の目安（予報の材料。Bリーグ公式の試合結果だけから計算する）。"""
from __future__ import annotations

import statistics
from datetime import date

from teams import norm

DEFAULT_HCA = 2.0     # 試合が30未満のときのホームの平均点差
DEFAULT_SIGMA = 12.0  # 試合が30未満のときの点差のばらつき
DEFAULT_TOTAL = 165.0  # 試合が30未満のときの、1試合の合計点（両チームの得点の和）の目安
DEFAULT_SIGMA_GUIDE = 15.0  # sigma の目安を出せるだけの試合が無いとき（2026-27季の実測 14.1〜15.0 に合わせた）


def _d(ymd: str) -> date:
    return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))


def _finals(bgames: list[dict], before: str) -> list[dict]:
    # 日付の読めなかった結果（YYYYMMDD でないもの）は数えない。並びも日数の計算も日付に頼るため
    return [b for b in bgames if b.get("state") == "FINAL" and b.get("home_score") is not None
            and b.get("away_score") is not None and _ymd(b.get("date")) and b["date"] < before]


def _ymd(v) -> bool:
    return isinstance(v, str) and len(v) == 8 and v.isdigit()


def last_final_date(bgames: list[dict], before: str) -> str | None:
    """before（YYYYMMDD）より前に終わった試合のうち、いちばん新しい日付（無ければ None）。どこまでの結果を使ったかを示すのに使う。"""
    return max((b["date"] for b in _finals(bgames, before)), default=None)


def team_games(bgames: list[dict], team: str, before: str) -> list[dict]:
    """before（YYYYMMDD）より前に終わった、そのチームの試合（新しい順）。"""
    t = norm(team)
    out = []
    for b in _finals(bgames, before):
        if norm(b["home"]) == t:
            out.append({"date": b["date"], "opp": b["away"], "home": True, "pf": b["home_score"], "pa": b["away_score"],
                        "margin": b["home_score"] - b["away_score"], "_tip": b.get("tipoff", "")})
        elif norm(b["away"]) == t:
            out.append({"date": b["date"], "opp": b["home"], "home": False, "pf": b["away_score"], "pa": b["home_score"],
                        "margin": b["away_score"] - b["home_score"], "_tip": b.get("tipoff", "")})
    out.sort(key=lambda x: (x["date"], x["_tip"]), reverse=True)
    for x in out:
        del x["_tip"]
    return out


def _avg(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 1) if xs else None


def team_form(bgames: list[dict], team: str, before: str) -> dict:
    """今季の勝敗・ホーム／アウェイ別・平均得失点・直近5試合の点差・前の試合からの日数。"""
    gs = team_games(bgames, team, before)
    w = sum(1 for g in gs if g["margin"] > 0)
    rest = (_d(before) - _d(gs[0]["date"])).days - 1 if gs else None
    return {
        "n": len(gs), "w": w, "l": len(gs) - w,
        "home_w": sum(1 for g in gs if g["home"] and g["margin"] > 0), "home_l": sum(1 for g in gs if g["home"] and g["margin"] < 0),
        "away_w": sum(1 for g in gs if not g["home"] and g["margin"] > 0), "away_l": sum(1 for g in gs if not g["home"] and g["margin"] < 0),
        "pf": _avg([g["pf"] for g in gs]), "pa": _avg([g["pa"] for g in gs]), "margin": _avg([g["margin"] for g in gs]),
        "margin5": _avg([g["margin"] for g in gs[:5]]) if len(gs) >= 5 else None,
        "rest_days": rest, "b2b": rest == 0, "last10": gs[:10],
    }


def league_baseline(bgames: list[dict], before: str) -> dict:
    """ホームの平均点差（hca）と点差のばらつき（母標準偏差）。30試合未満は決めた値。"""
    ms = [b["home_score"] - b["away_score"] for b in _finals(bgames, before)]
    if len(ms) < 30:
        return {"n": len(ms), "hca": DEFAULT_HCA, "sigma": DEFAULT_SIGMA}
    return {"n": len(ms), "hca": round(statistics.fmean(ms), 1), "sigma": round(statistics.pstdev(ms), 1)}


def league_total(bgames: list[dict], before: str) -> float:
    """before より前の試合の、1試合の合計点の平均（小数1桁）。30試合未満は DEFAULT_TOTAL。"""
    ts = [b["home_score"] + b["away_score"] for b in _finals(bgames, before)]
    return round(statistics.fmean(ts), 1) if len(ts) >= 30 else DEFAULT_TOTAL


def expected_total(hf: dict, af: dict, league: float) -> float:
    """試合シミュレーションの合計点の目安。両チームとも3試合以上なら、
    （ホームの平均得点＋アウェイの平均失点）/2 ＋（アウェイの平均得点＋ホームの平均失点）/2。それ以外はリーグの平均。"""
    vals = (hf.get("pf"), hf.get("pa"), af.get("pf"), af.get("pa"))
    if hf.get("n", 0) >= 3 and af.get("n", 0) >= 3 and None not in vals:
        return round((hf["pf"] + af["pa"]) / 2 + (af["pf"] + hf["pa"]) / 2, 1)
    return league


def mu0(hf: dict, af: dict, base: dict) -> float:
    """データからの点差の目安（ホームから見た点差）。両チームとも3試合以上あるときだけ調子を入れる。"""
    if hf["n"] >= 3 and af["n"] >= 3:
        return round(base["hca"] + 0.5 * (hf["margin"] - af["margin"]), 1)
    return base["hca"]


def sigma_guide(bgames: list[dict], before: str, min_games: int = 30) -> float:
    """sigma の目安：before までの試合で、「データからの目安」（mu0）が実際の点差からどれだけ外れたか（標準偏差）。
    両チームとも3試合以上たってからの試合が min_games に満たないときは DEFAULT_SIGMA_GUIDE。予報の範囲（8〜18）に収める。"""
    errs = []
    for b in _finals(bgames, before):
        hf, af = team_form(bgames, b["home"], b["date"]), team_form(bgames, b["away"], b["date"])
        if hf["n"] < 3 or af["n"] < 3:
            continue
        errs.append(b["home_score"] - b["away_score"] - mu0(hf, af, league_baseline(bgames, b["date"])))
    if len(errs) < min_games:
        return DEFAULT_SIGMA_GUIDE
    return round(min(18.0, max(8.0, statistics.pstdev(errs))), 1)


def h2h(bgames: list[dict], home: str, away: str, before: str) -> list[dict]:
    """今季の直接対決（どちらのホームでも。新しい順）。"""
    h, a = norm(home), norm(away)
    out = [b for b in _finals(bgames, before) if {norm(b["home"]), norm(b["away"])} == {h, a}]
    return sorted(out, key=lambda b: (b["date"], b.get("tipoff", "")), reverse=True)
