"""入口のページの中身：チームのページと一覧、点差とスコアの出方、はじめての方へ、予報の確かさ。

ここは中身（題名・本文・説明・パンくず・構造化データ）を作って返すだけ。ページの枠と書き出しは build.py がする。
どのページも、このサイトの予報・採点と、今季の試合結果の集計を中心に置く（オッズ・投票率・払戻金の表は載せない）。
"""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta

import config
import forecast
import form
import score
import sform
import sitekit
import soccer
import characters
import league_pages
import preview_pages
import season_pages
import bseason_pages
import week_pages
import twins
import ui

LEAGUE_ORDER = ["J1リーグ", "J2リーグ", "J3リーグ", "B.PREMIER", "B.ONE"]


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _md(d: str) -> str:
    return f"{int(d[4:6])}/{int(d[6:8])}"


def _sport(g: dict) -> str:
    return "soccer" if sitekit.is_soccer(g) else "basket"


def _before(data: dict) -> str:
    """今日までに終わった試合を全部入れるための日付（明日）。"""
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


# ---- チーム ----

def teams(data: dict) -> list[dict]:
    """くじの対象の試合に出てきたチーム。鍵は 競技の頭文字（b・s）＋くじ公式のチームの番号。番号の無いチームは入れない。
    名前・正式名・リーグは、新しい試合のものを使う。サッカーのリーグは、今季のリーグ戦の記録から（無ければ、その試合の大会名）。"""
    if "_teams" in data:
        return data["_teams"]
    found: dict[str, dict] = {}
    for date in sorted(data["games"]):
        for g in data["games"][date].values():
            sp = _sport(g)
            for side in ("home", "away"):
                tid = g.get(f"{side}_tid")
                if not tid or not re.fullmatch(r"[0-9A-Za-z]+", str(tid)):     # 番号が無い・番号として読めないチームは、ページを作らない
                    continue
                key = ("s" if sp == "soccer" else "b") + str(tid)
                t = found.setdefault(key, {"key": key, "sport": sp, "name": g[side], "full": "", "league": g["league"], "path": f"/team/{key}/"})
                t["name"] = g[side]
                t["league"] = g["league"]
                if g.get(f"{side}_full"):
                    t["full"] = g[f"{side}_full"]
    before = _before(data)
    for t in found.values():
        if t["sport"] == "soccer":
            t["league"] = sform.team_league(data["shist"], t["name"], before) or t["league"]
    data["_teams"] = sorted(found.values(), key=lambda t: (t["sport"] != "soccer", _league_key(t["league"]), t["name"]))
    return data["_teams"]


def _league_key(league: str) -> tuple:
    return (LEAGUE_ORDER.index(league) if league in LEAGUE_ORDER else len(LEAGUE_ORDER), league)


def _by_name(data: dict) -> dict[tuple[str, str], dict]:
    if "_team_by_name" not in data:
        data["_team_by_name"] = {(t["sport"], t["name"]): t for t in teams(data)}
    return data["_team_by_name"]


def team_path(data: dict, g: dict, side: str) -> str | None:
    """その試合のホーム（side="home"）・アウェイのチームのページ。ページの無いチームは None。"""
    t = _by_name(data).get((_sport(g), g[side]))
    return t["path"] if t else None


def basket_team_path(data: dict):
    """league_pages に渡す、（リーグ, チーム名）→ チームのページのパス。"""
    def f(league: str, name: str) -> str | None:
        t = _by_name(data).get(("basket", name))
        return t["path"] if t else None
    return f


def team_links(data: dict, g: dict) -> str:
    """試合ページに置く、両チームのページへのリンク。"""
    links = "".join(f'<a href="{p}">{esc(g[side])}の予報と成績</a>' for side in ("home", "away") if (p := team_path(data, g, side)))
    return f'<p class="more">{links}</p>' if links else ""


def team_chips(data: dict, g: dict) -> str:
    """試合ページの見出しのすぐ下に置く、両チームのページへの入口（そのチームのファンが、成績と次の試合へすぐ行けるように）。"""
    links = "".join(f'<a href="{p}">{esc(g[side])}の成績と次の試合</a>' for side in ("home", "away") if (p := team_path(data, g, side)))
    return f'<p class="more chips team-chips">{links}</p>' if links else ""


def day_teams(data: dict, games: list[dict]) -> str:
    """日付のページの下に置く、その日に試合のあるチームのページへのリンク。"""
    seen, links = set(), []
    for g in games:
        for side in ("home", "away"):
            p = team_path(data, g, side)
            if p and p not in seen:
                seen.add(p)
                links.append(f'<a href="{p}">{esc(g[side])}</a>')
    return (f'<section class="sec"><h2>この日に試合のあるチーム</h2><p class="teamlinks">{"".join(links)}</p>'
            '<p class="note">チームのページで、今季の成績、次の試合、そのチームの試合の予報の成績が見られます。</p></section>' if links else "")


def next_short(t: dict, data: dict) -> str:
    """検索やお気に入りに出す、次の試合の短い文：「次は1/2 京都戦」。無ければ空。"""
    nxt = _next_games(t, data)
    if not nxt:
        sc = _sched_games(t, data)
        return f'次は{_md(sc[0]["date"])} {sched_info(t, sc[0], data)["opp"]}戦' if sc else ""
    g = nxt[0]
    return f'次は{_md(g["date"])} {g["away"] if g["home"] == t["name"] else g["home"]}戦'


def team_feed(data: dict) -> dict:
    """応援するチームの表示に使う、チームごとの次の試合と最新の結果（/myteam.json。文字はそのまま出すので HTML にしない）。"""
    out = {}
    for t in teams(data):
        item = {"n": t["name"], "l": t["league"]}
        nxt = _next_games(t, data)
        if nxt:
            x = next_info(t, nxt[0], data)
            g = nxt[0]
            pct = f'{"仮の予報 " if x["early"] else ""}勝つ確率 {x["pct"][0]}%' if x["pct"] else "予報は前日の夜"
            item["nx"] = {"u": x["href"], "w": f'{_md(g["date"])} {g["tipoff"]}', "o": f'{x["opp"]}戦（{"ホーム" if x["home"] else "アウェイ"}）', "p": pct}
        else:
            sc = _sched_games(t, data)
            if sc:      # くじの対象の発表の前：試合のページはまだ無いので、チームのページへ
                i = sched_info(t, sc[0], data)
                item["nx"] = {"u": t["path"], "w": f'{_md(sc[0]["date"])} {sc[0].get("tipoff", "")}'.strip(),
                              "o": f'{i["opp"]}戦（{"ホーム" if i["home"] else "アウェイ"}）',
                              "p": f'仮の予報 勝つ確率 {i["pct"][0]}%' if i["pct"] else "予報は前日の夜"}
        rec = _record(t, data)
        if rec["recent"]:
            gid = _game_index(t, data).get((rec["keys"][0][0], form.norm(rec["keys"][0][1])))
            item["ls"] = {"u": f"/game/{gid}/" if gid else t["path"], "t": rec["recent"][0]}
        out[t["key"]] = item
    return out


def full_name(data: dict, g: dict, side: str) -> str:
    """その試合のチームの正式名（台帳に無ければ、くじでの表記のまま）。"""
    t = _by_name(data).get((_sport(g), g[side]))
    return (t["full"] if t else "") or g[side]


def _display(t: dict) -> str:
    return t["full"] or t["name"]


def _record(t: dict, data: dict) -> dict:
    """今季の成績と直近の試合。{"text": 「15勝8敗」, "rows": 表の行, "recent": 直近の試合の文, "src": 出典の文, "n": 試合数}"""
    before = _before(data)
    if t["sport"] == "soccer":
        f = sform.team_form(data["shist"], t["name"], before)
        gs = sform.team_games(data["shist"], t["name"], before)[:10]
        num = lambda x: "—" if x is None else f"{x:.2f}"       # noqa: E731
        rows = [("今季（リーグ戦）", f"{f['w']}勝{f['d']}分{f['l']}敗" if f["n"] else "試合なし"),
                ("ホーム", f"{f['home_w']}勝{f['home_d']}分{f['home_l']}敗"), ("アウェイ", f"{f['away_w']}勝{f['away_d']}分{f['away_l']}敗"),
                ("1試合平均の得点", num(f["gf"])), ("1試合平均の失点", num(f["ga"]))]
        recent = [f'{_md(x["date"])} {"○" if x["gf"] > x["ga"] else "△" if x["gf"] == x["ga"] else "●"} {x["gf"]}-{x["ga"]} {x["opp"]}'
                  f'（{"ホーム" if x["home"] else "アウェイ"}）{"" if x["league"] == f["league"] else "・" + x["league"]}' for x in gs]
        last = max((x["date"] for x in gs), default=None)
        src = "くじ公式のくじ結果（90分のスコア）から" + (f"（{_md(last)}の試合まで）。" if last else "。")
        return {"text": f"{f['w']}勝{f['d']}分{f['l']}敗" if f["n"] else "", "rows": rows, "recent": recent, "src": src, "n": f["n"],
                "keys": [(x["date"], x["opp"]) for x in gs]}
    bg = data["bgames"].get(t["league"], [])
    f = form.team_form(bg, t["name"], before)
    sign = lambda x: "—" if x is None else f"{x:+.1f}"          # noqa: E731
    num1 = lambda x: "—" if x is None else f"{x:.1f}"           # noqa: E731
    fp = [f"{k}{f[v]}" for k, v in (("不戦勝", "forfeit_w"), ("不戦敗", "forfeit_l")) if f[v]]
    ff = f"（{'・'.join(fp)}を含む）" if fp else ""
    rows = [("今季", f"{f['w']}勝{f['l']}敗{ff}" if f["n"] else "試合なし"), ("ホーム", f"{f['home_w']}勝{f['home_l']}敗"),
            ("アウェイ", f"{f['away_w']}勝{f['away_l']}敗"), ("1試合平均の得点", num1(f["pf"])), ("1試合平均の失点", num1(f["pa"])),
            ("平均の点差", sign(f["margin"])), ("直近5試合の点差", sign(f["margin5"]))]
    recent = [f'{_md(x["date"])} {"○" if x["margin"] > 0 else "●"} {x["pf"]}-{x["pa"]} {x["opp"]}（{"ホーム" if x["home"] else "アウェイ"}）'
              for x in f["last10"]]
    last = form.last_final_date(bg, before)
    src = "Bリーグ公式の試合結果から" + (f"（{_md(last)}の試合まで）。" if last else "。")
    return {"text": f"{f['w']}勝{f['l']}敗" if f["n"] else "", "rows": rows, "recent": recent, "src": src, "n": f["n"],
            "keys": [(x["date"], x["opp"]) for x in f["last10"]]}


def _team_games(t: dict, data: dict) -> list[dict]:
    """くじの対象の、そのチームの試合（古い順）。"""
    out = [g for gs in data["games"].values() for g in gs.values() if _sport(g) == t["sport"] and t["name"] in (g["home"], g["away"])]
    return sorted(out, key=lambda g: (g["date"], g["tipoff"], g["gid"]))


def team_lastmod(t: dict, data: dict) -> str | None:
    """チームのページがいちばん最近に変わった日（YYYYMMDD）：今日までの試合の日と、予報を出した・直した日のうち、いちばん新しい日。
    試合も予報もまだ無ければ None（サイトマップに日付を書かない）。"""
    today = data["now"].strftime("%Y%m%d")
    days = []
    for g in _team_games(t, data):
        days.append(g["date"])
        for u in (data["preds"].get(g["gid"]) or {}).get("updates", []):
            m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(u.get("at", "")))
            if m:
                days.append("".join(m.groups()))
    days = [d for d in days if d <= today]
    return max(days) if days else None


def _next_games(t: dict, data: dict) -> list[dict]:
    return [g for g in _team_games(t, data) if not sitekit.deadline_passed(g, data["now"])]


def _sched_games(t: dict, data: dict) -> list[dict]:
    """Bリーグ公式の日程にある、そのチームのこの先の試合のうち、まだくじの対象として発表されていないもの（古い順）。
    くじの対象になった試合は _next_games が出すので、ここには入れない（同じ試合を2回出さない）。"""
    if t["sport"] != "basket":
        return []
    today = data["now"].strftime("%Y%m%d")
    me = form.norm(t["name"])
    known = {(g["date"], form.norm(g["home"]), form.norm(g["away"])) for g in _team_games(t, data)}
    out = [x for x in data.get("bschedule", []) if x.get("league") == t["league"] and x["date"] >= today
           and me in (form.norm(x["home"]), form.norm(x["away"]))
           and (x["date"], form.norm(x["home"]), form.norm(x["away"])) not in known]
    return sorted(out, key=lambda x: (x["date"], x.get("tipoff", "")))


def sched_info(t: dict, x: dict, data: dict) -> dict:
    """日程だけが分かっている試合のまとめ（くじの対象の発表の前）。pct は仮の予報の（自分の勝ち%, 相手の勝ち%）。出せなければ None。"""
    home = form.norm(x["home"]) == form.norm(t["name"])
    memo = data.setdefault("_sched_early", {})
    k = (x["league"], x["home"], x["away"])
    if k not in memo:
        try:
            pred = preview_pages.predict({"league": x["league"], "date": data["now"].strftime("%Y%m%d"), "home": x["home"], "away": x["away"]}, data)
            memo[k] = sitekit.win_pct(pred, data["options"]) if pred else None
        except (KeyError, ValueError, ZeroDivisionError):       # 記録が足りない
            memo[k] = None
    hp = memo[k]
    return {"x": x, "home": home, "opp": x["away"] if home else x["home"], "pct": (hp if home else hp[::-1]) if hp else None}


def _sched_where(i: dict) -> str:
    v = i["x"].get("venue")
    return ("ホーム" if i["home"] else "アウェイ") + (f"・{v}" if v else "")


def _sched_line(t: dict, x: dict, data: dict) -> str:
    i = sched_info(t, x, data)
    head = f'{_md(x["date"])} {esc(x.get("tipoff", ""))}　{esc(i["opp"])}戦（{esc(_sched_where(i))}）'
    tail = f'<span class="early-tag">仮</span> {esc(t["name"])}の勝ち {i["pct"][0]}%' if i["pct"] else "日程のみ"
    return f'<li><span class="sc-game">{head}</span><span class="lr">{tail}</span></li>'


def _sched_card(t: dict, x: dict, data: dict) -> str:
    """くじの対象の発表の前に出す、次の試合のカード（試合のページはまだ無いので、リンクにしない）。"""
    i = sched_info(t, x, data)
    when = (f'<span class="tn-when">{esc(sitekit.fmt_md(x["date"]))} {esc(x.get("tipoff", ""))}<b>{"ホーム" if i["home"] else "アウェイ"}</b>'
            f'<span>{esc(x["league"])}{"・" + esc(x["venue"]) if x.get("venue") else ""}</span></span>')
    opp = f'<span class="tn-opp"><small>次の試合</small>{esc(i["opp"])}戦</span>'
    if i["pct"]:
        me, other = i["pct"]
        mid = (f'<span class="tn-prob"><span class="tn-lab"><span class="early-tag">仮</span> {esc(t["name"])}が勝つ確率</span>'
               f'<b class="wp h">{me}<small>%</small></b><span class="tn-other">{esc(i["opp"])} {other}%</span></span>'
               f'<span class="meter" aria-hidden="true"><i class="h" style="flex:{me}"></i><i class="a" style="flex:{other}"></i></span>'
               '<span class="tn-pick">仮の予報（式だけの目安）。くじの対象として発表されると試合のページができ、本予報は前日の夜に出ます。</span>')
    else:
        mid = '<span class="tn-wait">くじの対象として発表されると、予報を出します</span>'
    return f'<div class="tn-card">{when}{opp}{mid}</div>'


def _next_line(t: dict, g: dict, data: dict) -> str:
    home = g["home"] == t["name"]
    opp = g["away"] if home else g["home"]
    pred = data["preds"].get(g["gid"])
    head = f'{_md(g["date"])} {esc(g["tipoff"])}　{esc(opp)}戦（{"ホーム" if home else "アウェイ"}の試合）・{esc(g["league"])}'
    if not pred:      # 予報の出る前も、試合のページはある（締切を過ぎて予報の無い試合だけ、日付のページへ）
        href = f'/day/{g["date"]}/' if sitekit.deadline_passed(g, data["now"]) else f'/game/{g["gid"]}/'
        return f'<li><a href="{href}">{head}</a><span class="lr">{preview_pages.early_short(g, data)}</span></li>'
    no = pred["marks"]["◎"]
    pick = f'◎ {esc(sitekit.olabel(pred, no, data["options"], g["home"], g["away"]))}（{pred["probs"][no - 1]}%）'
    return f'<li><a href="/game/{g["gid"]}/">{head}</a><span class="lr">{pick}</span></li>'


def _game_index(t: dict, data: dict) -> dict[tuple[str, str], str]:
    """（日付, 相手の名前）→ 試合ページのある試合の番号。直近の試合の行から、その試合の予報へ行くために使う。"""
    out = {}
    for g in _team_games(t, data):
        if g["gid"] in data["preds"] or g["gid"] in data["ledger"]:
            out[(g["date"], form.norm(g["away"] if g["home"] == t["name"] else g["home"]))] = g["gid"]
    return out


def _recent_links(t: dict, rec: dict, data: dict) -> list[str]:
    """直近の試合の行（HTML）。このサイトが予報した試合は、その試合のページへのリンクにする。"""
    idx = _game_index(t, data)
    out = []
    for text, (date, opp) in zip(rec["recent"], rec["keys"]):
        gid = idx.get((date, form.norm(opp)))
        out.append(f'<a href="/game/{gid}/">{esc(text)}</a>' if gid else esc(text))
    return out


def _results5(t: dict, data: dict) -> list[str]:
    """直近5試合の勝ち負け（新しい順）。"勝"・"分"・"敗"。"""
    if t["sport"] == "soccer":
        return ["勝" if g["gf"] > g["ga"] else "分" if g["gf"] == g["ga"] else "敗" for g in sform.team_games(data["shist"], t["name"], _before(data))[:5]]
    return ["勝" if g["margin"] > 0 else "敗" for g in form.team_games(data["bgames"].get(t["league"], []), t["name"], _before(data))[:5]]


FORM_MARK = {"勝": ("○", "w"), "分": ("△", "d"), "敗": ("●", "l")}


def form_dots(res: list[str]) -> str:
    """直近の勝ち負けを、古い順（右がいちばん新しい）に並べた印。"""
    dots = "".join(f'<i class="fd {FORM_MARK[r][1]}">{FORM_MARK[r][0]}</i>' for r in res[::-1])
    words = "".join(res[::-1])
    return f'<span class="formdots" role="img" aria-label="古い順に{words}">{dots}</span>' if res else "—"


def my_pct(t: dict, g: dict, pred: dict, data: dict) -> tuple[int, int, int | None]:
    """そのチームから見た勝つ確率：（自分の勝ち%, 相手の勝ち%, 引き分け%。バスケは None）。"""
    h, a = sitekit.win_pct(pred, data["options"])
    return ((h, a) if g["home"] == t["name"] else (a, h)) + (sitekit.draw_pct(pred),)


def next_info(t: dict, g: dict, data: dict) -> dict:
    """次の試合のまとめ。pred は本予報（無ければ仮の予報、early=True）。どちらも無ければ pred は None。"""
    home = g["home"] == t["name"]
    pred = data["preds"].get(g["gid"])
    early = False
    if not pred:
        pred, early = preview_pages.early(g, data), True
    return {"g": g, "home": home, "opp": g["away"] if home else g["home"], "pred": pred, "early": bool(pred) and early,
            "pct": my_pct(t, g, pred, data) if pred else None, "href": f'/game/{g["gid"]}/'}


def _next_card(t: dict, g: dict, data: dict) -> str:
    """チームのページのいちばん上に置く、次の試合のカード（そのチームから見た勝つ確率を大きく）。"""
    x = next_info(t, g, data)
    name = t["name"]
    when = (f'<span class="tn-when">{esc(sitekit.fmt_md(g["date"]))} {esc(g["tipoff"])}<b>{"ホーム" if x["home"] else "アウェイ"}</b>'
            f'<span>{esc(g["league"])}{" " + esc(g["section"]) if g.get("section") else ""}</span></span>')
    opp = f'<span class="tn-opp"><small>次の試合</small>{esc(x["opp"])}戦</span>'
    if not x["pred"]:
        mid = '<span class="tn-wait">予報は前日の夜に出ます</span>'
    else:
        me, other, draw = x["pct"]
        tag = '<span class="early-tag">仮</span> ' if x["early"] else ""
        d = f'<i class="d" style="flex:{draw}"></i>' if draw is not None else ""
        legend = f'引き分け {draw}%・{esc(x["opp"])} {other}%' if draw is not None else f'{esc(x["opp"])} {other}%'
        mid = (f'<span class="tn-prob"><span class="tn-lab">{tag}{esc(name)}が勝つ確率</span><b class="wp h">{me}<small>%</small></b>'
               f'<span class="tn-other">{legend}</span></span>'
               f'<span class="meter" aria-hidden="true"><i class="h" style="flex:{me}"></i>{d}<i class="a" style="flex:{other}"></i></span>')
        if not x["early"]:
            no = x["pred"]["marks"]["◎"]
            mid += (f'<span class="tn-pick"><b class="mk">◎</b>本命 {esc(sitekit.olabel(x["pred"], no, data["options"], g["home"], g["away"]))}'
                    f'（{x["pred"]["probs"][no - 1]}%）</span>')
        else:
            mid += '<span class="tn-pick">仮の予報（式だけの目安）。本予報は前日の夜に出ます。</span>'
    return f'<a class="tn-card" href="{x["href"]}">{when}{opp}{mid}<span class="tn-go">この試合の予報を見る{ui.ic("right", 16)}</span></a>'


def _facts(t: dict, rec: dict, place: str, data: dict) -> str:
    """見出しのすぐ下の、ひと目の帯：今季の成績・順位・直近5試合。"""
    items = [("今季", esc(rec["text"]) or "—"), ("順位", esc(place) or "—"), ("直近5試合", form_dots(_results5(t, data)))]
    return '<dl class="tm-facts">' + "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in items) + "</dl>"


def follow_btn(t: dict) -> str:
    """「応援するチームに登録」のボタン（お気に入りと同じ仕組み。登録すると、トップに次の試合が出る）。"""
    e = lambda x: html.escape(str(x), quote=True)   # noqa: E731
    disp = _display(t)
    return (f'<p class="follow" data-follow hidden><button type="button" class="follow-btn" data-fav="team:{e(t["key"])}" data-fav-title="{e(disp)}" '
            f'data-fav-href="{e(t["path"])}" data-fav-sub="{e(t["league"])}のチーム" data-fav-on="応援中（登録済み）" data-fav-off="応援するチームに登録" '
            f'aria-pressed="false">{ui.ic("star", 19)}<span>応援するチームに登録</span></button>'
            '<small>登録すると、トップに次の試合の予報と最新の結果が出ます（この端末にだけ保存）。</small></p>')


def _team_rows(t: dict, data: dict) -> list[dict]:
    """採点の済んだ、そのチームの試合（台帳の行。新しい順）。"""
    rows = [r for r in data["ledger"].values() if (("soccer" if sitekit.is_soccer(r) else "basket") == t["sport"])
            and t["name"] in (r["home"], r["away"]) and r["date"] >= config.STATS_FROM]
    done = [r for r in rows if r.get("status") in ("当せん", "特払") and score.stake_return(r) is not None]
    return sorted(done, key=lambda r: (r["date"], r["gid"]), reverse=True)


def side_record(t: dict, data: dict) -> dict:
    """そのチームから見た、勝ち負けの予報の成績。
    fav：AIがこのチームを有利（勝つ確率が相手より高い）と見た試合の [勝, 分, 敗]。dog：不利と見た試合の [勝, 分, 敗]。
    hit / n：勝敗の予報が当たった数と数えた試合数（数え方は sitekit.fav_items と同じ）。"""
    out = {"fav": [0, 0, 0], "dog": [0, 0, 0], "hit": 0, "n": 0}
    for r in _team_rows(t, data):
        pred = data["preds"].get(r["gid"])
        hs, as_ = score._int(r.get("home_score")), score._int(r.get("away_score"))
        if r.get("status") != "当せん" or not pred or hs is None or as_ is None:
            continue
        me, other, _ = my_pct(t, r, pred, data)
        mine, theirs = (hs, as_) if r["home"] == t["name"] else (as_, hs)
        if me != other:
            out["fav" if me > other else "dog"][0 if mine > theirs else 1 if mine == theirs else 2] += 1
        items = sitekit.fav_items([r], data["preds"], data["options"])
        if items:
            out["n"] += 1
            out["hit"] += items[0][1]
    return out


def _wdl(x: list[int]) -> str:
    return f"{x[0]}勝" + (f"{x[1]}分" if x[1] else "") + f"{x[2]}敗"


def _forecast_record(t: dict, data: dict) -> str:
    done = _team_rows(t, data)
    if not done:
        return '<p>このチームの試合の予報は、まだ採点したものが無い。</p>'
    name = t["name"]
    hits = sum(1 for r in done if r.get("status") == "当せん" and score._int(r.get("win_no")) in score.picks(r))   # 答え合わせと同じ数え方
    sr = side_record(t, data)
    parts = []
    if sum(sr["fav"]):
        parts.append(f'AIが{esc(name)}を有利と見た{sum(sr["fav"])}試合は{_wdl(sr["fav"])}')
    if sum(sr["dog"]):
        parts.append(f'不利と見た{sum(sr["dog"])}試合は{_wdl(sr["dog"])}')
    side = (f'<p class="tm-side">{"、".join(parts)}。勝ち負けの予報は{sr["n"]}試合のうち<b>{sr["hit"]}試合</b>で当たった。</p>' if parts and sr["n"] else "")
    lis = []
    what = "スコア" if t["sport"] == "soccer" else "点差"
    for r in done[:10]:
        home = r["home"] == name
        opp = r["away"] if home else r["home"]
        hs, as_ = score._int(r.get("home_score")), score._int(r.get("away_score"))
        pred = data["preds"].get(r["gid"])
        res = ""
        if hs is not None and as_ is not None and r.get("status") == "当せん":
            mine, theirs = (hs, as_) if home else (as_, hs)
            key = "勝" if mine > theirs else "分" if mine == theirs else "敗"
            res = f'<i class="fd {FORM_MARK[key][1]}">{FORM_MARK[key][0]}</i> {mine}-{theirs}'
        said = ""
        if pred and res:
            me, other, _ = my_pct(t, r, pred, data)
            item = sitekit.fav_items([r], data["preds"], data["options"])
            mark = ('<b class="v-hit">勝敗 的中</b>' if item[0][1] else '<span class="v-miss">勝敗 外れ</span>') if item else ""
            said = f'<span class="tr-said">AIの見立ては{esc(name)}の勝ち {me}%{mark}</span>'
        lis.append(f'<li><a href="/game/{r["gid"]}/">{_md(r["date"])} {esc(opp)}戦（{"ホーム" if home else "アウェイ"}）</a>'
                   f'<span class="tr-res">{res}</span>{said}'
                   f'<span class="lr">{what} {sitekit.verdict_html(sitekit.hit_text(r))}</span></li>')
    return (f'{side}<p>{what}まで当てる◎〇▲の予報は、{len(done)}試合のうち{hits}試合で当たった。新しい順に{min(len(done), 10)}試合を並べる。</p>'
            f'<ol class="daylist tm-rec">{"".join(lis)}</ol>')


def _schedule_rows(t: dict, data: dict) -> list[dict]:
    """この先の試合を古い順に：くじの対象になった試合（試合のページあり）と、公式の日程だけが分かっている試合。
    {"date", "tipoff", "opp", "home", "venue", "section", "gid"}。gid は試合のページがあるときだけ。"""
    name, today = t["name"], data["now"].strftime("%Y%m%d")
    rows = [{"date": g["date"], "tipoff": g.get("tipoff", ""), "opp": g["away"] if g["home"] == name else g["home"], "home": g["home"] == name,
             "venue": g.get("venue", ""), "section": g.get("section", ""), "gid": g["gid"], "league": g["league"]} for g in _next_games(t, data)]
    if t["sport"] == "basket":
        extra = _sched_games(t, data)
    else:
        known = {(g["date"], g["home"], g["away"]) for g in _team_games(t, data)}
        extra = [x for x in data.get("fixtures", []) if x.get("league") == t["league"] and x["date"] >= today
                 and name in (x["home"], x["away"]) and (x["date"], x["home"], x["away"]) not in known]
    me = form.norm(name)
    for x in extra:
        home = form.norm(x["home"]) == me
        rows.append({"date": x["date"], "tipoff": x.get("tipoff", ""), "opp": x["away"] if home else x["home"], "home": home,
                     "venue": x.get("venue", ""), "section": x.get("section", ""), "gid": None, "league": x["league"]})
    return sorted(rows, key=lambda r: (r["date"], r["tipoff"]))


def _ics_text(v: str) -> str:
    return str(v).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def team_ics(t: dict, data: dict) -> str:
    """チームの試合日程をカレンダーのアプリに入れるためのファイル（iCalendar。/team/<鍵>/schedule.ics）。試合が無ければ空。
    開始時刻が決まっていない試合は、その日の終日の予定にする。試合の長さは2時間と置く。"""
    rows = _schedule_rows(t, data)
    if not rows:
        return ""
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{config.DOMAIN}//team schedule//JA", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
           f"X-WR-CALNAME:{_ics_text(t['name'])}の試合日程（{config.SITE_NAME}）", "X-WR-TIMEZONE:Asia/Tokyo",
           "BEGIN:VTIMEZONE", "TZID:Asia/Tokyo", "BEGIN:STANDARD", "DTSTART:19700101T000000", "TZOFFSETFROM:+0900", "TZOFFSETTO:+0900",
           "TZNAME:JST", "END:STANDARD", "END:VTIMEZONE"]
    now = data["now"]
    stamp = (now - (now.utcoffset() or timedelta(hours=9))).strftime("%Y%m%dT%H%M%SZ")     # DTSTAMP は世界標準時で書く決まり
    for r in rows:
        home, away = (t["name"], r["opp"]) if r["home"] else (r["opp"], t["name"])
        url = f'{config.BASE_URL}/game/{r["gid"]}/' if r["gid"] else f'{config.BASE_URL}{t["path"]}'
        out += ["BEGIN:VEVENT", f'UID:{r["date"]}-{t["key"]}-{"h" if r["home"] else "a"}@{config.DOMAIN}', f"DTSTAMP:{stamp}"]
        if re.fullmatch(r"\d{1,2}:\d{2}", r["tipoff"] or ""):
            start = datetime.strptime(r["date"] + r["tipoff"], "%Y%m%d%H:%M")
            out += [f"DTSTART;TZID=Asia/Tokyo:{start:%Y%m%dT%H%M%S}", f"DTEND;TZID=Asia/Tokyo:{start + timedelta(hours=2):%Y%m%dT%H%M%S}"]
        else:
            day = datetime.strptime(r["date"], "%Y%m%d")
            out += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        out += [f"SUMMARY:{_ics_text(home)} vs {_ics_text(away)}（{_ics_text(r['league'])}）"]
        if r["venue"]:
            out.append(f"LOCATION:{_ics_text(r['venue'])}")
        out += [f"URL:{url}", f"DESCRIPTION:予報と結果：{url}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


SCHEDULE_OPEN = 10       # 試合日程の表で、はじめから見せておく試合の数（残りは「すべて見る」の中）


def _schedule_section(t: dict, data: dict) -> str:
    """チームのページの「試合日程」：この先の試合の表（日付・開始・相手・ホーム／アウェイ・会場）。無ければ空。"""
    rows = _schedule_rows(t, data)
    if not rows:
        return ""
    by = _by_name(data)

    def tr(r: dict) -> str:
        day = esc(re.sub(r"(\d+)月(\d+)日", r"\1/\2", sitekit.fmt_md(r["date"])))     # 「1/20（水）」：スマホの幅に収める
        day = f'<a href="/game/{r["gid"]}/">{day}</a>' if r["gid"] else day
        o = by.get((t["sport"], r["opp"]))
        opp = f'<a href="{o["path"]}">{esc(r["opp"])}</a>' if o else esc(r["opp"])
        cup = "" if r["league"] == t["league"] else f'<small>（{esc(r["league"])}）</small>'
        sec = f'<small>{esc(r["section"])}</small>' if r["section"] and t["sport"] == "soccer" else ""
        return (f'<tr><td>{day}{sec}</td><td class="num">{esc(r["tipoff"])}</td><td>{opp}{cup}</td>'
                f'<td>{"ホーム" if r["home"] else "アウェイ"}{"<small>" + esc(r["venue"]) + "</small>" if r["venue"] else ""}</td></tr>')

    def table(rs: list[dict]) -> str:
        return ('<div class="scroll"><table class="tbl sched"><thead><tr><th>日付</th><th class="num">開始</th><th>相手</th><th>場所・会場</th></tr></thead>'
                f'<tbody>{"".join(tr(r) for r in rs)}</tbody></table></div>')
    head, rest = rows[:SCHEDULE_OPEN], rows[SCHEDULE_OPEN:]
    more = f'<details class="sched-more"><summary>このあとの{len(rest)}試合も見る</summary>{table(rest)}</details>' if rest else ""
    last = sitekit.fmt_md(rows[-1]["date"])
    if t["sport"] == "basket":
        src = "Bリーグ公式の日程から。"
    else:
        src = f'{sitekit.out_link(config.JLEAGUE_SCHEDULE_URL, "Jリーグ公式サイトの日程", "jleague", "team")}から（発表されている節まで）。'
    return (f'<section class="sec" id="schedule"><h2>{esc(t["name"])}の試合日程</h2>'
            f'<p>この先の{len(rows)}試合（{esc(last)}まで）。日付にリンクのある試合は、予報のページがある。</p>{table(head)}{more}'
            f'<p class="sched-cal"><a href="webcal://{config.DOMAIN}{t["path"]}schedule.ics">カレンダーに入れる</a>'
            f'<small>スマホやパソコンのカレンダーに、{esc(t["name"])}の試合日程が入り、変更も届く。'
            f'<a href="{t["path"]}schedule.ics" download>ファイルで保存</a></small></p>'
            f'<p class="note">{src}日時・会場は変わることがある。</p></section>')


STANDING_AROUND = 2      # 順位表の抜き出しで、そのチームの上と下に見せるチームの数


def _window(rows: list[dict], i: int) -> list[dict]:
    """i 番目の行の前後 STANDING_AROUND 行（端では、同じ行数になるようにずらす）。"""
    n = 2 * STANDING_AROUND + 1
    lo = max(0, min(i - STANDING_AROUND, len(rows) - n))
    return rows[lo:lo + n]


def _standing_section(t: dict, data: dict) -> str:
    """チームのページの「順位表」：そのチームの前後だけを抜き出した今の順位表（全部は順位予報のページ）。無ければ空。"""
    by = _by_name(data)

    def link(n: str, me: bool) -> str:
        o = by.get((t["sport"], n))
        return f'<b>{esc(n)}</b>' if me else f'<a href="{o["path"]}">{esc(n)}</a>' if o else esc(n)
    if t["sport"] == "soccer":
        if t["league"] not in season_pages.LEAGUES:
            return ""
        full = season_pages.standings(data["shist"], t["league"], season_pages._before(data))
        i = next((k for k, r in enumerate(full) if r["name"] == t["name"]), None)
        if i is None or not full[i]["p"]:
            return ""
        title, path = f'{t["league"]}の順位表', season_pages.path_of(t["league"])
        head = '<th class="num">順位</th><th>チーム</th><th class="num">勝点</th><th class="num">試合</th><th class="num">勝</th><th class="num">分</th><th class="num">敗</th><th class="num">得失点</th>'
        trs = "".join(f'<tr{" class=me" if r is full[i] else ""}><td class="num">{r["rank"]}</td><td>{link(r["name"], r is full[i])}</td>'
                      f'<td class="num"><b>{r["pts"]}</b></td><td class="num">{r["p"]}</td><td class="num">{r["w"]}</td><td class="num">{r["d"]}</td>'
                      f'<td class="num">{r["l"]}</td><td class="num">{r["gd"]:+d}</td></tr>' for r in _window(full, i))
        n, how = len(full), "勝点・得失点差・総得点の順。くじ公式のくじ結果（90分のスコア）から数えた。"
    else:
        if t["league"] not in bseason_pages.RULES:
            return ""
        allrows = bseason_pages.standings(t["league"], data["bgames"].get(t["league"], []), bseason_pages._before(data))
        mine = next((r for r in allrows if r["key"] == form.norm(t["name"])), None)
        if not mine or not (mine["w"] + mine["l"]):
            return ""
        full = [r for r in allrows if r["div"] == mine["div"]]
        i = full.index(mine)
        title, path = f'{t["league"]} {mine["div"]}の順位表', bseason_pages.path_of(t["league"])
        head = '<th class="num">順位</th><th>チーム</th><th class="num">勝</th><th class="num">敗</th><th class="num">勝率</th><th class="num">得失点</th>'
        trs = "".join(f'<tr{" class=me" if r is mine else ""}><td class="num">{r["div_rank"]}</td><td>{link(r["name"], r is mine)}</td>'
                      f'<td class="num"><b>{r["w"]}</b></td><td class="num">{r["l"]}</td><td class="num">{r["pct"]:.3f}</td>'
                      f'<td class="num">{r["pd"]:+d}</td></tr>' for r in _window(full, i))
        n, how = len(full), "地区の中の順位。Bリーグ公式の試合結果から数えた。"
    part = f'{esc(t["name"])}の前後を抜き出した（{n}チーム中）。' if n > 2 * STANDING_AROUND + 1 else ""
    more = f'<p class="more"><a href="{path}">{esc(t["league"])}の順位表のすべてと順位予報</a></p>' if path else ""
    return (f'<section class="sec" id="standing"><h2>{esc(title)}</h2>'
            f'<div class="scroll"><table class="tbl stand"><thead><tr>{head}</tr></thead><tbody>{trs}</tbody></table></div>'
            f'<p class="note">{part}{how}</p>{more}</section>')


MARGIN_BANDS = [(1, 3), (4, 6), (7, 9), (10, 14), (15, 19), (20, None)]


def _margin_dist(t: dict, data: dict) -> str:
    """そのチームの今季の試合の点差の出方（勝ち・負けごとに、くじの点差の帯で数える。20点差以上はまとめる）。"""
    gs = form.team_games(data["bgames"].get(t["league"], []), t["name"], _before(data))
    if len(gs) < 5:
        return ""
    def cnt(win: bool, lo: int, hi: int | None) -> int:
        return sum(1 for g in gs if (g["margin"] > 0) == win and abs(g["margin"]) >= lo and (hi is None or abs(g["margin"]) <= hi))
    head = "".join(f'<th class="num">{lo}～{hi}</th>' if hi else f'<th class="num">{lo}以上</th>' for lo, hi in MARGIN_BANDS)
    tr = "".join(f'<tr><th>{lab}</th>{"".join(f"<td class=num>{cnt(win, lo, hi)}</td>" for lo, hi in MARGIN_BANDS)}</tr>'
                 for lab, win in (("勝ち", True), ("負け", False)))
    close = sum(1 for g in gs if abs(g["margin"]) <= 3)
    big = sum(1 for g in gs if abs(g["margin"]) >= 15)
    return (f'<section class="sec"><h2>点差の出方</h2><p>今季の{len(gs)}試合のうち、3点差以内の接戦は{close}試合、15点差以上は{big}試合。</p>'
            f'<div class="scroll"><table class="tbl"><thead><tr><th>点差</th>{head}</tr></thead><tbody>{tr}</tbody></table></div>'
            '<p class="note">くじの点差の帯（延長を含めた最終スコア）で数えた。20点差以上はまとめている。</p></section>')


def team_page(t: dict, data: dict) -> dict:
    name, disp = t["name"], _display(t)
    rec = _record(t, data)
    nxt = _next_games(t, data)
    alias = f"（くじでの表記は「{esc(name)}」）" if disp != name else ""
    record = f"今季は{rec['text']}。" if rec["text"] else ""
    lead = (f'{esc(t["league"])}の{esc(disp)}{alias}。{record}'
            f'今季の成績と、このサイトが出した{esc(name)}の試合の予報・結果をまとめている。')
    rest = nxt[1:5]
    sched = _sched_games(t, data)                    # 公式の日程にある、くじの対象の発表の前の試合
    later = (sched if nxt else sched[1:])[:max(0, 5 - len(rest))]
    lines = [_next_line(t, g, data) for g in rest] + [_sched_line(t, x, data) for x in later]
    first = _next_card(t, nxt[0], data) if nxt else _sched_card(t, sched[0], data) if sched else ""
    sched_note = ('<p class="note">くじの対象の発表の前の試合は、Bリーグ公式の日程から出している（日時・会場は変わることがある）。'
                  '「仮」は式だけの目安で、成績には数えない。</p>' if sched and (later or not nxt) else "")
    next_html = ((first + (f'<h3 class="sub">その先の試合</h3><ol class="daylist">{"".join(lines)}</ol>' if lines else "") + sched_note)
                 if first else "<p>くじの対象の試合が発表されると、ここに出す。</p>")
    resume = sitekit.soccer_break(data["games"], data["now"]) if t["league"] in sitekit.J_LEAGUES else None
    if resume:
        jl = sitekit.out_link(config.JLEAGUE_SCHEDULE_URL, "Jリーグ公式サイトの日程", "jleague", "team")
        nf = preview_pages.next_for(data, t["league"], name)
        if nf and not any(g["league"] == t["league"] for g in nxt):        # リーグ戦の次の試合（くじの対象の発表の前）
            opp = nf["away"] if nf["home"] == name else nf["home"]
            li = (f'<li><a href="/preview/">{_md(nf["date"])} {esc(nf.get("tipoff", ""))}　{esc(opp)}'
                  f'（{"ホーム" if nf["home"] == name else "アウェイ"}）・{esc(t["league"])} {esc(nf.get("section", ""))}</a>'
                  '<span class="lr">先出し予報あり</span></li>')
            next_html = (next_html.replace("</ol>", li + "</ol>", 1) if "</ol>" in next_html
                         else (next_html if nxt else "") + f'<ol class="daylist">{li}</ol>')

        next_html = f'<p class="note">Jリーグは冬の中断中です。再開は{sitekit.fmt_md(resume)}から（{jl}）。</p>' + next_html
    rows = list(rec["rows"])
    rk = league_pages.team_rank(t["league"], name, data) if t["sport"] == "basket" else None
    if rk:
        rows.insert(1, ("強さの順位", f"{t['league']} {rk['n']}チーム中 {rk['rank']}位（強さ {rk['rating']:+.1f}）"))
    ss = season_pages.team_summary(data, t["league"], name) if t["sport"] == "soccer" else None
    if ss:
        rows.insert(1, ("今の順位", f"{t['league']} {ss['n']}チーム中 {ss['rank']}位（勝点{ss['pts']}）"))
    bs = bseason_pages.team_summary(data, t["league"], name) if t["sport"] == "basket" else None
    if bs:
        rows.insert(1, ("地区の順位", f"{t['league']} {bs['div']} {bs['rank']}位（{bs['w']}勝{bs['l']}敗）"))
    table = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in rows)
    lp = league_pages.path_of(t["league"]) or season_pages.path_of(t["league"])
    league_link = (f'<a href="{lp}">{esc(t["league"])}の{"強さランキング" if t["sport"] == "basket" else "順位予報"}</a>' if lp else "")
    sx, spath = (ss, season_pages.path_of(t["league"])) if ss else (bs, bseason_pages.path_of(t["league"]))
    season_html = (f'<section class="sec"><h2>シーズンの見通し</h2><p>{esc(sx["text"])}</p>'
                   f'<p class="more"><a href="{spath}">{esc(t["league"])}の順位予報</a>'
                   '<a href="/review/">シーズンの振り返り</a></p></section>' if sx and sx["text"] else "")
    dist = _margin_dist(t, data) if t["sport"] == "basket" else ""
    recent = (f'<ol class="rg">{"".join(f"<li>{x}</li>" for x in _recent_links(t, rec, data))}</ol>' if rec["recent"]
              else "<p>今季の試合の記録はまだ無い。</p>")
    mates = [x for x in teams(data) if x["sport"] == t["sport"] and x["league"] == t["league"] and x["key"] != t["key"]]
    mates_html = "".join(f'<a href="{x["path"]}">{esc(x["name"])}</a>' for x in mates)
    place_short = (f"{ss['rank']}位（{ss['n']}チーム中）" if ss else f"{bs['div']} {bs['rank']}位" if bs else "")
    body = (f'<h1>{esc(disp)}の予報と成績</h1><p class="lead">{lead}</p>{_facts(t, rec, place_short, data)}{follow_btn(t)}'
            f'<section class="sec"><h2>次の試合</h2>{next_html}</section>'
            f'{_schedule_section(t, data)}{_standing_section(t, data)}'
            f'<section class="sec"><h2>AIの予報は{esc(name)}の試合で当たっているか</h2>{_forecast_record(t, data)}</section>'
            f'<section class="sec"><h2>今季の成績</h2><table class="tbl form"><tbody>{table}</tbody></table>'
            f'<h3 class="sub">直近の試合</h3>{recent}<p class="note">{esc(rec["src"])}</p></section>'
            f'{dist}{season_html}'
            f'{sitekit.share_html(t["path"], f"{disp}の試合日程・順位と試合予想", "team")}'
            f'<section class="sec"><h2>{esc(t["league"])}のほかのチーム</h2><p class="teamlinks">{mates_html}</p>'
            f'<p class="more">{league_link}<a href="/teams/">チームの一覧</a><a href="/about/">予報の方法</a><a href="/results/">予報の答え合わせ</a></p></section>')
    sch = _schedule_rows(t, data)
    nxt_text = f"次の試合は{_md(sch[0]['date'])}の{sch[0]['opp']}戦。" if sch else ""
    place = (f"いまの順位は{ss['n']}チーム中{ss['rank']}位。" if ss else f"順位は{bs['div']}{bs['rank']}位。" if bs else "")
    res = _results5(t, data)
    last5 = f"直近5試合は{''.join(f'{res.count(w)}{w}' for w in '勝分敗' if w in res)}。" if len(res) == 5 else ""
    return {"path": t["path"], "title": f"{disp}の試合日程・順位と試合予想（{t['league']}）｜{config.SITE_NAME}",
            "desc": f"{disp}（{t['league']}）の試合日程と順位、試合のAI予想と結果。{record}{place}{last5}{nxt_text}",
            "body": body, "crumbs": [("チームの一覧", "/teams/"), (disp, t["path"])],
            "banner": "team-soccer" if t["sport"] == "soccer" else "team-basket",
            "ld": [{"@type": "SportsTeam", "name": disp, "alternateName": name, "sport": "Soccer" if t["sport"] == "soccer" else "Basketball",
                    "memberOf": {"@type": "SportsOrganization", "name": t["league"]}, "url": f"{config.BASE_URL}{t['path']}"}]}


def _team_card(t: dict, data: dict) -> str:
    """チームの一覧のカード：ユニフォームの絵、くじでの表記と正式名、今季の成績、次の試合、お気に入りの星。
    data-name は、名前での絞り込みに使う（app.js。くじでの表記と正式名をつなげたもの）。"""
    rec = _record(t, data)
    nxt = _next_games(t, data)
    if nxt:
        g = nxt[0]
        home = g["home"] == t["name"]
        n = f'{_md(g["date"])} {esc(g["away"] if home else g["home"])}戦<small>（{"ホーム" if home else "アウェイ"}）</small>'
    else:
        n = "—"
    full = f'<span class="tc-full">{esc(t["full"])}</span>' if t["full"] and t["full"] != t["name"] else ""
    star = ui.fav_btn("team", t["key"], _display(t), t["path"], f'{t["league"]}のチーム')
    return (f'<li class="tcard panel" data-id="team:{esc(t["key"])}" data-name="{esc(t["name"])} {esc(t["full"])}">'
            f'<div class="tc-head">{ui.jersey("h", t["sport"] == "soccer", 40)}'
            f'<a class="tc-name" href="{t["path"]}">{esc(t["name"])}{full}</a>{star}</div>'
            f'<dl class="tc-facts"><div><dt>今季の成績</dt><dd>{esc(rec["text"] or "—")}</dd></div>'
            f'<div><dt>次の試合</dt><dd>{n}</dd></div></dl></li>')


def _team_bar(leagues: list[tuple[str, int]]) -> str:
    """チームの一覧の上の操作：リーグでの絞り込み、お気に入りだけ、名前での絞り込み。スクリプトが動くまでは隠しておく（app.js が出す）。
    動かない環境では、リーグへ飛ぶリンク（.jump）がそのまま残る。"""
    total = sum(n for _, n in leagues)
    pills = (f'<button type="button" data-league-pick="all" aria-pressed="true">すべて<span>{total}</span></button>'
             + "".join(f'<button type="button" data-league-pick="{i}" aria-pressed="false">{esc(lg)}<span>{n}</span></button>'
                       for i, (lg, n) in enumerate(leagues))
             + f'<button type="button" data-league-pick="fav" aria-pressed="false">{ui.ic("star", 17)}応援するチーム</button>')
    return (f'<div class="bar teambar" data-teambar hidden><div class="pills" role="group" aria-label="リーグで絞り込み">{pills}</div>'
            f'<label class="team-find">{ui.ic("search", 18)}<input type="search" autocomplete="off" placeholder="チーム名で絞り込み" '
            'aria-label="チーム名で絞り込み" data-team-find></label></div>'
            '<p class="cards-empty panel" data-teams-empty aria-live="polite" hidden></p>')


def teams_index(data: dict) -> dict:
    by: dict[str, list[dict]] = {}
    for t in teams(data):
        by.setdefault(t["league"], []).append(t)
    secs = []
    resume = sitekit.soccer_break(data["games"], data["now"])
    # ふだんはサッカーが先。Jリーグの中断中は、いま試合のあるバスケを先にする（読む人が探すのは、いま試合のあるチーム）
    soccer_first = not resume
    order = sorted(by, key=lambda lg: ((by[lg][0]["sport"] == "soccer") != soccer_first, _league_key(lg)))
    jump = "".join(f'<a href="#lg-{i}">{esc(lg)}</a>' for i, lg in enumerate(order))
    for i, league in enumerate(order):
        note = ""
        if resume and league in sitekit.J_LEAGUES:
            note = f'<p class="note">Jリーグは冬の中断中です（再開は{sitekit.fmt_md(resume)}から）。</p>'
            resume = None                               # 一覧には1回だけ
        cards = "".join(_team_card(t, data) for t in sorted(by[league], key=lambda x: x["name"]))
        secs.append(f'<section class="tgroup" id="lg-{i}" data-league="{i}"><h2>{esc(league)}<span data-team-count>{len(by[league])}チーム</span></h2>{note}'
                    f'<ul class="tcards">{cards}</ul></section>')
    ranks = "".join(f'<a href="{league_pages.path_of(lg)}">{esc(lg)}の強さランキング</a>' for lg in league_pages.LEAGUES)
    body = ('<h1>チームの一覧</h1><p class="lead">くじの対象の試合に出ているチーム。チームごとに、今季の成績、次の試合の予報、'
            'そのチームの試合の予報がどのくらい当たったかをまとめている。</p>'
            f'<p class="more">{ranks}</p>'
            + (f'<nav class="jump" aria-label="リーグ" data-team-jump>{jump}</nav>' if len(order) > 1 else "")
            + _team_bar([(lg, len(by[lg])) for lg in order]) + "".join(secs))
    return {"path": "/teams/", "title": f"チームの一覧（Jリーグ・Bリーグ）｜{config.SITE_NAME}",
            "desc": "Jリーグ（J1〜J3）とBリーグ（B.PREMIER・B.ONE）のチームごとに、今季の成績と試合のAI予想・結果をまとめたページの一覧。",
            "body": body, "crumbs": [("チームの一覧", "/teams/")], "ld": [], "banner": "teams"}


# ---- 点差とスコアの出方 ----

def basket_dist(bgames: list[dict], options: list[dict], before: str) -> dict:
    """before より前に終わった試合で、点差の16通りがそれぞれ何回出たか。"""
    counts = [0] * len(options)
    n = home = total = 0
    for b in bgames if options else []:
        hs, as_ = b.get("home_score"), b.get("away_score")
        if b.get("state") != "FINAL" or hs is None or as_ is None or not b.get("date") or b["date"] >= before or hs == as_:
            continue
        side, m = ("home" if hs > as_ else "away"), abs(hs - as_)
        for o in options:
            if o["side"] == side and o["lo"] <= m and (o["hi"] is None or m <= o["hi"]):
                counts[o["no"] - 1] += 1
                break
        n += 1
        home += hs > as_
        total += hs + as_
    return {"n": n, "counts": counts, "home_wins": home, "avg_total": round(total / n, 1) if n else None,
            "top": counts.index(max(counts)) + 1 if n else None}


def soccer_dist(shist: dict, league: str, before: str) -> dict:
    """before より前に終わったそのリーグの試合で、スコアの18通りがそれぞれ何回出たか。"""
    gs = sform.finals(shist, before, league)
    counts = [0] * 18
    for g in gs:
        counts[soccer.no_for(g["home_score"], g["away_score"]) - 1] += 1
    n = len(gs)
    return {"n": n, "counts": counts, "wdl": (sum(counts[:7]), sum(counts[14:]), sum(counts[7:14])),
            "home_goals": round(sum(g["home_score"] for g in gs) / n, 2) if n else None,
            "away_goals": round(sum(g["away_score"] for g in gs) / n, 2) if n else None,
            "top": counts.index(max(counts)) + 1 if n else None}


def _pct(a: int, n: int) -> str:
    return f"{a / n * 100:.0f}%" if n else "—"


def _pct1(a: int, n: int) -> str:
    """出方の表の割合（小数1けた。1回だけ出た選択肢が 0% にならないように）。"""
    return f"{a / n * 100:.1f}%" if n else "—"


def shares(parts: list[int]) -> list[int]:
    """全体を分けた数を、合計がちょうど100になる整数の%にする（端数の大きい順に1ずつ足す）。全部0なら全部0。"""
    total = sum(parts)
    if not total:
        return [0] * len(parts)
    raw = [x * 100 / total for x in parts]
    out = [int(x) for x in raw]
    for i in sorted(range(len(parts)), key=lambda i: (-(raw[i] - out[i]), i))[:100 - sum(out)]:
        out[i] += 1
    return out


def _bar(a: int, top: int, cls: str) -> str:
    return f'<span class="dbar {cls}" style="--w:{round(a / top * 100) if top else 0}"></span>'


def _band_label(o: dict) -> str:
    return f"{o['lo']}点差以上" if o["hi"] is None else f"{o['lo']}～{o['hi']}点差"


def data_page(data: dict) -> dict:
    before = _before(data)
    s_secs = []
    for league in sform.LEAGUES:
        d = soccer_dist(data["shist"], league, before)
        if not d["n"]:
            continue
        top = max(d["counts"])
        h, dr, a = shares(list(d["wdl"]))
        rows = "".join(
            f'<tr><td>{esc(soccer.label(no, "ホーム", "アウェイ"))}</td><td class="num">{d["counts"][no - 1]}</td>'
            f'<td class="num">{_pct1(d["counts"][no - 1], d["n"])}</td>'
            f'<td>{_bar(d["counts"][no - 1], top, "h" if no <= 7 else "d" if no >= 15 else "a")}</td></tr>' for no in soccer.DISPLAY)
        s_secs.append(
            f'<h3 class="sub">{esc(league)}</h3><p>{d["n"]}試合。ホームの勝ち{h}%・引き分け{dr}%・アウェイの勝ち{a}%。'
            f'1試合の得点は平均{d["home_goals"] + d["away_goals"]:.2f}点（ホーム{d["home_goals"]:.2f}・アウェイ{d["away_goals"]:.2f}）。'
            f'いちばん多かったのは「{esc(soccer.label(d["top"], "ホーム", "アウェイ"))}」（{_pct1(d["counts"][d["top"] - 1], d["n"])}）。</p>'
            f'<div class="scroll"><table class="tbl dist"><thead><tr><th>選択肢</th><th class="num">回数</th><th class="num">割合</th><th></th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")
    b_secs = []
    opts = data["options"]
    homes = [o for o in opts if o["side"] == "home"]
    for league in ("B.PREMIER", "B.ONE"):
        d = basket_dist(data["bgames"].get(league, []), opts, before) if opts else {"n": 0}
        if not d["n"]:
            continue
        top = max(d["counts"])
        rows = ""
        for o in homes:
            aw = next((x for x in opts if x["side"] == "away" and x["lo"] == o["lo"]), None)
            if not aw:
                continue
            ch, ca = d["counts"][o["no"] - 1], d["counts"][aw["no"] - 1]
            rows += (f'<tr><td>{esc(_band_label(o))}</td><td><span class="dnum">{ch}回（{_pct1(ch, d["n"])}）</span>{_bar(ch, top, "h")}</td>'
                     f'<td><span class="dnum">{ca}回（{_pct1(ca, d["n"])}）</span>{_bar(ca, top, "a")}</td></tr>')
        to = opts[d["top"] - 1]
        b_secs.append(
            f'<h3 class="sub">{esc(league)}</h3><p>{d["n"]}試合。ホームの勝ちは{_pct(d["home_wins"], d["n"])}。両チームの得点の合計は平均{d["avg_total"]}点。'
            f'いちばん多かったのは「{"ホーム" if to["side"] == "home" else "アウェイ"}の勝ち・{esc(_band_label(to))}」（{_pct1(d["counts"][d["top"] - 1], d["n"])}）。</p>'
            f'<div class="scroll"><table class="tbl dist pair"><thead><tr><th>点差</th><th>ホームの勝ち</th><th>アウェイの勝ち</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")
    none = "<p>今季の試合の記録がたまると、ここに出す。</p>"
    body = ('<h1>点差とスコアの出方（今季）</h1><p class="lead">くじの選択肢が、今季の試合でそれぞれ何回出たかをまとめた。'
            'もとは公式に発表された試合のスコアで、集計はこのサイトのもの。オッズ・投票率・払戻金は載せていない。</p>'
            f'<section class="sec"><h2>サッカー：スコアの18通り</h2><p class="note">90分のスコア。スコアはホーム−アウェイの順。'
            f'「4得点以上」はそのチームが4得点以上で勝った試合、「3-3以上」は3得点以上どうしの引き分け。</p>{"".join(s_secs) or none}</section>'
            f'<section class="sec"><h2>バスケ：点差の16通り</h2><p class="note">延長を含めた最終スコアの点差。</p>{"".join(b_secs) or none}</section>'
            '<section class="sec"><h2>この数字の読み方</h2><ul>'
            '<li>ここにあるのは、今季これまでに出た割合だ。これからの試合がこの割合で決まるわけではない。</li>'
            '<li>このサイトの予報は、試合ごとに両チームの成績から確率を計算している（<a href="/about/">予報の方法</a>）。'
            '予報がどのくらい当たっているかは<a href="/accuracy/">予報の確かさ</a>に載せている。</li>'
            '<li>チームごとの成績は<a href="/teams/">チームの一覧</a>から見られる。</li></ul></section>'
            '<section class="sec"><h2>ほかのデータの読みもの</h2><p class="more"><a href="/data/home/">ホームはどれだけ有利か</a>'
            '<a href="/data/draw/">引き分けの出方</a><a href="/data/payout/">払戻の傾向</a><a href="/data/votes/">みんなの投票とAI</a><a href="/review/">シーズンの振り返り</a>'
            '<a href="/season/">順位予報</a></p></section>')
    return {"path": "/data/", "title": f"点差とスコアの出方（今季のBリーグ・Jリーグ）｜{config.SITE_NAME}",
            "desc": "Bリーグの点差16通りとJリーグのスコア18通りが、今季の試合でそれぞれ何回出たかの集計。ホームの勝率、引き分けの割合、平均得点も載せている。",
            "body": body, "crumbs": [("点差とスコアの出方", "/data/")], "banner": "data",
            "ld": [{"@type": "Dataset", "name": "点差とスコアの出方（今季のBリーグ・Jリーグ）",
                    "description": "Bリーグ（B.PREMIER・B.ONE）の点差16通りと、Jリーグ（J1〜J3）の90分のスコア18通りの、今季の出現回数と割合。",
                    "url": f"{config.BASE_URL}/data/", "inLanguage": "ja", "isAccessibleForFree": True,
                    "creator": {"@type": "Organization", "@id": f"{config.BASE_URL}/#org", "name": config.SITE_NAME,
                                "url": f"{config.BASE_URL}/"}}]}


# ---- はじめての方へ ----

FAQ = [
    ("予報はいつ出るのか", "前日の夜（21時台）と当日の朝（8時前）に出す。締切（試合開始の10分前）の20分前より後は、予報を変えない。"),
    ("予報のとおりに買えば当たるのか", "当たるとは限らない。いちばん確率の高い選択肢でも、当たる見込みは1〜2割ほどだ。成績は、外れた試合も含めて全部を載せている。"),
    ("回収率はどのくらいになるのか", "このくじは売上の50%が払戻にあてられるので、買った人全体でならした回収率はおよそ50%になる。このサイトの予報の回収率は、「予報の答え合わせ」に載せている。"),
    ("サッカーで同点のまま90分が終わったら、どうなるのか", "引き分けの選択肢（0-0・1-1・2-2・3得点以上どうし）が当たりになる。延長とPK戦の結果は入らない。"),
    ("バスケで延長になったら、どうなるのか", "延長を含めた最終スコアの点差で決まる。"),
    ("試合が中止になったら、どうなるのか", "そのくじは不成立になり、購入代金は返還される。このサイトの成績では、購入にも払戻にも入れずに、件数だけを数えている。"),
    ("オッズ（払戻倍率）は載っているのか", "載せていない。オッズは販売が終わるまで変わるので、公式サイトで確かめてほしい。"),
    ("だれが予報を作っているのか", "AI（Anthropic社のClaude）が、公式に発表された試合の記録だけを材料にして作っている。作り方は「予報の方法」に書いている。"),
    ("何歳から買えるのか", "19歳以上。19歳未満の人は、法律でスポーツくじを買うことも、ゆずり受けることもできない。"),
]


def twins_intro() -> str:
    """「はじめての方へ」の、案内役のふたごの紹介。名前はキックとダンク（2026-12-11 にユーザーが決めた）。性格は、まだ決まっていない。"""
    pic = twins.img("twins-pair", 220, alt="ふたごのキック（サッカーボールの子。頭に雨つぶ）とダンク（バスケットボールの子。頭に太陽）")
    return ('<section class="sec twins-intro" id="twins"><h2>案内役のふたご：キックとダンク</h2>'
            f'<div class="twins-in">{pic}<div><p>このサイトの案内役は、ふたごのキックとダンクだ。'
            'キックはサッカーボールの子で、頭に雨つぶのしるしがある。ダンクはバスケットボールの子で、頭に太陽のしるしがある。</p>'
            '<p>試合ページの「結果」では、予報が当たるとよろこび、外れるとしょんぼりする。</p>'
            f'<p><a href="{characters.PATH}">キックとダンクのプロフィール（性格・口ぐせ・好きなもの）</a></p></div></div></section>')


def guide_page(data: dict) -> dict:
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in FAQ)
    body = (
        '<h1>はじめての方へ：くじの仕組みと、予報の読み方</h1>'
        f'<p class="lead">{esc(config.SITE_NAME)}は、くじ（WINNER）の対象になっている試合を、AIが予報するサイトだ。'
        'くじの仕組みと、このサイトの数字の読み方をまとめた。</p>'
        f'{twins_intro()}'
        '<section class="sec"><h2>どんなくじか</h2><ul>'
        '<li>1試合の結果を当てるくじで、1口200円。1試合から買える。当たりは1つだけだ。</li>'
        '<li>サッカーは、90分のスコアを18通りから選ぶ（1-0・2-1・1-1 など。延長とPK戦は入らない）。</li>'
        '<li>バスケは、勝つチームと点差を16通りから選ぶ（「ホームが1～3点差で勝つ」など。延長を含めた最終スコアで決まる）。</li></ul></section>'
        '<section class="sec"><h2>払戻の決まり方</h2><ul>'
        '<li>当たったときにもらえる金額は、オッズ（払戻倍率）×購入金額。オッズは売れ方で変わり、販売が終わるまで動く。</li>'
        '<li>売上の50%が払戻にあてられる。買った人全体でならすと、回収率はおよそ50%になる。</li>'
        '<li>当たった人がいない回の分を次に持ち越す仕組み（キャリーオーバー）は無い。</li></ul></section>'
        '<section class="sec"><h2>買える時刻と、買える人</h2><ul>'
        '<li>ネットでの購入は、試合開始の10分前まで。</li>'
        '<li>19歳未満の人は買えない（法律で決まっている）。</li>'
        '<li>試合が中止になると、そのくじは不成立になり、購入代金は返還される。</li>'
        f'<li>購入と正式な結果の確認は、公式サイト（{sitekit.out_link(config.OFFICIAL_URL, config.OFFICIAL_URL, "official", "guide")}）から。</li>'
        f'<li>{sitekit.pr_link(config.TOTO_AFF_URL, "楽天toto", "guide")}でも、ネットで買える（利用登録は無料）。</li>'
        '<li>買える場所と手順は<a href="/howto/">買い方</a>にまとめた。</li></ul></section>'
        '<section class="sec"><h2>このサイトの予報の読み方</h2><ul>'
        '<li><b>確率</b>：選択肢ごとの起きやすさ。全部を足すと100%になる。</li>'
        '<li><b>◎〇▲</b>：確率の高い上位3つ。<b>読みやすさ</b>は、その3つがどのくらい当たりやすそうかの目安で、晴れ・晴れときどきくもり・くもりの天気で表す（晴れがいちばん読みやすい）。バスケは3つの確率の合計、サッカーは両チームの得点の見込みの差で決まる。</li>'
        '<li><b>1万回くり返したら</b>：予報の確率どおりなら、どちらが何回勝つかを数にしたもの。</li>'
        '<li><b>シミュレーション</b>：予報の確率から抽選した1試合の例。実際の試合の結果ではない。</li>'
        '<li><b>答え合わせ</b>：◎〇▲を各200円で買ったものとして、外れた試合も含めて採点している。</li></ul>'
        '<p class="more"><a href="/about/">予報の方法</a><a href="/results/">予報の答え合わせ</a><a href="/accuracy/">予報の確かさ</a>'
        '<a href="/data/">点差とスコアの出方</a><a href="/teams/">チームの一覧</a><a href="/calendar/">くじのある時期</a><a href="/glossary/">用語集</a></p></section>'
        f'<section class="sec"><h2>よくある質問</h2><dl class="faq">{faq}</dl></section>')
    return {"path": "/guide/", "title": f"はじめての方へ：1試合予想くじの仕組みと予報の読み方｜{config.SITE_NAME}",
            "desc": "1口200円・1試合から買える予想くじの仕組み（選択肢、払戻の決まり方、締切、年齢の決まり）と、スコア予報の確率・◎〇▲・読みやすさの読み方。",
            "body": body, "crumbs": [("はじめての方へ", "/guide/")], "banner": "guide",
            "ld": [{"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                                                       for q, a in FAQ]}]}


# ---- 買い方の読みもの ----

RAKUTEN_BANK_WINNER = "https://www.rakuten-bank.co.jp/toto/winner/index.html"
SMBC_WINNER = "https://www.smbc.co.jp/kojin/toto/winner/details.html"
HOWTO_CHECKED = "2026年12月20日"     # 下の事実を出どころのページで確かめた日。変わったら確かめ直して書き換える


def howto_page(data: dict) -> dict:
    """1試合予想くじの買い方（締切・1口の金額・買える場所・当せん金の受け取り方）。事実は出どころのページで確かめたものだけを書く。
    買うことをすすめる書き方はしない（ふたごも出さない）。"""
    official = sitekit.out_link(config.OFFICIAL_URL, "公式サイト（toto-dream.com）", "official", "howto")
    rb = sitekit.out_link(RAKUTEN_BANK_WINNER, "楽天銀行のWINNERの案内", "src", "howto")
    smbc = sitekit.out_link(SMBC_WINNER, "三井住友銀行のWINNERの商品詳細", "src", "howto")
    steps = ["銀行のサイト（アプリ）にログインする", "対象の試合を選ぶ", "くじの種類を選ぶ", "口数を入れてカートに入れる",
             "内容を確かめて暗証番号を入れ、購入する", "代金は口座から引き落とされる", "結果はメールで届き、購入履歴でも確かめられる"]
    body = (
        '<h1>1試合予想くじ（WINNER）の買い方</h1>'
        '<p class="lead">Bリーグ・Jリーグの1試合の結果を当てるくじ（WINNER）の買い方を、締切・金額・買える場所・当せん金の受け取り方に分けてまとめた。'
        f'中身は、{esc(HOWTO_CHECKED)}に銀行の案内のページで確かめたもの。</p>'
        '<section class="sec"><h2>まず知っておくこと</h2><ul>'
        '<li>1口200円で、1試合から買える。</li>'
        '<li>バスケは勝つチームと点差を16通りから、サッカーは90分のスコアを18通りから選ぶ。当たりは1つだけ。</li>'
        '<li>ネットでの販売の締切は、試合開始の10分前まで（変わることがある）。</li>'
        '<li>売上の50%が当せん金にあてられる。払戻の倍率は売れ方で変わり、販売が終わるまで動く。キャリーオーバーは無い。</li>'
        '<li>19歳未満の人は買うことも、人から譲り受けることもできず、払戻金も受け取れない（法律で決まっている）。</li></ul></section>'
        '<section class="sec"><h2>対象の試合</h2><ul>'
        '<li>バスケ：B.PREMIER、B.ONE（それぞれのポストシーズンも）。</li>'
        '<li>サッカー：明治安田Jリーグ、JリーグYBCルヴァンカップ、天皇杯、FUJIFILM SUPER CUP、J1参入プレーオフ。</li></ul>'
        '<p class="note">どの試合が対象かは、販売の数日前に決まる。このサイトは、対象になった試合をすべて予報している。</p></section>'
        '<section class="sec"><h2>買える場所</h2><ul>'
        f'<li>{official}。</li>'
        '<li>くじを扱っている銀行のサイト（楽天銀行、三井住友銀行のSMBCダイレクトなど）。</li>'
        f'<li>{sitekit.pr_link(config.TOTO_AFF_URL, "楽天toto", "howto")}（利用登録は無料）。</li></ul></section>'
        '<section class="sec"><h2>ネットでの買い方の流れ（楽天銀行の例）</h2>'
        f'<ol>{"".join(f"<li>{esc(x)}</li>" for x in steps)}</ol>'
        '<p class="note">楽天銀行の案内では、登録料・手数料はかからない。ほかの売り場の手順は、それぞれの案内で確かめてほしい。</p></section>'
        '<section class="sec"><h2>当せん金の受け取り方</h2>'
        '<p>楽天銀行で買ったくじの当せん金は、口座に自動で振り込まれる。入金は、原則として払戻開始の3営業日後（土・日・祝日を除く）。</p></section>'
        '<section class="sec"><h2>このサイトの予報の使い方</h2>'
        '<p>試合ごとに、16通り（サッカーは18通り）の起きやすさを確率で出している。勝つ確率、いちばん起きやすい点差、読みやすさ（天気）を見て、'
        '選ぶのはご自身で。外れた試合も含めた成績は<a href="/results/">予報の答え合わせ</a>に、予報の作り方は<a href="/about/">予報の方法</a>に書いている。</p>'
        '<p class="more"><a href="/">今日の予報</a><a href="/guide/">はじめての方へ</a><a href="/teams/">チームの一覧</a></p></section>'
        '<section class="sec"><h2>買いすぎないために</h2>'
        '<p>くじは、買った人全体でならすと、払った金額の半分ほどしか戻らない仕組みだ。使う金額は先に決めておき、取り返そうとして買い足さないでほしい。'
        f'困ったときは{sitekit.out_link(config.HELP_URL, "依存症対策全国センターの相談先", "help", "howto")}がある。</p></section>'
        f'<section class="sec"><h2>出どころ</h2><ul><li>{rb}（手順・締切・手数料・受け取り方・払戻の割合）</li>'
        f'<li>{smbc}（対象の試合・選択肢の数・キャリーオーバー・年齢）</li></ul>'
        f'<p class="note">{esc(HOWTO_CHECKED)}に確かめた。くじの決まりが変わったときは、公式サイトの案内が正しい。</p></section>')
    return {"path": "/howto/", "title": f"1試合予想くじ（WINNER）の買い方：締切・1口200円・買える場所・当せん金の受け取り方｜{config.SITE_NAME}",
            "desc": "Bリーグ・Jリーグの1試合予想くじ（WINNER）の買い方。1口200円、ネットの締切は試合開始の10分前、売上の50%が当せん金。買える場所と、ネットでの手順、当せん金の受け取り方。",
            "body": body, "crumbs": [("はじめての方へ", "/guide/"), ("買い方", "/howto/")], "banner": "guide", "ld": []}


# ---- 予報の確かさ ----

BINS = [(0, 29, "〜29%"), (30, 34, "30〜34%"), (35, 39, "35〜39%"), (40, 100, "40%以上")]
FEW = 100       # 採点した試合がこれより少ないうちは「まだ数が少ない」と書く
MIN_BASE = 30   # チームを見ない買い方：同じリーグの試合がこれだけたまってから比べる
BACK_MIN = 5    # サッカーの当てはめ：両チームともこれだけ試合を終えてから数える
CONF_MIN = 30   # 読みやすさの晴れ（自信度 A）とくもり（C）を比べた一文を書くのに要る試合の数（それぞれ）


def accuracy_stats(rows: list[dict], preds: dict) -> dict:
    """結果の出た試合（当せん）で、予報の確率と実際を比べる。
    sum3 は◎〇▲の確率の合計の平均、sum1 は◎の確率の平均、hit3・hit1 は実際に当たった試合の数。bins は合計の大きさごと。"""
    items = []
    for r in rows:
        pred, no = preds.get(r["gid"]), score._int(r.get("win_no"))
        if r.get("status") != "当せん" or not pred or no is None:
            continue
        marks = list(pred["marks"].values())
        items.append((sum(pred["probs"][m - 1] for m in marks), pred["probs"][pred["marks"]["◎"] - 1], no in marks, no == pred["marks"]["◎"]))
    n = len(items)
    bins = []
    for lo, hi, label in BINS:
        xs = [x for x in items if lo <= x[0] <= hi]
        if xs:
            bins.append({"label": label, "n": len(xs), "hits": sum(x[2] for x in xs), "avg": round(sum(x[0] for x in xs) / len(xs), 1)})
    return {"n": n, "hit3": sum(x[2] for x in items), "hit1": sum(x[3] for x in items),
            "sum3": round(sum(x[0] for x in items) / n, 1) if n else None, "sum1": round(sum(x[1] for x in items) / n, 1) if n else None,
            "bins": bins}


def conf_stats(rows: list[dict], preds: dict) -> list[dict]:
    """自信度（A・B・C）ごとの、◎〇▲の確率の合計の平均（avg）と、実際に当たった試合の数（hits）。試合の無い自信度は出さない。
    key は自信度（A・B・C）、label は見せることば（読みやすさ：晴れ・晴れときどきくもり・くもり）。"""
    out = []
    for c in ("A", "B", "C"):
        s = accuracy_stats([r for r in rows if r.get("confidence") == c], preds)
        if s["n"]:
            out.append({"key": c, "label": sitekit.wx_label(c), "n": s["n"], "hits": s["hit3"], "avg": s["sum3"]})
    return out


def naive_top3(counts: list[int]) -> list[int]:
    """出た回数の多い順に3つの番号（同じ回数なら番号の小さいほう）。"""
    return [i + 1 for i in sorted(range(len(counts)), key=lambda i: (-counts[i], i))[:3]]


def _prior_counts(row: dict, data: dict, cache: dict) -> list[int] | None:
    """その試合の日より前の、同じリーグの試合で、選択肢がそれぞれ何回出たか。MIN_BASE 試合に足りなければ None。
    サッカーのカップ戦は、記録のある全部の試合の出方を使う。"""
    soc = sitekit.is_soccer(row)
    key = (soc, row.get("league"), row["date"])
    if key not in cache:
        if soc:
            d = soccer_dist(data["shist"], row["league"] if row.get("league") in sform.LEAGUES else None, row["date"])
        else:
            d = basket_dist(data["bgames"].get(row.get("league"), []), data["options"], row["date"])
        cache[key] = d["counts"] if d["n"] >= MIN_BASE else None
    return cache[key]


def baseline_stats(rows: list[dict], data: dict) -> dict:
    """チームを見ない買い方（同じリーグでその日までにいちばん多く出ていた3つを買う）との比べ。
    n は比べた試合、ai は予報の◎〇▲が当たった数、base はチームを見ない買い方が当たった数。"""
    out, cache = {"n": 0, "ai": 0, "base": 0}, {}
    for r in rows:
        pred, no = data["preds"].get(r["gid"]), score._int(r.get("win_no"))
        if r.get("status") != "当せん" or not pred or no is None:
            continue
        counts = _prior_counts(r, data, cache)
        if counts is None:
            continue
        out["n"] += 1
        out["ai"] += no in pred["marks"].values()
        out["base"] += no in naive_top3(counts)
    return out


def soccer_backtest(shist: dict, before: str, min_games: int = BACK_MIN) -> tuple[list[dict], dict]:
    """サッカーの「データからの目安」を、before より前に終わったリーグ戦（J1〜J3）に当てはめる。
    どの試合も、その試合の日より前の記録だけで計算する。両チームとも min_games 試合以上を終えた試合だけ。
    採点の行と予報と同じ形（rows, preds）で返すので、accuracy_stats・conf_stats にそのまま渡せる。"""
    rows, preds = [], {}
    for gid, g in sorted(shist.items(), key=lambda kv: (kv[1]["date"], kv[0])):
        if (g.get("status") != "当せん" or g.get("league") not in sform.LEAGUES or g["date"] >= before
                or g.get("home_score") is None or g.get("away_score") is None):
            continue
        if min(sform.team_form(shist, g[side], g["date"])["n"] for side in ("home", "away")) < min_games:
            continue
        guide = sform.guide(shist, g)
        probs = soccer.probs(guide["lh0"], guide["la0"])
        marks = forecast.marks_from(probs)
        preds[gid] = {"probs": probs, "marks": marks, "sport": "soccer"}
        rows.append({"gid": gid, "date": g["date"], "league": g["league"], "status": "当せん", "sport": "soccer",
                     "win_no": soccer.no_for(g["home_score"], g["away_score"]), "confidence": soccer.confidence(guide["lh0"], guide["la0"])})
    return rows, preds


def back_returns(rows: list[dict], preds: dict, payouts: dict) -> list[dict]:
    """過去の当てはめの、自信度ごとの回収率（◎〇▲を各200円。払戻はくじの実際の額）。払戻の分かる試合だけを数える。
    {"key", "label", "n", "hits", "stake", "ret"} の並び（key は自信度、label は読みやすさのことば）。試合の無い自信度は出さない。"""
    out = []
    for c in ("A", "B", "C"):
        rs = [r for r in rows if r.get("confidence") == c and payouts.get(r["gid"])]
        if rs:
            hit = [r for r in rs if r["win_no"] in preds[r["gid"]]["marks"].values()]
            out.append({"key": c, "label": sitekit.wx_label(c), "n": len(rs), "hits": len(hit), "stake": 600 * len(rs), "ret": sum(payouts[r["gid"]] for r in hit)})
    return out


def _ret_table(items: list[dict]) -> str:
    trs = "".join(f'<tr><th>{esc(b["label"])}</th><td class="num">{b["n"]}</td><td class="num">{_pct(b["hits"], b["n"])}</td>'
                  f'<td class="num">{b["ret"] / b["stake"] * 100:.1f}%</td></tr>' for b in items)
    return ('<div class="scroll"><table class="tbl stat"><thead><tr><th>読みやすさ</th><th class="num">試合</th>'
            f'<th class="num">的中率</th><th class="num">回収率</th></tr></thead><tbody>{trs}</tbody></table></div>')


def _acc_table(head: str, items: list[dict]) -> str:
    """見込み（◎〇▲の確率の合計の平均）と、実際（◎〇▲のどれかが当たった割合）を並べた表。items は {"label", "n", "hits", "avg"} の並び。"""
    trs = "".join(f'<tr><th>{esc(b["label"])}</th><td class="num">{b["n"]}</td><td class="num">{b["avg"]}%</td>'
                  f'<td class="num">{_pct(b["hits"], b["n"])}（{b["hits"]}試合）</td></tr>' for b in items)
    return (f'<div class="scroll"><table class="tbl stat"><thead><tr><th>{esc(head)}</th><th class="num">試合</th>'
            f'<th class="num">見込み</th><th class="num">実際</th></tr></thead><tbody>{trs}</tbody></table></div>')


def _hit_text(s: dict) -> str:
    return (f'◎〇▲の確率の合計は平均{s["sum3"]}%で、実際にどれかが当たったのは{_pct(s["hit3"], s["n"])}（{s["hit3"]}試合）。'
            f'◎の確率は平均{s["sum1"]}%で、実際に◎が当たったのは{_pct(s["hit1"], s["n"])}（{s["hit1"]}試合）。')


def _by_sport(rows: list[dict]) -> list[tuple[str, list[dict]]]:
    groups = (("バスケ", [r for r in rows if not sitekit.is_soccer(r)]), ("サッカー", [r for r in rows if sitekit.is_soccer(r)]))
    return [(name, rs) for name, rs in groups if rs]


def _acc_section(title: str, s: dict) -> str:
    if not s["n"]:
        return ""
    return f'<h3 class="sub">{esc(title)}（{s["n"]}試合）</h3><p>{_hit_text(s)}</p>{_acc_table("◎〇▲の合計", s["bins"])}'


def _conf_reading(conf: list[dict]) -> str:
    """読みやすさの晴れ（自信度 A）とくもり（C）の当たった割合を比べた一文（どちらも CONF_MIN 試合以上あるときだけ）。"""
    by = {c["key"]: c for c in conf}
    a, c = by.get("A"), by.get("C")
    if not a or not c or min(a["n"], c["n"]) < CONF_MIN:
        return ""
    diff = a["hits"] / a["n"] - c["hits"] / c["n"]
    if diff >= 0.03:
        return "晴れの試合のほうが、くもりの試合よりよく当たっている。"
    if diff <= -0.03:
        return "晴れの試合のほうがよく当たる、という結果にはなっていない。"
    return "読みやすさによる当たりやすさの差は、ほとんど出ていない。"


def _conf_section(rows: list[dict], preds: dict, few: bool) -> str:
    parts = ""
    for name, rs in _by_sport(rows):
        for ver, vs in sitekit.split_by_model(rs, preds):
            conf = conf_stats(vs, preds)
            if conf:
                parts += f'<h3 class="sub">{esc(name)}・{esc(ver)}</h3>{_acc_table("読みやすさ", conf)}'
    return (f'<section class="sec"><h2>読みやすさごとの当たり方</h2><p>読みやすさ（{sitekit.WX_ORDER}）は、バスケは◎〇▲の確率の合計、'
            f'サッカーは両チームの得点の見込みの差で決めている（{sitekit.MODEL2_DAY}に決め方を変え、{sitekit.MODEL3_DAY}と{sitekit.MODEL4_DAY}の試合から式を見直したので、式ごとに分けて載せる）。'
            f'晴れの試合ほどよく当たっていれば、読みやすさは目安になる。</p>{parts or "<p>まだ採点した試合が無い。</p>"}'
            + ('<p class="note">試合が少ないうちは、読みやすさごとの数字は特に大きくぶれる。</p>' if parts and few else "") + "</section>")


def _fav_section(rows: list[dict], data: dict) -> str:
    lis = ""
    for name, rs in _by_sport(rows):
        items = sitekit.fav_items(rs, data["preds"], data["options"])
        if items:
            hits = sum(hit for _, hit in items)
            lis += (f'<li>{esc(name)}：見込みは平均{sum(p for p, _ in items) / len(items):.1f}%。'
                    f'実際に起きたのは{len(items)}試合中{hits}試合（{_pct(hits, len(items))}）。</li>')
    return ('<section class="sec"><h2>勝敗の予報</h2><p>予報でいちばん確率の高かった結果（バスケは勝つチーム、サッカーは勝ち・引き分け・負けの3つ）が、'
            '実際に起きたかを数える。同じ確率で並んだ予報は数えない。</p>'
            f'{f"<ul>{lis}</ul>" if lis else "<p>まだ採点した試合が無い。</p>"}</section>')


def _base_section(rows: list[dict], data: dict) -> str:
    s = baseline_stats(rows, data)
    if s["n"]:
        reading = ("いまのところ、予報のほうが多く当たっている。" if s["ai"] > s["base"] else
                   "いまのところ、予報はチームを見ない買い方より当たっていない。" if s["ai"] < s["base"] else "いまのところ、当たった数は同じだ。")
        if s["n"] < FEW:
            reading += "試合が少ないので、はっきりしたことはまだ言えない。"
        res = (f'<p>比べたのは{s["n"]}試合。予報の◎〇▲が当たったのは{s["ai"]}試合（{_pct(s["ai"], s["n"])}）、'
               f'チームを見ない買い方が当たったのは{s["base"]}試合（{_pct(s["base"], s["n"])}）。{reading}</p>'
               '<p class="note">当たった数だけの比べで、払戻の大きさは入っていない。</p>')
    else:
        res = "<p>比べられる試合がまだ無い。</p>"
    return ('<section class="sec"><h2>チームを見ない買い方との比べ</h2><p>予報に意味があるかを確かめるために、チームを見ない買い方と比べる。'
            f'比べる相手は、同じリーグでその日までにいちばん多く出ていた3つの選択肢を、どの試合でも買うやり方だ'
            f'（同じリーグの試合が{MIN_BASE}試合たまってから数える。サッカーのカップ戦は、記録のある全部の試合の出方を使う）。</p>{res}'
            '<p class="note">どの選択肢がよく出ているかは<a href="/data/">点差とスコアの出方</a>に載せている。</p></section>')


def _back_section(data: dict) -> str:
    if "_soccer_back" not in data:
        data["_soccer_back"] = soccer_backtest(data["shist"], _before(data))
    rows, preds = data["_soccer_back"]
    s = accuracy_stats(rows, preds)
    if s["n"]:
        conf = conf_stats(rows, preds)
        reading = _conf_reading(conf)
        res = (f'<p>当てはめたのは{s["n"]}試合。{_hit_text(s)}</p>{_acc_table("読みやすさ", conf)}'
               + (f"<p>{reading}読みやすさは両チームの得点の見込みの差で決めていて、見込み（◎〇▲の確率の合計）は読みやすさによらずほぼ同じになる。</p>" if reading else ""))
        rets = back_returns(rows, preds, data.get("payouts") or {})
        if rets:
            res += ('<h3 class="sub">読みやすさごとの回収率（過去の当てはめ）</h3><p>同じ試合で、◎〇▲を各200円で買っていたらどうなったか。'
                    f'払戻は、くじの実際の払戻金で計算した。</p>{_ret_table(rets)}'
                    '<p class="note">どの読みやすさでも回収率は100%を下回っている。読みやすさは「当たりやすさの目安」で、晴れでも買えば得をするという意味ではない。'
                    '読みやすさの決め方は、この当てはめの結果を見て決めたので、これからの試合では差が小さくなることがある。</p>')
    else:
        res = "<p>当てはめられる試合がまだ無い。</p>"
    return ('<section class="sec"><h2>サッカー：過去の試合への当てはめ</h2><p>サッカーの予報は2026年12月に始めた。'
            '予報のもとになる「データからの目安」（両チームの今季の得点と失点から計算した数字）が当てになるかを、'
            '今季のリーグ戦（J1〜J3）の終わった試合に当てはめて確かめている。使うのは、その試合より前の記録だけ。'
            f'両チームとも{BACK_MIN}試合以上を終えた試合を数える。AIの予報そのものではなく、計算の土台の確かめだ。</p>{res}</section>')


def accuracy_page(data: dict) -> dict:
    rows = [r for r in data["ledger"].values() if r["date"] >= config.STATS_FROM]
    preds = data["preds"]
    allp = accuracy_stats(rows, preds)
    if allp["n"]:
        few = "まだ数が少ないので、数字は大きくぶれる。試合がたまるほど、確かな比べ方になる。" if allp["n"] < FEW else ""
        main = (f'<p>採点した試合は{allp["n"]}試合。{few}見込みと実際が近いほど、予報の確率は当てになる。'
                '見込みより実際がずっと低ければ、予報は自信を持ちすぎている。</p>'
                + "".join(_acc_section(name, accuracy_stats(rs, preds)) for name, rs in _by_sport(rows)))
    else:
        main = "<p>まだ採点した試合が無い。最初の試合が終わると、ここに出す。</p>"
    body = ('<h1>予報の確かさ</h1><p class="lead">予報の確率は、実際の結果と合っているか。'
            '「30%と言った出来事が、だいたい10回に3回起きているか」を、採点した全部の試合で確かめる。</p>'
            f'<section class="sec"><h2>◎〇▲の確率と、実際に当たった割合</h2>{main}'
            '<p class="more"><a href="/results/">予報の答え合わせ（回収率）</a><a href="/strategy/">買い方別の回収率</a></p></section>'
            f"{_conf_section(rows, preds, allp['n'] < FEW)}{_fav_section(rows, data)}{_base_section(rows, data)}{_back_section(data)}"
            '<section class="sec"><h2>確かめ方</h2><ul>'
            '<li>数えるのは、くじの結果が出た試合だけ（試合中止で不成立になった試合は入れない）。</li>'
            '<li>予報は、締切の時点の内容で採点する。締切のあとに書き換えた予報は使わない。</li>'
            '<li>表の「見込み」は◎〇▲の確率の合計の平均、「実際」は◎〇▲のどれかが当たった試合の割合。2つが近いほど、確率は当てになる。</li>'
            '<li>確率の計算のしかたは<a href="/about/">予報の方法</a>に、選択肢ごとの今季の出方は<a href="/data/">点差とスコアの出方</a>に書いている。</li></ul></section>')
    return {"path": "/accuracy/", "title": f"予報の確かさ（確率は実際と合っているか）｜{config.SITE_NAME}",
            "desc": "スコア予報の確率が実際の結果と合っているかの検証。◎〇▲の確率の合計や読みやすさごとに、実際に当たった割合を、外れた試合も含めて載せている。",
            "body": body, "crumbs": [("予報の確かさ", "/accuracy/")], "ld": [], "banner": "accuracy"}


def all_pages(data: dict) -> list[dict]:
    """入口のページを全部（build.py が書き出す）。"banner" は見出し画像の役目の名前（site/assets/img/ban-<名前>.jpg。build.py が見出しの下に出す）。"""
    leagues = [p for lg in league_pages.LEAGUES if (p := league_pages.league_page(lg, data, basket_team_path(data)))]
    return ([teams_index(data), data_page(data), guide_page(data), howto_page(data), accuracy_page(data), characters.page()] + leagues + week_pages.pages(data)
            + [team_page(t, data) for t in teams(data)])
