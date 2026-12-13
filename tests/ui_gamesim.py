"""試合シミュレーションの画面の確認（手で走らせる。CI では動かさない）。

tests/fixtures/site でサイトを作って 127.0.0.1:8768 で配り、試合ページ（結果のある 0440-51）で次を確かめる：
(a) 開いただけでは動かない (b) 試合開始 → ×4 → 結果まで飛ばす で終わりの表示が1つ（最終スコア・予報での確率・◎・実際の結果）
(c) 途中で「もう一度」を続けて押しても終わりの表示は1つ (d) コンソールのエラーが0 (e) 幅390pxで横にはみ出さない
(f) 動きを減らす設定では、試合開始の直後に終わりの表示 (g) 2Dコートの絵が試合中に動く。写真は /home/claude/shots/sim-*.png。
最終レビューの指摘から：(h) 読み上げ中に「結果まで飛ばす」を押しても、読むのは終わりの1文だけ (i) スマホでもグラフの文字が読める大きさ
(j) 試合中にボタンの位置が動かない (k) 動きを減らす設定では実況の全文が開いている (l) 終わりの表示が読み上げソフトに伝わる

(n) 選手名：players つきの見本ページで、ゆっくりなら丸の下に10人分、ふつうならボール役の1人分の名前が描かれ（window.__simLabels）、
    動きを減らす設定では「実況をすべて見る」に名前が入る。players の無いページ（見本のまま）では名前が出ない。
    写真は task-6-mobile.png（375px）・task-6-desktop.png（ゆっくり）。

使い方：python3 tests/ui_gamesim.py（リポジトリの直下から）
環境変数 UI_CHROME にブラウザの実行ファイル（例 /usr/bin/google-chrome）を入れると、それで起動する。
"""
from __future__ import annotations

import functools
import os
import http.server
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "site"), str(REPO / "scraper")]
import build  # noqa: E402

PORT = 8768
SHOTS = Path("/home/claude/shots")
SDD = REPO / ".superpowers/sdd/2026-12-13-sim-slow-and-player-names"
PLAYERS_GAME = "/game/0440-51/"
GAME = "/game/0440-51/"
# 読み上げを数える（本物の音声合成の代わり）
SPEECH_STUB = """window.__spoken = [];
window.SpeechSynthesisUtterance = function (t) { this.text = t; };
Object.defineProperty(window, "speechSynthesis", { configurable: true,
  value: { speaking: false, speak: function (u) { window.__spoken.push(u.text); }, cancel: function () {} } });"""


def _players():
    # 実際の登録名に近い長さ（漢字の名字・長いカタカナ）。表示名は名字
    home = ["山田 太郎", "ジョシュ・ホーキンソン", "佐藤 健", "ブラントリー", "鈴木 一郎"]
    away = ["渡辺 大地", "ニック・メイヨ", "高橋 蓮", "ジャスティン・マーフィー", "伊藤 翔"]
    return {"home": [{"n": n, "s": s, "pos": ""} for n, s in zip(home, ["山田", "ホーキンソン", "佐藤", "ブラントリー", "鈴木"])],
            "away": [{"n": n, "s": s, "pos": ""} for n, s in zip(away, ["渡辺", "メイヨ", "高橋", "マーフィー", "伊藤"])]}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def check(cond: bool, label: str, fails: list[str]) -> None:
    print(("OK  " if cond else "NG  ") + label, flush=True)
    if not cond:
        fails.append(label)


def pressed(pg, act: str) -> str | None:
    return pg.locator(f".play-ctrl [data-act={act}]").get_attribute("aria-pressed")


def played_seconds(pg, url: str, act: str | None) -> int:
    """ページを開き直して、act（なければふつう）の速さで3秒動かしたときの、試合時計の進み（秒）。"""
    pg.goto(url, wait_until="load")
    if act:
        pg.click(f".play-ctrl [data-act={act}]")
    pg.click(".play-ctrl [data-act=start]")
    pg.wait_for_timeout(3000)
    m, s = pg.locator(".pb-clock").inner_text().split(":")
    return 600 - (int(m) * 60 + int(s))


def check_slow(b, url: str, fails: list[str]) -> None:
    """「ゆっくり」のボタン：押したものだけが効き（aria-pressed は高々1つ）、同じものをもう一度押すとふつうに戻る。進みはふつうの半分。"""
    pg = b.new_page()
    pg.goto(url, wait_until="load")
    state = lambda: tuple(pressed(pg, a) for a in ("slow", "x2", "x4"))
    check(state() == ("false", "false", "false"), "(m) 速さのボタンは最初どれも押されていない", fails)
    pg.click(".play-ctrl [data-act=slow]")
    check(state() == ("true", "false", "false"), "(m) ゆっくりを押す → ゆっくりだけ true", fails)
    pg.click(".play-ctrl [data-act=x2]")
    check(state() == ("false", "true", "false"), "(m) ×2 を押す → ゆっくりは false", fails)
    pg.click(".play-ctrl [data-act=slow]")
    pg.click(".play-ctrl [data-act=slow]")
    check(state() == ("false", "false", "false"), "(m) ゆっくりを2回押す → ふつうに戻る", fails)
    normal, slow = played_seconds(pg, url, None), played_seconds(pg, url, "slow")
    check(normal > 0 and 0.4 <= slow / normal <= 0.6, f"(m) ゆっくりの進みはふつうの半分±20%（ふつう {normal}秒・ゆっくり {slow}秒）", fails)
    pg.close()


def check_names(b, url: str, plain_url: str, fails: list[str]) -> None:
    """(n) 選手名。players つきのページ（url）と、無いページ（plain_url）。"""
    labels = lambda pg: pg.evaluate("window.__simLabels")
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(plain_url, wait_until="load")
    check(pg.locator(".play-data").count() == 1 and '"players"' not in pg.locator(".play-data").inner_text(),
          "(n) players の無いページには players が入っていない", fails)
    pg.click(".play-ctrl [data-act=slow]")
    pg.click(".play-ctrl [data-act=start]")
    pg.wait_for_timeout(800)
    check(not (labels(pg) or 0), f"(n) players が無ければ名前を描かない（{labels(pg)}）", fails)
    pg.close()
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(url, wait_until="load")
    pg.click(".play-ctrl [data-act=start]")
    pg.wait_for_timeout(1500)
    n_normal = labels(pg)
    check(n_normal == 1, f"(n) ふつうの速さではボールを持つ丸の1人分だけ名前が描かれる（{n_normal}）", fails)
    pg.click(".play-ctrl [data-act=slow]")
    pg.wait_for_timeout(500)
    n_slow = labels(pg)
    check(n_slow == 10, f"(n) ゆっくりでは10人分の名前が描かれる（{n_slow}）", fails)
    pg.locator("section.play").scroll_into_view_if_needed()
    pg.locator("section.play").screenshot(path=str(SDD / "task-6-desktop.png"))
    pg.click(".play-ctrl [data-act=slow]")
    pg.wait_for_timeout(300)
    check(labels(pg) == 1, f"(n) ゆっくりを解くと1人分に戻る（{labels(pg)}）", fails)
    pg.close()
    ctx = b.new_context(viewport={"width": 375, "height": 800}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.goto(url, wait_until="load")
    pg.click(".play-ctrl [data-act=slow]")
    pg.click(".play-ctrl [data-act=start]")
    pg.wait_for_timeout(1500)
    check(labels(pg) == 10, f"(n) 幅375pxでもゆっくりは10人分（{labels(pg)}）", fails)
    pg.locator(".play-court").scroll_into_view_if_needed()
    pg.locator(".play-court").screenshot(path=str(SDD / "task-6-mobile.png"))
    pg.click(".play-ctrl [data-act=skip]")
    txt = pg.evaluate("[...document.querySelectorAll('details.pe-log li')].map(l => l.textContent)")
    check(any((("・山田" in t or "・ホーキンソン" in t or "・佐藤" in t or "・ブラントリー" in t or "・鈴木" in t or "・渡辺" in t or "・メイヨ" in t or "・高橋" in t or "・マーフィー" in t or "・伊藤" in t)) for t in txt), "(n) 実況に「チーム名・表示名」が入る", fails)
    ctx.close()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(url, wait_until="load")
    pg.click(".play-ctrl [data-act=start]")
    lines = pg.locator("details.pe-log li").all_inner_texts()
    check(pg.evaluate("document.querySelector('details.pe-log').open") is True
          and any((("・山田" in t or "・ホーキンソン" in t or "・佐藤" in t or "・ブラントリー" in t or "・鈴木" in t or "・渡辺" in t or "・メイヨ" in t or "・高橋" in t or "・マーフィー" in t or "・伊藤" in t)) for t in lines), "(n) 動きを減らす設定では「実況をすべて見る」に名前が入る", fails)
    ctx.close()


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "site"
        build.main(root=REPO / "tests/fixtures/site", out=out)
        out_pl = Path(tmp) / "site_players"
        orig = build.players.for_game
        build.players.for_game = lambda store, h, a, sport: _players() if sport == "basket" else orig(store, h, a, sport)
        try:
            build.main(root=REPO / "tests/fixtures/site", out=out_pl)
        finally:
            build.players.for_game = orig
        srv2 = http.server.ThreadingHTTPServer(("127.0.0.1", PORT + 1), functools.partial(_Quiet, directory=str(out_pl)))
        threading.Thread(target=srv2.serve_forever, daemon=True).start()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(_Quiet, directory=str(out)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{PORT}{GAME}"
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get("UI_CHROME") or None)
            check_slow(b, url, fails)
            SDD.mkdir(parents=True, exist_ok=True)
            check_names(b, f"http://127.0.0.1:{PORT + 1}{PLAYERS_GAME}", url, fails)
            for label, vw, vh, dpr in (("pc", 1280, 900, 1), ("sp", 390, 844, 2)):
                ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=dpr)
                pg = ctx.new_page()
                pg.add_init_script(SPEECH_STUB)
                errors: list[str] = []
                pg.on("console", lambda m, e=errors: e.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda ex, e=errors: e.append(str(ex)))
                pg.goto(url, wait_until="load")
                pg.locator("section.play").scroll_into_view_if_needed()
                clock0 = pg.locator(".play-board").inner_text()
                pg.wait_for_timeout(1500)
                check(pg.locator(".play-end").count() == 0 and pg.locator(".play-board").inner_text() == clock0,
                      f"{label} (a) 開いただけでは動かない", fails)
                check(pg.locator(".play-end-slot[aria-live=polite]").count() == 1, f"{label} (l) 終わりの表示が読み上げソフトに伝わる", fails)
                pg.click(".play-ctrl [data-act=speak]")
                pg.click(".play-ctrl [data-act=start]")
                pg.click(".play-ctrl [data-act=x4]")
                tops = []
                for _ in range(6):
                    pg.wait_for_timeout(200)
                    tops.append(pg.evaluate("document.querySelector('.play-ctrl').getBoundingClientRect().top + scrollY"))
                check(max(tops) - min(tops) <= 1, f"{label} (j) 試合中にボタンの位置が動かない {tops}", fails)
                if label == "sp":
                    pg.screenshot(path=str(SHOTS / "sim-mid-sp.png"), full_page=False)
                if pg.locator(".play-court").count():
                    c1 = pg.locator(".play-court").screenshot()
                    pg.wait_for_timeout(700)
                    c2 = pg.locator(".play-court").screenshot()
                    check(c1 != c2, f"{label} (g) 2Dコートの絵が試合中に動く", fails)
                else:
                    check(False, f"{label} (g) 2Dコートがある", fails)
                if label == "sp":
                    lab = pg.evaluate("document.querySelector('.play-chart .pc-label').getBoundingClientRect().height")
                    ch = pg.evaluate("document.querySelector('.play-chart').getBoundingClientRect().height")
                    check(lab >= 9 and ch >= 110, f"sp (i) スマホでもグラフの文字が読める大きさ（文字 {lab:.1f}px・グラフ {ch:.0f}px）", fails)
                n0 = pg.evaluate("window.__spoken.length")
                pg.click(".play-ctrl [data-act=skip]")
                n1 = pg.evaluate("window.__spoken.length")
                check(n1 - n0 <= 1, f"{label} (h) 読み上げ中に飛ばしても、読むのは終わりの1文だけ（{n1 - n0}文）", fails)
                end = pg.locator(".play-end")
                txt = end.inner_text() if end.count() == 1 else ""
                check(end.count() == 1 and "最終スコア" in txt and "（予報では" in txt and "◎" in txt and "実際の結果：80-78" in txt,
                      f"{label} (b) 終わりの表示が1つ（最終スコア・予報での確率・◎・実際の結果）", fails)
                for _ in range(3):
                    pg.click(".play-ctrl [data-act=again]")
                pg.click(".play-ctrl [data-act=skip]")
                check(pg.locator(".play-end").count() == 1, f"{label} (c) 「もう一度」を続けて押しても終わりの表示は1つ", fails)
                if label == "sp":
                    sw = pg.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
                    check(sw, "sp (e) 幅390pxで横にはみ出さない", fails)
                pg.locator("section.play").screenshot(path=str(SHOTS / f"sim-{label}.png"))
                check(not errors, f"{label} (d) コンソールのエラーが0 {errors[:3]}", fails)
                ctx.close()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            pg = ctx.new_page()
            pg.add_init_script(SPEECH_STUB)
            pg.goto(url, wait_until="load")
            pg.click(".play-ctrl [data-act=speak]")
            pg.click(".play-ctrl [data-act=start]")
            pg.wait_for_timeout(300)
            check(pg.locator(".play-end").count() == 1, "(f) 動きを減らす設定では、試合開始の直後に終わりの表示", fails)
            check(pg.evaluate("document.querySelector('details.pe-log').open") is True, "(k) 動きを減らす設定では実況の全文が開いている", fails)
            check(pg.evaluate("window.__spoken.length") <= 1, "(h) 動きを減らす設定で読み上げても、読むのは終わりの1文だけ", fails)
            ctx.close()
            b.close()
        srv.shutdown()
        srv2.shutdown()
    print("全部OK" if not fails else f"NG {len(fails)}件", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
