import pytest

import bands

B = ["1～3点差", "4～6点差", "7～9点差", "10～14点差", "15～19点差", "20～24点差", "25～29点差", "30点差以上"]
OPTS = bands.options_from_labels([f"横浜BC勝利{b}" for b in B] + [f"島根勝利{b}" for b in B])


def test_options_from_labels():
    assert OPTS[0] == {"no": 1, "side": "home", "lo": 1, "hi": 3}
    assert OPTS[7] == {"no": 8, "side": "home", "lo": 30, "hi": None}
    assert OPTS[8] == {"no": 9, "side": "away", "lo": 1, "hi": 3}
    assert OPTS[15] == {"no": 16, "side": "away", "lo": 30, "hi": None}


def test_options_from_labels_needs_16():
    with pytest.raises(ValueError):
        bands.options_from_labels([f"横浜BC勝利{b}" for b in B])


@pytest.mark.parametrize("h,a,no", [(91, 67, 6), (79, 93, 12), (73, 113, 16), (84, 87, 9), (82, 76, 2), (107, 70, 8), (72, 63, 3)])
def test_option_for_matches_real_results(h, a, no):   # 2026年11〜12月のくじ結果の実例
    assert bands.option_for(h, a, OPTS) == no


def test_option_for_rejects_tie():
    with pytest.raises(ValueError):
        bands.option_for(80, 80, OPTS)


def test_parse_band_accepts_other_tildes():
    assert bands.parse_band("1〜3点差") == (1, 3) and bands.parse_band("10~14点差") == (10, 14)
    with pytest.raises(ValueError):
        bands.parse_band("その他")


def test_label():
    assert bands.label(12, OPTS, "香川", "奈良") == "奈良勝利10～14点差"
    assert bands.label(8, OPTS, "香川", "奈良") == "香川勝利30点差以上"


def test_save_options_rejects_change(tmp_data):     # tmp_data：SCORE_DATA_DIR を tmp_path にする fixture
    bands.save_options(OPTS); bands.save_options(OPTS)
    assert bands.load_options() == OPTS
    changed = [dict(o) for o in OPTS]; changed[0]["hi"] = 2
    with pytest.raises(RuntimeError):
        bands.save_options(changed)
