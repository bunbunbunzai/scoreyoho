"""採点と台帳（results_ledger.csv）。

既定の買い方は ◎〇▲ を各1口（200円×3）。回収率＝払戻の合計÷購入の合計。
不成立は購入・払戻から除き、件数を別に数える。特払金は買った口数の分だけ払戻に入れる。
くじ結果が取れないまま2日たった試合は、Bリーグ公式の最終スコアと締切前の最後のオッズ×200円で推定し、est=1 と記録する。
"""
from __future__ import annotations

import csv
import io
import json
import sys
from datetime import date, datetime
from pathlib import Path

import bands
import bleague
import common
import forecast
import teams

STRATEGIES = {"◎": ["◎"], "◎〇": ["◎", "〇"], "◎〇▲": ["◎", "〇", "▲"]}
DEFAULT = "◎〇▲"
MARK_COL = {"◎": "honmei", "〇": "taikou", "▲": "tanana"}
COLUMNS = ["date", "gid", "league", "home", "away", "status", "win_no", "label", "home_score", "away_score", "payout_yen",
           "est", "honmei", "taikou", "tanana", "confidence", "made_by", "sport"]
UNIT = 200
# 見送り（2026-12-27 の試合から）：自信度 C（くもり）の試合は、予報は出すが、成績を分けて数える。
# 今季の861試合に、その日より前の記録だけで予報を当てはめると、◎〇▲の的中は A・B が 37.5%、C が 28.4% だった。
# それより前の試合の数え方は変えない。全試合の成績も、いつも並べて出す。
SKIP_FROM = "20261227"
SKIP_CONF = "C"


def _int(v) -> int | None:
    if v is None or v == "":
        return None
    return int(v)


def picks(row: dict, strategy: str = DEFAULT) -> list[int]:
    return [_int(row[MARK_COL[m]]) for m in STRATEGIES[strategy]]


def stake_return(row: dict, strategy: str = DEFAULT) -> tuple[int, int] | None:
    """その買い方での（購入, 払戻）。不成立と結果待ちは None。"""
    status = row.get("status")
    if status not in ("当せん", "特払"):
        return None
    ps = picks(row, strategy)
    stake = UNIT * len(ps)
    pay = _int(row.get("payout_yen")) or 0
    if status == "特払":
        return stake, pay * len(ps)
    return stake, pay if _int(row.get("win_no")) in ps else 0


def _days(a: str, b: str) -> int:
    d = lambda s: date(int(s[:4]), int(s[4:6]), int(s[6:8]))  # noqa: E731
    return (d(b) - d(a)).days


def score_game(pred, game, res, bgame, odds_last, options, today: str) -> dict | None:
    """台帳の1行。結果が無ければ、2日たっていて最終スコアとオッズがあれば推定、それ以外は None（結果待ち）。
    くじ結果の文が読めなかった試合（status「不明」）は、推定でも採点しない。
    当たりの選択肢のオッズが無い・0（票が無い）試合も、払戻を推定できないので結果待ちのままにする。"""
    if res and res.get("status") == "不明":
        return None
    m = pred["marks"]
    row = {"date": game["date"], "gid": game["gid"], "league": game["league"], "home": game["home"], "away": game["away"],
           "honmei": m["◎"], "taikou": m["〇"], "tanana": m["▲"], "confidence": pred.get("confidence", ""),
           "made_by": pred.get("made_by", ""), "sport": game.get("sport") or "basket"}
    if res:
        row.update({"status": res["status"], "win_no": res["win_no"], "label": res["label"], "home_score": res["home_score"],
                    "away_score": res["away_score"], "payout_yen": res["payout_yen"], "est": 0})
    elif (_days(game["date"], today) >= 2 and bgame and bgame.get("state") == "FINAL"
          and bgame.get("home_score") is not None and bgame.get("away_score") is not None and odds_last):
        try:
            win = bands.option_for(bgame["home_score"], bgame["away_score"], options)
        except ValueError:          # 同点など、どの選択肢にもならないスコア
            return None
        o = odds_last["odds"][win - 1] if len(odds_last.get("odds") or []) >= win else None
        if not o:
            return None
        row.update({"status": "当せん", "win_no": win, "label": bands.label(win, options, game["home"], game["away"]),
                    "home_score": bgame["home_score"], "away_score": bgame["away_score"],
                    "payout_yen": int(round(o * UNIT)), "est": 1})
    else:
        return None
    return {k: row.get(k) for k in COLUMNS}


def _load(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _odds_last(path: Path, deadline: str) -> dict | None:
    """締切までの最後のオッズの記録。"""
    if not path.exists():
        return None
    dl = datetime.fromisoformat(deadline)
    last = None
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            if datetime.fromisoformat(r["at"]) <= dl:
                last = r
        except (ValueError, KeyError):
            continue
    return last


def build_ledger(root: Path, today: str | None = None) -> list[dict]:
    """予報ファイルのある試合だけを採点する（日付・gid の順）。root は data/ と predictions/ のある所。"""
    data, preds = root / "data", root / "predictions"
    today = today or common.now_jst().strftime("%Y%m%d")
    options = _load(data / "winner" / "basket_options.json", [])
    results = _load(data / "winner" / "results.json", {})
    rows, bcache = [], {}
    for day_dir in sorted(p for p in preds.glob("*") if p.is_dir()):
        games = _load(data / "winner" / "games" / f"{day_dir.name}.json", {})
        for pf in sorted(day_dir.glob("*.json")):
            game = games.get(pf.stem)
            pred = forecast.read_pred(pf) if game else None
            if not pred:
                continue
            res = results.get(game["gid"])
            bgame = odds = None
            if not res and game.get("sport") != "soccer":      # 推定の採点はバスケだけ（サッカーは、くじ結果が出るまで待つ）
                season = bleague.season_of(datetime.strptime(game["date"], "%Y%m%d").date())
                key = (season, game["league"])
                if key not in bcache:
                    name = {"B.PREMIER": "premier", "B.ONE": "one"}.get(game["league"], "")
                    bcache[key] = list(_load(data / "bleague" / str(season) / f"{name}.json", {}).values())
                bgame = teams.match(game, bcache[key])
                odds = _odds_last(data / "winner" / "odds" / game["date"] / f"{game['gid']}.jsonl", game["deadline"])
            row = score_game(pred, game, res, bgame, odds, options, today) if options or res else None
            if row:
                rows.append(row)
    return rows


def write_ledger(rows: list[dict], path: Path) -> None:
    f = io.StringIO(newline="")
    w = csv.DictWriter(f, fieldnames=COLUMNS)
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in COLUMNS})
    common.write_text(path, f.getvalue())


def read_ledger(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(encoding="utf-8"))) if path.exists() else []


def is_skip(x: dict | None) -> bool:
    """見送りの試合か（予報でも台帳の行でもよい。date と confidence の欄で決める）。"""
    return bool(x) and str(x.get("date") or "") >= SKIP_FROM and x.get("confidence") == SKIP_CONF


def summary(rows: list[dict], strategy: str, since: str) -> dict:
    """since（YYYYMMDD）以降の、その買い方の成績。"""
    out = {"games": 0, "hits": 0, "stake": 0, "ret": 0, "roi": None, "cancelled": 0, "hit_honmei": 0}
    for r in rows:
        if str(r.get("date", "")) < since:
            continue
        if r.get("status") == "不成立":
            out["cancelled"] += 1
            continue
        sr = stake_return(r, strategy)
        if sr is None:
            continue
        out["games"] += 1
        out["stake"] += sr[0]
        out["ret"] += sr[1]
        if r.get("status") == "当せん":
            win = _int(r.get("win_no"))
            out["hits"] += win in picks(r, strategy)
            out["hit_honmei"] += win == _int(r.get("honmei"))
    out["roi"] = round(out["ret"] / out["stake"] * 100, 1) if out["stake"] else None
    return out


def main() -> int:
    rows = build_ledger(common.ROOT, common.now_jst().strftime("%Y%m%d"))
    write_ledger(rows, common.ROOT / "results_ledger.csv")
    s = summary(rows, DEFAULT, "00000000")
    print(f"台帳：{len(rows)} 行（{DEFAULT}：{s['games']}試合・購入{s['stake']}円・払戻{s['ret']}円・回収率{s['roi']}%）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
