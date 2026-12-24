"""取得の共通処理：礼儀正しい取得、自動送信フォームのたどり方、JSON の読み書き、日本時間。"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
JST = timezone(timedelta(hours=9))
USER_AGENT = "scoreyoho-research/0.1 (+https://github.com/bunbunbunzai/scoreyoho)"
ERROR_TEXT = "システムでエラーが発生しました"


def data_dir() -> Path:
    """データの置き場。環境変数 SCORE_DATA_DIR があればそこ（テスト用）。"""
    return Path(os.environ.get("SCORE_DATA_DIR") or (ROOT / "data"))


DATA_DIR = data_dir()


def pred_dir() -> Path:
    """予報ファイルの置き場（predictions/）。環境変数 SCORE_PRED_DIR があればそこ（テスト用）。"""
    return Path(os.environ.get("SCORE_PRED_DIR") or (ROOT / "predictions"))


class PoliteSession:
    """前のリクエストから min_interval 秒あけて取りに行く。失敗は少し待って2回までやり直す。"""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last = time.monotonic()   # 最初のリクエストの前にも間隔をあける（直前の工程の取得から数えて）
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "ja"})

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if gap < self.min_interval:
            time.sleep(self.min_interval - gap)

    def _send(self, method: str, url: str, **kw) -> requests.Response:
        kw.setdefault("timeout", 30)
        err = None
        for attempt in range(3):
            self._wait()
            try:
                r = self.s.request(method, url, **kw)
                self._last = time.monotonic()
                if r.status_code >= 500:
                    raise requests.HTTPError(f"{r.status_code} {url}")
                r.raise_for_status()
                if not r.encoding or r.encoding.lower() == "iso-8859-1":
                    r.encoding = r.apparent_encoding
                return r
            except requests.RequestException as e:
                self._last = time.monotonic()
                err = e
                time.sleep(5 * (attempt + 1))
        raise err

    def get(self, url: str, **kw) -> requests.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, data: dict, **kw) -> requests.Response:
        return self._send("POST", url, data=data, **kw)


def autopost_form(html: str, base_url: str) -> tuple[str, dict[str, str]] | None:
    """自動送信フォーム（CC07Form）の送り先（絶対URL）と hidden の値。無ければ None。"""
    form = BeautifulSoup(html, "html.parser").find("form", attrs={"name": "CC07Form"})
    if form is None:
        return None
    fields = {i.get("name"): i.get("value", "") for i in form.find_all("input") if i.get("name")}
    return urljoin(base_url, form.get("action", "")), fields


def follow(sess, url: str, max_hops: int = 3) -> tuple[str, str]:
    """GET し、自動送信フォームがあれば POST でたどる。（最終URL, HTML）を返す。"""
    r = sess.get(url)
    final_url, html = r.url, r.text
    for _ in range(max_hops):
        form = autopost_form(html, final_url)
        if form is None:
            break
        action, fields = form
        r = sess.post(action, data=fields)
        final_url, html = r.url, r.text
    if ERROR_TEXT in html:
        raise RuntimeError(f"公式のページがエラーを返した: {url}")
    return final_url, html


def write_text(p: Path, text: str) -> Path:
    """別の名前で書いてから置き換える（途中で止まっても、欠けたファイルを残さない）。"""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:      # 改行は text のまま（台帳の CSV は CRLF）
        f.write(text)
    tmp.replace(p)
    return p


def save_json(rel: str, obj) -> Path:
    """DATA_DIR からの相対パスに JSON を書く（日本語はそのまま）。"""
    return write_text(data_dir() / rel, json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False) + "\n")


def load_json(rel: str, default=None):
    """DATA_DIR からの相対パスの JSON を読む。無ければ default。"""
    p = data_dir() / rel
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def now_jst() -> datetime:
    """今の日本時間。環境変数 NOW_JST（例 2026-12-04T18:00）があればその時刻。"""
    s = os.environ.get("NOW_JST")
    if s:
        return datetime.fromisoformat(s).replace(tzinfo=JST)
    return datetime.now(JST)


WEEKDAYS = "月火水木金土日"


def md_jp(ymd: str) -> str:
    """「20261204」→「12月4日（金）」。"""
    d = datetime(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
    return f"{d.month}月{d.day}日（{WEEKDAYS[d.weekday()]}）"


def strip_page(html: str) -> str:
    """script と style を除いた HTML（解析の見本の保存用）。"""
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    return str(soup)
