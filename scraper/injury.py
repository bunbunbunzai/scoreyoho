"""Bリーグ公式の「インジュアリーリストの公示」（離脱中の選手の一覧）を取り、点差の目安の補正に使う形で保存する。

ページは1つの表：公示日/抹消日・リスト登録日・再登録不可期日・リーグ・所属クラブ・氏名・公示事由。
「12月24日/」は離脱中、「9月16日/12月23日」は復帰済み。年は書かれていないので、今季（7月〜翌年6月）の日付として読む。
保存するのは、リーグ・チーム・公示日・抹消日・外国籍選手か（氏名が英字か）だけ。氏名とけがの内容は保存しない。

取れないときは、前に保存した一覧をそのまま使う（予報は止めない）。3日より長く取れていないときだけ失敗にして知らせる。
"""
from __future__ import annotations

import re
import sys
import unicodedata
from datetime import date, datetime

from bs4 import BeautifulSoup

import bleague
import common
from teams import norm

URL = "https://www.bleague.jp/news/injury.html"
MIN_INTERVAL = 10.0
LEAGUES = {"B.PREMIER", "B.ONE"}
STALE_DAYS = 3
HEAD = ("公示日/抹消日", "リーグ", "所属クラブ", "氏名")
_MD = re.compile(r"(\d{1,2})月(\d{1,2})日")
_LATIN = re.compile(r"[A-Za-z]")
_JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")

# クラブの正式な名前 → くじとBリーグの結果の表記（2026-27季の51チーム。data/winner/games の home_full から）
CLUBS = {
    "アルティーリ千葉": "A千葉", "アルバルク東京": "A東京", "シーホース三河": "三河", "三遠ネオフェニックス": "三遠", "京都ハンナリーズ": "京都",
    "仙台89ERS": "仙台", "佐賀バルーナーズ": "佐賀", "信州ブレイブウォリアーズ": "信州", "レバンガ北海道": "北海道", "千葉ジェッツ": "千葉J",
    "名古屋ダイヤモンドドルフィンズ": "名古屋D", "大阪エヴェッサ": "大阪", "宇都宮ブレックス": "宇都宮", "富山グラウジーズ": "富山",
    "島根スサノオマジック": "島根", "川崎ブレイブサンダース": "川崎", "広島ドラゴンフライズ": "広島", "東京サンロッカーズ": "東京SR",
    "横浜ビー・コルセアーズ": "横浜BC", "滋賀レイクス": "滋賀", "琉球ゴールデンキングス": "琉球", "神戸ストークス": "神戸",
    "秋田ノーザンハピネッツ": "秋田", "群馬クレインサンダーズ": "群馬", "茨城ロボッツ": "茨城", "長崎ヴェルカ": "長崎",
    "ファイティングイーグルス名古屋": "FE名古屋", "東京八王子ビートレインズ": "八王子", "さいたまブロンコス": "埼玉", "バンビシャス奈良": "奈良",
    "山形ワイヴァンズ": "山形", "岐阜スゥープス": "岐阜", "トライフープ岡山": "岡山", "岩手ビッグブルズ": "岩手", "徳島ガンバロウズ": "徳島",
    "愛媛オレンジバイキングス": "愛媛", "新潟アルビレックスBB": "新潟", "東京ユナイテッドBC": "東京U", "東京ユナイテッドバスケットボールクラブ": "東京U",
    "アースフレンズ東京Z": "東京Z", "横浜エクセレンス": "横浜EX", "熊本ヴォルターズ": "熊本", "福井ブローウィンズ": "福井",
    "ライジングゼファー福岡": "福岡", "福島ファイヤーボンズ": "福島", "立川ダイス": "立川", "越谷アルファーズ": "越谷", "金沢サムライズ": "金沢",
    "青森ワッツ": "青森", "ベルテックス静岡": "静岡", "香川ファイブアローズ": "香川", "鹿児島レブナイズ": "鹿児島",
}
_CLUBS = {norm(k): v for k, v in CLUBS.items()}


def _ymd(md: str, season: int) -> str | None:
    """「12月24日」→ 今季の日付（7月以降は season 年、6月までは翌年）。日付が無ければ None。"""
    m = _MD.search(md)
    if not m:
        return None
    mon, day = int(m.group(1)), int(m.group(2))
    try:
        return date(season if mon >= 7 else season + 1, mon, day).strftime("%Y%m%d")
    except ValueError:
        return None


def is_foreign(name: str) -> bool:
    """氏名が英字だけなら外国籍選手とみなす（帰化選手・アジア枠で日本語の表記の選手は入らない）。"""
    n = unicodedata.normalize("NFKC", name)
    return bool(_LATIN.search(n)) and not _JAPANESE.search(n)


def parse(html: str, season: int, today: str) -> list[dict]:
    """今季のB.PREMIER・B.ONEの行 [{"league","team","from","to","foreign"}]。to は離脱中なら None。
    公示日が今日より先になる行は前の季のもの、抹消日が公示日より前になる行も前の季のものなので捨てる。
    表が見つからない・見出しが変わった・クラブ名が分からないときは ValueError（保存済みの一覧を使う）。"""
    table = next((t for t in BeautifulSoup(html, "html.parser").find_all("table") if "抹消日" in t.get_text()), None)
    if table is None:
        raise ValueError("離脱の一覧の表が無い")
    cells = [[unicodedata.normalize("NFKC", c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
    head = next((r for r in cells if "氏名" in r), None)
    want = [unicodedata.normalize("NFKC", h) for h in HEAD]
    if head is None or any(h not in head for h in want):
        raise ValueError(f"離脱の一覧の見出しが変わった: {head}")
    i_day, i_lg, i_club, i_name = (head.index(h) for h in want)
    out = []
    for r in cells:
        if r is head or len(r) != len(head) or r[i_lg] not in LEAGUES:
            continue
        a, _, b = r[i_day].partition("/")
        start, end = _ymd(a, season), _ymd(b, season)
        if start is None:
            raise ValueError(f"公示日が読めない: {r[i_day]}")
        if start > today or (end and end < start):
            continue
        team = _CLUBS.get(norm(r[i_club]))
        if team is None:
            raise ValueError(f"知らないクラブ名: {r[i_club]}")
        out.append({"league": r[i_lg], "team": team, "from": start, "to": end, "foreign": is_foreign(r[i_name])})
    if not any(len(r) == len(head) and r[i_lg] in LEAGUES for r in cells):
        raise ValueError("今のリーグの行が1つも無い")
    return sorted(out, key=lambda x: (x["from"], x["league"], x["team"], x["to"] or "", x["foreign"]))


def path(season: int) -> str:
    return f"injury/{season}.json"


def load(day: str) -> dict:
    """その日の季の、保存済みの一覧 {"checked": 最後に取れた日, "list": [...]}。無ければ空の一覧。"""
    season = bleague.season_of(datetime.strptime(day, "%Y%m%d").date())
    d = common.load_json(path(season), default=None)
    return d if isinstance(d, dict) and isinstance(d.get("list"), list) else {"checked": None, "list": []}


def main() -> int:
    today = common.now_jst().date()
    ymd = today.strftime("%Y%m%d")
    season = bleague.season_of(today)
    old = load(ymd)
    try:
        rows = parse(common.PoliteSession(MIN_INTERVAL).get(URL).text, season, ymd)
        if old["list"] and len(rows) * 2 < len(old["list"]):
            raise ValueError(f"行が半分より少ない（{len(old['list'])} → {len(rows)}）")
    except Exception as e:  # noqa: BLE001
        last = old["checked"]
        days = (today - datetime.strptime(last, "%Y%m%d").date()).days if last else None
        level = "error" if days is None or days > STALE_DAYS else "warning"
        print(f"::{level}::離脱の一覧を取れない（{e}）。{f'{last} に取った一覧を使う' if last else '補正なしで予報する'}", flush=True)
        return 1 if level == "error" else 0
    common.save_json(path(season), {"checked": ymd, "list": rows})
    now = [r for r in rows if r["to"] is None]
    print(f"離脱の一覧：今季 {len(rows)} 件・離脱中 {len(now)} 件（外国籍 {sum(r['foreign'] for r in now)} 件）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
