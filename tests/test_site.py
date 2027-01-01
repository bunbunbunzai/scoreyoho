import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

import build
import preview_pages
import config
import forecast
import sitekit
from common import JST
from samples import GAME, OPTS

FIX = Path(__file__).resolve().parent / "fixtures" / "site"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """fixtures/site で build.main() を走らせた出力（今は 2026-12-05 10:00。成績は 12月1日から数える）。"""
    return _build_site(tmp_path_factory)


@pytest.fixture(scope="module")
def site_vs(tmp_path_factory):
    """同じ出力を、「AI vs あなた」のサーバーの URL（VS_API）を入れて作ったもの。"""
    old = config.VS_API
    config.VS_API = "https://vs.example.test"
    try:
        return _build_site(tmp_path_factory)
    finally:
        config.VS_API = old


def _build_site(tmp_path_factory, now="2026-12-05T10:00", root=None):
    import imgutil
    out = tmp_path_factory.mktemp("site")
    old, old_from, old_cache = os.environ.get("NOW_JST"), config.STATS_FROM, imgutil.CACHE
    os.environ["NOW_JST"] = now
    config.STATS_FROM = "20261201"
    imgutil.CACHE = tmp_path_factory.mktemp("imgcache")     # 画像の作り置きをリポジトリに置かない
    try:
        build.main(root=root or FIX, out=out)
    finally:
        config.STATS_FROM, imgutil.CACHE = old_from, old_cache
        if old is None:
            os.environ.pop("NOW_JST", None)
        else:
            os.environ["NOW_JST"] = old
    return out


# ---- 小さな関数 ----

def test_fmt_md_and_roi_text():
    assert sitekit.fmt_md("20261204") == "12月4日（金）"
    assert sitekit.roi_text(600, 760) == "126.7%" and sitekit.roi_text(0, 0) == "—"


ROW = {"status": "当せん", "win_no": 1, "label": "横浜BC勝利1～3点差", "home_score": 80, "away_score": 78, "payout_yen": 1040,
       "est": 0, "honmei": 1, "taikou": 4, "tanana": 9}


def test_result_line_variants():
    assert sitekit.result_line(None, False) == "試合前" and sitekit.result_line(None, True) == "結果待ち"
    assert sitekit.result_line(dict(ROW, status="不成立"), True) == "不成立（試合中止）"
    assert sitekit.result_line(ROW, True) == "80-78　横浜BC勝利1～3点差　◎的中（◎〇▲を各200円：購入600円・払戻1,040円）"
    assert sitekit.result_line(dict(ROW, win_no=9), True).endswith("▲的中（◎〇▲を各200円：購入600円・払戻1,040円）")
    assert "外れ（◎〇▲を各200円：購入600円・払戻0円）" in sitekit.result_line(dict(ROW, win_no=12), True)
    assert sitekit.result_line(dict(ROW, est=1), True).endswith("※払戻は推定")


def test_lead_text():
    import json
    from samples import GAME, OPTS
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    assert sitekit.lead_text(GAME, pred, OPTS) == ("横浜BCが3点ほど上回る見込み。勝つ確率は横浜BC 59%・島根 41%。"
                                                  "いちばん起きやすい点差は「横浜BC勝利1～3点差」（12%）。（12月4日（金）19:05ティップオフ・横浜BT）")
    assert sitekit.pick_text(GAME, dict(pred, mu=0.4)) == "ほぼ五分の見込み。"
    assert sitekit.pick_text(GAME, dict(pred, mu=-7.5)).startswith(GAME["away"] + "が8点ほど")


# ---- できたページ ----

def test_footer_has_required_notes(site):     # site：fixtures/site で build.main() を走らせた出力
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert config.FOOT_TM in t and config.FOOT_AGE in t and config.HELP_URL in t


def test_no_deep_links_to_official(site):
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert "store.toto-dream.com" not in t and not re.search(r'href="https://www\.toto-dream\.com/[^"]', t)


def test_header_has_no_product_names(site):
    head = re.search(r"<header.*?</header>", (site / "index.html").read_text(), re.S).group(0)
    assert not re.search("WINNER|toto|BIG|DUNK|スポーツくじ", head)


def test_game_page_shows_forecast_and_result(site):
    t = (site / "game/0440-51/index.html").read_text()
    assert "スコア予報" in t and "見立て" in t and "◎的中" in t and "払戻1,040円" in t


def test_game_page_cancelled(site):
    assert "不成立（試合中止）" in (site / "game/0440-52/index.html").read_text()


def test_day_page_no_forecast(site):
    assert "予報なし" in (site / "day/20261204/index.html").read_text()
    t = (site / "game/0440-53/index.html").read_text()              # 予報の出ないまま締切を過ぎた試合：ページは残し、検索からは外す（監査 L6）
    assert "締切までに出せなかった" in t and 'name="robots" content="noindex"' in t and "21時台" not in t and "で買えます" not in t
    assert "/game/0440-53/" not in (site / "sitemap.xml").read_text()


def test_no_odds_or_votes_shown(site):         # fixtures の odds に入れた 26.1 と、投票率の「44 %」
    t = (site / "game/0440-51/index.html").read_text()
    assert "26.1" not in t and "投票率" not in t


# ---- トップ・答え合わせ・説明ページ・サイトマップ（Task 14） ----

def test_next_day():
    gb = {"20261204": [{"deadline": "2026-12-04T18:55:00+09:00"}], "20261205": [{"deadline": "2026-12-05T11:55:00+09:00"}]}
    assert sitekit.next_day(gb, datetime(2026, 12, 3, 22, 0, tzinfo=JST)) == "20261204"
    assert sitekit.next_day(gb, datetime(2026, 12, 4, 19, 0, tzinfo=JST)) == "20261205"
    assert sitekit.next_day(gb, datetime(2026, 12, 6, 9, 0, tzinfo=JST)) is None


def test_day_word():
    now = datetime(2026, 12, 4, 19, 0, tzinfo=JST)
    assert sitekit.day_word("20261204", now) == "今日"
    assert sitekit.day_word("20261205", now) == "明日"
    assert sitekit.day_word("20261208", now) == "次の試合日"


def test_dir_stats(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.html").write_text("abc")
    (tmp_path / "y.txt").write_text("hello")
    assert sitekit.dir_stats(tmp_path) == {"bytes": 8, "files": 2}


def test_top_shows_next_day(site):     # NOW 2026-12-05T10:00 → 20261205 の 0441-51（予報あり）
    assert "/game/0441-51/" in (site / "index.html").read_text()


def test_top_waits_for_forecast():
    late = dict(GAME, gid="0440-52", tipoff="19:35", deadline="2026-12-04T19:25:00+09:00")
    data = {"games": {"20261204": {"0440-51": GAME, "0440-52": late}}, "preds": {}, "ledger": {}, "options": OPTS}
    before = build.top_next(dict(data, now=datetime(2026, 12, 3, 19, 0, tzinfo=JST)))   # 前の日の夜：まだ予報が無い
    assert "予報は前日の夜（21時台）に出します。" in before and 'href="/game/0440-51/"' in before and "data-confpick" not in before
    same_day = build.top_next(dict(data, now=datetime(2026, 12, 4, 19, 0, tzinfo=JST)))  # 当日：締切を過ぎた試合は「予報なし」
    assert "予報なし" in same_day and "予報待ち" in same_day and "前日の夜" not in same_day


def test_results_page_counts_cancelled(site):
    assert "不成立" in (site / "results/index.html").read_text()


def test_results_and_strategy_numbers(site):   # fixtures の成績：◎的中1試合（購入600円・払戻1,040円）と不成立1試合
    r = (site / "results/index.html").read_text()
    assert "173.3%" in r and "不成立（試合中止）は1試合" in r and "/game/0440-51/" in r
    s = (site / "strategy/index.html").read_text()
    assert "520.0%" in s and "260.0%" in s and "173.3%" in s


def test_sitemap_lists_game_pages(site):
    t = (site / "sitemap.xml").read_text()
    assert f"{config.BASE_URL}/game/0440-51/" in t and "/game/0440-53/" not in t


def test_noindex_pages_left_out_of_sitemap(site):
    t = (site / "sitemap.xml").read_text()
    ET.fromstring(t)
    assert 'name="robots" content="noindex"' in (site / "404.html").read_text() and "/404.html" not in t
    assert f"<loc>{config.BASE_URL}/about/</loc>" in t


def test_feed_robots_and_build_stats(site):
    items = ET.parse(site / "feed.xml").getroot().findall("./channel/item")
    assert items[0].findtext("link") == f"{config.BASE_URL}/game/0441-51/"
    assert f"Sitemap: {config.BASE_URL}/sitemap.xml" in (site / "robots.txt").read_text()
    st = json.loads((site / "build-stats.json").read_text())
    assert set(st) == {"bytes", "files", "built"} and st["files"] > 5


def test_info_pages_exist(site):
    for p in ("about", "strategy", "operator", "privacy", "contact"):
        assert (site / p / "index.html").exists()
    contact = (site / "contact/index.html").read_text()
    assert "ダイレクトメッセージ" in contact and f'href="mailto:{config.CONTACT_MAIL}"' in contact and "@" in config.CONTACT_MAIL


# ---- 共有画像・IndexNow・サイトの点検（Task 15） ----

SMOKE = str(Path(__file__).resolve().parent / "site_smoke.py")


def test_og_image_size(site):
    from PIL import Image
    assert Image.open(site / "og/game/0441-51.png").size == (1200, 630)
    assert Image.open(site / "og/default.png").size == (1200, 630)
    assert 'content="https://www.scoreyoho.com/og/game/0441-51.png"' in (site / "game/0441-51/index.html").read_text()


def test_page_og_images(site):       # 主なページには専用の共有画像。トップはサイト共通の画像
    from PIL import Image
    assert 'property="og:image" content="https://www.scoreyoho.com/og/default.png"' in (site / "index.html").read_text()
    for page_path, img in (("results", "og/page/results.png"), ("teams", "og/page/teams.png")):
        assert f'property="og:image" content="https://www.scoreyoho.com/{img}"' in (site / page_path / "index.html").read_text()
        assert Image.open(site / img).size == (1200, 630)
    for f in (site / "og" / "page").glob("*.png"):
        assert Image.open(f).size == (1200, 630), f


def test_page_og_title_and_file(tmp_path, monkeypatch):      # 題の終わりの（…）はひとことへ。ファイル名はパスから
    monkeypatch.setattr(build, "OUT", tmp_path)
    seen = {}
    monkeypatch.setattr(build.og, "page_image", lambda out, label, title, **kw: seen.update(out=out, label=label, title=title, **kw))
    assert build.page_og("/season/b-premier/", "順位予想（毎日更新）｜スコア予報", "順位予報") == "/og/page/season-b-premier.png"
    assert seen["title"] == "順位予想" and seen["sub"] == "毎日更新" and seen["label"] == "順位予報"
    assert seen["out"] == tmp_path / "og/page/season-b-premier.png"
    build.page_og("/x/", "長い題｜スコア予報", head="短い題", sub="ひとこと")
    assert seen["title"] == "短い題" and seen["sub"] == "ひとこと"


def test_old_game_uses_site_image(tmp_path, monkeypatch):     # 試合日から OG_DAYS 日を過ぎた試合はサイト共通の画像
    monkeypatch.setattr(build, "OUT", tmp_path)
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    data = {"preds": {"0440-51": pred}, "ledger": {}, "options": OPTS, "now": datetime(2027, 1, 4, 10, 0, tzinfo=JST)}
    assert build.og_path(GAME, data) == "/og/default.png" and not (tmp_path / "og").exists()


def test_indexnow_state_and_key(site):
    state = json.loads((site / "indexnow-state.json").read_text())
    assert "/game/0441-51/" in state and "/404.html" not in state
    key = (Path(build.SITE) / "indexnow_key.txt").read_text().strip()
    assert re.fullmatch(r"[0-9a-f]{32}", key) and (site / f"{key}.txt").read_text() == key


def test_indexnow_changed_paths():
    import indexnow
    assert indexnow.HOST == config.DOMAIN
    assert indexnow.changed_paths({"/a/": "1", "/b/": "2"}, {"/a/": "1", "/b/": "1"}) == ["/b/"]
    assert indexnow.changed_paths({"/a/": "1"}, None) == ["/a/"]


def test_smoke_passes(site):
    assert subprocess.run([sys.executable, SMOKE, str(site)]).returncode == 0


def test_smoke_finds_problems(tmp_path):
    (tmp_path / "index.html").write_text('<html><head><script type="application/ld+json">{"a": </script></head>'
                                         "<body><header>WINNER</header></body></html>", encoding="utf-8")
    r = subprocess.run([sys.executable, SMOKE, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1
    for word in ("title", "description", "canonical", "商品名", "sitemap.xml", "feed.xml", "build-stats.json", "JSON-LD が読めない"):
        assert word in r.stdout


def test_indexnow_waits_until_key_is_served(tmp_path, monkeypatch):
    """独自ドメインの設定前など、鍵のファイルがまだ見えないときは送らず、知らせた記録も進めない（次の回に回す）。"""
    import indexnow
    for name, file in (("LIST", "list.json"), ("SENT", "sent.json"), ("STATE", "state.json")):
        monkeypatch.setattr(indexnow, name, tmp_path / file)
    (tmp_path / "list.json").write_text('["/"]')
    (tmp_path / "state.json").write_text('{"/": "x"}')
    monkeypatch.setattr(indexnow, "key_served", lambda key: False)
    monkeypatch.setattr(indexnow, "post", lambda urls, key: pytest.fail("送ってはいけない"))
    assert indexnow.send() == 1 and not (tmp_path / "sent.json").exists()


def test_day_row_waiting_vs_no_forecast():
    """予報がまだ無い試合は、締切前は「予報待ち」、締切後は「予報なし」。予報の無い試合の結果の欄は「—」（レビュー M1）。"""
    data = {"preds": {}, "ledger": {}, "options": OPTS}
    before = build.game_cells(GAME, dict(data, now=datetime(2026, 12, 4, 9, 0, tzinfo=JST)))
    after = build.game_cells(GAME, dict(data, now=datetime(2026, 12, 4, 20, 0, tzinfo=JST)))
    assert "予報待ち" in before and "予報なし" not in before
    assert "予報なし" in after and "結果待ち" not in after


def test_about_page_states_confidence_rule(site):
    """予報の方法のページの読みやすさ（もとの自信度）の区切りは、forecast.py の値から書く（コードと説明がずれないように）。"""
    import forecast
    t = (site / "about/index.html").read_text()
    assert (f"晴れは{forecast.CONF_A}%以上、晴れときどきくもりは{forecast.CONF_B}～{forecast.CONF_A - 1}%、"
            f"くもりは{forecast.CONF_B - 1}%以下") in t
    assert "差が0.20未満なら晴れ、0.40未満なら晴れときどきくもり" in t and "点差の帯ごとに確率を補正する" in t   # サッカーの決め方と、帯の補正
    assert "晴れがA、晴れときどきくもりがB、くもりがCにあたる" in t                                 # CSV は A・B・C のままなので対応を書く


def test_confidence_note_and_split_by_formula():
    """試合ページの自信度の一言は、競技と式の版で変える。成績は、いまの式の予報と前の式の予報に分ける。"""
    assert "得点の見込みの差" in sitekit.conf_note({"sport": "soccer", "model": 2}) and "晴れがいちばん" in sitekit.conf_note({})
    assert "確率の合計" in sitekit.conf_note({"sport": "soccer"}) and "確率の合計" in sitekit.conf_note({"model": 2})
    rows = [{"gid": "a"}, {"gid": "b"}, {"gid": "c"}, {"gid": "d"}]
    parts = sitekit.split_by_model(rows, {"a": {"model": 2}, "b": {}, "d": {"model": 4}})
    assert [(k[:4], [r["gid"] for r in v]) for k, v in parts] == [("いまの式", ["d"]), ("2026", ["a"]), ("前の式（", ["b", "c"])]
    assert parts[0][0] == "いまの式（2026年12月27日の試合から）" and "12月13日からの式" in parts[1][0]
    assert [k[:3] for k, _ in sitekit.split_by_model(rows[1:], {})] == ["前の式"]


# ---- 「この試合を1万回くり返したら」（2026-12-04 の計画） ----

def test_sim_counts():                                     # fixtures の 0441-51（神戸 vs A千葉、mu −8・sigma 11）
    pred = json.loads((FIX / "predictions/20261205/0441-51.json").read_text(encoding="utf-8"))
    opts = json.loads((FIX / "data/winner/basket_options.json").read_text(encoding="utf-8"))
    assert sitekit.sim_counts(pred, opts) == {"home": 2300, "away": 7700, "close": 2000, "big": 5000, "ot": 280}


def test_sim_counts_extreme():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    c = sitekit.sim_counts(pred, OPTS)
    assert (c["home"], c["away"], c["home"] + c["away"], c["ot"]) == (0, 10000, 10000, 0)


def test_tie_prob():
    import forecast
    assert round(forecast.tie_prob(0.0, 12.0), 4) == 0.0332


def _sim(html: str) -> str:
    return re.search(r'<section class="sec sim">.*?</section>', html, re.S).group(0)


def test_game_page_has_simulation(site):
    s = _sim((site / "game/0441-51/index.html").read_text())
    assert "この試合を1万回くり返したら" in s and "神戸の勝ち 2,300回（23%）" in s and "A千葉の勝ち 7,700回（77%）" in s
    assert "3点差以内の接戦 2,000回" in s and "（うち延長戦 約280回）" in s and "10点差以上 5,000回" in s
    assert s.count('<i class="h">') == 23 and s.count('<i class="a">') == 77


def test_sim_section_dots():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    s = build.sim_section(dict(GAME, home="A<B"), pred, OPTS)
    assert s.count('<i class="h">') == 0 and s.count('<i class="a">') == 100 and "A&lt;B" in s and "A<B" not in s


def test_sim_section_without_overtime():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    assert "延長戦" not in build.sim_section(GAME, pred, OPTS)


def test_sim_counts_overtime_within_close():
    """延長戦は接戦（3点差以内）のうちの数なので、接戦より多くしない（大差の予報で「接戦 0回（うち延長戦 約10回）」と出ていた）。"""
    import forecast
    pred = forecast.finalize({"mu": 24.0, "sigma": 8.0}, OPTS)
    c = sitekit.sim_counts(pred, OPTS)
    assert (c["close"], c["ot"]) == (0, 0) and "延長戦" not in build.sim_section(GAME, pred, OPTS)
    for mu in range(-40, 41, 2):
        for sigma in (8.0, 11.0, 14.0, 17.0):
            c = sitekit.sim_counts(forecast.finalize({"mu": float(mu), "sigma": sigma}, OPTS), OPTS)
            assert c["ot"] <= c["close"] and c["home"] + c["away"] == 10000


# ---- 一覧の勝つ確率・題名の「予想」・直近の試合（2026-12-04 の計画） ----

def test_win_pct():
    opts = json.loads((FIX / "data/winner/basket_options.json").read_text(encoding="utf-8"))
    p51 = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    p41 = json.loads((FIX / "predictions/20261205/0441-51.json").read_text(encoding="utf-8"))
    assert sitekit.win_pct(p51, opts) == (59, 41) and sitekit.win_pct(p41, opts) == (23, 77)


def test_match_html_escapes_and_skips_without_forecast():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30]}
    h = build.match_html(dict(GAME, home="A<B"), pred, OPTS)
    assert '<b class="wp h">0%</b>' in h and '<b class="wp a">100%</b>' in h and "A&lt;B" in h and "A<B" not in h
    assert "wp" not in build.match_html(GAME, None, OPTS)


def test_top_and_day_show_win_pct(site):
    top = (site / "index.html").read_text()
    assert '<span class="t-home">神戸</span>' in top and '<span class="t-away">A千葉</span>' in top     # トップは試合カード（名前の下に勝つ確率の帯）
    assert '<b class="wp h">23<small>%</small></b><span>勝つ確率</span><b class="wp a">77<small>%</small></b>' in top
    assert '<i class="h" style="flex:23"></i><i class="a" style="flex:77"></i>' in top
    day = (site / "day/20261204/index.html").read_text()
    assert '<b class="wp h">59%</b>' in day and '<b class="wp a">41%</b>' in day
    assert day.count('class="wp h"') == 2                 # 0440-53 は予報なし（名前だけ）
    assert "チーム名の横の%は、予報での勝つ確率。" in day


def test_top_without_forecast_has_no_win_pct():
    data = {"games": {"20261204": {"0440-51": GAME}}, "preds": {}, "ledger": {}, "options": OPTS,
            "now": datetime(2026, 12, 3, 19, 0, tzinfo=JST)}
    t = build.top_next(data)
    assert "wp" not in t and "勝つ確率" not in t


def test_titles_use_yosou(site):
    game = (site / "game/0440-51/index.html").read_text()
    assert "<title>横浜ビー・コルセアーズ 対 島根スサノオマジックの予想と結果 80-78（12月4日・B.PREMIER）｜スコア予報</title>" in game
    assert "<h2>スコア予報</h2>" in game                      # 見出しは「予報」のまま
    day = (site / "day/20261204/index.html").read_text()
    assert "<title>2026年12月4日のBリーグ予想（全3試合）｜スコア予報</title>" in day and "全3試合のAI予想と結果。" in day
    assert "<title>スコア予報｜Bリーグ全試合の点差をAIが予想</title>" in (site / "index.html").read_text()
    assert "<title>横浜ビー・コルセアーズ 対 島根スサノオマジックの予想（12月4日・B.PREMIER）点差の確率</title>" in (site / "feed.xml").read_text()


def test_game_description_has_win_pct(site):
    t = (site / "game/0440-51/index.html").read_text()
    d = re.search(r'<meta name="description" content="([^"]*)"', t).group(1)
    assert d == "12月4日 19:05、B.PREMIER 横浜BC vs 島根のAI予想と結果。結果は80-78（横浜BC勝利1～3点差）。予想では、横浜BCが3点ほど上回る見込み。勝つ確率は横浜BC 59%・島根 41%。いちばん起きやすい点差は「横浜BC勝利1～3点差」（12%）。"


def test_game_page_recent_games(site):            # fixtures の bleague：横浜BC と島根の11月の5試合
    t = (site / "game/0440-51/index.html").read_text()
    assert "<h3>直近5試合（この試合の前まで）</h3>" in t and "<h3>今季の対戦</h3>" in t
    yb = ["<li>11/29 ○ 85-80 島根（ホーム）</li>", "<li>11/22 ○ 75-70 B（アウェイ）</li>", "<li>11/21 ○ 80-70 A（ホーム）</li>"]
    assert t.index(yb[0]) < t.index(yb[1]) < t.index(yb[2])
    assert "<li>11/29 ● 80-85 横浜BC（アウェイ）</li>" in t and "<li>11/22 ● 70-88 D（アウェイ）</li>" in t
    assert "<li>11/29 横浜BC 85-80 島根（横浜BCのホーム）</li>" in t


def test_game_page_recent_games_empty(site):      # 0441-51 の神戸・A千葉は fixtures に試合が無い
    t = (site / "game/0441-51/index.html").read_text()
    assert t.count("今季の試合はまだ無い。") == 2 and "11/29までの結果に、今季の対戦は無い。" in t


def test_recent_html_edges():
    fin = lambda d, h, a, hs, as_: {"date": d, "tipoff": "15:05", "home": h, "away": a,  # noqa: E731
                                    "home_score": hs, "away_score": as_, "state": "FINAL"}
    bg = [fin("20261128", "島根", "A<B", 90, 80),      # 前の対戦は相手（島根）のホーム
          fin("20261204", "A<B", "島根", 70, 60)]      # この試合と同じ日の記録は入れない
    h = build.recent_html(dict(GAME, home="A<B", date="20261204"), bg)
    assert "<li>11/28 島根 90-80 A&lt;B（島根のホーム）</li>" in h
    assert "<li>11/28 ● 80-90 島根（アウェイ）</li>" in h and "<li>11/28 ○ 90-80 A&lt;B（ホーム）</li>" in h
    assert "12/4" not in h and "A<B" not in h


def test_recent_columns_do_not_style_results_table(site):
    """直近の試合の2列の入れ物は、答え合わせの「直近50試合」の表（table.tbl.recent）と別の名前にする（最終レビュー #1）。"""
    css = (build.ASSETS / "style.css").read_text(encoding="utf-8")
    assert not re.search(r"(^|[\s,}])\.recent\b", css)
    assert '<div class="rc-cols">' in (site / "game/0440-51/index.html").read_text()


def test_recent_html_states_data_cutoff():
    """土曜の夜に作る日曜の試合ページは、土曜の結果をまだ取り込んでいないことがある。
    「初めての対戦」と言い切らず、いつまでの結果かを書く（最終レビュー #2）。"""
    fin = lambda d, h, a, hs, as_: {"date": d, "tipoff": "15:05", "home": h, "away": a,  # noqa: E731
                                    "home_score": hs, "away_score": as_, "state": "FINAL"}
    h = build.recent_html(dict(GAME, date="20261206"), [fin("20261128", "島根", "C", 90, 80)])
    assert "Bリーグ公式の試合結果から（11/28の試合まで）。" in h and "11/28までの結果に、今季の対戦は無い。" in h
    assert "初めての対戦" not in h
    assert "今季の対戦は無い。" in build.recent_html(GAME, [])      # 結果がまだ1つも無いとき


def test_game_page_form_note_states_cutoff(site):
    t = (site / "game/0440-51/index.html").read_text()
    assert "Bリーグ公式の試合結果から（11/29の試合まで）。" in t and "この試合の前日まで" not in t


# ---- AI vs あなた（2026-12-04 の計画）：サイトが公開するデータ /vsgame/ ----

def test_vsgame_day_file(site):                     # fixtures：12/4 は 0440-51（当せん）・0440-52（不成立）・0440-53（予報なし）
    d = json.loads((site / "vsgame/20261204.json").read_text())
    g = d["games"]
    assert set(g) == {"0440-51", "0440-52"} and d["date"] == "20261204"
    assert g["0440-51"]["ai"] == 1 and g["0440-51"]["sport"] == "basket" and g["0440-51"]["deadline"] == "2026-12-04T18:55:00+09:00"
    assert g["0440-51"]["result"] == {"status": "当せん", "win_no": 1, "payout_yen": 1040, "margin": 2, "est": 0}
    assert g["0440-52"]["result"]["status"] == "不成立" and g["0440-52"]["result"]["win_no"] is None


def test_vsgame_index_and_no_odds(site):
    idx = json.loads((site / "vsgame/index.json").read_text())["days"]
    assert set(idx) == {"20261204", "20261205"} and all(len(v) == 12 for v in idx.values())
    t = (site / "vsgame/20261204.json").read_text()
    assert "26.1" not in t and "投票" not in t and "odds" not in t
    assert "/vsgame/" not in (site / "sitemap.xml").read_text()



# ---- AI vs あなた（2026-12-04 の計画）：画面 ----

def test_vs_absent_without_api(site):
    for f in site.rglob("*.html"):
        h = f.read_text()
        assert "vs.js" not in h and "data-vs-game" not in h and 'href="/vs/"' not in h, f
    assert not (site / "vs").exists()


def _vs_sec(html: str) -> str:
    return re.search(r'<section class="sec vs"[^>]*data-vs-game.*?</section>', html, re.S).group(0)


def test_game_page_has_vs_section(site_vs):
    s = _vs_sec((site_vs / "game/0440-51/index.html").read_text())
    assert [int(n) for n in re.findall(r'data-no="(\d+)"', s)] == [8, 7, 6, 5, 4, 3, 2, 1] + list(range(9, 17))
    assert re.search(r'<button[^>]*class="[^"]*\bai\b[^"]*"[^>]*data-no="1"', s) or re.search(r'<button[^>]*data-no="1"[^>]*class="[^"]*\bai\b', s)
    for attr in ('data-deadline="2026-12-04T18:55:00+09:00"', 'data-date="20261204"', 'data-gid="0440-51"', 'data-api="https://vs.example.test"'):
        assert attr in s
    assert 'href="/toto' not in s and "toto-dream" not in s          # ゲームの中に購入のリンクを置かない


def test_vs_page_and_entries(site_vs):
    v = (site_vs / "vs/index.html").read_text()
    for words in ("1回200円", "月10試合以上", "近いほうの勝ち", "賞品はない", "ブラウザのデータを消すと"):
        assert words in v, words
    assert "data-vs-board" in v and "data-vs-me" in v
    top = (site_vs / "index.html").read_text()
    assert "AIと点差予想で対決" in top and "無料・登録なし" in top and 'href="/vs/"' in top and "vs.js" in top
    assert "AI vs あなた" in (site_vs / "privacy/index.html").read_text()


def test_vs_privacy_does_not_contradict_the_game(site_vs, site):
    """勝負に名前（ニックネーム）を入れてもらうなら、「名前…を集めていない」とは書かない。"""
    said = "名前やメールアドレスなどの個人情報を集めていない"
    on = (site_vs / "privacy/index.html").read_text()
    assert said not in on
    assert "本名やメールアドレスなどの個人情報を集めていない" in on and "本名は入れないでほしい" in on
    assert said in (site / "privacy/index.html").read_text()      # 勝負が無いときは、今までどおり


def test_vs_api_must_be_https():
    assert config.clean_vs_api("https://x.workers.dev/") == "https://x.workers.dev"
    assert config.clean_vs_api("http://127.0.0.1:8787") == "http://127.0.0.1:8787"
    assert config.clean_vs_api("http://localhost:8787") == "http://localhost:8787"
    for bad in ("http://evil.example", "javascript:alert(1)", "https://x.dev\" onmouseover=\"x", ""):
        assert config.clean_vs_api(bad) == ""


def test_vs_js_never_uses_innerhtml():
    js = (build.ASSETS / "vs.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "outerHTML" not in js and "insertAdjacentHTML" not in js


def test_vs_css_hides_name_form_and_menu_does_not_break_words():
    """手元の通しの確認の写真で見つかった2つ：名前の欄が参加後も出たまま（display:flex が hidden に勝っていた）と、
    ヘッダーの項目が4つになってスマホで単語の途中で折り返す。"""
    css = (build.ASSETS / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.vs-name\[hidden\]\s*\{\s*display:\s*none", css)
    assert re.search(r"\.site-nav a\s*\{[^}]*white-space:\s*nowrap", css)
    assert re.search(r"\.site-nav\s*\{[^}]*flex-wrap:\s*wrap", css)


def test_recent_survives_a_result_without_a_date():
    """日付の無い結果が混じっても、試合ページは作れる（2026-12-04 の夜にサイトの生成が止まった）。"""
    g = {"date": "20261205", "home": "横浜BC", "away": "島根", "league": "B.PREMIER"}
    bg = [{"date": "20261128", "home": "横浜BC", "away": "島根", "home_score": 80, "away_score": 70, "state": "FINAL"},
          {"date": "", "home": "横浜BC", "away": "島根", "home_score": 77, "away_score": 91, "state": "FINAL"}]
    h = build.recent_html(g, bg)
    assert "11/28" in h and "77-91" not in h


BANNERS = {"index.html": "top", "day/20261204/index.html": "games", "results/index.html": "results",
           "about/index.html": "method", "operator/index.html": "about", "days/index.html": "days",
           "strategy/index.html": "strategy", "contact/index.html": "contact"}

# サイトの見出し画像は、stock/banners/ にためた絵をそのまま写したもの（役目の名前 → ためた絵の名前）。
# 入れ替えたら、ここと stock の一覧（stock/tools/manifest.py の「サイトで使っている」）を直す。
SITE_BANNERS_FROM_STOCK = {
    "top": "ban-top-jb", "games": "ban-games-jb", "results": "ban-results-twins", "method": "ban-method-twins",
    "about": "ban-about-twins", "vs": "ban-vs-basket-twins", "days": "ban-days", "strategy": "ban-strategy",
    "contact": "ban-contact", "teams": "ban-games-jb-wx", "team-basket": "ban-team-basket", "team-soccer": "ban-team-soccer",
    "data": "ban-data", "guide": "ban-guide-twins", "accuracy": "ban-accuracy-twins",
}


def test_site_banners_are_the_stocked_pictures():
    """見出し画像は、サッカーとバスケの両方を扱う絵（ためた絵）。Bリーグだけだったころのバスケだけの絵は使わない。"""
    stock = build.ROOT / "stock" / "banners"
    for slug, name in SITE_BANNERS_FROM_STOCK.items():
        assert (build.IMG / f"ban-{slug}.jpg").read_bytes() == (stock / f"{name}.jpg").read_bytes(), slug
    assert sorted(p.stem[4:] for p in build.IMG.glob("ban-*.jpg")) == sorted(SITE_BANNERS_FROM_STOCK)   # 使っていない絵は置かない


def test_banners_under_the_heading(site):
    """主なページは、見出しのすぐ下に見出し画像（Codex で作った絵。飾りなので alt は空）。小さい画面向けに webp を3つの幅で作る。"""
    for path, slug in BANNERS.items():
        h = (site / path).read_text(encoding="utf-8")
        assert f'/img/ban-{slug}.jpg' in h, path
        assert h.index('class="banner"') > h.index("</h1>"), path
        assert f'/img/ban-{slug}-400.webp?v=' in h and 'alt=""' in h and 'width="1600" height="580"' in h, path
    for slug in set(BANNERS.values()):
        assert (site / "img" / f"ban-{slug}.jpg").exists()
        for w in (400, 800, 1600):
            assert (site / "img" / f"ban-{slug}-{w}.webp").stat().st_size > 1000


def test_banner_on_the_vs_page(site_vs):
    """「AI vs あなた」の見出し画像は、相手役（AI）がバスケの子の絵（今の勝負はバスケだけ）。"""
    assert "/img/ban-vs.jpg" in (site_vs / "vs/index.html").read_text(encoding="utf-8")
    assert SITE_BANNERS_FROM_STOCK["vs"] == "ban-vs-basket-twins"


def test_no_banner_on_game_pages_or_without_a_picture(site):
    assert 'class="banner"' not in (site / "game/0440-51/index.html").read_text(encoding="utf-8")
    assert build.banner("nope") == ""


def test_banner_css_keeps_the_picture_side_on_phones():
    """絵の主題は右側にある（左は空）。小さい画面では縦を少し高くし、右寄せで切り取る。"""
    css = (build.ASSETS / "style.css").read_text(encoding="utf-8")
    assert ".banner img" in css and "object-position: right center" in css and "aspect-ratio: 16 / 5" in css


def _play(site, gid):
    h = (site / f"game/{gid}/index.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'<script type="application/json" class="play-data">(.*?)</script>', h, re.S).group(1))


def test_play_section_on_game_pages(site):
    """試合シミュレーションの欄：「見立て」と「1万回」の欄の下に、抽選の材料（予報と同じ mu・sigma・16通り・◎〇▲）を埋め込む。"""
    h = (site / "game/0440-51/index.html").read_text(encoding="utf-8")
    assert h.index("<h2>見立て</h2>") < h.index("この試合を1万回くり返したら") < h.index('class="sec play"')
    d = _play(site, "0440-51")
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    assert (d["mu"], d["sigma"]) == (pred["mu"], pred["sigma"]) and [b["p"] for b in d["bands"]] == pred["probs"]
    assert len(d["bands"]) == 16 and d["marks"] == pred["marks"] and d["total"] > 100
    assert {"no", "side", "lo", "hi", "label", "p"} <= set(d["bands"][0])
    assert "予報の確率から抽選した1つの例で、実際の試合の結果ではない。" in h and "/gamesim.js?v=" in h


def test_play_result_only_when_finished(site):
    assert _play(site, "0440-51")["result"] == {"home": 80, "away": 78, "win_no": 1}   # fixture の当せん
    assert _play(site, "0441-51")["result"] is None                                   # 12/5（まだ試合前）


def test_play_json_cannot_break_the_page():
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    opts = json.loads((FIX / "data/winner/basket_options.json").read_text(encoding="utf-8"))
    opts = opts["options"] if isinstance(opts, dict) else opts
    g = {"gid": "x", "date": "20261205", "home": 'A"</script><b>', "away": "B", "league": "B.PREMIER"}
    out = build.play_section(g, pred, opts, {"bgames": {}, "ledger": {}})
    assert "</script><b>" not in out and "<\\/script>" in out


def test_lab_player_page_is_hidden(site):
    """3D の選手モデルを確かめる見本の画面は隠しページ（noindex・サイトマップに入れない・どこからもリンクしない）。"""
    h = (site / "lab/player/index.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex">' in h and '"three": "/3d/three.module.min.js"' in h
    assert "/lab/" not in (site / "sitemap.xml").read_text(encoding="utf-8")
    assert (site / "3d/three.module.min.js").stat().st_size > 100_000
    assert "/lab/" not in (site / "index.html").read_text(encoding="utf-8")
    assert "/lab-player.js?v=" in h


# ---- 構造化データ（JSON-LD）----

def _ld(site, path):
    """そのページの JSON-LD を全部読む（path は "/results/" のようなサイトのパス）。"""
    rel = path.strip("/")
    f = site / rel / "index.html" if (not rel or path.endswith("/")) else site / rel
    h = f.read_text(encoding="utf-8")
    return [json.loads(m.replace("<\\/", "</")) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)]


def _ld_of(site, path, typ):
    return [d for d in _ld(site, path) if d.get("@type") == typ]


def test_ld_escapes_closing_tags():
    out = build.ld({"name": '</script><b>"x"'})
    assert out.startswith('<script type="application/ld+json">') and out.endswith("</script>")
    assert "</script><b>" not in out
    inner = out[len('<script type="application/ld+json">'):-len("</script>")]
    assert json.loads(inner.replace("<\\/", "</")) == {"@context": "https://schema.org", "name": '</script><b>"x"'}


def test_top_has_website_and_organization(site):
    ws = _ld_of(site, "/", "WebSite")
    assert len(ws) == 1 and ws[0]["url"] == "https://www.scoreyoho.com/" and ws[0]["inLanguage"] == "ja" and ws[0]["name"] == "スコア予報"
    org = _ld_of(site, "/", "Organization")
    assert len(org) == 1 and config.X_URL in org[0]["sameAs"] and org[0]["url"] == "https://www.scoreyoho.com/"


def test_pages_have_breadcrumbs(site):
    bc = _ld_of(site, "/results/", "BreadcrumbList")
    assert len(bc) == 1
    items = bc[0]["itemListElement"]
    assert [(i["position"], i["name"], i["item"]) for i in items] == [
        (1, "トップ", "https://www.scoreyoho.com/"), (2, "予報の答え合わせ", "https://www.scoreyoho.com/results/")]
    assert not _ld_of(site, "/", "BreadcrumbList") and not _ld_of(site, "/404.html", "BreadcrumbList")
    for path in ("/strategy/", "/about/", "/operator/", "/privacy/", "/contact/"):
        assert len(_ld_of(site, path, "BreadcrumbList")) == 1, path


def test_vs_page_has_breadcrumb(site_vs):
    assert _ld_of(site_vs, "/vs/", "BreadcrumbList")[0]["itemListElement"][-1]["name"] == "AI vs あなた"


def test_game_page_has_sports_event(site):
    ev = _ld_of(site, "/game/0440-51/", "SportsEvent")
    assert len(ev) == 1
    e = ev[0]
    assert e["name"] == "横浜BC vs 島根" and e["startDate"] == "2026-12-04T19:05:00+09:00" and e["sport"] == "Basketball"
    assert e["location"] == {"@type": "Place", "name": "横浜BT"}
    assert e["homeTeam"] == {"@type": "SportsTeam", "name": "横浜ビー・コルセアーズ"}
    assert e["awayTeam"] == {"@type": "SportsTeam", "name": "島根スサノオマジック"}
    assert e["eventStatus"] == "https://schema.org/EventScheduled" and e["url"] == "https://www.scoreyoho.com/game/0440-51/"
    assert "いちばん起きやすい点差" in e["description"] and "勝つ確率" in e["description"]
    bc = _ld_of(site, "/game/0440-51/", "BreadcrumbList")[0]["itemListElement"]
    assert [(i["name"], i["item"]) for i in bc] == [("トップ", "https://www.scoreyoho.com/"),
                                                    ("12月4日（金）の試合", "https://www.scoreyoho.com/day/20261204/"),
                                                    ("横浜BC vs 島根", "https://www.scoreyoho.com/game/0440-51/")]


def test_cancelled_game_is_marked_cancelled(site):
    assert _ld_of(site, "/game/0440-52/", "SportsEvent")[0]["eventStatus"] == "https://schema.org/EventCancelled"


def test_game_page_has_webpage_with_modified_date(site):
    wp = _ld_of(site, "/game/0440-51/", "WebPage")
    assert len(wp) == 1 and wp[0]["url"] == "https://www.scoreyoho.com/game/0440-51/" and wp[0]["inLanguage"] == "ja"
    pred = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    last = max(datetime.fromisoformat(u["at"]) for u in pred["updates"])
    mod = datetime.fromisoformat(wp[0]["dateModified"])
    assert wp[0]["dateModified"].endswith("+09:00") and mod >= last
    assert mod >= datetime.fromisoformat("2026-12-04T19:05:00+09:00")        # 結果の出た試合は、試合の日以降
    before = _ld_of(site, "/game/0441-51/", "WebPage")[0]                    # まだ試合前の試合は、予報の最後の更新
    p2 = json.loads((FIX / "predictions/20261205/0441-51.json").read_text(encoding="utf-8"))
    assert datetime.fromisoformat(before["dateModified"]) == max(datetime.fromisoformat(u["at"]) for u in p2["updates"])


def test_day_page_lists_forecast_games_only(site):
    il = _ld_of(site, "/day/20261204/", "ItemList")
    assert len(il) == 1
    urls = [i["url"] for i in il[0]["itemListElement"]]
    assert urls == ["https://www.scoreyoho.com/game/0440-51/", "https://www.scoreyoho.com/game/0440-52/"]
    assert [i["position"] for i in il[0]["itemListElement"]] == [1, 2]
    bc = _ld_of(site, "/day/20261204/", "BreadcrumbList")[0]["itemListElement"]
    assert bc[-1]["name"] == "12月4日（金）の予報" and bc[-1]["item"] == "https://www.scoreyoho.com/day/20261204/"


def test_results_page_has_dataset_and_site_csv(site):
    import csv
    import score
    ds = _ld_of(site, "/results/", "Dataset")
    assert len(ds) == 1 and len(ds[0]["description"]) >= 50
    assert ds[0]["distribution"] == [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": "https://www.scoreyoho.com/results.csv"}]
    assert ds[0]["temporalCoverage"] == "2026-12-01/2026-12-04" and ds[0]["dateModified"] == "2026-12-04"
    rows = list(csv.reader((site / "results.csv").open(encoding="utf-8")))
    assert rows[0] == score.COLUMNS and [r[1] for r in rows[1:]] == ["0440-51", "0440-52"]
    h = (site / "results/index.html").read_text(encoding="utf-8")
    assert 'href="/results.csv"' in h and "results_ledger.csv" not in h


# ---- 日付の一覧（/days/）と、前の日・次の日 ----

def test_forecast_days_skips_days_without_forecasts():
    games = {"20261205": {"b": {}}, "20261204": {"a": {}, "x": {}}, "20261206": {"c": {}}}
    assert sitekit.forecast_days(games, {"a": {}, "b": {}}) == ["20261204", "20261205"]
    assert sitekit.forecast_days(games, {}) == []


def test_days_page_lists_days_newest_first_with_month_headings(site):
    h = (site / "days/index.html").read_text(encoding="utf-8")
    assert "<title>日付の一覧（これまでの予報と結果）｜スコア予報</title>" in h
    assert 0 < h.index('href="/day/20261205/"') < h.index('href="/day/20261204/"')
    assert "<h2>2026年12月</h2>" in h
    li = re.search(r'<li>(?:(?!</li>).)*href="/day/20261204/".*?</li>', h, re.S).group(0)
    assert "予報2試合" in li and "回収率173.3%" in li and "的中1試合" in li
    li5 = re.search(r'<li>(?:(?!</li>).)*href="/day/20261205/".*?</li>', h, re.S).group(0)
    assert "予報1試合" in li5 and "回収率" not in li5
    assert _ld_of(site, "/days/", "BreadcrumbList")[0]["itemListElement"][-1]["name"] == "日付の一覧"


def test_days_page_month_headings_cross_the_year():
    g = {"gid": "a", "home": "A", "away": "B", "tipoff": "15:05", "league": "B.ONE", "deadline": "2026-12-31T14:55:00+09:00"}
    data = {"games": {"20261231": {"a": dict(g, date="20261231")}, "20270102": {"b": dict(g, gid="b", date="20270102")}},
            "preds": {"a": {}, "b": {}}, "ledger": {}, "now": datetime(2027, 1, 3, 9, 0, tzinfo=JST)}
    h = build.days_body(["20261231", "20270102"], data)
    assert 0 < h.index("<h2>2027年1月</h2>") < h.index("<h2>2026年12月</h2>")
    assert 0 < h.index('href="/day/20270102/"') < h.index('href="/day/20261231/"')


def test_days_ahead_are_reachable_and_indexed(tmp_path, monkeypatch):
    """次の試合日より先の日にも、トップと日付の一覧から行ける。仮の予報がある日のページは検索に載せる（監査 サイト2）。"""
    root = tmp_path / "root"
    shutil.copytree(FIX, root)
    games = root / "data/winner/games"
    for d in ("20261212", "20261213"):
        g = dict(GAME, gid=f"0445-{d[-2:]}", date=d, deadline=f"{d[:4]}-{d[4:6]}-{d[6:]}T18:55:00+09:00")
        (games / f"{d}.json").write_text(json.dumps({g["gid"]: g}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("NOW_JST", "2026-12-10T09:00")
    out = tmp_path / "out"
    assert build.main(root, out) == 0
    top = (out / "index.html").read_text(encoding="utf-8")
    sec = re.search(r"<h2>このあとの試合</h2>.*?</section>", top, re.S).group(0)
    assert 'href="/day/20261213/"' in sec and 'href="/day/20261212/"' not in sec and "仮の予報" in sec
    assert re.search(r"<h2>これからの試合</h2>.*?/day/20261212/.*?/day/20261213/", (out / "days/index.html").read_text(encoding="utf-8"), re.S)
    day = (out / "day/20261213/index.html").read_text(encoding="utf-8")
    assert 'content="noindex"' not in day and "/day/20261213/" in (out / "sitemap.xml").read_text(encoding="utf-8")
    assert re.search(r'<meta name="description" content="[^"]*勝つ確率は、横浜BC \d+%・島根 \d+%。', day)


def test_margin_words_round_the_same_way():
    """見込みの点は、どの文でも同じ丸め方（監査 L1。4.5 が「5点」と「4点」に分かれていた）。"""
    g = {"home": "A", "away": "B"}
    assert sitekit.pick_text(g, {"mu": 4.5}) == "Aが5点ほど上回る見込み。" and sitekit.outlook_short(g, {"mu": -4.5}) == "点差の見込み B +5"
    assert sitekit.outlook_short(g, {"mu": 0.3}) == "点差の見込み ほぼ五分"
    row = {"status": "当せん", "win_no": 1, "home_score": 80, "away_score": 78, "label": "x"}
    p = dict(forecast.finalize({"mu": 4.5, "sigma": 14.0}, OPTS))
    assert "Aが5点ほど" in sitekit.review_line(g, p, row, OPTS)
    assert "ほぼ五分の見込みで" in sitekit.review_line(g, dict(p, mu=0.3), row, OPTS)


def test_broken_forecast_does_not_stop_the_site(tmp_path, monkeypatch):
    root = tmp_path / "root"
    shutil.copytree(FIX, root)
    (root / "predictions/20261204/0440-51.json").write_text('{"gid": "0440-51", "ma', encoding="utf-8")
    monkeypatch.setenv("NOW_JST", "2026-12-06T09:00")
    data = build.load(root)
    assert "0440-51" not in data["preds"] and data["preds"]


def test_day_page_links_to_previous_and_next_day(site):
    d4 = (site / "day/20261204/index.html").read_text(encoding="utf-8")
    nav4 = re.search(r'<nav class="daynav".*?</nav>', d4, re.S).group(0)
    assert 'rel="next" href="/day/20261205/"' in nav4 and 'rel="prev"' not in nav4 and 'href="/days/"' in nav4
    d5 = (site / "day/20261205/index.html").read_text(encoding="utf-8")
    nav5 = re.search(r'<nav class="daynav".*?</nav>', d5, re.S).group(0)
    assert 'rel="prev" href="/day/20261204/"' in nav5 and 'rel="next"' not in nav5


def test_days_is_linked_from_footer_top_and_sitemap(site):
    for f in site.rglob("*.html"):
        foot = re.search(r"<footer.*?</footer>", f.read_text(encoding="utf-8"), re.S).group(0)
        assert 'href="/days/"' in foot, f
    main = re.search(r"<main.*?</main>", (site / "index.html").read_text(encoding="utf-8"), re.S).group(0)
    assert 'href="/days/"' in main
    assert "<loc>https://www.scoreyoho.com/days/</loc>" in (site / "sitemap.xml").read_text(encoding="utf-8")


# ---- 試合ページのリンク（パンくず・同じ日の試合・前後の試合・関連） ----

def _article(site, gid):
    return re.search(r"<article.*?</article>", (site / f"game/{gid}/index.html").read_text(encoding="utf-8"), re.S).group(0)


def test_game_page_crumb_links_to_top_and_day(site):
    crumb = re.search(r'<p class="crumb">.*?</p>', _article(site, "0440-51"), re.S).group(0)
    assert 'href="/"' in crumb and 'href="/day/20261204/"' in crumb and "B.PREMIER" in crumb


def test_game_page_lists_other_games_of_the_day(site):
    sec = re.search(r'<section class="sec others">.*?</section>', _article(site, "0440-51"), re.S).group(0)
    assert "<h2>同じ日のほかの試合</h2>" in sec
    assert 'href="/game/0440-52/"' in sec and "三遠 vs 北海道" in sec
    assert "滋賀 vs A東京" in sec and "/game/0440-53/" not in sec and "予報なし" in sec      # 予報の無い試合は文字だけ
    assert 'href="/game/0440-51/"' not in sec                                              # 自分自身は出さない
    alone = _article(site, "0441-51")                                                      # その日に1試合だけなら、節を出さない
    assert "同じ日のほかの試合" not in alone


def test_game_page_has_previous_and_next_game(site):
    a = _article(site, "0440-51")
    assert 'rel="next" href="/game/0440-52/"' in a and 'rel="prev"' not in a
    b = _article(site, "0440-52")
    assert 'rel="prev" href="/game/0440-51/"' in b and 'rel="next"' not in b


def test_game_page_links_to_method_results_and_strategy(site):
    a = _article(site, "0441-51")
    for href in ("/about/", "/results/", "/strategy/"):
        assert f'href="{href}"' in a, href


def test_results_page_links_to_strategy(site):
    main = re.search(r"<main.*?</main>", (site / "results/index.html").read_text(encoding="utf-8"), re.S).group(0)
    assert 'href="/strategy/"' in main


# ---- トップの「今日の試合」（締切のあと、採点までのあいだ） ----

def _top_main(tmp_path_factory, now):
    out = _build_site(tmp_path_factory, now)
    return re.search(r"<main.*?</main>", (out / "index.html").read_text(encoding="utf-8"), re.S).group(0)


def test_top_shows_todays_games_after_the_last_deadline(tmp_path_factory):
    m = _top_main(tmp_path_factory, "2026-12-05T13:00")
    sec = re.search(r'<section class="sec today">.*?</section>', m, re.S).group(0)
    assert "今日の試合" in sec and 'href="/game/0441-51/"' in sec and "結果待ち" in sec and 'href="/day/20261205/"' in sec
    assert m.index('class="sec today"') < m.index("直近の答え合わせ")


def test_top_has_no_today_section_before_the_deadline(site):
    m = re.search(r"<main.*?</main>", (site / "index.html").read_text(encoding="utf-8"), re.S).group(0)
    assert 'class="sec today"' not in m and "今日の予報" in m


def test_top_has_no_today_section_once_all_are_scored(tmp_path_factory):
    assert 'class="sec today"' not in _top_main(tmp_path_factory, "2026-12-04T23:30")


def test_top_has_no_today_section_on_a_day_without_games(tmp_path_factory):
    assert 'class="sec today"' not in _top_main(tmp_path_factory, "2026-12-06T12:00")


# ---- 成績の見せ方（くじの払戻の基準・勝つチームの的中） ----

def test_fav_stats_counts_only_decided_games_with_a_favourite():
    fav_home = {"probs": [10, 10, 10, 10, 10, 10, 5, 5, 5, 5, 5, 5, 5, 5, 0, 0], "marks": {"◎": 1, "〇": 2, "▲": 3}}     # ホーム70%
    even = {"probs": [7, 7, 6, 6, 6, 6, 6, 6, 7, 7, 6, 6, 6, 6, 6, 6], "marks": {"◎": 1, "〇": 2, "▲": 9}}               # 50% と 50%
    preds = {"a": fav_home, "b": fav_home, "c": fav_home, "d": fav_home, "e": even}
    rows = [{"gid": "a", "status": "当せん", "home_score": 80, "away_score": 70},      # 有利な側が勝ち
            {"gid": "b", "status": "当せん", "home_score": 70, "away_score": 80},      # 有利な側が負け
            {"gid": "c", "status": "不成立", "home_score": None, "away_score": None},
            {"gid": "d", "status": "特払", "home_score": 80, "away_score": 70},
            {"gid": "e", "status": "当せん", "home_score": 80, "away_score": 70},      # 五分の予報
            {"gid": "f", "status": "当せん", "home_score": 80, "away_score": 70}]      # 予報なし
    assert sitekit.fav_stats(rows, preds, OPTS) == (1, 2)
    assert sitekit.fav_stats([], preds, OPTS) == (0, 0)


def test_top_and_results_show_favourite_accuracy_and_payout_note(site):
    for f in ("index.html", "results/index.html"):
        m = re.search(r"<main.*?</main>", (site / f).read_text(encoding="utf-8"), re.S).group(0)
        assert "勝つチームの的中" in m and build.PAYOUT_NOTE in m, f
        assert "100.0%" in m and "1試合中1試合" in m, f
    assert build.PAYOUT_NOTE == "このくじは売上の50%を払戻にあてるので、買った人全体の平均の回収率は50%になる。"


# ---- 色のコントラストと、横に送れる表の影 ----

CSS = (Path(build.SITE) / "assets" / "style.css").read_text(encoding="utf-8")


def _lum(hex_):
    h = hex_.lstrip("#")
    def f(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(h[0:2]) + 0.7152 * f(h[2:4]) + 0.0722 * f(h[4:6])


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_away_text_colour_meets_contrast():
    root = re.search(r":root \{(.*?)\}", CSS, re.S).group(1)
    var = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", root))
    assert "sun-ink" in var
    assert _contrast(var["sun-ink"], var["card"]) >= 4.5 and _contrast(var["sun-ink"], var["paper"]) >= 4.5
    for sel in (".t-away", ".wp.a", ".fc-head .a", ".pb-away .pb-name"):
        rule = re.search(re.escape(sel) + r" \{([^}]*)\}", CSS).group(1)
        assert "color: var(--sun-ink)" in rule, sel
    dark = re.findall(r'data-theme="dark"\] \{([^}]*)\}', CSS)[0]
    assert "--sun-ink:" in dark and _contrast(re.search(r"--sun-ink:\s*(#[0-9a-fA-F]{6})", dark).group(1), "#0f1823") >= 4.5


def test_scroll_tables_show_an_edge_shadow():
    rule = re.search(r"\.scroll \{([^}]*)\}", CSS).group(1)
    assert "overflow-x: auto" in rule and "background-attachment" in rule and "local" in rule


def test_scroll_shadow_has_its_own_colour_in_dark_mode():
    """暗い画面では、明るい画面用の影（濃い色）は地色に埋もれて見えない。暗い画面には別の色を当てる。"""
    rule = re.search(r"\.scroll \{([^}]*)\}", CSS).group(1)
    assert "var(--shade)" in rule and "rgba(" not in rule
    light = re.search(r":root \{(.*?)\}", CSS, re.S).group(1)
    darks = re.findall(r'(?::root:not\(\[data-theme="light"\]\)|:root\[data-theme="dark"\]) \{(.*?)\}', CSS, re.S)
    assert len(darks) == 2

    def shade(block):
        return re.search(r"--shade:\s*([^;]+);", block).group(1).strip()
    assert shade(darks[0]) == shade(darks[1]) != shade(light)


# ---- アイコンと llms.txt ----

def test_icons_are_built(site):
    from PIL import Image
    ico = Image.open(site / "favicon.ico")
    assert {(16, 16), (32, 32), (48, 48)} <= set(ico.info.get("sizes") or ico.ico.sizes())
    assert Image.open(site / "apple-touch-icon.png").size == (180, 180)
    for f in site.rglob("*.html"):
        assert '<link rel="apple-touch-icon" href="/apple-touch-icon.png">' in f.read_text(encoding="utf-8"), f
    assert _ld_of(site, "/", "Organization")[0]["logo"] == "https://www.scoreyoho.com/apple-touch-icon.png"


def test_llms_txt_describes_the_site(site):
    t = (site / "llms.txt").read_text(encoding="utf-8")
    assert t.startswith("# スコア予報\n")
    for s in ("https://www.scoreyoho.com/results.csv", "https://www.scoreyoho.com/results/", "https://www.scoreyoho.com/about/",
              "https://www.scoreyoho.com/days/", "https://www.scoreyoho.com/sitemap.xml"):
        assert s in t, s
    for w in ("絶対", "必ず", "確実", "儲か", "鉄板", "稼げる", "必勝"):
        assert w not in t


# ---- 広告（アフィリエイト）のリンク：「PR」と書き、rel に sponsored を付ける。「AI vs あなた」には置かない ----

def _pr(url: str, place: str) -> str:
    return (f'<span class="pr">PR</span><a href="{url}" rel="sponsored nofollow noopener" target="_blank" '
            f'data-go="pr" data-place="{place}" class="go-{place}">')


def test_game_page_has_pr_link_to_rakuten_toto(site):
    t = (site / "game/0440-51/index.html").read_text()
    buy = re.search(r'<aside class="buy">.*?</aside>', t, re.S).group(0)
    assert _pr(config.TOTO_AFF_URL, "game") + "楽天toto</a>" in buy
    assert f'href="{config.OFFICIAL_URL}"' in buy            # 公式サイトへの通常のリンクは残す
    assert "19歳未満" in buy


def test_guide_has_pr_link_to_rakuten_toto(site):
    assert _pr(config.TOTO_AFF_URL, "guide") + "楽天toto</a>" in (site / "guide/index.html").read_text()


def test_no_ad_links_on_vs_page(site_vs):
    assert config.TOTO_AFF_URL not in (site_vs / "vs/index.html").read_text()


def test_privacy_states_ads(site):
    sec = re.search(r"<h2>広告</h2>.*?</section>", (site / "privacy/index.html").read_text(), re.S).group(0)
    assert "TGアフィリエイト" in sec and "「PR」" in sec and "今は広告" not in sec


def test_every_ad_link_is_marked_pr(site):
    for f in site.rglob("*.html"):
        t = f.read_text()
        for m in re.finditer(r'<a href="https://ad2\.trafficgate\.net/', t):
            assert t[:m.start()].endswith('<span class="pr">PR</span>'), f


def test_smoke_finds_unmarked_ad_links(tmp_path):
    (tmp_path / "vs").mkdir()
    (tmp_path / "index.html").write_text('<a href="https://ad2.trafficgate.net/t/r/1/2/3_4">x</a>', encoding="utf-8")
    (tmp_path / "vs" / "index.html").write_text(
        '<span class="pr">PR</span><a href="https://ad2.trafficgate.net/t/r/1/2/3_4" rel="sponsored">x</a>', encoding="utf-8")
    out = subprocess.run([sys.executable, SMOKE, str(tmp_path)], capture_output=True, text=True).stdout
    assert "index.html: 広告のリンクに「PR」の表示が無い" in out
    assert 'index.html: 広告のリンクに rel="sponsored" が無い' in out
    assert "vs/index.html: 「AI vs あなた」に広告のリンクがある" in out


# ---- 検索データからの更新（2026-12-13）：予報の出る前の試合ページ、自信度での並べ替え ----

def test_a_game_page_exists_before_the_forecast():
    """対戦が決まったら、予報の出る前でも試合ページを出す（検索に早く載るように）。締切を過ぎて予報の無い試合には作らない。"""
    wait = dict(GAME, gid="0440-59", date="20261206", tipoff="18:05", deadline="2026-12-06T17:55:00+09:00")
    data = {"games": {"20261206": {"0440-59": wait}}, "preds": {}, "ledger": {}, "options": OPTS, "bgames": {}, "shist": {},
            "now": datetime(2026, 12, 4, 9, 0, tzinfo=JST)}
    cells = build.game_cells(wait, data)
    assert 'href="/game/0440-59/"' in cells and "予報待ち" in cells
    late = build.game_cells(wait, dict(data, now=datetime(2026, 12, 6, 20, 0, tzinfo=JST)))
    assert "/game/" not in late and "予報なし" in late
    assert build.game_title(wait) == "横浜BC 対 島根の予想（12月6日・B.PREMIER）点差の確率"
    assert build.lastmod_for("/game/0440-59/", data) == "20261204"


def test_day_page_can_be_sorted_by_confidence(site):
    """日付のページの行に自信度を持たせ、並べ替えの切り替えを置く（動かすのは app.js）。"""
    day = (site / "day/20261205/index.html").read_text()
    assert "data-confpick" in day and 'data-conf-mode="a"' in day and re.search(r'<tr data-conf="[ABC]">', day)
    assert "data-confpick" in (site / "app.js").read_text()


# ---- 読みやすさ（2026-12-13）：自信度 A・B・C を天気（晴れ・晴れときどきくもり・くもり）で見せる ----

def test_wx_label_maps_the_confidence_to_weather():
    assert [sitekit.wx_label(c) for c in ("A", "B", "C", "", None, "X")] == ["晴れ", "晴れときどきくもり", "くもり", "", "", ""]


def test_pages_show_weather_instead_of_the_letter_grade(site):
    """一覧（日付のページ・トップ）と試合ページは、自信度の文字（A・B・C）の代わりに天気の絵とことばを出す。"""
    day = (site / "day/20261205/index.html").read_text()
    assert "<th>読みやすさ</th>" in day and "<th>自信度</th>" not in day and "自信度" not in day
    assert re.search(r'<td><span class="wx"><img class="wx-ic" src="/img/wx-(sun|sun-cloud|cloud)-18\.webp\?v=\w+"[^>]*alt=""[^>]*>'
                     r'(晴れ|晴れときどきくもり|くもり)</span></td>', day)
    assert "晴れだけ" in day and "読みやすい順" in day
    assert all((site / f"img/wx-{n}-{px}.webp").exists() for n in ("sun", "sun-cloud", "cloud") for px in (18, 36)
               if f"wx-{n}-18" in day)
    gid = re.search(r'href="/game/([\w-]+)/"', day).group(1)
    game = (site / f"game/{gid}/index.html").read_text()
    assert re.search(r'<p class="conf">読みやすさ <b><span class="wx">', game) and "自信度" not in game
    for path in ("index.html", "results/index.html", "accuracy/index.html", "guide/index.html"):
        assert "自信度" not in (site / path).read_text(), path


def test_analytics_tag(site):
    """アクセス解析のタグ：Googleタグマネージャーの番号なら gtm.js を読み、プライバシーのページに使っていることを書く。空なら入れない。"""
    top = (site / "index.html").read_text()
    assert f"https://www.googletagmanager.com/gtm.js?id={config.GA_ID}" in top and "'gtm.start'" in top and config.GA_ID.startswith("GTM-")
    priv = (site / "privacy/index.html").read_text()
    assert "Googleアナリティクス" in priv and "Googleタグマネージャー" in priv and "今はアクセス解析を使っていない" not in priv
    old = config.GA_ID
    try:
        config.GA_ID = ""
        assert build._ga() == "" and "今はアクセス解析を使っていない" in build.privacy_body()
        config.GA_ID = "G-TEST123"
        assert "gtag/js?id=G-TEST123" in build._ga() and "gtag('config','G-TEST123')" in build._ga()
    finally:
        config.GA_ID = old


def test_adsense_tag(site):
    """Google AdSense：中身のあるページの head にコードを1つ入れ、中身の少ないページと検索に出さないページには入れない。ads.txt を置き、プライバシーのページに使っていることを書く。空なら入れない。"""
    tag = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
           f'?client={config.ADSENSE_CLIENT}" crossorigin="anonymous"></script>')
    assert config.ADSENSE_CLIENT.startswith("ca-pub-")
    pages = [p for p in site.rglob("*.html") if "<head>" in p.read_text()]
    assert len(pages) > 10
    with_tag = set()
    for p in pages:
        t = p.read_text()
        main = t[t.index("<main"):t.index("</main>")]
        rel = "/" + str(p.relative_to(site)).removesuffix("index.html")
        want = rel == "/" or (build.NOINDEX_META not in t and build.text_len(main) >= config.ADSENSE_MIN_TEXT)
        assert t.count(tag) == int(want), rel
        if want:
            assert t.index(tag) < t.index("</head>"), rel
            with_tag.add(rel)
    assert {"/", "/about/", "/operator/", "/privacy/"} <= with_tag
    assert not with_tag & {"/404.html", "/contact/", "/strategy/"}
    assert (site / "ads.txt").read_text() == f"google.com, {config.ADSENSE_CLIENT[3:]}, DIRECT, f08c47fec0942fa0\n"
    assert "Google AdSense" in (site / "privacy/index.html").read_text()
    old = config.ADSENSE_CLIENT
    try:
        config.ADSENSE_CLIENT = ""
        assert build._adsense("/", "あ" * 1000) == "" and "AdSense" not in build.privacy_body()
    finally:
        config.ADSENSE_CLIENT = old


def test_text_len_counts_only_visible_text():
    assert build.text_len('<p class="a">あ い</p>\n<script>var x=1;</script><svg><path d="M0"/></svg>&amp;う') == 4


# ---- 計測（2026-12-18）：外へのリンクに、行き先の種類（data-go）と置き場所（data-place・class）を付ける ----

def _starts(t: str, url: str) -> list[str]:
    """url へのリンクの開始タグを、出てくる順にすべて。"""
    return re.findall(r'<a href="' + re.escape(url) + r'"[^>]*>', t)


def test_outbound_link_helpers():
    """GA4 の標準の「外へのリンクのクリック」はリンクの class も記録するので、置き場所を class にも入れる。href と rel の並びは変えない。"""
    a = sitekit.out_link("https://example.test/", "x", "official", "footer")
    assert a == ('<a href="https://example.test/" rel="noopener" target="_blank" data-go="official" data-place="footer" '
                 'class="go-footer">x</a>')
    assert sitekit.out_link("https://example.test/?a=1&b=2", "<b>", "x", "footer").startswith('<a href="https://example.test/?a=1&amp;b=2"')
    assert "&lt;b&gt;</a>" in sitekit.out_link("https://example.test/", "<b>", "x", "footer")
    assert sitekit.pr_link("https://ad.example.test/", "楽天toto", "game") == _pr("https://ad.example.test/", "game") + "楽天toto</a>"


def test_outbound_links_carry_go_and_place(site):
    game = (site / "game/0440-51/index.html").read_text()
    buy = re.search(r'<aside class="buy">.*?</aside>', game, re.S).group(0)
    assert 'data-go="official" data-place="game"' in _starts(buy, config.OFFICIAL_URL)[0]
    foot = re.search(r"<footer.*?</footer>", game, re.S).group(0)
    assert 'data-go="official" data-place="footer"' in _starts(foot, config.OFFICIAL_URL)[0]
    assert 'data-go="help" data-place="footer"' in _starts(foot, config.HELP_URL)[0]
    assert 'data-go="x" data-place="footer"' in _starts(foot, config.X_URL)[0]
    assert 'data-go="sister" data-place="footer"' in _starts(foot, config.SISTER[1])[0]
    guide = (site / "guide/index.html").read_text()
    assert 'data-go="official" data-place="guide"' in _starts(guide, config.OFFICIAL_URL)[0]


def test_waiting_game_page_marks_its_official_link(tmp_path_factory):
    """予報の出る前の試合ページ（12/4 9時の 0440-53）の案内のリンクは、置き場所 game-wait。"""
    out = _build_site(tmp_path_factory, "2026-12-04T09:00")
    t = (out / "game/0440-53/index.html").read_text(encoding="utf-8")
    assert "前日の夜（21時台）" in t
    buy = re.search(r'<aside class="buy">.*?</aside>', t, re.S).group(0)
    assert 'data-go="official" data-place="game-wait"' in _starts(buy, config.OFFICIAL_URL)[0]


def test_every_outbound_link_is_marked(site):
    """外のサイトへのリンク（公式・広告・相談先・SNS・姉妹サイト）は、どのページでも data-go が付いている。"""
    for f in site.rglob("*.html"):
        t = re.sub(r"<script.*?</script>", "", f.read_text(encoding="utf-8"), flags=re.S)
        for a in re.findall(r'<a href="https?://[^"]*"[^>]*>', t):
            if "scoreyoho.com" in a:
                continue
            assert "data-go=" in a, (f, a)


def test_clicks_are_sent_to_analytics_and_said_on_privacy(site):
    """app.js が押されたリンクやボタンを計測に送ること（くわしくは tests/js/track.test.mjs）と、プライバシーのページにそれを書くこと。"""
    js = (site / "app.js").read_text(encoding="utf-8")
    assert all(e in js for e in ("sy_pr_click", "sy_out_click", "sy_sim", "sy_vs", "sy_sort"))
    sec = re.search(r"<h2>アクセス解析</h2>.*?</section>", (site / "privacy/index.html").read_text(encoding="utf-8"), re.S).group(0)
    assert "押したリンクやボタン" in sec and "入力した名前" in sec


# ---- ユーザー目線の見直し（2026-12-20）：結果の札・トップの重複・メニュー・チームの一覧 ----

def test_verdict_html_marks_hits_and_misses():
    """一覧の結果は、的中を札に、外れを薄い色に。文字そのものは変えない（色が見えなくても読める）。"""
    assert sitekit.verdict_html("80-78 ◎的中") == '80-78 <b class="v-hit">◎的中</b>'
    assert sitekit.verdict_html("▲的中") == '<b class="v-hit">▲的中</b>'
    assert sitekit.verdict_html("80-78 外れ") == '80-78 <span class="v-miss">外れ</span>'
    assert sitekit.verdict_html("結果待ち") == "結果待ち"
    assert sitekit.verdict_html("<x> 外れ") == '&lt;x&gt; <span class="v-miss">外れ</span>'   # 文は必ずエスケープする


def test_top_recent_skips_today_when_today_section_shows_it():
    """「今日の試合」が今日の結果を出しているあいだ、「直近の答え合わせ」は同じ試合を並べず、前の日を出す。"""
    now = datetime(2026, 12, 6, 13, 0, tzinfo=JST)
    old = dict(ROW, gid="0441-10", date="20261205", home="横浜BC", away="宇都宮")
    new = dict(ROW, gid="0441-20", date="20261206", home="千葉J", away="琉球")
    data = {"now": now, "games": {}, "ledger": {r["gid"]: r for r in (old, new)}}
    assert 'href="/game/0441-20/"' in build.top_recent(data)
    skipped = build.top_recent(data, skip_today=True)
    assert 'href="/game/0441-10/"' in skipped and 'href="/game/0441-20/"' not in skipped


def test_today_section_tallies_scored_games_and_recent_is_not_repeated(tmp_path_factory):
    m = _top_main(tmp_path_factory, "2026-12-05T13:00")
    today = re.search(r'<section class="sec today">.*?</section>', m, re.S).group(0)
    recent = m[m.index("直近の答え合わせ"):]
    for gid in re.findall(r'href="/game/([^/]+)/"', today):
        assert f'href="/game/{gid}/"' not in recent.split("これまでの成績")[0], gid


def test_header_menu_links_to_teams(site):
    h = (site / "index.html").read_text(encoding="utf-8")
    nav = re.search(r'<nav class="site-nav".*?</nav>', h, re.S).group(0)
    assert 'href="/teams/"' in nav


def test_not_found_page_offers_days_and_teams(site):
    h = (site / "404.html").read_text(encoding="utf-8")
    m = re.search(r"<main.*?</main>", h, re.S).group(0)
    assert 'href="/days/"' in m and 'href="/teams/"' in m and 'href="/guide/"' in m


def test_greet_line_names_the_competition_on_a_single_competition_day():
    """1つの大会だけの日は、ひとことで大会の名前も言う（Jリーグの中断中の天皇杯など）。"""
    now = datetime.fromisoformat("2026-12-21T22:00:00+09:00")
    g = {"gid": "a", "league": "天皇杯", "deadline": "2026-12-23T18:20:00+09:00"}
    data = {"now": now, "games": {"20261223": {"a": g, "b": dict(g, gid="b")}}, "preds": {}}
    assert build.greet_line(data)[1].startswith("次の試合日の天皇杯の2試合の予報は")
    mixed = {"20261223": {"a": g, "b": dict(g, gid="b", league="B.ONE")}}
    assert "天皇杯" not in build.greet_line(dict(data, games=mixed))[1]


# ---- 仮の予報（対象の発表から、前日の夜の本予報まで） ----

def _early_data():
    bg = [{"date": f"202611{d:02d}", "home": h, "away": a, "home_score": hs, "away_score": as_, "state": "FINAL"}
          for d in range(1, 21) for h, a, hs, as_ in (("横浜BC", "島根", 70, 85), ("島根", "A", 88, 80), ("A", "横浜BC", 82, 74))]
    return {"games": {"20261204": {"0440-51": GAME}}, "preds": {}, "ledger": {}, "options": OPTS, "bgames": {"B.PREMIER": bg},
            "now": datetime(2026, 12, 1, 9, 0, tzinfo=JST)}


def test_early_forecast_is_formula_only_and_cached():
    data = _early_data()
    p = preview_pages.early(GAME, data)
    assert p and "marks" in p and preview_pages.early(GAME, data) is p
    h, a = sitekit.win_pct(p, OPTS)
    assert a > h                                           # 島根のほうが強い記録
    short = preview_pages.early_short(GAME, data)
    assert short == f'<span class="early-tag">仮</span> 島根 {a}%'
    assert preview_pages.early(dict(GAME, gid="x", league="天皇杯"), data) is None       # カップ戦は出さない
    assert preview_pages.early_short(dict(GAME, gid="x", league="天皇杯"), data) == "予報待ち"


def test_early_forecast_on_top_and_day_and_wait_page_has_no_marks():
    data = _early_data()
    top = build.top_next(data)
    assert 'class="early-tag">仮</span> 島根' in top and "「仮」は、今季の結果だけから式で出した勝つ確率。" in top and "◎" not in top
    assert 'class="early-tag">仮</span> 島根' in build.game_cells(GAME, data)
    h = build._early_html(GAME, data)
    assert "仮の予報（12/1 9:00時点）" in h and "成績に数えるのは本予報だけ" in h and "◎〇▲" in h
    assert "early-bar" in h and 'class="marks"' not in h
    passed = dict(data, now=datetime(2026, 12, 5, 9, 0, tzinfo=JST))
    passed.pop("_early", None)
    assert "予報なし" in build.game_cells(GAME, passed) and "early-tag" not in build.game_cells(GAME, passed)


# ---- 勝敗の的中を前に出す（2026-12-31）：成績の並びと、勝敗・点差に分けた札 ----

def test_split_html_shows_winner_and_band_separately():
    """勝つチームは当てたが点差は外した試合を、ただの「外れ」にしない。「外れ」が2つ並んでも何の外れか分かるよう見出しを付ける。"""
    fav_home = {"probs": [10, 10, 10, 10, 10, 10, 5, 5, 5, 5, 5, 5, 5, 5, 0, 0], "marks": {"◎": 1, "〇": 2, "▲": 3}}     # ホーム70%
    even = {"probs": [7, 7, 6, 6, 6, 6, 6, 6, 7, 7, 6, 6, 6, 6, 6, 6], "marks": {"◎": 1, "〇": 2, "▲": 9}}
    won_missed = dict(ROW, win_no=6)                    # ホームが勝ったが、◎〇▲のどれでもない点差
    h = sitekit.split_html(won_missed, fav_home, OPTS)
    assert h.index("勝敗") < h.index("80-78") < h.index("点差")
    assert '<span class="vd-k">勝敗</span><b class="v-hit">的中</b>' in h
    assert '<span class="vd-k">点差</span><span class="v-miss">外れ</span>' in h
    lost = sitekit.split_html(dict(ROW, home_score=70, away_score=78, win_no=9), fav_home, OPTS)
    assert '<span class="vd-k">勝敗</span><span class="v-miss">外れ</span>' in lost
    assert '<span class="vd-k">点差</span><b class="v-hit">◎的中</b>' in sitekit.split_html(ROW, fav_home, OPTS)
    assert "勝敗" not in sitekit.split_html(ROW, even, OPTS) and "点差" in sitekit.split_html(ROW, even, OPTS)   # 五分の予報は勝敗を数えない
    assert "80-78" not in sitekit.split_html(ROW, fav_home, OPTS, score_text=False)
    assert sitekit.split_html(dict(ROW, status="不成立"), fav_home, OPTS) == "不成立（試合中止）"
    assert sitekit.split_html(None, fav_home, OPTS) == "結果待ち"


def test_top_and_results_lead_with_winner_accuracy_and_keep_roi(site):
    """成績は勝敗の的中をいちばん前に。回収率と◎の的中率は隠さず後ろに並べる。"""
    for f in ("index.html", "results/index.html"):
        m = re.search(r'<dl class="stats">.*?</dl>', (site / f).read_text(encoding="utf-8"), re.S).group(0)
        assert m.index("勝つチームの的中") < m.index("回収率") < m.index("◎の的中率"), f
    top = (site / "index.html").read_text(encoding="utf-8")
    recent = top[top.index("直近の答え合わせ"):]
    assert recent.index("勝敗の予報は") < recent.index("回収率")
    res = (site / "results/index.html").read_text(encoding="utf-8")
    assert "<th>勝敗と◎〇▲</th>" in res and '<span class="vd-k">勝敗</span>' in res
    assert re.search(r'<th></th><th class="num">勝つチームの的中</th><th class="num">回収率</th>', res)
