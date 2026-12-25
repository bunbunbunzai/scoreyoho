"""週のまとめ（/week/）：その週（月曜〜日曜）の予報の答え合わせ。同じアドレスを毎週更新し、過去の週は /week/YYYYMMDD/（月曜の日付）に控える。

ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。数え方は答え合わせのページと同じ（score.summary・◎〇▲を各200円）。
"""
from __future__ import annotations

import html
from datetime import datetime, timedelta

import config
import score
import sitekit


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _monday(ymd: str) -> str:
    d = datetime.strptime(ymd, "%Y%m%d")
    return (d - timedelta(days=d.weekday())).strftime("%Y%m%d")


def _plus(ymd: str, days: int) -> str:
    return (datetime.strptime(ymd, "%Y%m%d") + timedelta(days=days)).strftime("%Y%m%d")


def _scored(data: dict) -> list[dict]:
    return [r for r in data["ledger"].values() if str(r.get("date", "")) >= config.STATS_FROM and score.stake_return(r) is not None]


def weeks(data: dict) -> list[str]:
    """採点した試合のある週の月曜（新しい順）。"""
    return sorted({_monday(r["date"]) for r in _scored(data)}, reverse=True)


def _md(d: str) -> str:
    return f"{int(d[4:6])}/{int(d[6:8])}"


def _span(mon: str) -> str:
    return f"{sitekit.fmt_md(mon)}〜{sitekit.fmt_md(_plus(mon, 6))}"


def _body(mon: str, data: dict, current: bool) -> tuple[str, str]:
    sun = _plus(mon, 6)
    rows = [r for r in _scored(data) if mon <= r["date"] <= sun]
    s = score.summary(rows, score.DEFAULT, mon)
    rets = [(score.stake_return(r)[1], r) for r in rows]
    hits = sorted([x for x in rets if x[0] > 0], key=lambda x: -x[0])
    by_league: dict[str, list[dict]] = {}
    for r in rows:
        by_league.setdefault(r["league"], []).append(r)
    trs = "".join(f'<tr><th>{esc(lg)}</th><td class="num">{len(rs)}</td><td class="num">{(t := score.summary(rs, score.DEFAULT, mon))["hits"]}</td>'
                  f'<td class="num">{sitekit.roi_text(t["stake"], t["ret"])}</td></tr>' for lg, rs in sorted(by_league.items()))
    best = "".join(f'<li><a href="/game/{r["gid"]}/">{_md(r["date"])} {esc(r["home"])} vs {esc(r["away"])}</a>'
                   f'<span class="lr">{esc(sitekit.hit_text(r))}（{esc(r.get("label", ""))}）200円が{ret:,}円に</span></li>' for ret, r in hits[:5])
    days = sorted({r["date"] for r in rows})
    day_links = "".join(f'<a href="/day/{d}/">{esc(sitekit.fmt_md(d))}</a>' for d in days)
    up = ""
    if current:
        n = sum(1 for gs in data["games"].values() for g in gs.values() if not sitekit.deadline_passed(g, data["now"]))
        up = (f'<section class="sec"><h2>これからの試合</h2><p>いま予報を出している・出す予定の試合は{n}試合。'
              '<a href="/">今日の予報</a>から見られる。</p></section>' if n else "")
    lead = (f'{_span(mon)}の{s["games"]}試合で、◎〇▲のどれかが当たったのは{s["hits"]}試合（{sitekit.rate(s["hits"], s["games"])}）、'
            f'◎は{s["hit_honmei"]}試合。◎〇▲を各200円で買ったとすると、回収率は{sitekit.roi_text(s["stake"], s["ret"])}。{sitekit.kept_text(rows)}')
    body = (f'<section class="sec"><h2>リーグごとの成績</h2>'
            f'<div class="scroll"><table class="tbl"><thead><tr><th>リーグ</th><th class="num">試合</th><th class="num">当たり</th>'
            f'<th class="num">回収率</th></tr></thead><tbody>{trs}</tbody></table></div>'
            f'<p class="note">外れた試合も、不成立を除いて全部数えている（答え合わせのページと同じ数え方）。</p></section>'
            + (f'<section class="sec"><h2>払戻の高かった当たり</h2><ol class="daylist">{best}</ol></section>' if best else "")
            + f'<section class="sec"><h2>日ごとの答え合わせ</h2><p class="more">{day_links}</p></section>' + up)
    return body, lead


def pages(data: dict) -> list[dict]:
    ws = weeks(data)
    if not ws:
        return []
    out = []
    archive = "".join(f'<li><a href="/week/{w}/">{esc(_span(w))}</a></li>' for w in ws[1:])
    for i, mon in enumerate(ws):
        current = i == 0
        path = "/week/" if current else f"/week/{mon}/"
        body, lead = _body(mon, data, current)
        html_body = (f'<h1>週のまとめ：{esc(_span(mon))}</h1><p class="lead">{esc(lead)}</p>' + body
                     + (f'<section class="sec"><h2>これまでの週</h2><ul>{archive}</ul></section>' if current and archive else "")
                     + (sitekit.share_html(path, f"スコア予報の週のまとめ（{_span(mon)}）", "week") if current else "")
                     + '<p class="more"><a href="/week/">今週のまとめ</a><a href="/results/">予報の答え合わせ</a><a href="/accuracy/">予報の確かさ</a></p>')
        out.append({"path": path, "title": f"週のまとめ：予報の答え合わせ（{_span(mon)}）｜{config.SITE_NAME}",
                    "desc": f"Bリーグ・Jリーグのスコア予報の、{_span(mon)}の答え合わせ。{lead}",
                    "body": html_body, "crumbs": [("予報の答え合わせ", "/results/"), ("週のまとめ", path)], "banner": "", "ld": []})
    return out
