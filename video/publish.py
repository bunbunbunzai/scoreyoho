"""予報がそろった試合の動画を作り、YouTube（スコア予報）に1試合1本ずつ公開する（.github/workflows/youtube.yml から動く）。

  python3 video/publish.py --plan              … これから出す試合の一覧（何も作らない）
  python3 video/publish.py --login             … YouTube につなぐ（表示されたコードを google.com/device に入れてもらう）
  python3 video/publish.py --check             … つながっているチャンネルを確かめる
  python3 video/publish.py --post [--privacy private] [--limit 1]

- 対象は、今日と明日の、予報があって、試合開始まで20分以上ある試合。出したものは data/youtube/<日付>.json に記録し、二度と出さない。
  記録を保存する前に止まったときのために、チャンネルの最近の動画の題名も見て、同じ試合があれば上げない。
- 鍵は secrets：YT_CLIENT_ID・YT_CLIENT_SECRET・GEMINI_API_KEY。つないだあとの鍵（リフレッシュトークン）は、
  YT_CLIENT_SECRET で暗号化して data/youtube/token.enc に置く（X と同じ作り）。"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

VIDEO = Path(__file__).resolve().parent
ROOT = VIDEO.parent
for _p in (VIDEO, ROOT / "site", ROOT / "scraper"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

JST = timezone(timedelta(hours=9))
LOG = ROOT / "data" / "youtube"
CHANNEL = "スコア予報"             # つなぐチャンネルの名前。違うチャンネルなら止める
MARGIN = timedelta(minutes=20)      # 試合開始のこれより前まで
SCOPE = "https://www.googleapis.com/auth/youtube"   # コードを入れてつなぐ方式で使える範囲のうち、投稿ができるもの
YT = "https://www.googleapis.com/youtube/v3"
STOP = {"uploadLimitExceeded", "quotaExceeded", "rateLimitExceeded", "userRateLimitExceeded", "forbidden", "youtubeSignupRequired"}


class Stop(Exception):
    """続けても同じ結果になる失敗（上限・鍵）。残りは次の回に任せる。"""


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def plan(now: datetime, root: Path = ROOT) -> list[dict]:
    """これから出す試合（開始の早い順）。"""
    out = []
    for n, when in ((0, "きょう"), (1, "あす")):
        day = (now + timedelta(days=n)).strftime("%Y%m%d")
        games = _load(root / "data" / "winner" / "games" / f"{day}.json")
        games = games.get("games", games)
        done = _load(root / "data" / "youtube" / f"{day}.json")
        for f in sorted((root / "predictions" / day).glob("*.json")):
            gid = f.stem
            tip = re.fullmatch(r"(\d{1,2}):(\d{2})", str(games.get(gid, {}).get("tipoff", "")))
            if gid in done or not tip:
                continue
            at = datetime.strptime(day, "%Y%m%d").replace(tzinfo=JST) + timedelta(hours=int(tip[1]), minutes=int(tip[2]))
            if now < at - MARGIN:
                out.append({"day": day, "gid": gid, "when": when, "at": at})
    return sorted(out, key=lambda g: (g["at"], g["gid"]))


def _keys() -> tuple[str, str]:
    cid, sec = os.environ.get("YT_CLIENT_ID", "").strip(), os.environ.get("YT_CLIENT_SECRET", "").strip()
    if not (cid and sec):
        raise Stop("secrets の YT_CLIENT_ID・YT_CLIENT_SECRET が無い")
    return cid, sec


def _reason(r) -> str:
    try:
        e = r.json()["error"]
        return e["errors"][0]["reason"] if isinstance(e, dict) and e.get("errors") else str(e)
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _ok(r, what: str):
    if r.status_code < 300:
        return r
    why = _reason(r)
    text = f"{what}に失敗した（{r.status_code} {why}）：{r.text[:300]}"
    raise Stop(text) if why in STOP or r.status_code == 401 else RuntimeError(text)


def access_token() -> str:
    import requests
    from xpost import decrypt
    cid, sec = _keys()
    f = LOG / "token.enc"
    if not f.exists():
        raise Stop("まだ YouTube につないでいない（youtube を手で起動し、login を選ぶ）")
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": cid, "client_secret": sec, "grant_type": "refresh_token", "refresh_token": decrypt(f.read_text().strip(), sec)})
    if r.status_code >= 300:
        raise Stop(f"YouTube の鍵が使えない。youtube を手で起動し、login でつなぎ直す（{r.status_code} {r.text[:200]}）")
    return r.json()["access_token"]


def channel(token: str) -> dict:
    """つながっているチャンネル。名前が違えば止める。"""
    import requests
    r = _ok(requests.get(YT + "/channels", params={"part": "snippet,contentDetails", "mine": "true"}, headers={"Authorization": f"Bearer {token}"}, timeout=30), "チャンネルの確認")
    items = r.json().get("items") or []
    if not items:
        raise Stop("この Google アカウントにはチャンネルが無い")
    s = items[0]["snippet"]
    print(f"チャンネル：{s['title']} {s.get('customUrl', '')} https://www.youtube.com/channel/{items[0]['id']}", flush=True)
    if s["title"].strip() != CHANNEL:
        raise Stop(f"チャンネルの名前が「{CHANNEL}」ではないので止めた")
    return items[0]


def _commit(path: Path, msg: str) -> None:
    """記録をすぐに保存する（YT_COMMIT=1 のときだけ）。"""
    if os.environ.get("YT_COMMIT") != "1":
        return
    for c in (["git", "add", str(path)], ["git", "commit", "-q", "-m", msg], ["bash", "scripts/push_retry.sh", "-n", "8", "-s", "10"]):
        subprocess.run(c, check=True, cwd=ROOT)


def login() -> None:
    import requests
    from xpost import encrypt
    cid, sec = _keys()
    d = _ok(requests.post("https://oauth2.googleapis.com/device/code", data={"client_id": cid, "scope": SCOPE}, timeout=30), "コードの発行").json()
    print(f"\n★ {d['verification_url']} を開き、コード {d['user_code']} を入れて許可してください（{d['expires_in'] // 60}分以内）\n", flush=True)
    wait, end = d.get("interval", 5), time.time() + min(d["expires_in"], 1500)
    while time.time() < end:
        time.sleep(wait)
        r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
            "client_id": cid, "client_secret": sec, "device_code": d["device_code"], "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        j = r.json()
        if r.status_code < 300:
            channel(j["access_token"])
            LOG.mkdir(parents=True, exist_ok=True)
            (LOG / "token.enc").write_text(encrypt(j["refresh_token"], sec) + "\n", encoding="utf-8")
            _commit(LOG / "token.enc", "youtube token")
            print("つながった")
            return
        if j.get("error") == "slow_down":
            wait += 5
        elif j.get("error") != "authorization_pending":
            raise Stop(f"つなげなかった（{j.get('error')}）")
    raise Stop("時間内に許可されなかった。もう一度 login を起動する")


def recent(token: str, ch: dict) -> dict[str, str]:
    """チャンネルの最近の動画（題名の「スコア予報」より前 → ID）。1本も無いチャンネルは 404 が返る。"""
    import requests
    out, page = {}, None
    for _ in range(3):
        r = requests.get(YT + "/playlistItems", timeout=30, headers={"Authorization": f"Bearer {token}"}, params={
            "part": "snippet", "maxResults": 50, "playlistId": ch["contentDetails"]["relatedPlaylists"]["uploads"], **({"pageToken": page} if page else {})})
        if r.status_code == 404:
            break
        j = _ok(r, "投稿ずみの動画の確認").json()
        for i in j.get("items", []):
            out.setdefault(match_key(i["snippet"]["title"]), i["snippet"]["resourceId"]["videoId"])
        page = j.get("nextPageToken")
        if not page:
            break
    return out


def match_key(title: str) -> str:
    return title.split(" スコア予報")[0]


def upload(token: str, mp4: Path, m: dict, privacy: str) -> str:
    import requests
    body = {"snippet": {"title": m["title"], "description": m["description"], "tags": m["tags"], "categoryId": "17", "defaultLanguage": "ja", "defaultAudioLanguage": "ja"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    r = _ok(requests.post("https://www.googleapis.com/upload/youtube/v3/videos", json=body, timeout=60,
                          params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false"},
                          headers={"Authorization": f"Bearer {token}", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(mp4.stat().st_size)}), "投稿の準備")
    with mp4.open("rb") as fh:
        j = _ok(requests.put(r.headers["Location"], data=fh, headers={"Content-Type": "video/mp4"}, timeout=600), "投稿").json()
    got = j.get("status", {}).get("privacyStatus")
    if got != privacy:
        print(f"::warning::{m['title']} の公開の設定が {got} になっている（頼んだのは {privacy}）")
    return j["id"]


def record(g: dict, vid: str, title: str, privacy: str) -> None:
    f = LOG / f"{g['day']}.json"
    LOG.mkdir(parents=True, exist_ok=True)
    d = _load(f)
    d[g["gid"]] = {"id": vid, "title": title, "privacy": privacy, "at": datetime.now(JST).isoformat(timespec="seconds")}
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _commit(f, f"youtube {g['day']} {g['gid']}")


def render(g: dict, work: Path) -> tuple[Path, dict]:
    import material
    import meta
    if not material.main(g["day"], str(work), g["when"], g["gid"]):
        raise RuntimeError("材料を作れない")
    src, mp4 = work / f"{g['gid']}.json", work / f"{g['gid']}.mp4"
    subprocess.run(["bash", str(VIDEO / "make.sh"), str(src), str(mp4), str(os.cpu_count() or 2)], check=True, timeout=1200)
    return mp4, meta.meta(json.loads(src.read_text(encoding="utf-8")))


def post(games: list[dict], privacy: str) -> int:
    """1本ずつ作って上げる。1試合の失敗では止めず、残りを続ける。失敗した数を返す。"""
    ch = channel(access_token())
    bad = 0
    work = ROOT / ".video" / "work"
    work.mkdir(parents=True, exist_ok=True)
    seen = None
    for g in games:
        name = f"{g['day']} {g['gid']}"
        try:
            if datetime.now(JST) >= g["at"] - MARGIN:
                print(f"{name}：開始が近いので出さない")
                continue
            mp4, m = render(g, work)
            token = access_token()          # 鍵は1時間で切れるので、1本ごとに取り直す
            if seen is None:
                seen = recent(token, ch)
            vid = seen.get(match_key(m["title"]))
            if vid:
                print(f"{name}：もう上がっている（{vid}）ので、記録だけ直す")
            else:
                vid = upload(token, mp4, m, privacy)
                seen[match_key(m["title"])] = vid
                print(f"{name}：{m['title']} https://www.youtube.com/watch?v={vid}", flush=True)
            record(g, vid, m["title"], privacy)
            mp4.unlink()
        except Stop:
            raise
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"::error::{name} の動画を出せなかった：{e}", flush=True)
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    for a in ("plan", "login", "check", "post"):
        ap.add_argument("--" + a, action="store_true")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)
    try:
        if a.login:
            login()
            return 0
        if a.check:
            channel(access_token())
            return 0
        games = plan(datetime.now(JST))
        games = games[:a.limit] if a.limit else games
        for g in games:
            print(f"{g['day']} {g['gid']} {g['at']:%H:%M}")
        print(f"これから出す試合：{len(games)}")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                fh.write(f"todo={len(games)}\n")
        return 1 if a.post and games and post(games, a.privacy) else 0
    except Stop as e:
        print(f"::error::{e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
