# 計測の仕上げとサッカーの冬の中断 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 外へのリンクと主なボタンの利用を dataLayer に送り、Jリーグの冬の中断をトップとJのチームのページに出す。

**Architecture:** リンクの印は build の HTML（sitekit のリンク関数）で付け、送るのは app.js の1か所（クリックと送信をまとめて拾う）。中断は config の期間と、くじに出ているサッカーの試合から sitekit が判断する。

**Tech Stack:** Python（site/build.py・entry_pages.py・sitekit.py）、素の JavaScript（site/assets/app.js）、pytest。

**Spec:** docs/superpowers/specs/2026-12-18-measure-and-soccer-break-design.md

## Global Constraints

- 広告のリンクは `<span class="pr">PR</span><a href="…" rel="sponsored nofollow noopener" …>` の形のまま（site_smoke.py が href の直後に rel を探す）。
- 「AI vs あなた」に広告を置かない。名前や入力した文字を計測に送らない。
- gamesim.js・soccersim.js・vs.js は変えない。
- 中断の期間：2026-12-20〜2027-02-12、再開 2027-02-13（土）。

## Review Focus

- 中断の期間の中でも、締切前のサッカーの試合がくじに出ていれば、中断の一行は出ない。
- 期間の外（12/19 まで、2/13 から）には出ない。
- 外へのリンクの印が、フッター（全ページ）・試合ページ・予報待ちのページ・はじめての方へ で付く。
- app.js が無い・dataLayer が無い環境でも、ページは壊れない（送るのに失敗しても何もしない）。
- シミュレーションの「試合開始」は、1ページで1回だけ送る（一時停止・再開で何度も送らない）。

---

### Task 1: 外へのリンクの印

**Files:** Modify `site/sitekit.py`（`pr_link(url, text, place)`、`out_link(url, text, go, place)`）、`site/build.py`（フッター、試合ページ・予報待ちのページの案内）、`site/entry_pages.py`（はじめての方へ）。Test: `tests/test_site.py`。

- [ ] テスト：試合ページの広告に `data-go="pr" data-place="game"`、フッターの公式・相談先・X に `data-go`、はじめての方への広告に `data-place="guide"`。広告の「PR」と rel はそのまま。
- [ ] 失敗を確かめる → 実装 → 通るのを確かめる → commit。

### Task 2: app.js の計測

**Files:** Modify `site/assets/app.js`、`site/build.py`（プライバシーの文）。Test: `tests/test_site.py`（app.js にイベント名があること、プライバシーの文）、`tests/ui_track.py`（手元のブラウザーで、押すと dataLayer に入ることを確かめる。CI では動かさない）。

- [ ] テスト → 失敗 → 実装 → 通る → 手元のブラウザーで確かめる → commit。

### Task 3: サッカーの冬の中断

**Files:** Modify `site/config.py`（`SOCCER_BREAK`）、`site/sitekit.py`（`soccer_break(games, now) -> str | None`）、`site/build.py`（`greet`）、`site/entry_pages.py`（チームのページ、チームの一覧）、`site/assets/style.css`。Test: `tests/test_site.py`。

- [ ] テスト：期間の中で試合が無い → 再開日。期間の外 → None。締切前のサッカーの試合がある → None。トップの吹き出しにキックの一行。Jのチームのページと一覧に一行とリンク。バスケのチームのページには出ない。
- [ ] 失敗 → 実装 → 通る → commit。

### Task 4: 確かめて出す

- [ ] 全部のテスト、手元でサイトを作ってスマホの幅で見る（中断中の日付で）、push、公開の流れが通るのを確かめ、本番を見る。
