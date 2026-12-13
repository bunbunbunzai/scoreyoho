"""ページの文を作る小さな関数（単体で確かめられる）。"""
from __future__ import annotations

import html
import sys
from datetime import datetime
from pathlib import Path

_SCRAPER = str(Path(__file__).resolve().parent.parent / "scraper")
if _SCRAPER not in sys.path:
    sys.path.insert(0, _SCRAPER)

import bands  # noqa: E402
import common  # noqa: E402
import forecast  # noqa: E402
import soccer  # noqa: E402
import score  # noqa: E402

MARKS = ["◎", "〇", "▲"]


def pr_link(url: str, text: str) -> str:
    """広告（アフィリエイト）のリンク。前に「PR」を付け、rel に sponsored を入れる（site_smoke.py が見る）。"""
    return (f'<span class="pr">PR</span><a href="{html.escape(url, quote=True)}" rel="sponsored nofollow noopener" '
            f'target="_blank">{html.escape(text)}</a>')


def fmt_md(d: str) -> str:
    """「20261204」→「12月4日（金）」。"""
    return common.md_jp(d)


def fmt_md_plain(d: str) -> str:
    """「20261204」→「12月4日」（曜日なし。題名のかっこの中で使う）。"""
    return f"{int(d[4:6])}月{int(d[6:8])}日"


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
    return f"{row['home_score']}-{row['away_score']}　{won_text(row)}　{verdict}{money}{est}"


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


def won_text(row: dict) -> str:
    """結果の欄で、スコアの後ろに書く「当たった選択肢」。バスケは選択肢の文そのまま（「横浜BC勝利1～3点差」）。
    サッカーは選択肢の文にスコアが入っているので、勝ったチームだけにする（「柏勝利」「引き分け」「柏勝利（4得点以上）」）。"""
    no = score._int(row.get("win_no"))
    if not is_soccer(row) or no is None or not 1 <= no <= 18:
        return row.get("label", "")
    o = soccer.OUTCOMES[no - 1]
    if o["side"] == "draw":
        return "引き分け" if o["hs"] is not None else "引き分け（3-3以上）"
    team = row["home"] if o["side"] == "home" else row["away"]
    return f"{team}勝利" if o["hs"] is not None else f"{team}勝利（4得点以上）"


def is_soccer(x: dict | None) -> bool:
    """サッカーの試合・予報・台帳の行か（sport の欄が "soccer"）。"""
    return bool(x) and x.get("sport") == "soccer"


MODEL2_DAY = "2026年12月13日"     # いまの式（予報ファイルの model が 2）の予報を出し始めた日


def is_model2(pred: dict | None) -> bool:
    """いまの式（2026-12-13 から）で作った予報か。"""
    return bool(pred) and (pred.get("model") or 1) >= 2


# 読みやすさ：◎〇▲がどのくらい当たりやすそうかの目安を、天気で見せる（2026-12-13 から。それまでは「自信度 A・B・C」と書いていた）。
# 中身は自信度のまま（予報ファイルの confidence と、成績の記録の自信度の欄は A・B・C）。見せるときだけ天気に置き換える。
# 値は (絵の名前, ことば)。絵は site/assets/img/wx-<名前>.png（stock/icons/ic-<名前>.png の写し）。
WX = {"A": ("sun", "晴れ"), "B": ("sun-cloud", "晴れときどきくもり"), "C": ("cloud", "くもり")}
WX_DAY = "2026年12月13日"     # 自信度 A・B・C を読みやすさ（天気）の表示に置き換えた日
WX_ORDER = "晴れ・晴れときどきくもり・くもり"


def wx_label(conf: str | None) -> str:
    """自信度（A・B・C）を読みやすさのことば（晴れ・晴れときどきくもり・くもり）に。分からないものは空文字。"""
    return WX.get(conf or "", ("", ""))[1]


def conf_note(pred: dict | None) -> str:
    """試合ページの読みやすさの横に書く、決め方の一言。"""
    if is_soccer(pred) and is_model2(pred):
        return "両チームの得点の見込みの差で決まる。差が小さいほどスコアが読みやすく、晴れがいちばん読みやすい"
    return "◎〇▲の確率の合計で決まる。晴れがいちばん読みやすい"


def split_by_model(rows: list[dict], preds: dict) -> list[tuple[str, list[dict]]]:
    """採点の行を、いまの式の予報と、前の式の予報に分ける（行の無いほうは出さない）。"""
    new = [r for r in rows if is_model2(preds.get(r["gid"]))]
    old = [r for r in rows if not is_model2(preds.get(r["gid"]))]
    return [(k, v) for k, v in ((f"いまの式（{MODEL2_DAY}から）", new), (f"前の式（{MODEL2_DAY}まで）", old)) if v]


def olabel(pred: dict, no: int, options: list[dict], home: str, away: str) -> str:
    """選択肢の文。バスケは「奈良勝利10～14点差」、サッカーは「柏勝利 1-0」「引き分け 1-1」。"""
    return soccer.label(no, home, away) if is_soccer(pred) else bands.label(no, options, home, away)


def site_texts(soccer_live: bool) -> tuple[str, str]:
    """（ヘッダーの一言, サイトの説明）。サッカーの予報が1つでも出たら、両方の競技を名乗る。"""
    if soccer_live:
        return ("Jリーグ・Bリーグの全試合をAIが予報",
                "WINNER対象のJリーグ（J1〜J3）・天皇杯とBリーグ（B.PREMIER・B.ONE）の全試合をAIが予報し、外れも含めた的中率と回収率を公開しています。")
    return ("Bリーグの全試合をAIが予報",
            "WINNER対象のBリーグ（B.PREMIER・B.ONE）全試合をAIが予報し、外れも含めた的中率と回収率を公開しています。"
            "サッカー（Jリーグ・天皇杯）は、次の試合から予報します。")


def sports_word(games: list[dict]) -> str:
    """その日の試合の競技の言い方（題名用）：「Jリーグ・Bリーグ」「天皇杯・Bリーグ」「Bリーグ」など。"""
    s_leagues = sorted({g["league"] for g in games if is_soccer(g)})
    words = []
    if s_leagues:
        words.append("Jリーグ" if all(lg.startswith("J") for lg in s_leagues) else s_leagues[0] if len(s_leagues) == 1 else "サッカー")
    if any(not is_soccer(g) for g in games):
        words.append("Bリーグ")
    return "・".join(words)


def lead_text(game: dict, pred: dict, options: list[dict]) -> str:
    """試合ページの冒頭の1文。"""
    no = pred["marks"]["◎"]
    start = "キックオフ" if is_soccer(game) else "ティップオフ"
    return (f"{fmt_md(game['date'])}{game['tipoff']}{start}（{game.get('venue', '')}）。"
            f"AIの予報では「{olabel(pred, no, options, game['home'], game['away'])}」が最も起きやすく、{pred['probs'][no - 1]}%。")


def deadline_passed(game: dict, now: datetime) -> bool:
    return now >= datetime.fromisoformat(game["deadline"])


def fmt_ymd(d: str) -> str:
    """「20261210」→「2026年12月10日」（年をまたいでも読めるように）。"""
    return f"{int(d[:4])}年{int(d[4:6])}月{int(d[6:8])}日"


def next_day(games_by_date: dict[str, list[dict]], now: datetime) -> str | None:
    """締切前の試合がある、いちばん近い日付（YYYYMMDD）。無ければ None。"""
    for d in sorted(games_by_date):
        if any(now < datetime.fromisoformat(g["deadline"]) for g in games_by_date[d]):
            return d
    return None


def forecast_days(games: dict, preds: dict) -> list[str]:
    """予報を1つでも出した日（YYYYMMDD）。古い順。"""
    return sorted(d for d, gs in games.items() if any(gid in preds for gid in gs))


def day_word(date: str, now: datetime) -> str:
    """その日付が今日・明日か。それ以外は「次の試合日」。"""
    gap = (datetime.strptime(date, "%Y%m%d").date() - now.date()).days
    return "今日" if gap == 0 else "明日" if gap == 1 else "次の試合日"


def rate(n: int, d: int) -> str:
    """割合の表示。分母0は「—」。"""
    return "—" if not d else f"{n / d * 100:.1f}%"


def yen(n: int | None) -> str:
    return "—" if n is None else f"{n:,}円"


def hit_text(row: dict) -> str:
    """答え合わせの表の「◎〇▲」の欄。"""
    status = row.get("status")
    if status == "不成立":
        return "不成立"
    if status == "特払":
        return "特払い"
    if status != "当せん":
        return "結果待ち"
    m = _win_mark(row)
    return f"{m}的中" if m else "外れ"


def dir_stats(root: Path) -> dict:
    """フォルダの中身の合計サイズ（バイト）とファイル数。"""
    files = [f for f in Path(root).rglob("*") if f.is_file()]
    return {"bytes": sum(f.stat().st_size for f in files), "files": len(files)}


def sim_counts(pred: dict, options: list[dict]) -> dict:
    """予報の確率どおりに1万回くり返したときの、平均の回数。勝ち・接戦（3点差以内）・10点差以上はページの16通りの確率（整数の%）×100、
    延長戦は規定の時間で同点になる確率×1万を10回単位に丸めたもの（延長戦は「接戦」に含まれる）。"""
    probs = pred["probs"]

    def total(keep) -> int:
        return sum(probs[o["no"] - 1] for o in options if keep(o)) * 100
    close = total(lambda o: o["lo"] == 1)
    ot = int(round(forecast.tie_prob(float(pred["mu"]), float(pred["sigma"])) * 10000, -1))
    return {"home": total(lambda o: o["side"] == "home"), "away": total(lambda o: o["side"] == "away"),
            "close": close, "big": total(lambda o: o["lo"] >= 10),
            "ot": min(ot, close)}   # 延長戦は接戦のうちの数（接戦の%を丸めて0になる大差の予報でも、接戦より多くしない）


def win_pct(pred: dict, options: list[dict]) -> tuple[int, int]:
    """勝つ確率（ホームの%, アウェイの%）：そのチームが勝つ点差8通りの確率の合計。試合ページの「1万回」の勝ちの回数と同じ割合。"""
    probs = pred["probs"]
    if is_soccer(pred):                       # サッカーは、残りが引き分け
        h, _, a = soccer.wdl(probs)
        return h, a
    home = sum(probs[o["no"] - 1] for o in options if o["side"] == "home")
    away = sum(probs[o["no"] - 1] for o in options if o["side"] == "away")
    return home, away


def draw_pct(pred: dict) -> int | None:
    """引き分けの確率（サッカーだけ。バスケは None）。"""
    return soccer.wdl(pred["probs"])[1] if is_soccer(pred) else None


def fav_items(rows: list[dict], preds: dict, options: list[dict]) -> list[tuple[int, bool]]:
    """勝敗の予報を1試合ずつ：（いちばん確率の高かった結果の確率%, それが実際に起きたか）。
    数えるのは、結果が決まっていて（当せん）、予報があり、ホームとアウェイの勝つ確率が違う試合。有利と出した側が実際に勝てば当たり。
    サッカーは、ホームの勝ち・引き分け・アウェイの勝ちの3つのうち、確率のいちばん高かったもの（同じ値が並ぶ試合は数えない）が当たったか。"""
    out = []
    for r in rows:
        pred = preds.get(r.get("gid"))
        hs, as_ = score._int(r.get("home_score")), score._int(r.get("away_score"))
        if r.get("status") != "当せん" or not pred or hs is None or as_ is None:
            continue
        if is_soccer(pred):
            w = soccer.wdl(pred["probs"])
            if sorted(w)[-1] == sorted(w)[-2]:
                continue
            out.append((max(w), w.index(max(w)) == (0 if hs > as_ else 1 if hs == as_ else 2)))
            continue
        if hs == as_:
            continue
        h, a = win_pct(pred, options)
        if h == a:
            continue
        out.append((max(h, a), (h > a) == (hs > as_)))
    return out


def fav_stats(rows: list[dict], preds: dict, options: list[dict]) -> tuple[int, int]:
    """勝つチーム（サッカーは勝敗）の的中：（当てた数, 数えた試合数）。数える試合の決まりは fav_items に書いてある。"""
    items = fav_items(rows, preds, options)
    return sum(hit for _, hit in items), len(items)


PLAYERS_NOTE = "選手名は登録選手から選んだもので、実際の出場やプレーを表すものではない。"


def roster_html(g: dict, players: dict | None) -> str:
    """シミュレーションの欄の最後に出す選手の一覧（フルネーム）。選手が無ければ空。名前は外のサイトの文字なので、必ずエスケープする。"""
    if not players:
        return ""
    cols = "".join(
        f'<div><h3>{html.escape(g[side], quote=True)}</h3><ul>'
        + "".join(f"<li>{html.escape(str(x['n']), quote=True)}</li>" for x in players[side]) + "</ul></div>"
        for side in ("home", "away"))
    return f'<div class="play-roster">{cols}</div>'
