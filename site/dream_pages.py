"""夢の対戦（/dream/）：実際には組まれていない対戦を、試合の予報と同じ式で計算し、試合シミュレーションで見せる。

試合の無い時期（中断・シーズンの合間）にも遊べる入口のページ。対戦は、その日の順位や強さから自動で選ぶ（毎日入れ替わる）。
- サッカー：得点の見込みは「データからの目安」（sform.guide）。リーグが違う対戦は、手順書（PREDICT.md）のカップ戦と同じく、
  リーグが1つ違うごとに上のリーグのチームを 0.3 上げ、下のリーグのチームを 0.3 下げる。
- バスケ：点差の見込みは強さの指標の差（中立の会場として、ホームの有利さは入れない）。ばらつきは予報と同じ sigma の目安。
ここは対戦と予報の数を作るだけ。ページは build.py が、試合ページと同じ部品（確率の図・1万回・シミュレーション）で書く。
"""
from __future__ import annotations

import html
from datetime import timedelta

import forecast
import form
import league_pages
import season_pages
import soccer
import sform
from teams import norm

LEAGUE_STEP = 0.3
J_RANK = {"J1リーグ": 1, "J2リーグ": 2, "J3リーグ": 3}


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def _soccer_top(data: dict, league: str) -> list[str]:
    return [r["name"] for r in season_pages.standings(data["shist"], league, _before(data)) if r["p"]]


def soccer_pred(data: dict, home: str, away: str, hl: str, al: str) -> dict:
    g = sform.guide(data["shist"], {"date": _before(data), "home": home, "away": away})
    lh, la = g["lh0"], g["la0"]
    step = (J_RANK[al] - J_RANK[hl]) * LEAGUE_STEP          # ホームが上のリーグなら正
    lh, la = round(min(sform.HI, max(sform.LO, lh + step)), 2), round(min(sform.HI, max(sform.LO, la - step)), 2)
    return forecast.finalize({"lh": lh, "la": la, "sport": "soccer", "model": forecast.MODEL}, [], {"sport": "soccer"})


def basket_pred(data: dict, league: str, home: str, away: str) -> dict | None:
    bg = data["bgames"].get(league, [])
    before = _before(data)
    r = form.ratings(bg, before)
    if not r or norm(home) not in r["teams"] or norm(away) not in r["teams"]:
        return None
    mu = round(r["teams"][norm(home)] - r["teams"][norm(away)], 1)
    sigma = form.sigma_guide(bg, before)
    return forecast.finalize({"mu": mu, "sigma": sigma, "model": forecast.MODEL}, data["options"])


def matchups(data: dict) -> list[dict]:
    """夢の対戦の一覧。{"slug", "title", "why", "g"（試合ページと同じ形の試合）, "pred", "sport"}。"""
    before = _before(data)
    out = []

    def add_soccer(slug, title, why, home, away, hl, al):
        if not home or not away or home == away:
            return
        g = {"gid": f"dream-{slug}", "date": before, "tipoff": "", "league": hl if hl == al else f"{hl}・{al}", "home": home, "away": away,
             "sport": "soccer"}
        out.append({"slug": slug, "title": title, "why": why, "g": g, "pred": soccer_pred(data, home, away, hl, al), "sport": "soccer"})

    j1, j2, j3 = (_soccer_top(data, lg) for lg in ("J1リーグ", "J2リーグ", "J3リーグ"))
    if len(j1) >= 2:
        add_soccer("j1-top", f"{j1[0]} vs {j1[1]}：J1の1位と2位", "J1の今の順位の1位と2位。", j1[0], j1[1], "J1リーグ", "J1リーグ")
    if j1 and j2:
        add_soccer("j1-j2", f"{j1[0]} vs {j2[0]}：J1の1位とJ2の1位", "J1とJ2の、今の順位の1位どうし。", j1[0], j2[0], "J1リーグ", "J2リーグ")
    if j2 and j3:
        add_soccer("j2-j3", f"{j2[0]} vs {j3[0]}：J2の1位とJ3の1位", "J2とJ3の、今の順位の1位どうし。", j2[0], j3[0], "J2リーグ", "J3リーグ")
    tbl = season_pages.standings(data["shist"], "J1リーグ", before)
    if len(tbl) >= 4:
        att = max(tbl, key=lambda r: (r["gf"], r["name"]))
        dfn = min((r for r in tbl if r["name"] != att["name"]), key=lambda r: (r["ga"], r["name"]))
        add_soccer("j1-attack-defense", f"{att['name']} vs {dfn['name']}：J1の最多得点と最少失点",
                   f"J1でいちばん点を取っている{att['name']}（{att['gf']}得点）と、いちばん点を取られていない{dfn['name']}（{dfn['ga']}失点）。",
                   att["name"], dfn["name"], "J1リーグ", "J1リーグ")
    for lg, slug, short in (("B.PREMIER", "bp-top", "B.PREMIER"), ("B.ONE", "bo-top", "B.ONE")):
        t = (league_pages.table(lg, data) or {}).get("rows", [])
        if len(t) >= 2:
            pred = basket_pred(data, lg, t[0]["name"], t[1]["name"])
            if pred:
                g = {"gid": f"dream-{slug}", "date": before, "tipoff": "", "league": lg, "home": t[0]["name"], "away": t[1]["name"]}
                out.append({"slug": slug, "title": f"{t[0]['name']} vs {t[1]['name']}：{short}の強さ1位と2位",
                            "why": f"{short}の強さランキングの1位と2位（中立の会場として、ホームの有利さを入れずに計算した）。",
                            "g": g, "pred": pred, "sport": "basket"})
    return out


def featured(items: list[dict], data: dict) -> dict | None:
    """今週の夢の対戦（週ごとに入れ替える）。"""
    if not items:
        return None
    week = data["now"].isocalendar()[1]
    return items[week % len(items)]


def lead(item: dict, options: list[dict]) -> str:
    g, p = item["g"], item["pred"]
    if item["sport"] == "soccer":
        h, d, a = soccer.wdl(p["probs"])
        return (f'得点の見込みは{g["home"]} {p["lh"]:.1f}・{g["away"]} {p["la"]:.1f}。'
                f'勝つ確率は{g["home"]} {h}%・引き分け {d}%・{g["away"]} {a}%。')
    import sitekit
    h, a = sitekit.win_pct(p, options)
    return f'点差の見込みは{g["home"]}から見て{p["mu"]:+.1f}点。勝つ確率は{g["home"]} {h}%・{g["away"]} {a}%。'
