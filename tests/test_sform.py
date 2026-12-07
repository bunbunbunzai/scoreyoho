"""サッカーのチームの材料（もとは、くじ結果のページの90分のスコア）。"""
import pytest

import digest
import sform


def _g(gid, date, home, hs, as_, away, league="J1リーグ", status="当せん"):
    return gid, {"date": date, "league": league, "section": "第1節", "home": home, "away": away,
                 "home_score": hs, "away_score": as_, "status": status}


HIST = dict([
    _g("a1", "20260901", "A", 2, 0, "B"), _g("a2", "20260901", "C", 1, 1, "D"),
    _g("a3", "20260908", "B", 1, 0, "C"), _g("a4", "20260908", "D", 0, 3, "A"),
    _g("a5", "20260915", "A", 1, 1, "C"), _g("a6", "20260915", "B", 2, 2, "D"),
    _g("a7", "20260918", "B", None, None, "A", status="不成立"),
    _g("c1", "20260920", "A", 3, 0, "X", league="天皇杯"),
    _g("a8", "20261003", "A", 0, 5, "D"),                       # 予報する日より後の試合（使わない）
    _g("e1", "20260905", "E", 2, 1, "F", league="J2リーグ"), _g("e2", "20260912", "F", 0, 0, "E", league="J2リーグ"),
])
GAME = {"gid": "0441-20", "date": "20261001", "league": "J1リーグ", "section": "第9節", "tipoff": "18:00", "venue": "パナスタ",
        "home": "A", "away": "B", "home_full": "エー", "away_full": "ビー", "deadline": "2026-10-01T17:50:00+09:00", "sport": "soccer"}


def test_team_form_counts_league_games_before_the_day():
    f = sform.team_form(HIST, "A", "20261001")
    assert (f["league"], f["n"], f["w"], f["d"], f["l"]) == ("J1リーグ", 3, 2, 1, 0)
    assert (f["home_w"], f["home_d"], f["home_l"], f["away_w"], f["away_d"], f["away_l"]) == (1, 1, 0, 1, 0, 0)
    assert (f["gf"], f["ga"]) == (2.0, 0.33)
    assert f["rest_days"] == 10                                  # 9/20 のカップ戦の次の日から数える
    last = f["last5"]
    assert [(x["date"], x["opp"], x["home"], x["gf"], x["ga"], x["league"]) for x in last[:2]] == \
        [("20260920", "X", True, 3, 0, "天皇杯"), ("20260915", "C", True, 1, 1, "J1リーグ")]
    assert len(last) == 4                                         # 不成立と、後の日の試合は入らない


def test_team_with_no_games_this_season():
    f = sform.team_form(HIST, "X2", "20261001")
    assert (f["n"], f["league"], f["gf"], f["rest_days"], f["last5"]) == (0, None, None, None, [])


def test_baseline_uses_set_values_while_the_league_has_few_games():
    b = sform.baseline(HIST, "J1リーグ", "20261001")
    assert (b["n"], b["thin"], b["home_goals"], b["away_goals"]) == (6, True, sform.PRIOR_HOME, sform.PRIOR_AWAY)
    many = dict(_g(f"m{i}", "20260901", f"T{i}", 2, 1, f"U{i}") for i in range(30))
    b = sform.baseline(many, "J1リーグ", "20261001")
    assert (b["n"], b["thin"], b["home_goals"], b["away_goals"], b["draw_rate"]) == (30, False, 2.0, 1.0, 0)


def test_guide_leans_to_the_average_with_few_games():
    g = sform.guide(HIST, GAME)
    assert sform.SHRINK == 20                                    # 2026-12-08：今季の443試合に当てはめて決めた重み
    assert g["lh0"] == pytest.approx(1.56, abs=0.011) and g["la0"] == pytest.approx(1.01, abs=0.011)
    assert g["note"] == ""


def test_guide_notes_thin_data_and_different_leagues():
    g = sform.guide(HIST, dict(GAME, away="X2"))
    assert "データ不足" in g["note"] and "X2" in g["note"]
    g = sform.guide(HIST, dict(GAME, league="天皇杯", away="E"))
    assert "リーグが違う" in g["note"]
    assert 0.3 <= g["lh0"] <= 3.5 and 0.3 <= g["la0"] <= 3.5


def test_h2h_this_season():
    assert [(x["date"], x["home"], x["home_score"], x["away_score"]) for x in sform.h2h(HIST, "B", "A", "20261001")] == [("20260901", "A", 2, 0)]


def test_digest_text_for_a_soccer_game():
    text = digest.digest_soccer(GAME, HIST)
    assert text.startswith("■ 0441-20　J1リーグ 第9節　10月1日（木）18:00　パナスタ（締切 17:50）　サッカー（90分の結果）")
    assert "ホーム：エー（A）／アウェイ：ビー（B）" in text
    assert "【A】J1リーグ 今季 2勝1分0敗（ホーム 1勝1分0敗・アウェイ 1勝0分0敗）　1試合平均 2.0得点・0.33失点　前の試合から中10日" in text
    assert "直近5試合：9/20 ホーム 対X ○ 3-0（天皇杯）、9/15 ホーム 対C △ 1-1" in text
    assert "【直接対決（今季）】9/1 A 2-0 B" in text
    assert "【リーグの目安】J1リーグ 今季 6試合・ホームの平均 1.45得点・アウェイの平均 1.15得点（試合が少ないので決めた値）" in text
    assert "【データからの目安】lh0 = 1.56　la0 = 1.01（ホームの勝ち " in text
    lines = text.splitlines()
    i = lines.index("【選択肢】（スコアはホーム−アウェイの順）")
    assert lines[i + 1] == "1 A勝利 1-0" and lines[i + 18] == "18 引き分け 3-3以上" and len(lines) == i + 19


def test_digest_main_picks_the_material_by_sport(tmp_data, capsys, monkeypatch):
    import json
    monkeypatch.setenv("NOW_JST", "2026-09-30T21:13")
    (tmp_data / "winner/games").mkdir(parents=True)
    (tmp_data / "winner/games/20261001.json").write_text(json.dumps({"0441-20": GAME}, ensure_ascii=False), encoding="utf-8")
    (tmp_data / "soccer").mkdir()
    (tmp_data / "soccer/hist.json").write_text(json.dumps(HIST, ensure_ascii=False), encoding="utf-8")
    assert digest.main(["--date", "20261001", "--pending"]) == 0
    assert capsys.readouterr().out.strip() == "0441-20 J1リーグ 18:00 A vs B サッカー"
    assert digest.main(["--date", "20261001", "--game", "0441-20"]) == 0
    assert "【データからの目安】lh0 = 1.56" in capsys.readouterr().out
