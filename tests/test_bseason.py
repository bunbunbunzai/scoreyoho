"""Bリーグの順位予報（/season/b-premier/・/season/b-one/）と、Bリーグ公式の日程の取り込み（scraper/bschedule.py）。"""
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "site", ROOT / "scraper"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import bschedule  # noqa: E402
import bseason_pages as B  # noqa: E402
from common import JST  # noqa: E402

PREM = [t for ts in B.DIVISIONS["B.PREMIER"].values() for t in ts]


def _league(played: int = 300, left: int = 200, seed: int = 3) -> tuple[list[dict], list[dict]]:
    """B.PREMIER の26チームの作りものの記録と残りの日程。強さは PREM の並びの逆（先頭ほど強い）。"""
    rng = random.Random(seed)
    pairs = [(h, a) for h in PREM for a in PREM if h != a]
    games, fx = [], []
    day = date(2026, 9, 22)
    for i in range(played):
        h, a = rng.choice(pairs)
        m = round((PREM.index(a) - PREM.index(h)) * 0.6 + 2 + rng.gauss(0, 10)) or 1
        hs = 80 + max(m, 0)
        games.append({"key": f"{500000 + i}", "league": "B.PREMIER", "date": (day + timedelta(days=i // 13)).strftime("%Y%m%d"),
                      "tipoff": "19:05", "home": h, "away": a, "home_score": hs, "away_score": hs - m, "state": "FINAL"})
    for i in range(left):
        h, a = rng.choice(pairs)
        fx.append({"date": "20270110", "tipoff": "15:05", "league": "B.PREMIER", "home": h, "away": a, "venue": "",
                   "src": "bleague", "id": f"{600000 + i}"})
    return games, fx


def test_rank_follows_the_official_tiebreak():
    # 3チームが同じ勝率。0 は 1 に2勝、1 は 2 に2勝、2 は 0 に2勝で、当該クラブ間の勝率はみな5割 → 当該クラブ間の得失点差で決まる
    wins, gp = [10, 10, 10, 5], [20, 20, 20, 20]
    hw = [[0, 2, 0, 0], [0, 0, 2, 0], [2, 0, 0, 0], [0, 0, 0, 0]]
    hd = [[0, 10, -3, 0], [-10, 0, 4, 0], [3, -4, 0, 0], [0, 0, 0, 0]]
    pd = [0, 50, -50, 0]
    assert B.rank([0, 1, 2, 3], wins, gp, hw, hd, pd, None) == [0, 2, 1, 3]     # 差 +7, -1, -6
    # 2チームだけが並べば、直接対決の勝率で決まる（全試合の得失点差が逆でも）
    assert B.rank([1, 2], [9, 9, 0, 0], gp, hw, hd, [0, -99, 99, 0], None) == [1, 2]


def test_standings_by_division_and_forfeit_counts():
    games, _ = _league()
    games.append({"key": "x", "league": "B.PREMIER", "date": "20261115", "home": "信州", "away": "茨城", "home_score": 20,
                  "away_score": 0, "state": ""})                    # 没収試合（公式の一覧では状態が空いている）も数える
    t = B.standings("B.PREMIER", games, "20261224")
    assert len(t) == 26 and {r["div"] for r in t} == {"東地区", "西地区"}
    assert sum(r["w"] + r["l"] for r in t) == 2 * len(games)
    east = [r for r in t if r["div"] == "東地区"]
    assert [r["div_rank"] for r in east] == list(range(1, 14))
    assert all(a["pct"] >= b["pct"] for a, b in zip(east, east[1:]))


def test_simulate_counts_add_up_and_are_repeatable():
    games, fx = _league()
    a = B.simulate("B.PREMIER", games, fx, "20261224", sims=400)
    b = B.simulate("B.PREMIER", games, fx, "20261224", sims=400)
    assert a == b and a["left"] == 200
    ts = a["teams"].values()
    assert sum(t["po"] for t in ts) == 8 * 400                       # プレーオフは毎回8チーム
    assert sum(t["div_win"] for t in ts) == 2 * 400 and sum(t["div_top"] for t in ts) == 6 * 400
    assert sum(t["champ"] for t in ts) == 400 and sum(t["final"] for t in ts) == 2 * 400 and sum(t["seed1"] for t in ts) == 400
    assert all(t["div_top"] <= t["po"] and t["champ"] <= t["final"] <= t["po"] for t in ts)
    best = max(a["teams"].values(), key=lambda t: t["champ"])
    assert PREM.index(best["name"]) < 8 or PREM.index(best["name"]) in range(13, 21)   # 強いほう（各地区の先頭）


def test_simulate_skips_played_fixtures_and_needs_schedule():
    games, fx = _league()
    assert B.simulate("B.PREMIER", games, [], "20261224") is None                       # 日程が無ければ出さない
    fx2 = fx + [{**fx[0], "id": games[0]["key"]}]                                        # 結果の入った試合は残りに数えない
    assert len(B.remaining("B.PREMIER", games, fx2, "20261224")) == len(fx)
    assert B.simulate("B.PREMIER", games[:20], fx, "20261224") is None                   # 終わった試合が少ない


def test_bracket_and_series():
    assert B._bracket(8) == [0, 7, 3, 4, 1, 6, 2, 5]
    assert sorted(B._bracket(16)) == list(range(16)) and B._bracket(16)[:4] == [0, 15, 7, 8]
    assert B._series(0, 1, 2, (True, True, True), 1.0, 1.0, random.random) == 0            # 上位のホームで必ず勝つ
    assert B._series(0, 1, 3, (True, True, False, False, True), 1.0, 1.0, lambda: 0.5) == 0   # ホームが必ず勝てば3勝2敗で上位
    assert B._series(0, 1, 2, (True, True, True), 0.0, 1.0, random.random) == 1            # 上位のホームでも必ず負ける


def test_page_and_team_summary():
    games, fx = _league()
    data = {"bgames": {"B.PREMIER": games}, "bschedule": fx, "now": datetime(2026, 12, 23, 9, tzinfo=JST)}
    B.SIMS, old = 300, B.SIMS
    try:
        p = B.league_page("B.PREMIER", data, lambda lg, n: f"/team/{n}/")
        s = B.team_summary(data, "B.PREMIER", "宇都宮")
    finally:
        B.SIMS = old
    assert p["path"] == "/season/b-premier/" and "東地区" in p["body"] and "西地区" in p["body"]
    assert "プレーオフ出場" in p["body"] and "地区3位以内" in p["body"] and 'href="/team/宇都宮/"' in p["body"]
    assert "成績による昇格・降格は無い" in p["body"] and "19歳未満" in p["body"] and "r-19.pdf" in p["body"]
    assert s["div"] == "東地区" and "プレーオフ出場は" in s["text"]
    assert B.league_page("B.PREMIER", {"bgames": {}, "bschedule": [], "now": data["now"]}) is None


def test_page_without_schedule_shows_standings_only():
    games, _ = _league()
    data = {"bgames": {"B.PREMIER": games}, "bschedule": [], "now": datetime(2026, 12, 23, 9, tzinfo=JST)}
    p = B.league_page("B.PREMIER", data)
    assert "日程がそろってから" in p["body"] and "プレーオフ優勝</th>" not in p["body"]
    assert B.leads(data) == {}


TOPIC = ('<div class="champion-box box-container"><span class="title">2026.12.27(日) </span></div>'
         '<li class="list-item" id="506731"><div class="inner"><a class="data-game"><div class="game">'
         '<span class="team home"><span class="team-name">川崎</span></span><span class="point font-blg">'
         '<span class="number home-score "><span></span></span><span class="number away-score"><span></span></span></span>'
         '<span class="team away"><span class="team-name">秋田</span></span></div><div class="info"><div class="info-arena">'
         '<span>神奈川県 | とどろき</span><span>15:05</span></div><div class="info-scorestate"><span>見どころ</span></div></div></a>'
         '</div></li><li class="list-item"><div class="inner"></div></li>')


class _Resp:
    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d


class _Sess:
    def __init__(self, pages):
        self.pages, self.urls = pages, []

    def get(self, url):
        self.urls.append(url)
        return _Resp(self.pages[len(self.urls) - 1] if len(self.urls) <= len(self.pages) else {"topics": []})


def test_bschedule_fetch_follows_pages_and_carries_the_date():
    page2 = TOPIC.split("</div><li", 1)[0].replace("2026.12.27(日)", "2026.12.28(月)")
    second = ('<li class="list-item" id="506733"><div class="inner"><span class="team home"><span class="team-name">茨城</span></span>'
              '<span class="team away"><span class="team-name">群馬</span></span><div class="info-scorestate"><span>見どころ</span></div>'
              '</div></li>')
    sess = _Sess([{"topics": [TOPIC], "index": 20}, {"topics": [second], "index": 40}, {"topics": [], "index": None}])
    rows = bschedule.fetch("premier", 2026, sess)
    assert "fb=1" in sess.urls[0] and "mon=all" in sess.urls[0] and "index=20" in sess.urls[1]
    assert sorted(rows, key=lambda r: r["id"]) == [
        {"date": "20261227", "tipoff": "15:05", "league": "B.PREMIER", "home": "川崎", "away": "秋田", "venue": "とどろき",
         "src": "bleague", "id": "506731"},
        {"date": "20261227", "tipoff": "", "league": "B.PREMIER", "home": "茨城", "away": "群馬", "venue": "",     # 前のページの日付を引き継ぐ
         "src": "bleague", "id": "506733"}]
    assert page2  # 見出しだけの断片も読める形（日付の引き継ぎは上で確かめた）


def test_bschedule_skips_canceled_and_events():
    canceled = TOPIC.replace('<div class="info-scorestate"><span>見どころ</span></div>', '<span class="btn disabled">試合中止</span>')
    allstar = TOPIC.replace('id="506731"', 'id="508096"').replace("川崎", "B.BLACK").replace("秋田", "未定")
    assert bschedule.canceled_keys([canceled]) == {"506731"}
    sess = _Sess([{"topics": [canceled, allstar.replace("2026.12.27", "2026.12.28")], "index": None}])
    assert bschedule.fetch("premier", 2026, sess, {"川崎", "秋田"}) == []


def test_bschedule_check_and_merge():
    played = [{"key": "1", "home": "A", "away": "B"}]
    rows = [{"id": "1", "home": "A", "away": "B"}, {"id": "2", "home": "A", "away": "C"}]
    assert bschedule.check(rows, played)[:1] == ["A 2試合"]                      # 結果の入った試合は二重に数えない
    old = [{"league": "B.ONE", "date": "20270101", "home": "x"}, {"league": "B.PREMIER", "date": "20270101", "home": "y"}]
    new = bschedule.merge(old, {"B.PREMIER": [{"league": "B.PREMIER", "date": "20270102", "home": "z"}]})
    assert [r["home"] for r in new] == ["x", "z"]                                # 取れなかったリーグは前の分を残す


def test_strength_wobble_makes_the_forecast_less_certain():
    # 強さを揺らすと、プレーオフ出場の確率が 0% や 100% から離れる（言い切りすぎを抑える）。数はどちらも合う。
    games, fx = _league()
    flat = B.simulate("B.PREMIER", games, fx, "20261224", sims=600, sd=0.0)
    wob = B.simulate("B.PREMIER", games, fx, "20261224", sims=600, sd=8.0)
    dflt = B.simulate("B.PREMIER", games, fx, "20261224", sims=600)
    assert flat["sd"] == 0.0 and dflt["sd"] == B.STRENGTH_SD > 0
    sharp = lambda s: sum((t["po"] / 600 - 0.5) ** 2 for t in s["teams"].values())   # noqa: E731
    assert sharp(wob) < sharp(dflt) < sharp(flat)
    for s in (wob, dflt):
        assert sum(t["po"] for t in s["teams"].values()) == 8 * 600 and sum(t["champ"] for t in s["teams"].values()) == 600
    assert max(t["champ"] for t in wob["teams"].values()) < max(t["champ"] for t in flat["teams"].values())
