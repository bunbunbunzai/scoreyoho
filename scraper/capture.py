"""解析の見本（実物のページ）を tests/fixtures/raw に保存する。

この作業環境からは公式サイトに接続できないため、GitHub Actions で手で動かす（.github/workflows/capture.yml）。
script と style を除いて保存する（生のHTMLをそのまま入れない）。
"""
from __future__ import annotations

import re
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import common

OUT = common.ROOT / "tests" / "fixtures" / "raw"
BASE = "https://store.toto-dream.com/dcs/subos/screen"
TOP = BASE + "/pi31/spin049/PGSPIN04901InitWinnerTop.form"
LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleBasket.form"
GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId={c}&holdCntId={h}"
RESULTS = BASE + "/pi40/spin058/PGSPIN05801LnkBasketballMatch.form"
S_LIST = BASE + "/pi31/spin049/PGSPIN04901LnkChooseFromScheduleSuccer.form"          # 公式の綴りのまま（Succer）
S_GAME = BASE + "/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameSuccer.form?commodityId={c}&holdCntId={h}"
S_RESULTS = BASE + "/pi31/spin049/PGSPIN04901LnkCheckKujiResultSoccer.form"
BLEAGUE = ("https://www.bleague.jp/schedule/?data_format=json&year={year}&mon=all&event={event}"
           "&club=&tab={tab}&ha=&fb=2&index=0")
ONCLICK = re.compile(r"fwdVictoryForecast'\s*,\s*'[^']*'\s*,\s*'([0-9A-Z]+)'\s*,\s*'(\d+)'")


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8")
    print("保存:", name, len(text), "文字", flush=True)


def prev_week(html: str, url: str) -> str | None:
    a = BeautifulSoup(html, "html.parser").select_one("a.SPIN067__select__week__btn--prev")
    return urljoin(url, a["href"]) if a and a.get("href") else None


def soccer(toto) -> None:
    """サッカーの見本：販売中と販売前の一覧、試合ページ、くじ結果（今週と前の週）。"""
    _, lst = common.follow(toto, S_LIST)
    save("toto_soccer_list.html", common.strip_page(lst))
    m = ONCLICK.search(lst)
    if m:
        _, game = common.follow(toto, S_GAME.format(c=m.group(1), h=m.group(2)))
        save("toto_soccer_game.html", common.strip_page(game))
    else:
        print("::warning::販売中のサッカーの試合が無かったので toto_soccer_game.html は取れなかった", flush=True)
    url, page = common.follow(toto, S_RESULTS)
    save("toto_soccer_results.html", common.strip_page(page))
    nxt = prev_week(page, url)
    if nxt:
        _, page = common.follow(toto, nxt)
        save("toto_soccer_results_prev.html", common.strip_page(page))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    now = common.now_jst()
    toto = common.PoliteSession(3.0)
    common.follow(toto, TOP)
    _, lst = common.follow(toto, LIST)
    save("toto_list.html", common.strip_page(lst))
    m = ONCLICK.search(lst)
    if m:
        _, game = common.follow(toto, GAME.format(c=m.group(1), h=m.group(2)))
        save("toto_game.html", common.strip_page(game))
    else:
        print("::warning::販売中の試合が無かったので toto_game.html は取れなかった", flush=True)
    url, page = common.follow(toto, RESULTS)
    save("toto_results.html", common.strip_page(page))
    for _ in range(9):
        if "不成立" in page:
            save("toto_results_cancel.html", common.strip_page(page))
            break
        nxt = prev_week(page, url)
        if not nxt:
            break
        url, page = common.follow(toto, nxt)
    else:
        print("::warning::8週さかのぼっても「不成立」の週が無かった", flush=True)
    soccer(toto)
    season = now.year if now.month >= 7 else now.year - 1
    bl = common.PoliteSession(10.0)
    for name, tab, event in (("premier", 1, 2), ("one", 2, 7)):
        r = bl.get(BLEAGUE.format(year=season, event=event, tab=tab))
        save(f"bleague_{name}.json", r.text)
        time.sleep(1)
    save("captured.txt", now.strftime("%Y%m%d") + "\n")


if __name__ == "__main__":
    main()
