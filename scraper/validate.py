"""予報ファイルの点検と、締切の時点の予報へのそろえ（締切の後の書き換え・削除・追加を公開と採点に使わない）。"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import bands
import common
import digest
import forecast
import form
import injury
import sform

CUTOFF = timedelta(minutes=20)
BANNED = ["絶対", "必ず", "確実", "儲か", "鉄板"]
PHASES = {"前日夜", "当日朝", "予備"}
MAKERS = {"定期タスク", "予備"}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(pred: dict, game: dict, options: list[dict]) -> list[str]:
    """エラーの文の並び（無ければ空）。"""
    e = []
    for k in ("gid", "date", "league", "home", "away"):
        if pred.get(k) != game.get(k):
            e.append(f"{k} が試合と合わない（{pred.get(k)} / {game.get(k)}）")
    if pred.get("phase") not in PHASES:
        e.append(f"phase が不正: {pred.get('phase')}")
    if pred.get("made_by") not in MAKERS:
        e.append(f"made_by が不正: {pred.get('made_by')}")
    soccer_ = game.get("sport") == "soccer"
    mu, sigma, lh, la = pred.get("mu"), pred.get("sigma"), pred.get("lh"), pred.get("la")
    if soccer_:
        for k, v in (("lh", lh), ("la", la)):
            if not _num(v) or not 0.2 <= v <= 4.5:
                e.append(f"{k} は 0.2〜4.5 の数: {v}")
        if "mu" in pred or "sigma" in pred:
            e.append("サッカーの予報に mu・sigma がある（lh・la を書く）")
        if pred.get("sport") != "soccer":
            e.append("sport が「soccer」でない（forecast.py --write をやり直す）")
    else:
        if not _num(mu) or not -40 <= mu <= 40:
            e.append(f"mu は −40〜40 の数: {mu}")
        if not _num(sigma) or not 8 <= sigma <= 18:
            e.append(f"sigma は 8〜18 の数: {sigma}")
        if "lh" in pred or "la" in pred:
            e.append("バスケの予報に lh・la がある（mu・sigma を書く）")
    if pred.get("model") not in (None, *range(2, forecast.MODEL + 1)):
        e.append(f"model が不正: {pred.get('model')}（自分では書かない。forecast.py --write が書く）")
    summary = pred.get("summary")
    if not isinstance(summary, str) or not 10 <= len(summary) <= 200:
        e.append("summary は10〜200字")
    points = pred.get("points")
    if not isinstance(points, list) or not 2 <= len(points) <= 4 or not all(isinstance(p, str) and p.strip() for p in points):
        e.append("points は2〜4個の文")
    updates = pred.get("updates")
    if not isinstance(updates, list) or not updates or not all(isinstance(u, dict) and u.get("at") and u.get("text") for u in updates):
        e.append("updates は {at, text} の並び（1つ以上）")
        updates = []
    texts = [summary or ""] + (points if isinstance(points, list) else []) + [u.get("text", "") for u in updates]
    for w in BANNED:
        if any(w in str(t) for t in texts):
            e.append(f"使わない言葉「{w}」がある")
    if updates and game.get("deadline"):
        try:
            ats = [datetime.fromisoformat(u["at"]) for u in updates]
            if any(t.tzinfo is None for t in ats):
                e.append("updates の時刻に「+09:00」が無い（例 2026-12-03T21:15:00+09:00）")
            elif ats[-1] > datetime.fromisoformat(game["deadline"]) - CUTOFF:
                e.append("最後の更新が締切の20分前を過ぎている")
        except (TypeError, ValueError):
            e.append("updates の時刻が読めない")
    if soccer_:
        if _num(lh) and _num(la) and lh > 0 and la > 0:
            want = forecast.finalize({"lh": lh, "la": la, "model": forecast.model_of(pred)}, options, game)
            if any(pred.get(k) != want[k] for k in ("probs", "marks", "confidence")):
                e.append("確率・印・自信度が lh・la と合わない（forecast.py --write をやり直す）")
    elif _num(mu) and _num(sigma) and sigma > 0:
        want = forecast.finalize({"mu": mu, "sigma": sigma, "model": forecast.model_of(pred)}, options)
        if any(pred.get(k) != want[k] for k in ("probs", "marks", "confidence")):
            e.append("確率・印・自信度が mu・sigma と合わない（forecast.py --write をやり直す）")
    return e


def _games(day: str) -> dict:
    return common.load_json(f"winner/games/{day}.json", default={})


def guide_diff(pred: dict, game: dict, bgames: list[dict], hist: dict, injuries: list[dict] | None = None) -> str:
    """見込みの数が、今のデータからの目安と違えばその説明（同じなら空）。版3からの予報は、目安の数を動かさない決まり（PREDICT.md 3節）。
    夜に出したあと結果が入ると目安は動くので、エラーにはせず知らせるだけに使う。リーグの違うカップ戦は、動かしてよいので見ない。"""
    if forecast.model_of(pred) < 3:
        return ""
    if game.get("sport") == "soccer":
        gd = sform.guide(hist, game)
        if "リーグが違う" in gd["note"]:
            return ""
        want = {"lh": gd["lh0"], "la": gd["la0"]}
    else:
        want = {"mu": form.rating_guide(bgames, game["home"], game["away"], game["date"], injuries), "sigma": form.sigma_guide(bgames, game["date"])}
    diff = [f"{k} {pred[k]}（目安 {v}）" for k, v in want.items() if _num(pred.get(k)) and abs(pred[k] - v) > 0.051]
    return "・".join(diff)


def cmd_date(day: str) -> int:
    d = common.pred_dir() / day
    games = _games(day)
    files = sorted(d.glob("*.json")) if d.exists() else []
    need = any((games.get(p.stem) or {}).get("sport") != "soccer" for p in files)     # バスケの予報があるときだけ、バスケの選択肢が要る
    options = bands.load_options() if need else []
    hist = common.load_json("soccer/hist.json", default={})
    bad = 0
    for p in files:
        game = games.get(p.stem)
        try:
            pred = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(pred, dict):
                raise ValueError("中身が予報の形でない")
        except ValueError as e:
            print(f"::error::{p.stem}: JSON が読めない（{e}）", flush=True)
            bad += 1
            continue
        errs = ["試合が一覧に無い"] if game is None else check(pred, game, options)
        if game is not None and not errs:
            d = guide_diff(pred, game, [] if game.get("sport") == "soccer" else digest.load_bgames(game["league"], day), hist,
                           injury.load(day)["list"])
            if d:
                print(f"::warning::{p.stem}: 見込みの数が、今の目安と違う：{d}", flush=True)
        for err in errs:
            print(f"::error::{p.stem}: {err}", flush=True)
        bad += bool(errs)
    print(f"{day}：点検 {'OK' if not bad else f'{bad} 件にエラー'}", flush=True)
    return 1 if bad else 0


def _git(where: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def frozen_state(history: list[tuple[str, datetime, str]], deadline: datetime) -> tuple[bool, str | None]:
    """そのファイルを触ったコミット（古い順に (sha, コミットの時刻, A/M/D)）から、
    （締切の後のコミットがあるか, 締切の時点の内容を持つコミット。その時点でファイルが無かったなら None）。"""
    frozen = None
    for sha, when, status in history:
        if when > deadline:
            return True, frozen
        frozen = None if status == "D" else sha
    return False, frozen


def _history(root: Path, rel: str) -> dict[str, list[tuple[str, datetime, str]]]:
    """rel（予報の置き場）の下のファイルごとに、触ったコミットの並び（古い順。名前の変更は削除と追加として扱う）。"""
    out = _git(root, "log", "--reverse", "--no-renames", "--format=@%H %cI", "--name-status", "--", rel)
    hist: dict[str, list[tuple[str, datetime, str]]] = {}
    sha, when = "", None
    for line in out.splitlines():
        if line.startswith("@"):
            sha, iso = line[1:].split(" ", 1)
            when = datetime.fromisoformat(iso)
        elif "\t" in line:
            status, path = line.split("\t", 1)
            hist.setdefault(path, []).append((sha, when, status[0]))
    return hist


def freeze(now: datetime) -> list[str]:
    """締切を過ぎた試合の予報ファイルを、締切の時点の内容にそろえる（公開と採点はそろえたものを使う）。
    締切の後に書き換えた・消した予報は締切の時点の内容に戻し、締切の後に初めて作った予報は消す。
    時刻はコミットの時刻（%cI。作り直したコミットはその時刻になる）。直したファイルの説明の並びを返す。"""
    src = common.pred_dir()
    if not src.exists():
        return []
    try:
        root = Path(_git(src, "rev-parse", "--show-toplevel").strip())
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"予報の置き場が git のリポジトリの中に無い: {src}") from e
    if _git(root, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise RuntimeError("git の履歴が途中までしか無い（actions/checkout に fetch-depth: 0 が要る）。予報は変えずに止める")
    rel = src.resolve().relative_to(root.resolve()).as_posix()
    games: dict[str, dict] = {}
    msgs = []
    for path, hist in sorted(_history(root, rel).items()):
        m = re.fullmatch(re.escape(rel) + r"/(\d{8})/([^/]+)\.json", path)
        if not m:
            continue
        day, gid = m.groups()
        game = games.setdefault(day, _games(day)).get(gid)
        if not game:
            continue
        deadline = datetime.fromisoformat(game["deadline"])
        if now < deadline:
            continue
        late, frozen = frozen_state(hist, deadline)
        if not late:
            continue
        f = root / path
        want = _git(root, "show", f"{frozen}:{path}") if frozen else None
        have = f.read_text(encoding="utf-8") if f.exists() else None
        if want == have:
            continue   # 締切の時点の内容に戻してある
        hhmm = deadline.strftime("%H:%M")
        if want is None:
            f.unlink()
            msgs.append(f"{path}：締切（{hhmm}）の後に作られた予報。公開と採点に使わない")
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want, encoding="utf-8")
            msgs.append(f"{path}：締切（{hhmm}）の後に{'消された' if have is None else '書き換えられた'}予報。締切の時点の内容に戻した")
    return msgs


def cmd_freeze(strict: bool) -> int:
    """freeze を走らせて、直したファイルを知らせる。GitHub Actions では violations=<数> を出力する。
    strict なら、直したファイルがあれば 1 で終える（daily 用。pages は公開を済ませてから知らせる）。"""
    try:
        msgs = freeze(common.now_jst())
    except (RuntimeError, subprocess.CalledProcessError) as e:
        print(f"::error::締切の時点の予報にそろえられない: {e}", flush=True)
        return 1
    for m in msgs:
        print(f"::warning::{m}", flush=True)
    print(f"締切の時点の予報にそろえる：直したファイル {len(msgs)} 件", flush=True)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"violations={len(msgs)}\n")
    return 1 if strict and msgs else 0


def cmd_readable() -> int:
    """すべての予報ファイルが、公開と採点に使える形か。使えないものがあれば 1（公開を済ませてから知らせるのに使う）。"""
    files = sorted(common.pred_dir().glob("*/*.json"))
    bad = sum(forecast.read_pred(p) is None for p in files)
    print(f"予報ファイル {len(files)} 件：使えないもの {bad} 件", flush=True)
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="予報ファイルの点検")
    ap.add_argument("--date")
    ap.add_argument("--readable", action="store_true", help="すべての予報ファイルが、公開と採点に使える形かを見る")
    ap.add_argument("--freeze", action="store_true", help="締切を過ぎた試合の予報を、締切の時点の内容にそろえる")
    ap.add_argument("--strict", action="store_true", help="--freeze で直したファイルがあれば失敗にする")
    a = ap.parse_args(argv)
    if a.freeze:
        return cmd_freeze(a.strict)
    if a.date:
        return cmd_date(a.date)
    if a.readable:
        return cmd_readable()
    ap.error("--date・--freeze・--readable のどれかを指定する")
    return 2


if __name__ == "__main__":
    sys.exit(main())
