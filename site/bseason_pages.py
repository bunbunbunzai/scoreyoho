"""Bリーグの順位予報（/season/b-premier/・/season/b-one/）：地区ごとの今の順位表と、残りの試合を何千回もくり返して出した
「地区優勝・プレーオフ出場・プレーオフ優勝の確率」。

- 今の成績は、Bリーグ公式の試合結果（data/bleague/<季>/<リーグ>.json）から数える。
- 残りの試合は、Bリーグ公式の日程（scraper/bschedule.py が書く data/schedule/bleague.json）のうち、結果の入っていない試合。
  Bリーグはチームごとに対戦の組み方が違う（他地区との対戦は一部だけ）ので、総当たりではなく、公式の日程そのものを使う。
- 1試合の点差の見込みは、試合の予報と同じ「データからの目安」（強さの指標から「ホームの有利さ＋ホームの強さ−アウェイの強さ」）、
  ばらつきは試合の予報と同じ「sigma の目安」。点差を正規分布で抽選する（0点差は延長として半々）。
  くり返しの1回ごとに、チームの強さを少し揺らす（STRENGTH_SD。残りの期間に調子が変わる分と、強さの指標そのものの誤差。
  揺らさないと、80%の幅に実際は70%しか入らず、言い切りすぎになる）。揺らした強さは、その回のプレーオフにもそのまま使う。
- 順位の決め方・プレーオフの出場枠・試合方式は、2026-27 リーグ戦試合実施要項（第2条・第9条第3項）と、
  B.PREMIER／B.ONE プレーオフ試合実施要項（第2条・第3条）による（2026-12-24 に公式の PDF で確かめた）。
  同率のときの「当該クラブ間の1試合平均得点」「全試合の1試合平均得点」は、得点をくり返していないので使わず、抽選にしている。
  プレーオフの組み合わせは公式の図を読めなかったので、出場順位の1位対8位（B.ONE は1位対16位）の形と仮定している。
- 2026-27 季から、成績による昇格・降格は無い（B.革新。どのリーグに入るかは審査で決まる）。
- くり返しは乱数で行うが、種を日付から決めるので、同じ日のデータなら何度作っても同じ数字になる。

ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import html
import json
import math
import random
from datetime import timedelta
from pathlib import Path

import config
import form
import sitekit
from teams import norm

SEASON = "2026-27"
SIMS = 10000
MIN_DONE = 30                  # リーグの終わった試合がこれより少ないうちは、くり返しをしない
# 強さの揺れ（点。くり返しの1回ごとに、チームごとに正規分布で引いて、その回の全試合の点差の見込みに足す）。
# 今季の 10/20〜12/8 の毎週火曜の時点の記録だけで、その後 12/30 までの各チームの勝数を当てて決めた（B.PREMIER と B.ONE の
# のべ361チーム、1チーム平均13.6試合）。勝数の80%の幅に実際が入った割合：揺らさない 70% → 2点 74% → 3点 77% → 4点 80.5% → 5点 84%。
# リーグ別では B.PREMIER は5点で79%、B.ONE は3点で83%と分かれるが、チーム数が少なく差は誤差の範囲なので、1つの値にした。
# 強さの差を一律に縮める方法（0.85倍）も試したが、幅の当たりは変わらなかった（70% → 71%）ので使わない。
STRENGTH_SD = 4.0

# 地区分け（2025-10-31 発表の 2026-27 季の地区分け。チーム名は試合結果の表記）
DIVISIONS = {
    "B.PREMIER": {
        "東地区": ["北海道", "仙台", "秋田", "茨城", "宇都宮", "群馬", "A千葉", "千葉J", "A東京", "東京SR", "川崎", "横浜BC", "富山"],
        "西地区": ["信州", "三遠", "三河", "名古屋D", "滋賀", "京都", "大阪", "神戸", "島根", "広島", "佐賀", "長崎", "琉球"],
    },
    "B.ONE": {
        "北地区": ["青森", "岩手", "山形", "福島", "越谷"],
        "東地区": ["埼玉", "東京U", "東京Z", "立川", "八王子"],
        "中地区": ["横浜EX", "新潟", "金沢", "福井", "岐阜"],
        "西地区": ["静岡", "FE名古屋", "奈良", "岡山", "徳島"],
        "南地区": ["香川", "愛媛", "福岡", "熊本", "鹿児島"],
    },
}
# div_top：地区の何位までがプレーオフに出るか。wc：残りのチームから何チームがワイルドカードで出るか。
# rounds：プレーオフの各回の「何勝で勝ち抜けか」と、試合ごとにどちらのホームか（True＝出場順位の上位）。
RULES = {
    "B.PREMIER": {"slug": "b-premier", "div_top": 3, "wc": 2, "games": 60,
                  "rounds": [(2, (True, True, True)), (2, (True, True, True)), (3, (True, True, False, False, True))]},
    "B.ONE": {"slug": "b-one", "div_top": 2, "wc": 6, "games": 60,
              "rounds": [(2, (True, True, True))] * 4},
}
SOURCES = [("2026-27 リーグ戦試合実施要項", "https://www.bleague.jp/files/user/about/pdf/r-19.pdf"),
           ("B.PREMIERプレーオフ試合実施要項", "https://www.bleague.jp/files/user/about/pdf/r-20.pdf"),
           ("B.ONEプレーオフ試合実施要項", "https://www.bleague.jp/files/user/about/pdf/r-21.pdf"),
           ("2026-27シーズンの地区分け", "https://www.bleague.jp/media_news/detail/id=541344"),
           ("B.革新（昇格・降格の廃止）", "https://www.bleague.jp/new-bleague/")]


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def load(root: Path) -> list[dict]:
    """Bリーグ公式の日程（data/schedule/bleague.json）。無いとき・読めないときは空。"""
    p = root / "data" / "schedule" / "bleague.json"
    try:
        xs = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in xs if isinstance(x, dict) and {"date", "league", "home", "away"} <= set(x)]


def path_of(league: str) -> str | None:
    r = RULES.get(league)
    return f"/season/{r['slug']}/" if r else None


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def division_of(league: str) -> dict[str, str]:
    return {norm(t): d for d, ts in DIVISIONS[league].items() for t in ts}


def played(bgames: list[dict], before: str) -> list[dict]:
    """順位に数える試合：スコアの入った before より前の試合（FINAL のほか、没収試合のように状態の空いた試合も数える）。"""
    return [b for b in bgames if b.get("home_score") is not None and b.get("away_score") is not None
            and form._ymd(b.get("date")) and b["date"] < before and b.get("state") in ("FINAL", "")]


def remaining(league: str, bgames: list[dict], fixtures: list[dict], before: str) -> list[dict]:
    """残りの試合：公式の日程のうち、結果の入っていない試合（試合の番号で照らす）。"""
    done = {b.get("key") for b in played(bgames, before)}
    div = division_of(league)
    return [x for x in fixtures if x.get("league") == league and x.get("src") == "bleague" and x.get("id") not in done
            and norm(x.get("home", "")) in div and norm(x.get("away", "")) in div]


def standings(league: str, bgames: list[dict], before: str) -> list[dict]:
    """地区ごとの今の順位表。[{name, key, div, w, l, pf, pa, pd, pct, div_rank}]（地区の順、地区の中は順位の順）。
    同率の並べ方は公式の決め方の1〜2号と4号（当該クラブ間の勝率・得失点差、全試合の得失点差）まで。"""
    div = division_of(league)
    names: dict[str, str] = {}
    t: dict[str, dict] = {}
    for b in sorted(bgames, key=lambda b: b.get("date") or ""):
        for side in ("home", "away"):
            k = norm(b[side])
            names[k] = b[side]
    for k in div:
        t[k] = {"name": names.get(k, k), "key": k, "div": div[k], "w": 0, "l": 0, "pf": 0, "pa": 0}
    games = []
    for b in played(bgames, before):
        h, a = norm(b["home"]), norm(b["away"])
        if h not in t or a not in t:
            continue
        hs, as_ = b["home_score"], b["away_score"]
        games.append((h, a, hs - as_))
        for k, pf, pa in ((h, hs, as_), (a, as_, hs)):
            t[k]["pf"] += pf
            t[k]["pa"] += pa
            t[k]["w" if pf > pa else "l"] += 1
    keys = list(t)
    ix = {k: i for i, k in enumerate(keys)}
    n = len(keys)
    hw = [[0] * n for _ in range(n)]
    hd = [[0] * n for _ in range(n)]
    for h, a, m in games:
        i, j = ix[h], ix[a]
        hw[i if m > 0 else j][j if m > 0 else i] += 1
        hd[i][j] += m
        hd[j][i] -= m
    wins = [t[k]["w"] for k in keys]
    gp = [t[k]["w"] + t[k]["l"] for k in keys]
    pd = [t[k]["pf"] - t[k]["pa"] for k in keys]
    rows = []
    for d in DIVISIONS[league]:
        members = [ix[k] for k in keys if t[k]["div"] == d]
        order = rank(members, wins, gp, hw, hd, pd, None)
        for r, i in enumerate(order):
            row = t[keys[i]]
            row["pd"] = pd[i]
            row["pct"] = wins[i] / gp[i] if gp[i] else 0.0
            row["div_rank"] = r + 1
            rows.append(row)
    return rows


def rank(group: list[int], wins: list[int], gp: list[int], hw, hd, pd, rng) -> list[int]:
    """公式の順位の決め方（リーグ戦試合実施要項 第9条第3項）で group を上から並べる。
    1 勝率 → 同率なら 当該クラブ間の勝率 → 当該クラブ間の得失点差 → 全試合の得失点差 → 抽選。
    3チーム以上が並び、一部だけ優劣がついたら、残りのチームの間で1号からやり直す。rng が None なら抽選の代わりに元の並び。"""
    pct = {i: (wins[i] / gp[i] if gp[i] else 0.0) for i in group}
    out = []
    for grp in _split(group, lambda i: pct[i]):
        out += _tie(grp, hw, hd, pd, rng) if len(grp) > 1 else grp
    return out


def _split(group: list[int], key) -> list[list[int]]:
    vals: dict[float, list[int]] = {}
    for i in group:
        vals.setdefault(round(key(i), 9), []).append(i)
    return [vals[v] for v in sorted(vals, reverse=True)]


def _tie(group: list[int], hw, hd, pd, rng) -> list[int]:
    def h2h_pct(i):
        w = sum(hw[i][j] for j in group if j != i)
        g = w + sum(hw[j][i] for j in group if j != i)
        return w / g if g else 0.5

    def h2h_diff(i):
        return sum(hd[i][j] for j in group if j != i)

    for key in (h2h_pct, h2h_diff, lambda i: pd[i]):
        parts = _split(group, key)
        if len(parts) > 1:
            out = []
            for p in parts:
                out += _tie(p, hw, hd, pd, rng) if len(p) > 1 else p
            return out
    g = list(group)
    if rng is not None:
        rng.shuffle(g)
    return g


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def simulate(league: str, bgames: list[dict], fixtures: list[dict], before: str, sims: int = SIMS,
             sd: float | None = None) -> dict | None:
    """残りの試合とプレーオフをくり返す。sd は強さの揺れ（点。None なら STRENGTH_SD）。
    {"sims", "left", "teams": {key: {"name", "div", "divpos": [地区の順位ごとの回数], "div_win", "div_top", "po", "seed1", "final", "champ",
     "wins": 最終の勝数の平均}}}。終わった試合が少ないとき・残りの日程が無いときは None。"""
    rule = RULES[league]
    sd = STRENGTH_SD if sd is None else sd
    div = division_of(league)
    done = played(bgames, before)
    left = remaining(league, bgames, fixtures, before)
    if len(done) < MIN_DONE or not left:
        return None
    r = form.ratings(bgames, before)
    if r is None:
        return None
    sigma = form.sigma_guide(bgames, before)
    table = standings(league, bgames, before)
    keys = [row["key"] for row in table]
    names = {row["key"]: row["name"] for row in table}
    ix = {k: i for i, k in enumerate(keys)}
    n = len(keys)
    ngames = {k: 0 for k in keys}
    for b in done:
        for side in ("home", "away"):
            if norm(b[side]) in ngames:
                ngames[norm(b[side])] += 1
    baseline = form.league_baseline(bgames, before)["hca"]

    def mu_of(h: str, a: str) -> float:
        if ngames.get(h, 0) < 3 or ngames.get(a, 0) < 3 or h not in r["teams"] or a not in r["teams"]:
            return baseline
        return r["hca"] + r["teams"][h] - r["teams"][a]

    games = []
    for x in left:
        h, a = norm(x["home"]), norm(x["away"])
        if h in ix and a in ix:
            games.append((ix[h], ix[a], mu_of(h, a)))
    base_w = [0] * n
    base_gp = [0] * n
    base_pd = [0] * n
    base_hw = [[0] * n for _ in range(n)]
    base_hd = [[0] * n for _ in range(n)]
    for b in done:
        h, a = norm(b["home"]), norm(b["away"])
        if h not in ix or a not in ix:
            continue
        i, j, m = ix[h], ix[a], b["home_score"] - b["away_score"]
        base_gp[i] += 1
        base_gp[j] += 1
        base_pd[i] += m
        base_pd[j] -= m
        if m > 0:
            base_w[i] += 1
            base_hw[i][j] += 1
        else:
            base_w[j] += 1
            base_hw[j][i] += 1
        base_hd[i][j] += m
        base_hd[j][i] -= m
    divs = [[ix[k] for k in keys if div[k] == d] for d in DIVISIONS[league]]
    # プレーオフ：i のホームで j と当たるときの点差の見込み（勝つ確率は、その回の強さの揺れを足してから出す）
    pmu = [[mu_of(keys[i], keys[j]) if i != j else 0.0 for j in range(n)] for i in range(n)]

    rng = random.Random(int(before) * 7 + (1 if league == "B.ONE" else 0))
    st = {k: {"divpos": [0] * max(len(d) for d in divs), "div_win": 0, "div_top": 0, "po": 0, "seed1": 0, "final": 0, "champ": 0,
              "wins": 0} for k in keys}
    gauss, rnd = rng.gauss, rng.random
    zero = [0.0] * n
    for _ in range(sims):
        w = base_w[:]
        gp = base_gp[:]
        pd = base_pd[:]
        hw = [row[:] for row in base_hw]
        hd = [row[:] for row in base_hd]
        off = [gauss(0.0, sd) for _ in range(n)] if sd else zero      # この回の、チームごとの強さの揺れ
        for i, j, mu in games:
            m = round(gauss(mu + off[i] - off[j], sigma))
            if m == 0:
                m = 1 if rnd() < 0.5 else -1
            gp[i] += 1
            gp[j] += 1
            pd[i] += m
            pd[j] -= m
            hd[i][j] += m
            hd[j][i] -= m
            if m > 0:
                w[i] += 1
                hw[i][j] += 1
            else:
                w[j] += 1
                hw[j][i] += 1
        tops, rest, firsts = [], [], []
        for members in divs:
            order = rank(members, w, gp, hw, hd, pd, rng)
            for p, i in enumerate(order):
                st[keys[i]]["divpos"][p] += 1
            firsts.append(order[0])
            tops.append(order[:rule["div_top"]])
            rest += order[rule["div_top"]:]
        seeds = []
        for p in range(rule["div_top"]):                 # 地区1位どうし → 地区2位どうし → …（それぞれ成績の順）
            seeds += rank([t[p] for t in tops], w, gp, hw, hd, pd, rng)
        seeds += rank(rest, w, gp, hw, hd, pd, rng)[:rule["wc"]]
        for i in firsts:
            st[keys[i]]["div_win"] += 1
        for t in tops:
            for i in t:
                st[keys[i]]["div_top"] += 1
        for i in seeds:
            st[keys[i]]["po"] += 1
        st[keys[seeds[0]]]["seed1"] += 1
        for i in range(n):
            st[keys[i]]["wins"] += w[i]
        alive = _bracket(len(seeds))
        alive = [seeds[s] for s in alive]
        for rd, (need, homes) in enumerate(rule["rounds"]):
            nxt = []
            for a in range(0, len(alive), 2):
                x, y = alive[a], alive[a + 1]
                hi, lo = (x, y) if seeds.index(x) < seeds.index(y) else (y, x)
                d = off[hi] - off[lo]
                nxt.append(_series(hi, lo, need, homes, _phi((pmu[hi][lo] + d) / sigma), _phi((pmu[lo][hi] - d) / sigma), rnd))
            if len(nxt) == 1:
                st[keys[alive[0]]]["final"] += 1
                st[keys[alive[1]]]["final"] += 1
                st[keys[nxt[0]]]["champ"] += 1
            alive = nxt
    out = {}
    for k in keys:
        s = st[k]
        s["wins"] /= sims
        s["name"] = names[k]
        s["div"] = div[k]
        out[k] = s
    return {"sims": sims, "left": len(games), "sigma": sigma, "sd": sd, "teams": out}


def _bracket(n: int) -> list[int]:
    """出場順位（0始まり）を、勝ち上がりの順に並べた初戦の組み合わせ（1位対最下位、…の普通の形）。"""
    order = [0]
    size = 1
    while size < n:
        size *= 2
        order = [x for s in order for x in (s, size - 1 - s)]
    return order


def _series(hi: int, lo: int, need: int, homes: tuple, p_hi_home: float, p_lo_home: float, rnd) -> int:
    """hi（出場順位が上）と lo の勝ち抜け（need 勝で勝ち）。homes は試合ごとに hi のホームかどうか。
    p_hi_home は hi のホームで hi が勝つ確率、p_lo_home は lo のホームで lo が勝つ確率。"""
    a = b = 0
    for home_hi in homes:
        p = p_hi_home if home_hi else 1.0 - p_lo_home
        if rnd() < p:
            a += 1
        else:
            b += 1
        if a == need:
            return hi
        if b == need:
            return lo
    return hi if a > b else lo


def sim_for(data: dict, league: str) -> dict | None:
    cache = data.setdefault("_bseason_sim", {})
    if league not in cache:
        cache[league] = simulate(league, data["bgames"].get(league, []), data.get("bschedule", []), _before(data))
    return cache[league]


def _pct(c: int, sims: int) -> str:
    if c == 0:
        return "—"
    p = c / sims * 100
    if p < 1:
        return "1%未満"
    if p > 99:                       # 1万回すべてでも「100%」とは書かない（起きると決まったわけではない）
        return "99%超"
    return f"{p:.0f}%"


def team_summary(data: dict, league: str, name: str) -> dict | None:
    """チームのページに出す、地区の今の順位とシーズンの見通し。{"rank", "div", "w", "l", "text"}。無ければ None。"""
    if league not in RULES:
        return None
    table = standings(league, data["bgames"].get(league, []), _before(data))
    row = next((x for x in table if x["key"] == norm(name)), None)
    if not row or not (row["w"] + row["l"]):
        return None
    sim = sim_for(data, league)
    text = ""
    if sim and row["key"] in sim["teams"]:
        s, t = sim["sims"], sim["teams"][row["key"]]
        tx = lambda c: _pct(c, s) if c else "0回"   # noqa: E731  文の中では「—」を使わない
        text = (f'残りの試合を{s:,}回くり返すと、{row["div"]}の1位は{tx(t["div_win"])}、プレーオフ出場は{tx(t["po"])}、'
                f'プレーオフ優勝は{tx(t["champ"])}。最終の成績は平均{t["wins"]:.1f}勝。')
    return {"rank": row["div_rank"], "div": row["div"], "w": row["w"], "l": row["l"], "text": text}


def _team_link(name: str, league: str, team_path) -> str:
    p = team_path(league, name) if team_path else None
    return f'<a href="{p}">{esc(name)}</a>' if p else esc(name)


def _likely(pos: list[int]) -> int:
    return max(range(len(pos)), key=lambda i: pos[i]) + 1


def league_section(league: str, data: dict, team_path=None) -> dict | None:
    bg = data["bgames"].get(league, [])
    before = _before(data)
    table = standings(league, bg, before)
    if not table or not any(r["w"] + r["l"] for r in table):
        return None
    rule = RULES[league]
    sim = sim_for(data, league)
    asof = form.last_final_date(bg, before)
    secs = []
    for d in DIVISIONS[league]:
        rows = [r for r in table if r["div"] == d]
        lead_w, lead_l = rows[0]["w"], rows[0]["l"]
        trs = []
        for r in rows:
            gb = max(0.0, ((lead_w - r["w"]) + (r["l"] - lead_l)) / 2)       # 公式の順位表と同じく、マイナスは0
            cells = (f'<td class="num">{r["div_rank"]}</td><td>{_team_link(r["name"], league, team_path)}</td>'
                     f'<td class="num">{r["w"]}</td><td class="num">{r["l"]}</td><td class="num">{r["pct"]:.3f}</td>'
                     f'<td class="num">{"—" if r["div_rank"] == 1 else f"{gb:g}"}</td><td class="num">{r["pd"]:+d}</td>')
            if sim:
                s, t = sim["sims"], sim["teams"][r["key"]]
                cells += (f'<td class="num">{t["wins"]:.1f}</td><td class="num">{_pct(t["div_win"], s)}</td>'
                          f'<td class="num">{_pct(t["div_top"], s)}</td><td class="num">{_pct(t["po"], s)}</td>'
                          f'<td class="num">{_pct(t["champ"], s)}</td><td class="num">{_likely(t["divpos"])}位</td>')
            trs.append(f"<tr>{cells}</tr>")
        head = ('<th class="num">順位</th><th>チーム</th><th class="num">勝</th><th class="num">敗</th><th class="num">勝率</th>'
                '<th class="num">ゲーム差</th><th class="num">得失点差</th>')
        if sim:
            head += (f'<th class="num">最終の勝数（平均）</th><th class="num">地区1位</th><th class="num">地区{rule["div_top"]}位以内</th>'
                     '<th class="num">プレーオフ出場</th><th class="num">プレーオフ優勝</th><th class="num">いちばん多い地区順位</th>')
        secs.append(f'<h3 class="sub">{esc(d)}</h3><div class="scroll"><table class="tbl season"><thead><tr>{head}</tr></thead>'
                    f'<tbody>{"".join(trs)}</tbody></table></div>')
    lead = ""
    if sim:
        s = sim["sims"]
        top = max(sim["teams"].values(), key=lambda t: (t["champ"], t["po"], t["wins"]))
        lead = (f'{league}は残り{sim["left"]}試合。プレーオフ優勝にいちばん近いのは{top["name"]}で、{s:,}回くり返したうち'
                f'{_pct(top["champ"], s)}で優勝した（プレーオフ出場は{_pct(top["po"], s)}）。')
        note = (f'<p class="note">プレーオフに出るのは、各地区の{rule["div_top"]}位以内と、それ以外のチームから成績の上位{rule["wc"]}チーム'
                f'（ワイルドカード）の計{len(DIVISIONS[league]) * rule["div_top"] + rule["wc"]}チーム。'
                '「—」は、くり返しの中で一度も起きなかったこと（起きないと決まったわけではない）。</p>')
    else:
        note = "<p>残りの試合の日程を取り込めていないか、終わった試合がまだ少ないので、確率は日程がそろってから出す。</p>"
    when = sitekit.fmt_md(asof) if asof else ""
    html_ = (f'<p>{esc(lead)}</p>' if lead else "") + "".join(secs) + note + \
        (f'<p class="note">今の成績は、Bリーグ公式の試合結果から数えた（{esc(when)}の試合まで）。同率の並べ方は、公式の決め方のうち、'
         '当該クラブ間の勝率・得失点差と全試合の得失点差まで（平均得点は使っていない）。正式な順位はBリーグ公式サイトで確かめてほしい。</p>')
    return {"table": table, "sim": sim, "lead": lead, "html": html_}


def _how(league: str) -> str:
    rule = RULES[league]
    if league == "B.PREMIER":
        fmt = ("準々決勝・準決勝は2勝で勝ち抜け（全試合を出場順位が上のチームのホームで）、決勝は3勝で優勝"
               "（1・2・5戦目が上のチームのホーム、3・4戦目が下のチームのホーム）")
        pairs = "1位対8位・4位対5位・2位対7位・3位対6位"
    else:
        fmt = "ラウンドオブ16から決勝まで、どの回も2勝で勝ち抜け（全試合を出場順位が上のチームのホームで）"
        pairs = "1位対16位・8位対9位のように、上と下を組む形"
    src = "".join(f'<li>{sitekit.out_link(u, t, "bleague", "season")}</li>' for t, u in SOURCES)
    return ('<section class="sec"><h2>この確率の出し方</h2><ul>'
            '<li>残りの試合は、Bリーグ公式の日程のうち、まだ結果の出ていない試合。週2回、公式の日程を取り直す。'
            '延期などで公式の日程に出ていない試合は入っていないので、最終の勝数が少なめに出るチームがある。</li>'
            '<li>1試合ごとの点差の見込みは、試合の予報と同じ「データからの目安」（今季の全試合の点差から決めた強さの指標の差に、ホームの有利さを足した数）。'
            'ばらつきも試合の予報と同じ値で点差を抽選し、残りの全試合を1シーズン分くり返す（0点差は延長として半々に分けた）。</li>'
            f'<li>くり返しの1回ごとに、チームの強さを少しずつ上下に揺らしている（目安は{STRENGTH_SD:g}点。残りの期間に調子が変わる分と、'
            '強さの指標そのものの誤差）。揺らした強さは、その回のプレーオフにも使う。揺らす幅は、今季の10〜12月の時点から出した勝数の見込みが、'
            'その後の結果と合うように決めた（揺らさないと、80%の幅に実際は70%しか入らなかった。揺らすと80%）。'
            '2026年12月の末から入れたので、それより前と比べると、上位の確率は低め、下位の確率は高めに出る。</li>'
            '<li>順位は勝率、同率なら当該クラブ間の勝率、当該クラブ間の得失点差、全試合の得失点差の順で決め、それでも並んだら抽選した'
            '（公式の決め方にある平均得点は、得点をくり返していないので使っていない）。</li>'
            f'<li>プレーオフは、各地区の{rule["div_top"]}位以内とワイルドカード{rule["wc"]}チーム。{fmt}。'
            f'組み合わせは公式の図を読み取れなかったので、出場順位の{pairs}と仮定した。</li>'
            '<li>2026-27季から、成績による昇格・降格は無い（どのリーグに入るかは、入場者数や売上などの審査で決まる）。</li>'
            '<li>けが人・移籍・ヘッドコーチの交代は、1つずつは入れていない（上の強さの揺れに、まとめて含めている）。</li>'
            '<li>くじ（WINNER）の対象は1試合ごとの結果で、この順位予報は、くじの予想ではない。19歳未満の方はスポーツくじを購入できない。</li></ul>'
            f'<h3 class="sub">決まりの出どころ（Bリーグ公式）</h3><ul>{src}</ul>'
            '<p class="more"><a href="/about/">予報の方法</a><a href="/review/">シーズンの振り返り</a><a href="/data/">点差とスコアの出方</a></p></section>')


def league_page(league: str, data: dict, team_path=None) -> dict | None:
    sec = league_section(league, data, team_path)
    if not sec:
        return None
    path = path_of(league)
    others = "".join(f'<a href="{path_of(lg)}">{esc(lg)}の順位予報</a>' for lg in RULES if lg != league)
    strength = f'/league/{RULES[league]["slug"]}/'
    body = (f'<h1>{esc(league)} {SEASON} 順位予報：地区優勝・プレーオフの確率</h1>'
            f'<p class="lead">{esc(league)}の地区ごとの今の順位表と、残りの試合を{SIMS:,}回くり返して出した、地区1位・プレーオフ出場・'
            f'プレーオフ優勝の確率。{esc(sec["lead"])}毎日、新しい結果を入れて計算し直す。</p>'
            f'<section class="sec"><h2>地区の順位表と見通し</h2>{sec["html"]}</section>{_how(league)}'
            f'{sitekit.share_html(path, f"{league} {SEASON} 順位予報（地区優勝・プレーオフの確率）", "season")}'
            f'<p class="more"><a href="{strength}">{esc(league)}の強さランキング</a>{others}<a href="/season/">順位予報の一覧</a></p>')
    return {"path": path, "title": f"{league} {SEASON} 順位予想：地区優勝・プレーオフ進出の確率（毎日更新）｜{config.SITE_NAME}",
            "desc": f"{league} {SEASON}シーズンの順位予想。地区ごとの順位表と、残りの試合を{SIMS:,}回くり返して出した地区1位・プレーオフ出場・"
                    f"プレーオフ優勝の確率。{sec['lead']}",
            "body": body, "crumbs": [("順位予報", "/season/"), (league, path)], "banner": "", "ld": [], "og": _og(league, sec)}


def _og(league: str, sec: dict) -> dict:
    """共有画像に描くもの：プレーオフ優勝の確率の高い5チーム（build.page_og に渡す）。"""
    kw = {"head": f"{league} {SEASON} 順位予報"}
    sim = sec.get("sim")
    if sim:
        names = {r["key"]: r["name"] for r in sec["table"]}
        top = sorted(sim["teams"].items(), key=lambda kv: (-kv[1]["champ"], kv[0]))[:5]
        kw.update(sub=f"残りの試合を{sim['sims']:,}回くり返した確率（毎日更新）", bars_head="プレーオフ優勝の確率",
                  bars=[(names.get(k, k), t["champ"] / sim["sims"] * 100) for k, t in top])
    return kw


def pages(data: dict, team_path=None) -> list[dict]:
    return [p for lg in RULES if (p := league_page(lg, data, team_path))]


def leads(data: dict) -> dict[str, str]:
    """一覧のページに出す、リーグごとの一文（くり返しができたリーグだけ）。"""
    out = {}
    for lg in RULES:
        sec = league_section(lg, data)
        if sec and sec["lead"]:
            out[lg] = sec["lead"]
    return out
