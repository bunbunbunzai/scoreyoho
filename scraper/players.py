"""出場記録から、試合シミュレーションに出す選手を選ぶ（通信をしない純粋な関数だけ）。

保存の形（data/players/<sport>.json、sport は basket・soccer）：
  {"teams": {チーム名: [{"key": str, "date": "YYYYMMDD", "players": [{"name", "st", "sec", "pos"}]}]}, "seen": [key…]}
チーム名は teams.norm を通したくじの表記。チームごとに日付の新しい順で5試合まで持つ。

取得元（2026-12-13 の見本で確かめた）：
- バスケ：B.LEAGUE の S3 の JSON。試合ごとに latestid（整数）を読み、<ScheduleKey>/<id>.json を読む（2回の GET）。
- サッカー：Jリーグ公式の今週の一覧（1回）と、終了した試合ページ（試合ごとに1回）。先発11人だけで、出場時間・交代は無い。
間隔は10秒以上。通信は make_session() の返す接続だけを通す（テストはこれを差し替える）。
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

import common
import bleague
import teams

KEEP = 5            # チームごとに持つ試合数
MIN_GAMES = 3       # これ未満なら選ばない
BASKET_N = 5
FIELD_N = 10        # サッカーのフィールドの人数（GK を除く）
_POS_ORDER = {"DF": 0, "MF": 1, "FW": 2}
_KANJI_KANA = re.compile(r"[぀-ゟ一-鿿]")


def add_game(store: dict, key: str, date: str, sides: dict[str, list[dict]]) -> None:
    """1試合の出場記録を足す。同じ key は2回入れない。チームごとに新しい5試合だけ残す。"""
    seen = store.setdefault("seen", [])
    if key in seen:
        return
    seen.append(key)
    by_team = store.setdefault("teams", {})
    for team, plist in sides.items():
        games = by_team.setdefault(teams.norm(team), [])
        games.append({"key": key, "date": date, "players": [dict(x) for x in plist]})
        games.sort(key=lambda g: (g["date"], g["key"]), reverse=True)
        del games[KEEP:]


def short_name(name: str) -> str:
    """表示名。漢字かひらがなを含み空白で区切られていれば名字、そうでなく「・」があれば最後の区切り、どちらでもなければそのまま。"""
    n = unicodedata.normalize("NFKC", name or "").strip()
    parts = n.split()
    if _KANJI_KANA.search(n) and len(parts) > 1:
        return parts[0]
    if "・" in n:
        return n.split("・")[-1]
    return n


def _rank(games: list[dict]) -> list[dict]:
    """直近5試合で、先発の回数 → 出場秒数の合計 → 名前の順に並べた選手（pos は一番新しい記録のもの）。"""
    acc: dict[str, dict] = {}
    for g in sorted(games, key=lambda g: g["date"], reverse=True)[:KEEP]:
        for x in g["players"]:
            a = acc.setdefault(x["name"], {"name": x["name"], "starts": 0, "sec": 0, "pos": x.get("pos", "")})
            a["starts"] += 1 if x.get("st") else 0
            a["sec"] += int(x.get("sec") or 0)
    return sorted(acc.values(), key=lambda a: (-a["starts"], -a["sec"], a["name"]))


def lineup(games: list[dict], sport: str) -> list[dict]:
    """試合ページに出す選手 [{"n": フルネーム, "s": 表示名, "pos": pos}]。足りなければ []。"""
    if len(games) < MIN_GAMES:
        return []
    ranked = _rank(games)
    if sport == "soccer":
        gks = [a for a in ranked if a["pos"] == "GK"]
        field = [a for a in ranked if a["pos"] != "GK"][:FIELD_N]
        if not gks or len(field) < FIELD_N:
            return []
        field.sort(key=lambda a: _POS_ORDER.get(a["pos"], 3))   # sort は安定。同じ中では選んだ順
        chosen = [gks[0]] + field
    else:
        chosen = ranked[:BASKET_N]
        if len(chosen) < BASKET_N:
            return []
    shorts = [short_name(a["name"]) for a in chosen]
    out = []
    for a, s in zip(chosen, shorts):
        if shorts.count(s) > 1:
            s = "".join(unicodedata.normalize("NFKC", a["name"]).split())
        out.append({"n": a["name"], "s": s, "pos": a["pos"]})
    return out


def for_game(store: dict, home: str, away: str, sport: str) -> dict | None:
    """両チームとも選べれば {"home": […], "away": […]}。片方でも [] なら None。"""
    by_team = store.get("teams", {})
    h = lineup(by_team.get(teams.norm(home), []), sport)
    a = lineup(by_team.get(teams.norm(away), []), sport)
    if not h or not a:
        return None
    return {"home": h, "away": a}


# ---- 取得と解析 ----
MIN_INTERVAL = 10.0
S3_BASE = "https://b-league.s3.amazonaws.com/web_json/v2_genius_contexts/"
JLEAGUE_LIST = "https://www.jleague.jp/match/"
JLEAGUE_HOST = "https://www.jleague.jp"
# サイトが扱う大会（J1・J2・J3・ルヴァン杯・天皇杯）の試合ページの URL の区分。U-21 や国際ユースは入れない。
JLEAGUE_COMPS = {"j1", "j2", "j3", "leaguecup", "levain", "jleaguecup", "emperorscup", "emperor", "tennohai"}
IGNORED_COMPS = {"u-21", "international_youth"}   # 対象外と分かっている区分。ここにも JLEAGUE_COMPS にも無い区分は警告する
MAX_FAILS = 3       # 取れなかった回数がこれに達した試合は、以後飛ばす
RECENT = 12         # この数の新しい終了試合の失敗は、終了コードを1にする


def make_session():
    """公式サイトに間隔をあけて取りに行く接続。"""
    return common.PoliteSession(MIN_INTERVAL)


def _get(sess, url: str, once: bool = False) -> str | None:
    """本文。200 以外・通信の失敗は None。once なら、失敗してもやり直さない（1回だけ取る）。"""
    try:
        r = sess.get(url, attempts=1) if once else sess.get(url)
    except requests.RequestException:
        return None
    return r.text if getattr(r, "status_code", 200) == 200 else None


def _sec(play_time) -> int:
    m = re.fullmatch(r"\s*(\d+):(\d{1,2})\s*", str(play_time or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else 0


def parse_bleague_box(text: str) -> dict[str, list[dict]]:
    """B.LEAGUE の試合 JSON から、出た選手（PlayTime が DNP でない）。読めなければ両方空。"""
    out: dict[str, list[dict]] = {"home": [], "away": []}
    try:
        data = json.loads(text)
        for side, k in (("home", "HomeBoxscores"), ("away", "AwayBoxscores")):
            names = set()
            for r in data[k]:
                if r.get("Category") != 1 or r.get("PeriodCategory") != 18:
                    continue
                name = (r.get("PlayerNameJ") or "").strip()
                pt = r.get("PlayTime")
                if not name or name in names or not pt or pt == "DNP":
                    continue
                names.add(name)
                out[side].append({"name": name, "st": r.get("StartingFlg") == 1, "sec": _sec(pt), "pos": ""})
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"home": [], "away": []}
    return out


def scan_jleague_list(html: str) -> dict:
    """一覧の読み取り。{"shape_ok": 一覧のページの見出し（h1.p-basic-page-header__title）があるか,
    "games": 終了した対象の大会の試合, "unknown": 終了した試合で、対象でも対象外でもない URL の区分}。"""
    soup = BeautifulSoup(html or "", "html.parser")
    games, unknown = [], set()
    for m in soup.select("div.m-schedule"):
        a = m.select_one("a.m-schedule__link[href]")
        if a is None or "m-schedule--game-over" not in (m.get("class") or []):
            continue
        mm = re.fullmatch(r"/match/([^/]+)/(\d{4})/(\d+)/", a["href"])
        if not mm:
            continue
        comp, year, num = mm.groups()
        if comp not in JLEAGUE_COMPS:
            if comp not in IGNORED_COMPS:
                unknown.add(comp)
            continue
        names = [x.get_text(strip=True) for x in m.select(".m-schedule__team-name[data-media=sp]")]
        if len(names) != 2 or not all(names):
            continue
        try:
            date(int(year), int(num[:2]), int(num[2:4]))
        except ValueError:
            continue
        games.append({"key": f"{comp}/{year}/{num}", "date": year + num[:4], "home": teams.norm(names[0]),
                      "away": teams.norm(names[1]), "url": urljoin(JLEAGUE_HOST, a["href"])})
    return {"shape_ok": soup.select_one("h1.p-basic-page-header__title") is not None, "games": games, "unknown": sorted(unknown)}


def parse_jleague_list(html: str) -> list[dict]:
    """一覧から、終了した対象の大会の試合 {"key","date","home","away","url"}。チーム名は短い表記（teams.norm 済み）。"""
    return scan_jleague_list(html)["games"]


def parse_jleague_match(html: str) -> dict[str, list[dict]]:
    """試合ページの先発（出場時間は 5400 秒とする。交代は見本に無い）。ポジションは「GK 16」の最初の語。"""
    soup = BeautifulSoup(html or "", "html.parser")
    out: dict[str, list[dict]] = {"home": [], "away": []}
    for side in out:
        for d in soup.select(f"div.o-lineup-widget__content__players__{side}-player__details"):
            nm = d.select_one(f"[class$='{side}-player__details__name']")
            ps = d.select_one(f"[class$='{side}-player__details__position']")
            name = re.sub(r"\s+", " ", nm.get_text(" ", strip=True)) if nm else ""
            pos = (ps.get_text(" ", strip=True).split() or [""])[0] if ps else ""
            if name:
                out[side].append({"name": name, "st": True, "sec": 5400, "pos": pos})
    return out


def fetch_bleague_box(sess, key: str) -> str | None:
    """試合の JSON の本文（2回の GET）。latestid が整数で取れなければ None。"""
    lid = _get(sess, f"{S3_BASE}{key}/latestid", once=True)
    if lid is None or not lid.strip().isdigit():
        return None
    return _get(sess, f"{S3_BASE}{key}/{int(lid.strip())}.json")


def _basket_games() -> list[dict]:
    season = bleague.season_of(common.now_jst().date())
    games = []
    for lg in sorted(bleague.LEAGUES):
        for g in (common.load_json(f"bleague/{season}/{lg}.json", default={}) or {}).values():
            if g.get("state") == "FINAL" and g.get("key") and g.get("date"):
                games.append({"key": g["key"], "date": g["date"], "home": g["home"], "away": g["away"]})
    games.sort(key=lambda g: (g["date"], g["key"]), reverse=True)
    return games


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="公式の出場記録を取って data/players に足す")
    ap.add_argument("--sport", choices=["basket", "soccer"], required=True)
    ap.add_argument("--max", type=int, default=12, help="1回に取る試合数（新しい順）")
    a = ap.parse_args(argv)
    rel = f"players/{a.sport}.json"
    store = common.load_json(rel, default={}) or {}
    store.setdefault("teams", {})
    store.setdefault("seen", [])
    fails = store.setdefault("fail", {})
    rc = 0
    sess = make_session()
    if a.sport == "basket":
        games = _basket_games()
        recent = {g["key"] for g in games[:RECENT]}
    else:
        html = _get(sess, JLEAGUE_LIST)
        if html is None:
            print("::warning::Jリーグの一覧を取れなかった", flush=True)
            return 1
        scan = scan_jleague_list(html)
        if not scan["shape_ok"]:
            print("::warning::Jリーグの一覧の形が変わった（見出しが無い）ので読めない", flush=True)
            return 1
        if scan["unknown"]:
            print(f"::warning::知らない大会の区分の終了した試合がある（JLEAGUE_COMPS か IGNORED_COMPS に足す）：{'、'.join(scan['unknown'])}",
                  flush=True)
            rc = 1
        games = sorted(scan["games"], key=lambda g: (g["date"], g["key"]), reverse=True)
        recent = {g["key"] for g in games}
        if not games:
            print("終了した対象の試合は一覧に無い（シーズンの合間）", flush=True)
    unseen = [g for g in games if g["key"] not in store["seen"]]
    skipped = [g for g in unseen if fails.get(g["key"], 0) >= MAX_FAILS]
    if skipped:
        print(f"::warning::{MAX_FAILS}回取れなかったので飛ばしている試合：{len(skipped)} 試合", flush=True)
    todo = [g for g in unseen if fails.get(g["key"], 0) < MAX_FAILS]
    want = max(a.max, 0)
    ok = tried = 0
    for g in todo:
        if ok >= want or tried >= 2 * want:
            break
        tried += 1
        label = f"{g['key']} {g['home']} vs {g['away']}"
        sides = None
        if a.sport == "basket":
            body = fetch_bleague_box(sess, g["key"])
            if body is None:
                print(f"::warning::出場記録の JSON を取れないので飛ばす：{label}", flush=True)
                if g["key"] in recent:
                    rc = 1
                fails[g["key"]] = fails.get(g["key"], 0) + 1
                continue
            sides = parse_bleague_box(body)
        else:
            body = _get(sess, g["url"])
            sides = parse_jleague_match(body) if body is not None else {"home": [], "away": []}
        if not sides["home"] or not sides["away"]:
            print(f"::warning::出場記録を読めない（0人）のでためない：{label}", flush=True)
            rc = 1
            fails[g["key"]] = fails.get(g["key"], 0) + 1
            continue
        add_game(store, g["key"], g["date"], {g["home"]: sides["home"], g["away"]: sides["away"]})
        fails.pop(g["key"], None)
        ok += 1
    if not fails:
        store.pop("fail", None)
    common.save_json(rel, store)
    print(f"{a.sport}：{ok}/{tried} 試合をためた（未取得 {max(len(games) - len(store['seen']), 0)}）", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
