"""静的サイトの生成。データ（data/・predictions/）から _site/ を作る。

使い方：python site/build.py（出力先は環境変数 SITE_OUT、既定 _site。「今日」は common.now_jst()）
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
for _p in (str(ROOT / "scraper"), str(SITE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bands  # noqa: E402
import common  # noqa: E402
import config  # noqa: E402
import entry_pages  # noqa: E402
import data_pages  # noqa: E402
import dream_pages  # noqa: E402
import guide_pages  # noqa: E402
import preview_pages  # noqa: E402
import review_pages  # noqa: E402
import season_pages  # noqa: E402
import bseason_pages  # noqa: E402
import forecast  # noqa: E402
import form  # noqa: E402
import imgutil  # noqa: E402
import injury  # noqa: E402
import og  # noqa: E402
import score  # noqa: E402
import sitekit  # noqa: E402
import soccer  # noqa: E402
import soccer_pages  # noqa: E402
import vote_pages  # noqa: E402
import teams  # noqa: E402
import twins  # noqa: E402
import ui  # noqa: E402

OUT = ROOT / "_site"
ASSETS = SITE / "assets"
LEAGUE_ORDER = ["J1リーグ", "J2リーグ", "J3リーグ", "天皇杯", "リーグカップ戦", "B.PREMIER", "B.ONE"]
SOCCER_LIVE = False      # サッカーの予報が1つでも出ているか（main が決める。見出しと説明の言い方に使う）


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _ver(name: str) -> str:
    p = ASSETS / name
    return hashlib.sha1(p.read_bytes()).hexdigest()[:8] if p.exists() else "0"


IMG = ASSETS / "img"
BANNER_WIDTHS = (400, 800, 1600)


def _webp(src: Path, out: Path, w: int) -> None:
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > w:
            im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        im.save(out, "WEBP", quality=80, method=6)


def banner(slug: str) -> str:
    """見出しの下の絵（site/assets/img/ban-<slug>.jpg があるときだけ。Codex で作った絵）。
    小さい画面向けに webp を3つの幅で作る（作り置きを使う）。飾りなので alt は空。"""
    src = IMG / f"ban-{slug}.jpg"
    if not src.exists():
        return ""
    out = OUT / "img"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out / src.name)
    sig = imgutil.file_sig(src)
    v = sig.rsplit(":", 1)[-1][:8]
    for w in BANNER_WIDTHS:
        imgutil.cached(out / f"ban-{slug}-{w}.webp", ("banner", sig, w), lambda o, w=w: _webp(src, o, w))
    srcset = ", ".join(f"/img/ban-{slug}-{w}.webp?v={v} {w}w" for w in BANNER_WIDTHS)
    return (f'<div class="banner"><picture><source type="image/webp" srcset="{srcset}" sizes="(max-width: 960px) 100vw, 928px">'
            f'<img src="/img/ban-{slug}.jpg?v={v}" alt="" width="1600" height="580" loading="eager" fetchpriority="high" decoding="async">'
            f'</picture></div>')


def _vs_script() -> str:
    """「AI vs あなた」の画面の部品（サーバーの URL が無いときは読み込まない）。"""
    return f'<script src="/vs.js?v={_ver("vs.js")}" defer></script>' if config.VS_API else ""


def _vs_nav() -> str:
    return '<a href="/vs/">AI vs あなた</a>' if config.VS_API else ""


def _ga() -> str:
    if not config.GA_ID:
        return ""
    g = esc(config.GA_ID)
    if g.startswith("GTM-"):    # Googleタグマネージャー。何を測るか（Googleアナリティクスなど）は、タグマネージャーの画面で決める
        return ("<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
                "dataLayer.push({'gtm.start':new Date().getTime(),event:'gtm.js'});gtag('js',new Date());</script>"
                f'<script async src="https://www.googletagmanager.com/gtm.js?id={g}"></script>')
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={g}"></script>'
            f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
            f"gtag('js',new Date());gtag('config','{g}');</script>")


_NOT_TEXT = re.compile(r"<(script|style|svg|template)\b.*?</\1>|<[^>]+>|\s+", re.S)


def text_len(body: str) -> int:
    """本文の字数（タグ・スクリプト・空白は数えない）。"""
    return len(html.unescape(_NOT_TEXT.sub("", body)))


def _adsense(path: str, body: str, noindex: bool = False) -> str:
    """Google AdSense のコード（AdSense の画面が出すものと同じ形）。番号が空なら入れない。
    Google は内容のほとんどないページに広告のコードを置かないよう求めているので、本文が config.ADSENSE_MIN_TEXT 字に
    満たないページと、検索に出さないページ（404 など）には入れない。トップには、サイトの確認に使われるのでいつも入れる。"""
    if not config.ADSENSE_CLIENT:
        return ""
    if path != "/" and (noindex or text_len(body) < config.ADSENSE_MIN_TEXT):
        return ""
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={esc(config.ADSENSE_CLIENT)}" crossorigin="anonymous"></script>')


def ld(obj: dict) -> str:
    """構造化データ（JSON-LD）の script。文字列の中の「</」は「<\\/」にして、ページを壊さない。"""
    d = obj if "@context" in obj else {"@context": "https://schema.org", **obj}
    return '<script type="application/ld+json">' + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def site_ld() -> list[dict]:
    """サイトそのものと運営者（トップに入れる）。"""
    home = f"{config.BASE_URL}/"
    org = {"@type": "Organization", "@id": f"{home}#org", "name": config.SITE_NAME, "url": home,
           "logo": f"{config.BASE_URL}/apple-touch-icon.png", "sameAs": [config.X_URL, config.IG_URL]}
    site = {"@type": "WebSite", "@id": f"{home}#site", "name": config.SITE_NAME, "url": home, "inLanguage": "ja",
            "description": config.DESC, "publisher": {"@id": org["@id"]}}
    return [site, org]


def _crumb_ld(crumbs: list[tuple[str, str]]) -> dict:
    """パンくず（トップ → … → そのページ）。crumbs はトップの次からの（名前, パス）。"""
    items = [("トップ", "/")] + list(crumbs)
    return {"@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": f"{config.BASE_URL}{p}"}
                                for i, (n, p) in enumerate(items)]}


# ページの種類（構造化データの @type）。ここに無いページは WebPage。
PAGE_TYPES = {"/operator/": "AboutPage", "/contact/": "ContactPage",
              "/days/": "CollectionPage", "/teams/": "CollectionPage"}
PAGE_LD_TYPES = {"WebPage", "AboutPage", "ContactPage", "CollectionPage", "FAQPage", "WebSite"}
DATA: dict | None = None   # main が読んだデータ（ページの最終更新日を lastmod_for で出すため）


def page_ld(path: str, title: str, desc: str, modified: str = "") -> dict:
    """ページそのものの構造化データ（どのサイトの、誰が出しているページか、いつ変わったか）。検索とAIが出どころを読み取れるようにする。"""
    kind = PAGE_TYPES.get(path) or ("CollectionPage" if path.startswith("/day/") else "WebPage")
    out = {"@type": kind, "url": f"{config.BASE_URL}{path}", "name": title, "description": desc, "inLanguage": "ja",
           "isPartOf": {"@id": f"{config.BASE_URL}/#site"}, "publisher": {"@id": f"{config.BASE_URL}/#org"}}
    if modified:
        out["dateModified"] = modified
    return out


def _modified_for(path: str) -> str:
    """ページの最終更新日（YYYY-MM-DD）。分からなければ空。"""
    if DATA is None:
        return ""
    d = lastmod_for(path, DATA)
    return _iso(d) if d else ""


NAV = [("/", "試合予報", "home", ("/day/", "/days/", "/game/", "/preview/", "/week/")),
       ("/results/", "答え合わせ", "check", ("/results/", "/strategy/", "/accuracy/")),
       ("/teams/", "チーム", "teams", ("/teams/", "/team/", "/league/", "/season/")),
       ("/vs/", "AIと対決", "play", ("/vs/",)),
       ("/guide/", "予報の見方", "guide", ("/guide/", "/about/", "/howto/", "/glossary/", "/twins/", "/calendar/", "/data/"))]


def _nav_links(path: str, icons: bool = False) -> str:
    """メニューの項目（ヘッダーと、スマホの下のメニューで同じ並び）。今いるページの項目に aria-current を付ける。"""
    out = []
    for href, name, icon, under in NAV:
        if href == "/vs/" and not config.VS_API:
            continue
        on = path == href or any(path.startswith(u) for u in under)
        cur = ' aria-current="page"' if on else ""
        out.append(f'<a href="{href}"{cur}>{ui.ic(icon, 22) if icons else ""}{name}</a>')
    return "".join(out)


def _brand_text() -> str:
    n = config.SITE_NAME
    return f"<span>{esc(n[:-2])}<b>{esc(n[-2:])}</b></span>" if n.endswith("予報") else f"<span>{esc(n)}</span>"


def _tool_btn(attr: str, icon: str, label: str) -> str:
    """ヘッダーの丸いボタン（検索・お気に入り）。スクリプトが動くまでは隠しておく（app.js が出す）。"""
    return f'<button type="button" class="icon-btn" {attr} hidden title="{label}" aria-label="{label}">{ui.ic(icon, 21)}</button>'


WIDE = ("/", "/teams/", "/days/", "/results/", "/vs/")


def _is_wide(path: str) -> bool:
    """カードを横に並べるページ（広い枠）。読みものと試合のページは、行が長くなりすぎないよう狭い枠のまま。"""
    return path in WIDE


_SUB_HERO = re.compile(r'(<h1[^>]*>.*?</h1>)\s*(<div class="banner">.*?</div>)', re.S)


def _sub_hero(body: str) -> str:
    """見出しのすぐ下に見出し画像があるページは、2つを1つの枠にまとめる（絵の左の空いたところに見出しを重ねる）。"""
    return _SUB_HERO.sub(r'<div class="subhero">\1\2</div>', body, count=1)


FOOT_COLS = [("関連データ", [("/league/b-premier/", "強さランキング"), ("/season/", "順位予報"), ("/data/", "点差とスコアの出方"),
                          ("/days/", "日付の一覧"), ("/teams/", "チームの一覧")]),
             ("読みもの", [("/review/", "シーズンの振り返り"), ("/week/", "週のまとめ"), ("/preview/", "先出し予報"), ("/dream/", "夢の対戦"),
                         ("/calendar/", "くじのある時期"), ("/howto/", "買い方")]),
             (f"{config.SITE_NAME}について", [("/guide/", "はじめての方へ"), ("/twins/", "キックとダンク"), ("/about/", "予報の方法"),
                                           ("/accuracy/", "予報の確かさ"), ("/glossary/", "用語集")])]


def _foot_cols() -> str:
    return "".join(f'<div class="foot-col"><b>{esc(t)}</b><p class="foot-links">'
                   + "".join(f'<a href="{h}">{esc(n)}</a>' for h, n in links) + "</p></div>" for t, links in FOOT_COLS)


def page(title: str, body: str, path: str, desc: str = "", noindex: bool = False, og_image: str = "/og/default.png",
         crumbs: list[tuple[str, str]] | None = None, ld_items: list[dict] | None = None, og_type: str = "website") -> str:
    """全ページ共通の枠（head・ヘッダー・フッター）。crumbs があればパンくずの構造化データを、ld_items があればその構造化データも head に入れる。
    ld_items にページそのもの（WebPage など）が無い、検索に出すページには、page_ld を足す。"""
    d = esc(desc or config.DESC)
    url = f"{config.BASE_URL}{path}"
    robots = ('<meta name="robots" content="noindex">' if noindex
              else '<meta name="robots" content="max-image-preview:large">')
    items = list(ld_items or [])
    if not noindex and not any(x.get("@type") in PAGE_LD_TYPES for x in items):
        items.insert(0, page_ld(path, title, desc or config.DESC, _modified_for(path)))
    lds = "".join(ld(x) for x in ([_crumb_ld(crumbs)] if crumbs else []) + items)
    sister = f'姉妹サイト：{sitekit.out_link(config.SISTER[1], config.SISTER[0], "sister", "footer")}'
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{esc(url)}">{robots}
<meta property="og:type" content="{og_type}"><meta property="og:site_name" content="{esc(config.SITE_NAME)}"><meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{d}">
<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="{esc(config.BASE_URL + og_image)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{esc(title)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@scoreyoho">
<meta name="theme-color" content="{config.BRAND}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="{esc(config.SITE_NAME)}" href="/feed.xml">
<script>document.documentElement.className+=" js";try{{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t);var m=(localStorage.getItem("sy-mth")||"").split(":");if(m[1]&&+m[0]===window.innerWidth)document.documentElement.style.setProperty("--mth",(+m[1]||0)+"px")}}catch(e){{}}</script>
<link rel="stylesheet" href="/style.css?v={_ver('style.css')}">
<script src="/app.js?v={_ver('app.js')}" defer></script>{_vs_script()}{_ga()}{_adsense(path, body, noindex)}{lds}
</head><body>
<a class="skip" href="#main">本文へ</a>
<header class="site-head"><div class="wrap head-in">
<a class="brand" href="/" aria-label="{esc(config.SITE_NAME)} トップ">{ui.logo_mark()}{_brand_text()}</a>
<nav class="site-nav" aria-label="メイン">{_nav_links(path)}</nav>
<div class="tools">{_tool_btn("data-open-search", "search", "チーム・試合を検索")}{_tool_btn("data-open-favs", "star", "応援するチーム・お気に入りの試合")}<i></i><button type="button" class="icon-btn" data-theme-toggle title="画面の明るさを切り替える" aria-label="画面の明るさを切り替える">{ui.ic("moon", 21)}{ui.ic("sun", 21)}</button></div>
</div></header>
<main class="wrap{" wide" if _is_wide(path) else ""}" id="main">
{_sub_hero(body)}
</main>
<footer class="site-foot"><div class="wrap">
<div class="foot-grid"><div class="foot-about"><a class="brand" href="/">{ui.logo_mark(34)}{_brand_text()}</a><p>{esc(config.HEADER_SUB)}</p><p><a class="foot-top" href="/">最新の予報を見る</a></p></div>
{_foot_cols()}</div>
<div class="foot-notice"><p>{esc(config.FOOT_DISCLAIMER)}</p>
<p>{esc(config.FOOT_AGE)}{sitekit.out_link(config.HELP_URL, "困ったときの相談先（依存症対策全国センター）", "help", "footer")}</p>
<p>{esc(config.FOOT_TM)}</p>
<p>くじの購入と正式な結果は公式サイト（{sitekit.out_link(config.OFFICIAL_URL, config.OFFICIAL_URL, "official", "footer")}）で確かめてください。</p></div>
<p class="foot-links foot-end"><span class="copy">© 2026 {esc(config.SITE_NAME)}</span><a href="/operator/">運営者情報</a><a href="/privacy/">プライバシー</a><a href="/contact/">お問い合わせ</a>{sitekit.out_link(config.X_URL, "X（@scoreyoho）", "x", "footer")}<span>{sister}</span></p>
</div></footer>
<nav class="tabbar" aria-label="スマホ用メニュー">{_nav_links(path, icons=True)}</nav>
<a class="to-top" href="#" hidden>上へ</a>
<dialog class="sheet" id="sy-sheet" aria-labelledby="sy-sheet-title"><div class="sheet-head"><h2 id="sy-sheet-title"></h2><button type="button" class="icon-btn" data-sheet-close title="閉じる" aria-label="閉じる">{ui.ic("close", 22)}</button></div><div class="sheet-body"></div></dialog>
<div class="toast" role="status" aria-live="polite"></div>
</body></html>
"""


def write(path: str, html_text: str) -> None:
    """サイトのパス（"/game/x/" や "/404.html"）に書く。"""
    rel = path.lstrip("/")
    p = OUT / rel / "index.html" if (not rel or rel.endswith("/")) else OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html_text, encoding="utf-8")


def load_quick(data_dir: Path) -> dict:
    """Bリーグ公式の速報スコア（scraper/quick.py）：{gid: {"home_score", "away_score", "at"}}。表示だけに使う。"""
    out = {}
    for p in sorted((data_dir / "quick").glob("*.json")):
        out.update(json.loads(p.read_text(encoding="utf-8")))
    return out


def load(root: Path) -> dict:
    """Game・予報・台帳・Options・BGame をまとめて読む。"""
    data_dir, pred_dir = root / "data", root / "predictions"
    games = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((data_dir / "winner" / "games").glob("*.json"))}
    preds = {}
    for p in sorted(pred_dir.glob("*/*.json")):
        pr = forecast.read_pred(p)          # 壊れたファイルは、その1試合だけ飛ばす（pages の最後の手順で失敗にして知らせる）
        if pr:
            preds[pr["gid"]] = pr
    now = common.now_jst()
    ledger = {r["gid"]: r for r in score.build_ledger(root, now.strftime("%Y%m%d"))}
    op = data_dir / "winner" / "basket_options.json"
    options = json.loads(op.read_text(encoding="utf-8")) if op.exists() else []
    bgames: dict[str, list[dict]] = {}
    for p in sorted((data_dir / "bleague").glob("*/*.json")):
        for b in json.loads(p.read_text(encoding="utf-8")).values():
            bgames.setdefault(b.get("league", ""), []).append(b)
    sh = data_dir / "soccer" / "hist.json"
    shist = json.loads(sh.read_text(encoding="utf-8")) if sh.exists() else {}
    rp = data_dir / "winner" / "results.json"
    wresults = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else {}
    payouts = {gid: r["payout_yen"] for gid, r in wresults.items() if r.get("payout_yen")}
    return {"games": games, "preds": preds, "ledger": ledger, "options": options, "bgames": bgames, "shist": shist, "now": now,
            "payouts": payouts, "wresults": wresults, "fixtures": preview_pages.load(root), "bschedule": bseason_pages.load(root),
            "quick": load_quick(data_dir), "votes": vote_pages.load(root, games)}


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
    items = "".join(f'<li><b class="mk">{m}</b>{esc(sitekit.olabel(pred, no, options, g["home"], g["away"]))}'
                    f'<span class="num">{pred["probs"][no - 1]}%</span></li>' for m, no in pred["marks"].items())
    return f'<ul class="marks">{items}</ul>'


def _prob_table(pred: dict, options: list[dict], g: dict) -> str:
    rows = "".join(f'<tr><td>{o["no"]}</td><td>{esc(bands.label(o["no"], options, g["home"], g["away"]))}</td>'
                   f'<td class="num">{pred["probs"][o["no"] - 1]}%</td></tr>' for o in options)
    return (f'<details class="probs"><summary>16通りの確率を表で見る</summary><table class="tbl"><thead><tr><th>番号</th>'
            f'<th>選択肢</th><th class="num">確率</th></tr></thead><tbody>{rows}</tbody></table></details>')


def sim_section(g: dict, pred: dict, options: list[dict]) -> str:
    """「この試合を1万回くり返したら」：予報の確率を回数に言いかえる（100個の点の1つが100試合。ホームの勝ちを先に並べる）。"""
    c = sitekit.sim_counts(pred, options)
    home, away = esc(g["home"]), esc(g["away"])
    nh = c["home"] // 100
    dots = '<i class="h"></i>' * nh + '<i class="a"></i>' * (100 - nh)
    ot = f'<span class="sim-w">（うち延長戦 約{c["ot"]:,}回）</span>' if c["ot"] else ""
    return (f'<section class="sec sim"><h2>この試合を1万回くり返したら</h2>'
            f'<p class="note">予報の確率どおりに1万回くり返したとすると、平均してこうなる。</p><div class="sim-body">'
            f'<div class="sim-grid" role="img" aria-label="100試合のうち{home}の勝ちが{nh}試合、{away}の勝ちが{100 - nh}試合">{dots}</div>'
            f'<div class="sim-text"><p class="sim-key"><b class="kh"></b>{home}の勝ち<b class="ka"></b>{away}の勝ち（点1つが100試合）</p>'
            f'<p class="sim-wins"><span class="sim-w">{home}の勝ち {c["home"]:,}回（{c["home"] // 100}%）</span>　'
            f'<span class="sim-w">{away}の勝ち {c["away"]:,}回（{c["away"] // 100}%）</span></p>'
            f'<p class="sim-more"><span class="sim-w">3点差以内の接戦 {c["close"]:,}回</span>{ot}　'
            f'<span class="sim-w">10点差以上 {c["big"]:,}回</span></p></div></div></section>')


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
            f"<tbody>{body}</tbody></table>")   # 出典といつまでの結果かは、この節の最後（recent_html）に書く


def recent_html(g: dict, bgames: list[dict]) -> str:
    """両チームの直近5試合と、今季の同じ対戦（どちらもこの試合の日より前に終わった試合だけ。新しい順）。"""
    def md(d: str) -> str:
        return f"{int(d[4:6])}/{int(d[6:8])}"

    def team_block(team: str, cls: str) -> str:
        gs = form.team_games(bgames, team, g["date"])[:5]
        if not gs:
            lines = '<p class="note">今季の試合はまだ無い。</p>'
        else:
            lis = "".join(f'<li>{md(x["date"])} {"○" if x["margin"] > 0 else "●"} {x["pf"]}-{x["pa"]} {esc(x["opp"])}'
                          f'（{"ホーム" if x["home"] else "アウェイ"}）</li>' for x in gs)
            lines = f'<ol class="rg">{lis}</ol>'
        return f'<div><p class="rc-team {cls}">{esc(team)}</p>{lines}</div>'

    home, away = g["home"], g["away"]
    # どこまでの結果を使ったか。土曜の夜に作る日曜の試合ページは、土曜の結果をまだ取り込んでいないことがあるので、
    # 「初めての対戦」と言い切らずに、いつまでの結果かを書く
    asof = form.last_final_date(bgames, g["date"])
    meets = [x for x in form.team_games(bgames, home, g["date"]) if teams.norm(x["opp"]) == teams.norm(away)]
    if meets:
        lis = "".join(
            f'<li>{md(x["date"])} {esc(home)} {x["pf"]}-{x["pa"]} {esc(away)}（{esc(home)}のホーム）</li>' if x["home"] else
            f'<li>{md(x["date"])} {esc(away)} {x["pa"]}-{x["pf"]} {esc(home)}（{esc(away)}のホーム）</li>' for x in meets)
        h2h = f'<ul class="h2h">{lis}</ul>'
    else:
        h2h = f"<p>{md(asof)}までの結果に、今季の対戦は無い。</p>" if asof else "<p>今季の対戦は無い。</p>"
    src = f"Bリーグ公式の試合結果から（{md(asof)}の試合まで）。" if asof else "Bリーグ公式の試合結果から。"
    return (f'<h3>直近5試合（この試合の前まで）</h3><div class="rc-cols">{team_block(home, "t-home")}{team_block(away, "t-away")}</div>'
            f'<h3>今季の対戦</h3>{h2h}<p class="note">{src}</p>')


def _fmt_at(at: str) -> str:
    try:
        t = datetime.fromisoformat(at)
        return f"{t.month}/{t.day} {t:%H:%M}"
    except ValueError:
        return at


def play_data(g: dict, pred: dict, options: list[dict], data: dict) -> dict:
    """試合シミュレーションの材料（ブラウザの gamesim.js が、予報と同じ確率で1試合を抽選する）。"""
    bg = data["bgames"].get(g["league"], [])
    hf, af = form.team_form(bg, g["home"], g["date"]), form.team_form(bg, g["away"], g["date"])
    row = data["ledger"].get(g["gid"])
    result = None
    if row and row.get("status") in ("当せん", "特払") and _int_or_none(row.get("home_score")) is not None \
            and _int_or_none(row.get("away_score")) is not None:
        result = {"home": _int_or_none(row["home_score"]), "away": _int_or_none(row["away_score"]),
                  "win_no": _int_or_none(row.get("win_no"))}
    bl = [{"no": o["no"], "side": o["side"], "lo": o["lo"], "hi": o["hi"],
           "label": bands.label(o["no"], options, g["home"], g["away"]), "p": pred["probs"][o["no"] - 1]} for o in options]
    return {"home": g["home"], "away": g["away"], "mu": pred["mu"], "sigma": pred["sigma"],
            "total": form.expected_total(hf, af, form.league_total(bg, g["date"])),
            "bands": bl, "marks": pred["marks"], "result": result}


def play_section(g: dict, pred: dict, options: list[dict], data: dict) -> str:
    """「この試合をシミュレーションで見る」の欄。材料は JSON で埋め込み（「</」は「<\\/」にして script を閉じさせない）、
    動かすのは gamesim.js。自動では動かさない。"""
    d = json.dumps(play_data(g, pred, options, data), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (f'<section class="sec play" id="play"><h2>この試合をシミュレーションで見る</h2>'
            f'<p class="note">予報の確率から抽選した1つの例で、実際の試合の結果ではない。「試合開始」を押すと動く。</p>'
            f'<script type="application/json" class="play-data">{d}</script><div class="play-root"></div>'
            f'<noscript><p class="note">シミュレーションは JavaScript で動く。</p></noscript>'
            f'<script src="/gamesim.js?v={_ver("gamesim.js")}" defer></script></section>')


def _start_iso(g: dict) -> str:
    """試合の開始（日本時間の ISO 8601）。"""
    return f"{g['date'][:4]}-{g['date'][4:6]}-{g['date'][6:8]}T{g['tipoff']}:00+09:00"


def _organizer(league: str) -> tuple[str, str] | None:
    """大会を主催する団体（名前, 公式サイト）。"""
    if league.startswith("B."):
        return "B.LEAGUE", "https://www.bleague.jp/"
    if league.startswith("J") or league == "リーグカップ戦":
        return "Jリーグ", "https://www.jleague.jp/"
    if league == "天皇杯":
        return "日本サッカー協会", "https://www.jfa.jp/"
    return None


def event_ld(g: dict, pred: dict, row: dict | None, desc: str, sport: str = "", image: str = "") -> dict:
    """試合の構造化データ（SportsEvent）。不成立の試合は EventCancelled。"""
    sport = sport or ("Soccer" if sitekit.is_soccer(g) else "Basketball")
    url = f"{config.BASE_URL}/game/{g['gid']}/"
    cancelled = bool(row) and row.get("status") == "不成立"
    out = {"@type": "SportsEvent", "@id": f"{url}#event", "name": f"{g['home']} vs {g['away']}", "startDate": _start_iso(g),
           "eventStatus": "https://schema.org/EventCancelled" if cancelled else "https://schema.org/EventScheduled",
           "homeTeam": {"@type": "SportsTeam", "name": g.get("home_full") or g["home"]},
           "awayTeam": {"@type": "SportsTeam", "name": g.get("away_full") or g["away"]},
           "sport": sport, "url": url, "description": desc,
           "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode"}
    org = _organizer(g.get("league", ""))
    if org:
        out["organizer"] = {"@type": "SportsOrganization", "name": org[0], "url": org[1]}
    if image:
        out["image"] = image
    if g.get("venue"):
        out["location"] = {"@type": "Place", "name": g["venue"]}
    return out


def game_modified(g: dict, pred: dict, row: dict | None) -> str:
    """試合ページが最後に変わった時刻（ISO 8601）：予報の最後の更新。結果の出た試合は、試合の日の23時以降。"""
    ups = [datetime.fromisoformat(u["at"]) for u in pred.get("updates", []) if u.get("at")]
    last = max(ups) if ups else datetime.fromisoformat(_start_iso(g))
    if row:
        last = max(last, datetime.fromisoformat(_start_iso(g)).replace(hour=23, minute=0))
    return last.isoformat()


def webpage_ld(url: str, title: str, desc: str, modified: str, about: str = "", published: str = "") -> dict:
    out = {"@type": "WebPage", "url": url, "name": title, "description": desc, "inLanguage": "ja", "dateModified": modified,
           "isPartOf": {"@id": f"{config.BASE_URL}/#site"}, "publisher": {"@id": f"{config.BASE_URL}/#org"}}
    if published:
        out["datePublished"] = min(published, modified)
    if about:
        out["mainEntity"] = {"@id": about}
    return out


def _day_order(date: str, data: dict) -> list[dict]:
    """その日の試合を、開始時刻・リーグ・gid の順に。"""
    return sorted(data["games"].get(date, {}).values(), key=lambda x: (x["tipoff"], _league_key(x), x["gid"]))


def game_nav(g: dict, data: dict) -> str:
    """試合ページの下：同じ日のほかの試合、前後の試合（予報のある試合の中で）、成績と予報の方法へのリンク。"""
    day = _day_order(g["date"], data)
    now, preds = data["now"], data["preds"]
    items = []
    for o in day:
        if o["gid"] == g["gid"]:
            continue
        pred = preds.get(o["gid"])
        passed = sitekit.deadline_passed(o, now)
        name = f'{esc(o["home"])} vs {esc(o["away"])}'
        if pred:
            no = pred["marks"]["◎"]
            state = (sitekit.split_html(data["ledger"].get(o["gid"]), pred, data["options"]) if passed
                     else esc(f'◎ {sitekit.olabel(pred, no, data["options"], o["home"], o["away"])}（{pred["probs"][no - 1]}%）'))
            items.append(f'<li><a href="/game/{o["gid"]}/">{name}</a><span>{esc(o["tipoff"])}・{state}</span></li>')
        else:
            items.append(f'<li><span>{name}</span><span>{esc(o["tipoff"])}・{"予報なし" if passed else "予報待ち"}</span></li>')
    others = (f'<section class="sec others"><h2>同じ日のほかの試合</h2><ul class="rc">{"".join(items)}</ul></section>' if items else "")
    seq = [o for o in day if o["gid"] in preds]
    i = next((k for k, o in enumerate(seq) if o["gid"] == g["gid"]), None)
    prev = seq[i - 1] if i else None
    nxt = seq[i + 1] if i is not None and i + 1 < len(seq) else None
    a = (f'<a rel="prev" href="/game/{prev["gid"]}/">前の試合：{esc(prev["home"])} vs {esc(prev["away"])}</a>' if prev else "<span></span>")
    b = (f'<a rel="next" href="/game/{nxt["gid"]}/">次の試合：{esc(nxt["home"])} vs {esc(nxt["away"])}</a>' if nxt else "<span></span>")
    nav = f'<nav class="gamenav" aria-label="前後の試合">{a}{b}</nav>' if (prev or nxt) else ""
    links = (f'<p class="more"><a href="/day/{g["date"]}/">{esc(sitekit.fmt_md(g["date"]))}の全試合</a><a href="/about/">予報の見方（予報の方法）</a>'
             '<a href="/results/">予報の答え合わせ</a><a href="/strategy/">買い方別の回収率</a></p>')
    return others + nav + links


def _deadline_text(g: dict) -> str:
    """締切の日時（「12月20日（日）14:50」）。読めなければ空。"""
    try:
        t = datetime.fromisoformat(g["deadline"])
    except (KeyError, TypeError, ValueError):
        return ""
    return f"{sitekit.fmt_md(t.strftime('%Y%m%d'))}{t:%H:%M}"


def buy_box(g: dict, row: dict | None, passed: bool) -> str:
    """確率の表のすぐ下に置く「この試合のくじ」の箱：締切、公式サイト、広告（PR）、19歳未満の注意。
    結果の出た試合には出さない。締切を過ぎた試合は「販売は終わった」だけ（広告は出さない）。
    ページを作ったあとに締切が来ることがあるので、app.js が data-deadline を見て、締切のあとは「販売は終わった」に替える。
    ふたご（キックとダンク）は出さない（ふたりは買うことをすすめない設定）。あおる言い方・赤い秒読みは使わない。"""
    if row:
        return ""
    closed = '<p class="bb-closed">この試合のくじの販売は終わりました。</p>'
    if passed:
        return f'<aside class="buybox is-closed">{closed}</aside>'
    dl = _deadline_text(g)
    return (f'<aside class="buybox" data-deadline="{esc(g.get("deadline", ""))}"><div class="bb-open">'
            f'<p class="bb-head">この試合のくじ{f"　<b>締切 {esc(dl)}</b>" if dl else ""}</p>'
            f'<p>公式サイト（{sitekit.out_link(config.OFFICIAL_URL, "toto-dream.com", "official", "game-top")}）、または'
            f'{sitekit.pr_link(config.TOTO_AFF_URL, "楽天toto", "game-top")}で買えます（締切は試合開始の10分前。<a href="/howto/">買い方</a>）。</p>'
            f'<p class="note">19歳未満の方は買えません。買うかどうかは、ご自身の判断で決めてください。</p></div>'
            f'<div class="bb-after" hidden>{closed}</div></aside>')


def full_names(g: dict, data: dict) -> dict[str, str]:
    """両チームの正式名。くじの詳細を取るまで試合の記録に無いので、無ければチームの台帳（前の試合で分かった名前）から引く。"""
    return {side: g.get(f"{side}_full") or entry_pages.full_name(data, g, side) for side in ("home", "away")}


def match_h1(g: dict, data: dict) -> str:
    """試合ページの見出し：くじの表記の対戦と、その下に小さく正式名（正式名で探す人にも、見出しで試合が分かるように）。"""
    full = full_names(g, data)
    star = ui.fav_btn("game", g["gid"], f'{g["home"]} vs {g["away"]}', f'/game/{g["gid"]}/',
                      f'{g["league"]}　{sitekit.fmt_md(g["date"])} {g["tipoff"]}')
    return (f'<div class="h1-row"><h1 class="match"><span class="t-home">{esc(g["home"])}</span><span class="vs">vs</span><span class="t-away">{esc(g["away"])}</span>'
            f'<span class="fullnames">{esc(full["home"])}（ホーム）対 {esc(full["away"])}（アウェイ）</span></h1>{star}</div>')


def _result_words(row: dict | None) -> tuple[str, str]:
    """結果の出た試合の（題名に入れるスコア, 説明の先頭に置く文）。スコアの無いもの（結果待ち・不成立・特払い）は、題名は空。"""
    if not row:
        return "", ""
    if row.get("status") == "不成立":
        return "", "この試合は中止（くじは不成立）。"
    if row.get("status") != "当せん":
        return "", ""
    s = f"{row['home_score']}-{row['away_score']}"
    return s, f"結果は{s}（{sitekit.won_text(row)}）。"


def build_game(g: dict, pred: dict, row: dict | None, data: dict) -> None:
    opts = data["options"]
    passed = sitekit.deadline_passed(g, data["now"])
    league = g["league"] + (f" {g['section']}" if g.get("section") else "")
    result_html = result_section(g, row, passed, sitekit.review_line(g, pred, row, data["options"]), sitekit.quick_of(data, g, row))
    ups = "".join(f"<li><time>{esc(_fmt_at(u.get('at', '')))}</time>{esc(u.get('text', ''))}</li>" for u in pred.get("updates", []))
    pts = "".join(f"<li>{esc(p)}</li>" for p in pred.get("points", []))
    made = "（定期の予報が間に合わなかったため、予備の仕組みで作った予報）" if pred.get("made_by") == "予備" else ""
    soc = sitekit.is_soccer(g)
    if soc:
        fc_html = soccer_pages.chart(pred, g["home"], g["away"]) + f'<p class="note">{esc(soccer_pages.CHART_NOTE)}</p>'
        table_html = soccer_pages.prob_table(pred, g)
        extra_html = soccer_pages.sim_section(g, pred) + soccer_pages.play_section(g, pred, row, _ver("soccersim.js"))
        form_html = soccer_pages.form_table(g, data["shist"]) + soccer_pages.recent_html(g, data["shist"])
    else:
        fc_html = chart(pred, opts, g["home"], g["away"])
        table_html = _prob_table(pred, opts, g)
        extra_html = vs_section(g, pred, opts) + sim_section(g, pred, opts) + play_section(g, pred, opts, data)
        form_html = _form_table(g, data) + recent_html(g, data["bgames"].get(g["league"], []))
    body = f"""<article class="game">
<p class="crumb"><a href="/">トップ</a> › <a href="/day/{g['date']}/">{esc(sitekit.fmt_md(g['date']))}の試合</a>・{esc(league)}</p>
{match_h1(g, data)}
<p class="lead">{esc(sitekit.lead_text(g, pred, opts))}</p>
{entry_pages.team_chips(data, g)}
{result_html if row else ""}
<section class="sec"><h2>スコア予報</h2>
{fc_html}
{_marks_list(pred, opts, g)}
<p class="conf">読みやすさ <b>{twins.wx(pred.get('confidence')) or '—'}</b>{sitekit.skip_tag(pred)}（{esc(sitekit.conf_note(pred))}）</p>{SKIP_NOTE if score.is_skip(pred) else ""}
{table_html}
{buy_box(g, row, passed)}
</section>
<section class="sec"><h2>見立て</h2><p>{esc(pred.get('summary', ''))}{made}</p><ul class="points">{pts}</ul></section>
{extra_html}
<section class="sec"><h2>チームの調子</h2>{form_html}{entry_pages.team_links(data, g)}</section>
<section class="sec"><h2>予報の更新</h2><ol class="updates">{ups}</ol></section>
{"" if row else result_html}
{sitekit.share_html(f"/game/{g['gid']}/", f"{g['home']} vs {g['away']}（{sitekit.fmt_md(g['date'])}）のスコア予報", "game")}
{game_nav(g, data)}
<aside class="buy"><p>くじは公式サイト（{sitekit.out_link(config.OFFICIAL_URL, config.OFFICIAL_URL, "official", "game")}）で買えます。締切は試合開始の10分前（ネット購入）です。</p>
<p>{sitekit.pr_link(config.TOTO_AFF_URL, "楽天toto", "game")}でも、ネットで買えます（利用登録は無料。19歳未満の方は買えません）。</p></aside>
</article>"""
    score_text, result_text = _result_words(row)
    title = f"{game_title(g, data, score_text)}｜{config.SITE_NAME}"
    h, a = sitekit.win_pct(pred, opts)
    no = pred["marks"]["◎"]
    draw = f"・引き分け {sitekit.draw_pct(pred)}%" if soc else ""
    desc = (f"{sitekit.fmt_md_plain(g['date'])} {g['tipoff']}、{league} {g['home']} vs {g['away']}{'のAI予想と結果。' if score_text else 'のAI予想。'}"
            f"{result_text}{'予想では、' if score_text else ''}{sitekit.pick_text(g, pred)}勝つ確率は{g['home']} {h}%{draw}・{g['away']} {a}%。"
            f"いちばん起きやすい{'スコア' if soc else '点差'}は「{sitekit.olabel(pred, no, opts, g['home'], g['away'])}」（{pred['probs'][no - 1]}%）。")
    path = f"/game/{g['gid']}/"
    url = f"{config.BASE_URL}{path}"
    ups0 = [u["at"] for u in pred.get("updates", []) if u.get("at")]
    published = datetime.fromisoformat(min(ups0)).isoformat() if ups0 else ""
    lds = [webpage_ld(url, title, desc, game_modified(g, pred, row), about=f"{url}#event", published=published),
           event_ld(g, pred, row, sitekit.lead_text(g, pred, opts), image=config.BASE_URL + og_path(g, data))]
    crumbs = [(f"{sitekit.fmt_md(g['date'])}の試合", f"/day/{g['date']}/"), (f"{g['home']} vs {g['away']}", path)]
    write(path, page(title, body, path, desc=desc, og_image=og_path(g, data), crumbs=crumbs, ld_items=lds, og_type="article"))


def _early_html(g: dict, data: dict) -> str:
    """仮の予報（式の数だけ。◎〇▲は出さない）。"""
    soc = sitekit.is_soccer(g)
    what = "スコア" if soc else "点差"
    pred = preview_pages.early(g, data)
    tail = (f'<p class="more"><a href="/day/{g["date"]}/">{esc(sitekit.fmt_md(g["date"]))}の全試合</a><a href="/about/">予報の方法</a><a href="/results/">予報の答え合わせ</a></p>')
    if not pred:
        return f'<section class="sec"><h2>スコア予報</h2><p>予報は前日の夜（21時台）に出します。</p>{tail}</section>'
    h, a = sitekit.win_pct(pred, data["options"])
    d = sitekit.draw_pct(pred)
    fav, fp = (g["home"], h) if h >= a else (g["away"], a)
    bar = (f'<div class="early-bar" role="img" aria-label="勝つ確率"><span class="eb-h" style="flex:{h}">{esc(g["home"])} {h}%</span>'
           + (f'<span class="eb-d" style="flex:{d}">分 {d}%</span>' if d is not None else "")
           + f'<span class="eb-a" style="flex:{a}">{a}% {esc(g["away"])}</span></div>')
    if soc:
        line = f'{esc(fav)}が勝つ確率は{fp}%、引き分けは{d}%。'
    else:
        mu = pred.get("mu", 0)
        line = f'{esc(fav)}が勝つ確率は{fp}%。点差の見込みは{esc(fav)}の{sitekit.margin_pts(mu)}点差前後。' if abs(mu) >= 1.5 else f'ほぼ互角（{esc(fav)} {fp}%）。点差の見込みは3点差以内。'
    upd = data["now"].strftime("%-m/%-d %-H:%M")
    return (f'<section class="sec"><h2>スコア予報 <span class="early-tag">仮</span></h2>'
            f'<p class="early-lead">{line}</p>{bar}'
            f'<p class="note">仮の予報（{upd}時点）。今季の試合結果だけから式で計算し、毎日計算し直す。'
            f'{what}ごとの確率と◎〇▲、AIの見立ては、前日の夜（21時台）の本予報で出す（仮の数字から変わることがある）。成績に数えるのは本予報だけ。</p>'
            f'{tail}</section>{buy_box(g, None, False)}')


def build_game_wait(g: dict, data: dict) -> None:
    """予報の出る前の試合ページ（対戦・日時・両チームの調子）。検索に早く載るように、対戦が決まった時点で出す。
    前日の夜に予報が出ると、同じ住所が予報つきのページ（build_game）に変わる。予報の出ないまま締切を過ぎたら、そう書いて検索から外す。"""
    league = g["league"] + (f" {g['section']}" if g.get("section") else "")
    soc = sitekit.is_soccer(g)
    if soc:
        form_html = soccer_pages.form_table(g, data["shist"]) + soccer_pages.recent_html(g, data["shist"])
    else:
        form_html = _form_table(g, data) + recent_html(g, data["bgames"].get(g["league"], []))
    md = sitekit.fmt_md(g["date"])
    venue = f"、{g['venue']}" if g.get("venue") else ""
    full = full_names(g, data)
    passed = sitekit.deadline_passed(g, data["now"])
    early = None if passed else preview_pages.early(g, data)
    buy = "" if passed else (
        f'<aside class="buy"><p>くじは公式サイト（{sitekit.out_link(config.OFFICIAL_URL, config.OFFICIAL_URL, "official", "game-wait")}）で買えます。'
        '締切は試合開始の10分前（ネット購入）です。19歳未満の方は買えません。</p></aside>')
    body = f"""<article class="game">
<p class="crumb"><a href="/">トップ</a> › <a href="/day/{g['date']}/">{esc(md)}の試合</a>・{esc(league)}</p>
{match_h1(g, data)}
<p class="lead">{esc(md)} {esc(g['tipoff'])}開始{esc(venue)}。{esc(league)}。</p>
{entry_pages.team_chips(data, g)}
{_none_html(g) if passed else _early_html(g, data)}
<section class="sec"><h2>チームの調子</h2>{form_html}{entry_pages.team_links(data, g)}</section>
{buy}
</article>"""
    title = f"{game_title(g, data)}｜{config.SITE_NAME}"
    what = "スコア" if soc else "点差"
    if early:
        h, a = sitekit.win_pct(early, data["options"])
        draw = f"・引き分け {sitekit.draw_pct(early)}%" if soc else ""
        desc = (f"{sitekit.fmt_md_plain(g['date'])} {g['tipoff']}、{league} {g['home']} vs {g['away']}。"
                f"勝つ確率の仮の予想は{g['home']} {h}%{draw}・{g['away']} {a}%。{what}ごとの確率と◎〇▲は前日の夜に出る。")
    elif passed:
        desc = f"{sitekit.fmt_md_plain(g['date'])} {g['tipoff']}、{league} {g['home']} vs {g['away']}。この試合の予報は出せなかった。"
    else:
        desc = (f"{sitekit.fmt_md_plain(g['date'])} {g['tipoff']}、{league} {g['home']} vs {g['away']}。両チームの今季の成績と直近の試合。"
                f"AIの予想（勝つ確率と{what}の確率）は前日の夜に出る。")
    path = f"/game/{g['gid']}/"
    url = f"{config.BASE_URL}{path}"
    crumbs = [(f"{md}の試合", f"/day/{g['date']}/"), (f"{g['home']} vs {g['away']}", path)]
    gl = dict(g, home_full=full["home"], away_full=full["away"])
    lds = [webpage_ld(url, title, desc, data["now"].isoformat(timespec="seconds"), about=f"{url}#event"), event_ld(gl, {}, None, desc)]
    write(path, page(title, body, path, desc=desc, crumbs=crumbs, ld_items=lds, og_type="article", noindex=passed))


def _none_html(g: dict) -> str:
    """予報を出せないまま締切を過ぎた試合の欄。共有されたリンクや検索から来た人に「見つかりません」を出さないよう、ページは残す（検索には出さない）。"""
    return (f'<section class="sec"><h2>スコア予報</h2><p>この試合の予報は、締切までに出せなかった。成績にも数えていない。</p>'
            f'<p class="more"><a href="/day/{g["date"]}/">{esc(sitekit.fmt_md(g["date"]))}の全試合</a><a href="/results/">予報の答え合わせ</a></p></section>')


def result_section(g: dict, row: dict | None, passed: bool, review: str = "", quick: dict | None = None) -> str:
    """試合ページの「結果」。的中ならよろこぶ顔、外れならしょんぼり顔の、ふたご（その試合の競技の子）を添える。
    review は答え合わせのひとこと（予報の見込みと実際。sitekit.review_line）。"""
    if quick and not row:
        return (f'<section class="sec result"><h2>結果</h2><p><span>{esc(sitekit.quick_line(g, quick))}</span></p>'
                f'<div class="review">{sitekit.QUICK_NOTE}</div></section>')
    result = sitekit.result_line(row, passed)
    rclass = "hit" if "的中" in result else "miss" if "外れ" in result else ""
    face = twins.img(twins.face(g, rclass == "hit"), 80) if rclass else ""
    text = esc(result)
    for v in sitekit.VERDICTS + ("外れ",):          # 的中・外れの言葉を、一覧と同じ札にする
        if f"　{v}" in text:
            tag = '<span class="v-miss">外れ</span>' if v == "外れ" else f'<b class="v-hit">{v}</b>'
            text = text.replace(f"　{v}", f"　{tag}", 1)
            break
    more = f'<div class="review">{esc(review)}</div>' if review else ""
    return f'<section class="sec result {rclass}"><h2>結果</h2><p><span>{text}</span>{face}</p>{more}</section>'


def game_title(g: dict, data: dict | None = None, result: str = "") -> str:
    """試合ページの題名（サイト名の前まで）。検索する人の言葉に合わせて「予想」を入れる。見出しと本文は「予報」のまま。
    data があればチームは正式名（略称はJリーグとBリーグで重なる）。result（「91-67」）があれば、終わった試合として結果も入れる。"""
    what = "スコア" if sitekit.is_soccer(g) else "点差"
    n = full_names(g, data) if data else g
    if result:
        return f"{n['home']} 対 {n['away']}の予想と結果 {result}（{sitekit.fmt_md_plain(g['date'])}・{g['league']}）"
    return f"{n['home']} 対 {n['away']}の予想（{sitekit.fmt_md_plain(g['date'])}・{g['league']}）{what}の確率"


def vs_section(g: dict, pred: dict, options: list[dict]) -> str:
    """「AI vs あなた」：点差の16通りのボタン（左がホームの大差勝ち、右がアウェイの大差勝ち。予報の図と同じ並び）。
    選ぶ・変える・結果を出すのは vs.js。サーバーの URL（VS_API）が無いときは何も出さない。購入のリンクは置かない。"""
    if not config.VS_API:
        return ""
    ai = pred["marks"]["◎"]
    by_no = {o["no"]: o for o in options}

    def btn(no: int) -> str:
        o = by_no[no]
        side = "h" if o["side"] == "home" else "a"
        short = f'{o["lo"]}〜{o["hi"]}' if o["hi"] else f'{o["lo"]}〜'
        mark = '<span class="vs-ai">AI◎</span>' if no == ai else ""
        return (f'<button type="button" class="vs-b {side}{" ai" if no == ai else ""}" data-no="{no}" aria-pressed="false" '
                f'aria-label="{esc(bands.label(no, options, g["home"], g["away"]))}">{esc(short)}{mark}</button>')
    order = list(range(8, 0, -1)) + list(range(9, 17))
    return (f'<section class="sec vs" id="vs" data-vs-game data-api="{esc(config.VS_API)}" data-date="{esc(g["date"])}" '
            f'data-gid="{esc(g["gid"])}" data-deadline="{esc(g["deadline"])}" data-ai="{ai}" '
            f'data-home="{esc(g["home"])}" data-away="{esc(g["away"])}">'
            '<h2>AI vs あなた</h2>'
            '<p class="vs-lead">点差の16通りから1つ選んで、AIの◎と勝負する（無料・登録なし）。締切（試合開始の10分前）まで何度でも変えられる。</p>'
            f'<div class="vs-teams"><span class="t-home">{esc(g["home"])}の勝ち（点差）</span><span class="t-away">{esc(g["away"])}の勝ち（点差）</span></div>'
            f'<div class="vs-btns" role="group" aria-label="点差を選ぶ">{"".join(btn(n) for n in order)}</div>'
            '<form class="vs-name" hidden><label>ランキングに出す名前（2〜12文字）<input name="name" maxlength="24" autocomplete="nickname" required></label>'
            '<button type="submit">この名前で参加する</button></form>'
            '<p class="vs-msg" aria-live="polite"></p>'
            '<p class="note"><a href="/vs/">ランキングとルール</a></p></section>')


def og_path(g: dict, data: dict) -> str:
    """共有画像のパス。試合日から OG_DAYS 日以内の試合は試合の画像を作り、それより古い試合はサイト共通の画像にする。"""
    age = (data["now"].date() - datetime.strptime(g["date"], "%Y%m%d").date()).days
    if age > config.OG_DAYS or sitekit.is_soccer(g):      # サッカーの試合ごとの画像は、まだ作っていない
        return "/og/default.png"
    pred = data["preds"][g["gid"]]
    no = pred["marks"]["◎"]
    row = data["ledger"].get(g["gid"])
    og.game_image(OUT / "og" / "game" / f"{g['gid']}.png", f"{sitekit.fmt_md(g['date'])} {g['tipoff']}", g["league"],
                  g["home"], g["away"], bands.label(no, data["options"], g["home"], g["away"]), pred["probs"][no - 1],
                  sitekit.result_short(row, True) if row else None, probs=pred["probs"], marks=pred["marks"])
    return f"/og/game/{g['gid']}.png"


def build_default_image() -> None:
    """サイト共通の共有画像（/og/default.png）。"""
    og.site_image(OUT / "og" / "default.png", config.HEADER_SUB,
                  ["B.PREMIER・B.ONEの点差を、16通りの確率で予報", "外れも含めた的中率と回収率を公開"])


def page_og(path: str, title: str, label: str = "", **kw) -> str:
    """ページ専用の共有画像（/og/page/…png）を作って、そのパスを返す。title は「｜サイト名」の付いたページの題でよい。
    題の終わりの（…）は、題の下のひとことに回す。kw は og.page_image の sub・bars・stats・games などと、題を替える head。"""
    t = kw.pop("head", "") or title.split("｜")[0]
    m = re.fullmatch(r"(.+?)（([^（）]+)）", t)
    if m and not kw.get("sub"):
        t, kw["sub"] = m.group(1), m.group(2)
    rel = f"/og/page/{path.strip('/').replace('/', '-').removesuffix('.html') or 'index'}.png"
    og.page_image(OUT / rel.lstrip("/"), label, t, **kw)
    return rel


def _day_og(date: str, data: dict, n: int, word: str) -> str:
    """日付ページの共有画像：その日の試合と勝つ確率（本予報が無ければ仮の予報の数。どちらも無ければ対戦だけ）。"""
    rows = []
    for g in _day_order(date, data):
        pred = data["preds"].get(g["gid"]) or (None if sitekit.deadline_passed(g, data["now"]) else preview_pages.early(g, data))
        h, a = sitekit.win_pct(pred, data["options"]) if pred else (None, None)
        rows.append((g["home"], h, g["away"], a))
    return page_og(f"/day/{date}/", f"{sitekit.fmt_md(date)}の予報", "試合予報", sub=f"{word} 全{n}試合の勝つ確率",
                   games=rows[:4], more=max(0, len(rows) - 4))


# ---- 日付ページ ----

def day_rows(date: str, data: dict) -> dict[str, list[dict]]:
    """その日の試合をリーグごと・時刻順に。"""
    by: dict[str, list[dict]] = {}
    for g in sorted(data["games"].get(date, {}).values(), key=lambda x: (x["tipoff"], x["gid"])):
        by.setdefault(g["league"], []).append(g)
    return {k: by[k] for k in LEAGUE_ORDER + sorted(set(by) - set(LEAGUE_ORDER)) if k in by}


WIN_NOTE = "チーム名の横の%は、予報での勝つ確率。"
DRAW_NOTE = "サッカーは、残りが引き分けの確率。"


def _win_note(games: list[dict], data: dict) -> str:
    """勝つ確率の説明。予報のあるサッカーの試合が並ぶときは、引き分けの説明を足す。"""
    has = [g for g in games if g["gid"] in data["preds"]]
    if not has:
        return ""
    return WIN_NOTE + (DRAW_NOTE if any(sitekit.is_soccer(g) for g in has) else "")


def match_html(g: dict, pred: dict | None, options: list[dict]) -> str:
    """「ホーム vs アウェイ」。予報があれば、チーム名の横に勝つ確率（試合ページの「1万回」と同じ数字）。"""
    if not pred:
        return f'<span class="t-home">{esc(g["home"])}</span><span class="vs">vs</span><span class="t-away">{esc(g["away"])}</span>'
    h, a = sitekit.win_pct(pred, options)
    return (f'<span class="t-home">{esc(g["home"])}</span><b class="wp h">{h}%</b><span class="vs">vs</span>'
            f'<b class="wp a">{a}%</b><span class="t-away">{esc(g["away"])}</span>')


def game_cells(g: dict, data: dict) -> str:
    pred = data["preds"].get(g["gid"])
    row = data["ledger"].get(g["gid"])
    passed = sitekit.deadline_passed(g, data["now"])
    res = (sitekit.split_html(row, pred, data["options"]) if row and pred
           else esc(sitekit.quick_short(q)) if (q := sitekit.quick_of(data, g, row))
           else sitekit.verdict_html(sitekit.result_short(row, passed)))
    match = match_html(g, pred, data["options"])
    if not pred:   # 締切前は「予報待ち」。締切を過ぎたら「予報なし」で、採点もしないので結果の欄は「—」
        if not passed:
            match = f'<a href="/game/{g["gid"]}/">{match}</a>'
        return (f'<td>{esc(g["tipoff"])}</td><td>{match}</td><td>{"予報なし" if passed else preview_pages.early_short(g, data)}</td><td>—</td>'
                f'<td>{"—" if passed else res}</td>')
    no = pred["marks"]["◎"]
    pick = f'{esc(sitekit.olabel(pred, no, data["options"], g["home"], g["away"]))}（{pred["probs"][no - 1]}%）'
    return (f'<td>{esc(g["tipoff"])}</td><td><a href="/game/{g["gid"]}/">{match}</a></td><td>◎ {pick}<span class="ol">{esc(sitekit.outlook_short(g, pred))}</span></td>'
            f'<td>{twins.wx(pred.get("confidence")) or "—"}{sitekit.skip_tag(pred)}</td><td>{res}</td>')


# 読みやすさで並べ替え・絞り込みをする切り替え（app.js が動かす。JavaScript が無ければ出ない）。行の data-conf は自信度（A・B・C）のまま
CONF_PICK = ('<div class="confpick" data-confpick hidden><span>並べ方</span>'
             '<button type="button" data-conf-mode="time" aria-pressed="true">開始の早い順</button>'
             '<button type="button" data-conf-mode="conf" aria-pressed="false">読みやすい順</button>'
             '<button type="button" data-conf-mode="a" aria-pressed="false">晴れだけ</button>'
             '</div>')
CONF_NOTE = (f'<p class="note">読みやすさは、◎〇▲がどのくらい当たりやすそうかの目安で、{sitekit.WX_ORDER}の順に読みやすい（<a href="/about/">決め方</a>）。'
             'どの天気でも、外れることのほうが多い。'
             f'{sitekit.MODEL4_DAY}の試合から、くもりの試合は「見送り」として成績を分けて数える（予報は出す）。</p>')
SKIP_NOTE = ('<p class="note">くもりの試合は「見送り」。予報は出すが、成績は<a href="/results/#skip">見送りを除いた成績</a>と全試合の成績を分けて数える。</p>')


EARLY_NOTE = "「仮」は、今季の結果だけから式で出した勝つ確率で、本予報は前日の夜（21時台）に出す。"


def _win_words(g: dict, data: dict) -> str:
    """説明に出す1試合の勝つ確率：「宇都宮 78%・神戸 22%」。本予報が無ければ仮の予報の数。どちらも無ければ空。"""
    pred = data["preds"].get(g["gid"]) or (None if sitekit.deadline_passed(g, data["now"]) else preview_pages.early(g, data))
    if not pred:
        return ""
    h, a = sitekit.win_pct(pred, data["options"])
    return f"{g['home']} {h}%・{g['away']} {a}%"


def build_day(date: str, data: dict) -> None:
    md = sitekit.fmt_md(date)
    secs = []
    for league, gs in day_rows(date, data).items():
        trs = "".join(f'<tr data-conf="{esc((data["preds"].get(g["gid"]) or {}).get("confidence", ""))}">{game_cells(g, data)}</tr>' for g in gs)
        what = "スコア" if sitekit.is_soccer(gs[0]) else "点差"
        secs.append(f'<section class="sec"><h2>{esc(league)}</h2><table class="tbl day"><thead><tr><th>開始</th><th>対戦</th>'
                    f'<th>いちばん起きやすい{what}</th><th>読みやすさ</th><th>結果</th></tr></thead><tbody>{trs}</tbody></table></section>')
    day_games = list(data["games"].get(date, {}).values())
    has_pred = any(g["gid"] in data["preds"] for g in day_games)
    early = [g for g in _day_order(date, data) if g["gid"] not in data["preds"] and not sitekit.deadline_passed(g, data["now"])
             and preview_pages.early(g, data)]
    note = _win_note(day_games, data) + (EARLY_NOTE if early else "")
    word = sitekit.sports_word(day_games) or "Bリーグ"
    body = (f'<h1>{esc(md)}の予報</h1>{banner("games")}<p class="lead">{esc(md)}の{esc(word)}の試合（くじの対象）の予報と結果。{note}</p>'
            f'{CONF_PICK if has_pred else ""}{"".join(secs)}{CONF_NOTE if has_pred else ""}{entry_pages.day_teams(data, _day_order(date, data))}{day_nav(date, data)}')
    n = len(data["games"].get(date, {}))
    listed = [g for gs in day_rows(date, data).values() for g in gs if g["gid"] in data["preds"] or g in early]
    lds = [{"@type": "ItemList", "name": f"{md}の予報",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{config.BASE_URL}/game/{g['gid']}/",
                                 "name": f"{g['home']} vs {g['away']}"} for i, g in enumerate(listed)]}] if listed else []
    full = "Bリーグ（B.PREMIER・B.ONE）" if word == "Bリーグ" else word
    heads = [w for g in _day_order(date, data) if (w := _win_words(g, data))][:2]
    more = f"勝つ確率は、{'、'.join(heads)}{'など' if n > len(heads) else ''}。" if heads else ""
    write(f"/day/{date}/", page(f"{date[:4]}年{sitekit.fmt_md_plain(date)}の{word}予想（全{n}試合）｜{config.SITE_NAME}", body, f"/day/{date}/",
                                desc=f"{md}の{full}全{n}試合のAI予想と結果。{more}", noindex=not (has_pred or early),
                                og_image=_day_og(date, data, n, word) if has_pred or early else "/og/default.png",
                                crumbs=[DAYS_CRUMB, (f"{md}の予報", f"/day/{date}/")], ld_items=lds))


# ---- 日付の一覧 ----

DAYS_CRUMB = ("日付の一覧", "/days/")


def day_nav(date: str, data: dict) -> str:
    """日付ページの下の、前の日・日付の一覧・次の日（予報のある日と、これからの試合のある日の中で）。"""
    days = sorted(set(sitekit.forecast_days(data["games"], data["preds"])) | set(sitekit.upcoming_days(data["games"], data["now"])))
    prev = max((d for d in days if d < date), default=None)
    nxt = min((d for d in days if d > date), default=None)
    a = f'<a rel="prev" href="/day/{prev}/">前の日：{esc(sitekit.fmt_md(prev))}</a>' if prev else "<span></span>"
    b = f'<a rel="next" href="/day/{nxt}/">次の日：{esc(sitekit.fmt_md(nxt))}</a>' if nxt else "<span></span>"
    return f'<nav class="daynav" aria-label="日付">{a}<a href="/days/">日付の一覧</a>{b}</nav>'


def _day_line(d: str, data: dict) -> str:
    """日付の一覧の1行：その日の予報の数と、採点が済んでいれば的中と回収率。"""
    n = sum(1 for gid in data["games"].get(d, {}) if gid in data["preds"])
    rows = [r for r in data["ledger"].values() if r["date"] == d]
    s = score.summary(rows, score.DEFAULT, "0")
    today = data["now"].strftime("%Y%m%d")
    if s["games"]:
        state = f'的中{s["hits"]}試合・回収率{sitekit.roi_text(s["stake"], s["ret"])}'
    elif s["cancelled"]:
        state = "不成立"
    else:
        state = "試合前" if d > today else "今日" if d == today else "結果待ち"
    return (f'<li><a href="/day/{d}/">{esc(sitekit.fmt_md(d))}</a><span class="dl-n">予報{n}試合</span>'
            f'<span class="dl-s">{esc(state)}</span></li>')


def _ahead_list(days: list[str], data: dict) -> str:
    """これからの試合の日の一覧（日付のページへのリンクと、試合の数、予報の出かた）。"""
    lis = ""
    for d in days:
        gs = data["games"][d]
        n_pred = sum(gid in data["preds"] for gid in gs)
        state = ("予報あり" if n_pred == len(gs) else f"予報{n_pred}試合" if n_pred
                 else "仮の予報" if any(preview_pages.early(g, data) for g in gs.values()) else "予報待ち")
        lis += (f'<li><a href="/day/{d}/">{esc(sitekit.fmt_md(d))}</a><span class="dl-n">{esc(sitekit.sports_word(list(gs.values())))} {len(gs)}試合</span>'
                f'<span class="dl-s">{state}</span></li>')
    return f'<ul class="daylist">{lis}</ul>'


def days_body(days: list[str], data: dict) -> str:
    """日付の一覧の本文。新しい順に、月ごとの見出しで。"""
    head = ('<h1>日付の一覧</h1>' + banner("days") + '<p class="lead">これまでに予報を出した日。日付から、その日の全試合の予報と結果へ行ける。</p>')
    ahead = [d for d in sitekit.upcoming_days(data["games"], data["now"]) if d not in days]
    if ahead:
        head += f'<section class="sec"><h2>これからの試合</h2>{_ahead_list(ahead, data)}</section>'
    if not days:
        return head + "<p>まだ予報を出した日は無い。</p>"
    secs = []
    for ym in sorted({d[:6] for d in days}, reverse=True):
        lis = "".join(_day_line(d, data) for d in sorted((d for d in days if d[:6] == ym), reverse=True))
        secs.append(f'<section class="sec"><h2>{int(ym[:4])}年{int(ym[4:])}月</h2><ul class="daylist">{lis}</ul></section>')
    return head + "".join(secs)


def build_days(data: dict) -> None:
    days = sitekit.forecast_days(data["games"], data["preds"])
    write("/days/", page(f"日付の一覧（これまでの予報と結果）｜{config.SITE_NAME}", days_body(days, data), "/days/",
                         desc=f"{config.SITE_NAME}がこれまでに予報を出した日の一覧。日ごとの的中と回収率から、その日の予報と結果へ行ける。",
                         crumbs=[DAYS_CRUMB]))


# ---- トップ ----

def _pair(g: dict, score_text: str = "", size: int = 54) -> str:
    """ユニフォームの絵とチーム名を左右に並べたもの（左がホーム）。真ん中は「VS」か、終わった試合のスコア。"""
    soc = sitekit.is_soccer(g)
    mid = f'<strong class="score">{esc(score_text)}</strong>' if score_text else '<span class="vs">VS</span>'
    return (f'<span class="pair"><span class="pt">{ui.jersey("h", soc, size)}<span class="t-home">{esc(g["home"])}</span></span>{mid}'
            f'<span class="pt">{ui.jersey("a", soc, size)}<span class="t-away">{esc(g["away"])}</span></span></span>')


def _meter(g: dict, pred: dict, options: list[dict]) -> str:
    """勝つ確率の数字と帯（左がホーム、右がアウェイ。サッカーは真ん中に引き分け）。"""
    h, a = sitekit.win_pct(pred, options)
    d = sitekit.draw_pct(pred)
    mid = f"引き分け {d}%" if d is not None else "勝つ確率"
    bar_d = f'<i class="d" style="flex:{d}"></i>' if d is not None else ""
    return (f'<span class="prob"><span class="prob-nums"><b class="wp h">{h}<small>%</small></b><span>{mid}</span>'
            f'<b class="wp a">{a}<small>%</small></b></span>'
            f'<span class="meter" aria-hidden="true"><i class="h" style="flex:{h}"></i>{bar_d}<i class="a" style="flex:{a}"></i></span></span>')


def _next_row(g: dict, data: dict) -> str:
    """トップの試合カード。並べ替え・絞り込みに使う値（競技・開始時刻・高いほうの勝つ確率・読みやすさ）を data- に入れる。"""
    pred = data["preds"].get(g["gid"])
    soc = sitekit.is_soccer(g)
    passed = sitekit.deadline_passed(g, data["now"])
    href = f'/game/{g["gid"]}/'
    title = f'{g["home"]} vs {g["away"]}'
    sub = f"{g['league']}　{sitekit.fmt_md(g['date'])} {g['tipoff']}"
    head = (f'<p class="nx-head"><span class="nx-lg">{ui.ic("football" if soc else "ball", 18)}{esc(g["league"])}</span>'
            f'<span class="nx-time">{esc(g["tipoff"])} 開始</span>'
            f'{ui.fav_btn("game", g["gid"], title, href, sub)}</p>')
    top = 0
    if pred:
        no = pred["marks"]["◎"]
        top = max(sitekit.win_pct(pred, data["options"]) + ((sitekit.draw_pct(pred) or 0),))
        main = (f'<a class="nx-match" href="{href}">{_pair(g)}{_meter(g, pred, data["options"])}'
                f'<span class="nx-pick"><b class="honmei"><b class="mk">◎</b>本命</b>'
                f'<span>{esc(sitekit.olabel(pred, no, data["options"], g["home"], g["away"]))}</span>'
                f'<b class="nx-pct">{pred["probs"][no - 1]}%</b></span></a>')
        sp = sitekit.win_split(pred, data["options"])
        split = (f'<p class="nx-conf nx-out">{esc(g[sp[0]])}勝利の内訳：9点差以内 {sp[1]}%・10点差以上 {sp[2]}%</p>' if sp else "")
        foot = (f'{split}<p class="nx-conf nx-out">{esc(sitekit.outlook_short(g, pred))}</p>'
                f'<p class="nx-end"><span class="nx-conf">読みやすさ {twins.wx(pred.get("confidence"), 22) or "—"}{sitekit.skip_tag(pred)}</span>'
                f'<a class="nx-more" href="{href}">予報の詳細</a></p>')
    else:
        wait = "予報なし" if passed else preview_pages.early_short(g, data)
        inner = f'{_pair(g)}<span class="nx-wait">{wait}</span>'
        main = f'<span class="nx-match">{inner}</span>' if passed else f'<a class="nx-match" href="{href}">{inner}</a>'
        foot = "" if passed else f'<p class="nx-end"><span class="nx-conf"></span><a class="nx-more" href="{href}">試合のページ</a></p>'
    return (f'<li class="nx panel" data-conf="{esc((pred or {}).get("confidence", ""))}" data-sport="{"soccer" if soc else "basket"}" '
            f'data-time="{esc(g["tipoff"])}" data-top="{top}" data-id="game:{esc(g["gid"])}">{head}{main}{foot}</li>')


def _card_bar(gs: list[dict], has_pred: bool) -> str:
    """試合カードの上の操作：競技での絞り込み、並べ替え、カード・リストの切り替え。スクリプトが動くまでは隠しておく（app.js が出す）。"""
    n_s = sum(1 for g in gs if sitekit.is_soccer(g))
    pills = "".join(f'<button type="button" data-sport-pick="{k}" aria-pressed="{"true" if k == "all" else "false"}">{ico}{name}<span>{n}</span></button>'
                    for k, name, ico, n in (("all", "すべて", "", len(gs)), ("basket", "バスケ", ui.ic("ball", 18), len(gs) - n_s),
                                            ("soccer", "サッカー", ui.ic("football", 18), n_s)))
    orders = [("time", "開始時刻順")] + ([("top", "勝つ確率の高い順"), ("conf", "読みやすい順")] if has_pred else []) + [("fav", "お気に入り順")]
    opts = "".join(f'<option value="{k}">{name}</option>' for k, name in orders)
    return (f'<div class="bar" data-cardbar hidden><div class="pills" role="group" aria-label="競技で絞り込み">{pills}</div>'
            f'<div class="options"><label class="sort">{ui.ic("sort", 18)}<select aria-label="並べ替え" data-order>{opts}</select>{ui.ic("down", 16)}</label>'
            f'<div class="switch" role="group" aria-label="表示方法">'
            f'<button type="button" class="icon-btn" data-view="cards" aria-pressed="true" title="カード表示" aria-label="カード表示">{ui.ic("grid", 18)}</button>'
            f'<button type="button" class="icon-btn" data-view="list" aria-pressed="false" title="リスト表示" aria-label="リスト表示">{ui.ic("list", 20)}</button>'
            '</div></div></div>'
            '<p class="cards-empty panel" data-cards-empty hidden>この競技の試合は、この日はありません。</p>')


def _league_key(g: dict) -> int:
    return LEAGUE_ORDER.index(g["league"]) if g["league"] in LEAGUE_ORDER else len(LEAGUE_ORDER)


def top_next(data: dict) -> str:
    """トップの「次の試合日の予報」：締切前の試合がある、いちばん近い日の全試合。"""
    now = data["now"]
    d = sitekit.next_day({k: list(v.values()) for k, v in data["games"].items()}, now)
    if not d:
        return ('<section class="sec next"><h2>次の試合日の予報</h2>'
                "<p>次の予報は、対象の試合が発表されてから出す。</p></section>")
    gs = sorted(data["games"][d].values(), key=lambda g: (g["tipoff"], _league_key(g), g["gid"]))
    waiting = any(g["gid"] not in data["preds"] and not sitekit.deadline_passed(g, now) for g in gs)
    note = ""
    if waiting and now.strftime("%Y%m%d") < d:
        has_early = any(g["gid"] not in data["preds"] and preview_pages.early(g, data) for g in gs)
        note = ('<p class="nx-note">「仮」は、今季の結果だけから式で出した勝つ確率。本予報は前日の夜（21時台）に出します。</p>' if has_early
                else '<p class="nx-note">予報は前日の夜（21時台）に出します。</p>')
    rows = "".join(_next_row(g, data) for g in gs)
    md = esc(sitekit.fmt_md(d))
    has_pred = any(g["gid"] in data["preds"] for g in gs)
    return (f'<section class="sec next"><h2 class="sr">{sitekit.day_word(d, now)}の予報<span class="h-date">{md}・{len(gs)}試合</span></h2>'
            f'{_card_bar(gs, has_pred)}<ol class="nx-list cards">{rows}</ol>{note}{CONF_NOTE if has_pred else ""}'
            f'<p class="more"><a href="/day/{d}/">{md}の試合を表で見る</a></p></section>')


def top_ahead(data: dict) -> str:
    """トップの「このあとの試合」：次の試合日より先の日（週末の試合を先に見たい人が、日付のページへ行けるように）。無ければ空。"""
    days = sitekit.upcoming_days(data["games"], data["now"])[1:]
    return f'<section class="sec"><h2>このあとの試合</h2>{_ahead_list(days, data)}</section>' if days else ""


def top_today(data: dict) -> str:
    """トップの「今日の試合」：今日の試合がすべて締切を過ぎてから、採点が済むまでのあいだだけ出す（それ以外は空文字）。
    締切前の試合が残っているあいだは「今日の予報」が、採点が済んだあとは「直近の答え合わせ」が、今日の試合を出している。"""
    now = data["now"]
    today = now.strftime("%Y%m%d")
    gs = _day_order(today, data)
    if not gs or sitekit.next_day({k: list(v.values()) for k, v in data["games"].items()}, now) == today:
        return ""
    if not any(g["gid"] in data["preds"] and g["gid"] not in data["ledger"] for g in gs):
        return ""
    items = []
    for g in gs:
        pred = data["preds"].get(g["gid"])
        name = f'{esc(g["home"])} vs {esc(g["away"])}'
        if pred:
            no = pred["marks"]["◎"]
            res = sitekit.split_html(data["ledger"].get(g["gid"]), pred, data["options"])
            items.append(f'<li><a href="/game/{g["gid"]}/">{name}</a><span>{esc(g["tipoff"])}・◎ '
                         f'{esc(sitekit.olabel(pred, no, data["options"], g["home"], g["away"]))}・{res}</span></li>')
        else:
            items.append(f'<li><span>{name}</span><span>{esc(g["tipoff"])}・予報なし</span></li>')
    md = esc(sitekit.fmt_md(today))
    done = [data["ledger"][g["gid"]] for g in gs if g["gid"] in data["ledger"]]
    s = score.summary(done, score.DEFAULT, today)
    tally = (f'<p class="today-sum">ここまで{s["games"]}試合の結果：{esc(_fav_line(done, data))}◎〇▲の的中{s["hits"]}試合・購入{sitekit.yen(s["stake"])}・'
             f'払戻{sitekit.yen(s["ret"])}（回収率{sitekit.roi_text(s["stake"], s["ret"])}）。{esc(sitekit.kept_text(done))}</p>' if s["games"] else "")
    return (f'<section class="sec today"><h2>今日の試合<span class="h-date">{md}・{len(gs)}試合</span></h2>'
            f'<p class="nx-note">締切を過ぎた今日の試合。結果は、取得でき次第ここに出す。</p>{tally}'
            f'<ul class="rc">{"".join(items)}</ul><p class="more"><a href="/day/{today}/">{md}の試合を表で見る</a></p></section>')


def _by_time(rows: list[dict], data: dict) -> list[dict]:
    """台帳の行を新しい順に（日付・開始時刻・gid）。"""
    def key(r):
        g = data["games"].get(r["date"], {}).get(r["gid"], {})
        return (r["date"], g.get("tipoff", ""), r["gid"])
    return sorted(rows, key=key, reverse=True)


def _fav_line(rows: list[dict], data: dict) -> str:
    """その日の勝敗の予報の当たり：「勝敗の予報は4試合中3試合で的中。」。数える試合が無ければ空。"""
    hit, n = sitekit.fav_stats(rows, data.get("preds", {}), data.get("options", []))
    return f"勝敗の予報は{n}試合中{hit}試合で的中。" if n else ""


def top_recent(data: dict, skip_today: bool = False) -> str:
    """トップの「直近の答え合わせ」：台帳でいちばん新しい日付の試合。
    skip_today なら（「今日の試合」が今日の結果を出しているとき）、同じ試合を2回並べないよう、今日より前でいちばん新しい日にする。"""
    rows = list(data["ledger"].values())
    if skip_today:
        rows = [r for r in rows if r["date"] < data["now"].strftime("%Y%m%d")]
    if not rows:
        return ('<section class="sec"><h2>直近の答え合わせ</h2><p>最初の試合が終わると、ここに結果と払戻を出す。</p>'
                '<p class="more"><a href="/days/">日付の一覧</a></p></section>')
    d = max(r["date"] for r in rows)
    day = _by_time([r for r in rows if r["date"] == d], data)[::-1]   # その日の中は開始の早い順
    s = score.summary(day, score.DEFAULT, d)
    items = "".join(f'<li><a href="/game/{r["gid"]}/">{esc(r["home"])} vs {esc(r["away"])}</a>'
                    f'<span>{sitekit.split_html(r, data.get("preds", {}).get(r["gid"]), data.get("options", []))}</span></li>' for r in day)
    md = sitekit.fmt_md(d)
    if s["games"]:
        line = (f'{md}：{_fav_line(day, data)}◎〇▲を各200円で{s["games"]}試合、購入{sitekit.yen(s["stake"])}・払戻{sitekit.yen(s["ret"])}'
                f'（回収率{sitekit.roi_text(s["stake"], s["ret"])}）。')
    else:
        line = f"{md}：採点できる試合は無かった。"
    line += sitekit.kept_text(day)
    if s["cancelled"]:
        line += f'不成立は{s["cancelled"]}試合。'
    return (f'<section class="sec"><h2>直近の答え合わせ</h2><p>{esc(line)}</p><ul class="rc">{items}</ul>'
            f'<p class="more"><a href="/day/{d}/">{esc(md)}の予報と結果</a><a href="/days/">日付の一覧</a></p></section>')


PAYOUT_NOTE = "このくじは売上の50%を払戻にあてるので、買った人全体の平均の回収率は50%になる。"


def _fav_name() -> str:
    return "勝敗の的中" if SOCCER_LIVE else "勝つチームの的中"


def _stats_dl(s: dict, fav: tuple[int, int]) -> str:
    # 勝敗の的中をいちばん前に。回収率と◎の的中率も隠さず並べる
    return (f'<dl class="stats"><div><dt>{_fav_name()}</dt><dd>{sitekit.rate(fav[0], fav[1])}</dd></div>'
            f'<div><dt>回収率</dt><dd>{sitekit.roi_text(s["stake"], s["ret"])}</dd></div>'
            f'<div><dt>◎の的中率</dt><dd>{sitekit.rate(s["hit_honmei"], s["games"])}</dd></div>'
            f'<div><dt>試合数</dt><dd>{s["games"]}</dd></div></dl>')


def _fav_note(fav: tuple[int, int]) -> str:
    """「勝つチームの的中」の説明の文。"""
    if SOCCER_LIVE:
        return (f"勝敗の的中は、予報でいちばん確率の高かった結果（バスケは勝つチーム、サッカーは勝ち・引き分け・負けの3つ）が"
                f"実際に起きた割合（{fav[1]}試合中{fav[0]}試合。同じ確率で並んだ予報は数えない）。")
    return (f"勝つチームの的中は、予報で勝つ確率の高かったチームが実際に勝った割合（{fav[1]}試合中{fav[0]}試合。"
            "五分の予報は数えない）。")


def skip_line(rows: list[dict]) -> str:
    """トップの成績の下に出す、見送りを始めた日からの成績（見送りを除く・全試合を1行ずつ並べる）。"""
    kept, _, every = (score.summary(rs, score.DEFAULT, "0") for _, rs in sitekit.skip_groups(rows))
    if not every["games"]:
        return f'<p class="note">{sitekit.MODEL4_DAY}の試合から、くもりの試合を「見送り」として、除いた成績と全試合の成績を並べて出す。</p>'
    lis = "".join(f'<li>{name}：{s["games"]}試合・的中{s["hits"]}試合（{sitekit.rate(s["hits"], s["games"])}）・回収率{sitekit.roi_text(s["stake"], s["ret"])}</li>'
                  for name, s in (("見送り（くもり）を除く", kept), ("全試合", every)) if s["games"])
    return f'<p class="note">{sitekit.MODEL4_DAY}の試合から（くもりは見送り）：</p><ul class="note">{lis}</ul>'


def top_stats(data: dict) -> str:
    """トップの「これまでの成績」：STATS_FROM 以降の勝敗の的中・◎〇▲ の回収率・◎の的中率・試合数。"""
    since = config.STATS_FROM
    rows = [r for r in data["ledger"].values() if str(r.get("date", "")) >= since]
    s = score.summary(rows, score.DEFAULT, since)
    if s["games"]:
        fav = sitekit.fav_stats(rows, data["preds"], data["options"])
        body = (_stats_dl(s, fav) + f'<p class="note">{esc(sitekit.fmt_ymd(since))}から。{esc(_fav_note(fav))}'
                f"回収率は、◎〇▲を各200円で買ったときのもの。不成立の試合は除く。{esc(PAYOUT_NOTE)}</p>" + skip_line(rows))
    else:
        body = f"<p>成績は{esc(sitekit.fmt_ymd(since))}の試合から数える。</p>"
    return (f'<section class="sec"><h2>これまでの成績</h2>{body}'
            '<p class="more"><a href="/results/">予報の答え合わせ</a><a href="/strategy/">買い方別の回収率</a></p></section>')


def greet_line(data: dict) -> tuple[str, str]:
    """トップの吹き出しの「今日のひとこと」：（話す子の名前, せりふ）。次の試合日の予報の数から、決まった形で作る。
    せりふの話し方は characters.py の設定どおり（ダンクは元気に、キックはていねいに）。サイトの説明は「はじめての方へ」に任せる。"""
    now = data["now"]
    d = sitekit.next_day({k: list(v.values()) for k, v in data["games"].items()}, now)
    if not d:
        return "キック", "次の試合が発表されたら、ここで予報をお届けしますね"
    gs = list(data["games"][d].values())
    w = sitekit.day_word(d, now)
    leagues = {g.get("league") for g in gs}
    if len(leagues) == 1 and None not in leagues:   # 1つの大会だけの日は名前も言う（Jリーグの中断中の天皇杯など、何の試合か分かるように）
        w += f"の{leagues.pop()}"
    preds = [data["preds"][g["gid"]] for g in gs if g["gid"] in data["preds"]]
    if not preds:
        when = "前の日の夜（21時台）に出ます" if now.strftime("%Y%m%d") < d else "準備中です"
        return "キック", f"{w}の{len(gs)}試合の予報は、{when}"
    if len(preds) < len(gs):
        return "ダンク", f"{w}の{len(gs)}試合のうち、{len(preds)}試合の予報が出たよ！"
    sunny = sum(1 for p in preds if p.get("confidence") == "A")
    return "ダンク", f"{w}の{len(gs)}試合、予報がそろったよ！" + (f"晴れは{sunny}試合！" if sunny else "")


def greet_lines(data: dict) -> list[tuple[str, str]]:
    """吹き出しに出す（話す子, せりふ）の並び。ふだんは greet_line の1つ。Jリーグの冬の中断中は、キックがそのことを言う
    （ひとことがキックのときは、続けて言う）。天皇杯の予報は中断中も出るので「また予報します」とは言わない。"""
    who, line = greet_line(data)
    resume = sitekit.soccer_break(data["games"], data["now"])
    if not resume:
        return [(who, line)]
    brk = f"Jリーグは冬休み中です。再開は{sitekit.fmt_md(resume)}ですね"
    return [(who, f"{line}。{brk}")] if who == "キック" else [(who, line), ("キック", brk)]


def greet(data: dict) -> str:
    """トップのあいさつ：案内役のふたご（手をふる）と、ふきだし（今日のひとことと「はじめての方へ」）。"""
    talk = "".join(f'<p class="lead top-lead"><b>{esc(w)}</b>「{esc(t)}」</p>' for w, t in greet_lines(data))
    return (f'<div class="greet"><a class="greet-pic" href="/twins/">{twins.img("twins-wave", 180, alt="キックとダンクのプロフィール")}</a>'
            f'<div class="bubble">{talk}'
            '<p class="bubble-more"><a href="/guide/">はじめての方へ</a></p></div></div>')


def hero(data: dict, who: str) -> str:
    """トップのいちばん上：絵の上に、大きな見出し（今日・明日の試合予報）と日付・試合数。右にふたごとひとこと。
    h1 はサイトが何かを言う文のまま（検索に出る文）で、小さく上に置く。"""
    now = data["now"]
    d = sitekit.next_day({k: list(v.values()) for k, v in data["games"].items()}, now)
    if d:
        big = f"{sitekit.day_word(d, now)}の試合予報"
        meta = (f'<p class="hero-meta"><a class="date" href="/days/" aria-label="{esc(sitekit.fmt_md(d))}。日付の一覧へ">{ui.ic("cal", 19)}'
                f'<span>{esc(sitekit.fmt_md(d))}</span>{ui.ic("right", 16)}</a><span>全{len(data["games"][d])}試合</span></p>')
    else:
        big = "試合予報"
        meta = f'<p class="hero-meta"><a class="date" href="/days/">{ui.ic("cal", 19)}<span>日付の一覧</span>{ui.ic("right", 16)}</a></p>'
    return (f'<div class="hero"><div class="hero-copy"><h1 class="top-title">{who}全試合のスコア予報</h1>'
            f'<p class="hero-big">{big}</p>{meta}</div>{banner("top")}{greet(data)}</div>')


# 応援するチーム（チームのページで登録したチーム）の次の試合と最新の結果。app.js が /myteam.json から作る。JavaScript が無ければ出ない
MY_TEAMS = ('<section class="myteams is-empty" data-myteams hidden><h2>応援するチーム</h2><div class="mt-list" data-myteams-list></div>'
            '<p class="mt-empty" data-myteams-empty>応援するチームを登録すると、次の試合の予報と最新の結果がここに出ます。'
            '<a href="/teams/">チームを選ぶ</a></p></section>')


def build_top(data: dict) -> None:
    entry = (f'<section class="challenge">{twins.img("twin-basket", 78)}<div><h2>AIと点差予想で対決</h2>'
             '<p>どちらが何点差で勝つ？ 試合ごとに予想して、AIの◎と勝負（無料・登録なし）。</p></div>'
             '<p class="vs-entry"><a class="btn-primary" href="/vs/">予想する</a></p></section>' if config.VS_API else "")
    who = "Jリーグ・Bリーグ" if SOCCER_LIVE else "Bリーグ"
    today = top_today(data)
    body = (f'{hero(data, who)}'
            '<p class="top-about">スポーツくじ「WINNER」の対象試合を、AIが点差・スコアの確率で予報。外れも含めた<a href="/results/">成績</a>を公開。</p>'
            f'{MY_TEAMS}'
            f"{today}{top_next(data)}{top_ahead(data)}"
            f'<div class="duo">{top_recent(data, skip_today=bool(today))}{top_stats(data)}</div>{entry}'
            '<section class="sec"><h2>ほかの読みもの</h2><p class="more chips"><a href="/league/b-premier/">B.PREMIERの強さランキング</a>'
            '<a href="/league/b-one/">B.ONEの強さランキング</a><a href="/season/j1/">J1の順位予報</a><a href="/review/">シーズンの振り返り</a>'
            '<a href="/preview/">先出し予報</a><a href="/dream/">夢の対戦</a><a href="/week/">週のまとめ</a><a href="/howto/">くじの買い方</a></p></section>')
    head = "Jリーグ・Bリーグ全試合のスコアをAIが予想" if SOCCER_LIVE else "Bリーグ全試合の点差をAIが予想"
    write("/", page(f"{config.SITE_NAME}｜{head}", body, "/", ld_items=site_ld()))


# ---- 予報の答え合わせ・買い方別 ----

# 勝敗の的中と回収率を前に（スマホで表を横に送らなくても見えるように）
STAT_HEAD = ('<th class="num">回収率</th><th class="num">試合</th><th class="num">的中率</th><th class="num">◎の的中率</th>'
             '<th class="num">購入</th><th class="num">払戻</th>')


def _stat_cells(s: dict) -> str:
    return (f'<td class="num">{sitekit.roi_text(s["stake"], s["ret"])}</td><td class="num">{s["games"]}</td>'
            f'<td class="num">{sitekit.rate(s["hits"], s["games"])}</td><td class="num">{sitekit.rate(s["hit_honmei"], s["games"])}</td>'
            f'<td class="num">{sitekit.yen(s["stake"])}</td><td class="num">{sitekit.yen(s["ret"])}</td>')


def _breakdown(title: str, groups: list[tuple[str, list[dict]]], data: dict | None = None) -> str:
    """成績の内訳の表。data を渡すと、いちばん前に勝敗の的中の列を出す。"""
    def fav(rs: list[dict]) -> str:
        if not data:
            return ""
        hit, n = sitekit.fav_stats(rs, data["preds"], data["options"])
        return f'<td class="num">{sitekit.rate(hit, n)}</td>'
    trs = "".join(f"<tr><th>{esc(k)}</th>{fav(rs)}{_stat_cells(score.summary(rs, score.DEFAULT, '0'))}</tr>" for k, rs in groups if rs)
    head = f'<th class="num">{_fav_name()}</th>' if data else ""
    return (f'<section class="sec"><h2>{esc(title)}</h2><div class="scroll"><table class="tbl stat"><thead><tr><th></th>{head}{STAT_HEAD}'
            f"</tr></thead><tbody>{trs}</tbody></table></div></section>")


def _group(rows: list[dict], key, order: list[str]) -> list[tuple[str, list[dict]]]:
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(key(r), []).append(r)
    return [(k, by[k]) for k in order + sorted(set(by) - set(order)) if k in by]


def _recent_tr(r: dict, data: dict) -> str:
    md = f'{int(r["date"][4:6])}/{int(r["date"][6:8])}'
    match = f'<a href="/game/{r["gid"]}/">{esc(r["home"])} vs {esc(r["away"])}</a>'
    sr = score.stake_return(r)
    if r.get("status") == "不成立":
        res = "試合中止"
    elif r.get("status") == "特払":
        res = "特払い"
    else:
        res = f'{r["home_score"]}-{r["away_score"]} {sitekit.won_text(r)}'
    stake, ret = (sitekit.yen(sr[0]), sitekit.yen(sr[1])) if sr else ("—", "—")
    if sr and str(r.get("est")) == "1":
        ret += "（推定）"
    verdict = (sitekit.split_html(r, data["preds"].get(r["gid"]), data["options"], score_text=False) if r.get("status") == "当せん"
               else sitekit.verdict_html(sitekit.hit_text(r)))
    return (f'<tr><td>{md}</td><td>{match}</td><td>{verdict}</td><td>{esc(res)}</td>'
            f'<td class="num">{stake}</td><td class="num">{ret}</td></tr>')


def dataset_ld(rows: list[dict], since: str) -> dict:
    """成績の記録（/results.csv）の構造化データ。"""
    last = max(r["date"] for r in rows)
    return {"@type": "Dataset", "name": f"{config.SITE_NAME}の成績（予報と結果の記録）",
            "description": (f"{config.SITE_NAME}が出した全試合の予報（◎〇▲と読みやすさ）と、試合の結果・くじの払戻を、1試合1行で記録した表。"
                            "外れた試合と不成立の試合も含む。"),
            "url": f"{config.BASE_URL}/results/", "inLanguage": "ja", "isAccessibleForFree": True,
            "creator": {"@type": "Organization", "name": config.SITE_NAME, "url": f"{config.BASE_URL}/"},
            "temporalCoverage": f"{_iso(since)}/{_iso(last)}", "dateModified": _iso(last),
            "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{config.BASE_URL}/results.csv"}]}


def skip_section(rows: list[dict], data: dict | None = None) -> str:
    """答え合わせのページの、見送りを始めた日からの成績（見送りを除く・見送り・全試合を並べる）。"""
    groups = sitekit.skip_groups(rows)
    note = (f'<p class="note">{sitekit.MODEL4_DAY}の試合から、くもり（◎〇▲が当たりにくいと見込んだ試合）を「見送り」とし、成績を分けて数えている。'
            '見送りの試合も予報を出し、結果もすべて載せる。見送りは予想を当てやすくするものではなく、当たりにくい試合を分ける数え方だ。'
            'このページのほかの表は、見送りの試合も入れた全試合の数字。それより前の成績の数え方は変えていない（<a href="/about/#skip">決め方</a>）。</p>')
    if not score.summary(groups[-1][1], score.DEFAULT, "0")["games"]:
        return f'<section class="sec" id="skip"><h2>見送りを除いた成績</h2><p>{sitekit.MODEL4_DAY}の試合から数える。最初の試合が終わると、ここに出す。</p>{note}</section>'
    return _breakdown(f"見送りを除いた成績（{sitekit.MODEL4_DAY}の試合から）", groups, data).replace('<section class="sec">', '<section class="sec" id="skip">', 1).replace("</section>", note + "</section>")


def build_results(data: dict) -> None:
    since = config.STATS_FROM
    rows = [r for r in data["ledger"].values() if r["date"] >= since]
    s = score.summary(rows, score.DEFAULT, since)
    head = (f'<h1>予報の答え合わせ</h1>{banner("results")}<p class="lead">{esc(sitekit.fmt_ymd(since))}からの全試合の予報を、外れも含めて採点している。'
            '買い方は◎〇▲を各200円（1試合600円）。採点の決まりは<a href="/about/">予報の方法</a>に書いている。</p>')
    if not rows:
        body = head + f"<p>成績は{esc(sitekit.fmt_ymd(since))}の試合から数える。最初の試合が終わると、ここに出す。</p>"
    else:
        fav = sitekit.fav_stats(rows, data["preds"], data["options"])
        overall = (f'<section class="sec"><h2>全体</h2>{_stats_dl(s, fav)}<p>{_fav_name()}は{fav[1]}試合中{fav[0]}試合。◎〇▲のどれかが当たったのは{s["hits"]}試合'
                   f'（{sitekit.rate(s["hits"], s["games"])}）。購入{sitekit.yen(s["stake"])}・払戻{sitekit.yen(s["ret"])}。'
                   f'不成立（試合中止）は{s["cancelled"]}試合で、購入にも払戻にも入れていない。</p>'
                   f'<p class="note">{esc(PAYOUT_NOTE)}{esc(_fav_note(fav))}</p></section>')
        overall += skip_section(rows, data)
        by_sport = _group(rows, lambda r: "サッカー" if sitekit.is_soccer(r) else "バスケ", ["サッカー", "バスケ"])
        leagues = (_breakdown("競技別", by_sport, data) if len(by_sport) > 1 else "") + _breakdown("リーグ別", _group(rows, lambda r: r["league"], LEAGUE_ORDER), data)
        months = sorted({r["date"][:6] for r in rows}, reverse=True)
        monthly = _breakdown("月別", [(f"{int(m[:4])}年{int(m[4:])}月", [r for r in rows if r["date"][:6] == m]) for m in months], data)
        wxs = [sitekit.wx_label(c) for c in "ABC"]
        conf = [_breakdown(f"読みやすさ別・{name}", _group(rs, lambda r: (("サッカー " if sitekit.is_soccer(r) else "バスケ ") if len(by_sport) > 1 else "")
                                                                           + (sitekit.wx_label(r.get("confidence")) or "—"),
                                                            [f"{sp}{w}" for sp in ("バスケ ", "サッカー ", "") for w in wxs]), data)
                       for name, rs in sitekit.split_by_model(rows, data["preds"])]
        old = f'<details class="fold"><summary>前の式の予報の成績を見る</summary>{"".join(conf[1:])}</details>' if conf[1:] else ""
        conf = conf[0] + old + (f'<p class="note">読みやすさ（{sitekit.WX_ORDER}）の決め方は{sitekit.MODEL2_DAY}に変え、{sitekit.MODEL3_DAY}の試合から区切りを決め直した。{sitekit.MODEL4_DAY}の試合からは、バスケの点差の見込みにけが人の補正を入れた'
                 '（<a href="/about/">予報の方法</a>）。前の式の予報の成績は書き換えず、式ごとに分けて載せている。</p>')
        def recent(rs: list[dict]) -> str:
            return ('<table class="tbl recent"><thead><tr><th>日付</th><th>対戦</th><th>勝敗と◎〇▲</th><th>結果</th><th class="num">購入</th>'
                    f'<th class="num">払戻</th></tr></thead><tbody>{"".join(_recent_tr(r, data) for r in rs)}</tbody></table>')
        last = _by_time(rows, data)[:50]
        rest = f'<details class="fold"><summary>その前の{len(last[20:])}試合を見る</summary>{recent(last[20:])}</details>' if last[20:] else ""
        table = (f'<section class="sec"><h2>直近50試合</h2>{recent(last[:20])}{rest}'
                 '<p class="note">全試合の採点の記録は<a href="/results.csv">CSV</a>でも見られる。</p>'
                 '<p class="more"><a href="/week/">週のまとめ</a><a href="/strategy/">買い方別の回収率</a><a href="/accuracy/">予報の確かさ</a>'
                 '<a href="/data/">点差とスコアの出方</a><a href="/days/">日付の一覧</a></p></section>')
        body = head + overall + leagues + monthly + conf + table + sitekit.share_html("/results/", "スコア予報の答え合わせ（外れも含めた的中率と回収率）", "results")
    og_image = "/og/default.png"
    if rows:
        fav = sitekit.fav_stats(rows, data["preds"], data["options"])
        og_image = page_og("/results/", "予報の答え合わせ", "答え合わせ", sub=f"{sitekit.fmt_ymd(since)}からの全試合を、外れも含めて採点",
                           stats=([("勝敗の的中" if SOCCER_LIVE else "勝つチームの的中", sitekit.rate(fav[0], fav[1]))] if fav[1] else [])
                           + [("回収率", sitekit.roi_text(s["stake"], s["ret"])), ("◎の的中率", sitekit.rate(s["hit_honmei"], s["games"])),
                              ("試合数", f'{s["games"]:,}')])
    write("/results/", page(f"予報の答え合わせ（的中率・回収率）｜{config.SITE_NAME}", body, "/results/", og_image=og_image,
                            desc=f"{'Jリーグ・Bリーグ' if SOCCER_LIVE else 'Bリーグ'}全試合のスコア予報を外れも含めて採点した、的中率と回収率。リーグ別・月別・読みやすさ別と、直近の試合の結果。",
                            crumbs=[RESULTS_CRUMB], ld_items=[dataset_ld(rows, since)] if rows else None))
    score.write_ledger(sorted(rows, key=lambda r: (r["date"], r["gid"])), OUT / "results.csv")


STRATEGY_NAMES = {"◎": "◎だけ", "◎〇": "◎と〇", "◎〇▲": "◎〇▲"}
RESULTS_CRUMB = ("予報の答え合わせ", "/results/")


def build_strategy(data: dict) -> None:
    since = config.STATS_FROM
    rows = list(data["ledger"].values())
    trs = ""
    for key, marks in score.STRATEGIES.items():
        s = score.summary(rows, key, since)
        trs += (f'<tr><th>{esc(STRATEGY_NAMES.get(key, key))}</th><td class="num">{sitekit.roi_text(s["stake"], s["ret"])}</td>'
                f'<td class="num">{s["games"]}</td><td class="num">{sitekit.rate(s["hits"], s["games"])}</td>'
                f'<td class="num">{sitekit.yen(len(marks) * score.UNIT)}</td><td class="num">{sitekit.yen(s["stake"])}</td>'
                f'<td class="num">{sitekit.yen(s["ret"])}</td></tr>')
    body = (f'<h1>買い方別の回収率</h1>{banner("strategy")}<p class="lead">同じ予報で、買う印の数を変えたときの成績。どれも各200円で、'
            f'{esc(sitekit.fmt_ymd(since))}からの試合を数え、不成立の試合は除く。</p>'
            '<div class="scroll"><table class="tbl stat"><thead><tr><th>買い方</th><th class="num">回収率</th><th class="num">試合</th>'
            '<th class="num">的中率</th><th class="num">1試合の購入</th><th class="num">購入</th><th class="num">払戻</th></tr></thead>'
            f'<tbody>{trs}</tbody></table></div>'
            '<p class="note">このサイトの成績（<a href="/results/">予報の答え合わせ</a>）は◎〇▲で出している。この表は、見送り（くもり）の試合も入れた全試合の数字。</p>')
    write("/strategy/", page(f"買い方別の回収率｜{config.SITE_NAME}", body, "/strategy/",
                             desc="スコア予報の◎だけ・◎と〇・◎〇▲の3つの買い方で比べた、的中率と回収率。",
                             crumbs=[RESULTS_CRUMB, ("買い方別の回収率", "/strategy/")]))


# ---- 説明のページ ----

def about_body() -> str:
    since = esc(sitekit.fmt_ymd(config.STATS_FROM))
    return f"""<h1>予報の方法</h1>{banner("method")}
<p class="lead">{esc(config.SITE_NAME)}は、くじ（WINNER）の対象になっているBリーグ（B.PREMIER・B.ONE）とサッカー（J1〜J3リーグ・天皇杯・ルヴァンカップ）の全試合について、AI（Anthropic社のClaude）がスコアを予報し、外れも含めた成績を公開している。バスケは最終スコアの点差、サッカーは90分のスコアを予報する。はじめにバスケの方法を、そのあとに<a href="#soccer">サッカーの方法</a>を書く。</p>
<section class="sec"><h2>材料</h2><ul>
<li>使うのは公式の記録だけだ。Bリーグ公式サイトの試合結果（今季の勝敗、得点と失点、ホームとアウェイの成績、前の試合からの日数、直接対決）と、くじの対象の試合と締切を使う。</li>
<li>ほかのメディアの記事やSNS、Web検索は使わない。</li>
<li>{sitekit.MODEL4_DAY}の試合から、Bリーグ公式の{sitekit.out_link(injury.URL, "インジュアリーリストの公示", "bleague", "about")}（長く離脱する選手の一覧）も使う。そこに載らない短い欠場や、選手の移籍は入っていない。</li></ul></section>
<section class="sec"><h2>AIが決めること</h2>
<p>AIが試合ごとに決めるのは、ホームから見た点差の見込み（どちらが何点ほど上回りそうか）と、点差のばらつき（どのくらい読みにくいか）の2つだけだ。点差の見込みは、今季の全試合の点差から決めた「強さの指標」の差に、ホームの有利さを足した目安をそのまま使う。強さの指標には対戦相手の強さが入り、最近の試合ほど重く見る。ばらつきも、今季のそれまでの試合でこの目安が実際の点差からどれだけ外れたかから出した目安をそのまま使う。AIは、その数字と材料をもとに、試合ページの「見立て」を書く。</p>
<p>{sitekit.MODEL3_DAY}より前の試合では、AIが目安に入っていない事情（連戦、直接対決の相性など）を見て数字を動かしていた。公開した119試合で比べると、目安のままのほうが実際の点差に近く（外れの大きさ 13.8点 → 13.4点）、勝つチームの当たりも多かった（72% → 76%）ので、動かさないことにした。</p>
<p>{sitekit.MODEL4_DAY}の試合から、目安にけが人の補正を足した。公式の離脱の一覧に載っている外国籍選手が、これまでの試合のときより1人増えると、そのチームの点差の見込みを{form.INJURY_PT}点下げる。強さの指標には、その選手が抜けたあとの試合ももう入っているので、離脱が続くほど補正は小さくなり、復帰したときは逆に上がる。今季の580試合で、離脱の増えたチームは見込みより1人あたり約3.7点（誤差は±1.3点ほど）悪い結果だった。どの試合もその日より前の記録だけで当てはめて比べると、点差の外れの大きさは 13.94点 → 13.86点、◎〇▲のどれかが当たった割合は 35.8% → 36.7%（469試合）だった。当たりの差は、偶然でも出る大きさだ。日本人選手の離脱は、点差への影響が見えなかったので使っていない。一覧を取れなかった日は、前に取れた一覧をそのまま使う。</p></section>
<section class="sec"><h2>16通りの確率の出し方</h2>
<p>くじの選択肢は、ホームの勝ちとアウェイの勝ちのそれぞれに「1～3点差」から「30点差以上」までの8つの点差がある16通りで、延長戦を含めた最終スコアで決まる。</p><ul>
<li>最終的な点差が、AIの見込みを中心に正規分布（つりがね形）に散らばると考えて、16通りそれぞれに入る確率を計算する。</li>
<li>規定の時間で同点になる分は、延長戦は小さな差で決まることが多いので、ホームの1～3点差とアウェイの1～3点差に半分ずつ入れる。</li>
<li>正規分布のままだと、1～3点差を多く、7～9点差を少なく見積もる（終盤のファウルで点差が開くことが多いため）。今季の終わった試合で実際に出た割合に合わせて、点差の帯ごとに確率を補正する。</li>
<li>確率は、合計が100%になるように整数（%）で出す。</li></ul></section>
<section class="sec"><h2>◎〇▲と読みやすさ</h2><ul>
<li>◎〇▲は、確率の高い上位3つだ（同じ確率なら番号の小さいほう）。</li>
<li>読みやすさは、◎〇▲がどのくらい当たりやすそうかの目安で、{sitekit.WX_ORDER}の3つの天気で表す。晴れがいちばん読みやすい。</li>
<li>読みやすさは◎〇▲の確率の合計で決める。晴れは{forecast.CONF_A}%以上、晴れときどきくもりは{forecast.CONF_B}～{forecast.CONF_A - 1}%、くもりは{forecast.CONF_B - 1}%以下。今季のそれまでの試合で3つがおよそ3分の1ずつになるように区切っている。今季の前半の試合で決めた区切りを後半の265試合で確かめると、◎〇▲のどれかが当たった割合は 晴れ 47%・晴れときどきくもり 40%・くもり 33% だった。区切りと補正は、月に1回ほど決め直す。</li>
<li>目安の出し方、点差の帯ごとの補正、読みやすさの区切りは、{sitekit.MODEL2_DAY}に変えた。</li>
<li>{sitekit.MODEL3_DAY}の試合から（12月18日の夜の予報から）、式をもう一度見直した。強さの指標を平均に寄せる度合いを弱め、点差の帯ごとの補正と読みやすさの区切りを今季の530試合で決め直し、AIが目安の数字を動かさないようにした。今季の試合に、どの試合もその日より前の記録だけで当てはめて比べると、◎〇▲のどれかが当たった割合は 38.8% → 39.6%（376試合）、点差の外れの大きさは 13.5点 → 13.4点だった。差は小さく、試合が増えると変わることがある（12月25日に確かめ直すと、いまの式の割合は 34〜36% ほどで、39.6% は高めに出た数字だった）。</li>
<li>式を変える前に締め切った予報は書き換えていない。答え合わせでは、式ごとに分けて載せている。</li>
<li>読みやすさは、{sitekit.WX_DAY}まで「自信度（A・B・C）」と書いていた。晴れがA、晴れときどきくもりがB、くもりがCにあたる。<a href="/results.csv">成績の記録（CSV）</a>の自信度（confidence）の欄は、いまもA・B・Cで書いている。{sitekit.MODEL4_DAY}からの試合でCのものが、見送りの試合だ。</li></ul></section>
<section class="sec" id="skip"><h2>くもりの試合の「見送り」</h2>
<p>{sitekit.MODEL4_DAY}の試合から、バスケもサッカーも、くもりの試合を「見送り」とし、成績を分けて数える。今季の861試合に、どの試合もその日より前の記録だけで予報を当てはめると、◎〇▲のどれかが当たった割合は、晴れと晴れときどきくもりが 37.5%（558試合）、くもりが 28.4%（303試合）だった。回収率は、サッカーでは 75% と 53% に分かれたが、バスケでは差が出なかった。</p><ul>
<li>見送りの試合も、◎〇▲と確率を同じように出し、結果も載せる。</li>
<li>成績は「見送りを除く」と「全試合」をいつも並べて出す。見送りは予想を当てやすくするものではなく、当たりにくい試合を分ける数え方だ。</li>
<li>{sitekit.MODEL4_DAY}より前の成績の数え方は変えない。</li></ul></section>
<section class="sec"><h2>予報を出す時刻</h2><ul>
<li>くじの対象が発表された日から：仮の予報（勝つ確率と、バスケは点差の見込み）。今季の試合結果だけから式で計算し、毎日計算し直す。◎〇▲と見立ては付けず、成績にも数えない。リーグの違うチームが当たるカップ戦には出さない。</li>
<li>前日の夜（21時台）：翌日の全試合の本予報。</li>
<li>当日の朝（8時前）：まだ予報の無い試合。前の日の試合で材料が変わったときは見直し、理由を試合ページの「予報の更新」に書く。</li>
<li>予備：締切の3時間前を過ぎても予報の無い試合は、予備の仕組みで予報を出し、試合ページにそう書く。AIが使えないときは、目安の数字だけで作る。</li>
<li>締切（ネット購入の締切。試合開始の10分前）の20分前より後は、予報を変えない。締切の後に書き換えた予報は公開しない。</li></ul></section>
<section class="sec"><h2>採点の決まり</h2><ul>
<li>◎〇▲を各200円（1試合600円）で買ったものとして、払戻の合計÷購入の合計を回収率とする。◎だけ、◎と〇で買ったときの成績は<a href="/strategy/">買い方別の回収率</a>に出す。</li>
<li>結果と払戻金は、くじの公式の結果を使う。試合の中止などで不成立になった試合は、購入にも払戻にも入れず、件数だけを数える。特払いになったときは、特払いの払戻金を入れる。</li>
<li>くじの結果が2日たっても取れない試合は、Bリーグ公式の最終スコアと締切前の最後のオッズから払戻を推定し、「払戻は推定」と書く。</li>
<li>成績は{since}の試合から数え、外れも含めて全試合を<a href="/results/">予報の答え合わせ</a>に載せる。</li>
<li>予報の確率が実際の結果と合っているかは、<a href="/accuracy/">予報の確かさ</a>で確かめている。</li></ul></section>
<section class="sec" id="soccer"><h2>サッカーの予報</h2>
<p>サッカーのくじの選択肢は18通りで、90分の結果で決まる（延長とPK戦は入らない）。ホームの勝ちが7つ（1-0・2-0・2-1・3-0・3-1・3-2・4得点以上で勝ち）、アウェイの勝ちが7つ（0-1・0-2・1-2・0-3・1-3・2-3・4得点以上で勝ち）、引き分けが4つ（0-0・1-1・2-2・3得点以上どうし）。スコアはホーム−アウェイの順に書く。</p><ul>
<li>材料は、くじ公式サイトのくじ結果に載る90分のスコアから作る。今季のリーグ戦の勝ち・引き分け・負け、1試合平均の得点と失点、ホームとアウェイの成績、直近5試合、前の試合からの日数、今季の対戦を使う。</li>
<li>得点の見込みは、ホームとアウェイの2つだ。リーグの平均得点に、そのチームの攻撃の強さと相手の守備の弱さを掛けた目安をそのまま使う。試合数が少ないうちは、強さを平均に寄せる。{sitekit.MODEL3_DAY}より前の試合では、AIが直近の成績などを見て目安を動かしていたが、公開した試合では目安のままのほうが当たっていたので、動かさないことにした（リーグの違うチームどうしのカップ戦は除く。下に書く）。</li>
<li>18通りの確率は、2つの得点がそれぞれの見込みを平均とするポアソン分布（めったに起きない出来事の回数の散らばり方）に従い、互いに影響しないと考えて計算する。</li>
<li>読みやすさは、両チームの得点の見込みの差で決める。差が{soccer.GAP_A / 100:.2f}未満なら晴れ、{soccer.GAP_B / 100:.2f}未満なら晴れときどきくもり、それ以上はくもり。力の近い試合はスコアが1-1・1-0・0-1にまとまりやすく、◎〇▲が当たりやすいためだ。「どちらが勝つかが読みやすい試合」ではなく「スコアが読みやすい試合」が晴れになる。今季の458試合（2026年12月12日まで）に目安の数字を当てはめると、◎〇▲のどれかが当たった割合は 晴れ 42%・晴れときどきくもり 36%・くもり 26% だった。試合が少ないので、この差は今後縮むことがある。</li>
<li>{sitekit.MODEL2_DAY}までは◎〇▲の確率の合計で決めていたが、当たりやすさの差が出なかったので変えた。それより前に締め切った予報の読みやすさは書き換えていない。</li>
<li>予備の予報は、AIを使わずに、目安の数字だけで作る。リーグの違うチームどうしのカップ戦は、リーグの差が目安に入っていないので、AIが差を考えて決める。</li>
<li>予報を出す時刻、締切、採点の決まりはバスケと同じだ。ただし、くじの結果が出る前に払戻を推定して採点することは、サッカーではしない。</li></ul></section>
<section class="sec"><h2>これから</h2><p>サッカーのけが人や出場停止の情報は、まだ材料に入っていない。</p>
<p class="more"><a href="/guide/">はじめての方へ（くじの仕組みと予報の読み方）</a><a href="/data/">点差とスコアの出方</a><a href="/teams/">チームの一覧</a></p></section>"""


def operator_body() -> str:
    since = esc(sitekit.fmt_ymd(config.STATS_FROM))
    sister_name, sister_url = config.SISTER
    return f"""<h1>運営者情報</h1>{banner("about")}
<table class="tbl info"><tbody>
<tr><th>サイト名</th><td>{esc(config.SITE_NAME)}（{esc(config.HEADER_SUB)}）</td></tr>
<tr><th>URL</th><td>{esc(config.BASE_URL)}/</td></tr>
<tr><th>運営</th><td>{esc(config.SITE_NAME)} 運営者（個人）</td></tr>
<tr><th>内容</th><td>くじ（WINNER）の対象になるJリーグ・Bリーグの試合のスコア予報と、その成績（的中率・回収率）の記録と公開</td></tr>
<tr><th>予報の作成</th><td>確率は今季の公式の記録から式で計算し、AI（Anthropic社のClaude）がその数字と材料を読んで試合ごとの見立てを書く。手順とプログラムは{sitekit.out_link(config.REPO, "GitHub", "github", "operator")}で公開している</td></tr>
<tr><th>SNS</th><td>{sitekit.out_link(config.X_URL, "X（@scoreyoho）", "x", "operator")}・{sitekit.out_link(config.IG_URL, "Instagram（@scoreyoho）", "instagram", "operator")}</td></tr>
<tr><th>姉妹サイト</th><td>{sitekit.out_link(sister_url, sister_name, "sister", "operator")}（AIによる競馬予想）</td></tr>
<tr><th>お問い合わせ</th><td><a href="/contact/">お問い合わせ</a></td></tr>
</tbody></table>
<section class="sec"><h2>運営の方針</h2><ul>
<li>くじの対象になったBリーグとサッカーの試合を、選ばずに全試合予報する。</li>
<li>成績は{since}の試合から数え、外れた試合も消さずに<a href="/results/">予報の答え合わせ</a>に載せる。</li>
<li>締切を過ぎてから予報を書き換えない。締切の後に変わった予報は、締切の時点の内容に戻してから公開し、採点する。</li>
<li>「必ず当たる」「儲かる」といった書き方はしない。当たりにくいと見た試合は「見送り」と書く。</li>
<li>広告のリンクには「PR」と書く。広告があってもなくても、予報と成績の中身は変えない（<a href="/privacy/">広告の扱い</a>）。</li>
<li>このサイトは個人が運営している。くじを運営するJSC（日本スポーツ振興センター）、各リーグ、各クラブとは関係がない。</li></ul></section>
<section class="sec"><h2>予報の作り方</h2><ol>
<li>Bリーグの公式サイトと、くじの公式サイトから、試合の結果、公示された離脱の一覧、くじの対象の試合、締切を集める。ほかのメディアの記事やSNSは材料にしない。</li>
<li>今季の結果から、式で両チームの強さを出し、バスケは点差、サッカーは得点の見込みを計算する。</li>
<li>その見込みから、くじの選択肢（バスケは16通り、サッカーは18通り）それぞれの確率を計算し、高い順に◎〇▲を付ける。</li>
<li>AI（Claude）が、数字と材料を読んで試合ごとの「見立て」を書く。リーグの違うチームが当たるサッカーのカップ戦だけは、AIが得点の見込みも調整する。</li>
<li>試合が終わったら、くじの公式の結果と払戻金で採点する。</li></ol>
<p>予報は前日の夜に出し、材料が変わった試合は当日の朝に見直す。見直した理由は試合ページの「予報の更新」に書く。式の中身と、これまでに式を変えた記録は<a href="/about/">予報の方法</a>に、確率が実際の結果と合っているかは<a href="/accuracy/">予報の確かさ</a>に載せている。</p></section>
<section class="sec" id="teisei"><h2>訂正のしかた</h2><ul>
<li>試合の結果、払戻金、チームの情報などの誤りは、<a href="/contact/">お問い合わせ</a>から知らせてほしい。公式の記録と見比べて、誤りなら直す。</li>
<li>結果や払戻金を直したときは、的中率と回収率も計算し直す。</li>
<li>外れた予報は誤りとして扱わない。締め切った予報の◎〇▲と確率は、あとから直さない。</li>
<li>予報の式を変えたときは、変えた日と理由を<a href="/about/">予報の方法</a>に書く。前の式で出した予報は書き換えず、成績も式ごとに分けて載せる。</li>
<li>予報と結果のデータを変えた履歴は、{sitekit.out_link(config.REPO, "GitHub", "github", "operator")}で誰でも見られる。</li></ul></section>
<section class="sec"><h2>免責事項</h2><p>このサイトの予報と情報は、正確さや完全さを保証するものではない。この情報を使って生じた損害について、運営者は責任を負わない。</p></section>"""


def vs_privacy() -> str:
    if not config.VS_API:
        return ""
    return ('<section class="sec"><h2>AI vs あなた</h2><p>「AI vs あなた」に参加するときだけ、ランキングに出す名前（ニックネーム）を入れてもらう。'
            "参加の記録は、ブラウザの中（ローカルストレージ）に保存する合言葉でつながる。サーバーには合言葉をそのまま残さず、元に戻せない形にして保存する。"
            "メールアドレスは集めない。登録が続くのを防ぐため、接続元のIPアドレスから作った目印を持つが、1時間ほどで消す（IPアドレスそのものは保存しない）。</p></section>")


def adsense_privacy() -> str:
    """Google AdSense を使うときにプライバシーのページへ書くこと（AdSense の決まりで必要）。番号が空なら書かない。"""
    if not config.ADSENSE_CLIENT:
        return ""
    return ('<p>このサイトは、Googleの広告サービス「Google AdSense」も使っている。Googleなどの第三者の配信事業者は、Cookieを使って、'
            "見ている人がこのサイトやほかのサイトを過去に見た情報をもとに広告を出す。"
            "Googleは広告Cookieを使うことで、このサイトやほかのサイトを見た情報をもとに、Googleとそのパートナーが合った広告を出せるようにしている。"
            f'見ている人に合わせた広告は、{sitekit.out_link("https://adssettings.google.com/?hl=ja", "Googleの広告設定", "google", "privacy")}で止められる。'
            f'データの扱いは{sitekit.out_link("https://policies.google.com/technologies/partner-sites?hl=ja", "Googleのサービスを使用するサイトやアプリから収集した情報のGoogleによる使用", "google", "privacy")}にある。</p>')


def privacy_body() -> str:
    if config.GA_ID:
        ga = ('<p>このサイトは、Google LLCのアクセス解析ツール「Googleアナリティクス」を使っている（タグの管理には「Googleタグマネージャー」を使う）。Googleアナリティクスはデータを集めるためにCookieを使い、'
              "見たページ、滞在時間、押したリンクやボタン（広告や公式サイトへのリンク、試合シミュレーション、並べ替えなど）、おおよその地域、使っている端末などの情報を集める。"
              "入力した名前などの文字は送らない。情報は匿名で集められ、個人を特定するものではない。"
              f'データの扱いは{sitekit.out_link("https://policies.google.com/technologies/partner-sites?hl=ja", "Googleのサービスを使用するサイトやアプリから収集した情報のGoogleによる使用", "google", "privacy")}にある。'
              f'集められたくない場合は、ブラウザの設定でCookieを無効にするか、{sitekit.out_link("https://tools.google.com/dlpage/gaoptout?hl=ja", "Googleアナリティクス オプトアウト アドオン", "google", "privacy")}を使える。</p>')
    else:
        ga = "<p>今はアクセス解析を使っていない。使い始めるときは、このページに書き足す。</p>"
    if config.VS_API:
        # 勝負ではランキングに出す名前を入れてもらうので、「名前を集めていない」とは書かない
        personal = ("このサイトは、見ている人の本名やメールアドレスなどの個人情報を集めていない。"
                    "「AI vs あなた」に参加するときに入れてもらうのは、ランキングに出すニックネームだけだ（くわしくは下の「AI vs あなた」）。"
                    "本名は入れないでほしい。")
    else:
        personal = "このサイトは、見ている人の名前やメールアドレスなどの個人情報を集めていない。"
    return f"""<h1>プライバシーポリシー</h1>
<p class="lead">このサイトが扱う情報と、その使い方。会員登録は無く、名前やメールアドレスを入れなくても、すべてのページを見られる。</p>
<section class="sec"><h2>個人情報</h2><p>{personal}お問い合わせでいただいた情報は返事のためだけに使い、法令に基づく場合を除いて第三者に渡さない。</p></section>
<section class="sec"><h2>アクセス解析</h2>{ga}</section>
{vs_privacy()}<section class="sec"><h2>画面の明るさの設定</h2><p>「画面の明るさを切り替える」で選んだ設定は、次に開いたときのために、その端末のブラウザの中（ローカルストレージ）に保存する。サーバーには送らない。</p></section>
<section class="sec"><h2>広告</h2><p>このサイトは、{esc(config.AD_ASP)}のアフィリエイトプログラムを使い、くじを買えるサービス（楽天toto）へのリンクを載せている。広告のリンクには「PR」と書いている。リンクから利用登録などがあると、このサイトに報酬が支払われることがある。予報と成績の中身は、広告があってもなくても変えない。リンクを押したときに、広告の会社がCookieを使って、どのサイトから来たかを記録することがある。</p>{adsense_privacy()}</section>
<p class="note">2026年12月に制定。必要に応じて変えることがある。</p>"""


def contact_body() -> str:
    x = f'Xの{sitekit.out_link(config.X_URL, "@scoreyoho", "x", "contact")}へのダイレクトメッセージ'
    if config.CONTACT_MAIL:
        m = esc(config.CONTACT_MAIL)
        how = f'<p>メール（<a href="mailto:{m}">{m}</a>）か、{x}で受け付けている。</p>'
    else:
        how = f"<p>{x}で受け付けている。</p>"
    return (f"<h1>お問い合わせ</h1>{banner('contact')}{how}<ul><li>予報や結果、データの誤りに気づいたときは、試合ページのURLを添えて知らせてほしい。</li>"
            "<li>どの選択肢を買うかといった、個別の相談には答えていない。</li></ul>"
            '<p class="note">いただいた情報の扱いは<a href="/privacy/">プライバシーポリシー</a>のとおり。</p>')


def not_found_body() -> str:
    return (f'<h1>ページが見つかりません</h1>{twins.img("twins-lost", 220)}<p>URLが変わったか、まだ作られていないページだ。</p>'
            '<p>試合のページを探しているときは、日付の一覧かチームの一覧から行けます。</p>'
            '<ul><li><a href="/">今日の予報</a></li><li><a href="/days/">日付の一覧</a></li><li><a href="/teams/">チームの一覧</a></li>'
            '<li><a href="/results/">予報の答え合わせ</a></li><li><a href="/about/">予報の方法</a></li><li><a href="/guide/">はじめての方へ</a></li></ul>')


def build_info_pages() -> None:
    name = config.SITE_NAME
    write("/about/", page(f"予報の方法｜{name}", about_body(), "/about/",
                          desc="スコア予報の作り方。材料、AIが決めること、16通りの確率の出し方、◎〇▲と読みやすさ、予報を出す時刻、採点の決まり。",
                          crumbs=[("予報の方法", "/about/")]))
    write("/operator/", page(f"運営者情報｜{name}", operator_body(), "/operator/", desc=f"{name}の運営者情報。運営の方針、予報の作り方（式とAIの役割）、誤りの訂正のしかた、免責事項、お問い合わせ先。",
                             crumbs=[("運営者情報", "/operator/")]))
    write("/privacy/", page(f"プライバシーポリシー｜{name}", privacy_body(), "/privacy/", desc=f"{name}のプライバシーポリシー。個人情報、アクセス解析（Cookie）、画面の設定の保存、広告（アフィリエイト）の扱い。",
                            crumbs=[("プライバシーポリシー", "/privacy/")]))
    write("/contact/", page(f"お問い合わせ｜{name}", contact_body(), "/contact/", desc=f"{name}へのお問い合わせの方法。予報や結果、データの誤りの連絡先と、いただいた情報の扱い。",
                            crumbs=[("お問い合わせ", "/contact/")]))
    write("/404.html", page(f"ページが見つかりません｜{name}", not_found_body(), "/404.html", noindex=True))


# ---- サイトマップ・RSS・robots.txt・大きさの記録 ----

NOINDEX_META = '<meta name="robots" content="noindex">'


def _iso(d: str) -> str:
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"


def _game_lastmod(g: dict, pred: dict, today: str) -> str:
    """試合ページが最後に変わった日：予報の更新の日。試合の日を迎えたら、その日（結果待ち・結果が出る）。"""
    ups = [u["at"][:10].replace("-", "") for u in pred.get("updates", []) if u.get("at")]
    d = max(ups) if ups else g["date"]
    if today >= g["date"]:
        d = max(d, g["date"])
    return min(d, today)


def lastmod_for(path: str, data: dict) -> str | None:
    """サイトマップの lastmod（YYYYMMDD）。いつ変わったか分からないページは None。"""
    today = data["now"].strftime("%Y%m%d")
    m = re.fullmatch(r"/game/([^/]+)/", path)
    if m:
        gid = m.group(1)
        g = next((gs[gid] for gs in data["games"].values() if gid in gs), None)
        pred = data["preds"].get(gid)
        return _game_lastmod(g, pred, today) if g and pred else today if g else None
    m = re.fullmatch(r"/day/(\d{8})/", path)
    if m:
        return min(m.group(1), today)
    m = re.fullmatch(r"/team/([^/]+)/", path)
    if m:
        t = next((t for t in entry_pages.teams(data) if t["key"] == m.group(1)), None)
        return entry_pages.team_lastmod(t, data) if t else None
    if path == "/howto/":
        return "20261220"
    if path == "/week/":
        return today
    m = re.fullmatch(r"/week/(\d{8})/", path)
    if m:
        return min((datetime.strptime(m.group(1), "%Y%m%d") + timedelta(days=6)).strftime("%Y%m%d"), today)
    if path.startswith("/league/"):
        return today
    if path.startswith(("/season/", "/review/", "/data/", "/dream/")) or path in ("/preview/", "/calendar/"):
        return today
    return today if path in ("/", "/results/", "/strategy/", "/days/", "/data/", "/accuracy/") else None


# ---- AI vs あなた：ランキングとルールのページ（/vs/） ----

VS_RULES = [
    "選べるのは、予報を出している試合。締切（試合開始の10分前）まで何度でも変えられ、締切を過ぎると変えられない。",
    "採点は、選んだ点差を1回200円で買ったとして行う。当たれば実際の払戻、外れは0円。特払いの試合は、どの点差でも特払いの額。不成立（試合中止）と結果待ちの試合は数えない。",
    "順位は、その月の回収率（払戻の合計÷購入の合計）の高い順。月10試合以上選んだ人だけが対象。同じ回収率は同じ順位で、1〜3位に称号が付く（今月の分は暫定）。",
    "AIとの勝負は、実際の点差に近いほうの勝ち。選んだ帯の中なら近さは0、外なら帯のいちばん近い端までの点数。同じ近さなら引き分け。AIの◎が無い試合は数えない。",
    "月は試合の日付で分け、翌月4日0時に締めて順位を確定する。確定したあとに結果が直っても、その月の順位は変えない。",
    "締切前は、自分の選んだ点差だけが見える。ほかの人の選択は出さない。",
    "名前は2〜12文字。記号とURLは使えない。不適切な名前は消すことがある。",
    "参加の記録は、このブラウザに保存する合言葉でつながっている。ブラウザのデータを消すと、別の参加者になる。",
    "このゲームは無料で、賞品はない。実際のくじの購入とは関係ない。",
]


def build_vs() -> None:
    """「AI vs あなた」のランキングと自分の成績（中身は vs.js がサーバーから読む）とルール。VS_API が無いときは作らない。"""
    if not config.VS_API:
        return
    api = esc(config.VS_API)
    rules = "".join(f"<li>{esc(r)}</li>" for r in VS_RULES)
    body = (f'<h1>AI vs あなた</h1>{banner("vs")}<p class="lead">試合ごとに点差の16通りから1つ選んで、AIの◎と勝負する。'
            '無料で、名前を入れるだけ（登録・ログインは無い）。選ぶのは各試合のページから（<a href="/">今日の予報</a>・<a href="/days/">日付の一覧</a>）。</p>'
            f'<section class="sec"><h2>今月のランキング</h2><div data-vs-board="this" data-api="{api}"><p class="note">読み込み中。</p></div></section>'
            f'<section class="sec"><h2>先月のランキング</h2><div data-vs-board="last" data-api="{api}"><p class="note">読み込み中。</p></div></section>'
            f'<section class="sec"><h2>あなたの成績</h2><div data-vs-me data-api="{api}"><p>まだ参加していない。試合のページの「AI vs あなた」から選ぶと、ここに出る。</p></div></section>'
            f'<section class="sec"><h2>ルール</h2><ul class="vs-rules">{rules}</ul></section>')
    write("/vs/", page(f"AI vs あなた（点差でAIと勝負・月間ランキング）｜{config.SITE_NAME}", body, "/vs/",
                       desc="Bリーグの試合ごとに点差を1つ選んで、AIの予報と勝負する無料のゲーム。月ごとの回収率でランキングを出す。",
                       crumbs=[("AI vs あなた", "/vs/")]))


# ---- AI vs あなた：サーバーが読む試合と結果（/vsgame/） ----

def _int_or_none(v) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def vsgame_day(date: str, data: dict) -> dict:
    """「AI vs あなた」のサーバーが読む、その日の試合と結果。予報のある試合だけ。
    結果は採点に要る status・win_no・payout_yen・margin（ホームから見た点差）・est だけ（オッズ・投票率は入れない）。"""
    games = {}
    for gid, g in sorted(data["games"].get(date, {}).items()):
        pred = data["preds"].get(gid)
        if not pred or sitekit.is_soccer(g):      # ゲームはバスケだけ（サーバーが点差の16通りで採点する）
            continue
        row = data["ledger"].get(gid)
        result = None
        if row and row.get("status"):
            off = row["status"] == "不成立"
            hs, as_ = _int_or_none(row.get("home_score")), _int_or_none(row.get("away_score"))
            result = {"status": row["status"],
                      "win_no": None if off else _int_or_none(row.get("win_no")),
                      "payout_yen": None if off else _int_or_none(row.get("payout_yen")),
                      "margin": None if off or hs is None or as_ is None else hs - as_,
                      "est": 1 if str(row.get("est")) == "1" else 0}
        games[gid] = {"sport": "basket", "league": g["league"], "home": g["home"], "away": g["away"],
                      "deadline": g["deadline"], "ai": pred["marks"]["◎"], "result": result}
    return {"date": date, "games": games}


def build_vsgame(data: dict) -> None:
    """今月と先月の日付で、予報のある試合がある日だけ /vsgame/<日付>.json を書き、/vsgame/index.json に日付ごとの版を書く。
    VS_API が空でも書く（公開前の確認で、本番のサーバーがここを読むため）。"""
    now = data["now"]
    months = {now.strftime("%Y%m"), (now.replace(day=1) - timedelta(days=1)).strftime("%Y%m")}
    (OUT / "vsgame").mkdir(parents=True, exist_ok=True)
    days = {}
    for date in sorted(data["games"]):
        if date[:6] not in months:
            continue
        day = vsgame_day(date, data)
        if not day["games"]:
            continue
        text = json.dumps(day, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        (OUT / "vsgame" / f"{date}.json").write_text(text, encoding="utf-8")
        days[date] = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    (OUT / "vsgame" / "index.json").write_text(json.dumps({"days": days}, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def site_paths() -> list[str]:
    """出力先にある、検索に載せるページ（noindex のページを除く）のパス。"""
    out = []
    for f in sorted(OUT.rglob("*.html")):
        if NOINDEX_META in f.read_text(encoding="utf-8"):
            continue
        rel = f.relative_to(OUT).as_posix()
        out.append("/" + (rel[: -len("index.html")] if rel.endswith("index.html") else rel))
    return sorted(out, key=lambda p: (p != "/", p))


def build_sitemap(data: dict, paths: list[str]) -> None:
    urls = []
    for p in paths:
        m = lastmod_for(p, data)
        urls.append(f"<url><loc>{esc(config.BASE_URL + p)}</loc>{f'<lastmod>{_iso(m)}</lastmod>' if m else ''}</url>")
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                     + "".join(urls) + "</urlset>\n", encoding="utf-8")


def _pub_date(g: dict, pred: dict) -> str:
    """RSS の pubDate：最初に予報を出した時刻（読めなければ試合の日の0時）。"""
    try:
        t = datetime.fromisoformat(pred["updates"][0]["at"])
    except (KeyError, IndexError, TypeError, ValueError):
        t = datetime.strptime(g["date"], "%Y%m%d").replace(tzinfo=common.JST)
    return format_datetime(t)


def build_feed(data: dict) -> None:
    """新しい試合ページ30件の RSS。"""
    games = [g for gs in data["games"].values() for g in gs.values() if g["gid"] in data["preds"]]
    games.sort(key=lambda g: (g["date"], g["tipoff"], g["gid"]), reverse=True)
    items = []
    for g in games[:30]:
        pred = data["preds"][g["gid"]]
        url = esc(f"{config.BASE_URL}/game/{g['gid']}/")
        title = game_title(g, data)
        items.append(f"<item><title>{esc(title)}</title><link>{url}</link><guid>{url}</guid><pubDate>{_pub_date(g, pred)}</pubDate>"
                     f"<description>{esc(sitekit.lead_text(g, pred, data['options']))}</description></item>")
    (OUT / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{esc(config.SITE_NAME)}</title><link>{esc(config.BASE_URL)}/</link><description>{esc(config.DESC)}</description>"
        "<language>ja</language>" + "".join(items) + "</channel></rss>\n", encoding="utf-8")


def _state_suffix(path: str, data: dict) -> str:
    """IndexNow で知らせる「状態」に付ける印：試合ページは予報の更新の回数と結果の有無、日付ページは予報と結果の数。
    （更新日だけだと、同じ日のうちに変わったときに気づけないため）"""
    m = re.fullmatch(r"/game/([^/]+)/", path)
    if m:
        pred = data["preds"].get(m.group(1)) or {}
        return f"u{len(pred.get('updates', []))}" + ("r" if m.group(1) in data["ledger"] else "")
    m = re.fullmatch(r"/day/(\d{8})/", path)
    if m:
        gids = data["games"].get(m.group(1), {})
        return f"p{sum(g in data['preds'] for g in gids)}r{sum(g in data['ledger'] for g in gids)}"
    return ""


def build_indexnow(data: dict, paths: list[str]) -> None:
    """IndexNow 用の「ページ → いまの状態（更新日＋印）」（site/indexnow.py が前に知らせた状態と比べる）と、鍵のファイル。"""
    state = {p: (lastmod_for(p, data) or "-") + _state_suffix(p, data) for p in paths}
    (OUT / "indexnow-state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
                                             encoding="utf-8")
    k = SITE / "indexnow_key.txt"
    if k.exists():
        key = k.read_text(encoding="utf-8").strip()
        (OUT / f"{key}.txt").write_text(key, encoding="utf-8")


def build_robots() -> None:
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {config.BASE_URL}/sitemap.xml\n", encoding="utf-8")


def build_ads_txt() -> None:
    """ads.txt：このサイトの広告枠を売ってよい相手（Google AdSense）を書く。番号が空なら置かない。"""
    if config.ADSENSE_CLIENT:
        pub = config.ADSENSE_CLIENT.removeprefix("ca-")
        (OUT / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")


def build_icons() -> None:
    """favicon.ico（16・32・48）と、スマホのホーム画面用のアイコン（180×180。白地）。形はヘッダーのロゴの天気マーク（og.mark_image）。"""
    og.mark_image(48).save(OUT / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    og.mark_image(180, bg=(255, 255, 255), pad=0.14).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)


def llms_record(data: dict) -> list[str]:
    """llms.txt の「いまの成績」：AI が数字をそのまま引けるように、トップの「これまでの成績」と同じ数え方の数字を文で書く。"""
    since = config.STATS_FROM
    rows = [r for r in data["ledger"].values() if str(r.get("date", "")) >= since]
    s = score.summary(rows, score.DEFAULT, since)
    today = data["now"].strftime("%Y%m%d")
    out = ["## いまの成績", "", f"- {sitekit.fmt_ymd(today)}の時点。{sitekit.fmt_ymd(since)}からの{s['games']}試合（不成立の試合は除く）。"]
    if s["games"]:
        fav = sitekit.fav_stats(rows, data["preds"], data["options"])
        out += [f"- {'勝敗' if SOCCER_LIVE else '勝つチーム'}の的中率：{sitekit.rate(fav[0], fav[1])}（{fav[1]}試合中{fav[0]}試合）",
                f"- ◎〇▲を各200円で買ったときの回収率：{sitekit.roi_text(s['stake'], s['ret'])}"
                f"（購入{sitekit.yen(s['stake'])}・払戻{sitekit.yen(s['ret'])}）",
                f"- ◎（いちばん確率の高い選択肢）の的中率：{sitekit.rate(s['hit_honmei'], s['games'])}"]
        kept, _, every = (score.summary(rs, score.DEFAULT, "0") for _, rs in sitekit.skip_groups(rows))
        if every["games"] and kept["games"]:
            out.append(f"- うち{sitekit.MODEL4_DAY}からの{every['games']}試合の回収率：全試合 {sitekit.roi_text(every['stake'], every['ret'])}・"
                       f"見送り（くもり）を除く{kept['games']}試合 {sitekit.roi_text(kept['stake'], kept['ret'])}")
    nxt = sitekit.next_day({d: list(gs.values()) for d, gs in data["games"].items()}, data["now"])
    if nxt:
        out.append(f"- 次の試合日の予報：{config.BASE_URL}/day/{nxt}/（{sitekit.fmt_ymd(nxt)}）")
    return out + [""]


def build_llms(data: dict | None = None) -> None:
    """llms.txt：AI がこのサイトを読むときの案内（サイトの説明と、いまの成績、主なページ・データの場所）。"""
    b = config.BASE_URL
    lines = [
        f"# {config.SITE_NAME}", "", f"> {config.DESC}", "",
        "- 予報は前日の夜（21時台）と当日の朝（8時前）に出す。締切（試合開始の10分前）の20分前より後は変えない。",
        f"- 成績は{sitekit.fmt_ymd(config.STATS_FROM)}の試合から数え、外れた試合も不成立の試合もすべて載せている。",
        "- 予報は情報提供を目的としたもので、的中や利益を保証するものではない。",
        f"- 運営：{config.SITE_NAME}（{b}/operator/）。公式のくじ（WINNER）・JSC・各リーグ・各クラブとは関係ない。", "",
        *(llms_record(data) if data else []),
        "## 主なページ", "",
        f"- [今日の予報]({b}/): 次の試合日の全試合の予報、直近の答え合わせ、これまでの成績",
        f"- [予報の答え合わせ]({b}/results/): 的中率と回収率（リーグ別・月別・読みやすさ別）と、直近50試合の結果",
        f"- [買い方別の回収率]({b}/strategy/): ◎だけ・◎と〇・◎〇▲の買い方で比べた成績",
        f"- [予報の方法]({b}/about/): 材料、確率の出し方、◎〇▲と読みやすさ、予報を出す時刻、採点の決まり",
        f"- [日付の一覧]({b}/days/): これまでに予報を出した日。日付から、その日の全試合の予報と結果へ行ける",
        f"- [チームの一覧]({b}/teams/): チームごとの今季の成績、次の試合の予報、そのチームの試合の予報の成績",
        f"- [点差とスコアの出方]({b}/data/): くじの選択肢（バスケの点差16通り・サッカーのスコア18通り）が、今季の試合で何回出たか",
        f"- [予報の確かさ]({b}/accuracy/): 予報の確率が実際の結果と合っているかの検証",
        f"- [はじめての方へ]({b}/guide/): くじの仕組みと、予報の読み方、よくある質問",
        f"- [順位予想]({b}/season/): Jリーグ（J1〜J3）とBリーグ（B.PREMIER・B.ONE）の今の順位表と、残りの試合を1万回くり返して出した最終順位・昇格・プレーオフ・優勝の確率（毎日更新）",
        f"- [シーズンの振り返り]({b}/review/): 番狂わせ、予報の式で読みやすかったチーム、公開した予報の成績",
        f"- [ホームの有利さ]({b}/data/home/)・[引き分けの出方]({b}/data/draw/)・[払戻の傾向]({b}/data/payout/)・[みんなの投票とAI]({b}/data/votes/): 今季の試合とくじの結果をまとめた数",
        f"- [先出し予報]({b}/preview/): くじの対象として発表される前の試合を、予報と同じ式の数で先に出したもの",
        f"- [夢の対戦]({b}/dream/): 実際には組まれていない対戦を、予報と同じ式で計算したもの（くじの対象ではない）",
        f"- [くじのある時期]({b}/calendar/)・[用語集]({b}/glossary/)",
        f"- [キックとダンク]({b}/twins/): 案内役のふたご（サッカーボールの子とバスケットボールの子）のプロフィール", "",
        "## データ", "",
        f"- [成績の記録（CSV）]({b}/results.csv): 1試合1行。予報の◎〇▲、自信度（読みやすさ。A＝晴れ・B＝晴れときどきくもり・C＝くもり）、結果、払戻",
        f"- [サイトマップ]({b}/sitemap.xml)",
        f"- [更新のフィード]({b}/feed.xml)", "",
        "## 試合ページ", "",
        f"- 1試合に1ページ（{b}/game/＜試合の番号＞/）。バスケは点差の16通り、サッカーは90分のスコアの18通りの確率と、勝つ確率、見立て、チームの調子、結果を載せている。",
    ]
    (OUT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def soccer_team_path(data: dict):
    """チーム名 → サッカーのチームのページのパス（ページの無いチームは None）。"""
    return lambda name: (entry_pages._by_name(data).get(("soccer", name)) or {}).get("path")


def offseason_pages(data: dict) -> list[dict]:
    """試合の少ない時期にも読まれる入口のページ：順位予想・シーズンの振り返り・データの読みもの・くじのある時期と用語集。"""
    season_pages.JS_VER = _ver("season.js")
    tp = soccer_team_path(data)
    btp = entry_pages.basket_team_path(data)
    fx_tp = lambda x, name: btp(x["league"], name) if x["league"] in ("B.PREMIER", "B.ONE") else tp(name)   # noqa: E731
    return (season_pages.pages(data, tp, bseason_pages.leads(data)) + bseason_pages.pages(data, btp) + review_pages.pages(data, tp)
            + data_pages.pages(data) + guide_pages.pages(data) + [preview_pages.page(data, fx_tp)])


def build_entry(data: dict) -> None:
    """入口のページ（チーム・一覧など）。中身は entry_pages ほかが作る。"""
    for p in entry_pages.all_pages(data) + offseason_pages(data):
        body = p["body"]
        if p.get("banner"):                                   # 見出しのすぐ下に見出し画像
            body = body.replace("</h1>", "</h1>" + banner(p["banner"]), 1)
        label = p["crumbs"][0][0] if p.get("crumbs") else ""
        write(p["path"], page(p["title"], body, p["path"], desc=p["desc"], crumbs=p["crumbs"], ld_items=p.get("ld") or None,
                              og_image=page_og(p["path"], p["title"], label, **(p.get("og") or {}))))


def _dream_body(item: dict, data: dict) -> str:
    """夢の対戦の1件分（試合ページと同じ部品：確率の図、◎〇▲、1万回くり返したら、シミュレーション）。"""
    g, pred, opts = item["g"], item["pred"], data["options"]
    if item["sport"] == "soccer":
        fc = soccer_pages.chart(pred, g["home"], g["away"]) + f'<p class="note">{esc(soccer_pages.CHART_NOTE)}</p>'
        extra = soccer_pages.sim_section(g, pred) + soccer_pages.play_section(g, pred, None, _ver("soccersim.js"))
    else:
        fc = chart(pred, opts, g["home"], g["away"])
        extra = sim_section(g, pred, opts) + play_section(g, pred, opts, data)
    return (f'<section class="sec"><h2>予報の式で計算すると</h2>{fc}{_marks_list(pred, opts, g)}</section>'
            f'{extra}')


def build_dream(data: dict) -> None:
    """夢の対戦（/dream/ と /dream/<名前>/）。実際には組まれていない対戦を、予報と同じ式で計算して、シミュレーションで見せる。"""
    items = dream_pages.matchups(data)
    feat = dream_pages.featured(items, data)
    note = ('<section class="sec"><h2>この対戦について</h2><ul><li>実際には組まれていない対戦を、試合の予報と同じ式で計算した遊びのページ。'
            'くじの対象の試合ではない。</li><li>対戦するチームは、毎日の順位と強さから自動で選んでいる。</li>'
            '<li>サッカーで、リーグの違うチームの対戦は、リーグが1つ違うごとに、上のリーグのチームの得点の見込みを0.3上げ、下のリーグのチームを0.3下げた。</li>'
            '<li>バスケは中立の会場として、ホームの有利さを入れずに計算した。</li></ul></section>')
    for it in items:
        path = f"/dream/{it['slug']}/"
        others = "".join(f'<a href="/dream/{x["slug"]}/">{esc(x["title"].split("：")[1])}</a>' for x in items if x is not it)
        body = (f'<h1>夢の対戦：{esc(it["title"])}</h1><p class="lead">{esc(it["why"])}{esc(dream_pages.lead(it, data["options"]))}</p>'
                f'{_dream_body(it, data)}{note}{sitekit.share_html(path, "夢の対戦：" + it["title"], "dream")}'
                f'<p class="more">{others}<a href="/dream/">夢の対戦の一覧</a></p>')
        write(path, page(f"夢の対戦：{it['title']}（シミュレーション）｜{config.SITE_NAME}", body, path,
                         desc=f"{it['why']}{dream_pages.lead(it, data['options'])}予報と同じ式で計算し、試合シミュレーションで見られる。",
                         crumbs=[("夢の対戦", "/dream/"), (it["title"].split("：")[0], path)]))
    lis = "".join(f'<li><a href="/dream/{x["slug"]}/">{esc(x["title"])}</a><span class="lr">{esc(dream_pages.lead(x, data["options"]))}</span></li>'
                  for x in items)
    top = ""
    if feat:
        top = (f'<section class="sec"><h2>今週の夢の対戦：{esc(feat["title"])}</h2><p>{esc(feat["why"])}</p>'
               f'<p class="more"><a href="/dream/{feat["slug"]}/">この対戦をシミュレーションで見る</a></p></section>')
    body = ('<h1>夢の対戦：組まれていないカードをシミュレーション</h1>'
            '<p class="lead">J1の1位と2位、J1とJ2の首位どうし、B.PREMIERの強さ1位と2位など、実際には組まれていない対戦を、'
            '試合の予報と同じ式で計算した。対戦は毎日の順位と強さで入れ替わる。</p>'
            f'{top}<section class="sec"><h2>対戦の一覧</h2><ol class="daylist">{lis or "<li>試合の記録がたまると、ここに出す。</li>"}</ol></section>{note}'
            '<p class="more"><a href="/season/">順位予報</a><a href="/review/">シーズンの振り返り</a><a href="/calendar/">くじのある時期</a></p>')
    write("/dream/", page(f"夢の対戦：Jリーグ・Bリーグの組まれていないカードをシミュレーション｜{config.SITE_NAME}", body, "/dream/",
                          desc="J1の1位と2位、J1とJ2の首位どうしなど、実際には組まれていない対戦を、AI予報と同じ式で計算して試合シミュレーションで見られるページ。",
                          crumbs=[("夢の対戦", "/dream/")]))


def build_search(data: dict) -> None:
    """検索の窓（app.js）が読む一覧：チームのページと、近い日の試合。t＝名前、s＝添える文、u＝行き先、k＝検索だけに使う別の呼び名、g＝試合（何も打っていないときに出す）。"""
    now = data["now"]
    items = []
    days = sitekit.upcoming_days(data["games"], now)[:3]
    past = [d for d in sitekit.forecast_days(data["games"], data["preds"]) if d not in days][-3:]
    for d in days + past[::-1]:
        for g in _day_order(d, data):
            if g["gid"] not in data["preds"] and sitekit.deadline_passed(g, now):
                continue
            row = data["ledger"].get(g["gid"])
            res = sitekit.result_short(row, True) if row else "予報"
            names = full_names(g, data)
            items.append({"t": f'{g["home"]} vs {g["away"]}', "s": f'{g["league"]}　{sitekit.fmt_md(d)} {g["tipoff"]}　{res}',
                          "u": f'/game/{g["gid"]}/', "k": " ".join(names.values()) + (" サッカー" if sitekit.is_soccer(g) else " バスケ"), "g": 1})
    for t in entry_pages.teams(data):
        nx = entry_pages.next_short(t, data)
        items.append({"t": t["full"] or t["name"], "s": f'{t["league"]}のチーム' + (f"　{nx}" if nx else ""), "u": t["path"],
                      "k": t["name"] + (" サッカー" if t["sport"] == "soccer" else " バスケ")})
    (OUT / "search.json").write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for t in entry_pages.teams(data):
        ics = entry_pages.team_ics(t, data)
        if ics:
            d = OUT / t["path"].strip("/")
            d.mkdir(parents=True, exist_ok=True)
            (d / "schedule.ics").write_text(ics, encoding="utf-8", newline="")
    (OUT / "myteam.json").write_text(json.dumps(entry_pages.team_feed(data), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def build_stats(data: dict) -> None:
    """サイト全体の大きさとファイル数（GitHub Pages の上限は1GB。size.yml が公開中のこれを読む）。必ず最後に書く。"""
    stats = sitekit.dir_stats(OUT)
    (OUT / "build-stats.json").write_text(json.dumps({**stats, "built": data["now"].isoformat(timespec="seconds")}), encoding="utf-8")


def copy_assets() -> None:
    for p in ASSETS.glob("*"):
        if p.is_file():
            shutil.copy2(p, OUT / p.name)
    if (ASSETS / "3d").is_dir():   # three.js と選手のモデル（3D）
        shutil.copytree(ASSETS / "3d", OUT / "3d", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.md"))


def build_lab() -> None:
    """3D の選手モデルを確かめる見本の画面（隠しページ。noindex で、どこからもリンクしない）。"""
    imports = json.dumps({"imports": {"three": "/3d/three.module.min.js", "three/addons/": "/3d/addons/"}})
    body = (f'<h1>3D の選手モデル（見本）</h1><p class="lead">試合シミュレーションの3D表示に使う選手のモデルを確かめるためのページ。'
            f'ふつうのページからはリンクしていない。</p><div class="lab-view"></div><p class="lab-msg">読み込み中…</p>'
            f'<div class="lab-btns play-ctrl"></div><script type="importmap">{imports}</script>'
            f'<script type="module" src="/lab-player.js?v={_ver("lab-player.js")}"></script>')
    write("/lab/player/", page(f"3D の選手モデル（見本）｜{config.SITE_NAME}", body, "/lab/player/", noindex=True))


def main(root: Path | None = None, out: Path | None = None) -> int:
    global OUT
    root = Path(root or os.environ.get("SCORE_ROOT") or ROOT)
    OUT = Path(out or os.environ.get("SITE_OUT") or ROOT / "_site")
    OUT.mkdir(parents=True, exist_ok=True)
    twins.OUT_DIR = OUT / "img"
    global SOCCER_LIVE
    global DATA
    data = DATA = load(root)
    SOCCER_LIVE = any(sitekit.is_soccer(p) for p in data["preds"].values())
    config.HEADER_SUB, config.DESC = sitekit.site_texts(SOCCER_LIVE)
    copy_assets()
    for date, gs in sorted(data["games"].items()):
        for gid, g in gs.items():
            if gid in data["preds"]:
                build_game(g, data["preds"][gid], data["ledger"].get(gid), data)
            else:
                build_game_wait(g, data)
        build_day(date, data)
    build_days(data)
    build_entry(data)
    build_top(data)
    build_dream(data)
    build_vsgame(data)
    build_vs()
    build_results(data)
    build_strategy(data)
    build_info_pages()
    build_lab()
    build_default_image()
    build_feed(data)
    build_robots()
    build_ads_txt()
    build_icons()
    build_llms(data)
    paths = site_paths()
    build_sitemap(data, paths)
    build_indexnow(data, paths)
    try:
        imgutil.prune()  # 使われなくなった画像の作り置きを消す
    except OSError:
        pass
    build_search(data)
    build_stats(data)
    print(f"サイトを作った：{OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
