# 一覧の勝つ確率・題名の「予想」・直近の試合 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** トップと日付ページの一覧に勝つ確率を出し、題名と説明文に「予想」を入れ、試合ページに両チームの直近5試合と今季の対戦を足す。

**Architecture:** どれも site/build.py の静的ページ生成に足すだけ。勝つ確率は予報ファイルの16通りの確率から sitekit で計算し（試合ページの「1万回」と同じ数字）、直近の試合は取得済みの data/bleague を scraper/form.py の `team_games` で読む。新しいデータ取得や AI の呼び出しは無い。

**Tech Stack:** Python 3.12、pytest、素の HTML/CSS（site/assets/style.css）。

**Spec:** `docs/superpowers/specs/2026-12-04-winprob-titles-recent-design.md`

## Global Constraints

- 読者向けの文は だ・である。設計メモに書いた文言はそのまま使う。
- 「予想」を使うのは `<title>`・説明文（meta description）・feed の題名だけ。見出しと本文の言葉は「予報」のまま（設計書8.7）。
- 勝つ確率は試合ページの「この試合を1万回くり返したら」と同じ数字：そのチームが勝つ点差8通りの確率の合計（2チームで100%）。
- 色は、ホームが空色（var(--sky)）、アウェイが橙（var(--sun)）。
- ヘッダーに商品名（WINNER・toto・BIG・DUNK・スポーツくじ）を出さない。投票率・オッズは出さない。
- 直近の試合は、この試合の日より前に終わった試合だけ。延長戦かどうかは出さない（データに無い）。
- 読者に見える文字はすべて esc() を通す。

## Review Focus

1. WINNER の略称とBリーグの記録の略称が合わないチーム → 試合をしているのに「今季の試合はまだ無い。」と出る。本物のデータで作ったサイトで、12/4 以降の試合ページにこの文が出ないことを確かめる（Task 3 Step 6）。
2. チーム名に `<` などが入る → 勝つ確率の欄と直近の試合の欄でエスケープされる（Task 1・Task 3 のテスト）。
3. 予報の無い試合 → 一覧は名前だけで、%も凡例も出さない（Task 1 のテスト）。
4. 前の対戦が相手のホームだった → 今季の対戦の行は、そのときのホームのチームを先に書く（Task 3 のテスト）。
5. 同じ日に終わった試合（この試合そのものの記録を含む）→ 直近5試合にも今季の対戦にも入れない（Task 3 のテスト）。

---

### Task 1: 一覧に勝つ確率

**Files:**
- Modify: `site/sitekit.py`（`win_pct` を足す）
- Modify: `site/build.py`（`match_html` を足し、`_next_row`・`game_cells`・`top_next`・`build_day` で使う）
- Modify: `site/assets/style.css`（`.wp`）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces：`sitekit.win_pct(pred: dict, options: list[dict]) -> tuple[int, int]`（ホームの%, アウェイの%。options の side が "home"／"away" の番号の確率の合計）
- Produces：`build.match_html(g: dict, pred: dict | None, options: list[dict]) -> str` →
  予報あり：`<span class="t-home">横浜BC</span><b class="wp h">59%</b><span class="vs">vs</span><b class="wp a">41%</b><span class="t-away">島根</span>`、予報なし：`<b class="wp …">` の無い同じ形

- [ ] **Step 1: 失敗するテストを書く**（tests/test_site.py の末尾）

```python
# ---- 一覧の勝つ確率・題名の「予想」・直近の試合（2026-12-04 の計画） ----

def test_win_pct():
    opts = json.loads((FIX / "data/winner/basket_options.json").read_text(encoding="utf-8"))
    p51 = json.loads((FIX / "predictions/20261204/0440-51.json").read_text(encoding="utf-8"))
    p41 = json.loads((FIX / "predictions/20261205/0441-51.json").read_text(encoding="utf-8"))
    assert sitekit.win_pct(p51, opts) == (59, 41) and sitekit.win_pct(p41, opts) == (23, 77)


def test_match_html_escapes_and_skips_without_forecast():
    pred = {"probs": [0] * 8 + [1, 2, 3, 10, 14, 20, 20, 30]}
    h = build.match_html(dict(GAME, home="A<B"), pred, OPTS)
    assert '<b class="wp h">0%</b>' in h and '<b class="wp a">100%</b>' in h and "A&lt;B" in h and "A<B" not in h
    assert "wp" not in build.match_html(GAME, None, OPTS)


def test_top_and_day_show_win_pct(site):
    top = (site / "index.html").read_text()
    assert ('<span class="t-home">神戸</span><b class="wp h">23%</b><span class="vs">vs</span>'
            '<b class="wp a">77%</b><span class="t-away">A千葉</span>') in top
    day = (site / "day/20261204/index.html").read_text()
    assert '<b class="wp h">59%</b>' in day and '<b class="wp a">41%</b>' in day
    assert day.count('class="wp h"') == 2                 # 0440-53 は予報なし（名前だけ）
    assert "チーム名の横の%は、予報での勝つ確率。" in top and "チーム名の横の%は、予報での勝つ確率。" in day


def test_top_without_forecast_has_no_win_pct():
    data = {"games": {"20261204": {"0440-51": GAME}}, "preds": {}, "ledger": {}, "options": OPTS,
            "now": datetime(2026, 12, 3, 19, 0, tzinfo=JST)}
    t = build.top_next(data)
    assert "wp" not in t and "勝つ確率" not in t
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_site.py -q -k "win_pct or match_html"` / Expected: FAIL（`win_pct`・`match_html` が無い）

- [ ] **Step 3: 作る**
  - `sitekit.win_pct`：`sim_counts` と同じく options の side で probs を足す。
  - `build.match_html`：上の Interfaces の形。名前は esc()。
  - `_next_row`：いまの `match` を `match_html(g, pred, data["options"])` に置き換える（予報ありはリンクの中）。
  - `game_cells`：対戦の欄を `match_html(...)` に（予報ありはリンクの中）。
  - 凡例「チーム名の横の%は、予報での勝つ確率。」：`top_next` は表示する試合に予報が1つでもあるとき、`nx-list` の前に `<p class="nx-note">` で。`build_day` は `has_pred` のとき lead の文の後ろに足す。
  - style.css：`.wp`（太字・数字は等幅・前後に小さな間）、`.wp.h` は var(--sky)、`.wp.a` は var(--sun)。

- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest -q` / Expected: 全部 PASS

- [ ] **Step 5: Commit** — `git add site tests && /home/claude/gc "一覧に勝つ確率（トップと日付ページ）"`

### Task 2: 題名と説明文に「予想」

**Files:**
- Modify: `site/sitekit.py`（`fmt_md_plain`）
- Modify: `site/build.py`（`game_title` を足し、`build_game`・`build_feed`・`build_day`・`build_top` の題名と説明文）
- Test: `tests/test_site.py`

**Interfaces:**
- Consumes：`sitekit.win_pct`（Task 1）
- Produces：`sitekit.fmt_md_plain(d: str) -> str`（"20261204" → "12月4日"。曜日なし）
- Produces：`build.game_title(g: dict) -> str` → "横浜BC vs 島根の予想（12月4日・B.PREMIER）点差の確率"（ページの題名はこれ＋「｜スコア予報」、feed の題名はこれだけ）

- [ ] **Step 1: 失敗するテストを書く**（`test_game_page_shows_forecast_and_result` の題名の行は、題名を変えるので消す）

```python
def test_titles_use_yosou(site):
    game = (site / "game/0440-51/index.html").read_text()
    assert "<title>横浜BC vs 島根の予想（12月4日・B.PREMIER）点差の確率｜スコア予報</title>" in game
    assert "<h2>スコア予報</h2>" in game                      # 見出しは「予報」のまま
    day = (site / "day/20261204/index.html").read_text()
    assert "<title>12月4日のBリーグ予想（全3試合）｜スコア予報</title>" in day and "全3試合のAI予想と結果。" in day
    assert "<title>スコア予報｜Bリーグ全試合の点差をAIが予想</title>" in (site / "index.html").read_text()
    assert "<title>横浜BC vs 島根の予想（12月4日・B.PREMIER）点差の確率</title>" in (site / "feed.xml").read_text()


def test_game_description_has_win_pct(site):
    t = (site / "game/0440-51/index.html").read_text()
    d = re.search(r'<meta name="description" content="([^"]*)"', t).group(1)
    assert d == "12月4日 19:05、B.PREMIER 横浜BC vs 島根のAI予想。勝つ確率は横浜BC 59%・島根 41%。いちばん起きやすい点差は「横浜BC勝利1～3点差」（12%）。"
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_site.py -q -k "yosou or description_has"` / Expected: FAIL（題名が「の予報（12月4日（金）・…）」のまま）

- [ ] **Step 3: 作る**
  - 試合ページの説明文：`f"{fmt_md_plain(date)} {tipoff}、{league} {home} vs {away}のAI予想。勝つ確率は{home} {h}%・{away} {a}%。いちばん起きやすい点差は「{◎の名前}」（{◎の%}%）。"`（league は節を含む `build_game` の `league`）。
  - 日付ページ：題名 `f"{fmt_md_plain(date)}のBリーグ予想（全{n}試合）｜{SITE_NAME}"`（n はその日の対象試合の数）、説明文 `f"{fmt_md(date)}のBリーグ（B.PREMIER・B.ONE）全{n}試合のAI予想と結果。"`。
  - トップの題名：`f"{SITE_NAME}｜Bリーグ全試合の点差をAIが予想"`。
  - feed の各項目の題名は `game_title(g)`。

- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest -q` / Expected: 全部 PASS

- [ ] **Step 5: Commit** — `git add site tests && /home/claude/gc "題名と説明文に「予想」"`

### Task 3: 直近5試合と今季の対戦

**Files:**
- Modify: `site/build.py`（`recent_html` を足し、`build_game` の「チームの調子」の表の後ろに置く）
- Modify: `site/assets/style.css`（`.recent`・`.rg`・`.h2h`・`.rc-team`）
- Test: `tests/test_site.py`

**Interfaces:**
- Consumes：`form.team_games(bgames, team, before) -> list[dict]`（before より前に終わった試合を新しい順。キーは date・opp・home（bool）・pf・pa・margin）、`teams.norm(name) -> str`
- Produces：`build.recent_html(g: dict, bgames: list[dict]) -> str`

決まった形（テストがこの文字で確かめる）：
- 見出しは `<h3>直近5試合（この試合の前まで）</h3>` と `<h3>今季の対戦</h3>`。チームごとに `<p class="rc-team t-home">横浜BC</p>`（アウェイは `t-away`）と `<ol class="rg">`。2チームを `<div class="recent">` に入れ、スマホで縦に並ぶ（`grid-template-columns: repeat(auto-fit, minmax(240px, 1fr))`）。
- 直近の行：`<li>11/29 ○ 85-80 島根（ホーム）</li>`（月/日、勝ちは ○・負けは ●、そのチームの得点-相手の得点、相手、（ホーム）か（アウェイ））。最大5行。
- 今季の対戦の行（`<ul class="h2h">`、新しい順）：`<li>11/29 横浜BC 85-80 島根（横浜BCのホーム）</li>`（そのときのホームのチームを先に）。
- 試合が無いチーム：`<p class="note">今季の試合はまだ無い。</p>`。対戦が無い：`<p>今季はこの試合が初めての対戦。</p>`。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_game_page_recent_games(site):            # fixtures の bleague：横浜BC と島根の11月の5試合
    t = (site / "game/0440-51/index.html").read_text()
    assert "<h3>直近5試合（この試合の前まで）</h3>" in t and "<h3>今季の対戦</h3>" in t
    yb = ["<li>11/29 ○ 85-80 島根（ホーム）</li>", "<li>11/22 ○ 75-70 B（アウェイ）</li>", "<li>11/21 ○ 80-70 A（ホーム）</li>"]
    assert t.index(yb[0]) < t.index(yb[1]) < t.index(yb[2])
    assert "<li>11/29 ● 80-85 横浜BC（アウェイ）</li>" in t and "<li>11/22 ● 70-88 D（アウェイ）</li>" in t
    assert "<li>11/29 横浜BC 85-80 島根（横浜BCのホーム）</li>" in t


def test_game_page_recent_games_empty(site):      # 0441-51 の神戸・A千葉は fixtures に試合が無い
    t = (site / "game/0441-51/index.html").read_text()
    assert t.count("今季の試合はまだ無い。") == 2 and "今季はこの試合が初めての対戦。" in t


def test_recent_html_edges():
    fin = lambda d, h, a, hs, as_: {"date": d, "tipoff": "15:05", "home": h, "away": a,  # noqa: E731
                                    "home_score": hs, "away_score": as_, "state": "FINAL"}
    bg = [fin("20261128", "島根", "A<B", 90, 80),      # 前の対戦は相手（島根）のホーム
          fin("20261204", "A<B", "島根", 70, 60)]      # この試合と同じ日の記録は入れない
    h = build.recent_html(dict(GAME, home="A<B", date="20261204"), bg)
    assert "<li>11/28 島根 90-80 A&lt;B（島根のホーム）</li>" in h
    assert "<li>11/28 ● 80-90 島根（アウェイ）</li>" in h and "<li>11/28 ○ 90-80 A&lt;B（ホーム）</li>" in h
    assert "12/4" not in h and "A<B" not in h
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_site.py -q -k recent` / Expected: FAIL（`recent_html` が無い）

- [ ] **Step 3: 作る** — `recent_html` を上の形で。`build_game` の「チームの調子」の section で `_form_table(g, data)` の後ろに `recent_html(g, data["bgames"].get(g["league"], []))` を置く。今季の対戦は、ホームのチームの `team_games` のうち `teams.norm(opp) == teams.norm(away)` のもの。

- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest -q` / Expected: 全部 PASS

- [ ] **Step 5: Commit** — `git add site tests && /home/claude/gc "試合ページに直近5試合と今季の対戦"`

- [ ] **Step 6: 本物のデータで確かめる**
  Run: `SITE_OUT=/tmp/sy-site python site/build.py >/dev/null && python tests/site_smoke.py /tmp/sy-site && grep -l "今季の試合はまだ無い。" /tmp/sy-site/game/*/index.html`
  Expected: 点検は問題なし（終了コード0）で、grep は何も出さない（今季の試合がある全チームの名前が合っている）。出たら、そのチームの略称の違いを報告する（teams.py の対応表の不足）。
