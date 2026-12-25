"""AI が決めた数から、選択肢ごとの確率・◎〇▲・自信度を計算する。
バスケ：「ホームから見た点差の見込み（mu）とばらつき（sigma）」から16通り。
サッカー：「ホームの得点の見込み（lh）とアウェイの得点の見込み（la）」から18通り（計算は soccer.py）。

バスケの確率の求め方：

ホームから見た点差を平均 mu・標準偏差 sigma の正規分布とし、整数の点差 k の確率を
Φ((k+0.5−mu)/σ) − Φ((k−0.5−mu)/σ) とする。規定時間の同点の確率は、延長が小差で決まるので、
ホームの1～3点差とアウェイの1～3点差に半分ずつ足す。100倍して切り捨て、足りない分を端数の大きい順
（同じなら番号の小さい順）に1ずつ配る。
式の版が2以上の予報は、切り捨ての前に点差の帯ごとの補正（版3は BAND_MULT、版2は BAND_MULT_V2）を掛ける。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bands
import common
import soccer

MARKS = ["◎", "〇", "▲"]


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def tie_prob(mu: float, sigma: float) -> float:
    """規定の時間で同点（延長戦）になる確率。band_probs では、この分をホームとアウェイの「1～3点差」に半分ずつ足している。"""
    return _phi((0.5 - mu) / sigma) - _phi((-0.5 - mu) / sigma)


# 予報の式の版。予報ファイルの "model" の欄に書く。この欄が無く、確率がもう書いてある予報は、前の式（1）で作ったものとして扱い、書き換えない。
# 2：2026-12-13 から（バスケ：点差の帯ごとの補正と新しい区切り。サッカー：自信度を得点の見込みの差で決める）。
# 3：2026-12-19 の試合から（バスケ：強さの指標の寄せ方を弱め、補正と区切りを530試合で決め直した。AIは目安の数を動かさない。サッカーの計算は2と同じ）。
# 4：2026-12-27 の試合から（バスケ：点差の目安に、けが人の補正（form.injury_points）を足す。確率・補正・区切りの計算は3と同じ。
#    あわせて、くもり（自信度 C）の試合を「見送り」として成績を分けて数える（score.SKIP_FROM）。サッカーの計算は2・3と同じ）。
MODEL = 4
MODEL4_FROM = "20261227"


def model_on(date: str | None) -> int:
    """その日の試合に新しく作る予報の版。"""
    return 3 if date and str(date) < MODEL4_FROM else MODEL

# 点差の帯ごとの補正（1～3・4～6・7～9・10～14・15～19・20～24・25～29・30点差以上の順。ホームの勝ちとアウェイの勝ちに同じ値を掛ける）。
# 正規分布のままだと 1～3点差を多く、7～9点差を少なく見積もる（終盤のファウルゲームなどで点差が開くため）ので、
# 今季の終わった試合で「実際に出た回数 ÷ 補正なしの確率の合計」（試合の少ない帯は 1 に寄せる）を掛けて、合計が1になるように割り直す。
# 2026-12-18：今季の530試合（強さの指標の寄せ方 RATING_LAMBDA=2）で決めた（scripts/fit_forecast.py）。月に1回ほど決め直す。
BAND_MULT = [0.73, 1.15, 1.18, 0.98, 0.96, 1.03, 1.15, 0.95]
# 版2（2026-12-13〜12-18 の予報）の補正。今季の492試合で決めた値。
BAND_MULT_V2 = [0.7, 1.08, 1.18, 0.97, 0.95, 1.06, 1.19, 1.1]


def mult_for(model: int) -> list[float] | None:
    """その版の点差の帯ごとの補正（版1は補正なし）。"""
    return BAND_MULT if model >= 3 else BAND_MULT_V2 if model == 2 else None


def raw_band_probs(mu: float, sigma: float, options: list[dict], mult: list[float] | None) -> list[float]:
    """16通りの確率（0〜1・合計1）。mult は点差の帯ごとの補正（None なら掛けない）。"""
    F = lambda x: _phi((x - mu) / sigma)  # noqa: E731
    tie = F(0.5) - F(-0.5)
    raw = []
    for i, o in enumerate(options):
        lo, hi = o["lo"], o["hi"]
        if o["side"] == "home":
            p = (1.0 if hi is None else F(hi + 0.5)) - F(lo - 0.5)
        else:
            p = F(-lo + 0.5) - (0.0 if hi is None else F(-hi - 0.5))
        if lo == 1:
            p += tie / 2
        raw.append(p * (mult[i % len(mult)] if mult else 1.0))
    total = sum(raw)
    return [p / total for p in raw]


def band_probs(mu: float, sigma: float, options: list[dict], mult: list[float] | None = None) -> list[int]:
    """16通りの確率（%の整数・合計100）。mult を渡すと点差の帯ごとの補正を掛ける（いまの式は BAND_MULT を渡す）。"""
    raw = [p * 100 for p in raw_band_probs(mu, sigma, options, mult)]
    out = [math.floor(x) for x in raw]
    rest = 100 - sum(out)
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[:rest]:
        out[i] += 1
    return out


def marks_from(probs: list[int]) -> dict[str, int]:
    """確率の大きい順に ◎〇▲（同じ確率は番号の小さいほうを先に）。値は選択肢の番号。"""
    order = sorted(range(len(probs)), key=lambda i: (-probs[i], i))
    return {m: order[k] + 1 for k, m in enumerate(MARKS)}


# 自信度の区切り（◎〇▲の確率の合計）。2026-12-18：いまの式を今季の530試合に当てはめたとき、A・B・C がおよそ3分の1ずつになる値。
# 前半の試合で決めた区切りを後半の265試合で確かめると、◎〇▲のどれかが当たった割合は A 47%・B 40%・C 33% だった
# （scripts/fit_forecast.py）。月に1回ほど決め直す。
CONF_A, CONF_B = 36, 32
# 版2（2026-12-13〜12-18）の区切り。492試合で決めた値。
CONF_A_V2, CONF_B_V2 = 34, 31
# 前の式（model 1）の区切り。12月4日までの411試合を、平均得失点差からの目安で予報したとき、およそ3分の1ずつになる値だった。
CONF_A_V1, CONF_B_V1 = 33, 31


def confidence(probs: list[int], marks: dict, model: int = MODEL) -> str:
    """バスケの自信度：◎〇▲の確率の合計で A（区切り以上）・B・C。区切りは式の版ごと。"""
    s = sum(probs[marks[m] - 1] for m in MARKS)
    a, b = (CONF_A, CONF_B) if model >= 3 else (CONF_A_V2, CONF_B_V2) if model == 2 else (CONF_A_V1, CONF_B_V1)
    return "A" if s >= a else "B" if s >= b else "C"


def model_of(pred: dict) -> int:
    """その予報の式の版。"model" の欄があればその値。無ければ、確率がもう書いてある予報は 1（前の式）、まだの予報は試合の日で決まる版。"""
    if pred.get("model") is not None:
        return int(pred["model"])
    return 1 if "probs" in pred else model_on(pred.get("date"))


def is_soccer(pred: dict, game: dict | None = None) -> bool:
    """サッカーの予報か。試合があれば試合の競技で、無ければ予報の sport の欄で決める。"""
    return (game if game is not None else pred).get("sport") == "soccer"


def finalize(pred: dict, options: list[dict], game: dict | None = None) -> dict:
    """予報に probs・marks・confidence を入れて返す。サッカーの試合の予報には sport も、いまの式の予報には model も入れる。"""
    model = model_of(pred)
    if is_soccer(pred, game):
        lh, la = float(pred["lh"]), float(pred["la"])
        probs = soccer.probs(lh, la)
        marks = marks_from(probs)
        pred["sport"] = "soccer"
        pred["confidence"] = soccer.confidence(lh, la) if model >= 2 else soccer.confidence_v1(probs, marks)
    else:
        probs = band_probs(float(pred["mu"]), float(pred["sigma"]), options, mult_for(model))
        marks = marks_from(probs)
        pred["confidence"] = confidence(probs, marks, model)
    if model >= 2:
        pred["model"] = model
    pred["probs"] = probs
    pred["marks"] = marks
    return pred


def read_pred(path: Path) -> dict | None:
    """公開と採点に使える予報ファイルの中身。壊れた JSON や、要る欄（gid・確率・◎〇▲・見込みの数）の欠けたものは、
    エラーを表示して None（呼ぶ側はその1試合だけ飛ばす。1つの壊れたファイルで、採点とサイトの全部を止めないため）。"""
    try:
        pred = json.loads(path.read_text(encoding="utf-8"))
        nums = ("lh", "la") if is_soccer(pred) else ("mu", "sigma")
        ok = (pred["gid"] == path.stem and all(isinstance(pred[k], (int, float)) for k in nums)
              and len(pred["probs"]) == (18 if is_soccer(pred) else 16)
              and all(1 <= pred["marks"][m] <= len(pred["probs"]) for m in MARKS))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if ok:
        return pred
    print(f"::error::予報ファイルが壊れているか、要る欄が無い（この試合だけ飛ばす）: {path.parent.name}/{path.name}", flush=True)
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="その日の予報ファイルに確率・印・自信度を書き込む")
    ap.add_argument("--date", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    games = common.load_json(f"winner/games/{a.date}.json", default={})
    options = None
    d = common.pred_dir() / a.date
    n = bad = 0
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        game = games.get(p.stem)
        try:
            pred = json.loads(p.read_text(encoding="utf-8"))
            if not is_soccer(pred, game) and options is None:
                options = bands.load_options()
            pred = finalize(pred, options or [], game)
        except (KeyError, TypeError, ValueError):
            print(f"::error::{p.stem}: 予報の数が読めない（サッカーは lh・la、バスケは mu・sigma を書く）", flush=True)
            bad += 1
            continue
        n += 1
        if a.write:
            common.write_text(p, json.dumps(pred, ensure_ascii=False, indent=1) + "\n")
        else:
            print(pred["gid"], pred["marks"], pred["confidence"])
    print(f"{a.date}：{n} 試合" + (f"（{bad} 件は計算できなかった）" if bad else ""), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
