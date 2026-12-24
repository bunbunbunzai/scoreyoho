"""見張り。欠けがあれば一覧を出して 1 で終わる。

- `--date D`：試合のあった日に、daily の朝（morn）と夜（night）の完了印（data/runs/<日付>-<回>.done）があるか。
  起動そのものが落ちた回は、失敗の通知（alert.yml の workflow_run）に出ないので、翌日の未明にこれで見張る。
  あわせて、くじの対象なのに予報ファイルの無い試合（「予報なし」のまま締切を過ぎた試合）が無いかも見る。
  alert.yml は pip install をしないので、この使い方では標準ライブラリだけで動くようにする（bleague は使う所で読み込む）。
- `--results --date D`：その日の試合ごとに、くじの結果と、Bリーグ公式の最終スコアがあるか（次の朝の daily で見る）。
  取得がページの変更などで黙って0件になっても、ここで気づける。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date as Date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import teams  # noqa: E402

PHASES = ("morn", "night")
LEAGUE_FILE = {"B.PREMIER": "premier", "B.ONE": "one"}


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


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


def missing_preds(root: Path, date: str) -> list[str]:
    """くじの対象なのに、予報ファイルの無い試合。"""
    games = _load(root / "data" / "winner" / "games" / f"{date}.json")
    return [f"{gid} {g.get('home')} vs {g.get('away')}" for gid, g in sorted(games.items())
            if not (root / "predictions" / date / f"{gid}.json").exists()]


def missing_results(root: Path, date: str) -> list[str]:
    """その日の試合のうち、くじの結果か、Bリーグ公式の最終スコア（FINAL）が無いもの。不成立の試合はBリーグ側を見ない。"""
    import bleague
    data = root / "data"
    games = _load(data / "winner" / "games" / f"{date}.json")
    results = _load(data / "winner" / "results.json")
    season = bleague.season_of(Date(int(date[:4]), int(date[4:6]), int(date[6:8])))
    cache: dict[str, list[dict]] = {}
    out = []
    for gid, g in sorted(games.items()):
        name = f"{gid} {g['home']} vs {g['away']}"
        r = results.get(gid)
        if not r:
            out.append(f"{name}：くじの結果が無い")
        if (r or {}).get("status") == "不成立" or g.get("league") not in LEAGUE_FILE:
            continue
        lf = LEAGUE_FILE[g["league"]]
        if lf not in cache:
            cache[lf] = list(_load(data / "bleague" / str(season) / f"{lf}.json").values())
        b = teams.match(g, cache[lf])
        if not b or b.get("state") != "FINAL":
            out.append(f"{name}：Bリーグ公式の最終スコアが無い")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--results", action="store_true", help="完了印でなく、試合ごとの結果の有無を見る")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args(argv)
    if a.results:
        m = missing_results(Path(a.root), a.date)
        for line in m:
            print(f"::error::{a.date} {line}")
        print(f"{a.date}: 結果の欠け {len(m)} 件")
        return 1 if m else 0
    m = missing(Path(a.root), a.date)
    p = missing_preds(Path(a.root), a.date)
    if m:
        print(f"{a.date} は試合のあった日だが、完了印の無い回がある: {' '.join(m)}")
    if p:
        print(f"{a.date} に、予報の無いまま締切を過ぎた試合が {len(p)} 件ある: {'、'.join(p)}")
    if m or p:
        return 1
    print(f"{a.date}: 問題なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
