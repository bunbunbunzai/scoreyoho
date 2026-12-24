"""テストの共通の道具。scraper と site を import できるようにし、見本の読み込みと偽物を用意する。"""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for _sub in ("scraper", "site", "tests"):
    _p = str(ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 画像の作り置きは、リポジトリの中でなく一時フォルダに（並べて走らせるときは、組ごとに分ける）
os.environ.setdefault("IMG_CACHE", os.path.join(tempfile.gettempdir(), "scoreyoho-imgcache-" + os.environ.get("PYTEST_XDIST_WORKER", "main")))

RAW = ROOT / "tests" / "fixtures" / "raw"


def raw(name: str) -> str:
    """tests/fixtures/raw のファイルを読む。"""
    return (RAW / name).read_text(encoding="utf-8")


def capture_day() -> date:
    """見本を取った日（tests/fixtures/raw/captured.txt の YYYYMMDD）。"""
    s = (RAW / "captured.txt").read_text(encoding="utf-8").strip()
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    """データの置き場（SCORE_DATA_DIR）を一時フォルダにする。"""
    monkeypatch.setenv("SCORE_DATA_DIR", str(tmp_path))
    return tmp_path


class FakeResponse:
    def __init__(self, url: str, text: str):
        self.url = url
        self.text = text
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None


class FakeSession:
    """get と post の呼び出しを calls に記録し、決めた HTML を返す偽物。"""

    def __init__(self, get_html: str, post_html: str):
        self.get_html = get_html
        self.post_html = post_html
        self.calls = []

    def get(self, url, **kw):
        self.calls.append(("GET", url))
        return FakeResponse(url, self.get_html)

    def post(self, url, data=None, **kw):
        self.calls.append(("POST", url))
        return FakeResponse(url, self.post_html)


@pytest.fixture
def fake_session(request):
    """get は テストのモジュールの CC07、post は「<html>本文</html>」を返す。"""
    return FakeSession(getattr(request.module, "CC07", ""), "<html>本文</html>")
