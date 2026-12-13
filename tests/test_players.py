"""players.py（出場記録から選手を選ぶ純粋な関数）のテスト。"""
import players


def p(name, st=True, sec=1200, pos=""):
    return {"name": name, "st": st, "sec": sec, "pos": pos}


def game(key, date, plist):
    return {"key": key, "date": date, "players": plist}


def test_short_name():
    assert players.short_name("比江島 慎") == "比江島"
    assert players.short_name("ジョシュ・ホーキンソン") == "ホーキンソン"
    assert players.short_name("レオ セアラ") == "レオ セアラ"
    assert players.short_name("　河村　勇輝 ") == "河村"


def test_lineup_basket_orders_by_starts_then_seconds():
    # C〜E は先発5回。A は先発4回で短い。B は先発3回だが出場時間が長い。F〜H は控え。
    games = []
    for i in range(5):
        ps = [p("C 三", True, 1200), p("D 四", True, 1190), p("E 五", True, 1180),
              p("A 一", i < 4, 600), p("B 二", i < 3, 2400),
              p("F 六", False, 900), p("G 七", False, 800), p("H 八", False, 700)]
        games.append(game(f"k{i}", f"2026120{5 - i}", ps))
    out = players.lineup(games, "basket")
    assert [x["n"] for x in out] == ["C 三", "D 四", "E 五", "A 一", "B 二"]
    assert out[0]["s"] == "C"
    assert out[0]["pos"] == ""


def test_lineup_needs_three_games():
    g = [game("a", "20261205", [p(f"X{i} Y") for i in range(5)]),
         game("b", "20261204", [p(f"X{i} Y") for i in range(5)])]
    assert players.lineup(g, "basket") == []
    g.append(game("c", "20261203", [p(f"X{i} Y") for i in range(5)]))
    assert len(players.lineup(g, "basket")) == 5


def _soccer_players():
    ps = [p("守 一", pos="GK", sec=5400)]
    for i, pos in enumerate(["FW", "MF", "DF", "FW", "MF", "DF", "DF", "MF", "FW", "DF"]):
        ps.append(p(f"選手{i}", pos=pos, sec=5400))
    return ps


def test_lineup_soccer_gk_first_then_df_mf_fw():
    games = [game(f"k{i}", f"2026120{i + 1}", _soccer_players()) for i in range(5)]
    out = players.lineup(games, "soccer")
    assert len(out) == 11
    assert out[0]["pos"] == "GK"
    order = {"DF": 0, "MF": 1, "FW": 2}
    rest = [order[x["pos"]] for x in out[1:]]
    assert rest == sorted(rest)
    assert [x["pos"] for x in out[1:]].count("DF") == 4


def test_lineup_soccer_without_gk_is_empty():
    ps = [x for x in _soccer_players() if x["pos"] != "GK"]
    ps.append(p("余り 一", pos="DF"))
    games = [game(f"k{i}", f"2026120{i + 1}", ps) for i in range(5)]
    assert players.lineup(games, "soccer") == []


def test_lineup_soccer_short_field_is_empty():
    ps = _soccer_players()[:10]
    games = [game(f"k{i}", f"2026120{i + 1}", ps) for i in range(5)]
    assert players.lineup(games, "soccer") == []


def test_same_short_name_shows_full_names():
    ps = [p("田中 大貴"), p("田中 力"), p("比江島 慎"), p("河村 勇輝"), p("ジョシュ・ホーキンソン")]
    games = [game(f"k{i}", f"2026120{i + 1}", ps) for i in range(3)]
    out = {x["n"]: x["s"] for x in players.lineup(games, "basket")}
    assert out["田中 大貴"] == "田中大貴"
    assert out["田中 力"] == "田中力"
    assert out["比江島 慎"] == "比江島"
    assert out["ジョシュ・ホーキンソン"] == "ホーキンソン"


def test_add_game_keeps_five_newest_and_ignores_seen_key():
    store = {}
    for i in range(1, 7):
        players.add_game(store, f"k{i}", f"2026120{i}", {"三遠": [p("A 一")]})
    keys = [g["key"] for g in store["teams"]["三遠"]]
    assert keys == ["k6", "k5", "k4", "k3", "k2"]
    players.add_game(store, "k6", "20261207", {"三遠": [p("B 二")]})
    assert [g["key"] for g in store["teams"]["三遠"]] == keys
    assert "k6" in store["seen"]
    # 古い日付の試合を後から足しても、新しい5試合が残る。
    players.add_game(store, "k0", "20261101", {"三遠": [p("A 一")]})
    assert [g["key"] for g in store["teams"]["三遠"]] == keys


def test_for_game_none_when_one_side_short():
    store = {}
    for i in range(1, 4):
        players.add_game(store, f"k{i}", f"2026120{i}",
                         {"三遠": [p(f"三{j} 名") for j in range(5)], "A東京": [p("短 い")]})
    assert players.for_game(store, "三遠", "A東京", "basket") is None
    assert players.for_game(store, "三遠", "未知", "basket") is None
    for i in range(1, 4):
        players.add_game(store, f"m{i}", f"2026120{i}", {"A東京": [p(f"東{j} 名") for j in range(5)]})
    r = players.for_game(store, "三遠", "A東京", "basket")
    assert len(r["home"]) == 5 and len(r["away"]) == 5
