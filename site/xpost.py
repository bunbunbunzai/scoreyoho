"""X（旧Twitter）への投稿。1日に「予報」と「答え合わせ」を1回ずつ、リンクを入れない文で投稿する。

X API は1回の投稿ごとの支払い（リンク無し 0.015ドル・リンク入り 0.20ドル。2026年12月の料金）。
そのため、本文にはURLを入れない（サイトへの案内はプロフィールのリンクに置く）。URLらしい文が入っていたら投稿しない。

使い方：
  python site/xpost.py                     # 今の時刻で出すべきものを作って表示するだけ（投稿しない）
  python site/xpost.py --kind yoho --date 20261220
  python site/xpost.py --post              # 実際に投稿する（環境変数 X_CLIENT_ID などが要る）

投稿したら data/x/<日付>-<yoho|kekka>.json に記録し、同じものは二度と投稿しない。
1日（日本時間）に投稿する数は X_MAX_PER_DAY（既定 4）まで。
鍵は環境変数 X_CLIENT_ID・X_CLIENT_SECRET・X_REFRESH_TOKEN（OAuth 2.0）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
for _p in (str(ROOT / "scraper"), str(SITE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import common  # noqa: E402
import score  # noqa: E402
import sitekit  # noqa: E402

API = "https://api.x.com/2/tweets"
LOG = ROOT / "data" / "x"
LIMIT = 280                     # X の上限（日本語は1文字を2と数える）
YOHO_HOURS = (9, 13)            # 予報を出す時間帯（日本時間、9時から13時前まで）。9:50 の予備の予報のあと
KEKKA_DAYS = 2                  # 答え合わせは、今日と前の日の分まで（それより古い日は出さない）
MAX_PICKS = 3                   # 予報の投稿に並べる試合の数
DONE = ("当せん", "特払", "不成立")
TAIL = "全試合の◎〇▲はプロフィールのリンクから"

_URLISH = re.compile(r"https?://|www\.|[A-Za-z0-9-]+\.(com|net|org|jp|io|co|info|me|ly|app|dev)\b", re.I)


def weighted_len(text: str) -> int:
    """X の数え方の文字数（半角の英数字・記号は1、日本語や絵文字は2）。"""
    n = 0
    for ch in text:
        c = ord(ch)
        n += 1 if (c <= 0x10FF or 0x2000 <= c <= 0x200D or 0x2010 <= c <= 0x201F or 0x2032 <= c <= 0x2037) else 2
    return n


def has_url(text: str) -> bool:
    """URL（やURLに見える文）が入っているか。入っていると 0.20ドルになる。"""
    return bool(_URLISH.search(text))


def _fit(lines: list[str], optional: list[int]) -> str:
    """上限に収まるまで、optional（行の番号。前ほど先に消す）の行を消す。"""
    keep = list(range(len(lines)))
    for i in optional:
        if weighted_len("\n".join(lines[k] for k in keep)) <= LIMIT:
            break
        keep.remove(i)
    text = "\n".join(lines[k] for k in keep)
    if weighted_len(text) > LIMIT:
        raise ValueError(f"文が長すぎる（{weighted_len(text)}）")
    return text


def _tags(games: list[dict]) -> str:
    tags = []
    if any(not sitekit.is_soccer(g) for g in games):
        tags.append("#Bリーグ")
    if any(sitekit.is_soccer(g) and g["league"].startswith("J") for g in games):
        tags.append("#Jリーグ")
    if any(g["league"] == "天皇杯" for g in games):
        tags.append("#天皇杯")
    return " ".join(tags + ["#WINNER"])


def _counts(games: list[dict]) -> str:
    """「Bリーグ12試合・J1リーグ11試合」。"""
    by: dict[str, int] = {}
    for g in games:
        k = g["league"] if sitekit.is_soccer(g) else "Bリーグ"
        by[k] = by.get(k, 0) + 1
    order = sorted(by, key=lambda k: (k != "Bリーグ", k))
    return "・".join(f"{k}{by[k]}試合" for k in order)


def yoho_text(data: dict, date: str) -> str | None:
    """その日の予報の投稿。まだ締切の来ていない予報が無ければ None。"""
    now = data["now"]
    day = data["games"].get(date, {})
    games = [g for gid, g in sorted(day.items()) if gid in data["preds"]]
    open_games = [g for g in games if not sitekit.deadline_passed(g, now)]
    if not open_games:
        return None
    sunny = [g for g in open_games if data["preds"][g["gid"]].get("confidence") == "A"]
    kept = [g for g in open_games if not score.is_skip(data["preds"][g["gid"]])] or open_games     # 見送り（くもり）は、ほかに無いときだけ
    pool, head = (sunny, "☀晴れ（読みやすい）の試合から") if sunny else (kept, "◎の確率が高い試合から")

    def prob(g: dict) -> int:
        p = data["preds"][g["gid"]]
        return p["probs"][p["marks"]["◎"] - 1]

    picks = sorted(pool, key=lambda g: (-prob(g), g["deadline"], g["gid"]))[:MAX_PICKS]
    lines = [f"【{sitekit.fmt_md(date)}のスコア予報】", _counts(games), head]
    for g in picks:
        p = data["preds"][g["gid"]]
        lab = sitekit.olabel(p, p["marks"]["◎"], data["options"], g["home"], g["away"])
        lines.append(f"・{g['home']}-{g['away']} ◎{lab}")
    lines += [TAIL, _tags(games)]
    n = len(lines)
    # 長いときは、3試合目→2試合目→案内の行の順に消す
    return _fit(lines, [n - 3, n - 4, n - 2] if len(picks) >= 3 else [n - 3, n - 2] if len(picks) == 2 else [n - 2])


def kekka_text(data: dict, date: str) -> str | None:
    """その日の答え合わせの投稿。結果待ちの試合が残っていれば None。"""
    day = data["games"].get(date, {})
    games = [g for gid, g in sorted(day.items()) if gid in data["preds"]]
    rows = [data["ledger"][g["gid"]] for g in games if g["gid"] in data["ledger"]]
    if not games or len(rows) < len(games) or any(r.get("status") not in DONE for r in rows):
        return None
    s = score.summary(rows, score.DEFAULT, "0")
    if not s["games"]:
        return None
    lines = [f"【{sitekit.fmt_md(date)}の答え合わせ】{s['games']}試合",
             f"◎〇▲のどれかが当たり：{s['hits']}試合（◎は{s['hit_honmei']}試合）",
             f"回収率（◎〇▲を各200円）：{sitekit.roi_text(s['stake'], s['ret'])}"]
    sunny = [r for r in rows if r.get("confidence") == "A" and score.stake_return(r) is not None]
    kept = [r for r in rows if not score.is_skip(r)]
    k = score.summary(kept, score.DEFAULT, "0")
    if len(kept) < len(rows) and k["games"]:      # 見送り（くもり）のある日は、全試合の数字のすぐ下に、見送りを除いた数字を並べる
        lines.append(f"くもり（見送り）を除く{k['games']}試合：当たり{k['hits']}・回収率{sitekit.roi_text(k['stake'], k['ret'])}")
    elif sunny:
        hit = sum(1 for r in sunny if r.get("status") == "当せん" and score._int(r["win_no"]) in score.picks(r))
        lines.append(f"晴れの試合：{len(sunny)}試合のうち{hit}試合が当たり")
    best = None
    for r in rows:
        if r.get("status") != "当せん":
            continue
        win = score._int(r["win_no"])
        mark = next((m for m in sitekit.MARKS if score._int(r[score.MARK_COL[m]]) == win), None)
        pay = score._int(r.get("payout_yen")) or 0
        if mark and (best is None or pay > best[0]):
            best = (pay, mark, r)
    if best:
        pay, mark, r = best
        lines.append(f"いちばんの当たり：{r['home']}-{r['away']} {mark}{r['label']}（200円が{pay:,}円に）")
    lines.append(_tags(games))
    opt = [i for i in (len(lines) - 2, 3) if 3 <= i < len(lines) - 1]
    return _fit(lines, opt)


# ---- 投稿（OAuth 2.0 のユーザーの鍵。2026年12月1日より後に作ったアプリは OAuth 1.0a が使えない） ----
# 鍵（access token）は2時間で切れるので、投稿の前にリフレッシュトークンで新しくする。リフレッシュトークンは1回きりで、
# 使うたびに新しいものが返る。新しいものは Client Secret で暗号化して data/x/token.enc に保存し、すぐに push する
# （リポジトリは公開なので、そのままは置かない）。token.enc が無いか使えないときは、secrets の X_REFRESH_TOKEN を使う。

TOKEN_URL = "https://api.x.com/2/oauth2/token"
TOKEN_FILE = LOG / "token.enc"


def _openssl(args: list[str], data: str, secret: str) -> str:
    import subprocess
    env = {**os.environ, "XPOST_PASS": secret}
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A", *args, "-pass", "env:XPOST_PASS"],
                       input=data.encode(), capture_output=True, env=env, check=True)
    return r.stdout.decode().strip()


def encrypt(text: str, secret: str) -> str:
    return _openssl(["-salt"], text, secret)


def decrypt(blob: str, secret: str) -> str:
    return _openssl(["-d"], blob + "\n", secret)


OLD_NAMES = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")   # 最初に案内した名前（中身を新しい方式の鍵にした場合）


def _kind(v: str) -> str:
    """鍵の種類を形から見分ける（中身は表示しない）。X の OAuth 2.0 の Client ID は「…:1:ci」、
    リフレッシュトークンは「…:rt:…」、2時間の鍵は「…:at:…」を base64 にしたもの。"""
    import base64
    import binascii
    try:
        d = base64.b64decode(v + "=" * (-len(v) % 4), altchars=b"-_").decode("utf-8", "ignore")
    except (binascii.Error, ValueError):
        d = ""
    if d.endswith(":ci") or ":1:ci" in d:
        return "client_id"
    if ":rt:" in d:
        return "refresh"
    if ":at:" in d:
        return "access"
    return "other"


def oauth2_env() -> dict:
    """鍵を読む。X_CLIENT_ID・X_CLIENT_SECRET・X_REFRESH_TOKEN が無ければ、前の名前（X_API_KEY など）の中身を形で見分けて使う。"""
    keys = {"client_id": os.environ.get("X_CLIENT_ID", ""), "client_secret": os.environ.get("X_CLIENT_SECRET", ""),
            "refresh_secret": os.environ.get("X_REFRESH_TOKEN", ""), "pairs": []}
    olds = {n: os.environ.get(n, "") for n in OLD_NAMES if os.environ.get(n)}
    if olds and not (keys["client_id"] and keys["client_secret"]):
        kinds = {n: _kind(v) for n, v in olds.items()}
        for n, k in kinds.items():
            if k == "client_id" and not keys["client_id"]:
                keys["client_id"] = olds[n]
                print(f"{n} を Client ID として使う")
            elif k == "refresh" and not keys["refresh_secret"]:
                keys["refresh_secret"] = olds[n]
                print(f"{n} を Refresh Token として使う")
            elif k == "access":
                print(f"{n} は2時間で切れる鍵（Access Token）なので使わない")
        others = [(n, olds[n]) for n, k in kinds.items() if k == "other"]
        if not keys["client_secret"]:
            if keys["client_id"] and len(others) == 1:
                keys["client_secret"] = others[0][1]
                print(f"{others[0][0]} を Client Secret として使う")
            elif keys["client_id"]:
                keys["pairs"] = [((None, keys["client_id"]), o) for o in others]
            else:   # Client ID の形で見分けられないときは、残りの2つを両方の順で試す
                keys["pairs"] = [(a, b) for a in others for b in others if a[0] != b[0]]
    missing = [] if keys["refresh_secret"] else ["Refresh Token"]
    if not (keys["client_id"] and keys["client_secret"]) and not keys.get("pairs"):
        missing.append("Client ID と Client Secret")
    if missing:
        raise SystemExit("X の鍵が見つからない：" + "・".join(missing))
    return keys


def _save_token(refresh: str, keys: dict) -> None:
    """新しいリフレッシュトークンを暗号化して保存し、X_COMMIT=1 なら すぐに push する（古いものはもう使えないため）。"""
    import subprocess
    LOG.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(encrypt(refresh, keys["client_secret"]) + "\n", encoding="utf-8")
    if os.environ.get("X_COMMIT") == "1":
        subprocess.run(["git", "add", str(TOKEN_FILE)], check=True, cwd=ROOT)
        subprocess.run(["git", "commit", "-q", "-m", "x token"], check=True, cwd=ROOT)
        subprocess.run(["bash", "scripts/push_retry.sh", "-n", "8", "-s", "15"], check=True, cwd=ROOT)


def access_token(keys: dict) -> str:
    """リフレッシュトークンで新しい鍵を取る。保存した token.enc → secrets の X_REFRESH_TOKEN の順に試す。
    Client Secret がどれか決まらないとき（前の名前で、形で見分けられないものが2つ以上）は、候補を順に試す。"""
    if not (keys.get("client_id") and keys.get("client_secret")):
        last: Exception | None = None
        for (nid, cid), (nsec, sec) in keys.get("pairs", []):
            try:
                tok = access_token({**keys, "client_id": cid, "client_secret": sec, "pairs": []})
                print(f"{nid or 'Client ID'} を Client ID、{nsec} を Client Secret として使った")
                return tok
            except RuntimeError as e:
                last = e
        raise RuntimeError(f"Client ID と Client Secret の組み合わせのどれでも鍵を新しくできなかった（{last}）")
    import requests
    tries = []
    if TOKEN_FILE.exists():
        try:
            tries.append(("保存したもの", decrypt(TOKEN_FILE.read_text(encoding="utf-8").strip(), keys["client_secret"])))
        except Exception:  # noqa: BLE001  暗号を解けない（Client Secret を作り直した）ときは secrets のほうへ
            print("保存したリフレッシュトークンを読めなかった")
    if keys.get("refresh_secret"):
        tries.append(("secrets の X_REFRESH_TOKEN", keys["refresh_secret"]))
    if not tries:
        raise SystemExit("リフレッシュトークンが無い（secrets の X_REFRESH_TOKEN を入れる）")
    last = ""
    for name, rt in tries:
        r = requests.post(TOKEN_URL, auth=(keys["client_id"], keys["client_secret"]), timeout=30,
                          data={"grant_type": "refresh_token", "refresh_token": rt, "client_id": keys["client_id"]})
        if r.status_code < 300:
            j = r.json()
            if j.get("refresh_token"):
                _save_token(j["refresh_token"], keys)
            print(f"鍵を新しくした（{name}）")
            return j["access_token"]
        last = f"{name}：{r.status_code} {r.text[:200]}"
        print("鍵を新しくできなかった：" + last)
    raise RuntimeError("X の鍵を新しくできなかった。X の開発者の画面でトークンを作り直し、secrets の X_REFRESH_TOKEN を入れ替える（" + last + "）")


def whoami(token: str) -> str:
    """鍵がどのアカウントのものか（@ユーザー名）。読み取り1回 0.010ドル。"""
    import requests
    r = requests.get("https://api.x.com/2/users/me", timeout=30, headers={"Authorization": f"Bearer {token}"})
    if r.status_code >= 300:
        raise RuntimeError(f"アカウントを確かめられなかった（{r.status_code}）：{r.text[:300]}")
    d = r.json()["data"]
    return f"@{d['username']}（{d.get('name', '')}）"


class XLocked(RuntimeError):
    """X がアカウントをロックしている（持ち主が x.com にログインして解くまで、何度試しても投稿できない）。"""


LOCK_FILE = LOG / "locked.txt"      # ロックと分かった時刻（1行目）と X の返事。投稿の記録（*.json）とは別の名前にして、投稿数に数えない


def is_locked_reply(status: int, body: str) -> bool:
    b = body.lower()
    return status == 403 and "locked" in b and "account" in b


def locked_today(now: datetime) -> bool:
    """今日（日本時間）すでに、ロックで投稿できないと分かっているか。日付が変わったら、もう一度だけ試す。"""
    try:
        return LOCK_FILE.read_text(encoding="utf-8").split("\n", 1)[0].startswith(now.strftime("%Y-%m-%d"))
    except OSError:
        return False


def post(text: str, token: str) -> str:
    """投稿して、投稿のIDを返す。"""
    import requests
    if has_url(text):
        raise ValueError("URLらしい文が入っている（リンク入りは0.20ドルになるので投稿しない）")
    r = requests.post(API, json={"text": text}, timeout=30,
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    if is_locked_reply(r.status_code, r.text):
        raise XLocked(f"X のアカウントがロックされている。x.com にログインして解除する（{r.status_code}）：{r.text[:300]}")
    if r.status_code >= 300:
        raise RuntimeError(f"X の投稿に失敗した（{r.status_code}）：{r.text[:300]}")
    return r.json()["data"]["id"]


def _log_path(date: str, kind: str) -> Path:
    return LOG / f"{date}-{kind}.json"


def _posted_today(now: datetime) -> int:
    today = now.strftime("%Y-%m-%d")
    n = 0
    for p in LOG.glob("*.json"):
        try:
            n += json.loads(p.read_text(encoding="utf-8")).get("at", "").startswith(today)
        except (OSError, ValueError):
            pass
    return n


def plan(data: dict, kind: str, date: str | None) -> list[tuple[str, str, str]]:
    """出すもの（日付, 種類, 文）の一覧。すでに出したものは入れない。"""
    now = data["now"]
    today = now.strftime("%Y%m%d")
    out = []
    if kind in ("auto", "yoho"):
        d = date or today
        if (kind == "yoho" or YOHO_HOURS[0] <= now.hour < YOHO_HOURS[1]) and not _log_path(d, "yoho").exists():
            t = yoho_text(data, d)
            if t:
                out.append((d, "yoho", t))
    if kind in ("auto", "kekka"):
        days = [date] if date else [(now - timedelta(days=i)).strftime("%Y%m%d") for i in range(KEKKA_DAYS - 1, -1, -1)]
        for d in days:
            if _log_path(d, "kekka").exists():
                continue
            t = kekka_text(data, d)
            if t:
                out.append((d, "kekka", t))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["auto", "yoho", "kekka", "check"], default="auto")
    ap.add_argument("--date", default="")
    ap.add_argument("--post", action="store_true", help="実際に投稿する（無ければ表示だけ）")
    a = ap.parse_args(argv)
    if a.kind == "check":   # 鍵が通るかと、どのアカウントで投稿するかだけを確かめる（投稿はしない）
        print("投稿するアカウント：" + whoami(access_token(oauth2_env())))
        return 0
    import build
    data = build.load(ROOT)
    items = plan(data, a.kind, a.date or None)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not items:
        print("出すものは無い")
        return 0
    cap = int(os.environ.get("X_MAX_PER_DAY", "4"))
    token = None
    for d, kind, text in items:
        head = f"--- {d} {kind}（{weighted_len(text)}/{LIMIT}）{'' if a.post else '（表示だけ）'}"
        print(head + "\n" + text)
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"### {head}\n\n```\n{text}\n```\n\n")
        if not a.post:
            continue
        if _posted_today(data["now"]) >= cap:
            print(f"今日はもう {cap} 件投稿したので止める")
            break
        if locked_today(data["now"]):     # 起動のたびに試して失敗を重ねない。知らせは、ロックと分かった最初の1回だけ
            print("今日はアカウントのロックで投稿できないと分かっているので、試さない（x.com にログインして解除する。明日また1回試す）")
            break
        if token is None:
            token = access_token(oauth2_env())
        try:
            pid = post(text, token)
        except XLocked as e:
            LOG.mkdir(parents=True, exist_ok=True)
            LOCK_FILE.write_text(f'{data["now"].isoformat(timespec="seconds")}\n{e}\n', encoding="utf-8")
            raise                         # この回だけ失敗にして知らせる（記録は「投稿の記録を保存」の手順が残す）
        LOCK_FILE.unlink(missing_ok=True)   # 投稿できたら、ロックの記録を消す
        LOG.mkdir(parents=True, exist_ok=True)
        _log_path(d, kind).write_text(json.dumps({"id": pid, "at": data["now"].isoformat(timespec="seconds"), "text": text},
                                                 ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"投稿した：{pid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
