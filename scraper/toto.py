"""くじの公式サイト（store.toto-dream.com）から、WINNER（バスケ・サッカー）の対象試合・試合ページ・くじ結果を取る。

ページは「入口で接続を作る → リンクを開く → 自動送信フォーム（CC07Form）→ 本当のページ」の順でしか見られない。
取り方は common.follow。間隔は3秒以上。robots.txt で禁止の /knowledge/ は取らない。
オッズと投票率は分析用に保存するだけで、サイトには載せない。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

import bands
import common
import soccer
from common import JST

BASE = "https://store.toto-dream.com/dcs/subos/screen"
TOP = BASE + "/pi31/spin049/PGSPIN04901InitWinnerTop.form"
LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleBasket.form"
GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId={c}&holdCntId={h}"
RESULTS = BASE + "/pi40/spin058/PGSPIN05801LnkBasketballMatch.form"
# サッカー（アドレスの綴りは公式のまま：Succer）
S_LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleSuccer.form"
S_GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameSuccer.form?commodityId={c}&holdCntId={h}"
S_RESULTS = BASE + "/pi31/spin049/PGSPIN04901LnkCheckKujiResultSoccer.form"
MIN_INTERVAL = 3.0

_ONCLICK = re.compile(r"'([0-9A-Z]+)'\s*,\s*'(\d+)'\s*\)")
_EMBLEM = re.compile(r"/(\d+)_emb")
_MMDD = re.compile(r"(\d{1,2})/(\d{1,2})")
_HHMM = re.compile(r"(\d{1,2}):(\d{2})")


def han(s: str) -> str:
    """全角の英数字を半角にする（「Ｇ大阪」→「G大阪」）。サッカーのチーム名と選択肢の文に使う。"""
    return unicodedata.normalize("NFKC", s)


def sport_of(g: dict) -> str:
    """その試合の競技（"basket" か "soccer"）。sport の欄が無い試合はバスケ。"""
    return g.get("sport") or "basket"


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el is not None else ""


def parse_onclick(s: str) -> tuple[str, str]:
    """一覧の onclick から（開催回 holdCntId, 試合 commodityId）。"""
    m = _ONCLICK.search(s)
    if not m:
        raise ValueError(f"onclick が読めない: {s}")
    return m.group(2), m.group(1)


def infer_date(mmdd: str, today: date) -> str:
    """「12/04」に年を補って「20261204」。月の差が6を超えたら前後の年にする。"""
    m = _MMDD.search(mmdd)
    if not m:
        raise ValueError(f"日付が読めない: {mmdd}")
    mon, day = int(m.group(1)), int(m.group(2))
    year = today.year
    if mon - today.month > 6:
        year -= 1
    elif today.month - mon > 6:
        year += 1
    return f"{year}{mon:02d}{day:02d}"


def _iso(ymd: str, hhmm: str) -> str:
    h, mi = _HHMM.search(hhmm).groups()
    return datetime(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:]), int(h), int(mi), tzinfo=JST).isoformat()


def _team_name(p) -> str:
    """「横浜BC<br/><span>（ホーム）</span>」から「横浜BC」。"""
    for s in p.strings:
        if s.strip():
            return s.strip()
    return ""


def _tid(img) -> str:
    m = _EMBLEM.search(img.get("src", "")) if img is not None else None
    return m.group(1) if m else ""


def parse_list(html: str, today: date, sport: str = "basket") -> list[dict]:
    """販売中の一覧から Game の並び（日付の見出し → リーグの見出し → 試合のかたまりの順に読む）。
    サッカーの一覧には販売前の試合も並ぶが、読むのは販売中のかたまり（試合の番号がある）だけ。"""
    soccer_ = sport == "soccer"
    name = (lambda el: han(_team_name(el))) if soccer_ else _team_name
    soup = BeautifulSoup(html, "html.parser")
    league, section = "", ""
    games = []
    for el in soup.select('div.cp-game-list__ttl--cntr, a[onclick*="fwdVictoryForecast"]'):
        if el.name == "div":
            words = _text(el).split(" ")
            league, section = words[0], " ".join(words[1:])
            continue
        hold, commodity = parse_onclick(el.get("onclick", ""))
        ymd = infer_date(_text(el.select_one(".ext-c-game-panel__detail__info__date, .c-game-panel__detail__info__date")), today)
        tipoff = _text(el.select_one("#gameDt"))
        dl = _text(el.select_one("#internetSalesTime span"))
        dl_ymd = infer_date(dl, today)
        games.append({
            "gid": f"{hold}-{commodity}", "hold": hold, "commodity": commodity,
            "league": league, "section": section, "date": ymd, "tipoff": tipoff,
            "venue": _text(el.select_one("#stadium")),
            "home": name(el.select_one("#abbHmTeamNm")), "away": name(el.select_one("#abbAwTeamNm")),
            "home_tid": _tid(el.select_one("#hmTeamEmblemImg img")), "away_tid": _tid(el.select_one("#awTeamEmblemImg img")),
            "deadline": _iso(dl_ymd, dl.split(" ")[-1]),
            **({"sport": "soccer"} if soccer_ else {}),
        })
    return games


def _num(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def parse_game(html: str, sport: str = "basket") -> dict:
    """試合ページから 開催回・正式名・オッズの時刻・選択肢の文とオッズ・投票率。
    バスケは16通り（ページの並びの順）。サッカーは18通りを公式の番号の順に並べ、投票率は［ホーム, 引き分け, アウェイ］。"""
    soup = BeautifulSoup(html, "html.parser")
    t = _text(soup.select_one("#oddsUpdateTime"))
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日.*?(\d{1,2})時(\d{2})分", t)
    odds_at = datetime(*map(int, m.groups()), tzinfo=JST).isoformat() if m else ""
    labels, odds, nums = [], [], []
    for panel in soup.select("div.cp-unit-panel"):
        name = panel.select_one("#votePtnNm")
        if name is None:
            continue
        labels.append(_text(name))
        odds.append(_num(_text(panel.select_one("#refundRate"))))
        nums.append(_text(panel.select_one("#serialNumImg")))
    if sport == "soccer":
        if sorted(nums, key=lambda s: int(s) if s.isdigit() else 0) != [str(i) for i in range(1, 19)]:
            raise ValueError(f"選択肢の番号が1〜18でそろわない: {nums}")
        order = sorted(range(18), key=lambda i: int(nums[i]))
        labels, odds = [han(labels[i]) for i in order], [odds[i] for i in order]
    else:
        labels, odds = labels[:16], odds[:16]
    kai = 0
    for li in soup.select("li.cp-lot-info__basic__list__itm"):
        if _text(li.select_one(".cp-lot-info__basic__list__ttl")) == "開催回":
            km = re.search(r"\d+", _text(li.select_one(".cp-lot-info__basic__list__txt")))
            kai = int(km.group(0)) if km else 0
    vote = []
    for sel in (("#hmVoteRate", "#drawVoteRate", "#awVoteRate") if sport == "soccer" else ("#hmWinNm", "#awVoteRate")):
        vm = re.search(r"\d+", _text(soup.select_one(sel)))
        vote.append(int(vm.group(0)) if vm else 0)
    return {"kai": kai, "home_full": _text(soup.select_one("#hmTeamNm")), "away_full": _text(soup.select_one("#awTeamNm")),
            "odds_at": odds_at, "odds": odds, "vote": vote, "labels": labels}


# ---- 取得（CLI） ----

def _session() -> common.PoliteSession:
    sess = common.PoliteSession(MIN_INTERVAL)
    common.follow(sess, TOP)
    return sess


def games_path(ymd: str) -> str:
    return f"winner/games/{ymd}.json"


TARGET_LEAGUES = ("B.PREMIER", "B.ONE")   # バスケで予報するのはBリーグだけ（代表戦なども同じ一覧に並ぶ）
SOCCER_LEAGUES = ("J1リーグ", "J2リーグ", "J3リーグ", "天皇杯")   # サッカーはこれと、名前に「ルヴァン」を含む大会


def is_target(g: dict) -> bool:
    """予報する試合か（リーグ・大会で決める）。"""
    if sport_of(g) == "soccer":
        return g["league"] in SOCCER_LEAGUES or "ルヴァン" in g["league"]
    return g["league"] in TARGET_LEAGUES


def is_winner_page(html: str) -> bool:
    """くじ（WINNER）の公式のページか。メンテナンスや途中の案内のページは違う（0件の成功と見分けるため）。"""
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    return bool(m and "WINNER" in m.group(1))


def cmd_list() -> int:
    """バスケとサッカーの販売中の試合を読んで、日付ごとのファイルに足す。片方のページが読めなくても、もう片方は保存する（失敗で終える）。"""
    sess = _session()
    today = common.now_jst().date()
    games, rc = [], 0
    for sport, url, what in (("basket", LIST, "バスケ"), ("soccer", S_LIST, "サッカー")):
        _, html = common.follow(sess, url)
        if not is_winner_page(html):
            print(f"::error::くじの一覧（{what}）のページが読めない（メンテナンスか、ページの形が変わった）", flush=True)
            rc = 1
            continue
        every = parse_list(html, today, sport)
        if not every and "fwdVictoryForecast" in html:
            print(f"::error::くじの一覧（{what}）に試合のかたまりがあるのに読めない（ページの形が変わった）", flush=True)
            rc = 1
            continue
        keep = [g for g in every if is_target(g)]
        if len(keep) < len(every):
            others = sorted({g["league"] for g in every if not is_target(g)})
            print(f"{what}：対象でない試合 {len(every) - len(keep)} 件は扱わない（{'、'.join(others)}）", flush=True)
        games += keep
    by_date: dict[str, list[dict]] = {}
    for g in games:
        by_date.setdefault(g["date"], []).append(g)
    for ymd, gs in sorted(by_date.items()):
        cur = common.load_json(games_path(ymd), default={})
        for g in gs:
            cur[g["gid"]] = {**cur.get(g["gid"], {}), **g}
        common.save_json(games_path(ymd), dict(sorted(cur.items())))
    n_soccer = sum(1 for g in games if sport_of(g) == "soccer")
    print(f"対象試合 {len(games)} 件（{len(by_date)} 日分。うちサッカー {n_soccer} 件）", flush=True)
    _warn_unknown_teams([g for g in games if sport_of(g) == "basket"])
    return rc


def _warn_unknown_teams(games: list[dict]) -> None:
    """Bリーグ公式の結果に一度も出てこないチーム名を警告する（Task 6 でつなぐ）。"""
    try:
        import teams
    except ImportError:
        return
    bgames = []
    for p in (common.data_dir() / "bleague").glob("*/*.json"):
        bgames.extend(json.loads(p.read_text(encoding="utf-8")).values())
    if not bgames:
        return
    names = teams.unknown_teams(games, bgames)
    if names:
        print("::warning::Bリーグ公式の結果と対応の取れないチーム名:", "、".join(names), flush=True)


def cmd_odds(ymd: str) -> int:
    games = common.load_json(games_path(ymd), default={})
    now = common.now_jst()
    todo = [g for g in games.values() if datetime.fromisoformat(g["deadline"]) > now]
    if not todo:
        print(f"{ymd}：締切前の試合が無い", flush=True)
        return 0
    sess = _session()
    fails = 0
    for g in sorted(todo, key=lambda x: (x["tipoff"], x["gid"])):
        try:
            sp = sport_of(g)
            _, html = common.follow(sess, (S_GAME if sp == "soccer" else GAME).format(c=g["commodity"], h=g["hold"]))
            p = parse_game(html, sp)
            if sp == "soccer":
                if p["labels"] != [soccer.official(no, g["home"], g["away"]) for no in range(1, 19)]:
                    raise ValueError("選択肢の文が、決めてある18通りと合わない（公式の説明を確かめる）")
            else:
                if len(p["labels"]) != 16:
                    raise ValueError("選択肢が16個そろわない")
                bands.save_options(bands.options_from_labels(p["labels"]))
            g.update({"kai": p["kai"], "home_full": p["home_full"], "away_full": p["away_full"]})
            line = {"at": p["odds_at"] or now.isoformat(timespec="minutes"), "odds": p["odds"], "vote": p["vote"]}
            path = common.data_dir() / f"winner/odds/{ymd}/{g['gid']}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
        except (RuntimeError, ValueError) as e:
            if isinstance(e, RuntimeError) and "区分" in str(e):
                raise
            fails += 1
            print(f"::warning::{g['gid']} の試合ページが読めない: {e}", flush=True)
    common.save_json(games_path(ymd), dict(sorted(games.items())))
    print(f"{ymd}：オッズ {len(todo) - fails}/{len(todo)} 件", flush=True)
    return 1 if fails else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="くじの公式サイトから取る")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    o = sub.add_parser("odds")
    o.add_argument("--date", required=True)
    r = sub.add_parser("results")
    r.add_argument("--weeks", type=int, default=2)
    a = ap.parse_args(argv)
    if a.cmd == "list":
        return cmd_list()
    if a.cmd == "odds":
        return cmd_odds(a.date)
    return cmd_results(a.weeks)


_RESULT = re.compile(r"^(?P<home>\S+) vs (?P<away>\S+) (?P<label>\S+勝利\S+点差\S*) (?P<hs>\d+) - (?P<as>\d+) "
                     r"(?P<no>\d+) 当せん金[:：](?P<yen>[\d,]+)円$")
_CANCEL = re.compile(r"^(?P<home>\S+) vs (?P<away>\S+) 不成立(?: \S+)?$")


def parse_result_text(text: str) -> dict:
    """くじ結果の1試合の文を読む。label はページの表示のまま。知らない形は ValueError（特払の形は見本が出てから足す）。"""
    t = re.sub(r"\s+", " ", text).strip()
    m = _RESULT.match(t)
    if m:
        return {"home": m["home"], "away": m["away"], "status": "当せん", "label": m["label"],
                "home_score": int(m["hs"]), "away_score": int(m["as"]), "win_no": int(m["no"]),
                "payout_yen": int(m["yen"].replace(",", ""))}
    m = _CANCEL.match(t)
    if m:
        return {"home": m["home"], "away": m["away"], "status": "不成立", "label": "不成立",
                "home_score": None, "away_score": None, "win_no": None, "payout_yen": None}
    raise ValueError(f"くじ結果の形が分からない: {t}")


def parse_results(html: str) -> tuple[list[dict], list[str]]:
    """1週間分のくじ結果。（gid を付けた Result の並び, 読めなかった文の並び）。読めなかった試合は status「不明」で並びにも入れる。"""
    soup = BeautifulSoup(html, "html.parser")
    out, unknown = [], []
    for a in soup.select('a[href*="LnkBasketballMatchDetail"]'):
        href = a.get("href", "")
        c = re.search(r"commodityId=([0-9A-Z]+)", href)
        h = re.search(r"holdCntId=(\d+)", href)
        text = _text(a)
        gid = f"{h.group(1)}-{c.group(1)}" if c and h else None
        try:
            r = parse_result_text(text)
        except ValueError:
            unknown.append(text)
            if gid:   # 「不明」として残す：その試合を、あとで推定の払戻で採点しないため
                out.append({"gid": gid, "status": "不明", "text": text})
            continue
        if gid:
            out.append({"gid": gid, **r})
        else:
            unknown.append(text)   # 試合の番号が読めないリンクも、黙って捨てない
    return out, unknown


def prev_week_url(html: str, base_url: str) -> str | None:
    """前の週の一覧へのリンク。"""
    from urllib.parse import urljoin
    a = BeautifulSoup(html, "html.parser").select_one("a.SPIN067__select__week__btn--prev")
    return urljoin(base_url, a["href"]) if a is not None and a.get("href") else None


def cmd_results(weeks: int) -> int:
    """今週から前へ weeks 週たどって data/winner/results.json に足す。読めない文があれば最後に失敗で終える。"""
    sess = _session()
    url, html = common.follow(sess, RESULTS)
    cur = common.load_json("winner/results.json", default={})
    unknown_all, bad, read = [], False, 0
    for i in range(weeks):
        if not is_winner_page(html) or "SPIN067__select__week" not in html:
            print(f"::error::くじ結果のページが読めない（メンテナンスか、ページの形が変わった）: {url}", flush=True)
            bad = True
            break
        res, unknown = parse_results(html)
        read += 1
        for r in res:
            if r["status"] == "不明" and cur.get(r["gid"], {}).get("status") not in (None, "不明"):
                continue   # 前に読めた結果は、読めなくなった文で上書きしない
            cur[r["gid"]] = r
        unknown_all.extend(unknown)
        nxt = prev_week_url(html, url) if i + 1 < weeks else None
        if not nxt:
            break
        url, html = common.follow(sess, nxt)
    if not read:
        return 1   # 1ページも読めていないので、何も書かない
    common.save_json("winner/results.json", dict(sorted(cur.items())))
    print(f"くじ結果 {len(cur)} 件（保存済みの合計）", flush=True)
    if unknown_all:
        print("::error::くじ結果の形が分からない文があった（推測では採点しない）:", " / ".join(unknown_all), flush=True)
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
