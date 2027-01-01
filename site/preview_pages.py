"""先出し予報（/preview/）：くじの対象として発表される前の試合を、日程が出た時点で、予報と同じ式の数だけで予報する。

日程の発表の日や、中断明けの節の前は「開幕戦 予想」「第◯節 予想」と探す人が多いのに、くじの対象の試合は販売の数日前まで決まらない。
そこで、リーグの日程（data/fixtures/*.json）にある試合を、くじの対象になる前から、式の数（データからの目安）だけで出しておく。
くじの対象になったら、その試合のページ（AIの見立てつき）へ案内する。

日程のファイルは1リーグ1つ。中身は試合の並び：
  {"date": "20270213", "tipoff": "14:00", "league": "J1リーグ", "section": "第21節", "home": "東京V", "away": "浦和", "venue": "国立"}
チーム名は、くじの表記（data/soccer/hist.json・Bリーグの試合結果と同じ）にそろえておく（日程を取るスクリプトがそろえる）。
ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import html
import json
from datetime import timedelta
from pathlib import Path

import config
import forecast
import form
import sitekit
import soccer
import sform
from teams import norm

DAYS_AHEAD = 120       # 今日からこの日数先までの試合を出す（中断明けの節も入るように）
MAX_DAYS = 3           # 出す試合日の数（リーグごと。だいたい次の節）


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def load(root: Path) -> list[dict]:
    out = []
    for p in sorted((root / "data" / "fixtures").glob("*.json")):
        try:
            xs = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out += [x for x in xs if isinstance(x, dict) and {"date", "league", "home", "away"} <= set(x)]
    return out


def _winner_gid(fx: dict, data: dict) -> str | None:
    """その試合がくじの対象として発表済みなら、その試合の番号。"""
    for g in (data["games"].get(fx["date"]) or {}).values():
        if norm(g["home"]) == norm(fx["home"]) and norm(g["away"]) == norm(fx["away"]):
            return g["gid"]
    return None


def _winner_done(fx: dict, data: dict) -> bool:
    """くじの対象として発表され、もう締切を過ぎた試合（先出しの役目は終わり）。"""
    gid = _winner_gid(fx, data)
    g = (data["games"].get(fx["date"]) or {}).get(gid) if gid else None
    return bool(g and sitekit.deadline_passed(g, data["now"]))


def next_for(data: dict, league: str, name: str) -> dict | None:
    """そのチームの、日程に出ている次の試合（くじの対象の発表の前でも）。"""
    today = data["now"].strftime("%Y%m%d")
    xs = sorted((x for x in data.get("fixtures", []) if x["league"] == league and x["date"] >= today and name in (x["home"], x["away"])),
                key=lambda x: (x["date"], x.get("tipoff", "")))
    return xs[0] if xs else None


def predict(fx: dict, data: dict) -> dict | None:
    """式の数だけの予報（AIの見立ては入らない）。サッカーは lh・la、バスケは mu・sigma。"""
    if fx["league"] not in ("B.PREMIER", "B.ONE"):
        g = sform.guide(data["shist"], {"date": fx["date"], "home": fx["home"], "away": fx["away"]})
        return forecast.finalize({"lh": g["lh0"], "la": g["la0"], "sport": "soccer", "model": forecast.MODEL}, [], {"sport": "soccer"})
    bg = data["bgames"].get(fx["league"], [])
    if not bg or not data["options"]:
        return None
    mu = form.rating_guide(bg, fx["home"], fx["away"], fx["date"])
    return forecast.finalize({"mu": mu, "sigma": form.sigma_guide(bg, fx["date"]), "model": forecast.MODEL}, data["options"])


def upcoming(data: dict) -> list[dict]:
    """これからの試合（今日から DAYS_AHEAD 日先まで、リーグごとに近い順で MAX_DAYS 日分）。"""
    today = data["now"].strftime("%Y%m%d")
    until = (data["now"] + timedelta(days=DAYS_AHEAD)).strftime("%Y%m%d")
    fx = sorted((x for x in data.get("fixtures", []) if today <= x["date"] <= until and not _winner_done(x, data)),
                key=lambda x: (x["date"], x.get("tipoff", ""), x["home"]))
    days: dict[str, list[str]] = {}
    out = []
    for x in fx:
        ds = days.setdefault(x["league"], [])
        if x["date"] not in ds:
            if len(ds) >= MAX_DAYS:
                continue
            ds.append(x["date"])
        out.append(x)
    return out


def _row(x: dict, data: dict, team_path) -> str:
    pred = predict(x, data)
    gid = _winner_gid(x, data)
    link = lambda n: f'<a href="{team_path(x, n)}">{esc(n)}</a>' if team_path and team_path(x, n) else esc(n)   # noqa: E731
    head = f'{esc(x.get("tipoff", ""))} {link(x["home"])} vs {link(x["away"])}'
    if not pred:
        p = "—"
    elif pred.get("sport") == "soccer":
        h, d, a = soccer.wdl(pred["probs"])
        no = pred["marks"]["◎"]
        p = (f'{esc(x["home"])} {h}%・引き分け {d}%・{esc(x["away"])} {a}%'
             f'<br><span class="note">いちばん起きやすいスコア：{esc(soccer.label(no, x["home"], x["away"]))}（{pred["probs"][no - 1]}%）</span>')
    else:
        h, a = sitekit.win_pct(pred, data["options"])
        p = f'{esc(x["home"])} {h}%・{esc(x["away"])} {a}%<br><span class="note">点差の見込み：{esc(x["home"])}から見て{pred["mu"]:+.1f}点</span>'
    tail = (f'<a href="/game/{gid}/">くじの対象。AIの予報を見る</a>' if gid else '<span class="note">くじの対象の発表待ち</span>')
    return f'<tr><td>{head}</td><td>{p}</td><td>{tail}</td></tr>'


def page(data: dict, team_path=None) -> dict:
    xs = upcoming(data)
    secs = []
    by: dict[tuple[str, str], list[dict]] = {}
    for x in xs:
        by.setdefault((x["league"], x["date"]), []).append(x)
    for (lg, d), rs in sorted(by.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        sec = rs[0].get("section", "")
        rows = "".join(_row(x, data, team_path) for x in rs)
        secs.append(f'<section class="sec"><h2>{esc(sitekit.fmt_md(d))} {esc(lg)} {esc(sec)}</h2>'
                    '<div class="scroll"><table class="tbl day pv"><thead><tr><th>対戦</th><th>勝つ確率（式の数）</th><th>くじ</th></tr></thead>'
                    f'<tbody>{rows}</tbody></table></div></section>')
    none = ('<section class="sec"><p>日程の分かっている、これからの試合は無い。新しいシーズンの日程が発表されたら、その日のうちにここに出す。'
            '発表済みのくじの対象の試合は<a href="/">今日の予報</a>から。</p></section>')
    body = ('<h1>先出し予報：くじの発売前の試合の勝つ確率</h1>'
            '<p class="lead">リーグの日程に出ている試合を、くじの対象として発表される前から、予報と同じ式の数だけで先に出す。'
            'くじの対象になると、前日の夜にAIの見立てをつけた予報を試合のページに出す。</p>'
            + ("".join(secs) or none)
            + '<section class="sec"><h2>先出し予報について</h2><ul>'
            '<li>数字は、両チームの今季の成績から計算した「データからの目安」だけで、AIの見立て（材料を読んで書く見込みの説明）は入っていない。</li>'
            '<li>くじの対象になった試合は、試合ページの予報（前日の夜と当日の朝に出す）が正式なもの。数字が変わることがある。</li>'
            '<li>日程は変わることがある。正式な日程は各リーグの公式サイトで確かめてほしい。</li></ul></section>'
            '<p class="more"><a href="/">今日の予報</a><a href="/calendar/">くじのある時期</a><a href="/season/">順位予報</a></p>')
    n = len(xs)
    return {"path": "/preview/", "title": f"先出し予報：くじの発売前のJリーグ・Bリーグの試合予想（勝つ確率）｜{config.SITE_NAME}",
            "desc": f"日程の出ている試合を、くじの対象として発表される前から、AI予報と同じ式で先に予報する。いま{n}試合。",
            "body": body, "crumbs": [("先出し予報", "/preview/")], "banner": "", "ld": []}


# ---- 仮の予報（くじの対象が発表されてから、前日の夜の本予報まで） ----

EARLY_LEAGUES = ("B.PREMIER", "B.ONE") + sitekit.J_LEAGUES   # カップ戦は、リーグの違うチームが当たると式にリーグの差が入らないので出さない


def early(g: dict, data: dict) -> dict | None:
    """仮の予報の数字（式だけ。predict と同じ形）。今日までの記録で計算する。出せない試合は None。
    同じ試合を何度も計算しないよう、data に覚えておく。"""
    memo = data.setdefault("_early", {})
    if g["gid"] not in memo:
        pred = None
        if g.get("league") in EARLY_LEAGUES:
            try:
                pred = predict({"league": g["league"], "date": data["now"].strftime("%Y%m%d"), "home": g["home"], "away": g["away"]}, data)
            except (KeyError, ValueError, ZeroDivisionError):       # 記録が足りない
                pred = None
        memo[g["gid"]] = pred
    return memo[g["gid"]]


def early_short(g: dict, data: dict) -> str:
    """一覧に出す仮の予報の1行（HTML）：「仮 琉球 80%」。出せなければ「予報待ち」。"""
    pred = early(g, data)
    if not pred:
        return "予報待ち"
    h, a = sitekit.win_pct(pred, data["options"])
    fav, fp = (g["home"], h) if h >= a else (g["away"], a)
    return f'<span class="early-tag">仮</span> {html.escape(fav)} {fp}%'
