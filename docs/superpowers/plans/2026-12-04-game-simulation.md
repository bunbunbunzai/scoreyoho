# 「この試合を1万回くり返したら」 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 試合ページの予報の図の下に、予報の確率を「1万回くり返したら何回」に言いかえた欄（100個の点と回数）を足す。

**Architecture:** 回数は sitekit の小さな関数が、予報ファイルの probs（16通りの整数の%）と選択肢の表から出す。延長戦だけは forecast の正規分布（mu・sigma）から出す。build.py が欄の HTML を作って試合ページに入れ、style.css に点の並びを足す。乱数と JavaScript は使わない。

**Tech Stack:** Python 3.12（標準ライブラリ）、静的 HTML・CSS、pytest。

**Spec:** docs/superpowers/specs/2026-12-04-game-simulation-design.md

## Global Constraints

- 材料は予報ファイル（probs・mu・sigma）と選択肢の表だけ。新しいデータや乱数は使わない。JavaScript を使わない。
- 勝ち・接戦・10点差以上の回数は、16通りの確率（整数の%）×100。延長戦は「規定の時間で同点になる確率」×1万を10回単位に丸め、「約」を付ける。
- 文は、だ・である調。断定や射幸心をあおる言葉（「絶対」「必ず」「確実」「儲か」「鉄板」）を使わない。公式のオッズは出さない。
- 色はホームの勝ち＝--sky（青）、アウェイの勝ち＝--sun（橙）。スマホ幅 390px で崩れない。点の図には role="img" と、回数を書いた aria-label。

## Review Focus

- 片方の確率が0%に近い試合（大差の予想）→ 点は100個のまま、その側は0個。回数の合計は1万（Task 1 `test_sim_counts_extreme`、Task 2 `test_sim_section_dots`）
- 延長戦の確率がほぼ0の試合（丸めると0回）→「（うち延長戦 約0回）」と書かず、その部分を出さない（Task 2 `test_sim_section_without_overtime`）
- チーム名に記号がある → エスケープして出す（Task 2 `test_sim_section_dots` で `<` を含む名前を使う）

---

### Task 1: 1万回あたりの回数

**Files:** Modify `scraper/forecast.py`、`site/sitekit.py`。Test `tests/test_site.py`

**Interfaces:**
- Produces：`forecast.tie_prob(mu: float, sigma: float) -> float`（規定の時間で同点になる確率。Φ((0.5−mu)/σ) − Φ((−0.5−mu)/σ)）
- Produces：`sitekit.sim_counts(pred: dict, options: list[dict]) -> dict`：`{"home", "away", "close", "big", "ot"}`（どれも1万回あたりの回数の int）。home・away は各側の8通りの合計×100、close は lo が1の2つの合計×100、big は lo が10以上の合計×100、ot は tie_prob×10000 を10の位に丸めた int

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_sim_counts():                                     # fixtures の 0441-51（神戸 vs A千葉、mu −8・sigma 11）
    pred = json.loads((FIX / "predictions/20261205/0441-51.json").read_text(encoding="utf-8"))
    opts = json.loads((FIX / "data/winner/basket_options.json").read_text(encoding="utf-8"))
    assert sitekit.sim_counts(pred, opts) == {"home": 2300, "away": 7700, "close": 2000, "big": 5000, "ot": 280}

def test_sim_counts_extreme():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    c = sitekit.sim_counts(pred, OPTS)
    assert (c["home"], c["away"], c["home"] + c["away"], c["ot"]) == (0, 10000, 10000, 0)

def test_tie_prob():
    import forecast
    assert round(forecast.tie_prob(0.0, 12.0), 4) == 0.0332
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python3 -m pytest tests/test_site.py -q -k "sim_counts or tie_prob"` / Expected: FAIL（関数が無い）
- [ ] **Step 3: `forecast.tie_prob` と `sitekit.sim_counts` を書く**（sitekit は forecast を import する）
- [ ] **Step 4: 通ることを確かめる** — Run: 同じ / Expected: PASS
- [ ] **Step 5: Commit** — `git commit -m "1万回あたりの回数の計算"`

### Task 2: 試合ページの欄

**Files:** Modify `site/build.py`（build_game の「スコア予報」の section の直後）、`site/assets/style.css`。Test `tests/test_site.py`

**Interfaces:**
- Consumes：Task 1 の `sitekit.sim_counts`
- Produces：`build.sim_section(g: dict, pred: dict, options: list[dict]) -> str`（`<section class="sec sim">` で始まる HTML）

欄の文（決め打ち）：見出し「この試合を1万回くり返したら」、その下に「予報の確率どおりに1万回くり返したとすると、平均してこうなる。」。点の下に「{home}の勝ち {回数:,}回（{%}%）　{away}の勝ち {回数:,}回（{%}%）」と「3点差以内の接戦 {回数:,}回（うち延長戦 約{回数:,}回）　10点差以上 {回数:,}回」（延長戦が0回なら括弧の部分を出さない）。点は `<i class="h">`（ホームの勝ち）を先に、`<i class="a">` を後に、合わせて100個。aria-label は「100試合のうち{home}の勝ちが{n}試合、{away}の勝ちが{m}試合」。

- [ ] **Step 1: 失敗するテストを書く**

```python
def _sim(html: str) -> str:
    return re.search(r'<section class="sec sim">.*?</section>', html, re.S).group(0)

def test_game_page_has_simulation(site):
    s = _sim((site / "game/0441-51/index.html").read_text())
    assert "この試合を1万回くり返したら" in s and "神戸の勝ち 2,300回（23%）　A千葉の勝ち 7,700回（77%）" in s
    assert "3点差以内の接戦 2,000回（うち延長戦 約280回）　10点差以上 5,000回" in s

def test_sim_section_dots():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    s = build.sim_section(dict(GAME, home="A<B"), pred, OPTS)
    assert s.count('<i class="h">') == 0 and s.count('<i class="a">') == 100 and "A&lt;B" in s and "A<B" not in s

def test_sim_section_without_overtime():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30], "mu": -40.0, "sigma": 8.0}
    assert "延長戦" not in build.sim_section(GAME, pred, OPTS)
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python3 -m pytest tests/test_site.py -q -k "simulation or sim_section"` / Expected: FAIL
- [ ] **Step 3: `build.sim_section` を書き、build_game に入れ、style.css に `.sim` の点の並び（10列の grid）を足す**
- [ ] **Step 4: 通ることを確かめる** — Run: `python3 -m pytest -q` と `python3 tests/site_smoke.py <見本のサイト>` / Expected: 全部 PASS、点検 OK。スマホ幅 390px の画面写真で見た目を確かめる
- [ ] **Step 5: Commit** — `git commit -m "試合ページに「この試合を1万回くり返したら」"`
