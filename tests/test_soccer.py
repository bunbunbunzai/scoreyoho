import pytest

import soccer


def test_outcomes_are_the_official_18_in_number_order():
    o = soccer.OUTCOMES
    assert [x["no"] for x in o] == list(range(1, 19))
    assert [x["side"] for x in o] == ["home"] * 7 + ["away"] * 7 + ["draw"] * 4
    assert [(x["hs"], x["as"]) for x in o[:6]] == [(1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (3, 2)]
    assert [(x["hs"], x["as"]) for x in o[7:13]] == [(0, 1), (0, 2), (1, 2), (0, 3), (1, 3), (2, 3)]
    assert [(x["hs"], x["as"]) for x in o[14:17]] == [(0, 0), (1, 1), (2, 2)]
    assert all(o[i]["hs"] is None and o[i]["as"] is None for i in (6, 13, 17))
    assert soccer.DISPLAY == [1, 2, 3, 4, 5, 6, 7, 15, 16, 17, 18, 8, 9, 10, 11, 12, 13, 14]


@pytest.mark.parametrize("hs, as_, no", [
    (1, 0, 1), (2, 0, 2), (2, 1, 3), (3, 0, 4), (3, 1, 5), (3, 2, 6), (4, 0, 7), (4, 3, 7), (7, 1, 7),
    (0, 1, 8), (0, 2, 9), (1, 2, 10), (0, 3, 11), (1, 3, 12), (2, 3, 13), (1, 4, 14), (3, 5, 14),
    (0, 0, 15), (1, 1, 16), (2, 2, 17), (3, 3, 18), (5, 5, 18)])
def test_no_for_a_final_score(hs, as_, no):
    assert soccer.no_for(hs, as_) == no


def test_labels_for_the_site_and_the_official_wording():
    assert soccer.label(1, "柏", "福岡") == "柏勝利 1-0"
    assert soccer.label(7, "柏", "福岡") == "柏勝利 4得点以上"
    assert soccer.label(12, "柏", "福岡") == "福岡勝利 1-3"
    assert soccer.label(14, "柏", "福岡") == "福岡勝利 4得点以上"
    assert soccer.label(16, "柏", "福岡") == "引き分け 1-1"
    assert soccer.label(18, "柏", "福岡") == "引き分け 3-3以上"
    assert [soccer.short(n) for n in (1, 7, 9, 14, 15, 18)] == ["1-0", "4点〜", "0-2", "4点〜", "0-0", "3-3〜"]
    assert soccer.official(3, "G大阪", "浦和") == "2 - 1"
    assert soccer.official(7, "G大阪", "浦和") == "G大阪が4得点以上で勝利"
    assert soccer.official(14, "G大阪", "浦和") == "浦和が4得点以上で勝利"
    assert soccer.official(18, "G大阪", "浦和") == "両チーム3得点以上で引き分け"


def test_probs_are_18_whole_percents_that_add_up_to_100():
    p = soccer.probs(1.35, 1.15)
    assert len(p) == 18 and sum(p) == 100 and all(isinstance(x, int) and x >= 0 for x in p)
    assert p[15] == max(p) == 13            # 1-1 がいちばん起きやすい
    assert soccer.wdl(p) == (sum(p[:7]), sum(p[14:]), sum(p[7:14]))
    h, d, a = soccer.wdl(p)
    assert h > a > d - 10 and 24 <= d <= 29


def test_probs_follow_the_expected_goals():
    strong = soccer.probs(2.6, 0.6)
    assert strong.index(max(strong)) + 1 == 7 and soccer.wdl(strong)[0] >= 78      # 4得点以上の勝ちがいちばん
    even = soccer.probs(1.0, 1.0)
    assert even[0] == even[7] and soccer.wdl(even)[0] == soccer.wdl(even)[2]        # ホームとアウェイが同じ
    away = soccer.probs(0.9, 1.9)
    assert soccer.wdl(away)[2] > 55


def test_confidence_by_the_gap_between_the_two_goal_expectations():
    """自信度は得点の見込みの差で決める（2026-12-13 から）：0.20 未満 A・0.40 未満 B・それ以上 C。どちらが上でも同じ。"""
    assert (soccer.GAP_A, soccer.GAP_B) == (20, 40)
    assert [soccer.confidence(*x) for x in ((1.4, 1.4), (1.5, 1.31), (1.31, 1.5), (1.5, 1.3), (1.3, 1.69), (1.7, 1.3), (2.4, 0.8))] \
        == ["A", "A", "A", "B", "B", "C", "C"]
    assert soccer.gap(1.5, 1.3) == 20 and soccer.gap(1.3, 1.5) == 20        # 小数の誤差で区切りがずれない


def test_old_confidence_by_the_sum_of_the_three_marks():
    """前の決め方（model 1 の予報の点検に使う）：◎〇▲の確率の合計が 33 以上 A・31 以上 B。"""
    p = [0] * 18
    p[0], p[1], p[2] = soccer.CONF_A - 20, 10, 10
    assert soccer.confidence_v1(p, {"◎": 1, "〇": 2, "▲": 3}) == "A"
    p[0] = soccer.CONF_B - 20
    assert soccer.confidence_v1(p, {"◎": 1, "〇": 2, "▲": 3}) == "B"
    p[0] = soccer.CONF_B - 21
    assert soccer.confidence_v1(p, {"◎": 1, "〇": 2, "▲": 3}) == "C"
