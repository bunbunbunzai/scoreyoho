"""出場記録から、試合シミュレーションに出す選手を選ぶ（通信をしない純粋な関数だけ）。

保存の形（data/players/<sport>.json、sport は basket・soccer）：
  {"teams": {チーム名: [{"key": str, "date": "YYYYMMDD", "players": [{"name", "st", "sec", "pos"}]}]}, "seen": [key…]}
チーム名は teams.norm を通したくじの表記。チームごとに日付の新しい順で5試合まで持つ。
"""
from __future__ import annotations

import re
import unicodedata

import teams

KEEP = 5            # チームごとに持つ試合数
MIN_GAMES = 3       # これ未満なら選ばない
BASKET_N = 5
FIELD_N = 10        # サッカーのフィールドの人数（GK を除く）
_POS_ORDER = {"DF": 0, "MF": 1, "FW": 2}
_KANJI_KANA = re.compile(r"[぀-ゟ一-鿿]")


def add_game(store: dict, key: str, date: str, sides: dict[str, list[dict]]) -> None:
    """1試合の出場記録を足す。同じ key は2回入れない。チームごとに新しい5試合だけ残す。"""
    seen = store.setdefault("seen", [])
    if key in seen:
        return
    seen.append(key)
    by_team = store.setdefault("teams", {})
    for team, plist in sides.items():
        games = by_team.setdefault(teams.norm(team), [])
        games.append({"key": key, "date": date, "players": [dict(x) for x in plist]})
        games.sort(key=lambda g: (g["date"], g["key"]), reverse=True)
        del games[KEEP:]


def short_name(name: str) -> str:
    """表示名。漢字かひらがなを含み空白で区切られていれば名字、そうでなく「・」があれば最後の区切り、どちらでもなければそのまま。"""
    n = unicodedata.normalize("NFKC", name or "").strip()
    parts = n.split()
    if _KANJI_KANA.search(n) and len(parts) > 1:
        return parts[0]
    if "・" in n:
        return n.split("・")[-1]
    return n


def _rank(games: list[dict]) -> list[dict]:
    """直近5試合で、先発の回数 → 出場秒数の合計 → 名前の順に並べた選手（pos は一番新しい記録のもの）。"""
    acc: dict[str, dict] = {}
    for g in sorted(games, key=lambda g: g["date"], reverse=True)[:KEEP]:
        for x in g["players"]:
            a = acc.setdefault(x["name"], {"name": x["name"], "starts": 0, "sec": 0, "pos": x.get("pos", "")})
            a["starts"] += 1 if x.get("st") else 0
            a["sec"] += int(x.get("sec") or 0)
    return sorted(acc.values(), key=lambda a: (-a["starts"], -a["sec"], a["name"]))


def lineup(games: list[dict], sport: str) -> list[dict]:
    """試合ページに出す選手 [{"n": フルネーム, "s": 表示名, "pos": pos}]。足りなければ []。"""
    if len(games) < MIN_GAMES:
        return []
    ranked = _rank(games)
    if sport == "soccer":
        gks = [a for a in ranked if a["pos"] == "GK"]
        field = [a for a in ranked if a["pos"] != "GK"][:FIELD_N]
        if not gks or len(field) < FIELD_N:
            return []
        field.sort(key=lambda a: _POS_ORDER.get(a["pos"], 3))   # sort は安定。同じ中では選んだ順
        chosen = [gks[0]] + field
    else:
        chosen = ranked[:BASKET_N]
        if len(chosen) < BASKET_N:
            return []
    shorts = [short_name(a["name"]) for a in chosen]
    out = []
    for a, s in zip(chosen, shorts):
        if shorts.count(s) > 1:
            s = "".join(unicodedata.normalize("NFKC", a["name"]).split())
        out.append({"n": a["name"], "s": s, "pos": a["pos"]})
    return out


def for_game(store: dict, home: str, away: str, sport: str) -> dict | None:
    """両チームとも選べれば {"home": […], "away": […]}。片方でも [] なら None。"""
    by_team = store.get("teams", {})
    h = lineup(by_team.get(teams.norm(home), []), sport)
    a = lineup(by_team.get(teams.norm(away), []), sport)
    if not h or not a:
        return None
    return {"home": h, "away": a}
