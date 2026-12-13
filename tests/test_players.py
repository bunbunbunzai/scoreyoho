"""players.py（出場記録から選手を選ぶ純粋な関数）のテスト。"""
import players
import teams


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


# ---- 取得と解析（見本は tests/fixtures/raw。通信はしない） ----
import json
import re
from datetime import date

import common
from conftest import raw


def test_parse_bleague_box_から先発5人と控えを読む():
    r = players.parse_bleague_box(raw("bleague_box_data.json"))
    assert len(r["home"]) == 10 and len(r["away"]) == 10          # DNP（ホーム3人・アウェイ1人）は除く。ホーム13人・アウェイ11人
    assert sum(x["st"] for x in r["home"]) == 5 and sum(x["st"] for x in r["away"]) == 5
    br = next(x for x in r["home"] if x["name"] == "ジャレル・ブラントリー")
    assert br == {"name": "ジャレル・ブラントリー", "st": True, "sec": 29 * 60 + 18, "pos": ""}
    assert "松本 健児リオン" not in [x["name"] for x in r["home"]]


def test_parse_bleague_box_壊れた入力は空():
    empty = {"home": [], "away": []}
    for t in ("", "{", "[]", "{}", '{"HomeBoxscores": 1}', "null"):
        assert players.parse_bleague_box(t) == empty


def test_parse_bleague_box_重複と空の名前と60分超():
    def row(name, pt, st=None):
        return {"Category": 1, "PeriodCategory": 18, "PlayerNameJ": name, "StartingFlg": st, "PlayTime": pt}
    d = {"HomeBoxscores": [row("A 一", "65:10", 1), row("A 一", "01:00"), row("", "10:00"), row("B 二", "DNP"),
                           dict(row("C 三", "10:00"), PeriodCategory=1)],
         "AwayBoxscores": []}
    r = players.parse_bleague_box(json.dumps(d))
    assert r["home"] == [{"name": "A 一", "st": True, "sec": 3910, "pos": ""}] and r["away"] == []


def test_parse_jleague_list_終了した対象の試合だけ():
    r = players.parse_jleague_list(raw("jleague_list.html"))
    assert r and all(set(g) == {"key", "date", "home", "away", "url"} for g in r)
    assert len(r) == 10                                              # 終了14試合のうち、U-21の4試合は対象外
    g = next(x for x in r if x["url"].endswith("/match/j1/2026/121201/"))
    assert (g["date"], g["home"], g["away"]) == ("20261212", "清水", "神戸")
    assert g["url"] == "https://www.jleague.jp/match/j1/2026/121201/"
    assert not any("u-21" in x["url"] or "international" in x["url"] for x in r)
    assert all(x["date"] <= "20261213" for x in r)


def test_parse_jleague_list_空():
    assert players.parse_jleague_list("") == []


def test_parse_jleague_list_のチーム名はhistの表記に写る():
    """一覧の終了した試合のチーム名（全角を直したもの）が、hist.json にあるくじの表記と一致する。"""
    hist = json.loads((common.ROOT / "data" / "soccer" / "hist.json").read_text(encoding="utf-8"))
    names = {teams.norm(t) for v in hist.values() for t in (v["home"], v["away"])}
    for g in players.parse_jleague_list(raw("jleague_list.html")):
        assert teams.norm(g["home"]) in names and teams.norm(g["away"]) in names, g


def test_parse_jleague_match_先発11人ずつ():
    r = players.parse_jleague_match(raw("jleague_match.html"))
    for side in ("home", "away"):
        assert len(r[side]) == 11 and all(x["st"] and x["sec"] == 5400 for x in r[side])
        assert [x["pos"] for x in r[side]].count("GK") == 1
        assert {x["pos"] for x in r[side]} <= {"GK", "DF", "MF", "FW"}
    assert r["home"][0] == {"name": "梅田 透吾", "st": True, "sec": 5400, "pos": "GK"}


def test_parse_jleague_match_空():
    assert players.parse_jleague_match("") == {"home": [], "away": []}
    assert players.parse_jleague_match("<html><body>x</body></html>") == {"home": [], "away": []}


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


class Net:
    """URL ごとの本文を返す偽の接続。無い URL は404。"""
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, **kw):
        self.calls.append(url)
        if url in self.pages:
            return Resp(self.pages[url])
        return Resp("", 404)


S3 = "https://b-league.s3.amazonaws.com/web_json/v2_genius_contexts/"


def _bleague_data(tmp_data, games):
    d = tmp_data / "bleague" / str(__import__("bleague").season_of(common.now_jst().date()))
    d.mkdir(parents=True)
    (d / "premier.json").write_text(json.dumps(games, ensure_ascii=False), encoding="utf-8")
    (d / "one.json").write_text("{}", encoding="utf-8")


def _fin(key, d, h="三遠", a="A東京", state="FINAL"):
    return {"key": key, "league": "B.PREMIER", "date": d, "home": h, "away": a, "home_score": 80, "away_score": 70, "state": state}


def test_main_basket_ためる_0人の試合はためず1を返し古いデータを残す(tmp_data, monkeypatch, capsys):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    _bleague_data(tmp_data, {"1": _fin("1", "20261210"), "2": _fin("2", "20261211", "滋賀", "長崎"),
                             "3": _fin("3", "20261212", state="LIVE"), "4": _fin("4", "20261209")})
    common.save_json("players/basket.json", {"teams": {"三遠": [{"key": "old", "date": "20261101", "players": [p("古 い")]}]}, "seen": ["old"]})
    box = raw("bleague_box_data.json")
    net = Net({S3 + "1/latestid": "142", S3 + "1/142.json": box,
               S3 + "2/latestid": "7", S3 + "2/7.json": "{}",                 # 0人
               S3 + "4/latestid": "9", S3 + "4/9.json": box})
    monkeypatch.setattr(players, "make_session", lambda: net)
    assert players.main(["--sport", "basket", "--max", "12"]) == 1
    st = common.load_json("players/basket.json")
    assert sorted(st["seen"]) == ["1", "4", "old"]
    assert "2" not in st["seen"] and "3" not in st["seen"]
    assert [g["key"] for g in st["teams"]["三遠"]] == ["1", "4", "old"]       # 新しい順。古いデータは残る
    assert "滋賀" not in st["teams"]
    assert "::warning::" in capsys.readouterr().out
    assert S3 + "3/latestid" not in net.calls
    # 取得済みの試合は取り直さない
    net.calls.clear()
    players.main(["--sport", "basket"])
    assert S3 + "1/latestid" not in net.calls and S3 + "4/latestid" not in net.calls


def test_main_basket_max_で数を絞り_新しい順(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    _bleague_data(tmp_data, {str(i): _fin(str(i), f"202612{i:02d}") for i in range(1, 6)})
    box = raw("bleague_box_data.json")
    pages = {}
    for i in range(1, 6):
        pages[f"{S3}{i}/latestid"] = "1"
        pages[f"{S3}{i}/1.json"] = box
    net = Net(pages)
    monkeypatch.setattr(players, "make_session", lambda: net)
    assert players.main(["--sport", "basket", "--max", "2"]) == 0
    assert common.load_json("players/basket.json")["seen"] == ["5", "4"]
    assert len(net.calls) == 4


def test_main_basket_latestidが取れない試合は飛ばす_新しい12試合なら失敗(tmp_data, monkeypatch, capsys):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    games = {str(i): _fin(str(i), f"202612{i:02d}") for i in range(1, 15)}     # 14試合。1と2は新しい12試合の外
    _bleague_data(tmp_data, games)
    box = raw("bleague_box_data.json")
    pages = {}
    for i in range(3, 15):
        pages[f"{S3}{i}/latestid"] = "1"
        pages[f"{S3}{i}/1.json"] = box
    net = Net(pages)
    monkeypatch.setattr(players, "make_session", lambda: net)
    assert players.main(["--sport", "basket", "--max", "14"]) == 0          # 外の2試合の失敗では1にしない
    st = common.load_json("players/basket.json")
    assert "1" not in st["seen"] and "2" not in st["seen"] and len(st["seen"]) == 12
    assert capsys.readouterr().out.count("::warning::") == 2
    del pages[f"{S3}14/latestid"]
    (tmp_data / "players" / "basket.json").unlink()
    assert players.main(["--sport", "basket", "--max", "14"]) == 1          # 新しい12試合の中の失敗


JL = "https://www.jleague.jp/match/"


def test_main_soccer(tmp_data, monkeypatch, capsys):
    lst, match = raw("jleague_list.html"), raw("jleague_match.html")
    pages = {JL: lst}
    for g in players.parse_jleague_list(lst):
        pages[g["url"]] = match if g["key"].endswith("121201") else "<html></html>"
    net = Net(pages)
    monkeypatch.setattr(players, "make_session", lambda: net)
    common.save_json("players/soccer.json", {"teams": {"鹿島": [{"key": "old", "date": "20261001", "players": [p("古 い")]}]}, "seen": ["old"]})
    assert players.main(["--sport", "soccer", "--max", "12"]) == 1           # 本文が空の試合がある
    st = common.load_json("players/soccer.json")
    assert [g["key"] for g in st["teams"]["鹿島"]] == ["old"]
    assert len(st["teams"]["清水"][0]["players"]) == 11 and len(st["teams"]["神戸"][0]["players"]) == 11
    assert st["teams"]["清水"][0]["date"] == "20261212"
    assert len(st["seen"]) == 2 and "::warning::" in capsys.readouterr().out
    assert net.calls[0] == JL and len(net.calls) == 1 + 10


# ---- 一覧の形の見張りと、失敗の繰り返し ----
def _soccer_net(lst, monkeypatch):
    match = raw("jleague_match.html")
    net = Net({JL: lst, **{g["url"]: match for g in players.parse_jleague_list(raw("jleague_list.html"))}})
    monkeypatch.setattr(players, "make_session", lambda: net)
    return net


def test_main_soccer_一覧に試合が無い_見出しはある_は合間として0(tmp_data, monkeypatch, capsys):
    _soccer_net('<html><body><h1 class="p-basic-page-header__title">日程・結果</h1></body></html>', monkeypatch)
    assert players.main(["--sport", "soccer"]) == 0
    assert common.load_json("players/soccer.json")["teams"] == {}
    assert "::warning::" not in capsys.readouterr().out


def test_main_soccer_見出しが無ければ形が変わったとして1(tmp_data, monkeypatch, capsys):
    _soccer_net(raw("jleague_list.html").replace("p-basic-page-header__title", "x"), monkeypatch)
    assert players.main(["--sport", "soccer"]) == 1
    assert "::warning::" in capsys.readouterr().out
    assert common.load_json("players/soccer.json") is None
    _soccer_net("", monkeypatch)
    assert players.main(["--sport", "soccer"]) == 1


def test_main_soccer_知らない区分の終了した試合は警告して1_対象外の区分は黙る(tmp_data, monkeypatch, capsys):
    lst = raw("jleague_list.html")
    _soccer_net(lst, monkeypatch)
    players.main(["--sport", "soccer"])
    out = capsys.readouterr().out
    assert "u-21" not in out and "知らない大会" not in out                    # 見本には終了した u-21 の試合がある
    (tmp_data / "players" / "soccer.json").unlink()
    odd = lst.replace("/match/j1/2026/121201/", "/match/weird/2026/121201/")
    _soccer_net(odd, monkeypatch)
    assert players.main(["--sport", "soccer"]) == 1
    out = capsys.readouterr().out
    assert "::warning::" in out and "weird" in out
    assert len(common.load_json("players/soccer.json")["seen"]) >= 1          # 知っている試合は進める


def test_scan_jleague_list_の形():
    r = players.scan_jleague_list(raw("jleague_list.html"))
    assert r["shape_ok"] and r["unknown"] == [] and len(r["games"]) == 10
    assert players.scan_jleague_list("") == {"shape_ok": False, "games": [], "unknown": []}


def _basket_many(tmp_data, n, bad):
    _bleague_data(tmp_data, {str(i): _fin(str(i), f"202612{i:02d}") for i in range(1, n + 1)})
    box = raw("bleague_box_data.json")
    pages = {}
    for i in range(1, n + 1):
        if str(i) not in bad:
            pages[f"{S3}{i}/latestid"] = "1"
            pages[f"{S3}{i}/1.json"] = box
    return pages


def test_main_basket_失敗が続く新しい試合が古い試合を止めない_試行は2Nまで(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    bad = {str(i) for i in range(20, 32)}                                     # 新しい12試合が取れない。古い19試合は取れる
    net = Net(_basket_many(tmp_data, 31, bad))
    monkeypatch.setattr(players, "make_session", lambda: net)
    assert players.main(["--sport", "basket", "--max", "6"]) == 1             # 新しい12試合の失敗
    st = common.load_json("players/basket.json")
    attempts = [u for u in net.calls if u.endswith("/latestid")]
    assert len(attempts) <= 12                                                # 2N
    assert len(st["seen"]) == 0                                               # 12回の試行は全部失敗（新しい順に12試合）
    assert set(st["fail"].values()) == {1} and len(st["fail"]) == 12


def test_main_basket_古い試合まで届いて成功を満たす(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    bad = {"31", "30", "29"}
    net = Net(_basket_many(tmp_data, 31, bad))
    monkeypatch.setattr(players, "make_session", lambda: net)
    players.main(["--sport", "basket", "--max", "4"])
    st = common.load_json("players/basket.json")
    assert st["seen"] == ["28", "27", "26", "25"]                             # 失敗3試合を飛ばして4成功
    assert len([u for u in net.calls if u.endswith("/latestid")]) == 7


def test_main_basket_3回失敗した試合は飛ばし_成功で数が消える(tmp_data, monkeypatch, capsys):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    pages = _basket_many(tmp_data, 3, {"3"})
    net = Net(pages)
    monkeypatch.setattr(players, "make_session", lambda: net)
    for n in (1, 2, 3):
        players.main(["--sport", "basket", "--max", "1"])
        assert common.load_json("players/basket.json")["fail"]["3"] == n
    net.calls.clear()
    capsys.readouterr()
    players.main(["--sport", "basket", "--max", "5"])
    out = capsys.readouterr().out
    assert S3 + "3/latestid" not in net.calls                                  # 3回失敗した試合は取りに行かない
    assert out.count("取れなかったので飛ばしている") == 1 and "1 試合" in out
    st = common.load_json("players/basket.json")
    assert st["fail"] == {"3": 3}
    # 成功したら数が消える：数を2に戻し、取れる状態にして確かめる
    st["fail"]["3"] = 2
    common.save_json("players/basket.json", st)
    pages[f"{S3}3/latestid"] = "1"
    pages[f"{S3}3/1.json"] = raw("bleague_box_data.json")
    players.main(["--sport", "basket", "--max", "5"])
    st = common.load_json("players/basket.json")
    assert "3" in st["seen"] and "fail" not in st


def test_main_basket_latestidが404なら1試合1回だけ取る(tmp_data, monkeypatch):
    monkeypatch.setenv("NOW_JST", "2026-12-13T12:00")
    _bleague_data(tmp_data, {"1": _fin("1", "20261210")})

    class Sess:
        def __init__(self):
            self.calls = []

        def get(self, url, **kw):
            self.calls.append((url, kw.get("attempts")))
            raise __import__("requests").HTTPError("404")

    s = Sess()
    monkeypatch.setattr(players, "make_session", lambda: s)
    players.main(["--sport", "basket"])
    assert s.calls == [(S3 + "1/latestid", 1)]


def test_PoliteSession_attempts_1はやり直さない(monkeypatch):
    import requests
    sess = common.PoliteSession(0.0)
    n = []

    def req(method, url, **kw):
        n.append(kw)
        raise requests.ConnectionError("x")

    monkeypatch.setattr(sess.s, "request", req)
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    with __import__("pytest").raises(requests.ConnectionError):
        sess.get("http://x/", attempts=1)
    assert len(n) == 1 and "attempts" not in n[0]
    n.clear()
    with __import__("pytest").raises(requests.ConnectionError):
        sess.get("http://x/")
    assert len(n) == 3


def test_既存の保存にfailが無くても_あっても動く():
    store = {"teams": {}, "seen": [], "fail": {"x": 2}}
    players.add_game(store, "k", "20261201", {"三遠": [p("A 一")]})
    assert players.for_game(store, "三遠", "A東京", "basket") is None
