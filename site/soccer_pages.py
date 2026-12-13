"""サッカーの試合ページの中身（18通りの図・1万回くり返したら・チームの調子）。枠と一覧は build.py。"""
from __future__ import annotations

import html
import json

import sform
import sitekit
import soccer


def esc(s) -> str:
    return html.escape(str(s), quote=True)


GROUPS = (("home", range(1, 8)), ("draw", range(15, 19)), ("away", range(8, 15)))
CHART_NOTE = "スコアはホーム−アウェイの順。「4点〜」はそのチームが4得点以上で勝つ場合、「3-3〜」は3得点以上どうしの引き分け。"


def chart(pred: dict, home: str, away: str) -> str:
    """18通りの確率の図：ホームの勝ち・引き分け・アウェイの勝ちの3つのかたまり。棒の長さは、いちばん高い確率を100とした割合。"""
    probs = pred["probs"]
    mark_of = {no: m for m, no in pred["marks"].items()}
    top = max(probs) or 1
    h, d, a = soccer.wdl(probs)
    titles = {"home": (f"{home}の勝ち", h), "draw": ("引き分け", d), "away": (f"{away}の勝ち", a)}
    out = []
    for side, nos in GROUPS:
        rows = "".join(
            f'<div class="sfc-row{" on" if no in mark_of else ""}"><span class="sfc-sc">{esc(soccer.short(no))}</span>'
            f'<span class="sfc-bar" style="--w:{round(probs[no - 1] / top * 100)}"></span><span class="sfc-pct">{probs[no - 1]}%</span>'
            f'<b class="mk">{mark_of.get(no, "")}</b></div>' for no in nos)
        name, pct = titles[side]
        out.append(f'<div class="sfc-grp sfc-{side}"><p class="sfc-ttl">{esc(name)}<b>{pct}%</b></p>{rows}</div>')
    return f'<div class="sfc" role="img" aria-label="18通りの確率の図">{"".join(out)}</div>'


def prob_table(pred: dict, g: dict) -> str:
    rows = "".join(f'<tr><td>{no}</td><td>{esc(soccer.label(no, g["home"], g["away"]))}</td>'
                   f'<td class="num">{pred["probs"][no - 1]}%</td></tr>' for no in soccer.DISPLAY)
    return ('<details class="probs"><summary>18通りの確率を表で見る</summary><table class="tbl"><thead><tr><th>番号</th>'
            f'<th>選択肢</th><th class="num">確率</th></tr></thead><tbody>{rows}</tbody></table></details>')


def sim_section(g: dict, pred: dict) -> str:
    """「この試合を1万回くり返したら」：勝ち・引き分け・負けの回数（100個の点の1つが100試合）。"""
    probs = pred["probs"]
    h, d, a = soccer.wdl(probs)
    home, away = esc(g["home"]), esc(g["away"])
    dots = '<i class="h"></i>' * h + '<i class="d"></i>' * d + '<i class="a"></i>' * a
    nil = probs[14] * 100
    return ('<section class="sec sim"><h2>この試合を1万回くり返したら</h2>'
            '<p class="note">予報の確率どおりに1万回くり返したとすると、平均してこうなる（90分の結果）。</p><div class="sim-body">'
            f'<div class="sim-grid" role="img" aria-label="100試合のうち{home}の勝ちが{h}試合、引き分けが{d}試合、{away}の勝ちが{a}試合">{dots}</div>'
            f'<div class="sim-text"><p class="sim-key"><b class="kh"></b>{home}の勝ち<b class="kd"></b>引き分け<b class="ka"></b>{away}の勝ち（点1つが100試合）</p>'
            f'<p class="sim-wins"><span class="sim-w">{home}の勝ち {h * 100:,}回（{h}%）</span>　'
            f'<span class="sim-w">引き分け {d * 100:,}回（{d}%）</span>　'
            f'<span class="sim-w">{away}の勝ち {a * 100:,}回（{a}%）</span></p>'
            f'<p class="sim-more"><span class="sim-w">0-0 の引き分け {nil:,}回</span>　'
            f'<span class="sim-w">どちらかが4得点以上で勝つ {(probs[6] + probs[13]) * 100:,}回</span></p></div></div></section>')


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def play_data(g: dict, pred: dict, row: dict | None) -> dict:
    """試合シミュレーションの材料（ブラウザの soccersim.js が、予報と同じ見込みで1試合を抽選する）。
    実際の結果が出ていれば（当せん）、スコアと当たりの番号も渡す。"""
    result = None
    if row and row.get("status") == "当せん":
        hs, as_, no = _int(row.get("home_score")), _int(row.get("away_score")), _int(row.get("win_no"))
        if hs is not None and as_ is not None and no is not None:
            result = {"home": hs, "away": as_, "no": no}
    return {"home": g["home"], "away": g["away"], "lh": pred["lh"], "la": pred["la"],
            "labels": [soccer.label(no, g["home"], g["away"]) for no in range(1, 19)],
            "probs": pred["probs"], "marks": pred["marks"], "result": result}


def play_section(g: dict, pred: dict, row: dict | None, ver: str, players: dict | None = None) -> str:
    """「この試合をシミュレーションで見る」の欄。材料は JSON で埋め込み（「</」は「<\\/」にして script を閉じさせない）、
    動かすのは soccersim.js。自動では動かさない。"""
    data = play_data(g, pred, row)
    if players:   # 両チームの選手がそろったときだけ渡される
        data["players"] = players
    d = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    if players:
        who = f"丸は選手の位置のめやす。{sitekit.PLAYERS_NOTE}"
    else:
        who = "丸は選手の位置のめやすで、実在の選手を表すものではない。"
    return ('<section class="sec play" id="play" data-sim="soccer"><h2>この試合をシミュレーションで見る</h2>'
            '<p class="note">予報の確率から抽選した1つの例で、実際の試合の結果ではない。「試合開始」を押すと動く。'
            '90分を1分半ほどに縮めて見せる（「ゆっくり」で約3分）。' + who + '</p>'
            f'<script type="application/json" class="play-data">{d}</script><div class="play-root"></div>'
            '<noscript><p class="note">シミュレーションは JavaScript で動く。</p></noscript>'
            + sitekit.roster_html(g, players) +
            f'<script src="/soccersim.js?v={ver}" defer></script></section>')


def _md(d: str) -> str:
    return f"{int(d[4:6])}/{int(d[6:8])}"


def form_table(g: dict, hist: dict) -> str:
    hf, af = sform.team_form(hist, g["home"], g["date"]), sform.team_form(hist, g["away"], g["date"])

    def num(x):
        return "—" if x is None else f"{x:.2f}"
    rows = [("今季（リーグ戦）", lambda f: f"{f['w']}勝{f['d']}分{f['l']}敗" if f["n"] else "試合なし"),
            ("ホーム", lambda f: f"{f['home_w']}勝{f['home_d']}分{f['home_l']}敗"),
            ("アウェイ", lambda f: f"{f['away_w']}勝{f['away_d']}分{f['away_l']}敗"),
            ("1試合平均の得点", lambda f: num(f["gf"])),
            ("1試合平均の失点", lambda f: num(f["ga"])),
            ("前の試合から", lambda f: "—" if f["rest_days"] is None else f"中{f['rest_days']}日")]
    body = "".join(f"<tr><th>{t}</th><td>{fn(hf)}</td><td>{fn(af)}</td></tr>" for t, fn in rows)
    return (f'<table class="tbl form"><thead><tr><th></th><th>{esc(g["home"])}</th><th>{esc(g["away"])}</th></tr></thead>'
            f"<tbody>{body}</tbody></table>")


def recent_html(g: dict, hist: dict) -> str:
    """両チームの直近5試合（カップ戦も）と、今季の同じ対戦。どれもこの試合の日より前の試合だけ。"""
    def team_block(team: str, cls: str) -> str:
        f = sform.team_form(hist, team, g["date"])
        if not f["last5"]:
            lines = '<p class="note">今季の試合の記録はまだ無い。</p>'
        else:
            lis = "".join(
                f'<li>{_md(x["date"])} {"○" if x["gf"] > x["ga"] else "△" if x["gf"] == x["ga"] else "●"} {x["gf"]}-{x["ga"]} {esc(x["opp"])}'
                f'（{"ホーム" if x["home"] else "アウェイ"}）{"" if x["league"] == f["league"] else "・" + esc(x["league"])}</li>' for x in f["last5"])
            lines = f'<ol class="rg">{lis}</ol>'
        return f'<div><p class="rc-team {cls}">{esc(team)}</p>{lines}</div>'
    hh = sform.h2h(hist, g["home"], g["away"], g["date"])
    h2h = ("".join(f'<li>{_md(x["date"])} {esc(x["home"])} {x["home_score"]}-{x["away_score"]} {esc(x["away"])}</li>' for x in hh)
           or "<li>今季の対戦はまだ無い。</li>")
    last = max((x["date"] for x in sform.finals(hist, g["date"])), default=None)
    src = f"くじ公式のくじ結果（90分のスコア）から（{_md(last)}の試合まで）。" if last else "くじ公式のくじ結果（90分のスコア）から。"
    return (f'<h3 class="sub">直近5試合（この試合の前まで）</h3><div class="rgs">{team_block(g["home"], "t-home")}{team_block(g["away"], "t-away")}</div>'
            f'<h3 class="sub">今季の対戦</h3><ol class="rg">{h2h}</ol><p class="note">{src}</p>')
