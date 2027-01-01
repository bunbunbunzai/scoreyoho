"""読みもの「みんなの投票とAI」（/data/votes/）：くじの投票が多く集まった側と、AIの予報で有利とした側の、どちらが勝敗を当てているか。

くじの公式サイトのサイトポリシーは、内容の一部でも無断の転載を認めていない（2027-01-01 に確認）。そのため、
試合ごとの投票率はどこにも載せない。載せるのは、このサイトが数えた当たりの数と割合（全試合のまとめ）だけ。
どの試合で投票がどちらに集まったかも書かない。
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import config
import score
import sitekit
import soccer

PATH = "/data/votes/"
MIN_GAMES = 30                       # これより少ない競技は、割合を出さない
MIN_BIN = 10                         # 投票の集まり方ごとの割合を出すのに要る試合の数
BINS = [(0, 59, "60%未満"), (60, 69, "60〜69%"), (70, 79, "70〜79%"), (80, 100, "80%以上")]


def load(root: Path, games: dict) -> dict[str, list[int]]:
    """試合ごとの、締切前の最後に記録した投票率 {gid: [ホーム, （引き分け,） アウェイ]}。数えるためだけに使い、ページには出さない。"""
    out = {}
    for date, gs in games.items():
        for gid, g in gs.items():
            r = score._odds_last(root / "data" / "winner" / "odds" / date / f"{gid}.jsonl", g["deadline"]) if g.get("deadline") else None
            v = (r or {}).get("vote") or []
            if len(v) == (3 if sitekit.is_soccer(g) else 2) and sum(v) > 0:
                out[gid] = v
    return out


def _top(v) -> int | None:
    """いちばん大きい数の位置。同じ数が並ぶときは None。"""
    s = sorted(v)
    return None if s[-1] == s[-2] else list(v).index(s[-1])


def items(data: dict, soc: bool) -> list[dict]:
    """数える試合：結果が決まり、投票もAIもどちらか1つに決まるもの。{"ai": 当たり, "crowd": 当たり, "same": 同じ側, "share": 投票の集まり}"""
    out = []
    votes = data.get("votes") or {}
    for gid, row in data["ledger"].items():
        pred, v = data["preds"].get(gid), votes.get(gid)
        if not pred or not v or row.get("status") != "当せん" or sitekit.is_soccer(pred) != soc:
            continue
        hs, as_ = score._int(row.get("home_score")), score._int(row.get("away_score"))
        if hs is None or as_ is None or (not soc and hs == as_):
            continue
        ai = _top(soccer.wdl(pred["probs"]) if soc else sitekit.win_pct(pred, data["options"]))
        crowd = _top(v)
        if ai is None or crowd is None:
            continue
        won = (0 if hs > as_ else 1 if hs == as_ else 2) if soc else (0 if hs > as_ else 1)
        out.append({"ai": ai == won, "crowd": crowd == won, "same": ai == crowd, "share": max(v)})
    return out


def _rate(a: int, n: int) -> str:
    return f"{a / n * 100:.1f}%" if n else "—"


def _verdict(ai: int, crowd: int, n: int, splits: int) -> str:
    """どちらが多く当てているかの一文。意見の割れた試合の勝ち負けの差が、偶然でも起きる大きさなら、そう書く。"""
    d = abs(ai - crowd)
    if not d:
        return "当たった数は同じ。"
    who = "AI" if ai > crowd else "みんなの投票"
    tail = "この差は偶然でも起きる大きさで、どちらが上とは言えない。" if d < 2 * splits ** 0.5 else "差は、偶然だけでは起きにくい大きさ。"
    return f"{who}が{d}試合多く当てている。{tail}"


def _section(xs: list[dict], name: str, tbl) -> str:
    n = len(xs)
    if n < MIN_GAMES:
        return ""
    ai, crowd = sum(x["ai"] for x in xs), sum(x["crowd"] for x in xs)
    same, split = [x for x in xs if x["same"]], [x for x in xs if not x["same"]]
    rows = [["全部", str(n), _rate(ai, n), _rate(crowd, n)],
            ["同じ側を選んだ", str(len(same))] + [_rate(sum(x["ai"] for x in same), len(same))] * 2]
    if split:
        rows.append(["意見が割れた", str(len(split)), f'{sum(x["ai"] for x in split)}試合', f'{sum(x["crowd"] for x in split)}試合'])
    out = (f'<section class="sec"><h2>{name}の勝敗</h2><p>{name}の{n}試合で、勝敗が当たったのは、AIが{_rate(ai, n)}（{ai}試合）、'
           f'みんなの投票が{_rate(crowd, n)}（{crowd}試合）。{_verdict(ai, crowd, n, len(split))}</p>'
           + tbl(["勝敗の当たり", "試合", "AI", "投票"], rows))
    bins = [(lab, ys) for lo, hi, lab in BINS if len(ys := [x for x in xs if lo <= x["share"] <= hi]) >= MIN_BIN]
    if len(bins) >= 2:
        out += ('<h3 class="sub">投票が片方に集まるほど当たるか</h3>'
                + tbl(["投票の集まり", "試合", "AI", "投票"],
                      [[lab, str(len(ys)), _rate(sum(y["ai"] for y in ys), len(ys)), _rate(sum(y["crowd"] for y in ys), len(ys))] for lab, ys in bins])
                + f'<p class="note">「投票の集まり」は、多いほうに集まった投票の割合。{MIN_BIN}試合に満たない分け方は出していない。</p>')
    return out + "</section>"


def page(data: dict, make, tbl) -> dict:
    """make は data_pages._page、tbl は data_pages._tbl（枠と表の形をほかのデータのページとそろえる）。"""
    b, s = items(data, False), items(data, True)
    secs = _section(b, "バスケ", tbl) + _section(s, "サッカー", tbl) or "<p>試合の結果がたまると、ここに出す。</p>"
    secs += ('<section class="sec"><h2>数え方</h2><ul>'
             '<li>みんなの投票は、くじ（WINNER）でホームの勝ちとアウェイの勝ち（サッカーは引き分けも）のどれに多く投票が集まったか。'
             '締切の前に、このサイトが最後に記録した時点で見た。</li>'
             '<li>AIは、予報で勝つ確率がいちばん高かった側。点差やスコアの当たり（◎〇▲）ではなく、勝敗だけを比べている。</li>'
             '<li>どちらかが五分で1つに決まらない試合と、中止などで不成立の試合は数えない。</li>'
             '<li>AIの予報の材料に、投票は使っていない。</li>'
             f'<li>投票の出どころは{sitekit.out_link(config.OFFICIAL_URL, "スポーツくじオフィシャルサイト", "official", "votes")}。'
             '数えたのはこのサイトで、試合ごとの投票率は載せていない。</li></ul></section>')
    lead = "くじで多くの人が選んだ側と、AIの予報で有利とした側。勝敗をよく当てているのはどちらか、終わった試合で数えた。毎日更新。"
    return make(PATH, "みんなの投票とAIの勝敗くらべ", lead, secs,
                "みんなの投票とAI予想、勝敗が当たるのはどっち？WINNERの結果で比べた",
                "スポーツくじWINNERで投票が多く集まった側と、AIの予想で有利とした側の、勝敗の的中率を比べた。意見が割れた試合ではどちらが当たったか。Bリーグ・Jリーグの今季の結果から毎日更新。",
                "みんなの投票とAI")
