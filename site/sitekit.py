"""ページの文を作る小さな関数（単体で確かめられる）。"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

_SCRAPER = str(Path(__file__).resolve().parent.parent / "scraper")
if _SCRAPER not in sys.path:
    sys.path.insert(0, _SCRAPER)

import bands  # noqa: E402
import common  # noqa: E402
import score  # noqa: E402

MARKS = ["◎", "〇", "▲"]


def fmt_md(d: str) -> str:
    """「20261204」→「12月4日（金）」。"""
    return common.md_jp(d)


def roi_text(stake: int, ret: int) -> str:
    """回収率の表示。購入0は「—」。"""
    return "—" if not stake else f"{ret / stake * 100:.1f}%"


def _win_mark(row: dict) -> str | None:
    win = score._int(row.get("win_no"))
    for m in MARKS:
        if score._int(row.get(score.MARK_COL[m])) == win:
            return m
    return None


def result_line(row: dict | None, deadline_passed: bool) -> str:
    """試合ページの「結果」の1行。購入・払戻は score.stake_return で出す。"""
    if not row:
        return "結果待ち" if deadline_passed else "試合前"
    if row.get("status") == "不成立":
        return "不成立（試合中止）"
    sr = score.stake_return(row)
    if sr is None:
        return "結果待ち"
    stake, ret = sr
    money = f"（◎〇▲を各200円：購入{stake:,}円・払戻{ret:,}円）"
    est = "　※払戻は推定" if str(row.get("est")) == "1" else ""
    if row.get("status") == "特払":
        return f"特払い{money}{est}"
    m = _win_mark(row)
    verdict = f"{m}的中" if m else "外れ"
    return f"{row['home_score']}-{row['away_score']}　{row['label']}　{verdict}{money}{est}"


def result_short(row: dict | None, deadline_passed: bool) -> str:
    """日付ページの表に出す短い結果。"""
    if not row:
        return "結果待ち" if deadline_passed else "試合前"
    if row.get("status") == "不成立":
        return "不成立（試合中止）"
    if row.get("status") == "特払":
        return "特払い"
    if row.get("status") != "当せん":
        return "結果待ち"
    m = _win_mark(row)
    return f"{row['home_score']}-{row['away_score']} {m + '的中' if m else '外れ'}"


def lead_text(game: dict, pred: dict, options: list[dict]) -> str:
    """試合ページの冒頭の1文。"""
    no = pred["marks"]["◎"]
    return (f"{fmt_md(game['date'])}{game['tipoff']}ティップオフ（{game.get('venue', '')}）。"
            f"AIの予報では「{bands.label(no, options, game['home'], game['away'])}」が最も起きやすく、{pred['probs'][no - 1]}%。")


def deadline_passed(game: dict, now: datetime) -> bool:
    return now >= datetime.fromisoformat(game["deadline"])
