"""解析の見本（実物のページ）を tests/fixtures/raw に保存する。

この作業環境からは公式サイトに接続できないため、GitHub Actions で手で動かす（.github/workflows/capture.yml）。
script と style を除いて保存する（生のHTMLをそのまま入れない）。
"""
from __future__ import annotations

import argparse
import json
import re
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import common

OUT = common.ROOT / "tests" / "fixtures" / "raw"
BASE = "https://store.toto-dream.com/dcs/subos/screen"
TOP = BASE + "/pi31/spin049/PGSPIN04901InitWinnerTop.form"
LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleBasket.form"
GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId={c}&holdCntId={h}"
RESULTS = BASE + "/pi40/spin058/PGSPIN05801LnkBasketballMatch.form"
S_LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleSuccer.form"          # 公式の綴りのまま（Succer）
S_GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameSuccer.form?commodityId={c}&holdCntId={h}"
S_RESULTS = BASE + "/pi31/spin049/PGSPIN04901LnkCheckKujiResultSoccer.form"
BLEAGUE = ("https://www.bleague.jp/schedule/?data_format=json&year={year}&mon=all&event={event}"
           "&club=&tab={tab}&ha=&fb=2&index=0")
ONCLICK = re.compile(r"fwdVictoryForecast'\s*,\s*'[^']*'\s*,\s*'([0-9A-Z]+)'\s*,\s*'(\d+)'")


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8")
    print("保存:", name, len(text), "文字", flush=True)


def prev_week(html: str, url: str) -> str | None:
    a = BeautifulSoup(html, "html.parser").select_one("a.SPIN067__select__week__btn--prev")
    return urljoin(url, a["href"]) if a and a.get("href") else None


def soccer(toto) -> None:
    """サッカーの見本：販売中と販売前の一覧、試合ページ、くじ結果（今週と前の週）。"""
    _, lst = common.follow(toto, S_LIST)
    save("toto_soccer_list.html", common.strip_page(lst))
    m = ONCLICK.search(lst)
    if m:
        _, game = common.follow(toto, S_GAME.format(c=m.group(1), h=m.group(2)))
        save("toto_soccer_game.html", common.strip_page(game))
    else:
        print("::warning::販売中のサッカーの試合が無かったので toto_soccer_game.html は取れなかった", flush=True)
    url, page = common.follow(toto, S_RESULTS)
    save("toto_soccer_results.html", common.strip_page(page))
    nxt = prev_week(page, url)
    if nxt:
        _, page = common.follow(toto, nxt)
        save("toto_soccer_results_prev.html", common.strip_page(page))

BL_DETAIL = "https://www.bleague.jp/game_detail/?ScheduleKey={key}&tab=4"
BL_HOST = "www.bleague.jp"
JL_HOST = "www.jleague.jp"
BOX_WORDS = ("ScheduleKey", "boxscore", "box_score", "api", ".json")
URL_RE = re.compile(r"""(?:https?:)?//[^\s"'<>)\\]+|/[A-Za-z0-9_\-./]*(?:api|boxscore|box_score|\.json)[A-Za-z0-9_\-./?=&%]*""")
JL_LINK_WORDS = ("メンバー", "スタメン", "出場", "ライブ", "速報", "試合データ")


def box_candidates(html: str) -> list[str]:
    """script タグ（src と中身）の中から、ボックススコアの取得先らしい URL・断片を集める。"""
    soup = BeautifulSoup(html, "html.parser")
    found: list[str] = []
    for t in soup.find_all("script"):
        if t.get("src"):
            found.append(t["src"])
        for m in URL_RE.finditer(t.string or t.get_text() or ""):
            found.append(m.group(0))
        for line in (t.get_text() or "").splitlines():
            if any(w in line for w in ("ScheduleKey", "boxscore", "box_score")):
                found.append("LINE: " + line.strip()[:300])
    for t in soup.find_all("script"):                        # ajax で取っている所の前後（取得先の手がかり）
        body = t.get_text() or ""
        for m in re.finditer(r"data_format=json|\$\.ajax|\.getJSON|fetch\(|XMLHttpRequest", body):
            found.append("LINE: CTX " + re.sub(r"\s+", " ", body[max(0, m.start() - 600):m.start() + 900]))
    out, seen = [], set()
    for u in found:
        if u not in seen and (u.startswith("LINE:") or any(w in u for w in BOX_WORDS)):
            seen.add(u)
            out.append(u)
    return out


def latest_final_key() -> str:
    best = None
    for f in sorted((common.ROOT / "data" / "bleague").glob("*/premier.json")):
        for v in json.loads(f.read_text(encoding="utf-8")).values():
            if v.get("state") == "FINAL":
                k = (v["date"], v["key"])
                if best is None or k > best:
                    best = k
    if best is None:
        raise RuntimeError("終了済みのBリーグの試合が data/bleague に無い")
    return best[1]


def bleague_players(sess) -> None:
    key = latest_final_key()
    print("Bリーグ ScheduleKey:", key, flush=True)
    url = BL_DETAIL.format(key=key)
    html = sess.get(url).text
    cands = box_candidates(html)
    print("script から見つけた候補 %d 件:" % len(cands), flush=True)
    for c in cands:
        print("  ", c, flush=True)
    save("bleague_box_urls.txt", "\n".join([url] + cands) + "\n")
    save("bleague_box.html", common.strip_page(html))
    soup = BeautifulSoup(html, "html.parser")
    ctx = []
    for t in soup.find_all("script"):                        # boxscore という語の前後（表を組み立てる所の手がかり）
        body = t.get_text() or ""
        for m in re.finditer(r"boxscore|BoxScore|_contexts\.[A-Za-z]+\s*=", body):
            ctx.append(re.sub(r"\s+", " ", body[max(0, m.start() - 300):m.start() + 700]))
    for t in soup.find_all("script"):                        # 更新（ポーリング）まわりの前後
        body = t.get_text() or ""
        for m in re.finditer(r"errorCount|maxId|\.transfer|getBoxscore|get_boxscore|boxscore_|_boxscore", body):
            ctx.append("POLL " + re.sub(r"\s+", " ", body[max(0, m.start() - 400):m.start() + 1200]))
    srcs = [t["src"] for t in soup.find_all("script", src=True)]
    print("script src 一覧:", flush=True)
    for x in srcs:
        print("  ", x, flush=True)
    save("bleague_box_script.txt", "SRC\n" + "\n".join(srcs) + "\n\n" + "\n\n".join(ctx[:80])[:190000])
    nj = 0
    for x in srcs:
        full = urljoin(url, "https:" + x if x.startswith("//") else x)
        if re.match(r"https?://" + re.escape(BL_HOST) + r"/", full) and ".js" in full and nj < 6:
            nj += 1
            try:
                body = sess.get(full).text
                hits = [re.sub(r"\s+", " ", body[max(0, m.start() - 300):m.start() + 700])
                        for m in re.finditer(r"boxscore|BoxScore|\.json|s3|ajax|ScheduleKey", body)]
                save(f"bleague_box_js_{nj}.txt", "URL: " + full + "\n" + "\n\n".join(hits[:40])[:150000])
            except Exception as e:                           # noqa: BLE001
                print("::warning::js が取れなかった", full, e, flush=True)
    classes = [e["data-class"] for e in soup.select("[data-class]")]
    print("data-class:", classes, flush=True)
    for dc in classes[:6] + ["boxscore", "box-score", "playbyplay"]:
        try:
            r = sess.get(f"https://{BL_HOST}/game_detail/?data_format=json&data={dc}&ScheduleKey={key}")
            save(f"bleague_box_data_{dc}.txt", r.text[:200000])
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", dc, e, flush=True)
    try:
        r = sess.get(url + "&data_format=json")
        save("bleague_box_json.txt", r.text[:200000])
    except Exception as e:                                   # noqa: BLE001
        print("::warning::data_format=json を取れなかった:", e, flush=True)
    n = 0
    for c in cands:
        if c.startswith("LINE:") or n >= 8 or c.endswith("/api/v1/club/"):
            continue
        full = urljoin(url, "https:" + c if c.startswith("//") else c)
        if re.match(r"https?://" + re.escape(BL_HOST) + r"/", full) is None or full.endswith((".js", ".css")):
            print("  (取らない)", full, flush=True)
            continue
        n += 1
        try:
            save(f"bleague_box_{n}.txt", "URL: " + full + "\n" + sess.get(full).text[:200000])
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", full, e, flush=True)


def jleague_players(sess) -> None:
    list_url = "https://www.jleague.jp/match/"
    html = sess.get(list_url).text
    save("jleague_list.html", common.strip_page(html))
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        h = urljoin(list_url, a["href"])
        if re.match(r"https?://" + re.escape(JL_HOST) + r"/match/", h) and re.search(r"/match/[^?#]*/201\d", h) is None and h != list_url:
            links.append((h, a.get_text(" ", strip=True)[:40]))
    print("試合ページ候補 %d 件:" % len(links), flush=True)
    for h, t in links[:60]:
        print("  ", h, t, flush=True)
    # 2026年の試合ページらしいもの（/match/<大会>/2026/<日>/<試合>/ の形）を優先
    pick = [h for h, _ in links if "/2026/" in h] or [h for h, _ in links]
    if not pick:
        print("::warning::試合ページへのリンクが見つからなかった", flush=True)
        return
    murl = pick[0]
    print("選んだ試合ページ:", murl, flush=True)
    mhtml = sess.get(murl).text
    save("jleague_match.html", common.strip_page(mhtml))
    msoup = BeautifulSoup(mhtml, "html.parser")
    subs, seen = [], {murl}
    for a in msoup.find_all("a", href=True):
        h = urljoin(murl, a["href"]).split("#")[0]
        txt = a.get_text(" ", strip=True)
        if re.match(r"https?://" + re.escape(JL_HOST) + r"/", h) and "/match/" in h and "/stats/" not in h and (
                any(w in txt for w in JL_LINK_WORDS) or "/live" in h or "member" in h or "player" in h):
            print("  サブページ候補:", h, txt[:30], flush=True)
            if h not in seen:
                seen.add(h)
                subs.append(h)
    for n, h in enumerate(subs[:4], 1):
        try:
            save(f"jleague_match_{n}.html", "<!-- URL: " + h + " -->\n" + common.strip_page(sess.get(h).text))
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", h, e, flush=True)


def players() -> None:
    """出場記録（選手名・先発・出場時間・ポジション）の取得先を探すための見本。"""
    OUT.mkdir(parents=True, exist_ok=True)
    sess = common.PoliteSession(10.0)
    for fn in (bleague_players, jleague_players):
        try:
            fn(sess)
        except Exception as e:                               # noqa: BLE001
            print("::warning::", fn.__name__, "で失敗:", repr(e), flush=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    now = common.now_jst()
    toto = common.PoliteSession(3.0)
    common.follow(toto, TOP)
    _, lst = common.follow(toto, LIST)
    save("toto_list.html", common.strip_page(lst))
    m = ONCLICK.search(lst)
    if m:
        _, game = common.follow(toto, GAME.format(c=m.group(1), h=m.group(2)))
        save("toto_game.html", common.strip_page(game))
    else:
        print("::warning::販売中の試合が無かったので toto_game.html は取れなかった", flush=True)
    url, page = common.follow(toto, RESULTS)
    save("toto_results.html", common.strip_page(page))
    for _ in range(9):
        if "不成立" in page:
            save("toto_results_cancel.html", common.strip_page(page))
            break
        nxt = prev_week(page, url)
        if not nxt:
            break
        url, page = common.follow(toto, nxt)
    else:
        print("::warning::8週さかのぼっても「不成立」の週が無かった", flush=True)
    soccer(toto)
    season = now.year if now.month >= 7 else now.year - 1
    bl = common.PoliteSession(10.0)
    for name, tab, event in (("premier", 1, 2), ("one", 2, 7)):
        r = bl.get(BLEAGUE.format(year=season, event=event, tab=tab))
        save(f"bleague_{name}.json", r.text)
        time.sleep(1)
    save("captured.txt", now.strftime("%Y%m%d") + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["players"], help="players: 出場記録の見本だけ取る（既存の見本は触らない）")
    a = ap.parse_args()
    players() if a.only == "players" else main()
