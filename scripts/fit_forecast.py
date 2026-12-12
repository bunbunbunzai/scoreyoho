"""予報の式の値を決め直すための計算（月に1回ほど、手で走らせる。サイトは書き換えない）。

バスケ：点差の目安（form.rating_guide）を今季の終わった試合に当てはめ（どの試合も、その日より前の記録だけ）、
  点差の帯ごとの補正（forecast.BAND_MULT）と、自信度の区切り（forecast.CONF_A・CONF_B）の候補を出す。
  前半の試合で決めた値を後半の試合で確かめた結果も出す。
サッカー：自信度（得点の見込みの差）ごとの、◎〇▲の的中率と回収率（払戻は実際の額）を出す。

使い方：python scripts/fit_forecast.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scraper"))

import bands  # noqa: E402
import forecast  # noqa: E402
import form  # noqa: E402
import sform  # noqa: E402
import soccer  # noqa: E402


SHRINK = 10


def _load(rel: str):
    return json.loads((ROOT / "data" / rel).read_text(encoding="utf-8"))


def basket_rows(season: str = "2026") -> list[dict]:
    rows = []
    for key in ("premier", "one"):
        games = list(_load(f"bleague/{season}/{key}.json").values())
        rows += [{"date": b["date"], "mu": mu, "m": b["home_score"] - b["away_score"]} for b, mu in form.guide_errors(games, "99999999")]
    return sorted(rows, key=lambda r: r["date"])


def rms(xs: list[float]) -> float:
    return math.sqrt(sum(x * x for x in xs) / len(xs))


def fit_mult(rows: list[dict], sigma: float, options: list[dict]) -> list[float]:
    """帯ごとの補正：（実際に出た回数＋SHRINK）÷（補正なしの確率の合計＋SHRINK）。SHRINK は、試合の少ない帯の補正を 1 に寄せるための数。"""
    pred, act = [0.0] * 8, [0] * 8
    for r in rows:
        for i, p in enumerate(forecast.raw_band_probs(r["mu"], sigma, options, None)):
            pred[i % 8] += p
        act[(bands.option_for(r["m"], 0, options) - 1) % 8] += 1
    return [round((a + SHRINK) / (p + SHRINK), 2) for a, p in zip(act, pred)]


def top3(r: dict, sigma: float, mult, options) -> tuple[int, bool]:
    p = forecast.band_probs(r["mu"], sigma, options, mult)
    marks = forecast.marks_from(p)
    return sum(p[n - 1] for n in marks.values()), bands.option_for(r["m"], 0, options) in marks.values()


def thirds(vals: list[int]) -> tuple[int, int]:
    s = sorted(vals)
    return s[len(s) * 2 // 3], s[len(s) // 3]


def table(rows, sigma, mult, cuts, options) -> str:
    out = {"A": [0, 0], "B": [0, 0], "C": [0, 0]}
    for r in rows:
        s, hit = top3(r, sigma, mult, options)
        c = "A" if s >= cuts[0] else "B" if s >= cuts[1] else "C"
        out[c][0] += 1
        out[c][1] += hit
    n, h = sum(v[0] for v in out.values()), sum(v[1] for v in out.values())
    return " / ".join(f"{c} {v[0]}試合 {v[1] / v[0]:.1%}" for c, v in out.items() if v[0]) + f" / 全体 {n}試合 {h / n:.1%}"


def basket() -> None:
    options = bands.load_options()
    rows = basket_rows()
    half = len(rows) // 2
    a, b = rows[:half], rows[half:]
    print(f"== バスケ：{len(rows)}試合（{rows[0]['date']}〜{rows[-1]['date']}）")
    sa = rms([r["m"] - r["mu"] for r in a])
    ma = fit_mult(a, sa, options)
    ca = thirds([top3(r, sa, ma, options)[0] for r in a])
    print(f"前半で決めた値：sigma {sa:.2f}・補正 {ma}・区切り {ca}")
    print("  後半で確かめる（補正あり）：", table(b, sa, ma, ca, options))
    c0 = thirds([top3(r, sa, None, options)[0] for r in a])
    print("  後半で確かめる（補正なし）：", table(b, sa, None, c0, options))
    s = rms([r["m"] - r["mu"] for r in rows])
    m = fit_mult(rows, s, options)
    c = thirds([top3(r, s, m, options)[0] for r in rows])
    print(f"全体で決めた値（forecast.py に書く候補）：sigma {s:.2f}・BAND_MULT = {m}・CONF_A, CONF_B = {c}")
    print("  全体（決めたのと同じ試合。参考）：", table(rows, s, m, c, options))


def soccer_() -> None:
    hist, res = _load("soccer/hist.json"), _load("winner/results.json")
    rows = []
    for gid, g in sorted(hist.items(), key=lambda kv: (kv[1]["date"], kv[0])):
        if (g.get("status") != "当せん" or g.get("league") not in sform.LEAGUES or g.get("home_score") is None or g.get("away_score") is None
                or min(sform.team_form(hist, g[s], g["date"])["n"] for s in ("home", "away")) < 5):
            continue
        gd = sform.guide(hist, g)
        marks = forecast.marks_from(soccer.probs(gd["lh0"], gd["la0"]))
        hit = soccer.no_for(g["home_score"], g["away_score"]) in marks.values()
        rows.append((soccer.confidence(gd["lh0"], gd["la0"]), hit, ((res.get(gid) or {}).get("payout_yen") or 0) if hit else 0))
    half = len(rows) // 2
    print(f"== サッカー：{len(rows)}試合。自信度の区切りは 得点の見込みの差 {soccer.GAP_A}・{soccer.GAP_B}")
    for name, rs in (("前半", rows[:half]), ("後半", rows[half:]), ("全体", rows)):
        parts = []
        for c in "ABC":
            g = [r for r in rs if r[0] == c]
            if g:
                parts.append(f"{c} {len(g)}試合 的中{sum(r[1] for r in g) / len(g):.1%} 回収{sum(r[2] for r in g) / (600 * len(g)):.1%}")
        print(f"  {name}：" + " / ".join(parts))


if __name__ == "__main__":
    basket()
    soccer_()
