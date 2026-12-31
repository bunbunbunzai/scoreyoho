"""Bリーグの順位予報（site/bseason_pages.py）の「強さの揺れ」（STRENGTH_SD）を、今季の実際の試合で確かめる。

毎週火曜の時点までの記録だけで強さを出し、その後の実際の試合の各チームの勝数を、揺れの大きさを変えながらくり返して当てる。
80%・50% の幅に実際の勝数が入った割合と、外れの大きさ（z2。1 なら幅がちょうどよい）を出す。
手で動かす確かめ用（毎日の作業では使わない）。numpy が要る：python scripts/backtest_bseason.py
"""
import json, sys, math
from datetime import date, timedelta
import numpy as np
from pathlib import Path
R = str(Path(__file__).resolve().parent.parent)
sys.path[:0] = [R + "/site", R + "/scraper"]
import form
from teams import norm

def load(f):
    x = json.load(open(f"{R}/data/bleague/2026/{f}.json"))
    return [b for b in x.values() if b.get("state") == "FINAL" and b.get("home_score") is not None]

def run(games, cut, sds, shrink=1.0, sims=4000, rng=None, walk=0.0):
    r = form.ratings(games, cut)
    if r is None: return None
    sigma = form.sigma_guide(games, cut)
    fut = [b for b in games if b["date"] >= cut]
    teams = sorted(r["teams"])
    ix = {t: i for i, t in enumerate(teams)}
    cnt = {}
    for b in games:
        if b["date"] < cut:
            for s in ("home", "away"): cnt[norm(b[s])] = cnt.get(norm(b[s]), 0) + 1
    fut = [b for b in fut if cnt.get(norm(b["home"]), 0) >= 3 and cnt.get(norm(b["away"]), 0) >= 3]
    if len(fut) < 40: return None
    h = np.array([ix[norm(b["home"])] for b in fut]); a = np.array([ix[norm(b["away"])] for b in fut])
    rt = np.array([r["teams"][t] for t in teams])
    mu = r["hca"] + shrink * (rt[h] - rt[a])
    act = np.zeros(len(teams)); gp = np.zeros(len(teams))
    for k, b in enumerate(fut):
        gp[h[k]] += 1; gp[a[k]] += 1
        act[h[k] if b["home_score"] > b["away_score"] else a[k]] += 1
    out = {}
    for sd in sds:
        off = rng.normal(0, sd, (sims, len(teams)))
        m = mu + off[:, h] - off[:, a] + rng.normal(0, sigma, (sims, len(fut)))
        hw = m > 0
        w = np.zeros((sims, len(teams)))
        for k in range(len(fut)):
            w[:, h[k]] += hw[:, k]; w[:, a[k]] += ~hw[:, k]
        res = []
        for i in range(len(teams)):
            if gp[i] < 8: continue
            lo = (w[:, i] < act[i]).mean(); hi = (w[:, i] <= act[i]).mean()
            c80 = max(0, min(hi, .9) - max(lo, .1)) / (hi - lo) if hi > lo else float(.1 < lo < .9)
            c50 = max(0, min(hi, .75) - max(lo, .25)) / (hi - lo) if hi > lo else float(.25 < lo < .75)
            z = (act[i] - w[:, i].mean()) / max(w[:, i].std(), 1e-9)
            res.append((c80, c50, z * z, gp[i]))
        out[sd] = res
    return out

if __name__ == "__main__":
    rng = np.random.default_rng(1)
    sds = [0, 1, 2, 3, 3.6, 4, 5]
    for shrink in (1.0, 0.85):
        print("shrink", shrink)
        tot = {sd: [] for sd in sds}
        for f in ("premier", "one"):
            g = load(f)
            per = {sd: [] for sd in sds}
            d = date(2026, 10, 20)
            while d <= date(2026, 12, 8):
                o = run(g, d.strftime("%Y%m%d"), sds, shrink, rng=rng)
                if o:
                    for sd in sds: per[sd] += o[sd]
                d += timedelta(days=7)
            for sd in sds:
                x = np.array(per[sd]); tot[sd] += per[sd]
                print(f"  {f:8s} sd={sd:<4} n={len(x)} 80%={x[:,0].mean():.3f} 50%={x[:,1].mean():.3f} z2={x[:,2].mean():.2f} gp={x[:,3].mean():.1f}")
        for sd in sds:
            x = np.array(tot[sd]); print(f"  both     sd={sd:<4} n={len(x)} 80%={x[:,0].mean():.3f} 50%={x[:,1].mean():.3f} z2={x[:,2].mean():.2f}")
