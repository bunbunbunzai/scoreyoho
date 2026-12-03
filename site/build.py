"""静的サイトの生成。データ（data/・predictions/）から _site/ を作る。

使い方：python site/build.py（出力先は環境変数 SITE_OUT、既定 _site。「今日」は common.now_jst()）
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
for _p in (str(ROOT / "scraper"), str(SITE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bands  # noqa: E402
import common  # noqa: E402
import config  # noqa: E402
import form  # noqa: E402
import score  # noqa: E402
import sitekit  # noqa: E402

OUT = ROOT / "_site"
ASSETS = SITE / "assets"
LEAGUE_ORDER = ["B.PREMIER", "B.ONE"]


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _ver(name: str) -> str:
    p = ASSETS / name
    return hashlib.sha1(p.read_bytes()).hexdigest()[:8] if p.exists() else "0"


def _ga() -> str:
    if not config.GA_ID:
        return ""
    g = esc(config.GA_ID)
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={g}"></script>'
            f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
            f"gtag('js',new Date());gtag('config','{g}');</script>")


MARK_SVG = ('<svg class="brand-mark" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            '<rect x="2" y="9" width="20" height="13" rx="2" fill="currentColor"/>'
            '<circle cx="17" cy="6" r="4" fill="#f26b1d"/>'
            '<rect x="5" y="13" width="5" height="5" rx="1" fill="#fff"/><rect x="13" y="13" width="5" height="5" rx="1" fill="#fff"/></svg>')


def page(title: str, body: str, path: str, desc: str = "", noindex: bool = False, og_image: str = "/og/default.png") -> str:
    """全ページ共通の枠（head・ヘッダー・フッター）。"""
    d = esc(desc or config.DESC)
    url = f"{config.BASE_URL}{path}"
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    sister = f'姉妹サイト：<a href="{esc(config.SISTER[1])}">{esc(config.SISTER[0])}</a>'
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{esc(url)}">{robots}
<meta property="og:type" content="website"><meta property="og:site_name" content="{esc(config.SITE_NAME)}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{d}">
<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="{esc(config.BASE_URL + og_image)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@scoreyoho">
<meta name="theme-color" content="{config.BRAND}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{esc(config.SITE_NAME)}" href="/feed.xml">
<link rel="stylesheet" href="/style.css?v={_ver('style.css')}">
<script src="/app.js?v={_ver('app.js')}" defer></script>{_ga()}
</head><body>
<header class="site-head"><div class="wrap head-in">
<a class="brand" href="/">{MARK_SVG}<span>{esc(config.SITE_NAME)}</span></a>
<span class="brand-sub">{esc(config.HEADER_SUB)}</span>
<nav class="site-nav" aria-label="メイン"><a href="/">今日の予報</a><a href="/results/">予報の答え合わせ</a><a href="/about/">予報の方法</a></nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="site-foot"><div class="wrap">
<p>{esc(config.FOOT_DISCLAIMER)}</p>
<p>{esc(config.FOOT_AGE)}<a href="{esc(config.HELP_URL)}" rel="noopener" target="_blank">困ったときの相談先（依存症対策全国センター）</a></p>
<p>{esc(config.FOOT_TM)}</p>
<p>くじの購入と正式な結果は公式サイト（<a href="{esc(config.OFFICIAL_URL)}" rel="noopener" target="_blank">{esc(config.OFFICIAL_URL)}</a>）で確かめてください。</p>
<p class="foot-links"><a href="/operator/">運営者情報</a><a href="/privacy/">プライバシー</a><a href="/contact/">お問い合わせ</a><a href="{esc(config.X_URL)}" rel="noopener">X（@scoreyoho）</a><span>{sister}</span></p>
<p><button type="button" class="theme-btn" data-theme-toggle>画面の明るさを切り替える</button></p>
</div></footer>
<a class="to-top" href="#" hidden>上へ</a>
</body></html>
"""


def write(path: str, html_text: str) -> None:
    """サイトのパス（"/game/x/" や "/404.html"）に書く。"""
    rel = path.lstrip("/")
    p = OUT / rel / "index.html" if (not rel or rel.endswith("/")) else OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html_text, encoding="utf-8")


def load(root: Path) -> dict:
    """Game・予報・台帳・Options・BGame をまとめて読む。"""
    data_dir, pred_dir = root / "data", root / "predictions"
    games = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((data_dir / "winner" / "games").glob("*.json"))}
    preds = {}
    for p in sorted(pred_dir.glob("*/*.json")):
        pr = json.loads(p.read_text(encoding="utf-8"))
        if "marks" in pr:
            preds[pr["gid"]] = pr
    now = common.now_jst()
    ledger = {r["gid"]: r for r in score.build_ledger(root, now.strftime("%Y%m%d"))}
    op = data_dir / "winner" / "basket_options.json"
    options = json.loads(op.read_text(encoding="utf-8")) if op.exists() else []
    bgames: dict[str, list[dict]] = {}
    for p in sorted((data_dir / "bleague").glob("*/*.json")):
        for b in json.loads(p.read_text(encoding="utf-8")).values():
            bgames.setdefault(b.get("league", ""), []).append(b)
    return {"games": games, "preds": preds, "ledger": ledger, "options": options, "bgames": bgames, "now": now}


# ---- 試合ページ ----

def _band_short(o: dict) -> str:
    return f"{o['lo']}以上" if o["hi"] is None else f"{o['lo']}～{o['hi']}"


def chart(pred: dict, options: list[dict], home: str, away: str) -> str:
    """16通りの確率の図（左がホームの勝ち、右がアウェイの勝ち。真ん中が点差）。"""
    probs = pred["probs"]
    mark_of = {no: m for m, no in pred["marks"].items()}
    top = max(probs) or 1
    rows = []
    for i in range(8):
        h_no, a_no = i + 1, i + 9
        cells = []
        for no, side in ((h_no, "home"), (a_no, "away")):
            p = probs[no - 1]
            mk = f'<b class="mk">{mark_of[no]}</b>' if no in mark_of else ""
            bar = f'<span class="fc-bar" style="--w:{round(p / top * 100)}"></span>'
            pct = f'<span class="fc-pct">{p}%</span>'
            cells.append(f'<div class="fc-side fc-{side}">' + (mk + pct + bar if side == "home" else bar + pct + mk) + "</div>")
        rows.append(f'<div class="fc-row">{cells[0]}<div class="fc-band">{esc(_band_short(options[i]))}</div>{cells[1]}</div>')
    head = (f'<div class="fc-head"><span class="h">{esc(home)}の勝ち</span><span class="m">点差</span>'
            f'<span class="a">{esc(away)}の勝ち</span></div>')
    return f'<div class="fc" role="img" aria-label="16通りの確率の図">{head}{"".join(rows)}</div>'


def _marks_list(pred: dict, options: list[dict], g: dict) -> str:
    items = "".join(f'<li><b class="mk">{m}</b>{esc(bands.label(no, options, g["home"], g["away"]))}'
                    f'<span class="num">{pred["probs"][no - 1]}%</span></li>' for m, no in pred["marks"].items())
    return f'<ul class="marks">{items}</ul>'


def _prob_table(pred: dict, options: list[dict], g: dict) -> str:
    rows = "".join(f'<tr><td>{o["no"]}</td><td>{esc(bands.label(o["no"], options, g["home"], g["away"]))}</td>'
                   f'<td class="num">{pred["probs"][o["no"] - 1]}%</td></tr>' for o in options)
    return (f'<details class="probs"><summary>16通りの確率を表で見る</summary><table class="tbl"><thead><tr><th>番号</th>'
            f'<th>選択肢</th><th class="num">確率</th></tr></thead><tbody>{rows}</tbody></table></details>')


def _form_table(g: dict, data: dict) -> str:
    same = data["bgames"].get(g["league"], [])
    hf = form.team_form(same, g["home"], g["date"])
    af = form.team_form(same, g["away"], g["date"])

    def cells(f: dict, label):
        return f"<td>{label(f)}</td>"

    def sign(x):
        return "—" if x is None else f"{x:+.1f}"

    def rest(f):
        if f["rest_days"] is None:
            return "—"
        return "連戦（中0日）" if f["b2b"] else f"中{f['rest_days']}日"
    rows = [("今季", lambda f: f"{f['w']}勝{f['l']}敗" if f["n"] else "試合なし"),
            ("ホーム", lambda f: f"{f['home_w']}勝{f['home_l']}敗"),
            ("アウェイ", lambda f: f"{f['away_w']}勝{f['away_l']}敗"),
            ("平均の点差", lambda f: sign(f["margin"])),
            ("直近5試合の点差", lambda f: sign(f["margin5"])),
            ("前の試合から", rest)]
    body = "".join(f"<tr><th>{t}</th>{cells(hf, fn)}{cells(af, fn)}</tr>" for t, fn in rows)
    return (f'<table class="tbl form"><thead><tr><th></th><th>{esc(g["home"])}</th><th>{esc(g["away"])}</th></tr></thead>'
            f"<tbody>{body}</tbody></table><p class=\"note\">Bリーグ公式の試合結果から計算（この試合の前日まで）。</p>")


def _fmt_at(at: str) -> str:
    try:
        t = datetime.fromisoformat(at)
        return f"{t.month}/{t.day} {t:%H:%M}"
    except ValueError:
        return at


def build_game(g: dict, pred: dict, row: dict | None, data: dict) -> None:
    opts = data["options"]
    passed = sitekit.deadline_passed(g, data["now"])
    league = g["league"] + (f" {g['section']}" if g.get("section") else "")
    result = sitekit.result_line(row, passed)
    rclass = "hit" if "的中" in result else "miss" if "外れ" in result else ""
    result_html = f'<section class="sec result {rclass}"><h2>結果</h2><p>{esc(result)}</p></section>'
    ups = "".join(f"<li><time>{esc(_fmt_at(u.get('at', '')))}</time>{esc(u.get('text', ''))}</li>" for u in pred.get("updates", []))
    pts = "".join(f"<li>{esc(p)}</li>" for p in pred.get("points", []))
    made = "（定期の予報が間に合わなかったため、予備の仕組みで作った予報）" if pred.get("made_by") == "予備" else ""
    body = f"""<article class="game">
<p class="crumb"><a href="/day/{g['date']}/">{esc(sitekit.fmt_md(g['date']))}の試合</a>・{esc(league)}</p>
<h1 class="match"><span class="t-home">{esc(g['home'])}</span><span class="vs">vs</span><span class="t-away">{esc(g['away'])}</span></h1>
<p class="fullnames">{esc(g.get('home_full') or g['home'])}（ホーム）対 {esc(g.get('away_full') or g['away'])}（アウェイ）</p>
<p class="lead">{esc(sitekit.lead_text(g, pred, opts))}</p>
{result_html if row else ""}
<section class="sec"><h2>スコア予報</h2>
{chart(pred, opts, g['home'], g['away'])}
{_marks_list(pred, opts, g)}
<p class="conf">自信度 <b>{esc(pred.get('confidence', ''))}</b>（◎〇▲の確率の合計で決まる。A がいちばん高い）</p>
{_prob_table(pred, opts, g)}
</section>
<section class="sec"><h2>見立て</h2><p>{esc(pred.get('summary', ''))}{made}</p><ul class="points">{pts}</ul></section>
<section class="sec"><h2>チームの調子</h2>{_form_table(g, data)}</section>
<section class="sec"><h2>予報の更新</h2><ol class="updates">{ups}</ol></section>
{"" if row else result_html}
<aside class="buy"><p>くじの購入は公式サイト（<a href="{esc(config.OFFICIAL_URL)}" rel="noopener" target="_blank">{esc(config.OFFICIAL_URL)}</a>）から。締切は試合開始の10分前（ネット購入）です。</p></aside>
</article>"""
    title = f"{g['home']} vs {g['away']}の予報（{sitekit.fmt_md(g['date'])}・{g['league']}）｜{config.SITE_NAME}"
    desc = f"{sitekit.fmt_md(g['date'])}の{league}「{g['home']} vs {g['away']}」のスコア予報。{sitekit.lead_text(g, pred, opts)}"
    write(f"/game/{g['gid']}/", page(title, body, f"/game/{g['gid']}/", desc=desc, og_image=og_path(g, data)))


def og_path(g: dict, data: dict) -> str:
    """共有画像のパス（Task 15 で試合ごとの画像にする）。"""
    return "/og/default.png"


# ---- 日付ページ ----

def day_rows(date: str, data: dict) -> dict[str, list[dict]]:
    """その日の試合をリーグごと・時刻順に。"""
    by: dict[str, list[dict]] = {}
    for g in sorted(data["games"].get(date, {}).values(), key=lambda x: (x["tipoff"], x["gid"])):
        by.setdefault(g["league"], []).append(g)
    return {k: by[k] for k in LEAGUE_ORDER + sorted(set(by) - set(LEAGUE_ORDER)) if k in by}


def game_cells(g: dict, data: dict) -> str:
    pred = data["preds"].get(g["gid"])
    row = data["ledger"].get(g["gid"])
    res = esc(sitekit.result_short(row, sitekit.deadline_passed(g, data["now"])))
    match = f"{esc(g['home'])} vs {esc(g['away'])}"
    if not pred:
        return f'<td>{esc(g["tipoff"])}</td><td>{match}</td><td>予報なし</td><td>—</td><td>{res}</td>'
    no = pred["marks"]["◎"]
    pick = f'{esc(bands.label(no, data["options"], g["home"], g["away"]))}（{pred["probs"][no - 1]}%）'
    return (f'<td>{esc(g["tipoff"])}</td><td><a href="/game/{g["gid"]}/">{match}</a></td><td>◎ {pick}</td>'
            f'<td>{esc(pred.get("confidence", ""))}</td><td>{res}</td>')


def build_day(date: str, data: dict) -> None:
    md = sitekit.fmt_md(date)
    secs = []
    for league, gs in day_rows(date, data).items():
        trs = "".join(f"<tr>{game_cells(g, data)}</tr>" for g in gs)
        secs.append(f'<section class="sec"><h2>{esc(league)}</h2><table class="tbl day"><thead><tr><th>開始</th><th>対戦</th>'
                    f'<th>いちばん起きやすい点差</th><th>自信度</th><th>結果</th></tr></thead><tbody>{trs}</tbody></table></section>')
    has_pred = any(g["gid"] in data["preds"] for g in data["games"].get(date, {}).values())
    body = f'<h1>{esc(md)}の予報</h1><p class="lead">{esc(md)}のBリーグの試合（くじの対象）の予報と結果。</p>{"".join(secs)}'
    write(f"/day/{date}/", page(f"{md}のBリーグ全試合の予報｜{config.SITE_NAME}", body, f"/day/{date}/",
                                desc=f"{md}のBリーグ（B.PREMIER・B.ONE）全試合のスコア予報と結果。", noindex=not has_pred))


# ---- トップ（Task 14 で中身を足す） ----

def build_top(data: dict) -> None:
    days = "".join(f'<li><a href="/day/{d}/">{esc(sitekit.fmt_md(d))}</a></li>' for d in sorted(data["games"], reverse=True)[:14])
    body = f'<h1 class="top-title">{esc(config.SITE_NAME)}</h1><p class="lead">{esc(config.DESC)}</p><ul class="days">{days}</ul>'
    write("/", page(f"{config.SITE_NAME}｜Bリーグ全試合のスコアをAIが予報", body, "/"))


def copy_assets() -> None:
    for p in ASSETS.glob("*"):
        if p.is_file():
            shutil.copy2(p, OUT / p.name)


def main(root: Path | None = None, out: Path | None = None) -> int:
    global OUT
    root = Path(root or os.environ.get("SCORE_ROOT") or ROOT)
    OUT = Path(out or os.environ.get("SITE_OUT") or ROOT / "_site")
    OUT.mkdir(parents=True, exist_ok=True)
    data = load(root)
    copy_assets()
    for date, gs in sorted(data["games"].items()):
        for gid, g in gs.items():
            if gid in data["preds"]:
                build_game(g, data["preds"][gid], data["ledger"].get(gid), data)
        build_day(date, data)
    build_top(data)
    print(f"サイトを作った：{OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
