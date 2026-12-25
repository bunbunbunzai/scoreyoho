import json
import os
import subprocess
from datetime import datetime

import pytest

import forecast
import validate
from samples import GAME, OPTS, pred


def good():
    return forecast.finalize(pred(), OPTS)


def test_valid_prediction_passes():
    assert validate.check(good(), GAME, OPTS) == []


def test_probs_must_match_mu_sigma():
    p = good(); p["mu"] = 9.0
    assert any("forecast.py" in e for e in validate.check(p, GAME, OPTS))


def test_banned_words():
    p = good(); p["summary"] = "横浜BCが必ず勝つ。差は大きくなる見込みだ。"
    assert validate.check(p, GAME, OPTS)


def test_update_after_cutoff():
    p = good(); p["updates"].append({"at": "2026-12-04T18:40:00+09:00", "text": "見直し"})
    assert validate.check(p, GAME, OPTS)


def test_update_time_needs_a_timezone():
    """時刻に +09:00 が無い・文字でないときは、例外で落ちずにエラーにする（監査 M4）。"""
    for at in ("2026-12-03T21:15:00", 20261203):
        p = good(); p["updates"][0]["at"] = at
        assert any("時刻" in e for e in validate.check(p, GAME, OPTS)), at


def test_guide_diff():
    """版3の予報の数が目安と違えば知らせる。版2までは、動かしてよかったので見ない。"""
    p = dict(good(), mu=2.0, sigma=15.0)                       # 記録の無いリーグの目安は 2.0・15.0
    assert validate.guide_diff(p, GAME, [], {}) == ""
    assert "mu 3.0（目安 2.0）" in validate.guide_diff(dict(p, mu=3.0), GAME, [], {})
    assert validate.guide_diff(dict(p, mu=3.0, model=2), GAME, [], {}) == ""


def test_readable_and_date_report_a_broken_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SCORE_PRED_DIR", str(tmp_path / "predictions"))
    monkeypatch.setenv("SCORE_DATA_DIR", str(tmp_path / "data"))
    d = tmp_path / "predictions/20261204"
    d.mkdir(parents=True)
    validate.common.save_json("winner/games/20261204.json", {"0440-51": GAME})
    validate.common.save_json("winner/basket_options.json", OPTS)
    (d / "0440-51.json").write_text(json.dumps(good()), encoding="utf-8")
    assert validate.main(["--readable"]) == 0 and validate.main(["--date", "20261204"]) == 0
    (d / "0440-51.json").write_text('{"gid": "0440-5', encoding="utf-8")
    assert validate.main(["--readable"]) == 1 and validate.main(["--date", "20261204"]) == 1
    assert "0440-51" in capsys.readouterr().out


def test_missing_and_out_of_range():
    p = good(); del p["points"]; p["sigma"] = 30
    errs = validate.check(p, GAME, OPTS)
    assert any("points" in e for e in errs) and any("sigma" in e for e in errs)


def test_other_game_rejected():
    p = good(); p["home"] = "島根"
    assert validate.check(p, GAME, OPTS)


def test_frozen_state():
    """ファイルを触ったコミット（古い順）から、締切の後のコミットがあるかと、締切の時点の内容を持つコミットを決める。"""
    t = lambda hm: datetime.fromisoformat(f"2026-12-04T{hm}:00+09:00")  # noqa: E731
    dl = t("18:55")
    assert validate.frozen_state([("a", t("10:00"), "A"), ("b", t("12:00"), "M")], dl) == (False, "b")
    assert validate.frozen_state([("a", t("10:00"), "A"), ("b", t("19:30"), "M"), ("c", t("19:45"), "M")], dl) == (True, "a")
    assert validate.frozen_state([("a", t("19:30"), "A")], dl) == (True, None)
    assert validate.frozen_state([("a", t("10:00"), "A"), ("b", t("12:00"), "D"), ("c", t("19:30"), "A")], dl) == (True, None)


def _git(repo, *args, when=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    if when:
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    return subprocess.run(["git", "-C", str(repo), *args], check=True, env=env, capture_output=True, text=True).stdout


def _commit(repo, when):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", when, when=when)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """12月4日の4試合（締切 18:55）のうち3試合の予報を、10:00 にコミットしたリポジトリ。今は12月5日 10:00。"""
    r = tmp_path / "repo"
    (r / "data/winner/games").mkdir(parents=True)
    (r / "predictions/20261204").mkdir(parents=True)
    games = {g: dict(GAME, gid=g) for g in ("0440-50", "0440-51", "0440-52", "0440-53")}
    (r / "data/winner/games/20261204.json").write_text(json.dumps(games, ensure_ascii=False), encoding="utf-8")
    _git(r, "init", "-q", "-b", "main")
    for g in ("0440-50", "0440-51", "0440-52"):
        (r / f"predictions/20261204/{g}.json").write_text(f'{{"v": 1, "gid": "{g}"}}\n', encoding="utf-8")
    _commit(r, "2026-12-04T10:00:00+09:00")
    monkeypatch.setenv("SCORE_DATA_DIR", str(r / "data"))
    monkeypatch.setenv("SCORE_PRED_DIR", str(r / "predictions"))
    monkeypatch.setenv("NOW_JST", "2026-12-05T10:00")
    return r


def test_frozen_after_deadline(repo):
    """締切の後に書き換えた・消した予報は締切の時点の内容に戻し、締切の後に初めて作った予報は使わない。
    書き換えを元に戻したものは問題にしない。サイト全体は止めない（レビュー I1）。"""
    p = repo / "predictions/20261204"
    (p / "0440-50.json").write_text('{"v": 2}\n')
    (p / "0440-51.json").write_text('{"v": 2}\n')
    (p / "0440-52.json").unlink()
    (p / "0440-53.json").write_text('{"v": 2}\n')
    _commit(repo, "2026-12-04T19:30:00+09:00")
    (p / "0440-50.json").write_text('{"v": 1, "gid": "0440-50"}\n')
    _commit(repo, "2026-12-04T19:45:00+09:00")
    msgs = validate.freeze(validate.common.now_jst())
    assert [m.split("：")[0] for m in msgs] == [f"predictions/20261204/0440-5{n}.json" for n in (1, 2, 3)]
    assert (p / "0440-51.json").read_text() == '{"v": 1, "gid": "0440-51"}\n'
    assert (p / "0440-52.json").read_text() == '{"v": 1, "gid": "0440-52"}\n'
    assert not (p / "0440-53.json").exists()
    assert validate.freeze(validate.common.now_jst()) == []          # そろえたあとは何も言わない


def test_freeze_cli_reports(repo, tmp_path, monkeypatch):
    """pages はそろえた予報で公開してから知らせる（violations の数を出す）。daily は --strict で失敗にする。"""
    (repo / "predictions/20261204/0440-51.json").write_text('{"v": 2}\n')
    _commit(repo, "2026-12-04T19:30:00+09:00")
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert validate.main(["--freeze", "--strict"]) == 1 and out.read_text().splitlines()[-1] == "violations=1"
    assert validate.main(["--freeze"]) == 0 and out.read_text().splitlines()[-1] == "violations=0"


def test_freeze_refuses_shallow_history(repo, tmp_path, monkeypatch):
    """履歴が途中までしか無い取り出し（fetch-depth: 1）では、締切の前後が分からないので何も変えずに止める。"""
    (repo / "data/note.txt").write_text("x")
    _commit(repo, "2026-12-05T09:00:00+09:00")
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{repo}", str(shallow)], check=True, capture_output=True)
    monkeypatch.setenv("SCORE_PRED_DIR", str(shallow / "predictions"))
    before = sorted(x.name for x in (shallow / "predictions/20261204").iterdir())
    with pytest.raises(RuntimeError):
        validate.freeze(validate.common.now_jst())
    assert validate.main(["--freeze"]) == 1
    assert sorted(x.name for x in (shallow / "predictions/20261204").iterdir()) == before


def test_a_forecast_made_with_the_old_formula_still_passes():
    """2026-12-13 より前の式で作った予報（model の欄が無い）は、前の式で点検する。朝の見直しで mu を変えても、前の式のまま通る。"""
    old = forecast.finalize(dict(pred(), probs=[], marks={}, confidence=""), OPTS)
    assert "model" not in old and old["probs"][0] == 12 and validate.check(old, GAME, OPTS) == []
    new = good()
    assert new["model"] == 3 and new["probs"][0] == 9
    del new["model"]                                         # いまの式の確率なのに model が無い → 前の式と合わない
    assert any("forecast.py" in e for e in validate.check(new, GAME, OPTS))


def test_model_is_written_by_the_program():
    p = good(); p["model"] = 5
    assert any("model" in e for e in validate.check(p, GAME, OPTS))


def test_a_model2_forecast_still_passes():
    """2026-12-13〜18 の式（model 2）で作った予報は、その版の補正と区切りで点検して通る。"""
    p = forecast.finalize(dict(pred(), model=2), OPTS)
    assert p["model"] == 2 and validate.check(p, GAME, OPTS) == []
