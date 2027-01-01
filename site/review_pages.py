"""シーズンの振り返り（/review/）：試合の少ない時期にも読まれる「答え合わせの白書」。

- Jリーグ：前半戦（中断まで）の数字。リーグごとの今の順位、ホームの勝ち・引き分けの割合、予報の式（データからの目安）を
  今季の全試合に当てはめたときの「番狂わせ」と「読みやすかったチーム・荒れたチーム」、このサイトが公開した予報の成績。
- Bリーグ：今季の途中経過（シーズンが終わったら同じページが白書になる）。点差の出方、強さの上位と下位、予報の式の当てはめで
  点差を読みやすかったチーム、このサイトが公開した予報の成績と、予報が大きく外れた試合。

もとは、どれも公式に発表された試合のスコアと、このサイトの予報・採点。オッズ・投票率・試合ごとの払戻金は載せない。
ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import html
from datetime import timedelta

import config
import entry_pages
import form
import league_pages
import score
import season_pages
import sitekit
import soccer
import sform
from teams import norm

J_PATH = "/review/j-league-2026-27-first-half/"
B_PATH = "/review/b-league-2026-27/"
MIN_TEAM = 8          # チームごとの読みやすさを出すのに要る試合の数


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def _md(d: str) -> str:
    return f"{int(d[4:6])}/{int(d[6:8])}"


def _pct(a: int, n: int) -> str:
    return f"{a / n * 100:.0f}%" if n else "—"


def _back(data: dict) -> tuple[list[dict], dict]:
    if "_soccer_back" not in data:
        data["_soccer_back"] = entry_pages.soccer_backtest(data["shist"], _before(data))
    return data["_soccer_back"]


def _wdl_no(no: int) -> str:
    """選択肢の番号から、ホームの勝ち・引き分け・アウェイの勝ち（"h"・"d"・"a"）。"""
    side = soccer.OUTCOMES[no - 1]["side"]
    return {"home": "h", "away": "a", "draw": "d"}[side]


def soccer_upsets(data: dict, league: str, k: int = 5) -> list[dict]:
    """予報の式の当てはめで、起きた結果（勝ち・引き分け・負け）の確率が低かった試合（低い順）。"""
    rows, preds = _back(data)
    out = []
    for r in rows:
        if r["league"] != league:
            continue
        g = data["shist"][r["gid"]]
        h, d, a = soccer.wdl(preds[r["gid"]]["probs"])
        res = _wdl_no(r["win_no"])
        p = {"h": h, "d": d, "a": a}[res]
        out.append({"g": g, "p": p, "res": res, "fav": max((h, "h"), (d, "d"), (a, "a"))})
    return sorted(out, key=lambda x: (x["p"], x["g"]["date"]))[:k]


def soccer_team_reads(data: dict, league: str) -> list[dict]:
    """チームごとに、予報の式でいちばん確率の高かった結果（勝ち・引き分け・負け）が実際に起きた割合。"""
    rows, preds = _back(data)
    t: dict[str, list[int]] = {}
    for r in rows:
        if r["league"] != league:
            continue
        g = data["shist"][r["gid"]]
        h, d, a = soccer.wdl(preds[r["gid"]]["probs"])
        best = max((h, "h"), (d, "d"), (a, "a"))[1]
        ok = int(best == _wdl_no(r["win_no"]))
        for side in ("home", "away"):
            t.setdefault(g[side], []).append(ok)
    return sorted(({"name": n, "n": len(v), "ok": sum(v)} for n, v in t.items() if len(v) >= MIN_TEAM),
                  key=lambda x: (-x["ok"] / x["n"], x["name"]))


def _ledger_rows(data: dict, sport: str, leagues: tuple[str, ...] | None = None) -> list[dict]:
    return [r for r in data["ledger"].values() if r["date"] >= config.STATS_FROM and score.stake_return(r) is not None
            and ("soccer" if sitekit.is_soccer(r) else "basket") == sport and (leagues is None or r["league"] in leagues)]


def record_table(rows: list[dict]) -> str:
    """このサイトが公開した予報の成績（リーグごと。答え合わせのページと同じ数え方）。"""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["league"], []).append(r)
    if not by:
        return "<p>このサイトが予報した試合は、まだ採点したものが無い。</p>"
    trs = ""
    for lg, rs in sorted(by.items(), key=lambda kv: entry_pages._league_key(kv[0])):
        s = score.summary(rs, score.DEFAULT, config.STATS_FROM)
        trs += (f'<tr><th>{esc(lg)}</th><td class="num">{s["games"]}</td><td class="num">{_pct(s["hits"], s["games"])}</td>'
                f'<td class="num">{_pct(s["hit_honmei"], s["games"])}</td><td class="num">{sitekit.roi_text(s["stake"], s["ret"])}</td></tr>')
    t = score.summary(rows, score.DEFAULT, config.STATS_FROM)
    trs += (f'<tr><th>合計</th><td class="num">{t["games"]}</td><td class="num">{_pct(t["hits"], t["games"])}</td>'
            f'<td class="num">{_pct(t["hit_honmei"], t["games"])}</td><td class="num">{sitekit.roi_text(t["stake"], t["ret"])}</td></tr>')
    return ('<div class="scroll"><table class="tbl stat"><thead><tr><th>リーグ</th><th class="num">試合</th><th class="num">◎〇▲のどれか</th>'
            f'<th class="num">◎</th><th class="num">回収率</th></tr></thead><tbody>{trs}</tbody></table></div>'
            f'<p class="note">{esc(sitekit.fmt_ymd(config.STATS_FROM))}から公開した予報。◎〇▲を各200円で買ったとして、外れた試合も全部数えた'
            '（<a href="/results/">予報の答え合わせ</a>と同じ数え方）。</p>')


# ---- Jリーグ ----

def _j_league_block(league: str, data: dict, team_path) -> str:
    before = _before(data)
    d = entry_pages.soccer_dist(data["shist"], league, before)
    if not d["n"]:
        return ""
    h, dr, a = entry_pages.shares(list(d["wdl"]))
    table = season_pages.standings(data["shist"], league, before)
    top3 = "、".join(f'{r["rank"]}位 {esc(r["name"])}（勝点{r["pts"]}）' for r in table[:3])
    last = table[-1]
    link = lambda n: f'<a href="{team_path(n)}">{esc(n)}</a>' if team_path and team_path(n) else esc(n)   # noqa: E731
    ups = soccer_upsets(data, league)
    word = {"h": "ホームの勝ち", "d": "引き分け", "a": "アウェイの勝ち"}
    up_html = "".join(
        f'<li>{_md(x["g"]["date"])} {link(x["g"]["home"])} {x["g"]["home_score"]}-{x["g"]["away_score"]} {link(x["g"]["away"])}'
        f'<span class="lr">{word[x["res"]]}の確率は{x["p"]}%だった</span></li>' for x in ups)
    reads = soccer_team_reads(data, league)
    read_html = ""
    if len(reads) >= 6:
        fmt = lambda xs: "、".join(f'{link(x["name"])}（{x["n"]}試合中{x["ok"]}試合）' for x in xs)   # noqa: E731
        read_html = (f'<p><b>読みやすかったチーム</b>：{fmt(reads[:3])}。<br><b>荒れたチーム</b>：{fmt(reads[-3:][::-1])}。</p>'
                     '<p class="note">予報の式でいちばん確率の高かった結果（勝ち・引き分け・負け）が、実際に起きた試合の数。</p>')
    sp = season_pages.path_of(league)
    return (f'<section class="sec"><h2>{esc(league)}</h2>'
            f'<p>前半戦は{d["n"]}試合。ホームの勝ち{h}%・引き分け{dr}%・アウェイの勝ち{a}%で、1試合の得点は平均{d["home_goals"] + d["away_goals"]:.2f}点。'
            f'上位は{top3}。最下位は{esc(last["name"])}（勝点{last["pts"]}）。</p>'
            + (f'<h3 class="sub">番狂わせ：予報の式が低く見ていた結果</h3><ol class="daylist">{up_html}</ol>' if up_html else "")
            + (f'<h3 class="sub">予報の式で読みやすかったチーム・荒れたチーム</h3>{read_html}' if read_html else "")
            + (f'<p class="more"><a href="{sp}">{esc(league)}の順位予報（後半戦）</a></p>' if sp else "") + "</section>")


def j_review(data: dict, team_path=None) -> dict | None:
    blocks = "".join(_j_league_block(lg, data, team_path) for lg in sform.LEAGUES)
    if not blocks:
        return None
    rows, preds = _back(data)
    s = entry_pages.accuracy_stats(rows, preds)
    fit = (f'<p>今季のリーグ戦{s["n"]}試合に、その試合より前の記録だけで予報の式を当てはめた。{entry_pages._hit_text(s)}</p>'
           if s["n"] else "")
    rec = record_table(_ledger_rows(data, "soccer"))
    resume = sitekit.soccer_break(data["games"], data["now"])
    when = f"Jリーグは{sitekit.fmt_md(resume)}に再開する。" if resume else ""
    body = (f'<h1>Jリーグ {season_pages.SEASON} 前半戦の振り返り：データと予報の答え合わせ</h1>'
            f'<p class="lead">J1・J2・J3の前半戦（12月の中断まで）を、公式に発表された90分のスコアと、このサイトの予報の式で振り返った。'
            f'{esc(when)}後半戦の順位の確率は<a href="/season/">順位予報</a>に載せている。</p>'
            f'{blocks}'
            f'<section class="sec"><h2>予報の式の当てはめ（3リーグ合計）</h2>{fit}'
            '<p class="note">「データからの目安」（両チームの今季の得点と失点から計算した数）を、両チームとも5試合以上を終えた試合に当てはめた。'
            'AIの予報そのものではなく、計算の土台の確かめ。くわしくは<a href="/accuracy/">予報の確かさ</a>。</p></section>'
            f'<section class="sec"><h2>このサイトが公開した予報の成績（サッカー）</h2>{rec}</section>'
            '<section class="sec"><h2>数字の出どころ</h2><ul><li>試合のスコアは、くじ公式のくじ結果（90分）から。くじの対象にならなかった試合・中止の試合は入らない。</li>'
            '<li>順位は勝点・得失点差・総得点の順に、このサイトが数えた。正式な順位はJリーグ公式サイトで確かめてほしい。</li></ul></section>'
            + sitekit.share_html(J_PATH, f"Jリーグ {season_pages.SEASON} 前半戦の振り返り（データと予報の答え合わせ）", "review")
            + '<p class="more"><a href="/review/">シーズンの振り返り</a><a href="/season/">順位予報</a><a href="/data/">点差とスコアの出方</a></p>')
    return {"path": J_PATH, "title": f"Jリーグ {season_pages.SEASON} 前半戦の振り返り：番狂わせ・読みやすかったチーム・予報の答え合わせ｜{config.SITE_NAME}",
            "desc": f"J1・J2・J3の{season_pages.SEASON}シーズン前半戦を、90分のスコアと予報の式で振り返る。ホームの勝率と引き分けの割合、番狂わせ、読みやすかったチームと荒れたチーム、予報の成績。",
            "body": body, "crumbs": [("シーズンの振り返り", "/review/"), ("Jリーグ前半戦", J_PATH)], "banner": "", "ld": []}


# ---- Bリーグ ----

def basket_team_errors(bgames: list[dict], before: str) -> list[dict]:
    """予報の式（点差の目安）を今季の試合に当てはめたときの、チームごとの外れの大きさの平均（点）。小さいほど読みやすい。"""
    t: dict[str, list[float]] = {}
    names: dict[str, str] = {}
    for b, mu in form.guide_errors(bgames, before):
        err = abs(b["home_score"] - b["away_score"] - mu)
        for side in ("home", "away"):
            k = norm(b[side])
            names[k] = b[side]
            t.setdefault(k, []).append(err)
    return sorted(({"name": names[k], "n": len(v), "err": sum(v) / len(v)} for k, v in t.items() if len(v) >= MIN_TEAM),
                  key=lambda x: (x["err"], x["name"]))


def basket_misses(data: dict, k: int = 5) -> list[dict]:
    """このサイトの予報で、勝ったチームの勝つ確率が低かった試合（低い順）。"""
    out = []
    for r in _ledger_rows(data, "basket"):
        pred = data["preds"].get(r["gid"])
        hs, as_ = score._int(r.get("home_score")), score._int(r.get("away_score"))
        if not pred or hs is None or as_ is None or hs == as_:
            continue
        h, a = sitekit.win_pct(pred, data["options"])
        out.append({"r": r, "p": h if hs > as_ else a})
    return sorted(out, key=lambda x: (x["p"], x["r"]["date"]))[:k]


def _b_league_block(league: str, data: dict) -> str:
    before = _before(data)
    bg = data["bgames"].get(league, [])
    d = entry_pages.basket_dist(bg, data["options"], before) if data["options"] else {"n": 0}
    if not d["n"]:
        return ""
    gs = [b for b in form._finals(bg, before)]
    close = sum(1 for b in gs if abs(b["home_score"] - b["away_score"]) <= 3)
    big = sum(1 for b in gs if abs(b["home_score"] - b["away_score"]) >= 20)
    tbl = (league_pages.table(league, data) or {}).get("rows", [])
    tp = entry_pages.basket_team_path(data)
    link = lambda n: f'<a href="{tp(league, n)}">{esc(n)}</a>' if tp(league, n) else esc(n)    # noqa: E731
    strong = "、".join(link(r["name"]) for r in tbl[:3])
    weak = "、".join(link(r["name"]) for r in tbl[-3:][::-1])
    errs = basket_team_errors(bg, before)
    err_html = ""
    if len(errs) >= 6:
        fmt = lambda xs: "、".join(f'{link(x["name"])}（{x["err"]:.1f}点）' for x in xs)    # noqa: E731
        err_html = (f'<p><b>点差を読みやすかったチーム</b>：{fmt(errs[:3])}。<br><b>読みにくかったチーム</b>：{fmt(errs[-3:][::-1])}。</p>'
                    '<p class="note">予報の式の点差の見込みが、実際の点差から外れた大きさの平均（その試合より前の記録だけで計算）。</p>')
    lp = league_pages.path_of(league)
    return (f'<section class="sec"><h2>{esc(league)}</h2>'
            f'<p>ここまで{d["n"]}試合。ホームの勝ちは{_pct(d["home_wins"], d["n"])}、両チームの得点の合計は平均{d["avg_total"]}点。'
            f'3点差以内の接戦は{close}試合（{_pct(close, len(gs))}）、20点差以上は{big}試合（{_pct(big, len(gs))}）。</p>'
            + (f'<p>強さの上位は{strong}、下位は{weak}。</p>' if tbl else "")
            + (f'<h3 class="sub">点差を読みやすかったチーム・読みにくかったチーム</h3>{err_html}' if err_html else "")
            + (f'<p class="more"><a href="{lp}">{esc(league)}の強さランキング</a></p>' if lp else "") + "</section>")


def b_review(data: dict) -> dict | None:
    blocks = "".join(_b_league_block(lg, data) for lg in ("B.PREMIER", "B.ONE"))
    if not blocks:
        return None
    miss = basket_misses(data)
    miss_html = "".join(
        f'<li><a href="/game/{x["r"]["gid"]}/">{_md(x["r"]["date"])} {esc(x["r"]["home"])} {x["r"]["home_score"]}-{x["r"]["away_score"]} {esc(x["r"]["away"])}</a>'
        f'<span class="lr">勝ったチームの勝つ確率は{x["p"]}%だった</span></li>' for x in miss)
    rec = record_table(_ledger_rows(data, "basket"))
    body = (f'<h1>Bリーグ 2026-27 シーズンの途中経過：データと予報の答え合わせ</h1>'
            '<p class="lead">B.PREMIERとB.ONEの今季を、公式の試合結果と、このサイトの予報で振り返る。試合のたびに数字を入れ直し、'
            'シーズンが終わったら、このページがその年の白書になる。</p>'
            f'{blocks}'
            f'<section class="sec"><h2>このサイトが公開した予報の成績（バスケ）</h2>{rec}</section>'
            + (f'<section class="sec"><h2>予報が大きく外れた試合</h2><ol class="daylist">{miss_html}</ol>'
               '<p class="note">このサイトの予報で、勝ったチームの勝つ確率が低かった試合。</p></section>' if miss_html else "")
            + '<section class="sec"><h2>数字の出どころ</h2><ul><li>試合のスコアは、Bリーグ公式の試合結果から。</li>'
            '<li>強さは、予報の式が毎日計算している「強さの指標」。くわしくは<a href="/about/">予報の方法</a>。</li></ul></section>'
            + sitekit.share_html(B_PATH, "Bリーグ 2026-27 途中経過（データと予報の答え合わせ）", "review")
            + '<p class="more"><a href="/review/">シーズンの振り返り</a><a href="/data/">点差とスコアの出方</a><a href="/week/">週のまとめ</a></p>')
    return {"path": B_PATH, "title": f"Bリーグ 2026-27 途中経過：接戦の割合・読みやすかったチーム・予報の答え合わせ｜{config.SITE_NAME}",
            "desc": "B.PREMIERとB.ONEの2026-27シーズンを、公式の試合結果とAI予報で振り返る。ホームの勝率、接戦の割合、強さの上位と下位、読みやすかったチーム、予報の成績。",
            "body": body, "crumbs": [("シーズンの振り返り", "/review/"), ("Bリーグ途中経過", B_PATH)], "banner": "", "ld": []}


def index_page(items: list[dict]) -> dict:
    lis = "".join(f'<li><a href="{p["path"]}">{esc(p["title"].split("｜")[0])}</a></li>' for p in items)
    body = ('<h1>シーズンの振り返り</h1><p class="lead">試合ごとの予報とは別に、シーズンをまとめて振り返る読みもの。'
            '公式に発表されたスコアと、このサイトの予報・採点だけから作っている。</p>'
            f'<section class="sec"><h2>読みもの</h2><ol class="daylist">{lis or "<li>試合の記録がたまると、ここに出す。</li>"}</ol></section>'
            '<section class="sec"><h2>あわせて読む</h2><ul><li><a href="/season/">順位予報（最終順位の確率）</a></li>'
            '<li><a href="/data/">点差とスコアの出方</a>・<a href="/data/home/">ホームはどれだけ有利か</a>・'
            '<a href="/data/draw/">引き分けの出方</a>・<a href="/data/payout/">払戻の傾向</a>・<a href="/data/votes/">みんなの投票とAI</a></li>'
            '<li><a href="/results/">予報の答え合わせ</a>・<a href="/accuracy/">予報の確かさ</a></li></ul></section>')
    return {"path": "/review/", "title": f"シーズンの振り返り（Jリーグ・Bリーグ）｜{config.SITE_NAME}",
            "desc": "Jリーグ・Bリーグのシーズンを、公式のスコアとAI予報の答え合わせで振り返る読みものの一覧。",
            "body": body, "crumbs": [("シーズンの振り返り", "/review/")], "banner": "", "ld": []}


def pages(data: dict, team_path=None) -> list[dict]:
    items = [p for p in (j_review(data, team_path), b_review(data)) if p]
    return [index_page(items)] + items
