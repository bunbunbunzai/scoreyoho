"""入口のページ：チームのページと一覧、点差とスコアの出方、はじめての方へ、予報の確かさ。"""
import json
import re
from datetime import datetime

import pytest

import entry_pages
from common import JST
from test_site import _ld_of
from test_site_soccer import soccer_root, ssite  # noqa: F401  （見本のサイト＋サッカーの試合）


def _page(site, path):
    return (site / path.strip("/") / "index.html").read_text(encoding="utf-8")


def _main(site, path):
    return re.search(r"<main.*?</main>", _page(site, path), re.S).group(0)


def _g(gid, date, league, home, htid, away, atid, sport=None, **kw):
    g = {"gid": gid, "date": date, "league": league, "section": "", "tipoff": "19:05", "venue": "", "home": home, "away": away,
         "home_tid": htid, "away_tid": atid, "deadline": f"{date[:4]}-{date[4:6]}-{date[6:]}T18:55:00+09:00", **kw}
    if sport:
        g["sport"] = sport
    return g


def _data(games):
    by = {}
    for g in games:
        by.setdefault(g["date"], {})[g["gid"]] = g
    return {"games": by, "preds": {}, "ledger": {}, "options": [], "bgames": {}, "shist": {}, "now": datetime(2026, 12, 5, 10, 0, tzinfo=JST)}


# ---- チームの一覧（データから） ----

def test_teams_with_the_same_short_name_in_two_sports_are_two_teams():
    data = _data([_g("0441-60", "20261205", "B.ONE", "横浜EX", "320", "福岡", "350", home_full="横浜エクセレンス", away_full="ライジングゼファー福岡"),
                  _g("0441-20", "20261205", "J1リーグ", "柏", "003", "福岡", "035", sport="soccer", away_full="アビスパ福岡")])
    ts = {t["key"]: t for t in entry_pages.teams(data)}
    assert set(ts) == {"b320", "b350", "s003", "s035"}
    assert (ts["b350"]["name"], ts["b350"]["full"], ts["b350"]["sport"], ts["b350"]["league"], ts["b350"]["path"]) == \
        ("福岡", "ライジングゼファー福岡", "basket", "B.ONE", "/team/b350/")
    assert (ts["s035"]["name"], ts["s035"]["full"], ts["s035"]["sport"], ts["s035"]["path"]) == ("福岡", "アビスパ福岡", "soccer", "/team/s035/")
    assert ts["s003"]["full"] == ""                                # 正式名がまだ分からないチームは空


def test_teams_without_a_number_have_no_page_and_the_newest_names_win():
    data = _data([_g("0440-60", "20261204", "B.ONE", "横浜EX", "320", "福岡", "", home_full="古い名前"),
                  _g("0441-60", "20261205", "B.ONE", "福岡", "350", "横浜EX", "320", away_full="横浜エクセレンス")])
    ts = {t["key"]: t for t in entry_pages.teams(data)}
    assert set(ts) == {"b320", "b350"} and ts["b320"]["full"] == "横浜エクセレンス"
    g = data["games"]["20261204"]["0440-60"]
    assert entry_pages.team_path(data, g, "home") == "/team/b320/" and entry_pages.team_path(data, g, "away") == "/team/b350/"


def test_soccer_team_league_comes_from_its_league_games_not_from_a_cup_game():
    data = _data([_g("0441-24", "20261209", "天皇杯", "横浜FC", "033", "FC東京", "023", sport="soccer")])
    data["shist"] = {"x1": {"date": "20261128", "league": "J2リーグ", "section": "", "home": "横浜FC", "away": "秋田",
                            "home_score": 1, "away_score": 1, "status": "当せん"}}
    ts = {t["key"]: t for t in entry_pages.teams(data)}
    assert ts["s033"]["league"] == "J2リーグ" and ts["s023"]["league"] == "天皇杯"       # リーグ戦の記録が無ければ、試合の大会名


def test_team_page_escapes_names():
    data = _data([_g("0441-60", "20261205", "B.ONE", "<b>X</b>", "999", "福岡", "350", home_full='A&B "C"')])
    t = next(x for x in entry_pages.teams(data) if x["key"] == "b999")
    p = entry_pages.team_page(t, data)
    assert "<b>X</b>" not in p["body"] and "&lt;b&gt;X&lt;/b&gt;" in p["body"] and "A&amp;B" in p["body"]
    assert p["ld"][0]["name"] == 'A&B "C"'


# ---- 作ったサイト ----

def test_basket_team_page(ssite):
    m = _main(ssite, "/team/b340/")
    assert "<h1>ストークス神戸の予報と成績</h1>" in m and "B.PREMIER" in m
    nxt = re.search(r'<section class="sec"><h2>次の試合</h2>.*?</section>', m, re.S).group(0)
    assert 'href="/game/0441-51/"' in nxt and "A千葉" in nxt and "12/5" in nxt and "ホーム" in nxt
    assert "<h2>今季の成績</h2>" in m and "<h2>このチームの試合の予報</h2>" in m
    h = _page(ssite, "/team/b340/")
    assert "<title>ストークス神戸の試合予想と今季の成績（B.PREMIER）｜スコア予報</title>" in h
    t = _ld_of(ssite, "/team/b340/", "SportsTeam")[0]
    assert (t["name"], t["sport"], t["memberOf"]["name"]) == ("ストークス神戸", "Basketball", "B.PREMIER")
    crumb = _ld_of(ssite, "/team/b340/", "BreadcrumbList")[0]["itemListElement"]
    assert [c["name"] for c in crumb] == ["トップ", "チームの一覧", "ストークス神戸"]


def test_soccer_team_page(ssite):
    m = _main(ssite, "/team/s003/")
    assert "<h1>柏FCの予報と成績</h1>" in m and "J1リーグ" in m
    assert "1勝1分0敗" in m and "11/28 △ 1-1 福岡（アウェイ）" in m and "11/21 ○ 2-0 町田（ホーム）" in m
    nxt = re.search(r'<section class="sec"><h2>次の試合</h2>.*?</section>', m, re.S).group(0)
    assert 'href="/game/0441-20/"' in nxt and "福岡" in nxt and "◎" in nxt
    assert "くじ公式のくじ結果（90分のスコア）から" in m
    assert _ld_of(ssite, "/team/s003/", "SportsTeam")[0]["sport"] == "Soccer"
    assert 'href="/team/s035/"' in m                                # 同じリーグのチームへ


def test_team_page_counts_the_forecasts_for_its_games(ssite):
    m = _main(ssite, "/team/s012/")                                  # G大阪：天皇杯 1-1（◎が当たり）
    sec = re.search(r'<section class="sec"><h2>このチームの試合の予報</h2>.*?</section>', m, re.S).group(0)
    assert "予報した1試合のうち、◎〇▲のどれかが当たったのは1試合" in sec and 'href="/game/0440-2A/"' in sec and "浦和" in sec
    none = _main(ssite, "/team/s045/")                               # 町田：予報がまだ無い
    assert "このチームの試合の予報は、まだ採点したものが無い" in none


def test_teams_index_lists_every_team_by_league(ssite):
    m = _main(ssite, "/teams/")
    assert "<h1>チームの一覧</h1>" in m
    j1 = re.search(r'<h2>J1リーグ</h2>.*?</table>', m, re.S).group(0)
    assert 'href="/team/s003/"' in j1 and "柏" in j1 and "1勝1分0敗" in j1
    bp = re.search(r'<h2>B\.PREMIER</h2>.*?</table>', m, re.S).group(0)
    assert 'href="/team/b340/"' in bp and 'href="/team/b303/"' in bp
    assert m.index("<h2>J1リーグ</h2>") < m.index("<h2>B.PREMIER</h2>")
    assert "<title>チームの一覧（Jリーグ・Bリーグ）｜スコア予報</title>" in _page(ssite, "/teams/")


def test_game_pages_and_the_footer_link_to_the_team_pages(ssite):
    a = _page(ssite, "/game/0441-20/")
    assert 'href="/team/s003/"' in a and 'href="/team/s035/"' in a
    b = _page(ssite, "/game/0441-51/")
    assert 'href="/team/b340/"' in b and 'href="/team/b303/"' in b
    for f in ssite.rglob("*.html"):
        if "/lab/" in str(f):
            continue
        assert 'href="/teams/"' in f.read_text(encoding="utf-8"), f
    sm = (ssite / "sitemap.xml").read_text(encoding="utf-8")
    assert "/teams/" in sm and "/team/s003/" in sm and "/team/b340/" in sm
