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


MAX_REQUESTS = 29          # 1 回の実行で出すリクエストの上限（やり直しも数える）
SRC_WORDS = ("boxscore", "BoxScore", "ajax", "fetch(", "getJSON", "XMLHttpRequest", "ScheduleKey", "game_id", ".json")
SRC_URL_RE = re.compile(r"""https?://[^\s"'`<>)\\]+|["'`]/[A-Za-z0-9_\-./?=&%{}$]{3,}["'`]""")


class CappedSession(common.PoliteSession):
    """PoliteSession に、リクエスト数（やり直しも1回と数える）の上限を付けたもの。"""

    def __init__(self, min_interval: float, cap: int = MAX_REQUESTS):
        super().__init__(min_interval)
        self.cap, self.count = cap, 0

    def _wait(self) -> None:
        if self.count >= self.cap:
            raise RuntimeError(f"リクエストが上限（{self.cap}）に達した")
        self.count += 1
        super()._wait()


def extract_source(js: str) -> str:
    """第三者の JS をそのまま保存せず、URL らしい文字列と、取得まわりの語の前後だけを取り出す。"""
    out = ["# URL・パスらしい文字列"]
    seen: set[str] = set()
    for m in SRC_URL_RE.finditer(js):
        if m.group(0) not in seen:
            seen.add(m.group(0))
            out.append(m.group(0))
    out.append("\n# 取得まわりの語の前後300字")
    for w in SRC_WORDS:
        for m in re.finditer(re.escape(w), js):
            out.append(f"[{w}] " + re.sub(r"\s+", " ", js[max(0, m.start() - 300):m.start() + 300]))
    return "\n".join(out)


def box_candidates(html: str) -> list[str]:
    """script タグの中から、ボックススコアの取得先らしい URL・行を集める。"""
    soup = BeautifulSoup(html, "html.parser")
    found: list[str] = []
    for t in soup.find_all("script"):
        if t.get("src"):
            found.append(t["src"])
        for m in URL_RE.finditer(t.get_text() or ""):
            found.append(m.group(0))
        for line in (t.get_text() or "").splitlines():
            if any(w in line for w in ("ScheduleKey", "boxscore", "box_score")):
                found.append("LINE: " + line.strip()[:300])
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
    srcs = [t["src"] for t in soup.find_all("script", src=True)]
    print("script src 一覧:", *srcs, sep="\n  ", flush=True)
    ctx = []
    for t in soup.find_all("script"):                        # 表の見出しなど（boxscore の語の前後）
        body = t.get_text() or ""
        for m in re.finditer(r"_boxscore_header = ", body):
            ctx.append(re.sub(r"\s+", " ", body[m.start():m.start() + 1500]))
    save("bleague_box_script.txt", "SRC\n" + "\n".join(srcs) + "\n\n" + "\n\n".join(ctx[:2]))
    gj = [x for x in srcs if "genius_game" in x]
    if gj:                                                    # 表を描く JS（保存せず、取得先の手がかりだけ残す）
        save("bleague_box_source.txt", "URL: " + gj[0] + "\n" + extract_source(sess.get(gj[0]).text))
    box_json(sess, key, html)


S3_BASE = "{scheme}://b-league.s3.amazonaws.com/web_json/{ver}/{key}/{name}"


def find_max_id(html: str, key: str) -> str | None:
    """ページに埋め込まれた _contexts_s3id（試合キー→最新の番号）から maxId を探す。"""
    for m in re.finditer(r"_contexts_s3id\b", html):
        w = re.search(r"[\"']?" + re.escape(key) + r"[\"']?\s*:\s*[\"']?(\d+)", html[m.start():m.start() + 3000])
        if w:
            return w.group(1)
    return None


def reduce_box(data: dict) -> dict:
    """保存用に絞る：トップのキー一覧、Home/AwayBoxscores、チームなどを示す小さな項目だけ。"""
    out = {"_top_keys": list(data)}
    for k, v in data.items():
        if k in ("HomeBoxscores", "AwayBoxscores") or len(json.dumps(v, ensure_ascii=False)) < 1500:
            out[k] = v
    return out


def box_json(sess, key: str, html: str) -> None:
    max_id = find_max_id(html, key)
    print("maxId（ページの _contexts_s3id から）:", max_id, flush=True)
    for ver in ("v2_genius_contexts", "v1_contexts"):
        for scheme in ("https", "http"):
            try:
                if not max_id:
                    r = sess.get(S3_BASE.format(scheme=scheme, ver=ver, key=key, name="latestid"))
                    max_id = r.text.strip()
                    print("latestid:", max_id, flush=True)
                url = S3_BASE.format(scheme=scheme, ver=ver, key=key, name=f"{max_id}.json")
                r = sess.get(url)
                data = r.json()
                save("bleague_box_data.json", json.dumps(reduce_box(data), ensure_ascii=False, indent=1)[:300000])
                print("取れた:", url, flush=True)
                return
            except Exception as e:                           # noqa: BLE001
                resp = getattr(e, "response", None)
                print("::warning::", ver, scheme, "失敗:", repr(e), getattr(resp, "status_code", ""), flush=True)
                if resp is not None and resp.status_code in (403, 404):
                    break                                    # 同じ版は http に変えても同じなので次の版へ
        if ver == "v2_genius_contexts" and max_id is None:
            return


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
    for n, h in enumerate(subs[:2], 1):
        try:
            save(f"jleague_match_{n}.html", "<!-- URL: " + h + " -->\n" + common.strip_page(sess.get(h).text))
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", h, e, flush=True)


JL_SUB_LISTS = (("j2", "https://www.jleague.jp/j2/match/"), ("j3", "https://www.jleague.jp/j3/match/"))


def jleague_j23(sess) -> None:
    """J2・J3 の一覧（/j2/match/・/j3/match/）と、それぞれの終了した試合ページを1つずつ保存する（4回の GET まで）。"""
    for comp, list_url in JL_SUB_LISTS:
        try:
            r = sess.get(list_url, attempts=1)
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", list_url, repr(e), flush=True)
            continue
        print(list_url, "→", r.status_code, flush=True)
        if r.status_code != 200:
            continue
        html = r.text
        save(f"jleague_{comp}_list.html", common.strip_page(html))
        soup = BeautifulSoup(html, "html.parser")
        hrefs = sorted({a["href"] for a in soup.select("a[href]") if re.search(r"/match/[^/]+/\d{4}/\d+/$", a["href"])})
        print(f"{comp} の試合ページへのリンク {len(hrefs)} 件（区分：{sorted({h.split('/match/')[1].split('/')[0] for h in hrefs})}）", flush=True)
        over = [m.select_one("a.m-schedule__link[href]") for m in soup.select("div.m-schedule.m-schedule--game-over")]
        over = [a["href"] for a in over if a is not None]
        print(f"{comp} の終了した試合 {len(over)} 件", flush=True)
        if not over:
            continue
        murl = urljoin(list_url, over[0])
        try:
            save(f"jleague_{comp}_match.html", "<!-- URL: " + murl + " -->\n" + common.strip_page(sess.get(murl, attempts=1).text))
        except Exception as e:                               # noqa: BLE001
            print("::warning::取れなかった", murl, repr(e), flush=True)


def players() -> None:
    """出場記録（選手名・先発・出場時間・ポジション）の取得先を探すための見本。"""
    OUT.mkdir(parents=True, exist_ok=True)
    sess = CappedSession(10.0)
    for fn in (bleague_players, jleague_players, jleague_j23):
        try:
            fn(sess)
        except Exception as e:                               # noqa: BLE001
            print("::warning::", fn.__name__, "で失敗:", repr(e), flush=True)


def jleague_only() -> None:
    """J2・J3 の見本だけ取る（Bリーグ・J1 の見本は触らない）。"""
    OUT.mkdir(parents=True, exist_ok=True)
    jleague_j23(CappedSession(10.0))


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
    ap.add_argument("--only", choices=["players", "jleague"],
                    help="players: 出場記録の見本だけ取る（既存の見本は触らない）。jleague: J2・J3 の一覧と試合ページの見本だけ取る")
    a = ap.parse_args()
    {"players": players, "jleague": jleague_only}.get(a.only, main)()
