"""いくつかのテストで使う、小さな手作りのデータ。"""
from datetime import datetime

import bands
from common import JST

B = ["1～3点差", "4～6点差", "7～9点差", "10～14点差", "15～19点差", "20～24点差", "25～29点差", "30点差以上"]
OPTS = bands.options_from_labels([f"横浜BC勝利{b}" for b in B] + [f"島根勝利{b}" for b in B])

GAME = {"gid": "0440-51", "hold": "0440", "commodity": "51", "league": "B.PREMIER", "section": "", "date": "20261204",
        "tipoff": "19:05", "venue": "横浜BT", "home": "横浜BC", "away": "島根", "home_tid": "320", "away_tid": "343",
        "deadline": "2026-12-04T18:55:00+09:00", "kai": 440, "home_full": "横浜ビー・コルセアーズ", "away_full": "島根スサノオマジック"}

# 横浜BC は 3勝0敗、島根は 1勝2敗（直接対決 1試合）
BG = [
    {"key": "1", "league": "B.PREMIER", "date": "20261121", "tipoff": "15:05", "home": "横浜BC", "away": "A", "home_score": 80, "away_score": 70, "state": "FINAL"},
    {"key": "2", "league": "B.PREMIER", "date": "20261122", "tipoff": "15:05", "home": "B", "away": "横浜BC", "home_score": 70, "away_score": 75, "state": "FINAL"},
    {"key": "3", "league": "B.PREMIER", "date": "20261129", "tipoff": "14:05", "home": "横浜BC", "away": "島根", "home_score": 85, "away_score": 80, "state": "FINAL"},
    {"key": "4", "league": "B.PREMIER", "date": "20261121", "tipoff": "18:05", "home": "島根", "away": "C", "home_score": 90, "away_score": 80, "state": "FINAL"},
    {"key": "5", "league": "B.PREMIER", "date": "20261122", "tipoff": "18:05", "home": "D", "away": "島根", "home_score": 88, "away_score": 70, "state": "FINAL"},
]

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=JST)


def pred(**kw) -> dict:
    """forecast.finalize 前の予報（AI が書く部分）。"""
    p = {"gid": "0440-51", "date": "20261204", "league": "B.PREMIER", "home": "横浜BC", "away": "島根", "phase": "前日夜",
         "mu": 3.0, "sigma": 12.0, "summary": "横浜BCがわずかに上回る見込みだ。", "points": ["ホームで5勝2敗", "島根は前の試合から中1日"],
         "updates": [{"at": "2026-12-03T21:15:00+09:00", "text": "前日夜の予報"}], "made_by": "定期タスク"}
    p.update(kw)
    return p
