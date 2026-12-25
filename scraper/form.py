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


def forfeits(bgames: list[dict], team: str, before: str) -> list[tuple[bool, bool]]:
    """不戦勝・不戦敗の試合：（ホームか, 勝ちか）の並び。公式は 20-0 で記録し、状態（state）は空のまま（2026-11-15 信州−茨城）。
    試合をしていないので、平均の得失点や強さには入れず、勝敗にだけ数える。"""
    t = norm(team)
    out = []
    for b in bgames:
        if (b.get("state") == "" and {b.get("home_score"), b.get("away_score")} == {20, 0} and _ymd(b.get("date"))
                and b["date"] < before and t in (norm(b.get("home") or ""), norm(b.get("away") or ""))):
            home = norm(b["home"]) == t
            out.append((home, (b["home_score"] > b["away_score"]) == home))
    return out


def team_form(bgames: list[dict], team: str, before: str) -> dict:
    """今季の勝敗・ホーム／アウェイ別・平均得失点・直近5試合の点差・前の試合からの日数。
    勝敗（w・l とホーム／アウェイ別）には不戦勝・不戦敗も数える。n と平均は、実際にした試合だけ。"""
    gs = team_games(bgames, team, before)
    ff = forfeits(bgames, team, before)
    w = sum(1 for g in gs if g["margin"] > 0)
    rest = (_d(before) - _d(gs[0]["date"])).days - 1 if gs else None
    return {
        "n": len(gs), "w": w + sum(1 for _, won in ff if won), "l": len(gs) - w + sum(1 for _, won in ff if not won),
        "forfeit_w": sum(1 for _, won in ff if won), "forfeit_l": sum(1 for _, won in ff if not won),
        "home_w": sum(1 for g in gs if g["home"] and g["margin"] > 0) + sum(1 for h, won in ff if h and won),
        "home_l": sum(1 for g in gs if g["home"] and g["margin"] < 0) + sum(1 for h, won in ff if h and not won),
        "away_w": sum(1 for g in gs if not g["home"] and g["margin"] > 0) + sum(1 for h, won in ff if not h and won),
        "away_l": sum(1 for g in gs if not g["home"] and g["margin"] < 0) + sum(1 for h, won in ff if not h and not won),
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
    """2026-12-13 までの点差の目安（平均得失点差の差の半分）。いまの目安は rating_guide。比べるために残している。"""
    if hf["n"] >= 3 and af["n"] >= 3:
        return round(base["hca"] + 0.5 * (hf["margin"] - af["margin"]), 1)
    return base["hca"]


# 強さの指標（2026-12-13 から。点差の目安のもと）。今季のそれまでの全試合の点差を、「ホームの有利さ＋ホームの強さ−アウェイの強さ」で
# 説明するように、チームごとの強さを決める（対戦相手の強さが入る）。新しい試合ほど重く見て（RATING_HALF_LIFE 日で重みが半分）、
# 試合が少ないチームの強さは 0（平均）に寄せる（RATING_LAMBDA）。値は、今季の前半の試合で決めて後半の試合で確かめた
# （外れの大きさ：平均得失点差の式 14.30 → 13.85。docs/superpowers/specs/2026-12-13-confidence-rebuild-design.md）。
# 2026-12-19 の試合から RATING_LAMBDA を 4 → 2 にした（強さを平均に寄せすぎない）。今季の530試合で、どの試合もその日より前の記録だけで
# 当てはめると、点差の外れ 13.54 → 13.40、◎〇▲の的中 38.8% → 39.6%（376試合。docs/superpowers/specs/2026-12-18-model3-design.md）。
RATING_LAMBDA = 2.0
RATING_HALF_LIFE = 25.0
RATING_MIN = 30        # リーグの試合がこれより少ないうちは、強さの指標を使わない


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """連立一次方程式 a x = b を解く（部分ピボットつきの消去法）。"""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            if f:
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for c in range(n - 1, -1, -1):
        x[c] = (m[c][n] - sum(m[c][k] * x[k] for k in range(c + 1, n))) / m[c][c]
    return x


def ratings(bgames: list[dict], before: str) -> dict | None:
    """before より前の試合から決めた強さの指標 {"hca": ホームの有利さ, "teams": {チーム（norm 済み）: 強さ}}。
    試合が RATING_MIN に満たないときは None。"""
    fin = _finals(bgames, before)
    if len(fin) < RATING_MIN:
        return None
    names = sorted({norm(b["home"]) for b in fin} | {norm(b["away"]) for b in fin})
    ix = {t: i for i, t in enumerate(names)}
    n = len(names)
    a = [[0.0] * (n + 1) for _ in range(n + 1)]
    y = [0.0] * (n + 1)
    day = _d(before)
    for b in fin:
        w = 0.5 ** ((day - _d(b["date"])).days / RATING_HALF_LIFE)
        m = b["home_score"] - b["away_score"]
        terms = ((ix[norm(b["home"])], 1.0), (ix[norm(b["away"])], -1.0), (n, 1.0))
        for i, xi in terms:
            y[i] += w * xi * m
            for j, xj in terms:
                a[i][j] += w * xi * xj
    for i in range(n):
        a[i][i] += RATING_LAMBDA
    beta = _solve(a, y)
    return {"hca": beta[n], "teams": dict(zip(names, beta[:n]))}


# けが人の補正（2026-12-27 の試合から）。Bリーグ公式の離脱の一覧（injury.py）に載っている外国籍選手の数で、点差の目安を動かす。
# 強さの指標には、その選手が抜けたあとの試合も入っているので、動かすのは「今の離脱の人数 − これまでの試合での離脱の人数の平均
# （強さの指標と同じ重み）」の分だけ。離脱が続くと補正は小さくなり、復帰したときは逆に上がる。
# 値は、今季の580試合の点差の外れに当てはめて決めた（1人あたり −3.7±1.3点。前半と後半で同じ向き）。少し0に寄せて 3.4 にした。
# どの試合もその日より前の記録だけで当てはめると、点差の外れ 13.94 → 13.86、◎〇▲の的中 35.8% → 36.7%（469試合。的中の差は誤差の範囲）。
# 日本人選手の離脱には、点差への影響が見えなかったので使わない。
INJURY_FROM = "20261227"
INJURY_PT = 3.4


def _out(injuries: list[dict], team: str, day: str) -> int:
    """day の試合に出られない外国籍選手の数（公示日の次の日から、抹消日まで）。前の日の夜の予報で分かっていることだけを使う。"""
    t = norm(team)
    return sum(1 for r in injuries if r["foreign"] and norm(r["team"]) == t and r["from"] < day and (r["to"] is None or r["to"] >= day))


def injury_shift(bgames: list[dict], injuries: list[dict], team: str, day: str) -> float:
    """今の離脱の人数 − これまでの今季の試合での離脱の人数の平均（新しい試合ほど重く見る）。"""
    now = _out(injuries, team, day)
    d = _d(day)
    ws = [(0.5 ** ((d - _d(g["date"])).days / RATING_HALF_LIFE), _out(injuries, team, g["date"])) for g in team_games(bgames, team, day)]
    return now - sum(w * n for w, n in ws) / (sum(w for w, _ in ws) + RATING_LAMBDA)


def injury_points(bgames: list[dict], injuries: list[dict] | None, home: str, away: str, day: str) -> float:
    """けが人の補正（ホームから見た点差に足す点）。INJURY_FROM より前の試合と、一覧の無いときは 0。"""
    if not injuries or day < INJURY_FROM:
        return 0.0
    return -INJURY_PT * (injury_shift(bgames, injuries, home, day) - injury_shift(bgames, injuries, away, day))


def rating_guide(bgames: list[dict], home: str, away: str, before: str, injuries: list[dict] | None = None) -> float:
    """データからの点差の目安（ホームから見た点差。2026-12-13 から）。両チームとも3試合以上あり、リーグの試合が
    RATING_MIN 以上あるときは、強さの指標から「ホームの有利さ＋ホームの強さ−アウェイの強さ」。それ以外はリーグのホームの平均点差。
    injuries（injury.load の list）を渡すと、けが人の補正も足す。"""
    r = ratings(bgames, before)
    h, a = norm(home), norm(away)
    if r is None or min(len(team_games(bgames, home, before)), len(team_games(bgames, away, before))) < 3 \
            or h not in r["teams"] or a not in r["teams"]:
        return league_baseline(bgames, before)["hca"]
    return round(r["hca"] + r["teams"][h] - r["teams"][a] + injury_points(bgames, injuries, home, away, before), 1)


def guide_errors(bgames: list[dict], before: str) -> list[tuple[dict, float]]:
    """before より前の試合に、その試合の日より前の記録だけで点差の目安を当てはめた結果 [(試合, 目安)]。
    両チームとも3試合以上たち、強さの指標を出せた試合だけ。"""
    out = []
    count: dict[str, int] = {}
    cache: dict[str, dict | None] = {}
    for b in sorted(_finals(bgames, before), key=lambda b: (b["date"], b.get("tipoff", ""))):
        h, a = norm(b["home"]), norm(b["away"])
        day = b["date"]
        if day not in cache:
            cache[day] = ratings(bgames, day)
            seen = {}
            for x in _finals(bgames, day):
                for t in (norm(x["home"]), norm(x["away"])):
                    seen[t] = seen.get(t, 0) + 1
            count = seen
        r = cache[day]
        if r is not None and count.get(h, 0) >= 3 and count.get(a, 0) >= 3:
            out.append((b, round(r["hca"] + r["teams"][h] - r["teams"][a], 1)))
    return out


def sigma_guide(bgames: list[dict], before: str, min_games: int = 30) -> float:
    """sigma の目安：before までの試合で、点差の目安（rating_guide）が実際の点差からどれだけ外れたか（2乗の平均の平方根）。
    当てはめられた試合が min_games に満たないときは DEFAULT_SIGMA_GUIDE。予報の範囲（8〜18）に収める。"""
    errs = [b["home_score"] - b["away_score"] - mu for b, mu in guide_errors(bgames, before)]
    if len(errs) < min_games:
        return DEFAULT_SIGMA_GUIDE
    return round(min(18.0, max(8.0, (sum(e * e for e in errs) / len(errs)) ** 0.5)), 1)


def h2h(bgames: list[dict], home: str, away: str, before: str) -> list[dict]:
    """今季の直接対決（どちらのホームでも。新しい順）。"""
    h, a = norm(home), norm(away)
    out = [b for b in _finals(bgames, before) if {norm(b["home"]), norm(b["away"])} == {h, a}]
    return sorted(out, key=lambda b: (b["date"], b.get("tipoff", "")), reverse=True)
