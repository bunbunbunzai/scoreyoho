"""2026-12-21 に足した、試合の少ない時期にも読まれるページ：順位予想・シーズンの振り返り・データの読みもの・くじのある時期と用語集・
夢の対戦・先出し予報と、終わった試合の答え合わせのひとこと、チームのページのシーズンの見通し。"""
import json
import random
import re
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "site", ROOT / "scraper"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import season_pages  # noqa: E402
import sitekit  # noqa: E402
from test_site import FIX, _build_site  # noqa: E402

TEAMS = ["東京", "広島", "柏", "町田", "神戸", "川崎", "鹿島", "福岡"]


def _hist(league: str = "J1リーグ", played: int = 40, seed: int = 1, suffix: str = "") -> dict:
    """8チームの総当たり（56試合）のうち played 試合に結果がある、作りものの記録。強さは名前の順。"""
    rng = random.Random(seed)
    names = [t + suffix for t in TEAMS]
    pairs = [(h, a) for h in names for a in names if h != a]
    rng.shuffle(pairs)
    out = {}
    day = date(2026, 8, 7)
    for i, (h, a) in enumerate(pairs[:played]):
        sh, sa = names.index(h), names.index(a)
        hs = (sa - sh + 8) // 4 + rng.randint(0, 1)
        as_ = (sh - sa + 7) // 4 + rng.randint(0, 1)
        d = (day + timedelta(days=i * 2)).strftime("%Y%m%d")
        out[f"9{i:03d}-{league[:2]}"] = {"date": d, "league": league, "section": f"第{i // 4 + 1}節", "home": h, "away": a,
                                         "home_score": hs, "away_score": as_, "status": "当せん"}
    return out


def test_standings_and_remaining():
    h = _hist()
    t = season_pages.standings(h, "J1リーグ", "20261201")
    assert [r["rank"] for r in t] == list(range(1, 9))
    assert sum(r["p"] for r in t) == 80 and all(r["pts"] == r["w"] * 3 + r["d"] for r in t)
    assert t == sorted(t, key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["name"]))
    left = season_pages.remaining(h, "J1リーグ", "20261201")
    assert len(left) == 16 and not ({(g["home"], g["away"]) for g in h.values()} & set(left))


def test_simulate_counts_add_up_and_are_repeatable():
    h = _hist()
    a = season_pages.simulate(h, "J1リーグ", "20261201", sims=500)
    b = season_pages.simulate(h, "J1リーグ", "20261201", sims=500)
    assert a == b                                     # 同じ日のデータなら同じ数字
    assert all(sum(t["pos"]) == 500 for t in a["teams"].values())
    for k in range(a["n"]):                            # どの順位も、毎回ちょうど1チーム
        assert sum(t["pos"][k] for t in a["teams"].values()) == 500
    top = season_pages.ranked(a)[0][0]
    assert top in [r["name"] for r in season_pages.standings(h, "J1リーグ", "20261201")[:2]]


def test_simulate_needs_enough_games():
    assert season_pages.simulate(_hist(played=10), "J1リーグ", "20261201") is None


def test_review_line_basket_and_soccer():
    opts = json.loads((FIX / "data" / "winner" / "basket_options.json").read_text(encoding="utf-8"))
    pred = {"mu": 6.0, "sigma": 12.0, "probs": [10, 12, 9, 8, 6, 4, 2, 1, 9, 8, 7, 6, 5, 6, 4, 3], "marks": {"◎": 2, "〇": 1, "▲": 3}}
    row = {"status": "当せん", "win_no": 2, "home_score": 85, "away_score": 80, "label": "A勝利4～6点差"}
    t = sitekit.review_line({"home": "A", "away": "B"}, pred, row, opts)
    assert "Aが6点ほど上回る見込み" in t and "16通りのうちいちばん起きやすい" in t and "85-80" in t
    assert sitekit.review_line({"home": "A", "away": "B"}, pred, {**row, "status": "不成立"}, opts) == ""
    sp = {"sport": "soccer", "lh": 1.6, "la": 1.1, "probs": [9, 8, 9, 4, 4, 3, 5, 6, 3, 5, 1, 2, 1, 2, 7, 11, 5, 1]}
    sr = {"status": "当せん", "win_no": 16, "home_score": 1, "away_score": 1, "sport": "soccer", "home": "A", "away": "B"}
    t = sitekit.review_line({"home": "A", "away": "B", "sport": "soccer"}, sp, sr, [])
    assert "得点の見込みがA 1.6・B 1.1" in t and "18通りのうちいちばん起きやすい" in t and "引き分け" in t


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("root")
    shutil.copytree(FIX, root, dirs_exist_ok=True)
    (root / "data" / "soccer").mkdir(parents=True, exist_ok=True)
    hist = {**_hist("J1リーグ", 40, 1), **_hist("J2リーグ", 44, 2, "U")}
    (root / "data" / "soccer" / "hist.json").write_text(json.dumps(hist, ensure_ascii=False), encoding="utf-8")
    (root / "data" / "fixtures").mkdir(parents=True, exist_ok=True)
    fx = [{"date": "20261201", "tipoff": "14:00", "league": "J1リーグ", "section": "第14節", "home": "神戸", "away": "川崎"},
          {"date": "20261212", "tipoff": "14:00", "league": "J1リーグ", "section": "第15節", "home": "東京", "away": "福岡", "venue": "国立"},
          {"date": "20270301", "tipoff": "14:00", "league": "J1リーグ", "section": "第30節", "home": "柏", "away": "鹿島"}]
    (root / "data" / "fixtures" / "j1.json").write_text(json.dumps(fx, ensure_ascii=False), encoding="utf-8")
    return _build_site(tmp_path_factory, root=root)


def _t(site, path):
    return (site / path.strip("/") / "index.html").read_text(encoding="utf-8")


def test_season_pages(site):
    t = _t(site, "/season/j1/")
    assert "J1リーグ 2026/27 順位予報" in t and "10,000回" in t and "優勝" in t and "降格圏（下位3）" in t
    assert 'class="pick-data"' in t and "/season.js?v=" in t and (site / "season.js").exists()
    assert 'href="/season/j1/"' in _t(site, "/season/") and 'href="/season/j2/"' in _t(site, "/season/")
    d = json.loads(re.search(r'class="pick-data">(.*?)</script>', t).group(1))
    assert sorted(d["ai"]) == sorted(TEAMS) and d["ai"][0] in ("東京", "広島")


def test_review_pages(site):
    t = _t(site, "/review/j-league-2026-27-first-half/")
    assert "前半戦の振り返り" in t and "番狂わせ" in t and "J1リーグ" in t
    assert 'href="/review/j-league-2026-27-first-half/"' in _t(site, "/review/")
    b = _t(site, "/review/b-league-2026-27/")
    assert "このサイトが公開した予報の成績（バスケ）" in b


def test_data_pages(site):
    for p, word in (("/data/home/", "ホームの勝ち"), ("/data/draw/", "引き分け"), ("/data/payout/", "払戻の中央値")):
        t = _t(site, p)
        assert word in t and '"@type": "Dataset"' in t
    assert "試合ごとの払戻金やオッズは載せていない" in _t(site, "/data/payout/")


def test_guide_pages(site):
    c = _t(site, "/calendar/")
    assert "2027年2月13日" in c and "2027年6月6日" in c and "gekisaka.jp" in c
    g = _t(site, "/glossary/")
    assert "DefinedTermSet" in g and "点差の帯" in g and "回収率" in g


def test_dream_pages(site):
    t = _t(site, "/dream/")
    assert "夢の対戦" in t and 'href="/dream/j1-top/"' in t and 'href="/dream/j1-j2/"' in t
    d = _t(site, "/dream/j1-j2/")
    assert 'data-sim="soccer"' in d and "くじの対象の試合ではない" in d and "1万回" in d


def test_preview_page(site):
    t = _t(site, "/preview/")
    assert "先出し予報" in t and "東京" in t and "福岡" in t and "くじの対象の発表待ち" in t
    main = t.split("<h1>")[1].split("先出し予報について")[0]
    assert "柏" in main and "神戸" not in main                                # 終わった日の試合は出さない


def test_new_pages_in_sitemap(site):
    sm = (site / "sitemap.xml").read_text(encoding="utf-8")
    for p in ("/season/j1/", "/review/", "/data/payout/", "/calendar/", "/glossary/", "/dream/", "/preview/"):
        assert f"https://www.scoreyoho.com{p}<" in sm


def test_game_result_has_review_line(site):
    pages = [f.read_text(encoding="utf-8") for f in (site / "game").glob("*/index.html")]
    done = [t for t in pages if 'class="sec result hit' in t or 'class="sec result miss' in t]
    assert done and all('<div class="review">予報は' in t for t in done)


def test_jschedule_parse_and_merge():
    import jschedule
    payload = json.dumps('0:"x"\n1:["$","$L1","k",{"scheduleList":[{"schedules":['
                         '{"leagueDisplayName":"明治安田Ｊ１リーグ","matchDate":"$D2027-02-14T00:00:00.000Z","seasonText":"第21節",'
                         '"matches":[{"id":"2027021401","time":"14:00","stadiumName":"ＭＵＦＧ国立","homeTeam":{"name":"東京Ｖ"},"awayTeam":{"name":"浦和"}}]},'
                         '{"leagueDisplayName":"Ｕ－２１ Ｊリーグ","matchDate":"$D2027-02-14T00:00:00.000Z","seasonText":"第6節",'
                         '"matches":[{"id":"9","time":"14:00","homeTeam":{"name":"U-21清水"},"awayTeam":{"name":"U-21川崎Ｆ"}}]}]}]}]\n')
    page = f'<script>self.__next_f.push([1,{payload}])</script>'
    rows = jschedule.parse(page, "J1リーグ")
    assert rows == [{"date": "20270214", "tipoff": "14:00", "league": "J1リーグ", "section": "第21節", "home": "東京V", "away": "浦和",
                     "venue": "MUFG国立", "src": "jleague", "id": "2027021401"}]
    old = [{"date": "20270101", "league": "J2リーグ", "home": "a", "away": "b"}, {"date": "20261201", "league": "J2リーグ", "home": "c", "away": "d"},
           {"date": "20270110", "league": "J1リーグ", "home": "e", "away": "f"}]
    m = jschedule.merge(old, {"J1リーグ": rows}, "20261222")
    assert [(r["league"], r["home"]) for r in m] == [("J2リーグ", "a"), ("J1リーグ", "東京V")]   # 取れなかったJ2は残し、過ぎた日は消す
