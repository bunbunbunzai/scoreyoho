"""試合のあった日に、daily の朝（morn）と夜（night）の完了印（data/runs/<日付>-<回>.done）があるかを調べる。

起動そのものが落ちた回は、失敗の通知（alert.yml の workflow_run）に出ないので、翌日の未明にこれで見張る。
使い方: python scripts/check_runs.py --date 20261204   … 欠けがあれば一覧を出して 1 で終わる
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PHASES = ("morn", "night")


def had_games(root: Path, date: str) -> bool:
    """その日にくじの対象の試合があったか（試合の一覧のファイルに1試合以上）。"""
    try:
        return bool(json.loads((root / "data" / "winner" / "games" / f"{date}.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def missing(root: Path, date: str) -> list[str]:
    """試合のあった日なら、完了印の無い回の一覧。試合の無い日は空。"""
    if not had_games(root, date):
        return []
    return [p for p in PHASES if not (root / "data" / "runs" / f"{date}-{p}.done").exists()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args(argv)
    m = missing(Path(a.root), a.date)
    if m:
        print(f"{a.date} は試合のあった日だが、完了印の無い回がある: {' '.join(m)}")
        return 1
    print(f"{a.date}: 問題なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
