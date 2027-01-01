"""データの読みもの（/data/ の下）：ホームはどれだけ有利か・引き分けの出方・払戻の傾向。

どれも、公式に発表された今季の試合のスコアと、くじの結果（当たりの選択肢と払戻金）を、このサイトがまとめた数。
試合ごとの払戻金の表は載せない（選択肢ごとの中央値・平均など、まとめた数だけ）。オッズ・試合ごとの投票率は載せない（投票は /data/votes/ で当たりの数だけを数える）。
試合の少ない時期にも読まれる「ずっと使える」ページとして、毎日の結果で数字だけを入れ直す。
ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import html
import statistics
from datetime import timedelta

import bands
import config
import entry_pages
import form
import sitekit
import soccer
import sform
import vote_pages
from teams import norm

MIN_TEAM = 6      # チームごとの数を出すのに要る、ホーム・アウェイそれぞれの試合の数
MIN_OPT = 5       # 選択肢ごとの払戻の中央値を出すのに要る、当たりの回数


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def _back(data: dict) -> tuple[list[dict], dict]:
    """サッカーの予報の式の当てはめ（振り返りのページと同じものを、1回だけ計算する）。"""
    if "_soccer_back" not in data:
        data["_soccer_back"] = entry_pages.soccer_backtest(data["shist"], _before(data))
    return data["_soccer_back"]


def _pct(a: int, n: int) -> str:
    return f"{a / n * 100:.0f}%" if n else "—"


def _tbl(head: list[str], rows: list[list[str]], cls: str = "stat") -> str:
    th = "".join(f'<th{" class=num" if i else ""}>{h}</th>' for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f'<td{" class=num" if i else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="tbl {cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _more() -> str:
    return ('<p class="more"><a href="/data/">点差とスコアの出方</a><a href="/data/home/">ホームの有利さ</a><a href="/data/draw/">引き分けの出方</a>'
            '<a href="/data/payout/">払戻の傾向</a><a href="/data/votes/">みんなの投票とAI</a><a href="/review/">シーズンの振り返り</a></p>')


def _page(path: str, h1: str, lead: str, secs: str, title: str, desc: str, crumb: str) -> dict:
    body = f'<h1>{esc(h1)}</h1><p class="lead">{lead}</p>{secs}{sitekit.share_html(path, h1, "data")}{_more()}'
    return {"path": path, "title": f"{title}｜{config.SITE_NAME}", "desc": desc, "body": body,
            "crumbs": [("点差とスコアの出方", "/data/"), (crumb, path)], "banner": "data",
            "ld": [{"@type": "Dataset", "name": h1, "description": desc, "url": f"{config.BASE_URL}{path}", "inLanguage": "ja",
                    "isAccessibleForFree": True, "creator": {"@type": "Organization", "@id": f"{config.BASE_URL}/#org", "name": config.SITE_NAME}}]}


# ---- ホームの有利さ ----

def soccer_home_teams(shist: dict, league: str, before: str) -> list[dict]:
    """チームごとの、ホームとアウェイの1試合あたりの勝点（差の大きい順）。"""
    out = []
    names = {g[s] for g in sform.finals(shist, before, league) for s in ("home", "away")}
    for n in names:
        gs = sform.team_games(shist, n, before, league)
        hs = [g for g in gs if g["home"]]
        as_ = [g for g in gs if not g["home"]]
        if len(hs) < MIN_TEAM or len(as_) < MIN_TEAM:
            continue
        pt = lambda xs: sum(3 if g["gf"] > g["ga"] else 1 if g["gf"] == g["ga"] else 0 for g in xs) / len(xs)   # noqa: E731
        out.append({"name": n, "home": pt(hs), "away": pt(as_), "nh": len(hs), "na": len(as_)})
    return sorted(out, key=lambda x: (-(x["home"] - x["away"]), x["name"]))


def basket_home_teams(bgames: list[dict], before: str) -> list[dict]:
    """チームごとの、ホームとアウェイの勝率（差の大きい順）。"""
    out = []
    names = {}
    for b in form._finals(bgames, before):
        for s in ("home", "away"):
            names[norm(b[s])] = b[s]
    for n in names.values():
        gs = form.team_games(bgames, n, before)
        hs = [g for g in gs if g["home"]]
        as_ = [g for g in gs if not g["home"]]
        if len(hs) < MIN_TEAM or len(as_) < MIN_TEAM:
            continue
        w = lambda xs: sum(1 for g in xs if g["margin"] > 0) / len(xs)   # noqa: E731
        out.append({"name": n, "home": w(hs), "away": w(as_), "nh": len(hs), "na": len(as_)})
    return sorted(out, key=lambda x: (-(x["home"] - x["away"]), x["name"]))


def home_page(data: dict) -> dict:
    before = _before(data)
    rows, srows = [], []
    for lg in sform.LEAGUES:
        d = entry_pages.soccer_dist(data["shist"], lg, before)
        if d["n"]:
            h, dr, a = entry_pages.shares(list(d["wdl"]))
            rows.append([esc(lg), str(d["n"]), f"{h}%", f"{dr}%", f"{a}%", f'{d["home_goals"]:.2f} − {d["away_goals"]:.2f}'])
    brows = []
    hca = {}
    for lg in ("B.PREMIER", "B.ONE"):
        bg = data["bgames"].get(lg, [])
        gs = form._finals(bg, before)
        if not gs:
            continue
        hw = sum(1 for b in gs if b["home_score"] > b["away_score"])
        m = sum(b["home_score"] - b["away_score"] for b in gs) / len(gs)
        r = form.ratings(bg, before)
        if r:
            hca[lg] = r["hca"]
        brows.append([esc(lg), str(len(gs)), _pct(hw, len(gs)), f"{m:+.1f}点", f'{r["hca"]:+.1f}点' if r else "—"])
    secs = ""
    if rows:
        secs += ('<section class="sec"><h2>サッカー（90分の結果）</h2>'
                 + _tbl(["リーグ", "試合", "ホームの勝ち", "引き分け", "アウェイの勝ち", "平均得点（ホーム − アウェイ）"], rows) + "")
        for lg in sform.LEAGUES:
            ts = soccer_home_teams(data["shist"], lg, before)
            if len(ts) >= 6:
                f = lambda xs: "、".join(f'{esc(x["name"])}（ホーム{x["home"]:.2f}・アウェイ{x["away"]:.2f}）' for x in xs)   # noqa: E731
                aw = [x for x in ts[::-1] if x["away"] > x["home"]][:3]
                secs += (f'<h3 class="sub">{esc(lg)}：ホームとアウェイの差</h3><p><b>ホームで強いチーム</b>：{f(ts[:3])}。'
                         + (f'<br><b>アウェイのほうが勝点を取っているチーム</b>：{f(aw)}。' if aw else "") + '</p>')
        secs += '<p class="note">チームごとの数は、1試合あたりの勝点（勝ち3・引き分け1）。ホーム・アウェイとも6試合以上のチーム。</p></section>'
    if brows:
        secs += ('<section class="sec"><h2>バスケ（延長を含めた最終スコア）</h2>'
                 + _tbl(["リーグ", "試合", "ホームの勝ち", "平均の点差（ホームから）", "予報の式のホームの有利さ"], brows))
        for lg in ("B.PREMIER", "B.ONE"):
            ts = basket_home_teams(data["bgames"].get(lg, []), before)
            if len(ts) >= 6:
                f = lambda xs: "、".join(f'{esc(x["name"])}（ホーム{x["home"] * 100:.0f}%・アウェイ{x["away"] * 100:.0f}%）' for x in xs)   # noqa: E731
                aw = [x for x in ts[::-1] if x["away"] > x["home"]][:3]
                secs += (f'<h3 class="sub">{esc(lg)}：ホームとアウェイの差</h3><p><b>ホームで強いチーム</b>：{f(ts[:3])}。'
                         + (f'<br><b>アウェイのほうが勝っているチーム</b>：{f(aw)}。' if aw else "") + '</p>')
        secs += ('<p class="note">「予報の式のホームの有利さ」は、対戦相手の強さを差し引いたうえで、ホームだと何点ぶん有利かを、予報の式が今季の試合から'
                 '計算した値（新しい試合ほど重く見ている）。チームごとの数は勝率で、ホーム・アウェイとも6試合以上のチーム。</p></section>')
    if not secs:
        secs = "<p>今季の試合の記録がたまると、ここに出す。</p>"
    secs += ('<section class="sec"><h2>予報での使い方</h2><p>このサイトの予報は、ホームの有利さをリーグごとに入れている。サッカーはリーグのホームとアウェイの'
             '平均得点の差、バスケは上の「予報の式のホームの有利さ」。チームごとのホームとアウェイの差は、試合が少ないとぶれが大きいので、予報には入れていない。</p></section>')
    lead = "ホームのチームはどれだけ勝っているか。Jリーグ（J1〜J3）とBリーグ（B.PREMIER・B.ONE）の今季の全試合で数えた。"
    return _page("/data/home/", "ホームはどれだけ有利か（今季のJリーグ・Bリーグ）", lead, secs,
                 "ホームアドバンテージはどれだけあるか：Jリーグ・Bリーグのホームの勝率（今季）",
                 "Jリーグ（J1〜J3）とBリーグ（B.PREMIER・B.ONE）の今季の全試合での、ホームの勝率・引き分けの割合・平均の点差と、ホームで強いチーム。毎日更新。",
                 "ホームの有利さ")


# ---- 引き分け ----

DRAW_NOS = [15, 16, 17, 18]     # 0-0・1-1・2-2・3-3以上


def draw_page(data: dict) -> dict:
    before = _before(data)
    secs = ""
    rows = []
    for lg in sform.LEAGUES:
        gs = sform.finals(data["shist"], before, lg)
        if not gs:
            continue
        nos = [soccer.no_for(g["home_score"], g["away_score"]) for g in gs]
        dr = [n for n in nos if n in DRAW_NOS]
        rows.append([esc(lg), str(len(gs)), _pct(len(dr), len(gs))] + [str(dr.count(n)) for n in DRAW_NOS])
    if rows:
        secs += ('<section class="sec"><h2>リーグごとの引き分けの割合とスコア</h2>'
                 + _tbl(["リーグ", "試合", "引き分け", "0-0", "1-1", "2-2", "3-3以上"], rows)
                 + '<p class="note">90分の結果（延長とPK戦は入れない。カップ戦は入れない）。</p></section>')
        # チームごと
        trs = []
        for lg in sform.LEAGUES:
            names = {g[s] for g in sform.finals(data["shist"], before, lg) for s in ("home", "away")}
            ts = []
            for n in names:
                gs = sform.team_games(data["shist"], n, before, lg)
                if len(gs) >= MIN_TEAM:
                    ts.append((sum(1 for g in gs if g["gf"] == g["ga"]), len(gs), n))
            ts.sort(key=lambda x: (-x[0] / x[1], x[2]))
            if ts:
                trs.append(f'<p><b>{esc(lg)}</b>：引き分けの多いチームは'
                           + "、".join(f'{esc(n)}（{c}/{t}試合）' for c, t, n in ts[:3]) + "、少ないチームは"
                           + "、".join(f'{esc(n)}（{c}/{t}試合）' for c, t, n in ts[-3:][::-1]) + "。</p>")
        secs += f'<section class="sec"><h2>引き分けの多いチーム・少ないチーム</h2>{"".join(trs)}</section>'
        # 予報の式の見込みと実際
        rws, preds = _back(data)
        if rws:
            exp = sum(soccer.wdl(preds[r["gid"]]["probs"])[1] for r in rws) / len(rws)
            act = sum(1 for r in rws if r["win_no"] in DRAW_NOS) / len(rws) * 100
            secs += ('<section class="sec"><h2>予報の式の見込みと実際</h2>'
                     f'<p>予報の式（データからの目安）を今季のリーグ戦{len(rws)}試合に当てはめると、引き分けの確率は平均{exp:.0f}%で、実際の引き分けは{act:.0f}%だった。'
                     '得点の見込みを2チームそれぞれのポアソン分布で計算しているので、引き分けの確率は試合ごとに20〜30%ほどになる。</p></section>')
    else:
        secs = "<p>今季の試合の記録がたまると、ここに出す。</p>"
    secs += ('<section class="sec"><h2>くじでの引き分け</h2><ul><li>くじ（WINNER）のサッカーは90分のスコアで決まる。延長戦やPK戦になっても、'
             '90分で同点なら引き分けの選択肢（0-0・1-1・2-2・3-3以上）が当たり。</li>'
             '<li>バスケは延長を含めた最終スコアで決まるので、引き分けの選択肢は無い。</li></ul></section>')
    lead = "Jリーグ（J1〜J3）の今季のリーグ戦で、90分で引き分けた試合はどのくらいあるか。リーグごと・スコアごと・チームごとに数えた。"
    return _page("/data/draw/", "引き分けの出方（今季のJリーグ）", lead, secs,
                 "Jリーグの引き分けの割合：J1・J2・J3の今季の引き分け率とスコア（0-0・1-1・2-2）",
                 "Jリーグ（J1〜J3）の今季のリーグ戦の引き分けの割合、0-0・1-1・2-2・3-3以上の回数、引き分けの多いチーム。くじの90分の結果で数えた。毎日更新。",
                 "引き分けの出方")


# ---- 払戻の傾向 ----

def _median(xs: list[int]) -> int:
    return int(statistics.median(xs))


def payout_bins(rows: list[dict], preds: dict, payouts: dict) -> list[dict]:
    """当たった選択肢に予報の式が付けていた確率の大きさごとに、払戻の中央値と「確率×払戻÷200」の平均（100%で、平均して元が取れる）。"""
    bins = [(0, 4, "5%未満"), (5, 9, "5〜9%"), (10, 14, "10〜14%"), (15, 100, "15%以上")]
    out = []
    for lo, hi, lab in bins:
        xs = []
        for r in rows:
            pay = payouts.get(r["gid"])
            if not pay:
                continue
            p = preds[r["gid"]]["probs"][r["win_no"] - 1]
            if lo <= p <= hi:
                xs.append((p, pay))
        if xs:
            out.append({"label": lab, "n": len(xs), "median": _median([y for _, y in xs]),
                        "ev": sum(p / 100 * y / 200 for p, y in xs) / len(xs) * 100})
    return out


def payout_page(data: dict) -> dict:
    res = data.get("wresults") or {}
    secs = ""
    soc = [r for r in res.values() if r.get("sport") == "soccer" and r.get("status") == "当せん" and r.get("payout_yen") and r.get("win_no")]
    if soc:
        rows = []
        for no in soccer.DISPLAY:
            xs = [int(r["payout_yen"]) for r in soc if int(r["win_no"]) == no]
            rows.append([esc(soccer.label(no, "ホーム", "アウェイ")), str(len(xs)),
                         f"{_median(xs):,}円" if len(xs) >= MIN_OPT else "—", f"{min(xs):,}〜{max(xs):,}円" if len(xs) >= MIN_OPT else "—"])
        allp = [int(r["payout_yen"]) for r in soc]
        secs += ('<section class="sec"><h2>サッカー：当たった選択肢ごとの払戻（200円あたり）</h2>'
                 f'<p>今季、くじの対象になったサッカーの{len(soc)}試合。払戻の中央値は{_median(allp):,}円だった。</p>'
                 + _tbl(["当たった選択肢", "回数", "払戻の中央値", "払戻の幅"], rows)
                 + f'<p class="note">当たりが{MIN_OPT}回に満たない選択肢は、中央値と幅を出していない。スコアはホーム−アウェイの順。</p></section>')
        rws, preds = _back(data)
        pb = payout_bins(rws, preds, data.get("payouts") or {})
        if pb:
            secs += ('<section class="sec"><h2>予報の式の確率と払戻</h2>'
                     '<p>当たった選択肢に、予報の式（データからの目安）が何%を付けていたかで分けた。「確率×払戻」は、その確率が正しいとしたときに'
                     '200円がいくらになって戻る見込みか（100%なら元が取れる）。</p>'
                     + _tbl(["予報の式の確率", "試合", "払戻の中央値", "確率×払戻（平均）"],
                            [[esc(b["label"]), str(b["n"]), f'{b["median"]:,}円', f'{b["ev"]:.0f}%'] for b in pb])
                     + '<p class="note">今季のリーグ戦で、両チームとも5試合以上を終えた試合。どの試合も、その試合より前の記録だけで計算した。</p></section>')
    opts = data.get("options") or []
    bas = [r for r in res.values() if r.get("sport") != "soccer" and r.get("status") == "当せん" and r.get("payout_yen") and r.get("win_no")]
    if bas and opts:
        rows = []
        for o in opts:
            xs = [int(r["payout_yen"]) for r in bas if int(r["win_no"]) == o["no"]]
            rows.append([esc(bands.label(o["no"], opts, "ホーム", "アウェイ")), str(len(xs)),
                         f"{_median(xs):,}円" if len(xs) >= MIN_OPT else "—"])
        secs += ('<section class="sec"><h2>バスケ：当たった点差ごとの払戻（200円あたり）</h2>'
                 f'<p>このサイトが記録を始めた試合からの{len(bas)}試合。払戻の中央値は{_median([int(r["payout_yen"]) for r in bas]):,}円。</p>'
                 + _tbl(["当たった点差", "回数", "払戻の中央値"], rows)
                 + f'<p class="note">当たりが{MIN_OPT}回に満たない点差は、中央値を出していない。試合がたまるほど確かな数になる。</p></section>')
    if not secs:
        secs = "<p>くじの結果がたまると、ここに出す。</p>"
    secs += ('<section class="sec"><h2>読み方</h2><ul><li>払戻は売れ方で決まり、売上の50%が当たった人に分けられる。'
             'みんなが選ばなかった結果ほど、当たったときの払戻は高い。</li>'
             '<li>ここに載せたのは、当たった選択肢ごとの中央値などのまとめで、試合ごとの払戻金やオッズは載せていない。正式な払戻金は公式サイトで確かめてほしい。</li>'
             '<li>払戻が高い選択肢を選べば得をする、という意味ではない（起きる回数が少ないため）。</li></ul></section>')
    lead = "くじ（WINNER）で、どの結果が当たると払戻が高くなりやすいか。今季のくじの結果から、当たった選択肢ごとの払戻の中央値をまとめた。"
    return _page("/data/payout/", "払戻の傾向（今季のくじの結果から）", lead, secs,
                 "WINNERの払戻の傾向：スコア・点差ごとの払戻の中央値（今季）",
                 "スポーツくじWINNERの今季の結果から、サッカーのスコア18通り・バスケの点差16通りごとの払戻の中央値と、予報の式の確率と払戻の関係をまとめた。",
                 "払戻の傾向")


def pages(data: dict) -> list[dict]:
    return [home_page(data), draw_page(data), payout_page(data), vote_pages.page(data, _page, _tbl)]
