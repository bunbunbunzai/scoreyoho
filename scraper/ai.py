"""Anthropic API の薄い呼び出し（予備の予報用。keiba-ai の scraper/ai.py から）。

鍵は環境変数 ANTHROPIC_API_KEY（GitHub Secrets）。無ければ何もしない（None を返す）。
鍵がワークスペースに結びついていない場合は、環境変数 ANTHROPIC_WORKSPACE_ID も渡す。
モデルは環境変数 ANTHROPIC_MODEL_BACKUP で差し替えられる（既定 claude-sonnet-5-5）。
使った量は data/ai_usage.jsonl に1行ずつ記録する（費用の見積もりと1日の上限用）。
"""
from __future__ import annotations

import atexit
import json
import os
import sys
import time

import requests

import common

API = "https://api.anthropic.com/v1/messages"
MODELS = {
    "backup": os.environ.get("ANTHROPIC_MODEL_BACKUP", "claude-sonnet-5-5"),
}
FAILS = [0]  # 連続失敗の回数。3回続いたら呼び出し側は打ち切る


def enabled() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def ask(kind: str, system: str, user: str, max_tokens: int = 2000, temperature: float = 0.3) -> str | None:
    """1往復。失敗は最大3回まで間隔を空けて再試行し、だめなら None。
    max_tokens はモデル内部の思考分も含むので、出力の見込みより大きめに取る。temperature はこの世代のモデルでは送らない。"""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    model = MODELS[kind]
    body = {"model": model, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    if os.environ.get("ANTHROPIC_WORKSPACE_ID"):
        headers["anthropic-workspace-id"] = os.environ["ANTHROPIC_WORKSPACE_ID"]
    for attempt in range(3):
        try:
            r = requests.post(API, json=body, timeout=90, headers=headers)
            if r.status_code in (429, 500, 502, 503, 529):
                print(f"api {r.status_code} (retry {attempt + 1}):", r.text[:200], flush=True)
                time.sleep(10 * (attempt + 1))
                continue
            if r.status_code >= 400:
                print(f"api {r.status_code}:", r.text[:300], flush=True)
                FAILS[0] += 1
                return None
            FAILS[0] = 0
            j = r.json()
            text = "".join(c.get("text", "") for c in j.get("content", []) if c.get("type") == "text").strip()
            if not text:
                print("api empty text: stop_reason=", j.get("stop_reason"), "usage=", j.get("usage"), flush=True)
            u = j.get("usage", {})
            _log({"at": common.now_jst().strftime("%Y-%m-%d %H:%M"), "kind": kind, "model": model,
                  "in": u.get("input_tokens"), "out": u.get("output_tokens")})
            return text
        except requests.RequestException as e:
            print("api error:", e, flush=True)
            time.sleep(5 * (attempt + 1))
    FAILS[0] += 1
    return None


def too_many_failures() -> bool:
    return FAILS[0] >= 3


def _fail_exit() -> None:
    """APIの失敗が続いて打ち切ったまま終わるときは、終了コードを1にする（鍵の期限切れなどに気づけるように）。"""
    if too_many_failures():
        print("::error::AIの呼び出しが続けて失敗したので打ち切った（鍵・利用上限・APIの障害を確認）", flush=True)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


atexit.register(_fail_exit)


def _usage_path():
    return common.data_dir() / "ai_usage.jsonl"


def _log(rec: dict) -> None:
    try:
        p = _usage_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def count_today(kind: str) -> int:
    """今日（日本時間）の、その種類の呼び出し回数。"""
    p = _usage_path()
    if not p.exists():
        return 0
    today = common.now_jst().strftime("%Y-%m-%d")
    n = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("kind") == kind and (r.get("at") or "").startswith(today):
            n += 1
    return n


def parse_json(text: str, kind: str = "{"):
    """文章の中から最初のJSON（オブジェクトか配列）を取り出す。後ろに余計な文章や2つ目のJSONがあっても無視する。"""
    i = text.find(kind)
    if i < 0:
        raise ValueError("JSONが見つからない")
    obj, _ = json.JSONDecoder().raw_decode(text[i:])
    return obj
