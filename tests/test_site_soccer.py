"""サイトにサッカーの試合が入ったときの表示（見本のサイトに、サッカーの試合・予報・結果を足して作る）。"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import forecast
import score
import sitekit
import soccer
from test_site import FIX, _article, _build_site, _ld_of

ROOT = Path(__file__).resolve().parents[1]


def _game(gid, date, tip, league, section, home, away, **kw):
    from datetime import datetime, timedelta
    from common import JST
    dl = (datetime.strptime(date + tip, "%Y%m%d%H:%M").replace(tzinfo=JST) - timedelta(minutes=10)).isoformat()
    return {"gid": gid, "hold": gid[:4], "commodity": gid[5:], "league": league, "section": section, "date": date, "tipoff": tip,
            "venue": "スタジアム", "home": home, "away": away, "home_tid": "001", "away_tid": "002", "deadline": dl,
            "home_full": home + "FC", "away_full": away + "FC", "sport": "soccer", **kw}


S_DONE = _game("0440-2A", "20261204", "19:00", "天皇杯", "", "G大阪", "浦和", home_tid="012", away_tid="022")
S_NEXT = _game("0441-20", "20261205", "14:00", "J1リーグ", "第18節", "柏", "福岡", home_tid="003", away_tid="035")
S_NOPRED = _game("0441-21", "20261205", "15:00", "J1リーグ", "第18節", "町田", "東京V", home_tid="045", away_tid="029")


def _pred(g, lh, la, at):
    p = {"gid": g["gid"], "date": g["date"], "league": g["league"], "home": g["home"], "away": g["away"], "phase": "前日夜",
         "lh": lh, "la": la, "summary": f"{g['home']}がやや上回る見込みだ。", "points": ["ホームで負けが少ない", "相手は得点が少ない"],
         "updates": [{"at": at, "text": "前日夜の予報"}], "made_by": "定期タスク"}
    return forecast.finalize(p, [], g)


def _hist():
    rows = [("h1", "20261121", "柏", 2, 0, "町田"), ("h2", "20261128", "福岡", 1, 1, "柏"), ("h3", "20261128", "G大阪", 0, 1, "浦和"),
            ("h4", "20261121", "福岡", 0, 2, "G大阪"), ("h5", "20261129", "東京V", 1, 0, "浦和")]
    return {k: {"date": d, "league": "J1リーグ", "section": "第17節", "home": h, "away": a, "home_score": hs, "away_score": as_, "status": "当せん"}
            for k, d, h, hs, as_, a in rows}


@pytest.fixture(scope="module")
def soccer_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("root")
    shutil.copytree(FIX, root, dirs_exist_ok=True)
    for g in (S_DONE, S_NEXT, S_NOPRED):
        f = root / "data/winner/games" / f"{g['date']}.json"
        cur = json.loads(f.read_text(encoding="utf-8"))
        cur[g["gid"]] = g
        f.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    for g, lh, la, at in ((S_DONE, 1.3, 1.2, "2026-12-03T21:20:00+09:00"), (S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")):
        d = root / "predictions" / g["date"]
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{g['gid']}.json").write_text(json.dumps(_pred(g, lh, la, at), ensure_ascii=False), encoding="utf-8")
    f = root / "data/winner/results.json"
    res = json.loads(f.read_text(encoding="utf-8"))
    res[S_DONE["gid"]] = {"gid": S_DONE["gid"], "home": "G大阪", "away": "浦和", "status": "当せん", "label": "引き分け 1-1",
                          "home_score": 1, "away_score": 1, "win_no": 16, "payout_yen": 1180, "sport": "soccer"}
    f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (root / "data/soccer").mkdir()
    (root / "data/soccer/hist.json").write_text(json.dumps(_hist(), ensure_ascii=False), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def ssite(tmp_path_factory, soccer_root):
    return _build_site(tmp_path_factory, root=soccer_root)


def _page(site, path):
    return (site / path.strip("/") / "index.html").read_text(encoding="utf-8")


def _main(site, path):
    return re.search(r"<main.*?</main>", _page(site, path), re.S).group(0)


# ---- 共通の部分 ----

def test_olabel_and_win_pct_by_sport():
    sp = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    assert sitekit.olabel(sp, 16, [], "柏", "福岡") == "引き分け 1-1"
    h, d, a = soccer.wdl(sp["probs"])
    assert sitekit.win_pct(sp, []) == (h, a) and sitekit.draw_pct(sp) == d
    from samples import OPTS, pred as bpred
    bp = forecast.finalize(bpred(), OPTS)
    assert sitekit.olabel(bp, 1, OPTS, "横浜BC", "島根") == "横浜BC勝利1～3点差" and sitekit.draw_pct(bp) is None


def test_lead_text_for_soccer_says_kickoff():
    sp = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    t = sitekit.lead_text(S_NEXT, sp, [])
    assert "14:00キックオフ（スタジアム）" in t and "ティップオフ" not in t and "が最も起きやすく" in t


def test_fav_stats_counts_soccer_by_win_draw_loss():
    sp = _pred(S_DONE, 0.6, 0.6, "2026-12-03T21:20:00+09:00")          # 引き分けがいちばん高い予報
    assert soccer.wdl(sp["probs"])[1] > max(soccer.wdl(sp["probs"])[0], soccer.wdl(sp["probs"])[2])
    row = {"gid": S_DONE["gid"], "status": "当せん", "home_score": 1, "away_score": 1, "sport": "soccer"}
    assert sitekit.fav_stats([row], {S_DONE["gid"]: sp}, []) == (1, 1)
    assert sitekit.fav_stats([dict(row, home_score=2)], {S_DONE["gid"]: sp}, []) == (0, 1)


def test_site_texts_name_both_sports_once_soccer_is_forecast(ssite, tmp_path_factory):
    top = _page(ssite, "/")
    assert "Jリーグ・Bリーグの全試合をAIが予報" in top and "<h1 class=\"top-title\">Jリーグ・Bリーグ全試合のスコア予報</h1>" in top
    assert "Jリーグ（J1〜J3）・天皇杯とBリーグ" in top
    plain = _page(_build_site(tmp_path_factory), "/")                  # サッカーの予報がまだ無いサイト
    assert "Bリーグの全試合をAIが予報" in plain and "サッカー（Jリーグ・天皇杯）は、次の試合から予報します" in plain


def test_top_lists_soccer_games_with_their_marks(ssite):
    m = _main(ssite, "/")
    row = re.search(r'<li class="nx"[^>]*>(?:(?!</li>).)*?柏.*?</li>', m, re.S).group(0)
    assert 'href="/game/0441-20/"' in row and "J1リーグ" in row and "◎" in row
    assert row.count("<i ") == 18                                      # 小さな図は18本
    assert re.search(r"柏勝利 \d-\d|引き分け \d-\d", row)
    assert "町田" in m and "予報待ち" in m
    assert "サッカーは、残りが引き分けの確率" in m


def test_day_page_groups_by_league_with_soccer_first(ssite):
    h = _page(ssite, "/day/20261205/")
    assert h.index("J1リーグ") < h.index("B.PREMIER")
    assert "いちばん起きやすいスコア" in h and "いちばん起きやすい点差" in h
    assert "<title>12月5日のJリーグ・Bリーグ予想（全3試合）｜スコア予報</title>" in h
    assert 'href="/game/0441-20/"' in h and "キックオフ" not in h
    d4 = _page(ssite, "/day/20261204/")
    assert "<title>12月4日の天皇杯・Bリーグ予想（全4試合）｜スコア予報</title>" in d4
    assert re.search(r"1-1 (◎的中|〇的中|▲的中|外れ)", d4)


def test_basket_game_page_links_to_soccer_games_of_the_same_day(ssite):
    others = re.search(r'<section class="sec others">.*?</section>', _article(ssite, "0441-51"), re.S).group(0)
    assert 'href="/game/0441-20/"' in others and "柏 vs 福岡" in others and "町田 vs 東京V" in others


def test_vs_game_data_and_buttons_leave_out_soccer(tmp_path_factory, soccer_root):
    import config
    old = config.VS_API
    config.VS_API = "https://vs.example.test"
    try:
        out = _build_site(tmp_path_factory, root=soccer_root)
    finally:
        config.VS_API = old
    day = json.loads((out / "vsgame/20261205.json").read_text(encoding="utf-8"))
    gids = {g["gid"] for g in day["games"]} if isinstance(day.get("games"), list) else set(day.get("games", {}))
    assert "0441-51" in gids and "0441-20" not in gids
    assert "data-vs" in _article(out, "0441-51") and "data-vs" not in _article(out, "0441-20")


def test_results_page_breaks_down_by_sport_and_league(ssite):
    m = _main(ssite, "/results/")
    assert "<h2>競技別</h2>" in m and "サッカー" in m and "バスケ" in m
    lg = re.search(r"<h2>リーグ別</h2>.*?</table>", m, re.S).group(0)
    assert "天皇杯" in lg and "B.PREMIER" in lg and lg.index("天皇杯") < lg.index("B.PREMIER")
    assert "1-1 引き分け</td>" in m and "勝敗の的中" in m           # 結果の欄は、スコアを2回書かない
    rows = score.read_ledger(ssite / "results.csv")
    assert {r["sport"] for r in rows} == {"soccer", "basket"}


def test_feed_and_sitemap_include_the_soccer_game(ssite):
    feed = (ssite / "feed.xml").read_text(encoding="utf-8")
    assert "/game/0441-20/" in feed and "柏 対 福岡" in feed
    assert "/game/0441-20/" in (ssite / "sitemap.xml").read_text(encoding="utf-8")


def test_smoke_check_passes_with_soccer_pages(ssite):
    r = subprocess.run([sys.executable, str(ROOT / "tests/site_smoke.py"), str(ssite)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-800:]


# ---- サッカーの試合ページ ----

def test_soccer_game_page_shows_the_18_outcomes_in_three_groups(ssite):
    a = _article(ssite, "0441-20")
    assert '<h1 class="match"><span class="t-home">柏</span>' in a and "柏FC（ホーム）対 福岡FC（アウェイ）" in a
    assert "J1リーグ 第18節" in a and "14:00キックオフ" in a
    fc = re.search(r'<div class="sfc".*?</div>\s*</div>\s*</div>', a, re.S).group(0)
    assert fc.count('class="sfc-row') == 18
    assert [fc.index(w) for w in ("柏の勝ち", "引き分け", "福岡の勝ち")] == sorted(fc.index(w) for w in ("柏の勝ち", "引き分け", "福岡の勝ち"))
    assert "4点〜" in fc and "3-3〜" in fc and "スコアはホーム−アウェイの順" in a
    marks = re.search(r'<ul class="marks">.*?</ul>', a, re.S).group(0)
    assert marks.count("<li>") == 3 and "◎" in marks
    assert "18通りの確率を表で見る" in a and "16通り" not in a


def test_soccer_game_page_says_win_draw_loss_and_ten_thousand_games(ssite):
    a = _article(ssite, "0441-20")
    h, d, aw = soccer.wdl(_pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")["probs"])
    sim = re.search(r'<section class="sec sim">.*?</section>', a, re.S).group(0)
    assert f"柏の勝ち {h * 100:,}回（{h}%）" in sim and f"引き分け {d * 100:,}回（{d}%）" in sim and f"福岡の勝ち {aw * 100:,}回（{aw}%）" in sim
    assert "この試合を1万回くり返したら" in sim and sim.count("<i ") == 100
    assert "延長戦" not in a and "点差" not in sim and "点差を選ぶ" not in a


def test_soccer_game_page_shows_form_from_the_history(ssite):
    a = _article(ssite, "0441-20")
    assert "<h2>チームの調子</h2>" in a and "1勝1分0敗" in a                    # 柏：2-0 町田、1-1 福岡
    assert "直近5試合" in a and "11/28 △ 1-1 福岡（アウェイ）" in a and "11/21 ○ 2-0 町田（ホーム）" in a
    assert "くじ公式のくじ結果（90分のスコア）から" in a
    assert "Bリーグ公式" not in a and "play-court" not in a                      # バスケの材料とシミュレーションは出さない


def test_soccer_game_page_head_and_structured_data(ssite):
    h = _page(ssite, "/game/0441-20/")
    assert "<title>柏 対 福岡の予想（12月5日・J1リーグ）スコアの確率｜スコア予報</title>" in h
    desc = re.search(r'<meta name="description" content="([^"]*)"', h).group(1)
    assert "勝つ確率は柏" in desc and "引き分け" in desc and "いちばん起きやすいスコアは「" in desc
    ev = _ld_of(ssite, "/game/0441-20/", "SportsEvent")[0]
    assert ev["sport"] == "Soccer" and ev["startDate"] == "2026-12-05T14:00:00+09:00" and ev["homeTeam"]["name"] == "柏FC"
    assert 'property="og:image" content="https://www.scoreyoho.com/og/default.png"' in h


def test_finished_soccer_game_shows_the_result(ssite):
    a = _article(ssite, "0440-2A")
    assert "1-1" in a and "引き分け 1-1" in a and "1,180円" in a
    res = re.search(r'<section class="sec result[^"]*">.*?</section>', a, re.S).group(0)
    assert "1-1　引き分け　" in res and "引き分け 1-1" not in res


@pytest.mark.parametrize("no, want", [(16, "引き分け"), ("3", "柏勝利"), (7, "柏勝利（4得点以上）"), (12, "福岡勝利"),
                                      (14, "福岡勝利（4得点以上）"), (18, "引き分け（3-3以上）")])
def test_won_text_for_soccer_does_not_repeat_the_score(no, want):
    row = {"sport": "soccer", "home": "柏", "away": "福岡", "win_no": no, "label": soccer.label(int(no), "柏", "福岡")}
    assert sitekit.won_text(row) == want


def test_won_text_for_basket_is_the_label():
    assert sitekit.won_text({"home": "横浜BC", "away": "島根", "win_no": "1", "label": "横浜BC勝利1～3点差"}) == "横浜BC勝利1～3点差"


def test_about_page_explains_the_soccer_method(ssite):
    m = _main(ssite, "/about/")
    assert "<h2>サッカーの予報</h2>" in m and "18通り" in m and "ポアソン分布" in m and "90分" in m
    assert "くじ公式サイトのくじ結果" in m


# ---- サッカーのシミュレーションの欄 ----

def _play_data(site, gid):
    a = _article(site, gid)
    sec = re.search(r'<section class="sec play" id="play" data-sim="soccer">.*?</section>', a, re.S).group(0)
    return sec, json.loads(re.search(r'<script type="application/json" class="play-data">(.*?)</script>', sec, re.S).group(1).replace("<\\/", "</"))


def test_soccer_game_page_has_the_simulation_with_its_data(ssite):
    sec, d = _play_data(ssite, "0441-20")
    p = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    assert (d["home"], d["away"], d["lh"], d["la"], d["result"]) == ("柏", "福岡", 1.6, 0.9, None)
    assert d["probs"] == p["probs"] and d["marks"] == p["marks"]
    assert d["labels"] == [soccer.label(no, "柏", "福岡") for no in range(1, 19)]
    assert "<h2>この試合をシミュレーションで見る</h2>" in sec and "抽選した1つの例で、実際の試合の結果ではない" in sec
    assert re.search(r'<script src="/soccersim\.js\?v=[0-9a-f]+" defer></script>', sec) and "gamesim.js" not in _article(ssite, "0441-20")
    assert '<div class="play-root"></div>' in sec and "<noscript>" in sec
    assert (ssite / "soccersim.js").exists()


def test_finished_soccer_game_passes_the_real_result_to_the_simulation(ssite):
    _, d = _play_data(ssite, "0440-2A")
    assert d["result"] == {"home": 1, "away": 1, "no": 16}


def test_basket_game_page_keeps_its_own_simulation(ssite):
    a = _article(ssite, "0441-51")
    assert "gamesim.js" in a and "soccersim.js" not in a and 'data-sim="soccer"' not in a


def test_simulation_data_cannot_close_the_script(ssite):
    import soccer_pages
    g = dict(S_NEXT, home="</script><b>x", away="福岡")
    html = soccer_pages.play_section(g, _pred(g, 1.6, 0.9, "2026-12-04T21:20:00+09:00"), None, "abc")
    assert "</script><b>x" not in html and html.count("</script>") == 2


# ---- 選手の埋め込み ----

NOTE_PLAYERS = "選手名は登録選手から選んだもので、実際の出場やプレーを表すものではない。"


def _soccer_players(name="選手"):
    mk = lambda t, i: {"n": f"{t}{name}{i}", "s": f"{t}{name}{i}", "pos": "GK" if i == 0 else "MF"}
    return {"home": [mk("柏", i) for i in range(11)], "away": [mk("福", i) for i in range(11)]}


def test_soccer_play_section_embeds_players_and_note():
    import soccer_pages
    p = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    html = soccer_pages.play_section(S_NEXT, p, None, "abc", _soccer_players())
    d = json.loads(re.search(r'class="play-data">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    assert len(d["players"]["home"]) == 11 and len(d["players"]["away"]) == 11
    assert NOTE_PLAYERS in html and "丸は選手の位置のめやす。" in html and "実在の選手を表すものではない" not in html
    assert html.count('<div class="play-roster">') == 1 and "福選手10" in html


def test_soccer_play_section_unchanged_without_players():
    import soccer_pages
    p = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    html = soccer_pages.play_section(S_NEXT, p, None, "abc")
    assert html == soccer_pages.play_section(S_NEXT, p, None, "abc", None)
    assert '"players"' not in html and NOTE_PLAYERS not in html and "play-roster" not in html
    assert "丸は選手の位置のめやすで、実在の選手を表すものではない。" in html


def test_soccer_player_names_are_escaped():
    import soccer_pages
    p = _pred(S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")
    html = soccer_pages.play_section(S_NEXT, p, None, "abc", _soccer_players('A"</script><b>x'))
    assert html.count("</script>") == 2 and "&lt;b&gt;" in html and "<b>x" not in re.sub(r'<script type="application/json".*?</script>', "", html, flags=re.S)
