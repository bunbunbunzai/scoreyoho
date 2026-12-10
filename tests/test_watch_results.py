"""試合のあとの結果の取得（scripts/watch_results.py）：いつ取りに行くか、いつ待つか、いつやめるか。"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from common import JST

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import watch_results as w  # noqa: E402

D = "20261212"


def at(hm: str, day: str = D) -> datetime:
    return datetime.strptime(day + hm, "%Y%m%d%H:%M").replace(tzinfo=JST)


def game(gid: str, tip: str, sport: str = "basket", day: str = D) -> dict:
    g = {"gid": gid, "date": day, "tipoff": tip, "league": "B.ONE", "home": "A", "away": "B"}
    if sport == "soccer":
        g.update(sport="soccer", league="J1リーグ")
    return g


def games(*gs) -> dict:
    return {g["gid"]: g for g in gs}


# ---- 試合が終わる見込みの時刻 ----

def test_end_time_is_two_hours_after_tipoff_for_basketball_and_115_minutes_for_soccer():
    assert w.end_at(game("a", "19:05")) == at("21:05")
    assert w.end_at(game("s", "19:00", "soccer")) == at("20:55")
    assert w.end_at(game("x", "")) is None and w.end_at(game("y", "未定")) is None and w.end_at(game("z", "25:99")) is None


def test_pending_games_are_those_without_a_final_result():
    gs = games(game("a", "13:05"), game("b", "15:05"), game("c", "17:05"), game("d", "18:05"))
    res = {"a": {"status": "当せん"}, "b": {"status": "不成立"}, "c": {"status": "不明"}}     # 読めなかった結果は、まだ取りに行く
    assert [g["gid"] for g in w.pending(gs, res)] == ["c", "d"]
    assert w.pending(gs, dict(res, c={"status": "特払"}, d={"status": "当せん"})) == []


# ---- 取りに行く・待つ・やめる ----

def test_no_games_today_stops_at_once():
    act, secs, msg = w.decide(at("14:50"), {}, {}, at("20:20"))
    assert (act, secs) == ("stop", 0) and "対象の試合が無い" in msg


def test_all_results_in_stops():
    act, _, msg = w.decide(at("18:00"), games(game("a", "13:05")), {"a": {"status": "当せん"}}, at("20:20"))
    assert act == "stop" and "そろった" in msg


def test_a_game_that_has_ended_without_a_result_is_fetched():
    act, secs, _ = w.decide(at("15:06"), games(game("a", "13:05"), game("b", "16:05")), {}, at("20:20"))
    assert (act, secs) == ("fetch", 0)


def test_waits_until_the_next_game_ends_when_it_is_within_this_run():
    act, secs, msg = w.decide(at("14:50"), games(game("a", "13:35"), game("b", "16:05")), {}, at("20:20"))
    assert act == "sleep" and secs == (at("15:35") - at("14:50")).total_seconds() + 60 and "15:35" in msg


def test_stops_when_the_next_game_ends_after_this_run_and_leaves_it_to_a_later_run():
    act, _, msg = w.decide(at("14:50"), games(game("a", "19:05")), {}, at("20:20"))     # 平日：試合は夜だけ
    assert act == "stop" and "21:05" in msg


def test_gives_up_on_a_result_four_hours_after_the_game_should_have_ended():
    gs = games(game("a", "13:05"))                                                       # 15:05 に終わる見込み
    assert w.decide(at("19:05"), gs, {}, at("23:20"))[0] == "fetch"
    act, _, msg = w.decide(at("19:06"), gs, {}, at("23:20"))
    assert act == "stop" and "夜と朝の取得" in msg
    act, secs, _ = w.decide(at("19:06"), games(game("a", "13:05"), game("b", "19:05")), {}, at("23:20"))   # あとの試合は待つ
    assert act == "sleep" and secs == (at("21:05") - at("19:06")).total_seconds() + 60


# ---- 回し方（時計・取得・保存は偽物） ----

class Clock:
    def __init__(self, start: datetime):
        self.t = start
        self.slept = []

    def now(self) -> datetime:
        return self.t

    def sleep(self, secs: float) -> None:
        self.slept.append(secs)
        self.t += timedelta(seconds=secs)


def run_loop(start, gs, publish_at, fail_at=(), budget_min=330):
    """publish_at：試合ごとに、くじ結果が公式に出る時刻。fail_at：取得が失敗する時刻（その回は何も取れない）。"""
    clock = Clock(start)
    res, log = {}, []

    def load(date):
        assert date == D
        return gs, dict(res)

    def fetch(date):
        log.append(("fetch", clock.now().strftime("%H:%M")))
        if clock.now().strftime("%H:%M") in fail_at:
            return False
        for gid, t in publish_at.items():
            if clock.now() >= t:
                res[gid] = {"status": "当せん"}
        return True

    def save(date):
        log.append(("save", clock.now().strftime("%H:%M"), sorted(res)))
        return True

    rc = w.loop(D, clock=clock.now, sleep=clock.sleep, load=load, fetch=fetch, save=save, budget_min=budget_min, poll=600)
    return rc, log, clock


def test_weekend_afternoon_fetches_every_ten_minutes_after_each_game_ends_until_all_results_are_in():
    gs = games(game("a", "13:05"), game("s", "14:00", "soccer"), game("b", "16:05"))
    rc, log, clock = run_loop(at("14:50"), gs, {"a": at("15:30"), "s": at("16:20"), "b": at("18:40")})
    fetches = [x[1] for x in log if x[0] == "fetch"]
    # a は 15:05、s は 15:55、b は 18:05 に終わる見込み。終わったら10分おきに取りに行き、結果が出たら次の試合まで待つ
    assert fetches == ["15:06", "15:16", "15:26", "15:36", "15:56", "16:06", "16:16", "16:26", "18:06", "18:16", "18:26", "18:36", "18:46"]
    assert rc == 0 and clock.now() == at("18:46")


def test_loop_waits_then_polls_then_stops_when_everything_is_in():
    gs = games(game("a", "13:35"), game("s", "14:00", "soccer"))          # 15:35・15:55 に終わる見込み
    rc, log, clock = run_loop(at("14:50"), gs, {"a": at("16:00"), "s": at("16:20")})
    fetches = [x[1] for x in log if x[0] == "fetch"]
    assert fetches == ["15:36", "15:46", "15:56", "16:06", "16:16", "16:26"]
    assert [x[2] for x in log if x[0] == "save"][-1] == ["a", "s"]
    assert rc == 0 and clock.now() == at("16:26")                              # 最後の取得のあとは待たずに終わる


def test_loop_returns_failure_when_a_fetch_failed_but_keeps_going():
    gs = games(game("a", "13:35"))
    rc, log, _ = run_loop(at("15:40"), gs, {"a": at("15:50")}, fail_at=("15:50",))
    assert [x[1] for x in log if x[0] == "fetch"] == ["15:40", "15:50", "16:00"] and rc == 1


def test_loop_stops_at_the_end_of_its_time():
    gs = games(game("a", "13:35"))
    rc, log, clock = run_loop(at("15:40"), gs, {}, budget_min=30)           # 結果が出ないまま、受け持ちの30分が終わる
    assert [x[1] for x in log if x[0] == "fetch"] == ["15:40", "15:50", "16:00"] and clock.now() <= at("16:10") and rc == 0


def test_weekday_evening_run_sleeps_until_the_games_end():
    gs = games(game("a", "19:05"), game("b", "19:35"))
    rc, log, clock = run_loop(at("17:50"), gs, {"a": at("21:20"), "b": at("21:50")})
    fetches = [x[1] for x in log if x[0] == "fetch"]
    assert fetches[0] == "21:06" and fetches[-1] == "21:56" and rc == 0
    assert clock.slept[0] == (at("21:05") - at("17:50")).total_seconds() + 60


# ---- 起動のしかた ----

def test_date_defaults_to_today_in_japan():
    assert w.target_date("", at("14:50", "20261213")) == "20261213"
    assert w.target_date("20261212", at("14:50", "20261213")) == "20261212"
    with pytest.raises(SystemExit):
        w.target_date("2026-12-12", at("14:50"))
