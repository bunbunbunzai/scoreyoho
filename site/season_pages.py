"""シーズンの順位予報（/season/）：Jリーグ（J1〜J3）の今の順位表と、残りの試合を何千回もくり返して出した「最終順位の確率」。

オフシーズン（中断中・シーズンの合間）にも読まれる、試合の予報とは別の入口のページ。
- 今の順位表は、くじ公式のくじ結果（90分のスコア。data/soccer/hist.json）のリーグ戦から数える（くじの対象にならなかった試合は入らない）。
- 残りの試合は、ホームとアウェイで1回ずつ当たる総当たり（20チームなら380試合）から、結果の出た対戦を除いたもの。日程（いつ当たるか）は使わない。
- 1試合ごとの得点の見込みは、試合の予報と同じ「データからの目安」（sform.guide）。くり返しの1回ごとに、チームの強さを少し揺らす（STRENGTH_SD。揺らさないと、80%の幅に実際は76%しか入らず、言い切りすぎになる）。
- くり返しは乱数で行うが、種を日付から決めるので、同じ日のデータなら何度作っても同じ数字になる。

ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import bisect
import html
import math
import random
from datetime import timedelta

import config
import sform
import sitekit

SEASON = "2026/27"                       # いまのシーズン（Jリーグは秋春制。2026年8月開幕、2027年6月6日に最終節）
LEAGUES = {"J1リーグ": "j1", "J2リーグ": "j2", "J3リーグ": "j3"}
SIMS = 10000                             # くり返す回数
MAX_GOALS = 10
MIN_DONE = 30                            # リーグの終わった試合がこれより少ないうちは、くり返しをしない（目安が当てにならない）
# 順位の帯（Jリーグ規約 第19条〜第20条の2。2026-12-24 に Jリーグ規約・規程集 2026 で確かめた）。
# (見出し, 上の順位, 下の順位)。下の順位が負の数なら下から数える（-3 は下から3チーム）。
# J1：下位3チームがJ2へ降格。J2：上位2チームが自動昇格、3〜6位がJ1昇格プレーオフ、下位3チームがJ3へ降格。
# J3：上位2チームが自動昇格、3〜6位がJ2昇格プレーオフ。最下位はJFLとの入れ替え（JFLの上位に入会を認められたクラブがいるときだけ）。
# どれもクラブライセンスによる例外がある（ライセンスの無いクラブは昇格できず、その分の降格が減ることがある）。
ZONES = {
    "J1リーグ": [("優勝", 1, 1), ("3位以内", 1, 3), ("6位以内", 1, 6), ("降格圏（下位3）", -3, -1)],
    "J2リーグ": [("優勝", 1, 1), ("自動昇格（2位以内）", 1, 2), ("昇格PO圏（3〜6位）", 3, 6), ("降格圏（下位3）", -3, -1)],
    "J3リーグ": [("優勝", 1, 1), ("自動昇格（2位以内）", 1, 2), ("昇格PO圏（3〜6位）", 3, 6), ("最下位", -1, -1)],
}
RULE_NOTE = {
    "J1リーグ": "J1は下位3チームがJ2へ降格する。",
    "J2リーグ": "J2は上位2チームがJ1へ自動昇格し、3〜6位がJ1昇格プレーオフに出る（勝ったチームが昇格）。下位3チームはJ3へ降格する。",
    "J3リーグ": "J3は上位2チームがJ2へ自動昇格し、3〜6位がJ2昇格プレーオフに出る。最下位は、JFLの上位に入会を認められたクラブがいるときだけ、入れ替えの対象になる。",
}
WORDS = {"J1リーグ": "優勝・上位・降格", "J2リーグ": "優勝・昇格・降格", "J3リーグ": "優勝・昇格・下位"}
JLEAGUE_RULES_URL = "https://aboutj.jleague.jp/corporate/assets/pdf/regulation/archives/jleague_Terms_and_regulations_2026.pdf"
JS_VER = "1"


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def path_of(league: str) -> str | None:
    slug = LEAGUES.get(league)
    return f"/season/{slug}/" if slug else None


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def _done(shist: dict, league: str, before: str) -> list[dict]:
    return sform.finals(shist, before, league)


def standings(shist: dict, league: str, before: str) -> list[dict]:
    """今の順位表（勝点・得失点差・総得点の順）。[{rank, name, p, w, d, l, gf, ga, gd, pts}]"""
    t: dict[str, dict] = {}
    for g in shist.values():                              # 結果の無い試合のチームも、表に入れる（0試合）
        if g.get("league") == league and g["date"] < before:
            for side in ("home", "away"):
                t.setdefault(g[side], {"name": g[side], "p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0})
    for g in _done(shist, league, before):
        hs, as_ = g["home_score"], g["away_score"]
        for team, gf, ga in ((g["home"], hs, as_), (g["away"], as_, hs)):
            r = t[team]
            r["p"] += 1
            r["gf"] += gf
            r["ga"] += ga
            r["w" if gf > ga else "d" if gf == ga else "l"] += 1
    rows = []
    for r in t.values():
        r["gd"] = r["gf"] - r["ga"]
        r["pts"] = r["w"] * 3 + r["d"]
        rows.append(r)
    rows.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["name"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return rows


def remaining(shist: dict, league: str, before: str) -> list[tuple[str, str]]:
    """残りの対戦（ホーム, アウェイ）。総当たり（ホームとアウェイで1回ずつ）から、結果の出た対戦を除いたもの。"""
    names = sorted(r["name"] for r in standings(shist, league, before))
    played = {(g["home"], g["away"]) for g in _done(shist, league, before)}
    return [(h, a) for h in names for a in names if h != a and (h, a) not in played]


def _pois(lam: float) -> list[float]:
    p = [math.exp(-lam) * lam ** k / math.factorial(k) for k in range(MAX_GOALS + 1)]
    s = sum(p)
    return [x / s for x in p]


def _table(lh: float, la: float) -> tuple[list[float], list[tuple[int, int]]]:
    """スコアの組み合わせの累積確率（くり返しで1回の乱数から1試合のスコアを引くため）。"""
    ph, pa = _pois(lh), _pois(la)
    cum, outs, c = [], [], 0.0
    for i, x in enumerate(ph):
        for j, y in enumerate(pa):
            if x * y < 1e-7:
                continue
            c += x * y
            cum.append(c)
            outs.append((i, j))
    cum[-1] = 1.0 + 1e-9
    return cum, outs


STRENGTH_SD = 0.22                       # 強さの揺れ（対数。今季の10〜12月で、80%の幅に80%が入る値）


def _draw(rng, lam: float) -> int:
    """ポアソン分布から1つ引く（得点の見込みが小さいので、掛け算の方法で足りる）。"""
    limit, k, p = math.exp(-lam), 0, rng.random()
    while p > limit and k < MAX_GOALS:
        k += 1
        p *= rng.random()
    return k


def simulate(shist: dict, league: str, before: str, sims: int = SIMS) -> dict | None:
    """残りの試合をくり返して、チームごとの最終順位の分布を出す。
    {"n": チーム数, "left": 残りの試合数, "sims": 回数, "teams": {チーム: {"pos": [順位ごとの回数], "pts": 勝点の平均}}}。
    終わった試合が少ないとき・残りが無いときは None。"""
    table = standings(shist, league, before)
    done = _done(shist, league, before)
    left = remaining(shist, league, before)
    if len(done) < MIN_DONE or not left or len(table) < 4:
        return None
    names = [r["name"] for r in table]
    ix = {n: i for i, n in enumerate(names)}
    base = [(r["pts"], r["gd"], r["gf"]) for r in table]
    games = []
    for h, a in left:
        gd = sform.guide(shist, {"date": before, "home": h, "away": a})
        cum, outs = _table(gd["lh0"], gd["la0"])
        games.append((ix[h], ix[a], cum, outs))
    n = len(names)
    pos = [[0] * n for _ in range(n)]
    pts_sum = [0] * n
    rng = random.Random(int(before))
    lams = [(ix[h], ix[a], *(lambda g: (g["lh0"], g["la0"]))(sform.guide(shist, {"date": before, "home": h, "away": a}))) for h, a in left]
    exp = math.exp
    for _ in range(sims):
        pts = [b[0] for b in base]
        gdv = [b[1] for b in base]
        gfv = [b[2] for b in base]
        f = [exp(rng.gauss(0.0, STRENGTH_SD) / 2) for _ in range(n)]   # この回の、チームごとの強さの揺れ
        for hi, ai, lh, la in lams:
            k = f[hi] / f[ai]
            hs = _draw(rng, lh * k)
            as_ = _draw(rng, la / k)
            gfv[hi] += hs
            gfv[ai] += as_
            gdv[hi] += hs - as_
            gdv[ai] += as_ - hs
            if hs > as_:
                pts[hi] += 3
            elif hs < as_:
                pts[ai] += 3
            else:
                pts[hi] += 1
                pts[ai] += 1
        order = sorted(range(n), key=lambda i: (-pts[i], -gdv[i], -gfv[i], rng.random()))
        for rank, i in enumerate(order):
            pos[i][rank] += 1
            pts_sum[i] += pts[i]
    return {"n": n, "left": len(left), "sims": sims,
            "teams": {names[i]: {"pos": pos[i], "pts": pts_sum[i] / sims} for i in range(n)}}


def sim_for(data: dict, league: str) -> dict | None:
    """その日のデータでのくり返しの結果（1回のビルドで1リーグ1回だけ計算する）。"""
    cache = data.setdefault("_season_sim", {})
    if league not in cache:
        cache[league] = simulate(data["shist"], league, _before(data))
    return cache[league]


def team_summary(data: dict, league: str, name: str) -> dict | None:
    """チームのページに出す、今の順位と最終順位の確率。{"rank", "n", "pts", "text"}。無ければ None。"""
    if league not in LEAGUES:
        return None
    table = standings(data["shist"], league, _before(data))
    row = next((r for r in table if r["name"] == name), None)
    if not row or not row["p"]:
        return None
    sim = sim_for(data, league)
    text = ""
    if sim and name in sim["teams"]:
        s, t = sim["sims"], sim["teams"][name]
        parts = "、".join(f'{label}は{_pct(zone(sim, name, lo, hi), s)}' for label, lo, hi in zones(league))
        text = f'残りの試合を{s:,}回くり返すと、{parts}。最終の勝点は平均{t["pts"]:.1f}。'
    return {"rank": row["rank"], "n": len(table), "pts": row["pts"], "text": text}


def _pct(c: int, sims: int) -> str:
    if c == 0:
        return "—"
    p = c / sims * 100
    if p < 1:
        return "1%未満"
    if p > 99:                       # 1万回すべてでも「100%」とは書かない（起きると決まったわけではない）
        return "99%超"
    return f"{p:.0f}%"


def ranked(sim: dict) -> list[tuple[str, dict]]:
    """AIの予報の順位（最終の勝点の平均が高い順。同じなら優勝の回数）。"""
    return sorted(sim["teams"].items(), key=lambda kv: (-kv[1]["pts"], -kv[1]["pos"][0], kv[0]))


def zone(sim: dict, team: str, lo: int, hi: int) -> int:
    """順位が lo〜hi 位（1始まり）になった回数。負の数は下から数える（-3〜-1 は下位3チーム）。"""
    n = sim["n"]
    lo, hi = (n + 1 + lo if lo < 0 else lo), (n + 1 + hi if hi < 0 else hi)
    return sum(sim["teams"][team]["pos"][lo - 1:hi])


def zones(league: str) -> list[tuple[str, int, int]]:
    return ZONES.get(league, ZONES["J1リーグ"])


def _likely(pos: list[int]) -> int:
    return max(range(len(pos)), key=lambda i: pos[i]) + 1


def _team_link(name: str, team_path) -> str:
    p = team_path(name) if team_path else None
    return f'<a href="{p}">{esc(name)}</a>' if p else esc(name)


def league_section(league: str, data: dict, team_path=None) -> dict | None:
    """1リーグ分の表と文。{"table", "sim", "html", "lead"}。試合の記録が無ければ None。"""
    before = _before(data)
    table = standings(data["shist"], league, before)
    if not table or not any(r["p"] for r in table):
        return None
    sim = sim_for(data, league)
    trs = "".join(f'<tr><td class="num">{r["rank"]}</td><td>{_team_link(r["name"], team_path)}</td><td class="num">{r["p"]}</td>'
                  f'<td class="num">{r["w"]}</td><td class="num">{r["d"]}</td><td class="num">{r["l"]}</td>'
                  f'<td class="num">{r["gd"]:+d}</td><td class="num"><b>{r["pts"]}</b></td></tr>' for r in table)
    now_html = ('<div class="scroll"><table class="tbl standings"><thead><tr><th class="num">順位</th><th>チーム</th><th class="num">試合</th>'
                '<th class="num">勝</th><th class="num">分</th><th class="num">敗</th><th class="num">得失点差</th><th class="num">勝点</th></tr></thead>'
                f'<tbody>{trs}</tbody></table></div>')
    lead = ""
    sim_html = ""
    if sim:
        rk = ranked(sim)
        s = sim["sims"]
        cur = {r["name"]: r["rank"] for r in table}
        zs = zones(league)
        rows = "".join(
            f'<tr><td class="num">{i + 1}</td><td>{_team_link(name, team_path)}</td><td class="num">{cur.get(name, "—")}</td>'
            f'<td class="num">{t["pts"]:.1f}</td>'
            + "".join(f'<td class="num">{_pct(zone(sim, name, lo, hi), s)}</td>' for _, lo, hi in zs)
            + f'<td class="num">{_likely(t["pos"])}位</td></tr>' for i, (name, t) in enumerate(rk))
        zhead = "".join(f'<th class="num">{esc(label)}</th>' for label, _, _ in zs)
        top = rk[0]
        lead = (f'{league}は残り{sim["left"]}試合。いちばん優勝に近いのは{top[0]}で、{s:,}回くり返したうち{_pct(top[1]["pos"][0], s)}で優勝した'
                f'（今は{cur.get(top[0])}位・勝点{next(r["pts"] for r in table if r["name"] == top[0])}）。')
        sim_html = (f'<h3 class="sub">最終順位の確率（残り{sim["left"]}試合を{s:,}回くり返した）</h3><p>{esc(lead)}</p>'
                    '<div class="scroll"><table class="tbl season"><thead><tr><th class="num">予想</th><th>チーム</th><th class="num">今の順位</th>'
                    f'<th class="num">最終の勝点（平均）</th>{zhead}<th class="num">いちばん多い順位</th></tr></thead><tbody>{rows}</tbody></table></div>'
                    f'<p class="note">{esc(RULE_NOTE.get(league, ""))}昇格・降格には、クラブライセンスによる例外がある。'
                    '「—」は、くり返しの中で一度も起きなかったこと（起きないと決まったわけではない）。</p>')
    else:
        sim_html = "<p>終わった試合がまだ少ないので、最終順位の確率は、試合がたまってから出す。</p>"
    return {"table": table, "sim": sim, "lead": lead,
            "html": f'<h3 class="sub">今の順位表（{sitekit.fmt_md(max(g["date"] for g in _done(data["shist"], league, before)))}の試合まで）</h3>{now_html}{sim_html}'}


def _pick_html(league: str, sim: dict) -> str:
    """読者の順位予報（ブラウザに保存し、AIの予報と比べる。season.js が動かす）。"""
    import json
    names = [n for n, _ in ranked(sim)]
    d = json.dumps({"league": league, "slug": LEAGUES[league], "season": SEASON, "ai": names}, ensure_ascii=False).replace("</", "<\\/")
    return ('<section class="sec mypick" id="mypick"><h2>あなたの順位予想</h2>'
            '<p>AIの予報の順位を出発点に、「↑」「↓」でチームを動かして、あなたの最終順位の予想を作れる。予想はこのブラウザに保存され、'
            'AIの予報とどれだけ違うかと、今の順位表にどれだけ近いかが出る。シーズンが終わったら、このページで答え合わせができる。</p>'
            f'<script type="application/json" class="pick-data">{d}</script><div class="pick-root"></div>'
            '<noscript><p class="note">順位予報は JavaScript で動く。</p></noscript>'
            f'<script src="/season.js?v={JS_VER}" defer></script></section>')


HOW = ('<section class="sec"><h2>この確率の出し方</h2><ul>'
       '<li>今の順位表は、くじ公式のくじ結果に載った90分のスコアから数えている（くじの対象にならなかった試合・中止の試合は入らない）。'
       '公式の順位表とずれることがあるので、正式な順位はJリーグ公式サイトで確かめてほしい。</li>'
       '<li>残りの試合は、ホームとアウェイで1回ずつ当たる総当たりから、結果の出た対戦を除いたもの。</li>'
       '<li>1試合ごとの得点の見込みは、試合の予報と同じ「データからの目安」（両チームの今季の得点と失点から計算した数）。'
       'その見込みでスコアを抽選して、残りの全試合を1シーズン分くり返す。</li>'
       '<li>順位は勝点、得失点差、総得点の順に決めた（それでも並んだときは抽選）。</li>'
       '<li>けが人・移籍・監督の交代は入っていない。かわりに、くり返しの1回ごとに、チームの強さを少しずつ上下に揺らしている（残りの期間に調子が変わる分。揺らす幅は、今季の10〜12月の時点から出した予報が、その後の結果と合うように決めた）。</li>'
       '<li>昇格・降格の枠は、Jリーグ規約（第19条〜第20条の2）による。くわしくは'
       + sitekit.out_link(JLEAGUE_RULES_URL, "Jリーグ規約・規程集", "jleague", "season") + 'で確かめてほしい。</li>'
       '<li>くじ（WINNER）の対象は1試合ごとの結果で、この順位予報は、くじの予想ではない。19歳未満の方はスポーツくじを購入できない。</li></ul>'
       '<p class="more"><a href="/about/">予報の方法</a><a href="/review/">シーズンの振り返り</a><a href="/data/">点差とスコアの出方</a></p></section>')


def league_page(league: str, data: dict, team_path=None) -> dict | None:
    sec = league_section(league, data, team_path)
    if not sec:
        return None
    path = path_of(league)
    pick = _pick_html(league, sec["sim"]) if sec["sim"] else ""
    resume = sitekit.soccer_break(data["games"], data["now"])
    brk = (f'<p class="note">Jリーグは冬の中断中です。再開は{sitekit.fmt_md(resume)}から。</p>' if resume else "")
    others = "".join(f'<a href="{path_of(lg)}">{esc(lg)}の順位予報</a>' for lg in LEAGUES if lg != league)
    body = (f'<h1>{esc(league)} {SEASON} 順位予報：{WORDS.get(league, '優勝・上位・下位')}の確率</h1>'
            f'<p class="lead">{esc(league)}の今の順位表と、残りの試合を{SIMS:,}回くり返して出した最終順位（優勝・昇格・降格の圏内）の確率。'
            f'{esc(sec["lead"])}毎日、新しい結果を入れて計算し直す。</p>{brk}'
            f'<section class="sec"><h2>順位表と最終順位の確率</h2>{sec["html"]}</section>{pick}{HOW}'
            f'{sitekit.share_html(path, f"{league} {SEASON} 順位予報（{WORDS.get(league, '優勝・上位・下位')}の確率）", "season")}'
            f'<p class="more">{others}<a href="/season/">順位予報の一覧</a></p>')
    return {"path": path, "title": f"{league} {SEASON} 順位予想：{WORDS.get(league, '優勝・上位・下位')}の確率（毎日更新）｜{config.SITE_NAME}",
            "desc": f"{league} {SEASON}シーズンの順位予想。今の順位表と、残りの試合を{SIMS:,}回くり返して出した{'・'.join(z[0] for z in zones(league))}の確率。{sec['lead']}",
            "body": body, "crumbs": [("順位予報", "/season/"), (league, path)], "banner": "", "ld": [], "og": _og(league, sec["sim"])}


def _og(league: str, sim: dict | None) -> dict:
    """共有画像に描くもの：優勝の確率の高い5チーム（build.page_og に渡す）。"""
    kw = {"head": f"{league} {SEASON} 順位予報"}
    if sim:
        top = sorted(sim["teams"].items(), key=lambda kv: (-kv[1]["pos"][0], kv[0]))[:5]
        kw.update(sub=f"残り{sim['left']}試合を{sim['sims']:,}回くり返した確率（毎日更新）", bars_head="優勝の確率",
                  bars=[(name, t["pos"][0] / sim["sims"] * 100) for name, t in top])
    return kw


def index_page(data: dict, pages: list[dict], leads: dict[str, str], bleads: dict[str, str] | None = None) -> dict:
    items = "".join(f'<li><a href="{path_of(lg)}">{esc(lg)} {SEASON} 順位予報</a><span class="lr">{esc(leads.get(lg, ""))}</span></li>'
                    for lg in LEAGUES if any(p["path"] == path_of(lg) for p in pages))
    body = ('<h1>順位予報（シーズンの最終順位の確率）</h1>'
            '<p class="lead">試合の予報と同じ「データからの目安」で残りの試合を何千回もくり返し、最終順位の確率を出した。'
            '中断中やシーズンの合間にも、毎日の結果を入れて更新する。</p>'
            f'<section class="sec"><h2>Jリーグ</h2><ol class="daylist">{items or "<li>試合の記録がたまると、ここに出す。</li>"}</ol></section>'
            f'<section class="sec"><h2>Bリーグ</h2>{_b_html(bleads or {})}</section>'
            '<p class="more"><a href="/review/">シーズンの振り返り</a><a href="/teams/">チームの一覧</a><a href="/calendar/">くじのある時期</a></p>')
    title = "順位予想：Jリーグ（J1・J2・J3）とBリーグの優勝・昇格・プレーオフの確率" if bleads else f"順位予想：Jリーグ（J1・J2・J3）{SEASON}の優勝・上位・下位の確率"
    desc = ("Jリーグ（J1・J2・J3）とBリーグ（B.PREMIER・B.ONE）の順位予想。残りの試合をくり返して出した、優勝・昇格・降格・プレーオフ出場の確率を毎日更新。"
            if bleads else f"Jリーグ（J1・J2・J3）{SEASON}シーズンの順位予想。残りの試合をくり返して出した、優勝・上位・下位の確率を毎日更新。")
    return {"path": "/season/", "title": f"{title}｜{config.SITE_NAME}",
            "desc": desc,
            "body": body, "crumbs": [("順位予報", "/season/")], "banner": "", "ld": []}


def _b_html(bleads: dict[str, str]) -> str:
    """一覧のページのBリーグの欄。くり返しのできたリーグは順位予報へ、まだのときは強さランキングへ案内する。"""
    if not bleads:
        return ('<p>Bリーグは対戦の数がチームごとに違うので、残りの日程を取り込んでから順位予報を出す。'
                '今のところは<a href="/league/b-premier/">B.PREMIERの強さランキング</a>と<a href="/league/b-one/">B.ONEの強さランキング</a>で、'
                '予報の式が見ているチームの強さを毎日出している。</p>')
    slugs = {"B.PREMIER": "b-premier", "B.ONE": "b-one"}
    items = "".join(f'<li><a href="/season/{slugs[lg]}/">{esc(lg)} 2026-27 順位予報</a><span class="lr">{esc(t)}</span></li>'
                    for lg, t in bleads.items() if lg in slugs)
    return (f'<ol class="daylist">{items}</ol><p class="note">Bリーグは2026-27季から成績による昇格・降格が無いので、'
            '地区1位・プレーオフ出場・プレーオフ優勝の確率を出している。</p>')


def pages(data: dict, team_path=None, bleads: dict[str, str] | None = None) -> list[dict]:
    out, leads = [], {}
    for lg in LEAGUES:
        p = league_page(lg, data, team_path)
        if p:
            out.append(p)
            leads[lg] = p["desc"].split("確率。", 1)[-1]
    return [index_page(data, out, leads, bleads)] + out
