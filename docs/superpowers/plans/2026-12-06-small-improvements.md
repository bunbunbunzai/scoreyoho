# 小さくて効く改善 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 構造化データ・サイト内のリンク・トップの「今日の試合」・橙の文字・スマホの表・成績の見せ方・CSV・アイコンを足して、検索とAIに伝わりやすく、行き来しやすいサイトにする。

**Architecture:** ページを作る関数（site/build.py）に部品を足す。構造化データとパンくずは `page()` の引数で渡し、ページの中身と同じ値から作る。文を作る小さな関数は site/sitekit.py に置く。競技の名前は引数で渡し、サッカーを足すときにそのまま使えるようにする。

**Tech Stack:** Python 3.12（標準ライブラリ＋Pillow）、pytest、素の CSS。

**Spec:** docs/superpowers/specs/2026-12-06-small-improvements-design.md

## Global Constraints

- 見出しと本文は「予報」。「予想」は title・description・フィードだけ。文は「だ・である」。
- あおる言葉（絶対・必ず・確実・儲か・鉄板・稼げる・必勝）を使わない。
- ヘッダー（`<header>`）に商品名（WINNER・toto・BIG・DUNK・スポーツくじ）を入れない。
- 外へのリンクは今あるものだけ。くじの公式は https://www.toto-dream.com/ だけ（深いページに張らない）。
- 公式のオッズ・投票率は載せない。選手の名前・顔・背番号・ロゴは使わない。
- 予報の確率・◎〇▲・採点の決まりは変えない。`tests/test_scoring.py` はそのまま通ること。
- 既存のテスト（`python3 -m pytest -q`、202件）を通したまま進める。テストは先に書いて失敗させる。
- コミットは `/home/claude/gc "<1行目>"`。公開（push）は最後のタスクでまとめて行う。

## Review Focus

1. チーム名・会場名に `"`・`<`・`</script>` に当たる文字があっても、JSON-LD が壊れず、ページも壊れない（Task 1 のテスト）。
2. 予報の無い試合・予報の無い日：リンクを張らない、ItemList と日付の一覧に入れない（Task 2・3 のテスト）。
3. 月と年をまたぐ日付：日付の一覧の見出し（2027年1月）、前の日・次の日（Task 3 のテスト）。
4. 「勝つチームの的中」の数え方：不成立・特払い・結果待ち・五分の予報は数えない（Task 6 のテスト）。
5. 「今日の試合」の出る・出ないの境目：締切の前後、採点の前後、試合の無い日（Task 5 のテスト）。

---

### Task 1: 構造化データの土台（ld・パンくず・WebSite と Organization）

**Files:**
- Modify: `site/build.py`（`ld`、`page`、各ページの `page(...)` の呼び出し）
- Modify: `tests/site_smoke.py`（JSON-LD が読めること）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `build.ld(obj: dict) -> str`（`<script type="application/ld+json">…</script>`。`</` は `<\/` にする）
- Produces: `build.page(title, body, path, desc="", noindex=False, og_image="/og/default.png", crumbs: list[tuple[str, str]] | None = None, ld_items: list[dict] | None = None) -> str`
  - `crumbs` は「トップの次」からそのページまでの（名前, パス）。渡されたら BreadcrumbList（先頭に「トップ」）を head に入れる。
  - `ld_items` の各 dict も head に入れる（`@context` が無ければ足す）。
- Produces: `build.site_ld() -> list[dict]`（WebSite と Organization。トップで使う）

- [ ] **Step 1: 失敗するテストを書く**（tests/test_site.py）
  - `test_ld_escapes_closing_tags`：`build.ld({"name": '</script><b>"x"'})` に `</script><b>` がそのまま出ず、`json.loads` で元の値に戻る。
  - `test_top_has_website_and_organization`：トップの JSON-LD に `@type` が `WebSite`（`url` が `https://www.scoreyoho.com/`、`inLanguage` が `ja`）と `Organization`（`sameAs` に X の URL）がある。
  - `test_pages_have_breadcrumbs`：`/results/` の BreadcrumbList が「トップ → 予報の答え合わせ」（`item` は絶対URL、`position` は1から）。トップと 404 には BreadcrumbList が無い。
  - テストの道具 `_ld(site, path) -> list[dict]`（そのページの JSON-LD を全部読む）を足す。
- [ ] **Step 2: 失敗を確かめる** `python3 -m pytest tests/test_site.py -q -k "ld_ or website or breadcrumbs"` → FAIL（`ld` が無い）
- [ ] **Step 3: 実装**（`ld`・`page`・`site_ld`。固定のページ（答え合わせ・買い方別・予報の方法・運営者情報・プライバシー・お問い合わせ・AI vs あなた）に `crumbs` を渡す）
- [ ] **Step 4: site_smoke に「全ページの JSON-LD が JSON として読める」を足す**（`check_page`。読めなければ「JSON-LD が読めない」）
- [ ] **Step 5: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 6: コミット** `構造化データの土台（パンくず・WebSite・Organization）`

### Task 2: 試合・日付・答え合わせの構造化データと、サイト内の CSV

**Files:**
- Modify: `site/build.py`（`build_game`、`build_day`、`build_results`、`main`）
- Test: `tests/test_site.py`

**Interfaces:**
- Consumes: `page(..., crumbs=, ld_items=)`（Task 1）
- Produces: `build.event_ld(g: dict, pred: dict, row: dict | None, desc: str, sport: str = "Basketball") -> dict`（SportsEvent）
- Produces: `build.webpage_ld(url: str, title: str, desc: str, modified: str) -> dict`（WebPage。`modified` は ISO 8601）
- Produces: `/results.csv`（`score.write_ledger` と同じ中身。`STATS_FROM` 以降の行）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_game_page_has_sports_event`：`/game/0440-51/` に SportsEvent。`name` が「横浜BC vs 島根」、`startDate` が `2026-12-04T19:05:00+09:00`、`location.name` が「横浜BT」、`homeTeam.name` が「横浜ビー・コルセアーズ」、`awayTeam.name` が「島根スサノオマジック」、`sport` が `Basketball`、`eventStatus` が `https://schema.org/EventScheduled`、`url` がそのページ。
  - `test_cancelled_game_is_marked_cancelled`：`/game/0440-52/`（不成立）の `eventStatus` が `https://schema.org/EventCancelled`。
  - `test_game_page_has_webpage_with_modified_date`：WebPage の `dateModified` が ISO 8601（`+09:00` つき）で、予報の最後の更新の時刻以降。
  - `test_day_page_lists_forecast_games_only`：`/day/20261204/` の ItemList に `/game/0440-51/` と `/game/0440-52/` があり、予報の無い `0440-53` は無い。
  - `test_results_page_has_dataset_and_site_csv`：`/results/` に Dataset（`distribution[0].contentUrl` が `https://www.scoreyoho.com/results.csv`）。`results.csv` があり、1行目が `score.COLUMNS`。ページの CSV のリンクが `/results.csv`（GitHub へのリンクが無い）。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（試合ページの `crumbs` は `[(「12月4日（金）の試合」, /day/…/), (「横浜BC vs 島根」, /game/…/)]`、日付ページは `[(「12月4日（金）の予報」, /day/…/)]`）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: コミット** `試合・日付・答え合わせの構造化データと、サイト内の成績CSV`

### Task 3: 日付の一覧（/days/）と、前の日・次の日

**Files:**
- Modify: `site/build.py`（`build_days`、`build_day`、`page` のフッター、`build_top`、`site_paths`、`lastmod_for`）
- Modify: `site/sitekit.py`（`forecast_days`）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `sitekit.forecast_days(games: dict, preds: dict) -> list[str]`（予報が1つでもある日。古い順）
- Produces: `build.build_days(data: dict) -> None`（`/days/` を書く）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_forecast_days_skips_days_without_forecasts`：予報の無い日は入らない。古い順。
  - `test_days_page_lists_days_newest_first_with_month_headings`：`/days/` に `/day/20261205/` が `/day/20261204/` より先に出る。見出し「2026年12月」。12/4 の行に「2試合」と回収率。題名は「日付の一覧（これまでの予報と結果）｜スコア予報」。
  - `test_days_page_month_headings_cross_the_year`：`build.days_body` に 20261231 と 20270102 を渡すと、「2027年1月」が「2026年12月」より先に出る（小さなデータを手で作って渡す）。
  - `test_day_page_links_to_previous_and_next_day`：`/day/20261204/` に次の日（`/day/20261205/`）と `/days/` へのリンクがあり、前の日へのリンクは無い。`/day/20261205/` には前の日（`/day/20261204/`）がある。
  - `test_days_is_linked_from_footer_top_and_sitemap`：全ページのフッターに `/days/`。トップの本文にも `/days/`。sitemap.xml に `/days/`。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（`days_body(days: list[str], data: dict) -> str` を分けて、テストから呼べるようにする。日ごとの数字は `score.summary` をその日の行に使う）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: コミット** `日付の一覧と、前の日・次の日`

### Task 4: 試合ページのリンク（パンくず・同じ日の試合・前後の試合・関連）

**Files:**
- Modify: `site/build.py`（`build_game`、`game_nav`）
- Modify: `site/assets/style.css`
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `build.game_nav(g: dict, data: dict) -> str`（「同じ日のほかの試合」と前後の試合と関連のリンクの HTML）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_game_page_crumb_links_to_top_and_day`：`p.crumb` に `/` と `/day/20261204/` へのリンクがある。
  - `test_game_page_lists_other_games_of_the_day`：`/game/0440-51/` の「同じ日のほかの試合」に `/game/0440-52/` へのリンクがあり、予報の無い「滋賀 vs A東京」は文字だけ（リンク無し）。自分自身は出ない。
  - `test_game_page_has_previous_and_next_game`：`/game/0440-51/` に次の試合（`/game/0440-52/`）へのリンク（`rel="next"`）があり、`rel="prev"` は無い。`/game/0440-52/` には `rel="prev"` で `/game/0440-51/`。
  - `test_game_page_links_to_method_results_and_strategy`：本文（`<article>`）に `/about/`・`/results/`・`/strategy/` へのリンク。
  - `test_results_page_links_to_strategy`：`/results/` の本文に `/strategy/`。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（前後は、同じ日の予報のある試合を、開始時刻・リーグ・gid の順に並べた中の前後）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: コミット** `試合ページから、同じ日の試合・前後の試合・成績へ行けるようにする`

### Task 5: トップの「今日の試合」

**Files:**
- Modify: `site/build.py`（`top_today`、`build_top`）
- Test: `tests/test_site.py`（`_build_site` に時刻の引数を足す）

**Interfaces:**
- Produces: `build.top_today(data: dict) -> str`（出さないときは空文字）
- 出す条件：今日に試合があり、`sitekit.next_day(...)` が今日でなく、今日の試合のうち「予報があって、まだ台帳に無い」ものが1つ以上ある。

- [ ] **Step 1: 失敗するテストを書く**
  - `test_top_shows_todays_games_after_the_last_deadline`：今を 2026-12-05 13:00 にして作ると、トップに「今日の試合」の節があり、`/game/0441-51/` へのリンクと「結果待ち」が出る。節は「直近の答え合わせ」より前にある。
  - `test_top_has_no_today_section_before_the_deadline`：今が 2026-12-05 10:00（ふだんの見本）では「今日の試合」は無い（「今日の予報」に出ている）。
  - `test_top_has_no_today_section_once_all_are_scored`：今を 2026-12-04 23:30 にすると無い（0440-51 は採点済み、0440-52 は不成立、0440-53 は予報なし）。
  - `test_top_has_no_today_section_on_a_day_without_games`：今を 2026-12-06 12:00 にすると無い。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（行の作りは `_next_row` を使い、結果の欄に `sitekit.result_short` を出す）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: コミット** `トップに「今日の試合」（締切のあと、採点までのあいだ）`

### Task 6: 成績の見せ方（基準の50%・勝つチームの的中）

**Files:**
- Modify: `site/sitekit.py`（`fav_stats`）
- Modify: `site/build.py`（`_stats_dl`、`top_stats`、`build_results`）
- Modify: `site/assets/style.css`（数字の並びが4つになる）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `sitekit.fav_stats(rows: list[dict], preds: dict, options: list[dict]) -> tuple[int, int]`（当てた数, 数えた試合数）
  - 数えるのは、`status` が「当せん」で、予報があり、ホームとアウェイの勝つ確率が違う試合。
- Produces: 文 `PAYOUT_NOTE = "このくじは売上の50%を払戻にあてるので、買った人全体の平均の回収率は50%になる。"`（build.py）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_fav_stats_counts_only_decided_games_with_a_favourite`：当せん（有利な側が勝ち）・当せん（有利な側が負け）・不成立・特払い・五分の予報・予報なしを混ぜて、(1, 2) になる。
  - `test_top_and_results_show_favourite_accuracy_and_payout_note`：トップと `/results/` に「勝つチームの的中」と `PAYOUT_NOTE` が出る。見本では 0440-51（予報は横浜BC有利、80-78）で「100.0%」「1試合中1試合」。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: コミット** `成績に、くじの払戻の基準と「勝つチームの的中」を出す`

### Task 7: 橙の文字と、横に送れる表の影

**Files:**
- Modify: `site/assets/style.css`
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: CSS 変数 `--sun-ink`（明るい画面 `#b84a0c`。暗い画面は `--sun` と同じ）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_away_text_colour_meets_contrast`：style.css の `:root` の `--sun-ink` を読み、`--card` と `--paper` に対するコントラストが 4.5 以上。`.t-away` の `color` が `var(--sun-ink)`。
  - `test_scroll_tables_show_an_edge_shadow`：`.scroll` の定義に `background-attachment` と `local` がある（端の影を、送ると消える形で出す）。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（文字に橙を使っている所を `--sun-ink` に変える：`.t-away`、`.wp.a`、得点板のアウェイの名前、凡例・表の見出しの文字。棒・点・枠はそのまま）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` と `python3 tests/ui_gamesim.py` → PASS・全部OK
- [ ] **Step 5: コミット** `アウェイ側の文字を読みやすい濃さにし、横に送れる表に影を出す`

### Task 8: アイコンと llms.txt、仕上げの確認と公開

**Files:**
- Modify: `site/build.py`（`build_icons`、`build_llms`、`page` の head、`main`）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `/favicon.ico`（16・32・48）、`/apple-touch-icon.png`（180×180）、`/llms.txt`

- [ ] **Step 1: 失敗するテストを書く**
  - `test_icons_are_built`：`favicon.ico` を Pillow で開くと 16・32・48 の大きさがある。`apple-touch-icon.png` は 180×180。全ページの head に `<link rel="apple-touch-icon" href="/apple-touch-icon.png">`。
  - `test_llms_txt_describes_the_site`：`llms.txt` が `# スコア予報` で始まり、`https://www.scoreyoho.com/results.csv`・`/results/`・`/about/`・`/days/` を含み、あおる言葉を含まない。
- [ ] **Step 2: 失敗を確かめる** → FAIL
- [ ] **Step 3: 実装**（印は favicon.svg と同じ形を Pillow で描く：角の丸い四角・右上の円・白い四角2つ）
- [ ] **Step 4: 通ることを確かめる** `python3 -m pytest -q` → PASS
- [ ] **Step 5: 手元で作って確かめる**：`SITE_OUT=/tmp/s3 python3 site/build.py` → `python3 tests/site_smoke.py /tmp/s3` が「問題なし」。Lighthouse（試合ページ）で color-contrast の指摘が無い。スマホの幅でトップ・試合・答え合わせ・日付の一覧を撮って見る。
- [ ] **Step 6: コミットして公開** `アイコンと llms.txt` → `git pull --rebase` → `git push` → pages の成功を確かめ、本番で /days/・/results.csv・/llms.txt・/favicon.ico と、試合ページの JSON-LD を見る。
