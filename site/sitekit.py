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
import config  # noqa: E402
import common  # noqa: E402
import forecast  # noqa: E402
import soccer  # noqa: E402
import score  # noqa: E402

MARKS = ["◎", "〇", "▲"]


def out_link(url: str, text: str, go: str, place: str, rel: str = "noopener") -> str:
    """外のサイトへのリンク。行き先の種類（data-go）と置き場所（data-place）を付け、置き場所は class にも入れる
    （app.js が押されたことを計測に送る。GA4 の標準の「外へのリンクのクリック」も class を記録する）。
    href のすぐ後に rel を置く（site_smoke.py がこの並びで広告の rel を確かめる）。"""
    return (f'<a href="{html.escape(url, quote=True)}" rel="{rel}" target="_blank" data-go="{go}" data-place="{place}" '
            f'class="go-{place}">{html.escape(text)}</a>')


def pr_link(url: str, text: str, place: str = "other") -> str:
    """広告（アフィリエイト）のリンク。前に「PR」を付け、rel に sponsored を入れる（site_smoke.py が見る）。place は置き場所
    （渡し忘れても壊れないように "other" にしておく。計測で置き場所が分からなくなるので、渡すこと）。"""
    return '<span class="pr">PR</span>' + out_link(url, text, "pr", place, "sponsored nofollow noopener")


def share_html(path: str, text: str, place: str) -> str:
    """共有の欄（X・LINE・リンクのコピー）と、Xでのお知らせの1行。押されたことは app.js が計測に送る（data-go が share-x・share-line、コピーは sy_share）。
    コピーのボタンは、コピーできる端末でだけ app.js が出す。"""
    from urllib.parse import quote
    url = f"{config.BASE_URL}{path}"
    x = f"https://x.com/intent/post?text={quote(text)}&url={quote(url, safe='')}"
    line = f"https://social-plugins.line.me/lineit/share?url={quote(url, safe='')}"
    return (f'<div class="share-box"><p class="share"><span>共有：</span>{out_link(x, "Xで共有", "share-x", place)}'
            f'{out_link(line, "LINEで送る", "share-line", place)}'
            f'<button type="button" data-copy="{html.escape(url, quote=True)}" data-place="{place}" hidden>リンクをコピー</button></p>'
            f'<p class="xfollow note">予報と答え合わせは、{out_link(config.X_URL, "X（@scoreyoho）", "x", place)}でも毎日お知らせしています。</p></div>')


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


def quick_of(data: dict, g: dict, row: dict | None) -> dict | None:
    """くじの結果が出る前に出す、Bリーグ公式の最終スコア（scraper/quick.py）。くじの結果が出たら使わない。"""
    return None if row else (data.get("quick") or {}).get(g["gid"])


def quick_short(q: dict) -> str:
    return f"速報 {q['home_score']}-{q['away_score']}"


def quick_line(g: dict, q: dict) -> str:
    """試合ページの「結果」に出す速報の1行（勝ったチームと点差）。"""
    d = q["home_score"] - q["away_score"]
    return f"{quick_short(q)}（{g['home'] if d > 0 else g['away']}の{abs(d)}点差勝ち）"


QUICK_NOTE = "Bリーグ公式の試合結果から。◎〇▲の当たり外れと払戻は、くじの正式な結果が出てから載せる。"


def win_split(pred: dict, options: list[dict]) -> tuple[str, int, int] | None:
    """◎の側が勝つ確率の内訳：（"home" か "away", 9点差以内の%, 10点差以上の%）。バスケだけ。
    ◎は幅の広い「10〜14点差」になりやすく、点差の見込み（+3 など）と食い違って見えるので、カードに添える。"""
    if is_soccer(pred) or len(pred.get("probs") or []) != len(options):
        return None
    side = next((o["side"] for o in options if o["no"] == pred["marks"]["◎"]), None)
    if not side:
        return None
    mine = [o for o in options if o["side"] == side]
    near = sum(pred["probs"][o["no"] - 1] for o in mine if o["hi"] is not None and o["hi"] <= 9)
    return side, near, sum(pred["probs"][o["no"] - 1] for o in mine) - near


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


VERDICTS = tuple(f"{m}的中" for m in MARKS)


def verdict_html(text: str) -> str:
    """結果の文（result_short・hit_text など）を HTML にする。「◎的中」などは目立つ札に、「外れ」は薄い色にして、
    一覧で当たった試合がひと目で分かるようにする。文字そのものは変えない（色が見えなくても読める）。"""
    t = html.escape(text, quote=False)
    for v in VERDICTS:
        if t.endswith(v):
            return t[: -len(v)] + f'<b class="v-hit">{v}</b>'
    if t.endswith("外れ"):
        return t[:-2] + '<span class="v-miss">外れ</span>'
    return t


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


MODEL2_DAY = "2026年12月13日"     # 版2の式（予報ファイルの model が 2）の予報を出し始めた日
MODEL3_DAY = "2026年12月19日"     # 版3の式（model が 3）で予報した最初の試合の日（12月18日の夜の予報から）
MODEL4_DAY = "2026年12月27日"     # いまの式（model が 4。けが人の補正）で予報した最初の試合の日。くもりの見送りもこの日の試合から


def is_model2(pred: dict | None) -> bool:
    """2026-12-13 からの式（版2以上）で作った予報か。"""
    return bool(pred) and (pred.get("model") or 1) >= 2


def model_no(pred: dict | None) -> int:
    """予報の式の版（model の欄が無ければ 1）。"""
    return int((pred or {}).get("model") or 1)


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
    """採点の行を、式の版ごとに分ける（新しい式から。行の無い版は出さない）。"""
    groups = ((f"いまの式（{MODEL4_DAY}の試合から）", lambda m: m >= 4),
              (f"{MODEL3_DAY}の試合からの式（{MODEL4_DAY}の前の試合まで）", lambda m: m == 3),
              (f"{MODEL2_DAY}からの式（{MODEL3_DAY}の前の試合まで）", lambda m: m == 2),
              (f"前の式（{MODEL2_DAY}まで）", lambda m: m <= 1))
    out = []
    for name, ok in groups:
        v = [r for r in rows if ok(model_no(preds.get(r["gid"])))]
        if v:
            out.append((name, v))
    return out


SKIP_TAG = '<span class="skip-tag">見送り</span>'


def skip_tag(pred: dict | None) -> str:
    """見送りの試合（くもり。MODEL4_DAY の試合から）に付ける札（HTML）。それ以外は空。"""
    return SKIP_TAG if score.is_skip(pred) else ""


def kept_text(rows: list[dict]) -> str:
    """その試合の中に見送りがあるとき、見送りを除いた成績の文。無ければ空（その前の全試合の数字だけでよい）。"""
    done = [r for r in rows if score.stake_return(r) is not None]
    n = sum(score.is_skip(r) for r in done)
    if not n:
        return ""
    s = score.summary([r for r in done if not score.is_skip(r)], score.DEFAULT, "0")
    if not s["games"]:
        return f"{n}試合とも見送り（くもり）だった。"
    return (f"見送り（くもり）の{n}試合を除くと、{s['games']}試合のうち的中{s['hits']}試合・回収率{roi_text(s['stake'], s['ret'])}。")


def skip_groups(rows: list[dict]) -> list[tuple[str, list[dict]]]:
    """見送りを始めた日からの成績を並べる組：見送りを除く・見送り・全試合。"""
    rs = [r for r in rows if str(r.get("date", "")) >= score.SKIP_FROM]
    return [("見送りを除く（晴れ・晴れときどきくもり）", [r for r in rs if not score.is_skip(r)]),
            ("見送り（くもり）", [r for r in rs if score.is_skip(r)]), ("全試合", rs)]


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


def margin_pts(mu: float) -> int:
    """点差の見込みを、文に出す整数の点に（四捨五入。どのページの文でも同じ丸め方にする）。0 は「ほぼ五分」。"""
    return int(abs(float(mu)) + 0.5)


def outlook_short(game: dict, pred: dict) -> str:
    """一覧に出す見込みの短い文：バスケは「点差の見込み 宇都宮 +7」、サッカーは「得点の見込み 1.4-1.2」。無ければ空。
    ◎は多くの試合で同じ帯（10～14点差）になるので、試合ごとの違いが分かるように添える。"""
    if is_soccer(game) or is_soccer(pred):
        return f"得点の見込み {pred['lh']:.1f}-{pred['la']:.1f}" if pred.get("lh") is not None and pred.get("la") is not None else ""
    if pred.get("mu") is None:
        return ""
    pts = margin_pts(pred["mu"])
    return f"点差の見込み {game['home'] if pred['mu'] > 0 else game['away']} +{pts}" if pts else "点差の見込み ほぼ五分"


def pick_text(game: dict, pred: dict) -> str:
    """予報の見込みを1文で。バスケは「琉球が12点ほど上回る見込み。」、サッカーは「得点の見込みは G大阪 1.4、浦和 1.2。」。"""
    if is_soccer(game) or is_soccer(pred):
        if pred.get("lh") is None or pred.get("la") is None:
            return ""
        return f"得点の見込みは {game['home']} {pred['lh']:.1f}、{game['away']} {pred['la']:.1f}。"
    mu = pred.get("mu")
    if mu is None:
        return ""
    pts = margin_pts(mu)
    if pts < 1:
        return "ほぼ五分の見込み。"
    return f"{game['home'] if mu > 0 else game['away']}が{pts}点ほど上回る見込み。"


def lead_text(game: dict, pred: dict, options: list[dict]) -> str:
    """試合ページの冒頭の文。いちばん当たっている勝敗（勝つ確率）から始め、いちばん起きやすい選択肢、日時と会場の順。
    （◎は多くの試合で同じ帯になるので、先頭にすると、どの試合も同じ文に見える。2026-12-20 に並びを変えた）"""
    no = pred["marks"]["◎"]
    soc = is_soccer(game)
    start = "キックオフ" if soc else "ティップオフ"
    h, a = win_pct(pred, options)
    draw = f"・引き分け {draw_pct(pred)}%" if soc else ""
    what = "スコア" if soc else "点差"
    venue = f"・{game['venue']}" if game.get("venue") else ""
    return (f"{pick_text(game, pred)}勝つ確率は{game['home']} {h}%{draw}・{game['away']} {a}%。"
            f"いちばん起きやすい{what}は「{olabel(pred, no, options, game['home'], game['away'])}」（{pred['probs'][no - 1]}%）。"
            f"（{fmt_md(game['date'])}{game['tipoff']}{start}{venue}）")


def deadline_passed(game: dict, now: datetime) -> bool:
    return now >= datetime.fromisoformat(game["deadline"])


J_LEAGUES = ("J1リーグ", "J2リーグ", "J3リーグ")


def soccer_break(games: dict, now: datetime) -> str | None:
    """Jリーグの冬の中断中なら、再開の日（YYYYMMDD）。そうでなければ None。
    中断の期間（config.SOCCER_BREAK）の中で、くじに出たJリーグの試合に締切前のものが無いとき（延期の試合などが入ったら出さない）。
    天皇杯などの試合は見ない（中断のあいだも続くため）。"""
    first, last, resume = config.SOCCER_BREAK
    if not first <= now.strftime("%Y%m%d") <= last:
        return None
    for gs in games.values():
        for g in gs.values():
            if g.get("league") in J_LEAGUES and not deadline_passed(g, now):
                return None
    return resume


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


def upcoming_days(games: dict, now: datetime) -> list[str]:
    """締切前の試合がある日（YYYYMMDD）。古い順。"""
    return sorted(d for d, gs in games.items() if any(not deadline_passed(g, now) for g in gs.values()))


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


def fav_hit(row: dict | None, pred: dict | None, options: list[dict]) -> tuple[int, bool] | None:
    """1試合の勝敗の予報：（いちばん確率の高かった結果の確率%, それが実際に起きたか）。数えない試合は None。
    数えるのは、結果が決まっていて（当せん）、予報があり、ホームとアウェイの勝つ確率が違う試合。有利と出した側が実際に勝てば当たり。
    サッカーは、ホームの勝ち・引き分け・アウェイの勝ちの3つのうち、確率のいちばん高かったもの（同じ値が並ぶ試合は数えない）が当たったか。"""
    if not row or not pred or row.get("status") != "当せん":
        return None
    hs, as_ = score._int(row.get("home_score")), score._int(row.get("away_score"))
    if hs is None or as_ is None:
        return None
    if is_soccer(pred):
        w = soccer.wdl(pred["probs"])
        if sorted(w)[-1] == sorted(w)[-2]:
            return None
        return max(w), w.index(max(w)) == (0 if hs > as_ else 1 if hs == as_ else 2)
    if hs == as_:
        return None
    h, a = win_pct(pred, options)
    if h == a:
        return None
    return max(h, a), (h > a) == (hs > as_)


def fav_items(rows: list[dict], preds: dict, options: list[dict]) -> list[tuple[int, bool]]:
    """勝敗の予報を1試合ずつ：（いちばん確率の高かった結果の確率%, それが実際に起きたか）。数える試合の決まりは fav_hit に書いてある。"""
    return [x for r in rows if (x := fav_hit(r, preds.get(r.get("gid")), options))]


def band_word(x: dict | None) -> str:
    """◎〇▲が当てるもの：バスケは点差の帯、サッカーはスコア。"""
    return "スコア" if is_soccer(x) else "点差"


def split_html(row: dict | None, pred: dict | None, options: list[dict], score_text: bool = True) -> str:
    """終わった試合の結果を、「勝敗」と「点差（サッカーはスコア）」の2つの当たり外れに分けた札。
    「外れ」が2つ並んでも何の外れか分かるよう、それぞれに見出しを付ける。勝敗を数えない試合（五分の予報など）は点差だけ。
    結果がまだ無い・不成立・特払いは、result_short の文のまま。"""
    if not row or row.get("status") != "当せん":
        return verdict_html(result_short(row, True))
    def chip(key: str, text: str, hit: bool) -> str:
        v = f'<b class="v-hit">{text}</b>' if hit else f'<span class="v-miss">{text}</span>'
        return f'<span class="vd"><span class="vd-k">{key}</span>{v}</span>'
    fav = fav_hit(row, pred, options)
    m = _win_mark(row)
    out = chip("勝敗", "的中" if fav[1] else "外れ", fav[1]) if fav else ""
    if score_text:
        out += f'<span class="vd-s">{html.escape(str(row["home_score"]))}-{html.escape(str(row["away_score"]))}</span>'
    return f'<span class="vds">{out}{chip(band_word(row), m + "的中" if m else "外れ", bool(m))}</span>'


def fav_stats(rows: list[dict], preds: dict, options: list[dict]) -> tuple[int, int]:
    """勝つチーム（サッカーは勝敗）の的中：（当てた数, 数えた試合数）。数える試合の決まりは fav_items に書いてある。"""
    items = fav_items(rows, preds, options)
    return sum(hit for _, hit in items), len(items)


def review_line(game: dict, pred: dict | None, row: dict | None, options: list[dict]) -> str:
    """終わった試合の「答え合わせのひとこと」：予報の見込みと、実際の結果を、予報ではいくつ目に起きやすいと見ていたか。
    結果（当せん）が無ければ空。"""
    if not pred or not row or row.get("status") != "当せん" or not pred.get("probs"):
        return ""
    no = score._int(row.get("win_no"))
    probs = pred["probs"]
    if no is None or not 1 <= no <= len(probs):
        return ""
    p = probs[no - 1]
    rank = 1 + sum(1 for x in probs if x > p)
    home, away = game["home"], game["away"]
    if is_soccer(pred) or is_soccer(game):
        h, d, a = soccer.wdl(probs)
        head = (f"予報は、得点の見込みが{home} {float(pred['lh']):.1f}・{away} {float(pred['la']):.1f}で、"
                f"勝つ確率は{home} {h}%・引き分け {d}%・{away} {a}%だった。" if "lh" in pred and "la" in pred else "")
        what = f"実際は{row.get('home_score')}-{row.get('away_score')}（{won_text(row)}）。"
        kind = f"このスコアは、{len(probs)}通りのうち{_nth(rank)}と見ていた（{p}%）。"
    else:
        h, a = win_pct(pred, options)
        mu = float(pred.get("mu", 0))
        pts = margin_pts(mu)
        look = f"{home if mu > 0 else away}が{pts}点ほど上回る見込みで" if pts else "ほぼ五分の見込みで"
        head = f"予報は、{look}、勝つ確率は{home} {h}%・{away} {a}%だった。"
        what = f"実際は{row.get('home_score')}-{row.get('away_score')}（{row.get('label', '')}）。"
        kind = f"この点差は、{len(probs)}通りのうち{_nth(rank)}と見ていた（{p}%）。"
    return head + what + kind


def _nth(rank: int) -> str:
    return "いちばん起きやすい" if rank == 1 else f"{rank}番目に起きやすい"
