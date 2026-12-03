"""画像の作り置き（keiba-ai の site/imgutil.py から、使う部分だけ）。

サイトは毎回まっさらな _site に作るので、中身が変わらない共有画像は作り置きから写すだけにする。
作り置きの場所は環境変数 IMG_CACHE（既定はリポジトリ直下の .imgcache。git には入れない）。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import time
from pathlib import Path

CACHE = Path(os.environ.get("IMG_CACHE") or Path(__file__).resolve().parent.parent / ".imgcache")
KEEP_DAYS = 45


def cached(out: Path, key_parts: tuple, make) -> None:
    """key_parts が同じなら作り置きを写す。無ければ make(out) で作って、作り置きにも置く。"""
    key = hashlib.sha1(repr(key_parts).encode("utf-8")).hexdigest()
    hit = CACHE / key[:2] / (key + out.suffix)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if hit.exists():
            shutil.copyfile(hit, out)
            os.utime(hit, None)  # 使った印（古いものを消すときの目安）
            return
    except OSError:
        pass
    make(out)
    try:
        hit.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out, hit)
    except OSError:
        pass


def prune() -> int:
    """KEEP_DAYS 日使われていない作り置きを消す。消した数を返す。"""
    n, limit = 0, time.time() - KEEP_DAYS * 86400
    if CACHE.exists():
        for f in CACHE.glob("*/*"):
            try:
                if f.stat().st_mtime < limit:
                    f.unlink()
                    n += 1
            except OSError:
                pass
    return n


def file_sig(p: Path) -> str:
    """ファイルの中身の目印（変わったら作り置きを使わない）。"""
    try:
        st = p.stat()
        return f"{p.name}:{st.st_size}:{hashlib.sha1(p.read_bytes()).hexdigest()[:16]}"
    except OSError:
        return ""
