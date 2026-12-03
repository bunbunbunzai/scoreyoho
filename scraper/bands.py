"""WINNER（バスケ）の16通りの選択肢（勝つチーム × 点差の区分）。

区分の境目は公式の試合ページの文から読み取り、data/winner/basket_options.json に保存して使う（決め打ちしない）。
"""
from __future__ import annotations

import re
import unicodedata

import common

PATH = "winner/basket_options.json"
_RANGE = re.compile(r"(\d+)~(\d+)点差")
_OVER = re.compile(r"(\d+)点差以上")


def normalize(text: str) -> str:
    """NFKC にそろえ、波ダッシュ（〜）も「~」にする。"""
    return unicodedata.normalize("NFKC", text).replace("〜", "~")


def parse_band(text: str) -> tuple[int, int | None]:
    """「1～3点差」→(1, 3)、「30点差以上」→(30, None)。それ以外は ValueError。"""
    t = normalize(text)
    m = _OVER.search(t)
    if m:
        return int(m.group(1)), None
    m = _RANGE.search(t)
    if m:
        return int(m.group(1)), int(m.group(2))
    raise ValueError(f"点差の区分が読めない: {text}")


def options_from_labels(labels: list[str]) -> list[dict]:
    """試合ページの16個の文（前の8個がホーム勝利、後ろの8個がアウェイ勝利）から選択肢を作る。"""
    if len(labels) != 16:
        raise ValueError(f"選択肢が16個でない: {len(labels)}個")
    out = []
    for i, text in enumerate(labels):
        lo, hi = parse_band(text)
        out.append({"no": i + 1, "side": "home" if i < 8 else "away", "lo": lo, "hi": hi})
    return out


def option_for(home_score: int, away_score: int, options: list[dict]) -> int:
    """最終スコア（延長を含む）から、当たりの選択肢の番号。"""
    margin = home_score - away_score
    if margin == 0:
        raise ValueError("同点はバスケの結果にならない")
    side = "home" if margin > 0 else "away"
    d = abs(margin)
    for o in options:
        if o["side"] == side and o["lo"] <= d and (o["hi"] is None or d <= o["hi"]):
            return o["no"]
    raise ValueError(f"どの区分にも入らない点差: {margin}")


def band_text(o: dict) -> str:
    """「1～3点差」「30点差以上」。"""
    return f"{o['lo']}点差以上" if o["hi"] is None else f"{o['lo']}～{o['hi']}点差"


def label(no: int, options: list[dict], home: str, away: str) -> str:
    """選択肢の文（例「奈良勝利10～14点差」）。"""
    o = options[no - 1]
    team = home if o["side"] == "home" else away
    return f"{team}勝利{band_text(o)}"


def save_options(options: list[dict]) -> None:
    """選択肢を保存する。前と違えば止める（区分が変わったら人が確かめる）。"""
    old = common.load_json(PATH)
    if old is not None and old != options:
        raise RuntimeError("点差の区分が変わった。公式の説明を確かめてから basket_options.json を消して取り直す")
    if old is None:
        common.save_json(PATH, options)


def load_options() -> list[dict]:
    opts = common.load_json(PATH)
    if not opts:
        raise RuntimeError("選択肢がまだ無い（toto.py odds を先に動かす）")
    return opts
