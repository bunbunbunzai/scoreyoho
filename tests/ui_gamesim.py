"""試合シミュレーションの画面の確認（手で走らせる。CI では動かさない）。

tests/fixtures/site でサイトを作って 127.0.0.1:8768 で配り、試合ページ（結果のある 0440-51）で次を確かめる：
(a) 開いただけでは動かない (b) 試合開始 → ×4 → 結果まで飛ばす で終わりの表示が1つ（最終スコア・予報での確率・◎・実際の結果）
(c) 途中で「もう一度」を続けて押しても終わりの表示は1つ (d) コンソールのエラーが0 (e) 幅390pxで横にはみ出さない
(f) 動きを減らす設定では、試合開始の直後に終わりの表示 (g) 2Dコートの絵が試合中に動く。写真は /home/claude/shots/sim-*.png。

使い方：python3 tests/ui_gamesim.py（リポジトリの直下から）
"""
from __future__ import annotations

import functools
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
GAME = "/game/0440-51/"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def check(cond: bool, label: str, fails: list[str]) -> None:
    print(("OK  " if cond else "NG  ") + label, flush=True)
    if not cond:
        fails.append(label)


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "site"
        build.main(root=REPO / "tests/fixtures/site", out=out)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(_Quiet, directory=str(out)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{PORT}{GAME}"
        with sync_playwright() as p:
            b = p.chromium.launch()
            for label, vw, vh, dpr in (("pc", 1280, 900, 1), ("sp", 390, 844, 2)):
                ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=dpr)
                pg = ctx.new_page()
                errors: list[str] = []
                pg.on("console", lambda m, e=errors: e.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda ex, e=errors: e.append(str(ex)))
                pg.goto(url, wait_until="load")
                pg.locator("section.play").scroll_into_view_if_needed()
                clock0 = pg.locator(".play-board").inner_text()
                pg.wait_for_timeout(1500)
                check(pg.locator(".play-end").count() == 0 and pg.locator(".play-board").inner_text() == clock0,
                      f"{label} (a) 開いただけでは動かない", fails)
                pg.click(".play-ctrl [data-act=start]")
                pg.click(".play-ctrl [data-act=x4]")
                pg.wait_for_timeout(1200)
                if label == "sp":
                    pg.screenshot(path=str(SHOTS / "sim-mid-sp.png"), full_page=False)
                if pg.locator(".play-court").count():
                    c1 = pg.locator(".play-court").screenshot()
                    pg.wait_for_timeout(700)
                    c2 = pg.locator(".play-court").screenshot()
                    check(c1 != c2, f"{label} (g) 2Dコートの絵が試合中に動く", fails)
                else:
                    check(False, f"{label} (g) 2Dコートがある", fails)
                pg.click(".play-ctrl [data-act=skip]")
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
            pg.goto(url, wait_until="load")
            pg.click(".play-ctrl [data-act=start]")
            pg.wait_for_timeout(300)
            check(pg.locator(".play-end").count() == 1, "(f) 動きを減らす設定では、試合開始の直後に終わりの表示", fails)
            ctx.close()
            b.close()
        srv.shutdown()
    print("全部OK" if not fails else f"NG {len(fails)}件", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
