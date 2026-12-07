"""入口のページの中身：チームのページと一覧、点差とスコアの出方、はじめての方へ、予報の確かさ。

ここは中身（題名・本文・説明・パンくず・構造化データ）を作って返すだけ。ページの枠と書き出しは build.py がする。
どのページも、このサイトの予報・採点と、今季の試合結果の集計を中心に置く（オッズ・投票率・払戻金の表は載せない）。
"""
from __future__ import annotations

import html
from datetime import timedelta

import config
import form
import score
import sform
import sitekit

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
                if not tid:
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


def team_links(data: dict, g: dict) -> str:
    """試合ページに置く、両チームのページへのリンク。"""
    links = "".join(f'<a href="{p}">{esc(g[side])}の予報と成績</a>' for side in ("home", "away") if (p := team_path(data, g, side)))
    return f'<p class="more">{links}</p>' if links else ""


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
        return {"text": f"{f['w']}勝{f['d']}分{f['l']}敗" if f["n"] else "", "rows": rows, "recent": recent, "src": src, "n": f["n"]}
    bg = data["bgames"].get(t["league"], [])
    f = form.team_form(bg, t["name"], before)
    sign = lambda x: "—" if x is None else f"{x:+.1f}"          # noqa: E731
    num1 = lambda x: "—" if x is None else f"{x:.1f}"           # noqa: E731
    rows = [("今季", f"{f['w']}勝{f['l']}敗" if f["n"] else "試合なし"), ("ホーム", f"{f['home_w']}勝{f['home_l']}敗"),
            ("アウェイ", f"{f['away_w']}勝{f['away_l']}敗"), ("1試合平均の得点", num1(f["pf"])), ("1試合平均の失点", num1(f["pa"])),
            ("平均の点差", sign(f["margin"])), ("直近5試合の点差", sign(f["margin5"]))]
    recent = [f'{_md(x["date"])} {"○" if x["margin"] > 0 else "●"} {x["pf"]}-{x["pa"]} {x["opp"]}（{"ホーム" if x["home"] else "アウェイ"}）'
              for x in f["last10"]]
    last = form.last_final_date(bg, before)
    src = "Bリーグ公式の試合結果から" + (f"（{_md(last)}の試合まで）。" if last else "。")
    return {"text": f"{f['w']}勝{f['l']}敗" if f["n"] else "", "rows": rows, "recent": recent, "src": src, "n": f["n"]}


def _team_games(t: dict, data: dict) -> list[dict]:
    """くじの対象の、そのチームの試合（古い順）。"""
    out = [g for gs in data["games"].values() for g in gs.values() if _sport(g) == t["sport"] and t["name"] in (g["home"], g["away"])]
    return sorted(out, key=lambda g: (g["date"], g["tipoff"], g["gid"]))


def _next_games(t: dict, data: dict) -> list[dict]:
    return [g for g in _team_games(t, data) if not sitekit.deadline_passed(g, data["now"])]


def _next_line(t: dict, g: dict, data: dict) -> str:
    home = g["home"] == t["name"]
    opp = g["away"] if home else g["home"]
    pred = data["preds"].get(g["gid"])
    head = f'{_md(g["date"])} {esc(g["tipoff"])}　{esc(opp)}（{"ホーム" if home else "アウェイ"}）・{esc(g["league"])}'
    if not pred:
        return f'<li><a href="/day/{g["date"]}/">{head}</a><span class="lr">予報待ち</span></li>'
    no = pred["marks"]["◎"]
    pick = f'◎ {esc(sitekit.olabel(pred, no, data["options"], g["home"], g["away"]))}（{pred["probs"][no - 1]}%）'
    return f'<li><a href="/game/{g["gid"]}/">{head}</a><span class="lr">{pick}</span></li>'


def _forecast_record(t: dict, data: dict) -> str:
    rows = [r for r in data["ledger"].values() if (("soccer" if sitekit.is_soccer(r) else "basket") == t["sport"])
            and t["name"] in (r["home"], r["away"]) and r["date"] >= config.STATS_FROM]
    done = [r for r in rows if r.get("status") in ("当せん", "特払") and score.stake_return(r) is not None]
    if not done:
        return '<p>このチームの試合の予報は、まだ採点したものが無い。</p>'
    hits = sum(1 for r in done if score.stake_return(r)[1] > 0)
    done.sort(key=lambda r: (r["date"], r["gid"]), reverse=True)
    lis = "".join(
        f'<li><a href="/game/{r["gid"]}/">{_md(r["date"])} {esc(r["home"])} vs {esc(r["away"])}</a>'
        f'<span class="lr">{esc(r["home_score"])}-{esc(r["away_score"])} {esc(sitekit.hit_text(r))}</span></li>' for r in done[:10])
    return (f'<p>予報した{len(done)}試合のうち、◎〇▲のどれかが当たったのは{hits}試合。新しい順に{min(len(done), 10)}試合を並べる。</p>'
            f'<ol class="daylist">{lis}</ol>')


def team_page(t: dict, data: dict) -> dict:
    name, disp = t["name"], _display(t)
    rec = _record(t, data)
    nxt = _next_games(t, data)
    alias = f"（くじでの表記は「{esc(name)}」）" if disp != name else ""
    record = f"今季は{rec['text']}。" if rec["text"] else ""
    lead = (f'{esc(t["league"])}の{esc(disp)}{alias}。{record}'
            f'今季の成績と、このサイトが出した{esc(name)}の試合の予報・結果をまとめている。')
    next_html = (f'<ol class="daylist">{"".join(_next_line(t, g, data) for g in nxt[:5])}</ol>' if nxt
                 else "<p>くじの対象の試合が発表されると、ここに出す。</p>")
    table = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in rec["rows"])
    recent = (f'<ol class="rg">{"".join(f"<li>{esc(x)}</li>" for x in rec["recent"])}</ol>' if rec["recent"]
              else "<p>今季の試合の記録はまだ無い。</p>")
    mates = [x for x in teams(data) if x["sport"] == t["sport"] and x["league"] == t["league"] and x["key"] != t["key"]]
    mates_html = "".join(f'<a href="{x["path"]}">{esc(x["name"])}</a>' for x in mates)
    body = (f'<h1>{esc(disp)}の予報と成績</h1><p class="lead">{lead}</p>'
            f'<section class="sec"><h2>次の試合</h2>{next_html}</section>'
            f'<section class="sec"><h2>今季の成績</h2><table class="tbl form"><tbody>{table}</tbody></table>'
            f'<h3 class="sub">直近の試合</h3>{recent}<p class="note">{esc(rec["src"])}</p></section>'
            f'<section class="sec"><h2>このチームの試合の予報</h2>{_forecast_record(t, data)}</section>'
            f'<section class="sec"><h2>{esc(t["league"])}のほかのチーム</h2><p class="teamlinks">{mates_html}</p>'
            '<p class="more"><a href="/teams/">チームの一覧</a><a href="/about/">予報の方法</a><a href="/results/">予報の答え合わせ</a></p></section>')
    nxt_text = f"次の試合は{_md(nxt[0]['date'])}の{nxt[0]['away'] if nxt[0]['home'] == name else nxt[0]['home']}戦。" if nxt else ""
    return {"path": t["path"], "title": f"{disp}の試合予想と今季の成績（{t['league']}）｜{config.SITE_NAME}",
            "desc": f"{disp}（{t['league']}）の試合のAI予想と結果。{record}{nxt_text}",
            "body": body, "crumbs": [("チームの一覧", "/teams/"), (disp, t["path"])],
            "ld": [{"@type": "SportsTeam", "name": disp, "alternateName": name, "sport": "Soccer" if t["sport"] == "soccer" else "Basketball",
                    "memberOf": {"@type": "SportsOrganization", "name": t["league"]}, "url": f"{config.BASE_URL}{t['path']}"}]}


def teams_index(data: dict) -> dict:
    by: dict[str, list[dict]] = {}
    for t in teams(data):
        by.setdefault(t["league"], []).append(t)
    secs = []
    for league in sorted(by, key=lambda lg: (by[lg][0]["sport"] != "soccer", _league_key(lg))):
        trs = []
        for t in sorted(by[league], key=lambda x: x["name"]):
            rec = _record(t, data)
            nxt = _next_games(t, data)
            n = (f'{_md(nxt[0]["date"])} {esc(nxt[0]["away"] if nxt[0]["home"] == t["name"] else nxt[0]["home"])}戦' if nxt else "—")
            full = f'<span class="sub-name">{esc(t["full"])}</span>' if t["full"] and t["full"] != t["name"] else ""
            trs.append(f'<tr><td><a href="{t["path"]}">{esc(t["name"])}</a>{full}</td><td>{esc(rec["text"] or "—")}</td><td>{n}</td></tr>')
        secs.append(f'<section class="sec"><h2>{esc(league)}</h2><div class="scroll"><table class="tbl"><thead><tr><th>チーム</th>'
                    f'<th>今季の成績</th><th>次の試合</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div></section>')
    body = ('<h1>チームの一覧</h1><p class="lead">くじの対象の試合に出ているチーム。チームごとに、今季の成績、次の試合の予報、'
            'そのチームの試合の予報がどのくらい当たったかをまとめている。</p>' + "".join(secs))
    return {"path": "/teams/", "title": f"チームの一覧（Jリーグ・Bリーグ）｜{config.SITE_NAME}",
            "desc": "Jリーグ（J1〜J3）とBリーグ（B.PREMIER・B.ONE）のチームごとに、今季の成績と試合のAI予想・結果をまとめたページの一覧。",
            "body": body, "crumbs": [("チームの一覧", "/teams/")], "ld": []}


def all_pages(data: dict) -> list[dict]:
    """入口のページを全部（build.py が書き出す）。"""
    return [teams_index(data)] + [team_page(t, data) for t in teams(data)]
