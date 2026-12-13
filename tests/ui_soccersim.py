"""サッカーの試合シミュレーションの画面の確認（手で走らせる。CI では動かさない）。

見本のサイトにサッカーの試合を足して作り、127.0.0.1:8769 で配って、試合ページ（予報のある 0441-20 と、結果のある 0440-2A）で確かめる：
(a) 開いただけでは動かない（ピッチは描いてある） (b) 試合開始で時計と実況が進む (c) 一時停止で止まり、再開で進む
(d) ×4 で最後まで動かすと、終わりの欄が1つ出て、得点板・得点の一覧・時間の帯の印がそろう (e) 結果まで飛ばす／もう一度
(f) 動きを減らす設定では、試合開始の直後に終わりの欄 (g) 幅390pxで横にはみ出さない (h) コンソールのエラーが0
(i) 結果のある試合は、終わりの欄に実際の結果が出る。写真は /home/claude/shots/ssim-*.png。
(n) 選手名：players つきのページでは、ゆっくりなら丸の下・上に22人分、ふつうならボールを持つ側の1人分の名前が描かれ（window.__simLabels）、
    実況・得点の一覧にも「チーム名・表示名」が入る。players の無いページでは名前が出ない。
    写真は .superpowers/sdd/.../task-7-mobile.png（375px・ゆっくり）・task-7-desktop.png（ゆっくり）・task-7-normal.png（ふつう）。
環境変数 UI_CHROME にブラウザの実行ファイル（例 /usr/bin/google-chrome）を入れると、それで起動する。

使い方：python3 tests/ui_soccersim.py（リポジトリの直下から）
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "site"), str(REPO / "scraper"), str(REPO / "tests")]
import build  # noqa: E402
import config  # noqa: E402
import test_site_soccer as ts  # noqa: E402

PORT = 8769
SHOTS = Path("/home/claude/shots")
SDD = REPO / ".superpowers/sdd/2026-12-13-sim-slow-and-player-names"
NAMES = [("ゴールキーパー", "GK"), ("山田太郎", "DF"), ("鈴木一朗", "DF"), ("佐々木健", "DF"), ("マテウス サヴィオ", "DF"), ("田中碧", "MF"),
         ("久保建英", "MF"), ("遠藤航", "MF"), ("小林祐希", "MF"), ("レオ セアラ", "FW"), ("上田綺世", "FW")]


def _players():
    mk = lambda t: [{"n": n, "s": n, "pos": pos} for n, pos in NAMES]
    out = {"home": mk("h"), "away": mk("a")}
    out["away"][4]["s"], out["away"][9]["s"] = "ジョシュ・ホーキンソン", "アンデルソン ロペス"
    return out


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def check(cond: bool, label: str, fails: list[str]) -> None:
    print(("OK  " if cond else "NG  ") + label, flush=True)
    if not cond:
        fails.append(label)


def make_root(root: Path) -> None:
    """tests/test_site_soccer.py の soccer_root と同じ中身（見本のサイト＋サッカーの試合・予報・結果・記録）。"""
    shutil.copytree(ts.FIX, root, dirs_exist_ok=True)
    for g in (ts.S_DONE, ts.S_NEXT, ts.S_NOPRED):
        f = root / "data/winner/games" / f"{g['date']}.json"
        cur = json.loads(f.read_text(encoding="utf-8"))
        cur[g["gid"]] = g
        f.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    for g, lh, la, at in ((ts.S_DONE, 1.3, 1.2, "2026-12-03T21:20:00+09:00"), (ts.S_NEXT, 1.6, 0.9, "2026-12-04T21:20:00+09:00")):
        d = root / "predictions" / g["date"]
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{g['gid']}.json").write_text(json.dumps(ts._pred(g, lh, la, at), ensure_ascii=False), encoding="utf-8")
    f = root / "data/winner/results.json"
    res = json.loads(f.read_text(encoding="utf-8"))
    res[ts.S_DONE["gid"]] = {"gid": ts.S_DONE["gid"], "home": "G大阪", "away": "浦和", "status": "当せん", "label": "引き分け 1-1",
                             "home_score": 1, "away_score": 1, "win_no": 16, "payout_yen": 1180, "sport": "soccer"}
    f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (root / "data/soccer").mkdir()
    (root / "data/soccer/hist.json").write_text(json.dumps(ts._hist(), ensure_ascii=False), encoding="utf-8")


STATE = """() => { const s = document.querySelector('section.play'); const q = (c) => s.querySelector(c);
  const cv = q('canvas.play-court');
  return { score: [...s.querySelectorAll('.pb-score')].map(e => e.textContent).join('-'), clock: q('.pb-clock').textContent,
    lines: [...s.querySelectorAll('.play-log li')].map(e => e.textContent), ends: s.querySelectorAll('.play-end').length,
    end: q('.play-end') ? q('.play-end').innerText : '', marks: s.querySelectorAll('.tl-g').length, stats: q('.play-stats').textContent,
    start: q('button[data-act=start]').textContent, canvas: cv ? [cv.width, cv.height, cv.getBoundingClientRect().width] : null,
    over: document.documentElement.scrollWidth - document.documentElement.clientWidth, dir: q('.play-dir').textContent }; }"""
PIXELS = """() => { const cv = document.querySelector('canvas.play-court'); const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
  let h = 0; for (let i = 0; i < d.length; i += 97) h = (h * 31 + d[i]) >>> 0; return h; }"""


def pressed(sec, act: str) -> str | None:
    return sec.locator(f"button[data-act={act}]").get_attribute("aria-pressed")


def played_minutes(pg, url: str, act: str | None) -> int:
    """ページを開き直して、act（なければふつう）の速さで8秒動かしたときの、試合時計の進み（分）。"""
    pg.goto(url, wait_until="load")
    sec = pg.locator("section.play")
    if act:
        sec.locator(f"button[data-act={act}]").click()
    sec.locator("button[data-act=start]").click()
    pg.wait_for_timeout(8000)
    return int(re.search(r"(\d+)分", sec.locator(".pb-clock").inner_text()).group(1)) - 1


def check_slow(pg, url: str, fails: list[str]) -> None:
    """「ゆっくり」のボタン：押したものだけが効き（aria-pressed は高々1つ）、同じものをもう一度押すとふつうに戻る。進みはふつうの半分。"""
    pg.goto(url, wait_until="load")
    sec = pg.locator("section.play")
    state = lambda: tuple(pressed(sec, a) for a in ("slow", "x2", "x4"))
    check(state() == ("false", "false", "false"), "(m) 速さのボタンは最初どれも押されていない", fails)
    sec.locator("button[data-act=slow]").click()
    check(state() == ("true", "false", "false"), "(m) ゆっくりを押す → ゆっくりだけ true", fails)
    sec.locator("button[data-act=x4]").click()
    check(state() == ("false", "false", "true"), "(m) ×4 を押す → ゆっくりは false", fails)
    sec.locator("button[data-act=slow]").click()
    sec.locator("button[data-act=slow]").click()
    check(state() == ("false", "false", "false"), "(m) ゆっくりを2回押す → ふつうに戻る", fails)
    normal, slow = played_minutes(pg, url, None), played_minutes(pg, url, "slow")
    check(normal > 0 and 0.4 <= slow / normal <= 0.6, f"(m) ゆっくりの進みはふつうの半分±20%（ふつう {normal}分・ゆっくり {slow}分）", fails)


def check_names(b, url: str, plain_url: str, fails: list[str]) -> None:
    """(n) 選手名。players つきのページ（url）と、無いページ（plain_url）。"""
    labels = lambda pg: pg.evaluate("window.__simLabels")
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(plain_url, wait_until="load")
    check('"players"' not in pg.locator(".play-data").inner_text(), "(n) players の無いページには players が入っていない", fails)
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
    check(n_normal == 1, f"(n) ふつうの速さではボールを持つ側の1人分だけ名前が描かれる（{n_normal}）", fails)
    pg.locator("section.play").scroll_into_view_if_needed()
    pg.locator("section.play").screenshot(path=str(SDD / "task-7-normal.png"))
    pg.click(".play-ctrl [data-act=slow]")
    pg.wait_for_timeout(500)
    n_slow = labels(pg)
    check(n_slow == 22, f"(n) ゆっくりでは22人分の名前が描かれる（{n_slow}）", fails)
    pg.locator("section.play").screenshot(path=str(SDD / "task-7-desktop.png"))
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
    check(labels(pg) == 22, f"(n) 幅375pxでもゆっくりは22人分（{labels(pg)}）", fails)
    pg.locator("section.play").scroll_into_view_if_needed()
    pg.locator("section.play").screenshot(path=str(SDD / "task-7-mobile.png"))
    pg.click(".play-ctrl [data-act=skip]")
    txt = pg.evaluate("[...document.querySelectorAll('.play-end p')].map(l => l.textContent)")
    goals = [t for t in txt if t.startswith("得点：") and t != "得点：なし"]
    check(not goals or any(n in goals[0] for n, _ in NAMES[1:] + [("ジョシュ・ホーキンソン", ""), ("アンデルソン ロペス", "")]),
          f"(n) 得点の一覧に表示名が入る（{goals}）", fails)
    ctx.close()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(url, wait_until="load")
    pg.click(".play-ctrl [data-act=start]")
    check(pg.evaluate("document.querySelectorAll('.play-end').length") == 1, "(n) 動きを減らす設定でも終わりまで通る", fails)
    ctx.close()


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    fails: list[str] = []
    os.environ["NOW_JST"] = "2026-12-05T10:00"
    config.STATS_FROM = "20261201"
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "root", Path(tmp) / "site"
        make_root(root)
        build.main(root=root, out=out)
        out_pl = Path(tmp) / "site_players"
        orig = build.players.for_game
        build.players.for_game = lambda store, h, a, sport: _players() if sport == "soccer" else orig(store, h, a, sport)
        try:
            build.main(root=root, out=out_pl)
        finally:
            build.players.for_game = orig
        srv2 = http.server.ThreadingHTTPServer(("127.0.0.1", PORT + 1), functools.partial(_Quiet, directory=str(out_pl)))
        threading.Thread(target=srv2.serve_forever, daemon=True).start()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(_Quiet, directory=str(out)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{PORT}"
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get("UI_CHROME") or None)
            SDD.mkdir(parents=True, exist_ok=True)
            check_names(b, f"http://127.0.0.1:{PORT + 1}/game/0441-20/", f"{base}/game/0441-20/", fails)
            for label, vw, vh, dpr, scheme in (("pc", 1280, 900, 1, "light"), ("sp", 390, 844, 2, "dark")):
                ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=dpr, color_scheme=scheme, locale="ja-JP")
                pg = ctx.new_page()
                errors: list[str] = []
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(base + "/game/0441-20/", wait_until="load")
                sec = pg.locator("section.play")
                sec.scroll_into_view_if_needed()
                st = pg.evaluate(STATE)
                check(st["score"] == "0-0" and st["clock"] == "前半 1分" and st["lines"] == [] and st["ends"] == 0, f"{label} (a) 開いただけでは動かない", fails)
                check(st["canvas"] is not None and st["canvas"][0] > 300 and st["canvas"][2] > 300, f"{label} (a) ピッチが描いてある {st['canvas']}", fails)
                check("柏 →" in st["dir"] and "← 福岡" in st["dir"], f"{label} (a) 攻める向き：{st['dir']}", fails)
                h0 = pg.evaluate(PIXELS)
                pg.wait_for_timeout(700)
                check(pg.evaluate(PIXELS) == h0, f"{label} (a) 押すまで絵が動かない", fails)
                check(st["over"] <= 0, f"{label} (g) 横にはみ出さない（{st['over']}px）", fails)
                sec.screenshot(path=str(SHOTS / f"ssim-{label}-0.png"))
                if label == "pc":
                    check_slow(pg, base + "/game/0441-20/", fails)
                    pg.goto(base + "/game/0441-20/", wait_until="load")

                sec.locator("button[data-act=start]").click()
                pg.wait_for_timeout(2500)
                st = pg.evaluate(STATE)
                check(st["clock"] != "前半 1分" and len(st["lines"]) >= 1 and st["start"] == "一時停止", f"{label} (b) 進む：{st['clock']}・{st['lines'][:1]}", fails)
                check(pg.evaluate(PIXELS) != h0, f"{label} (b) 絵が動く", fails)
                sec.locator("button[data-act=start]").click()
                c1 = pg.evaluate(STATE)["clock"]
                pg.wait_for_timeout(1500)
                st = pg.evaluate(STATE)
                check(st["clock"] == c1 and st["start"] == "再開", f"{label} (c) 一時停止で止まる（{c1}）", fails)
                sec.locator("button[data-act=start]").click()
                sec.locator("button[data-act=x4]").click()
                check(sec.locator("button[data-act=x4]").get_attribute("aria-pressed") == "true", f"{label} (d) ×4 が押された印", fails)
                pg.wait_for_timeout(6000)
                sec.screenshot(path=str(SHOTS / f"ssim-{label}-1.png"))
                pg.wait_for_function("document.querySelectorAll('section.play .play-end').length === 1", timeout=60000)
                st = pg.evaluate(STATE)
                hs, as_ = (int(x) for x in st["score"].split("-"))
                goals = 0 if "得点：なし" in st["end"] else st["end"].split("得点：")[1].split("\n")[0].count("分 ")
                check(st["clock"] == "試合終了" and st["ends"] == 1, f"{label} (d) 終わりの欄が1つ：{st['score']}", fails)
                check(f"柏 {hs}-{as_} 福岡" in st["end"] and goals == hs + as_ and st["marks"] == hs + as_, f"{label} (d) 得点板・一覧・印がそろう（{goals}点）", fails)
                check("くじの選択肢では「" in st["end"] and ("予報の◎〇▲には入っていない" in st["end"] or "にあたる" in st["end"]), f"{label} (d) 選択肢と予報の印", fails)
                check(st["lines"][-1].startswith("試合終了。") and "シュート " in st["stats"] and st["start"] == "試合開始", f"{label} (d) 実況の最後と数字の行", fails)
                check("← 柏" in st["dir"], f"{label} (d) 後半は向きが入れ替わる：{st['dir']}", fails)
                sec.screenshot(path=str(SHOTS / f"ssim-{label}-2.png"))

                sec.locator("button[data-act=again]").click()
                st = pg.evaluate(STATE)
                check(st["score"] == "0-0" and st["ends"] == 0 and st["lines"] == [] and st["marks"] == 0 and st["clock"] == "前半 1分", f"{label} (e) もう一度で初めに戻る", fails)
                sec.locator("button[data-act=skip]").click()
                st = pg.evaluate(STATE)
                hs, as_ = (int(x) for x in st["score"].split("-"))
                check(st["ends"] == 1 and st["marks"] == hs + as_ and len(st["lines"]) == 3, f"{label} (e) 結果まで飛ばす：{st['score']}", fails)
                sec.locator("button[data-act=skip]").click()
                sec.locator("button[data-act=again]").click()
                sec.locator("button[data-act=again]").click()
                sec.locator("button[data-act=start]").click()
                pg.wait_for_timeout(400)
                sec.locator("button[data-act=skip]").click()
                check(pg.evaluate(STATE)["ends"] == 1, f"{label} (e) 続けて押しても終わりの欄は1つ", fails)
                check(pg.evaluate(STATE)["over"] <= 0, f"{label} (g) 終わったあとも横にはみ出さない", fails)

                pg.goto(base + "/game/0440-2A/", wait_until="load")
                pg.locator("section.play button[data-act=skip]").click()
                st = pg.evaluate(STATE)
                check("実際の試合は 1-1 だった（選択肢は「引き分け 1-1」）" in st["end"], f"{label} (i) 実際の結果が出る", fails)
                check(errors == [], f"{label} (h) コンソールのエラー0（{errors[:2]}）", fails)
                ctx.close()

            ctx = b.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce", locale="ja-JP")
            pg = ctx.new_page()
            pg.goto(base + "/game/0441-20/", wait_until="load")
            pg.locator("section.play button[data-act=start]").click()
            pg.wait_for_timeout(300)
            st = pg.evaluate(STATE)
            check(st["ends"] == 1 and st["clock"] == "試合終了", "(f) 動きを減らす設定：すぐに終わりの欄", fails)
            ctx.close()
            b.close()
        srv.shutdown()
        srv2.shutdown()
    print("全部OK" if not fails else f"NG {len(fails)} 件：" + " / ".join(fails), flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
