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

import requests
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
            league, section = league_name(words[0], sport), " ".join(words[1:])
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
    full = (lambda el: han(_text(el))) if sport == "soccer" else _text
    return {"kai": kai, "home_full": full(soup.select_one("#hmTeamNm")), "away_full": full(soup.select_one("#awTeamNm")),
            "odds_at": odds_at, "odds": odds, "vote": vote, "labels": labels}


# ---- 取得（CLI） ----

def _session() -> common.PoliteSession:
    sess = common.PoliteSession(MIN_INTERVAL)
    common.follow(sess, TOP)
    return sess


def games_path(ymd: str) -> str:
    return f"winner/games/{ymd}.json"


TARGET_LEAGUES = ("B.PREMIER", "B.ONE")   # バスケで予報するのはBリーグだけ（代表戦なども同じ一覧に並ぶ）
# サッカーはこれと、名前に「ルヴァン」を含む大会（ルヴァンカップは、くじ公式では「リーグカップ戦」と出る。2026-12-08 に今季の記録で確認）
SOCCER_LEAGUES = ("J1リーグ", "J2リーグ", "J3リーグ", "天皇杯", "リーグカップ戦")


# 同じ一覧に並ぶが、予報しないと決めている大会（名前にこの言葉があるもの）。ここにも上の表にも無い名前が出たら、失敗にして知らせる
# （公式の表記が変わったときに、対象の試合が黙って 0 件にならないように）。予報しない大会だと分かったら、ここに足す。
NOT_TARGETS = ("代表", "親善", "オールスター", "ワールドカップ", "アジアカップ")


def league_name(name: str, sport: str) -> str:
    """リーグ名の表記のゆれ（「明治安田J1リーグ」「Ｊ１リーグ」など）を、このサイトの名前にそろえる。知らない形はそのまま。"""
    t = han(name)
    if sport == "soccer":
        m = re.fullmatch(r"(?:明治安田(?:生命)?)?J([123])(?:リーグ)?", t)
        return f"J{m.group(1)}リーグ" if m else name
    m = re.fullmatch(r"B\.?(PREMIER|ONE)(?:リーグ)?", t.upper())
    return f"B.{m.group(1)}" if m else name


def is_known_other(g: dict) -> bool:
    """予報しないと決めている大会の試合か（もう片方の競技のリーグが同じページに並ぶこともあるので、それも知っている名前に数える）。"""
    return any(w in g["league"] for w in NOT_TARGETS) or g["league"] in TARGET_LEAGUES + SOCCER_LEAGUES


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
            unknown = sorted({g["league"] for g in every if not is_target(g) and not is_known_other(g)})
            if unknown:
                print(f"::error::くじの一覧（{what}）に知らないリーグ・大会の名前がある：{'、'.join(unknown)}。"
                      "表記が変わったのなら toto.py の league_name、予報しない大会なら NOT_TARGETS に足す", flush=True)
                rc = 1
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
        except (RuntimeError, ValueError, requests.RequestException) as e:      # 通信の失敗も、その試合だけ飛ばして残りを続ける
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
# 試合のあと、くじの結果が発表されるまでの文（例「島根 vs 琉球 くじ結果発表前 結果発表日：2026年12月11日（金）」）
_BEFORE = re.compile(r"^(?P<home>\S+) vs (?P<away>\S+) くじ結果発表前(?: .*)?$")


def basket_mismatch(r: dict, options: list[dict]) -> str:
    """バスケのくじ結果のスコアと、当たりの番号・選択肢の文が合わなければ、その説明（合えば空）。"""
    if r.get("status") != "当せん" or not options:
        return ""
    try:
        want = bands.option_for(r["home_score"], r["away_score"], options)
        text = bands.normalize(bands.label(want, options, r["home"], r["away"]))
    except ValueError as e:
        return str(e)
    if r["win_no"] != want or bands.normalize(r["label"]) != text:
        return f"スコア {r['home_score']}-{r['away_score']} と、番号 {r['win_no']}・「{r['label']}」が合わない"
    return ""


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
    m = _BEFORE.match(t)
    if m:
        return {"home": m["home"], "away": m["away"], "status": "発表前"}
    raise ValueError(f"くじ結果の形が分からない: {t}")


def parse_results(html: str, options: list[dict] | None = None) -> tuple[list[dict], list[str]]:
    """1週間分のくじ結果。（gid を付けた Result の並び, 読めなかった文の並び）。読めなかった試合は status「不明」で並びにも入れる。
    options（点差の16通り）があれば、スコアと当たりの番号・文が合うかも確かめる。"""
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
            r = None
        bad = basket_mismatch(r, options or []) if r else ""
        if r is None or bad:
            unknown.append(f"{text}（{bad}）" if bad else text)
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


HIST = "soccer/hist.json"      # サッカーの90分のスコア（チームの材料のもと）。くじ結果のページから作る
FIRST_WEEKS = 20               # hist が無いとき（初回）にさかのぼる週の数
_WEEK = re.compile(r"dateFrom=(\d{4})-(\d{2})-(\d{2}).*?dateTo=(\d{4})-(\d{2})-(\d{2})")
_MONTH_DAY = re.compile(r"(\d{1,2})月(\d{1,2})日")
_R = "SPIN067__select__result__list__"


def week_range(html: str) -> tuple[date, date] | None:
    """くじ結果のページが載せている週（前の週・次の週へのリンクの dateFrom・dateTo から読む）。"""
    m = _WEEK.search(html)
    if not m:
        return None
    y1, m1, d1, y2, m2, d2 = map(int, m.groups())
    return date(y1, m1, d1), date(y2, m2, d2)


def date_in_week(text: str, week: tuple[date, date]) -> str:
    """「12月6日 (日)」に、その週に入る年を補って「20261206」。週に入らなければ ValueError。"""
    m = _MONTH_DAY.search(text)
    if not m:
        raise ValueError(f"日付が読めない: {text}")
    for year in {week[0].year, week[1].year}:
        try:
            d = date(year, int(m.group(1)), int(m.group(2)))
        except ValueError:
            continue
        if week[0] <= d <= week[1]:
            return d.strftime("%Y%m%d")
    raise ValueError(f"日付がその週に入らない: {text}")


def _soccer_result(a) -> dict:
    """くじ結果の1試合（サッカー）。形が分からなければ ValueError。"""
    names = [han(_text(x)) for x in a.select(f".{_R}team--name")]
    if len(names) != 2 or not all(names):
        raise ValueError("チーム名が読めない")
    home, away = names
    out = {"home": home, "away": away, "sport": "soccer"}
    note = han(_text(a.select_one(f".{_R}text")))
    if a.select_one(f".{_R}text--failure") is not None and "不成立" in _text(a.select_one(f".{_R}text--failure")):
        return {**out, "status": "不成立", "label": "不成立", "home_score": None, "away_score": None, "win_no": None, "payout_yen": None}
    if "発表前" in note:
        return {**out, "status": "発表前"}
    score = [_text(x) for x in a.select(f".{_R}score--name")]
    num = _text(a.select_one(f".{_R}num"))
    yen = re.search(r"当せん金[:：]([\d,]+)円", _text(a.select_one(f".{_R}result")))
    if len(score) != 2 or not all(s.isdigit() for s in score) or not num.isdigit() or not yen:
        raise ValueError("スコア・番号・当せん金が読めない")
    hs, as_, no = int(score[0]), int(score[1]), int(num)
    if soccer.no_for(hs, as_) != no:
        raise ValueError(f"スコア {hs}-{as_} と番号 {no} が合わない")
    if note and note != soccer.official(no, home, away):
        raise ValueError(f"選択肢の文が、決めてあるものと合わない: {note}")
    return {**out, "status": "当せん", "label": soccer.label(no, home, away), "home_score": hs, "away_score": as_, "win_no": no,
            "payout_yen": int(yen.group(1).replace(",", ""))}


def parse_soccer_results(html: str) -> tuple[list[dict], list[str]]:
    """1週間分のサッカーのくじ結果。（gid・日付・リーグ・節を付けた並び, 読めなかった文の並び）。
    読めなかった試合は status「不明」、まだ発表されていない試合は「発表前」で並びに入れる。"""
    soup = BeautifulSoup(html, "html.parser")
    week = week_range(html)
    out, unknown = [], []
    day, league, section = "", "", ""
    for el in soup.select('p.c-gradationLineTitle__ttl, div.cp-game-list__ttl--cntr, a[href*="LnkSoccerMatchDetail"]'):
        if el.name == "p":
            if week and _MONTH_DAY.search(_text(el)):
                day = date_in_week(_text(el), week)
            continue
        if el.name == "div":
            words = _text(el).split(" ")
            league, section = league_name(words[0], "soccer"), " ".join(words[1:])
            continue
        href = el.get("href", "")
        c = re.search(r"commodityId=([0-9A-Z]+)", href)
        h = re.search(r"holdCntId=(\d+)", href)
        gid = f"{h.group(1)}-{c.group(1)}" if c and h else None
        text = han(_text(el))
        try:
            r = _soccer_result(el)
            if not gid or not day:
                raise ValueError("試合の番号か日付が読めない")
        except ValueError as e:
            unknown.append(f"{text}（{e}）")
            if gid:
                out.append({"gid": gid, "status": "不明", "text": text, "sport": "soccer"})
            continue
        out.append({"gid": gid, "date": day, "league": league, "section": section, **r})
    return out, unknown


def _walk(sess, start: str, weeks: int, parse, what: str):
    """くじ結果のページを今週から前へ weeks 週たどり、(読めたページの数, 結果の並び, 読めなかった文, 読めないページがあったか) を返す。"""
    url, html = common.follow(sess, start)
    res_all, unknown_all, bad, read = [], [], False, 0
    for i in range(weeks):
        if not is_winner_page(html) or "SPIN067__select__week" not in html:
            print(f"::error::くじ結果（{what}）のページが読めない（メンテナンスか、ページの形が変わった）: {url}", flush=True)
            bad = True
            break
        res, unknown = parse(html)
        read += 1
        res_all.extend(res)
        unknown_all.extend(unknown)
        nxt = prev_week_url(html, url) if i + 1 < weeks else None
        if not nxt:
            break
        url, html = common.follow(sess, nxt)
    return read, res_all, unknown_all, bad


_LOTTERY_KEYS = ("gid", "home", "away", "status", "label", "home_score", "away_score", "win_no", "payout_yen", "sport", "text")
_HIST_KEYS = ("date", "league", "section", "home", "away", "home_score", "away_score", "status")


def cmd_results(weeks: int) -> int:
    """今週から前へ weeks 週たどって data/winner/results.json に足す（バスケ、サッカーの順）。
    サッカーは、90分のスコアを data/soccer/hist.json にもためる（初回は FIRST_WEEKS 週）。読めない文があれば最後に失敗で終える。"""
    sess = _session()
    cur = common.load_json("winner/results.json", default={})
    hist = common.load_json(HIST, default={})
    options = common.load_json(bands.PATH, default=[])
    unknown_all, bad, read_any = [], False, False
    for sport, start, parse, what in (("basket", RESULTS, lambda h: parse_results(h, options), "バスケ"), ("soccer", S_RESULTS, parse_soccer_results, "サッカー")):
        n = FIRST_WEEKS if sport == "soccer" and not hist else weeks
        read, res, unknown, failed = _walk(sess, start, n, parse, what)
        bad = bad or failed
        unknown_all.extend(unknown)
        if not read:
            continue
        read_any = True
        for r in res[::-1]:      # 古い週から順に入れる（同じ試合が2回出たら、新しいページの内容を残す）
            if r["status"] == "発表前":
                if cur.get(r["gid"], {}).get("status") == "不明":
                    del cur[r["gid"]]     # 前の取得で読めずに残した同じ試合：まだ発表前だと分かったので消す（発表されたら、そのとき入る）
                continue
            if r["status"] == "不明" and cur.get(r["gid"], {}).get("status") not in (None, "不明"):
                continue   # 前に読めた結果は、読めなくなった文で上書きしない
            cur[r["gid"]] = {k: r[k] for k in _LOTTERY_KEYS if k in r} if sport == "soccer" else r
            if sport == "soccer" and r["status"] in ("当せん", "不成立"):
                hist[r["gid"]] = {k: r[k] for k in _HIST_KEYS}
        if sport == "soccer":
            common.save_json(HIST, dict(sorted(hist.items())))
            print(f"サッカーの試合の記録 {len(hist)} 件（保存済みの合計）", flush=True)
    if not read_any:
        return 1   # 1ページも読めていないので、何も書かない
    common.save_json("winner/results.json", dict(sorted(cur.items())))
    print(f"くじ結果 {len(cur)} 件（保存済みの合計）", flush=True)
    if unknown_all:
        print("::error::くじ結果の形が分からない文があった（推測では採点しない）:", " / ".join(unknown_all), flush=True)
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
