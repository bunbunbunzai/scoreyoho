"""チーム名の表記合わせと、くじの試合と Bリーグ公式の試合の対応付け。"""
from __future__ import annotations

import unicodedata

# Bリーグ公式の表記 → くじの表記（違いが見つかったら足す。2026-12-04 の見本では違いは無かった）
ALIASES: dict[str, str] = {}


def norm(name: str) -> str:
    """全角・半角をそろえ、前後の空白を除き、表記の違いを直す。"""
    n = unicodedata.normalize("NFKC", name or "").strip()
    return ALIASES.get(n, n)


def match(game: dict, bgames: list[dict]) -> dict | None:
    """同じ日付でホーム・アウェイが同じ BGame がちょうど1つならそれ。0か2つ以上なら None。"""
    h, a = norm(game["home"]), norm(game["away"])
    hits = [b for b in bgames if b.get("date") == game["date"] and norm(b["home"]) == h and norm(b["away"]) == a]
    return hits[0] if len(hits) == 1 else None


def unknown_teams(games: list[dict], bgames: list[dict]) -> list[str]:
    """同じリーグの BGame に一度も出てこない、くじ側のチーム名（並べ替えて重複なし）。"""
    known: dict[str, set[str]] = {}
    for b in bgames:
        s = known.setdefault(b.get("league", ""), set())
        s.add(norm(b["home"]))
        s.add(norm(b["away"]))
    out = set()
    for g in games:
        names = known.get(g.get("league", ""), set())
        for t in (g["home"], g["away"]):
            if norm(t) not in names:
                out.add(t)
    return sorted(out)
