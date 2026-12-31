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
    assert 'href="/game/0441-51/"' in nxt and "A千葉" in nxt and "12月5日" in nxt and "ホーム" in nxt
    assert "<h2>今季の成績</h2>" in m and "の試合で当たっているか</h2>" in m
    h = _page(ssite, "/team/b340/")
    assert "<title>ストークス神戸の試合日程・順位と試合予想（B.PREMIER）｜スコア予報</title>" in h
    t = _ld_of(ssite, "/team/b340/", "SportsTeam")[0]
    assert (t["name"], t["sport"], t["memberOf"]["name"]) == ("ストークス神戸", "Basketball", "B.PREMIER")
    crumb = _ld_of(ssite, "/team/b340/", "BreadcrumbList")[0]["itemListElement"]
    assert [c["name"] for c in crumb] == ["トップ", "チームの一覧", "ストークス神戸"]


def test_team_page_is_built_for_a_fan(ssite):
    """ファンがまず見るもの：次の試合のカード（そのチームから見た勝つ確率）、ひと目の帯、応援するボタン。"""
    m = _main(ssite, "/team/s003/")
    card = re.search(r'<a class="tn-card".*?</a>', m, re.S).group(0)
    assert 'href="/game/0441-20/"' in card and "福岡戦" in card and "柏が勝つ確率" in card and "引き分け" in card
    assert 'class="tm-facts"' in m and "直近5試合" in m
    assert 'data-fav="team:s003"' in m and "応援するチームに登録" in m and "data-follow hidden" in m   # スクリプトが動くまで隠す
    assert m.index("<h2>次の試合</h2>") < m.index("の試合で当たっているか</h2>") < m.index("<h2>今季の成績</h2>")


def test_my_pct_is_seen_from_the_team():
    data = _data([_g("0441-51", "20261205", "B.PREMIER", "神戸", "340", "A千葉", "311")])
    data["options"] = [{"no": 1, "side": "home"}, {"no": 2, "side": "away"}]
    g = data["games"]["20261205"]["0441-51"]
    home, away = entry_pages.teams(data)[1], entry_pages.teams(data)[0]
    assert (home["name"], away["name"]) == ("神戸", "A千葉")
    pred = {"probs": [70, 30]}
    assert entry_pages.my_pct(home, g, pred, data) == (70, 30, None)
    assert entry_pages.my_pct(away, g, pred, data) == (30, 70, None)


def test_team_feed_and_links_to_team_pages(ssite):
    feed = json.loads((ssite / "myteam.json").read_text(encoding="utf-8"))
    assert feed["s003"]["n"] == "柏" and feed["s003"]["nx"]["u"] == "/game/0441-20/" and "福岡戦" in feed["s003"]["nx"]["o"]
    assert "ls" in feed["s003"] and "<" not in json.dumps(feed, ensure_ascii=False)        # HTML は入れない
    game = _main(ssite, "/game/0441-20/")
    assert 'class="more chips team-chips"' in game and 'href="/team/s003/">柏の成績と次の試合</a>' in game
    assert game.index("team-chips") < game.index("<h2>")                                  # 見出しのすぐ下
    day = _main(ssite, "/day/20261205/")
    assert "この日に試合のあるチーム" in day and 'href="/team/s003/"' in day and 'href="/team/b340/"' in day
    top = _main(ssite, "/")
    assert "data-myteams hidden" in top and 'href="/teams/">チームを選ぶ</a>' in top
    hits = json.loads((ssite / "search.json").read_text(encoding="utf-8"))
    assert any(x["u"] == "/team/s003/" and "次は" in x["s"] for x in hits)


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
    sec = re.search(r'<section class="sec"><h2>AIの予報は[^<]*</h2>.*?</section>', m, re.S).group(0)
    assert "◎〇▲の予報は、1試合のうち1試合で当たった" in sec and 'href="/game/0440-2A/"' in sec and "浦和" in sec
    none = _main(ssite, "/team/s045/")                               # 町田：予報がまだ無い
    assert "このチームの試合の予報は、まだ採点したものが無い" in none


def test_teams_index_lists_every_team_by_league(ssite):
    m = _main(ssite, "/teams/")
    assert "<h1>チームの一覧</h1>" in m
    j1 = re.search(r'<h2>J1リーグ<.*?</section>', m, re.S).group(0)
    assert 'href="/team/s003/"' in j1 and "柏" in j1 and "1勝1分0敗" in j1
    bp = re.search(r'<h2>B\.PREMIER<.*?</section>', m, re.S).group(0)
    assert 'href="/team/b340/"' in bp and 'href="/team/b303/"' in bp
    assert m.index("<h2>J1リーグ<") < m.index("<h2>B.PREMIER<")


def test_teams_index_is_cards_with_a_league_filter_that_waits_for_the_script(ssite):
    m = _main(ssite, "/teams/")
    assert "<table" not in m                                                    # 表ではなくカード
    n = m.count('<li class="tcard panel"')
    assert n > 4 and m.count('data-fav="team:') == n and m.count('class="tc-name" href="/team/') == n
    bar = re.search(r'<div class="bar teambar" data-teambar hidden>.*?</label></div>', m, re.S).group(0)   # 動くまでは隠す
    assert f'data-league-pick="all" aria-pressed="true">すべて<span>{n}</span>' in bar
    picks = re.findall(r'data-league-pick="(\d+)" aria-pressed="false">([^<]+)<span>(\d+)</span>', bar)
    groups = re.findall(r'<section class="tgroup" id="lg-(\d+)" data-league="(\d+)"><h2>([^<]+)<span data-team-count>(\d+)チーム', m)
    assert picks and picks == [(i, lg, c) for i, j, lg, c in groups if i == j] and sum(int(c) for _, _, c in picks) == n
    assert 'data-league-pick="fav"' in bar and "data-team-find" in bar
    assert '<nav class="jump" aria-label="リーグ" data-team-jump>' in m        # スクリプトの無い環境では、リーグへ飛ぶリンクが残る
    card = re.search(r'<li class="tcard panel" data-id="team:s003"[^>]*>.*?</li>', m, re.S).group(0)
    assert 'data-name="柏 柏FC"' in card and "<dt>今季の成績</dt><dd>1勝1分0敗</dd>" in card and "<dt>次の試合</dt>" in card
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


# ---- 点差とスコアの出方（/data/） ----

BG = [{"date": "20261121", "home": "横浜BC", "away": "A", "home_score": 80, "away_score": 70, "state": "FINAL"},
      {"date": "20261122", "home": "B", "away": "横浜BC", "home_score": 70, "away_score": 75, "state": "FINAL"},
      {"date": "20261129", "home": "横浜BC", "away": "島根", "home_score": 85, "away_score": 80, "state": "FINAL"},
      {"date": "20261130", "home": "X", "away": "Y", "home_score": None, "away_score": None, "state": ""},
      {"date": "20261222", "home": "D", "away": "島根", "home_score": 88, "away_score": 70, "state": "FINAL"}]      # 今日より後（数えない）


def test_basket_distribution_counts_each_of_the_16_bands():
    from samples import OPTS
    d = entry_pages.basket_dist(BG, OPTS, "20261206")
    assert (d["n"], d["home_wins"], d["avg_total"]) == (3, 2, 153.3)
    assert d["counts"][4 - 1] == 1 and d["counts"][2 - 1] == 1 and d["counts"][10 - 1] == 1 and sum(d["counts"]) == 3
    assert d["top"] in (2, 4, 10) and entry_pages.basket_dist([], OPTS, "20261206")["n"] == 0
    assert entry_pages.basket_dist(BG, [], "20261206")["n"] == 0                   # 選択肢の表が無ければ、数えない（止まらない）


def test_soccer_distribution_counts_each_of_the_18_outcomes():
    from test_site_soccer import _hist
    d = entry_pages.soccer_dist(_hist(), "J1リーグ", "20261206")
    assert (d["n"], d["wdl"], d["home_goals"], d["away_goals"]) == (5, (2, 1, 2), 0.8, 0.8)
    assert [d["counts"][no - 1] for no in (1, 2, 8, 9, 16)] == [1, 1, 1, 1, 1] and sum(d["counts"]) == 5
    assert entry_pages.soccer_dist(_hist(), "J2リーグ", "20261206")["n"] == 0


def test_data_page(ssite):
    m = _main(ssite, "/data/")
    assert "<h1>点差とスコアの出方（今季）</h1>" in m
    assert "<h2>サッカー：スコアの18通り</h2>" in m and "<h2>バスケ：点差の16通り</h2>" in m
    j1 = re.search(r'<h3 class="sub">J1リーグ</h3>.*?</table>', m, re.S).group(0)
    assert "5試合" in j1 and "ホーム勝利 1-0" in j1 and "引き分け 1-1" in j1 and "アウェイ勝利 4得点以上" in j1 and j1.count("<tr>") == 19
    assert "ホームの勝ち40%・引き分け20%・アウェイの勝ち40%" in j1
    bp = re.search(r'<h3 class="sub">B\.PREMIER</h3>.*?</table>', m, re.S).group(0)
    assert "10～14点差" in bp and "30点差以上" in bp and bp.count("<tr>") == 9
    assert "オッズ" in m and "払戻金は載せていない" in m and "円" not in m          # お金の数字は出さない
    assert "<title>点差とスコアの出方（今季のBリーグ・Jリーグ）｜スコア予報</title>" in _page(ssite, "/data/")
    assert _ld_of(ssite, "/data/", "Dataset")[0]["creator"]["name"] == "スコア予報"


# ---- はじめての方へ（/guide/） ----

def test_guide_page_and_faq(ssite):
    m = _main(ssite, "/guide/")
    assert "<h1>はじめての方へ：くじの仕組みと、予報の読み方</h1>" in m
    for w in ("1口200円", "90分", "延長", "売上の50%", "試合開始の10分前", "19歳未満", "返還", 'href="https://www.toto-dream.com/"',
              'href="/about/"', 'href="/results/"', 'href="/data/"', 'href="/accuracy/"'):
        assert w in m, w
    faq = _ld_of(ssite, "/guide/", "FAQPage")[0]["mainEntity"]
    assert len(faq) >= 6 and all(q["@type"] == "Question" and q["acceptedAnswer"]["text"] for q in faq)
    for q in faq:                                   # 構造化データの質問と答えは、ページの本文にもある
        assert q["name"] in m.replace("&quot;", '"')
    assert "store.toto-dream.com" not in m


# ---- 予報の確かさ（/accuracy/） ----

def test_accuracy_rows_and_bins():
    rows = [{"gid": "a", "status": "当せん", "win_no": "1", "honmei": "1", "taikou": "2", "tanana": "3", "confidence": "A"},
            {"gid": "b", "status": "当せん", "win_no": "9", "honmei": "1", "taikou": "2", "tanana": "3", "confidence": "C"},
            {"gid": "c", "status": "不成立", "win_no": "", "honmei": "1", "taikou": "2", "tanana": "3", "confidence": "B"},
            {"gid": "d", "status": "当せん", "win_no": "2", "honmei": "1", "taikou": "2", "tanana": "3", "confidence": "A"}]
    preds = {"a": {"probs": [20, 12, 10] + [0] * 13, "marks": {"◎": 1, "〇": 2, "▲": 3}},
             "b": {"probs": [12, 10, 9] + [0] * 13, "marks": {"◎": 1, "〇": 2, "▲": 3}},
             "d": {"probs": [18, 14, 10] + [0] * 13, "marks": {"◎": 1, "〇": 2, "▲": 3}}}
    s = entry_pages.accuracy_stats(rows, preds)
    assert (s["n"], s["hit3"], s["hit1"], s["sum3"], s["sum1"]) == (3, 2, 1, 38.3, 16.7)
    assert [(b["label"], b["n"], b["hits"]) for b in s["bins"]] == [("30〜34%", 1, 0), ("40%以上", 2, 2)]
    assert entry_pages.accuracy_stats([], {})["n"] == 0


def test_accuracy_by_confidence():
    rows = [{"gid": "a", "status": "当せん", "win_no": "1", "confidence": "A"}, {"gid": "b", "status": "当せん", "win_no": "9", "confidence": "C"},
            {"gid": "c", "status": "不成立", "win_no": "", "confidence": "B"}, {"gid": "d", "status": "当せん", "win_no": "2", "confidence": "A"}]
    marks = {"◎": 1, "〇": 2, "▲": 3}
    preds = {"a": {"probs": [20, 12, 10] + [0] * 13, "marks": marks}, "b": {"probs": [12, 10, 9] + [0] * 13, "marks": marks},
             "c": {"probs": [12, 10, 9] + [0] * 13, "marks": marks}, "d": {"probs": [18, 14, 10] + [0] * 13, "marks": marks}}
    assert entry_pages.conf_stats(rows, preds) == [{"key": "A", "label": "晴れ", "n": 2, "hits": 2, "avg": 42.0},
                                                   {"key": "C", "label": "くもり", "n": 1, "hits": 0, "avg": 31.0}]
    assert entry_pages.conf_stats([], {}) == []


def test_fav_items_give_the_probability_of_the_favourite_and_whether_it_happened():
    import forecast
    import sitekit
    import soccer
    from samples import OPTS, pred as bpred
    from test_site_soccer import S_DONE, _pred
    bp = forecast.finalize(bpred(), OPTS)                      # ホームがやや有利
    h, a = sitekit.win_pct(bp, OPTS)
    assert h > a
    row = {"gid": "x", "status": "当せん", "home_score": 80, "away_score": 70}
    assert sitekit.fav_items([row], {"x": bp}, OPTS) == [(h, True)]
    assert sitekit.fav_items([dict(row, home_score=60)], {"x": bp}, OPTS) == [(h, False)]
    sp = _pred(S_DONE, 0.6, 0.6, "2026-12-03T21:20:00+09:00")  # 引き分けがいちばん高い
    srow = {"gid": "s", "status": "当せん", "home_score": 1, "away_score": 1, "sport": "soccer"}
    assert sitekit.fav_items([srow], {"s": sp}, []) == [(max(soccer.wdl(sp["probs"])), True)]
    assert sitekit.fav_items([dict(row, status="不成立")], {"x": bp}, OPTS) == []
    assert sitekit.fav_stats([row, srow], {"x": bp, "s": sp}, OPTS) == (2, 2)      # これまでの数え方は変えない


def _fin(date, hs, as_):
    return {"state": "FINAL", "date": date, "home_score": hs, "away_score": as_}


def test_the_naive_way_buys_the_three_most_common_outcomes_so_far():
    from samples import OPTS
    assert entry_pages.naive_top3([5, 9, 9, 1, 7] + [0] * 11) == [2, 3, 5]          # 同じ回数なら番号の小さいほう
    # それまでの B.ONE：ホーム2点差が12回（1番）、アウェイ5点差が10回（10番）、ホーム12点差が9回（4番）
    earlier = [_fin("20261101", 82, 80)] * 12 + [_fin("20261102", 75, 80)] * 10 + [_fin("20261103", 92, 80)] * 9
    same_day_and_later = [_fin("20261205", 85, 80)] * 50                            # その日からあとの試合（2番ばかり）は数えない
    marks = {"◎": 1, "〇": 2, "▲": 3}
    rows = [{"gid": "a", "date": "20261205", "league": "B.ONE", "status": "当せん", "win_no": "10"},     # 予報は外れ、チームを見ない買い方は当たり
            {"gid": "b", "date": "20261205", "league": "B.ONE", "status": "当せん", "win_no": "2"},      # 予報は当たり、チームを見ない買い方は外れ
            {"gid": "c", "date": "20261205", "league": "B.ONE", "status": "当せん", "win_no": "1"},      # どちらも当たり
            {"gid": "d", "date": "20261205", "league": "B.PREMIER", "status": "当せん", "win_no": "1"},  # このリーグは試合がたまっていない
            {"gid": "e", "date": "20261205", "league": "B.ONE", "status": "不成立", "win_no": ""}]
    data = {"bgames": {"B.ONE": earlier + same_day_and_later, "B.PREMIER": earlier[:29]}, "options": OPTS, "shist": {},
            "preds": {r["gid"]: {"probs": [20, 12, 10] + [0] * 13, "marks": marks} for r in rows}}
    assert entry_pages.baseline_stats(rows, data) == {"n": 3, "ai": 2, "base": 2}
    assert entry_pages.baseline_stats([], data) == {"n": 0, "ai": 0, "base": 0}


def _league_hist(rounds=6):
    """4チームの総当たりをくり返す、小さなリーグ（1日に2試合）。"""
    pairs = [(("A", "B"), ("C", "D")), (("A", "C"), ("B", "D")), (("A", "D"), ("B", "C"))]
    hist = {}
    for r in range(rounds):
        for i, (h, a) in enumerate(pairs[r % 3]):
            hist[f"r{r}{i}"] = {"date": f"202611{r + 1:02d}", "league": "J1リーグ", "section": "", "home": h, "away": a,
                                "home_score": (r + i) % 3, "away_score": (r * 2 + i) % 2, "status": "当せん"}
    return hist


def test_the_soccer_back_test_uses_only_the_games_before_each_game():
    import soccer
    hist = _league_hist()
    rows, preds = entry_pages.soccer_backtest(hist, "20261201", min_games=2)
    assert [r["gid"] for r in rows] == ["r20", "r21", "r30", "r31", "r40", "r41", "r50", "r51"]    # 両チームとも2試合を終えてから
    for r in rows:
        p, g = preds[r["gid"]], hist[r["gid"]]
        assert len(p["probs"]) == 18 and sum(p["probs"]) == 100 and list(p["marks"]) == ["◎", "〇", "▲"]
        assert sorted(p["probs"], reverse=True)[:3] == [p["probs"][no - 1] for no in p["marks"].values()]
        assert (r["status"], r["win_no"], r["sport"]) == ("当せん", soccer.no_for(g["home_score"], g["away_score"]), "soccer")
        assert r["confidence"] in ("A", "B", "C")
    # 3日目の試合のスコアを変えても、その日までの当てはめは変わらない。あとの日の当てはめは変わる
    changed = dict(hist, r20=dict(hist["r20"], home_score=9))
    preds2 = entry_pages.soccer_backtest(changed, "20261201", min_games=2)[1]
    assert preds2["r20"] == preds["r20"] and preds2["r21"] == preds["r21"]
    assert any(preds2[g] != preds[g] for g in ("r30", "r31", "r40", "r41", "r50", "r51"))
    # before より前の試合だけ。カップ戦と、結果の無い試合は入れない
    assert [r["gid"] for r in entry_pages.soccer_backtest(hist, "20261104", min_games=2)[0]] == ["r20", "r21"]
    more = dict(hist, c1=dict(hist["r50"], league="天皇杯", date="20261107"), x1=dict(hist["r50"], date="20261107", status="不成立"))
    assert {r["gid"] for r in entry_pages.soccer_backtest(more, "20261201", min_games=2)[0]} == {r["gid"] for r in rows}
    assert entry_pages.soccer_backtest(_league_hist(5), "20261201") == ([], {})      # ふつうは5試合を終えてから


def test_accuracy_page(ssite):
    m = _main(ssite, "/accuracy/")
    assert "<h1>予報の確かさ</h1>" in m and "<h2>◎〇▲の確率と、実際に当たった割合</h2>" in m
    assert "採点した試合は2試合" in m and "まだ数が少ない" in m
    for h2 in ("読みやすさごとの当たり方", "勝敗の予報", "チームを見ない買い方との比べ", "サッカー：過去の試合への当てはめ", "確かめ方"):
        assert f"<h2>{h2}</h2>" in m, h2
    assert "比べられる試合がまだ無い" in m and "当てはめられる試合がまだ無い" in m          # 見本は試合が少ない
    assert 'href="/results/"' in m and 'href="/about/"' in m and 'href="/data/"' in m
    empty = entry_pages.accuracy_page(_data([]))["body"]                                 # 1試合も採点していないとき
    assert "<h1>予報の確かさ</h1>" in empty and empty.count("まだ採点した試合が無い") == 3
    assert "比べられる試合がまだ無い" in empty and "当てはめられる試合がまだ無い" in empty


def test_accuracy_page_with_enough_games_shows_every_comparison():
    from samples import OPTS
    marks = {"◎": 1, "〇": 2, "▲": 3}
    probs = [30, 20, 15, 10, 5, 5, 5, 3, 2, 2, 1, 1, 1, 0, 0, 0]              # ホームの勝ち93%
    ledger, preds = {}, {}
    for i, (win, hs, as_, conf) in enumerate([(1, 82, 80, "A"), (10, 75, 80, "A"), (2, 85, 80, "B"), (12, 70, 82, "C")]):
        gid = f"g{i}"
        ledger[gid] = {"gid": gid, "date": "20261205", "league": "B.ONE", "home": "X", "away": "Y", "status": "当せん", "win_no": str(win),
                       "home_score": hs, "away_score": as_, "confidence": conf, "sport": "basket"}
        preds[gid] = {"probs": probs, "marks": marks, "mu": 8.0, "sigma": 12.0}
    earlier = [_fin("20261101", 82, 80)] * 12 + [_fin("20261102", 75, 80)] * 10 + [_fin("20261103", 92, 80)] * 9
    data = {"games": {}, "ledger": ledger, "preds": preds, "options": OPTS, "bgames": {"B.ONE": earlier}, "shist": _league_hist(9),
            "now": datetime(2026, 12, 6, 10, 0, tzinfo=JST)}
    b = entry_pages.accuracy_page(data)["body"]
    assert "採点した試合は4試合" in b and "まだ数が少ない" in b
    assert "◎〇▲の確率の合計は平均65.0%で、実際にどれかが当たったのは50%（2試合）" in b
    conf = re.search(r"<h2>読みやすさごとの当たり方</h2>.*?</section>", b, re.S).group(0)    # 自信度 A・B・C は天気のことばで見せる
    assert "<th>晴れ</th><td class=\"num\">2</td>" in conf and "<th>晴れときどきくもり</th><td class=\"num\">1</td>" in conf
    assert "<th>くもり</th><td class=\"num\">1</td>" in conf and "<th>A</th>" not in conf and "<th>読みやすさ</th>" in conf
    assert "試合が少ないうちは、読みやすさごとの数字は特に大きくぶれる" in conf and "自信度" not in conf
    fav = re.search(r"<h2>勝敗の予報</h2>.*?</section>", b, re.S).group(0)
    assert "見込みは平均93.0%" in fav and "4試合中2試合（50%）" in fav
    base = re.search(r"<h2>チームを見ない買い方との比べ</h2>.*?</section>", b, re.S).group(0)
    assert "比べたのは4試合" in base and "予報の◎〇▲が当たったのは2試合（50%）" in base and "チームを見ない買い方が当たったのは2試合（50%）" in base
    back = re.search(r"<h2>サッカー：過去の試合への当てはめ</h2>.*?</section>", b, re.S).group(0)
    assert "当てはめたのは8試合" in back                                          # 9日ぶんのうち、5試合を終えたあとの4日ぶん
    labels = [c["label"] for c in entry_pages.conf_stats(*entry_pages.soccer_backtest(data["shist"], "20261207"))]
    assert labels and all(f"<th>{c}</th>" in back for c in labels)
    assert "円" not in b                                                         # お金の数字は出さない


def test_every_page_links_to_the_entry_pages_in_the_footer(ssite):
    h = _page(ssite, "/")
    foot = re.search(r"<footer.*?</footer>", h, re.S).group(0)
    for p in ("/teams/", "/data/", "/guide/", "/accuracy/"):
        assert f'href="{p}"' in foot, p
    sm = (ssite / "sitemap.xml").read_text(encoding="utf-8")
    assert all(f"{p}</loc>" in sm for p in ("/data/", "/guide/", "/accuracy/"))
    llms = (ssite / "llms.txt").read_text(encoding="utf-8")
    assert "/data/" in llms and "/guide/" in llms and "/accuracy/" in llms and "/teams/" in llms


ENTRY_BANNERS = {"/teams/": "teams", "/data/": "data", "/guide/": "guide", "/accuracy/": "accuracy",
                 "/team/b340/": "team-basket", "/team/s003/": "team-soccer"}


def test_entry_pages_have_a_banner_under_the_heading(ssite):
    """入口のページも、見出しのすぐ下に見出し画像。チームのページは、バスケとサッカーで絵を分ける。"""
    for path, slug in ENTRY_BANNERS.items():
        m = _main(ssite, path)
        assert f'/img/ban-{slug}.jpg' in m, path
        assert m.index("</h1>") < m.index('class="banner"') < m.index('class="lead"'), path
        assert m.count('class="banner"') == 1, path
        for w in (400, 800, 1600):
            assert (ssite / "img" / f"ban-{slug}-{w}.webp").stat().st_size > 1000, (path, w)


def test_entry_pages_keep_the_wording_rules(ssite):
    for path in ("/guide/", "/data/", "/accuracy/", "/teams/", "/team/s003/", "/team/b320/"):
        m = _main(ssite, path)
        assert "予想" not in m, path                                   # 本文と見出しは「予報」
        for w in ("絶対", "必ず", "確実", "儲か", "鉄板", "稼げる", "必勝"):
            assert w not in m, (path, w)
        assert "store.toto-dream.com" not in m and not re.search(r'href="https?://www\.toto-dream\.com/[^"]', m), path


def test_shares_of_a_whole_add_up_to_100():
    assert entry_pages.shares([77, 47, 53]) == [43, 27, 30]             # 43.5・26.6・29.9 を、合計が100になるように丸める
    assert entry_pages.shares([2, 1, 2]) == [40, 20, 40] and entry_pages.shares([0, 0, 0]) == [0, 0, 0]
    assert entry_pages.shares([1, 1, 1]) == [34, 33, 33]


def test_the_method_and_results_pages_link_to_the_entry_pages(ssite):
    about, results = _main(ssite, "/about/"), _main(ssite, "/results/")
    for path in ("/guide/", "/accuracy/", "/data/", "/teams/"):
        assert f'href="{path}"' in about, path
    assert 'href="/accuracy/"' in results and 'href="/data/"' in results


def test_sitemap_dates_of_the_entry_pages(ssite):
    sm = (ssite / "sitemap.xml").read_text(encoding="utf-8")

    def lastmod(path):
        m = re.search(rf"<loc>https://www\.scoreyoho\.com{re.escape(path)}</loc>(?:<lastmod>([^<]+)</lastmod>)?", sm)
        assert m, path
        return m.group(1)
    assert lastmod("/data/") == "2026-12-05" and lastmod("/accuracy/") == "2026-12-05"      # 集計のページは「今日」（見本は12月5日）
    assert lastmod("/guide/") is None and lastmod("/teams/") is None                        # いつ変わったか分からないページ
    assert lastmod("/team/s012/") == "2026-12-04"                                           # G大阪：12月4日の試合がいちばん新しい
    assert lastmod("/team/s003/") == "2026-12-05"                                           # 柏：今日の試合


def test_team_lastmod_is_the_newest_game_day_or_forecast_day_up_to_today():
    data = _data([_g("0441-60", "20261205", "B.ONE", "横浜EX", "320", "福岡", "350"), _g("0443-60", "20261212", "B.ONE", "福岡", "350", "横浜EX", "320"),
                  _g("0443-61", "20261212", "B.ONE", "奈良", "360", "山形", "370")])
    ts = {t["key"]: t for t in entry_pages.teams(data)}
    data["now"] = datetime(2026, 12, 8, 10, 0, tzinfo=JST)
    assert entry_pages.team_lastmod(ts["b320"], data) == "20261205"                 # 先の試合（12日）は、まだページを変えていない
    assert entry_pages.team_lastmod(ts["b360"], data) is None                       # 試合も予報もまだ無い
    data["preds"] = {"0443-61": {"updates": [{"at": "2026-12-07T21:15:00+09:00", "text": "前日夜の予報"}, {"at": "こわれた時刻"}]}}
    assert entry_pages.team_lastmod(ts["b360"], data) == "20261207"                 # 予報を出した日


def test_teams_with_a_broken_number_have_no_page():
    data = _data([_g("0441-60", "20261205", "B.ONE", "横浜EX", '32"0/', "福岡", "350")])
    assert [t["key"] for t in entry_pages.teams(data)] == ["b350"]


def test_team_page_without_any_record_or_forecast_still_reads_well():
    data = _data([_g("0443-61", "20261212", "B.ONE", "奈良", "360", "山形", "370")])
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    b = entry_pages.team_page(t, data)["body"]
    assert "試合なし" in b and "今季の試合の記録はまだ無い" in b and "まだ採点したものが無い" in b and "予報は前日の夜に出ます" in b


def test_team_forecast_record_counts_a_hit_only_when_a_mark_won():
    data = _data([_g("0441-60", "20261205", "B.ONE", "横浜EX", "320", "福岡", "350")])
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b320")
    base = {"date": "20261205", "league": "B.ONE", "home": "横浜EX", "away": "福岡", "honmei": 1, "taikou": 2, "tanana": 3, "payout_yen": 1000,
            "home_score": 80, "away_score": 70, "confidence": "B", "sport": "basket", "est": 0}
    data["ledger"] = {"a": dict(base, gid="a", status="当せん", win_no=2), "b": dict(base, gid="b", status="当せん", win_no=9),
                      "c": dict(base, gid="c", status="特払", win_no=""), "d": dict(base, gid="d", status="不成立", win_no="")}
    b = entry_pages.team_page(t, data)["body"]
    assert "◎〇▲の予報は、3試合のうち1試合で当たった" in b          # 特払いは採点するが、当たりには数えない。不成立は数えない


def test_back_returns_by_confidence_use_the_real_payouts():
    """過去の当てはめの回収率：◎〇▲を各200円（1試合600円）。払戻の分からない試合は数えない。"""
    marks = {"◎": 1, "〇": 2, "▲": 3}
    rows = [{"gid": "a", "win_no": 1, "confidence": "A"}, {"gid": "b", "win_no": 9, "confidence": "A"},
            {"gid": "c", "win_no": 2, "confidence": "C"}, {"gid": "d", "win_no": 3, "confidence": "C"}]
    preds = {k: {"marks": marks} for k in "abcd"}
    out = entry_pages.back_returns(rows, preds, {"a": 900, "b": 5000, "c": 600})
    assert out == [{"key": "A", "label": "晴れ", "n": 2, "hits": 1, "stake": 1200, "ret": 900},
                   {"key": "C", "label": "くもり", "n": 1, "hits": 1, "stake": 600, "ret": 600}]
    html = entry_pages._ret_table(out)
    assert "75.0%" in html and "100.0%" in html
    assert entry_pages.back_returns(rows, preds, {}) == []


# ---- くじの対象の発表の前の試合（Bリーグ公式の日程から） ----

def _sched(date, home, away, league="B.ONE", **kw):
    return {"date": date, "tipoff": "15:05", "league": league, "home": home, "away": away, "venue": "盛岡", "src": "bleague", **kw}


def test_team_page_shows_the_next_games_from_the_official_schedule_before_the_lottery_names_them():
    data = _data([_g("0441-60", "20261128", "B.ONE", "奈良", "360", "山形", "370")])      # くじの対象の試合はもう済んだ
    data["bschedule"] = [_sched("20261220", "山形", "奈良"), _sched("20261212", "奈良", "山形"), _sched("20261204", "奈良", "山形"),
                         _sched("20261213", "福岡", "熊本"), _sched("20261212", "奈良", "山形", league="B.PREMIER")]
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    assert [x["date"] for x in entry_pages._sched_games(t, data)] == ["20261212", "20261220"]   # 今日より先の、自分のリーグの自分の試合だけ（古い順）
    b = entry_pages.team_page(t, data)["body"]
    assert "くじの対象の試合が発表されると、ここに出す" not in b
    assert '<div class="tn-card">' in b and "山形戦" in b and "12月12日" in b and "盛岡" in b          # 試合のページはまだ無いので、リンクにしない
    assert "12/20 15:05　山形戦（アウェイ・盛岡）" in b and "Bリーグ公式の日程から" in b
    assert entry_pages.next_short(t, data) == "次は12/12 山形戦"
    nx = entry_pages.team_feed(data)["b360"]["nx"]
    assert nx["u"] == t["path"] and nx["w"] == "12/12 15:05" and nx["o"] == "山形戦（ホーム）"


def test_schedule_games_do_not_repeat_the_games_the_lottery_already_names():
    data = _data([_g("0443-61", "20261212", "B.ONE", "奈良", "360", "山形", "370")])
    data["bschedule"] = [_sched("20261212", "奈良", "山形"), _sched("20261219", "山形", "奈良")]
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    assert [x["date"] for x in entry_pages._sched_games(t, data)] == ["20261219"]
    b = entry_pages.team_page(t, data)["body"]
    b = b.split('id="schedule"')[0]                                        # 「次の試合」の枠だけを見る（下の試合日程の表は別）
    assert 'class="tn-card" href="/game/0443-61/"' in b and b.count("12/12") == 0 and "12/19 15:05　山形戦" in b   # 次の試合はくじの対象のカード、その先に日程の試合
    assert entry_pages.next_short(t, data) == "次は12/12 山形戦"


def test_soccer_teams_and_missing_schedules_keep_the_old_words():
    data = _data([_g("0441-60", "20261128", "B.ONE", "奈良", "360", "山形", "370")])
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    assert entry_pages._sched_games(t, data) == [] and "くじの対象の試合が発表されると、ここに出す" in entry_pages.team_page(t, data)["body"]
    assert entry_pages.next_short(t, data) == "" and "nx" not in entry_pages.team_feed(data)["b360"]


# ---- チームのページの試合日程と、順位表の抜き出し ----

def test_team_schedule_lists_lottery_games_and_official_fixtures_in_order():
    data = _data([_g("0443-61", "20261212", "B.ONE", "奈良", "360", "山形", "370", venue="ロートA")])
    data["bschedule"] = [_sched("20261219", "山形", "奈良"), _sched("20261212", "奈良", "山形")]
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    rows = entry_pages._schedule_rows(t, data)
    assert [(r["date"], r["home"], r["gid"]) for r in rows] == [("20261212", True, "0443-61"), ("20261219", False, None)]   # 同じ試合は1回だけ
    p = entry_pages.team_page(t, data)
    sec = re.search(r'<section class="sec" id="schedule">.*?</section>', p["body"], re.S).group(0)
    assert "奈良の試合日程" in sec and '<a href="/game/0443-61/">12/12（土）</a>' in sec and "12/19（土）" in sec
    assert '<a href="/team/b370/">山形</a>' in sec and "アウェイ<small>盛岡</small>" in sec and "Bリーグ公式の日程から" in sec
    assert p["title"] == "奈良の試合日程・順位と試合予想（B.ONE）｜スコア予報" and "試合日程と順位" in p["desc"] and "次の試合は12/12の山形戦。" in p["desc"]


def test_team_calendar_file_lists_the_same_games_as_the_schedule():
    data = _data([_g("0443-61", "20261212", "B.ONE", "奈良", "360", "山形", "370", venue="ロートA")])
    data["bschedule"] = [_sched("20261219", "山形", "奈良"), {**_sched("20261226", "奈良", "山形"), "tipoff": "未定"}]
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    ics = entry_pages.team_ics(t, data)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n") and ics.count("BEGIN:VEVENT") == 3
    assert "SUMMARY:奈良 vs 山形（B.ONE）" in ics and "SUMMARY:山形 vs 奈良（B.ONE）" in ics
    assert "URL:https://www.scoreyoho.com/game/0443-61/" in ics and "LOCATION:ロートA" in ics
    assert "DTSTART;VALUE=DATE:20261226\r\nDTEND;VALUE=DATE:20261227" in ics             # 開始が決まっていない試合は終日
    assert len(set(re.findall(r"UID:(\S+)", ics))) == 3
    sec = entry_pages._schedule_section(t, data)
    assert 'href="webcal://www.scoreyoho.com/team/b360/schedule.ics"' in sec and 'href="/team/b360/schedule.ics" download' in sec
    assert entry_pages.team_ics(t, {**data, "games": {}, "bschedule": []}) == ""


def test_team_schedule_folds_the_games_after_the_first_ten():
    data = _data([_g("0441-60", "20261128", "B.ONE", "奈良", "360", "山形", "370")])
    data["bschedule"] = [_sched(f"202612{d:02d}", "奈良", "山形") for d in range(6, 19)]       # 13試合
    t = next(t for t in entry_pages.teams(data) if t["key"] == "b360")
    sec = entry_pages._schedule_section(t, data)
    assert "この先の13試合" in sec and "このあとの3試合も見る" in sec and sec.count("<tr><td>") == 13
    assert entry_pages._schedule_section(t, {**data, "bschedule": []}) == ""                   # 日程が無ければ、見出しごと出さない


def test_soccer_team_schedule_comes_from_the_league_fixtures(ssite):
    h = _main(ssite, "/team/s001/") if (ssite / "team" / "s001").exists() else ""
    data = _data([_g("0441-20", "20261128", "J1リーグ", "鹿島", "1", "浦和", "3", sport="soccer")])
    data["fixtures"] = [{"date": "20270213", "tipoff": "13:00", "league": "J1リーグ", "section": "第21節", "home": "浦和", "away": "鹿島", "venue": "埼玉"},
                        {"date": "20270213", "tipoff": "13:00", "league": "J2リーグ", "section": "第21節", "home": "鹿島", "away": "浦和", "venue": "x"}]
    t = next(t for t in entry_pages.teams(data) if t["name"] == "鹿島")
    sec = entry_pages._schedule_section(t, data)
    assert sec.count("<tr><td>") == 1 and "2/13（土）<small>第21節</small>" in sec and "アウェイ<small>埼玉</small>" in sec and "Jリーグ公式サイトの日程" in sec
    assert "予想" not in h and "予想" not in sec                                              # 本文は「予報」


def test_window_keeps_five_rows_at_the_ends():
    rows = [{"i": i} for i in range(13)]
    assert [r["i"] for r in entry_pages._window(rows, 0)] == [0, 1, 2, 3, 4]
    assert [r["i"] for r in entry_pages._window(rows, 6)] == [4, 5, 6, 7, 8]
    assert [r["i"] for r in entry_pages._window(rows, 12)] == [8, 9, 10, 11, 12]
    assert [r["i"] for r in entry_pages._window(rows[:3], 1)] == [0, 1, 2]


def test_team_pages_show_the_standing_around_the_team(ssite):
    pages = [p for p in (ssite / "team").glob("*/index.html")]
    with_table = [p for p in pages if 'id="standing"' in p.read_text(encoding="utf-8")]
    assert with_table                                                                          # 記録のあるチームには順位表が出る
    for p in with_table:
        sec = re.search(r'<section class="sec" id="standing">.*?</section>', p.read_text(encoding="utf-8"), re.S).group(0)
        assert sec.count("<tr class=me>") == 1 and "の順位表" in sec and 1 <= sec.count("<tr") - 1 <= 5
