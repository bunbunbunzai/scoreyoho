"""「AI vs あなた」の手元での通しの確認（CI では動かさない）。

架空の今日の試合（締切が3時間後の試合と、1時間前に締め切った試合）でサイトを作って 127.0.0.1:8765 で配り、
wrangler dev（DATA_ORIGIN をそのサイトに向けたもの）につないで、ブラウザで次を確かめる：
名前を入れて選ぶ → 選び直す → 読み込み直しても選択が残る → 締め切った試合は選べない →
結果を入れて定時の取り込み → 試合ページに結果と「AIとの勝負」 → /vs/ に自分の成績。画面の写真を375pxと900pxで撮る。

使い方：python league/test/ui_walkthrough.py（scoreyoho のリポジトリの直下から。league/ で npm install 済みのこと）
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
SITE_PORT, API_PORT = 8765, 8787
API = f"http://127.0.0.1:{API_PORT}"
SHOTS = Path("/home/claude/shots")
JST = timezone(timedelta(hours=9))


def make_root(tmp: Path) -> tuple[Path, str, str, str]:
    """架空の今日の試合2つ（予報つき）を持つ、サイトを作るための置き場。"""
    root = tmp / "root"
    shutil.copytree(REPO / "tests/fixtures/site", root)
    now = datetime.now(JST)
    today = now.strftime("%Y%m%d")
    base = json.loads((REPO / "tests/fixtures/site/data/winner/games/20261204.json").read_text(encoding="utf-8"))["0440-51"]
    pred = json.loads((REPO / "tests/fixtures/site/predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    games = {}
    for gid, dl in (("9001-01", now + timedelta(hours=3)), ("9001-02", now - timedelta(hours=1))):
        tip = dl + timedelta(minutes=10)
        games[gid] = dict(base, gid=gid, date=today, tipoff=tip.strftime("%H:%M"), deadline=dl.replace(microsecond=0).isoformat())
        d = root / "predictions" / today
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{gid}.json").write_text(json.dumps(dict(pred, gid=gid, date=today), ensure_ascii=False), encoding="utf-8")
    (root / "data/winner/games" / f"{today}.json").write_text(json.dumps(games, ensure_ascii=False), encoding="utf-8")
    return root, today, "9001-01", "9001-02"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def serve(directory: Path) -> http.server.ThreadingHTTPServer:
    handler = functools.partial(_Quiet, directory=str(directory))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", SITE_PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def wait_for(url: str, seconds: int = 90) -> None:
    for _ in range(seconds):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise SystemExit(f"起動しない：{url}")


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    root, today, open_gid, closed_gid = make_root(tmp)
    site = tmp / "site"
    env = dict(os.environ, SCORE_ROOT=str(root), SITE_OUT=str(site), VS_API=API)
    subprocess.run([sys.executable, str(REPO / "site/build.py")], env=env, check=True, stdout=subprocess.DEVNULL)
    srv = serve(site)
    (REPO / "league/.dev.vars").write_text("ADMIN_TOKEN=walkthrough-admin\n", encoding="utf-8")
    worker = subprocess.Popen(
        ["npx", "wrangler", "dev", "--local", "--port", str(API_PORT), "--ip", "127.0.0.1", "--test-scheduled",
         "--persist-to", str(tmp / "state"), "--var", f"DATA_ORIGIN:http://127.0.0.1:{SITE_PORT}"],
        cwd=REPO / "league", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        env=dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost"))
    month = today[:6]
    try:
        wait_for(f"{API}/api/board?month={month}")
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 375, "height": 900})
            page.goto(f"http://127.0.0.1:{SITE_PORT}/game/{open_gid}/")
            sec = page.locator("section.vs")
            sec.locator('button[data-no="4"]').click()
            sec.locator(".vs-name input").fill("通しの確認")
            sec.locator(".vs-name button").click()
            page.wait_for_function("document.querySelector('.vs-msg').textContent.includes('まで変えられる')")
            print("OK 名前を入れて選んだ：", sec.locator(".vs-msg").text_content())
            sec.locator('button[data-no="12"]').click()
            page.wait_for_function("document.querySelector('button[data-no=\"12\"]').classList.contains('on')")
            page.reload()
            page.wait_for_function("document.querySelector('button[data-no=\"12\"]').classList.contains('on')")
            print("OK 選び直しが読み込み直しても残る：", page.locator(".vs-msg").text_content())
            page.screenshot(path=str(SHOTS / "vs-game-375.png"), full_page=False, clip=None)
            sec.screenshot(path=str(SHOTS / "vs-sec-375.png"))
            page.goto(f"http://127.0.0.1:{SITE_PORT}/game/{closed_gid}/")
            assert page.locator('section.vs button[data-no="4"]').is_disabled()
            print("OK 締め切った試合は選べない：", page.locator(".vs-msg").text_content())
            # 結果を入れて、定時の取り込み
            day = json.loads((site / "vsgame" / f"{today}.json").read_text(encoding="utf-8"))
            day["games"][open_gid]["result"] = {"status": "当せん", "win_no": 12, "payout_yen": 1240, "margin": -12, "est": 0}
            text = json.dumps(day, ensure_ascii=False)
            (site / "vsgame" / f"{today}.json").write_text(text, encoding="utf-8")
            # 版はサイトと同じく、日のファイルの中身の sha256 の先頭12文字（合わないと取り込まない）
            version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
            (site / "vsgame/index.json").write_text(json.dumps({"days": {today: version}}), encoding="utf-8")
            urllib.request.urlopen(f"{API}/__scheduled?cron=*/10+*+*+*+*", timeout=30)
            page.goto(f"http://127.0.0.1:{SITE_PORT}/game/{open_gid}/")
            page.wait_for_function("document.querySelector('.vs-msg').textContent.includes('AIとの勝負')")
            print("OK 採点の結果：", page.locator(".vs-msg").text_content())
            page.locator("section.vs").screenshot(path=str(SHOTS / "vs-result-375.png"))
            page.goto(f"http://127.0.0.1:{SITE_PORT}/vs/")
            page.wait_for_function("document.querySelector('[data-vs-me]').textContent.includes('通しの確認')")
            print("OK /vs/ の自分の成績：", page.locator("[data-vs-me] .vs-me").text_content())
            page.screenshot(path=str(SHOTS / "vs-page-375.png"), full_page=True)
            wide = b.new_page(viewport={"width": 900, "height": 900})
            wide.goto(f"http://127.0.0.1:{SITE_PORT}/game/{open_gid}/")
            wide.locator("section.vs").screenshot(path=str(SHOTS / "vs-sec-900.png"))
            b.close()
        print("全部OK")
        return 0
    finally:
        srv.shutdown()
        try:
            os.killpg(worker.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        (REPO / "league/.dev.vars").unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
