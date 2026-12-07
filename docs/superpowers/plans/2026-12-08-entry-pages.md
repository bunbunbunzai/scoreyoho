# 入口のページ（順番5） Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** チームのページ・点差とスコアの出方・はじめての方へ（FAQ）・予報の確かさの4種類のページを足し、試合ページとフッターからつなぐ。

**Architecture:** `site/entry_pages.py` が、データ（build.load の辞書）から各ページの中身（題名・本文・説明・パンくず・構造化データ）を作って返す。build.py はそれを page()・write() で書き出すだけ。

**Tech Stack:** Python、pytest（見本のサイト＋サッカーの見本）。

**Spec:** docs/superpowers/specs/2026-12-08-entry-pages-design.md

## Global Constraints

- オッズ・投票率・払戻金の表を載せない。公式サイトへのリンクは https://www.toto-dream.com/ だけ。
- 本文と見出しは「予報」。title・description だけ「予想」。使わない言葉：絶対・必ず・確実・儲か・鉄板・稼げる・必勝。
- ヘッダー・サイト名に商品名を入れない。選手名・顔・背番号・ロゴは出さない。
- 既存のページの中身とテスト（346件）を変えない（リンクを足すところだけ変える）。

## Review Focus

1. 同じ略称のチーム（バスケの「福岡」とサッカーの「福岡」）が別のページになること。
2. 試合が1つも終わっていないチーム、予報がまだ無いチーム：ページは出るが、数字の欄は「まだ無い」。
3. 予報の数が少ないときの検証ページ：0で割らない。少ないと書く。
4. チーム名に記号が入っても HTML と構造化データが壊れない。
5. 新しいページがサイトマップと点検（site_smoke）に通る。

---

### Task 1: チームのページと一覧

**Files:** Create `site/entry_pages.py`、Modify `site/build.py`、Test `tests/test_entry_pages.py`

**Interfaces（Produces）:**
- `entry_pages.teams(data) -> list[dict]`：`{"key": "b340", "sport", "name", "full", "league", "path": "/team/b340/"}`（名前順）
- `entry_pages.team_path(data, g, side) -> str | None`（試合ページからのリンク用）
- `entry_pages.team_page(t, data) -> dict`、`entry_pages.teams_index(data) -> dict`（`{"path", "title", "desc", "body", "crumbs", "ld"}`）
- build.py：`build_entry(data)` が全部を書き出す。試合ページの「チームの調子」の下にチームのページへのリンク。フッターに「チームの一覧」。

### Task 2: 点差とスコアの出方（/data/）

- `entry_pages.data_page(data) -> dict`：バスケ（リーグ別の16通りの回数と割合、ホームの勝率、平均の合計得点）、サッカー（リーグ別の18通り、勝ち・引き分け・負け、平均得点）。

### Task 3: はじめての方へ（/guide/）

- `entry_pages.guide_page(data) -> dict`：説明と FAQ（FAQPage の構造化データ）。

### Task 4: 予報の確かさ（/accuracy/）

- `entry_pages.accuracy_page(data) -> dict`：確率の合計の帯ごとの的中、自信度別、勝敗の的中、同じ選択肢を買い続けた場合との比べ、サッカーの当てはめの注記。

### Task 5: つなぐ・確かめる・公開

- フッター・予報の方法・答え合わせ・llms.txt からのリンク、サイトマップ、点検、見た目（スマホ・PC）、Lighthouse、公開、本番の確認。
