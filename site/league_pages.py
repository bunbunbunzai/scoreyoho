"""リーグのページ（Bリーグ）：予報の式が毎日計算している「強さの指標」の順位、今後の試合の予報、そのリーグの答え合わせ。

ここは中身（題名・本文・説明・パンくず・構造化データ）を作って返すだけ。ページの枠と書き出しは build.py がする。
強さの指標は form.ratings（点差の目安のもと）。どのチームも、ページを作る日までに終わった試合だけから計算する。
"""
from __future__ import annotations

import html
from datetime import datetime, timedelta

import config
import form
import score
import sitekit
from teams import norm

# Bリーグだけ（サッカーの予報の式は強さの指標を使わない）。キーはパスの名前。
LEAGUES = {"B.PREMIER": "b-premier", "B.ONE": "b-one"}
WEEK = 7


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def path_of(league: str) -> str | None:
    slug = LEAGUES.get(league)
    return f"/league/{slug}/" if slug else None


def _before(data: dict) -> str:
    return (data["now"] + timedelta(days=1)).strftime("%Y%m%d")


def _back(ymd: str, days: int) -> str:
    return (datetime.strptime(ymd, "%Y%m%d") - timedelta(days=days)).strftime("%Y%m%d")


def table(league: str, data: dict) -> list[dict] | None:
    """強さの順位（強い順）。[{rank, name, rating, prev_rank, form}]。強さを出せないとき（試合が少ない）は None。"""
    cache = data.setdefault("_league_table", {})
    if league in cache:
        return cache[league]
    bg = data["bgames"].get(league, [])
    before = _before(data)
    r = form.ratings(bg, before)
    if r is None:
        cache[league] = None
        return None
    prev = form.ratings(bg, _back(before, WEEK))
    prev_rank = ({t: i + 1 for i, (t, _) in enumerate(sorted(prev["teams"].items(), key=lambda kv: -kv[1]))} if prev else {})
    names = {}
    for b in bg:                                 # 表示名は、新しい試合の表記を使う
        for side in ("home", "away"):
            names[norm(b[side])] = b[side]
    rows = []
    for i, (t, v) in enumerate(sorted(r["teams"].items(), key=lambda kv: -kv[1])):
        disp = names.get(t, t)
        rows.append({"rank": i + 1, "name": disp, "key": t, "rating": v, "prev_rank": prev_rank.get(t),
                     "form": form.team_form(bg, disp, before)})
    cache[league] = {"rows": rows, "hca": r["hca"], "asof": form.last_final_date(bg, before)}
    return cache[league]


def team_rank(league: str, name: str, data: dict) -> dict | None:
    """そのチームの強さの順位 {rank, n, rating}。無ければ None。"""
    t = table(league, data)
    if not t:
        return None
    row = next((x for x in t["rows"] if x["key"] == norm(name)), None)
    return {"rank": row["rank"], "n": len(t["rows"]), "rating": row["rating"]} if row else None


def _move(row: dict) -> str:
    p = row["prev_rank"]
    if p is None:
        return "—"
    d = p - row["rank"]
    if d > 0:
        return f'<span class="rank-up">↑{d}</span>'
    if d < 0:
        return f'<span class="rank-down">↓{-d}</span>'
    return "→"


def _upcoming(league: str, data: dict, team_path) -> str:
    gs = sorted((g for gs in data["games"].values() for g in gs.values()
                 if g["league"] == league and not sitekit.deadline_passed(g, data["now"])),
                key=lambda g: (g["date"], g["tipoff"], g["gid"]))
    if not gs:
        return "<p>くじの対象の試合が発表されると、ここに出す（試合のある日の2日ほど前）。</p>"
    lis = []
    for g in gs[:20]:
        pred = data["preds"].get(g["gid"])
        head = f'{sitekit.fmt_md(g["date"])} {esc(g["tipoff"])}　{esc(g["home"])} vs {esc(g["away"])}'
        if pred:
            h, a = sitekit.win_pct(pred, data["options"])
            lis.append(f'<li><a href="/game/{g["gid"]}/">{head}</a><span class="lr">勝つ確率 {esc(g["home"])} {h}%・{esc(g["away"])} {a}%</span></li>')
        else:
            lis.append(f'<li><a href="/game/{g["gid"]}/">{head}</a><span class="lr">予報待ち</span></li>')
    return f'<ol class="daylist">{"".join(lis)}</ol>'


def _record(league: str, data: dict) -> str:
    rows = [r for r in data["ledger"].values() if r.get("league") == league]
    s = score.summary(rows, score.DEFAULT, config.STATS_FROM)
    if not s["games"]:
        return "<p>このリーグの予報は、まだ採点したものが無い。</p>"
    return (f'<p>{sitekit.fmt_ymd(config.STATS_FROM)}からの{s["games"]}試合で、◎〇▲のどれかが当たったのは{s["hits"]}試合'
            f'（{sitekit.rate(s["hits"], s["games"])}）、◎は{s["hit_honmei"]}試合。◎〇▲を各200円で買ったとすると、回収率は'
            f'{sitekit.roi_text(s["stake"], s["ret"])}。</p>'
            '<p class="note">外れた試合も含めて全部数えている。くわしくは<a href="/results/">予報の答え合わせ</a>。</p>')


def league_page(league: str, data: dict, team_path) -> dict | None:
    """team_path(league, name) はそのチームのページのパス（無ければ None）。"""
    path = path_of(league)
    t = table(league, data)
    if not path:
        return None
    asof = t["asof"] if t else None
    md = sitekit.fmt_md(asof) if asof else ""
    if t:
        trs = []
        for row in t["rows"]:
            f = row["form"]
            p = team_path(league, row["name"])
            name = f'<a href="{p}">{esc(row["name"])}</a>' if p else esc(row["name"])
            rec = f"{f['w']}勝{f['l']}敗" if f["n"] else "—"
            mg = "—" if f["margin"] is None else f"{f['margin']:+.1f}"
            trs.append(f'<tr><td class="num">{row["rank"]}</td><td>{name}</td><td class="num">{row["rating"]:+.1f}</td>'
                       f'<td class="num">{_move(row)}</td><td>{rec}</td><td class="num">{mg}</td></tr>')
        top = t["rows"][0]
        rank_html = (f'<p>いちばん強いと見ているのは<b>{esc(top["name"])}</b>（{top["rating"]:+.1f}）。'
                     f'ホームの有利さは、このリーグでは{t["hca"]:+.1f}点と見ている。</p>'
                     '<div class="scroll"><table class="tbl rank"><thead><tr><th class="num">順位</th><th>チーム</th>'
                     '<th class="num">強さ</th><th class="num">1週間前から</th><th>今季</th><th class="num">平均の点差</th></tr></thead>'
                     f'<tbody>{"".join(trs)}</tbody></table></div>'
                     '<p class="note">強さは、平均的なチームと中立の場所で戦ったときに、何点差で勝つと見込むか（マイナスは負ける見込み）。'
                     '今季の全試合の点差を、相手の強さとホームの有利さを入れて説明するように決めている。新しい試合ほど重く見る（25日で重みが半分）。'
                     f'試合のスコア予報の「点差の見込み」は、この強さから「ホームの有利さ＋ホームの強さ−アウェイの強さ」で出している。'
                     f'Bリーグ公式の試合結果から（{esc(md)}の試合まで）。</p>')
    else:
        rank_html = "<p>今季の試合がまだ少ないので、強さの順位は出していない。</p>"
    others = "".join(f'<a href="{path_of(lg)}">{esc(lg)}の強さランキング</a>' for lg in LEAGUES if lg != league)
    when = f"（{md}時点）" if md else ""
    body = (f'<h1>{esc(league)}の予想と強さランキング</h1>'
            f'<p class="lead">{esc(league)}の全チームを、このサイトの予報の式が毎日計算している「強さ」の順に並べた{esc(when)}。'
            '試合のスコア予報は、この強さをもとにしている。今後の試合の予報と、このリーグの予報の答え合わせもまとめた。</p>'
            f'<section class="sec"><h2>強さランキング</h2>{rank_html}'
            f'<p class="more"><a href="/season/{LEAGUES[league]}/">{esc(league)}の順位予報（地区優勝・プレーオフの確率）</a></p></section>'
            f'<section class="sec"><h2>今後の試合の予報</h2>{_upcoming(league, data, team_path)}</section>'
            f'<section class="sec"><h2>このリーグの予報の答え合わせ</h2>{_record(league, data)}</section>'
            f'{sitekit.share_html(path, f"{league}の強さランキング{when}", "league")}'
            f'<p class="more">{others}<a href="/teams/">チームの一覧</a><a href="/about/">予報の方法</a><a href="/results/">予報の答え合わせ</a></p>')
    top_txt = f"いま1位は{t['rows'][0]['name']}。" if t else ""
    return {"path": path, "title": f"{league}の予想と強さランキング{when}｜{config.SITE_NAME}",
            "desc": f"{league}の全チームの強さランキング（AIのスコア予報のもとにしている指標。毎日更新）{when}。{top_txt}今後の試合の勝つ確率と、予報の答え合わせ。",
            "body": body, "crumbs": [("チームの一覧", "/teams/"), (f"{league}の強さランキング", path)], "banner": "teams",
            "ld": [{"@type": "CollectionPage", "url": f"{config.BASE_URL}{path}", "name": f"{league}の予想と強さランキング",
                    "inLanguage": "ja", "isPartOf": {"@id": f"{config.BASE_URL}/#site"},
                    "about": {"@type": "SportsOrganization", "name": league}}]}
