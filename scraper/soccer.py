"""WINNER（サッカー）の18通りの選択肢と、その確率。

選択肢の番号は公式の番号のまま：1〜7 ホームの勝ち（1-0・2-0・2-1・3-0・3-1・3-2・4得点以上）、
8〜14 アウェイの勝ち（0-1・0-2・1-2・0-3・1-3・2-3・4得点以上）、15〜18 引き分け（0-0・1-1・2-2・3得点以上どうし）。
90分の結果。スコアはいつも「ホーム−アウェイ」の順に書く。
確率は、ホームの得点とアウェイの得点を、それぞれの見込み（lh・la）を平均とする独立なポアソン分布として計算する。
"""
from __future__ import annotations

import math

_HOME = [(1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (3, 2)]
_DRAW = [(0, 0), (1, 1), (2, 2)]
OUTCOMES = ([{"no": i + 1, "side": "home", "hs": h, "as": a} for i, (h, a) in enumerate(_HOME)]
            + [{"no": 7, "side": "home", "hs": None, "as": None}]
            + [{"no": i + 8, "side": "away", "hs": a, "as": h} for i, (h, a) in enumerate(_HOME)]
            + [{"no": 14, "side": "away", "hs": None, "as": None}]
            + [{"no": i + 15, "side": "draw", "hs": h, "as": a} for i, (h, a) in enumerate(_DRAW)]
            + [{"no": 18, "side": "draw", "hs": None, "as": None}])
_BY_SCORE = {(o["hs"], o["as"]): o["no"] for o in OUTCOMES if o["hs"] is not None}
DISPLAY = list(range(1, 8)) + list(range(15, 19)) + list(range(8, 15))   # ページでの並び：ホームの勝ち・引き分け・アウェイの勝ち
MARKS = ["◎", "〇", "▲"]
MAX_GOALS = 15

# 自信度の区切り（◎〇▲の確率の合計）。今季の過去の試合を「データからの目安」で予報したとき、A・B・C がおよそ3分の1ずつになる値
# （2026-12-08：443試合で A 38%・B 25%・C 36%。◎〇▲のどれかが当たった割合は A 33%・B 34%・C 35% で、差は誤差の範囲）。
CONF_A, CONF_B = 33, 31


def no_for(hs: int, as_: int) -> int:
    """90分のスコアから、当たりの選択肢の番号。"""
    if (hs, as_) in _BY_SCORE:
        return _BY_SCORE[(hs, as_)]
    return 7 if hs > as_ else 14 if hs < as_ else 18


def label(no: int, home: str, away: str) -> str:
    """サイトに出す文（例「柏勝利 1-0」「引き分け 1-1」「福岡勝利 4得点以上」）。"""
    o = OUTCOMES[no - 1]
    if o["side"] == "draw":
        return "引き分け 3-3以上" if o["hs"] is None else f"引き分け {o['hs']}-{o['as']}"
    team = home if o["side"] == "home" else away
    return f"{team}勝利 4得点以上" if o["hs"] is None else f"{team}勝利 {o['hs']}-{o['as']}"


def short(no: int) -> str:
    """図の目盛りに出す短い文（「1-0」「4点〜」「3-3〜」）。"""
    o = OUTCOMES[no - 1]
    if o["hs"] is None:
        return "3-3〜" if o["side"] == "draw" else "4点〜"
    return f"{o['hs']}-{o['as']}"


def official(no: int, home: str, away: str) -> str:
    """公式の試合ページの文（ページの形が変わっていないかを確かめるのに使う）。"""
    o = OUTCOMES[no - 1]
    if o["hs"] is not None:
        return f"{o['hs']} - {o['as']}"
    if o["side"] == "draw":
        return "両チーム3得点以上で引き分け"
    return f"{home if o['side'] == 'home' else away}が4得点以上で勝利"


def _pois(lam: float, k: int) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def raw_probs(lh: float, la: float) -> list[float]:
    """18通りの確率（0〜1。番号順）。"""
    ph = [_pois(lh, k) for k in range(MAX_GOALS + 1)]
    pa = [_pois(la, k) for k in range(MAX_GOALS + 1)]
    out = [0.0] * 18
    for h in range(MAX_GOALS + 1):
        for a in range(MAX_GOALS + 1):
            out[no_for(h, a) - 1] += ph[h] * pa[a]
    total = sum(out)
    return [x / total for x in out]


def probs(lh: float, la: float) -> list[int]:
    """18通りの確率（%の整数・合計100）。切り捨てて、足りない分を端数の大きい順（同じなら番号の小さい順）に1ずつ配る。"""
    raw = [x * 100 for x in raw_probs(lh, la)]
    out = [math.floor(x) for x in raw]
    order = sorted(range(18), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[:100 - sum(out)]:
        out[i] += 1
    return out


def wdl(p: list[int]) -> tuple[int, int, int]:
    """（ホームの勝ち, 引き分け, アウェイの勝ち）の確率の合計。"""
    return sum(p[:7]), sum(p[14:]), sum(p[7:14])


def confidence(p: list[int], marks: dict) -> str:
    """◎〇▲の確率の合計で A・B・C。"""
    s = sum(p[marks[m] - 1] for m in MARKS)
    return "A" if s >= CONF_A else "B" if s >= CONF_B else "C"
