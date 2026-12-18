"""計測の確認（手で走らせる。CI では動かさない）。

tests/fixtures/site でサイトを作って 127.0.0.1:8769 で配り、本物のブラウザーで押して、dataLayer に入るイベントを確かめる：
(a) 試合ページの広告のリンク → sy_pr_click（place=game） (b) フッターの公式サイトのリンク → sy_out_click（place=footer）
(c) シミュレーションの「試合開始」を2回押しても sy_sim（start）は1回 (d) トップの並べ替え → sy_sort
(e) コンソールのエラーが0。外のサイトへの通信は止める（GTM も読まない。dataLayer は head の初めの1行が用意する）。

使い方：python3 tests/ui_track.py（リポジトリの直下から）
"""
from __future__ import annotations

import functools
import http.server
import os
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "site"), str(REPO / "scraper")]
import build  # noqa: E402
import config  # noqa: E402

PORT = 8769
CHROME = "/usr/bin/google-chrome"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def check(cond: bool, label: str, fails: list[str]) -> None:
    print(("OK  " if cond else "NG  ") + label, flush=True)
    if not cond:
        fails.append(label)


def events(pg, name: str) -> list[dict]:
    return pg.evaluate(f"(window.dataLayer || []).filter(function (x) {{ return x && x.event === {name!r}; }})")


def main() -> int:
    fails: list[str] = []
    os.environ.setdefault("NOW_JST", "2026-12-05T10:00")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "site"
        build.main(root=REPO / "tests/fixtures/site", out=out)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(_Quiet, directory=str(out)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{PORT}"
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=CHROME) if Path(CHROME).exists() else p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844})
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            pg = ctx.new_page()
            pg.on("popup", lambda pop: pop.close())          # 外のサイトは新しいタブで開くので、開いたら閉じる
            errors: list[str] = []
            pg.on("pageerror", lambda ex: errors.append(str(ex)))
            pg.goto(base + "/game/0440-51/", wait_until="load")
            pg.click(f'aside.buy a[href="{config.TOTO_AFF_URL}"]')
            got = events(pg, "sy_pr_click")
            check(got == [{"event": "sy_pr_click", "go": "pr", "place": "game"}], f"(a) 広告のリンク {got}", fails)
            pg.click(f'footer a[href="{config.OFFICIAL_URL}"]')
            got = events(pg, "sy_out_click")
            check(got == [{"event": "sy_out_click", "go": "official", "place": "footer"}], f"(b) フッターの公式サイト {got}", fails)
            start = pg.locator("section.play [data-act=start]").first
            start.click()
            start.click()
            got = [x for x in events(pg, "sy_sim") if x.get("act") == "start"]
            check(len(got) == 1, f"(c) 試合開始は1回だけ {got}", fails)
            pg.goto(base + "/", wait_until="load")
            pg.click('[data-conf-mode="conf"]')
            got = events(pg, "sy_sort")
            check(got == [{"event": "sy_sort", "mode": "conf"}], f"(d) 並べ替え {got}", fails)
            check(not errors, f"(e) コンソールのエラーが0 {errors}", fails)
            b.close()
        srv.shutdown()
    print("すべて OK" if not fails else f"NG が {len(fails)} 件")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
