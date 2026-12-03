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


def test_missing_and_out_of_range():
    p = good(); del p["points"]; p["sigma"] = 30
    errs = validate.check(p, GAME, OPTS)
    assert any("points" in e for e in errs) and any("sigma" in e for e in errs)


def test_other_game_rejected():
    p = good(); p["home"] = "島根"
    assert validate.check(p, GAME, OPTS)


def test_frozen_after_deadline():
    f = "predictions/20261204/0440-51.json"
    assert len(validate.frozen_violations([(f, "2026-12-04T19:00:00+09:00", "2026-12-04T18:55:00+09:00")])) == 1
    assert validate.frozen_violations([(f, "2026-12-04T18:30:00+09:00", "2026-12-04T18:55:00+09:00")]) == []
