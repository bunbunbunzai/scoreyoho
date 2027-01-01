"""毎日の自動運用のスクリプト：回と対象日の決め方（daily_plan.sh）、回ごとの取得（daily.sh）、完了印の見張り（check_runs.py）。"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from common import JST

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_runs  # noqa: E402


def run_plan(phase: str, date: str, sched: str, now: str) -> tuple[str, str]:
    """NOW_EPOCH（日本時間の now）を付けて daily_plan.sh を呼び、(phase, date) を返す。失敗は CalledProcessError。"""
    epoch = int(datetime.fromisoformat(now).replace(tzinfo=JST).timestamp())
    out = subprocess.run(["bash", str(SCRIPTS / "daily_plan.sh"), phase, date, sched], env={**os.environ, "NOW_EPOCH": str(epoch)},
                         capture_output=True, text=True, check=True).stdout
    kv = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return kv["phase"], kv["date"]


@pytest.mark.parametrize("sched,now,want", [
    ("10 22 * * *", "2026-12-04T07:10", ("morn", "20261204")),
    ("20 9 * * *", "2026-12-04T18:20", ("eve", "20261204")),
    ("30 14 * * *", "2026-12-05T00:10", ("night", "20261204")),    # 0時を過ぎた予備の night は前日
])
def test_plan(sched, now, want):
    assert run_plan("", "", sched, now) == want


@pytest.mark.parametrize("sched,now,want", [
    # GitHub の時刻指定は大きく遅れることがある（2026-12-05：22:50 の night が翌朝 6:41 に、18:20 の eve が 3:07 に動き、
    # 12/5 の回として完了印を付けたので、その日の正しい回が止まるところだった）。対象日は、起動した時刻ではなく予定の時刻から決める
    ("50 13 * * *", "2026-12-05T06:41", ("night", "20261204")),
    ("20 9 * * *", "2026-12-05T03:07", ("eve", "20261204")),
    ("10 22 * * *", "2026-12-05T09:30", ("morn", "20261205")),
    ("40 3 * * *", "2026-12-05T13:00", ("noon", "20261205")),
])
def test_plan_late_schedule_keeps_its_own_day(sched, now, want):
    assert run_plan("", "", sched, now) == want


@pytest.mark.parametrize("sched,phase", [
    ("10 22 * * *", "morn"), ("50 22 * * *", "morn"), ("40 3 * * *", "noon"), ("20 4 * * *", "noon"),
    ("20 9 * * *", "eve"), ("0 10 * * *", "eve"), ("50 13 * * *", "night"), ("30 14 * * *", "night"),
])
def test_plan_every_cron(sched, phase):
    assert run_plan("", "", sched, "2026-12-04T12:00")[0] == phase


def test_plan_rejects_bad_phase():
    with pytest.raises(subprocess.CalledProcessError):
        run_plan("lunch", "", "", "2026-12-04T12:00")


def test_plan_manual_and_bad_input():
    assert run_plan("night", "20261130", "", "2026-12-04T12:00") == ("night", "20261130")
    assert run_plan("night", "", "", "2026-12-04T23:10") == ("night", "20261204")
    for args in (("", "", "5 5 * * *"), ("morn", "20261131", "")):                # 知らない cron・無い日付
        with pytest.raises(subprocess.CalledProcessError):
            run_plan(*args, "2026-12-04T12:00")


def run_daily(tmp_path: Path, phase: str, date: str, fail: str = "") -> tuple[int, list[str]]:
    """偽の python（呼ばれた引数を書き留め、fail を含む呼び出しだけ失敗する）で daily.sh を走らせる。"""
    log, bin_dir = tmp_path / "calls.txt", tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "python"
    fake.write_text(f'#!/usr/bin/env bash\necho "$*" >> "{log}"\n'
                    f'if [ -n "{fail}" ] && [[ "$*" == *"{fail}"* ]]; then exit 1; fi\nexit 0\n')
    fake.chmod(0o755)
    r = subprocess.run(["bash", str(SCRIPTS / "daily.sh"), phase, date], env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"},
                       capture_output=True, text=True)
    return r.returncode, log.read_text().splitlines() if log.exists() else []


def test_daily_morn_steps(tmp_path):
    """採点の前に予報を締切の時点の内容にそろえ（レビュー I1）、最後に前日の試合の結果がそろったかを見る（レビュー I2）。"""
    assert run_daily(tmp_path, "morn", "20270101") == (0, [
        "scraper/toto.py list", "scraper/toto.py odds --date 20270101", "scraper/toto.py odds --date 20270102",
        "scraper/bleague.py --league premier", "scraper/bleague.py --league one", "scraper/injury.py",
        "scraper/toto.py results --weeks 2", "scraper/validate.py --freeze --strict", "scraper/score.py",
        "scripts/check_runs.py --results --date 20261231", "scraper/jschedule.py"])


def test_daily_morn_bleague_schedule_on_mon_thu(tmp_path):
    """Bリーグ公式の日程（順位予報の残りの試合）は、月曜と木曜の朝だけ取り直す（一覧を40ページほど読むので毎日は取らない）。"""
    for d in ("20261228", "20261231"):                       # 月曜・木曜
        rc, calls = run_daily(tmp_path / d, "morn", d) if (tmp_path / d).mkdir() is None else (None, None)
        assert rc == 0 and calls[-2:] == ["scraper/jschedule.py", "scraper/bschedule.py"]


def test_daily_night_steps(tmp_path):
    assert run_daily(tmp_path, "night", "20261204") == (0, [
        "scraper/toto.py results --weeks 2", "scraper/bleague.py --league premier", "scraper/bleague.py --league one",
        "scraper/validate.py --freeze --strict", "scraper/score.py"])


def test_daily_res_steps(tmp_path):
    """試合のあとの結果の取得（watch_results.py が呼ぶ）：くじの結果（今週の分）→ 締切の時点にそろえる → 採点。Bリーグ公式は速報スコアだけ先に取る（残りは夜と朝に任せる）。"""
    rc, calls = run_daily(tmp_path, "res", "20261212")
    steps = ["scraper/quick.py --date 20261212", "scraper/toto.py results --weeks 1", "scraper/validate.py --freeze --strict", "scraper/score.py"]
    assert rc == 0 and calls == steps


def test_daily_res_goes_on_without_the_quick_scores(tmp_path):
    """速報スコアが取れなくても、くじの結果は取り、その回を失敗にしない（表示だけの材料のため）。"""
    rc, calls = run_daily(tmp_path, "res", "20261212", fail="quick.py")
    assert rc == 0 and calls[-1] == "scraper/score.py" and len(calls) == 4


def test_daily_keeps_going_after_a_failure(tmp_path):
    rc, calls = run_daily(tmp_path, "eve", "20261204", fail="odds --date 20261205")
    assert rc == 1 and calls == ["scraper/toto.py list", "scraper/toto.py odds --date 20261205", "scraper/toto.py odds --date 20261204",
                                "scraper/injury.py"]


def test_check_runs(tmp_path):
    (tmp_path / "data/winner/games").mkdir(parents=True)
    (tmp_path / "data/runs").mkdir(parents=True)
    (tmp_path / "data/winner/games/20261204.json").write_text('{"0440-51": {}}')
    (tmp_path / "data/runs/20261204-morn.done").write_text("x")
    assert check_runs.missing(tmp_path, "20261204") == ["night"]
    assert check_runs.missing(tmp_path, "20261203") == []                          # 試合の無い日は見ない
    assert check_runs.main(["--date", "20261204", "--root", str(tmp_path)]) == 1


def test_check_runs_finds_games_without_a_forecast(tmp_path, capsys):
    """予報の無いまま締切を過ぎた試合があれば、完了印がそろっていても知らせる（監査 H1）。"""
    for d in ("data/winner/games", "data/runs", "predictions/20261204"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "data/winner/games/20261204.json").write_text('{"0440-51": {"home": "a", "away": "b"}, "0440-52": {"home": "c", "away": "d"}}')
    for ph in check_runs.PHASES:
        (tmp_path / f"data/runs/20261204-{ph}.done").write_text("x")
    (tmp_path / "predictions/20261204/0440-51.json").write_text("{}")
    args = ["--date", "20261204", "--root", str(tmp_path)]
    assert check_runs.main(args) == 1
    out = capsys.readouterr().out
    assert "0440-52 c vs d" in out and "0440-51" not in out
    (tmp_path / "predictions/20261204/0440-52.json").write_text("{}")
    assert check_runs.main(args) == 0


def test_check_runs_works_without_installed_packages(tmp_path):
    """alert.yml は pip install をせずに動かす。標準ライブラリだけで動かないと、見張りが何も言わずに止まる。"""
    r = subprocess.run([sys.executable, "-S", str(SCRIPTS / "check_runs.py"), "--date", "20261204", "--root", str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "問題なし" in r.stdout, r.stderr


def test_daily_missing_results_is_not_a_failed_run(tmp_path):
    """前日の結果がそろっていないだけなら終了コード3（完了印は付けて、知らせだけ出す）。取得も失敗していれば1（監査 M11）。"""
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    rc, calls = run_daily(tmp_path / "a", "morn", "20270101", fail="check_runs.py")
    assert rc == 3 and calls[-1] == "scraper/jschedule.py"
    assert run_daily(tmp_path / "b", "morn", "20270101", fail=".py --")[0] == 1


def test_check_results(tmp_path):
    """次の朝の見張り：前日の試合ごとに、くじの結果とBリーグ公式の最終スコアがあるか（取得が黙って0件になったのに気づくため。レビュー I2）。"""
    import json
    from samples import GAME
    games = {"0440-51": GAME, "0440-52": dict(GAME, gid="0440-52", home="三遠", away="北海道"),
             "0440-53": dict(GAME, gid="0440-53", home="滋賀", away="A東京")}
    results = {"0440-51": {"status": "当せん"}, "0440-52": {"status": "不成立"}}
    final = {"key": "1", "league": "B.PREMIER", "date": "20261204", "home": "横浜BC", "away": "島根", "home_score": 80, "away_score": 78,
             "state": "FINAL"}
    for rel, obj in (("winner/games/20261204.json", games), ("winner/results.json", results), ("bleague/2026/premier.json", {"1": final})):
        (tmp_path / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "data" / rel).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    assert check_runs.missing_results(tmp_path, "20261204") == ["0440-53 滋賀 vs A東京：くじの結果が無い",
                                                                "0440-53 滋賀 vs A東京：Bリーグ公式の最終スコアが無い"]
    assert check_runs.missing_results(tmp_path, "20261203") == []
    assert check_runs.main(["--results", "--date", "20261204", "--root", str(tmp_path)]) == 1
