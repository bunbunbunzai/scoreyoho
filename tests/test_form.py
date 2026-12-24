import json
from pathlib import Path

import form

FIX = Path(__file__).resolve().parent / "fixtures"

G = [{"date": "20261101", "home": "A", "away": "B", "home_score": 80, "away_score": 70, "state": "FINAL"},
     {"date": "20261102", "home": "B", "away": "A", "home_score": 75, "away_score": 77, "state": "FINAL"},
     {"date": "20261105", "home": "A", "away": "C", "home_score": 60, "away_score": 66, "state": "FINAL"},
     {"date": "20261106", "home": "C", "away": "A", "home_score": None, "away_score": None, "state": "中止"}]


def test_team_form():
    f = form.team_form(G, "A", "20261106")
    assert (f["n"], f["w"], f["l"], f["home_w"], f["home_l"], f["away_w"], f["away_l"]) == (3, 2, 1, 1, 1, 1, 0)
    assert (f["pf"], f["pa"], f["margin"], f["margin5"], f["rest_days"], f["b2b"]) == (72.3, 70.3, 2.0, None, 0, True)
    assert f["last10"][0] == {"date": "20261105", "opp": "C", "home": True, "pf": 60, "pa": 66, "margin": -6}


def test_team_form_without_games():
    f = form.team_form(G, "Z", "20261106")
    assert (f["n"], f["margin"], f["rest_days"], f["b2b"], f["last10"]) == (0, None, None, False, [])


def test_baseline_defaults_when_few_games():
    assert form.league_baseline(G, "20261106") == {"n": 3, "hca": 2.0, "sigma": 12.0}


def test_baseline_from_games():
    many = [{"date": "20261001", "home": "A", "away": "B", "home_score": 80 + (i % 2) * 10, "away_score": 76, "state": "FINAL"} for i in range(30)]
    assert form.league_baseline(many, "20261106") == {"n": 30, "hca": 9.0, "sigma": 5.0}


def test_mu0():
    assert form.mu0({"n": 5, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 6.4
    assert form.mu0({"n": 2, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 2.4


def test_h2h():
    assert [x["date"] for x in form.h2h(G, "A", "B", "20261106")] == ["20261102", "20261101"]


def test_sigma_guide_defaults_when_few_games():
    """目安を出せるだけの試合（両チームとも3試合以上たってからの30試合）が無いときは 15.0。"""
    assert form.sigma_guide(G, "20261106") == 15.0


def test_sigma_guide_from_season():
    """sigma の目安は、それまでの試合で「データからの目安」が実際の点差から外れた大きさ。生の点差のばらつきより狭い。"""
    bg = list(json.loads((FIX / "bleague_premier_20261204.json").read_text(encoding="utf-8")).values())   # 2026年12月4日までの B.PREMIER
    assert form.sigma_guide(bg, "20261204") == 14.6 and len(form.guide_errors(bg, "20261204")) == 193
    assert form.league_baseline(bg, "20261204")["sigma"] == 16.9


def test_rows_without_a_date_are_ignored():
    """日付の読めなかった結果（2026-12-04 の夜、その日の試合が日付なしで入った）は、どこにも数えない。"""
    bad = G + [{"date": "", "home": "A", "away": "B", "home_score": 50, "away_score": 90, "state": "FINAL"},
               {"date": "2026", "home": "B", "away": "A", "home_score": 50, "away_score": 90, "state": "FINAL"}]
    assert form.team_games(bad, "A", "20261110") == form.team_games(G, "A", "20261110")
    assert form.last_final_date(bad, "20261110") == "20261105"
    assert form.team_form(bad, "A", "20261110") == form.team_form(G, "A", "20261110")


def test_expected_total_and_league_total():
    """試合シミュレーションの合計点の目安：両チームの平均得点・失点から。試合が少ないときはリーグの平均（30試合未満は決めた値）。"""
    hf = {"n": 5, "pf": 82.0, "pa": 78.0}
    af = {"n": 4, "pf": 76.0, "pa": 80.0}
    assert form.expected_total(hf, af, 165.0) == 158.0          # (82+80)/2 + (76+78)/2 = 81 + 77
    assert form.expected_total({**hf, "n": 2}, af, 163.4) == 163.4
    assert form.league_total(G, "20261110") == form.DEFAULT_TOTAL   # 30試合未満
    many = [{"date": "202611%02d" % (1 + i % 9), "home": "A", "away": "B", "home_score": 80, "away_score": 85 + i % 2,
             "state": "FINAL"} for i in range(40)]
    assert form.league_total(many, "20261120") == 165.5


def _pair_season() -> list[dict]:
    """A と B が40回当たる。A のホームでは A が 90-76 で勝ち、B のホームでは B が 80-82 で負ける。"""
    out = []
    for i in range(40):
        h, a = ("A", "B") if i % 2 == 0 else ("B", "A")
        out.append({"date": f"202610{1 + i % 28:02d}", "home": h, "away": a, "home_score": 80 + (10 if h == "A" else 0),
                    "away_score": 76 + (0 if h == "A" else 6), "state": "FINAL"})
    return out


def test_ratings_give_strength_and_home_advantage():
    """強さの指標：A のホームは +14、B のホームは −2 なので、ホームの有利さは約 +6、A は B より約 7〜8 点強い（0 に少し寄せる）。"""
    r = form.ratings(_pair_season(), "20261101")
    assert round(r["hca"], 1) == 6.0 and round(r["teams"]["A"], 1) == 3.8 and round(r["teams"]["A"] + r["teams"]["B"], 6) == 0
    assert form.rating_guide(_pair_season(), "A", "B", "20261101") == 13.7
    assert form.rating_guide(_pair_season(), "B", "A", "20261101") == -1.7


def test_rating_guide_falls_back_to_the_league_average():
    """リーグの試合が少ない、またはどちらかのチームが3試合未満のときは、ホームの平均点差。"""
    assert form.ratings(G, "20261106") is None and form.rating_guide(G, "A", "B", "20261106") == 2.0
    assert form.rating_guide(_pair_season(), "A", "Z", "20261101") == 6.0


def test_ratings_weigh_recent_games_more():
    """新しい試合ほど重い：B が30点多く取る8試合が、新しいほうにあるときのほうが、古いほうにあるときより B の強さが高い。"""
    gs = _pair_season()
    late = [dict(g, home_score=g["home_score"] + (30 if g["home"] == "B" else 0), away_score=g["away_score"] + (30 if g["away"] == "B" else 0))
            if g["date"] >= "20261021" else g for g in gs]
    early = [dict(g, home_score=g["home_score"] + (30 if g["home"] == "B" else 0), away_score=g["away_score"] + (30 if g["away"] == "B" else 0))
             if "20261013" <= g["date"] <= "20261020" else g for g in gs]
    assert sum(g["date"] >= "20261021" for g in gs) == sum("20261013" <= g["date"] <= "20261020" for g in gs) == 8
    assert form.ratings(late, "20261101")["teams"]["B"] > form.ratings(early, "20261101")["teams"]["B"]


def test_guide_errors_use_only_earlier_games():
    """当てはめは、その試合の日より前の記録だけで出す：あとの日の結果を変えても、前の日の目安は変わらない。"""
    bg = list(json.loads((FIX / "bleague_premier_20261204.json").read_text(encoding="utf-8")).values())
    base = {(b["date"], b["home"]): mu for b, mu in form.guide_errors(bg, "20261204")}
    last = max(b["date"] for b in bg if b.get("state") == "FINAL")
    changed = [dict(b, home_score=b["home_score"] + 40) if b.get("state") == "FINAL" and b["date"] == last else b for b in bg]
    after = {(b["date"], b["home"]): mu for b, mu in form.guide_errors(changed, "20261204")}
    assert after == base


def test_team_form_counts_forfeit_in_record_only():
    # 不戦敗（公式は20-0で、状態が空）：勝敗には数えるが、平均の得失点・直近の試合・強さには入れない
    gs = G + [{"date": "20261104", "home": "A", "away": "B", "home_score": 20, "away_score": 0, "state": ""}]
    f = form.team_form(gs, "A", "20261106")
    assert (f["n"], f["w"], f["l"], f["home_w"], f["forfeit_w"], f["forfeit_l"]) == (3, 3, 1, 2, 1, 0)
    assert (f["pf"], f["pa"]) == (72.3, 70.3) and len(f["last10"]) == 3
    b = form.team_form(gs, "B", "20261106")
    assert (b["forfeit_w"], b["forfeit_l"]) == (0, 1) and b["away_l"] == form.team_form(G, "B", "20261106")["away_l"] + 1
    assert form.team_form(gs, "A", "20261104")["forfeit_w"] == 0                      # その日より前だけ
    assert form.ratings(gs, "20261106") == form.ratings(G, "20261106")
