# サッカーのシミュレーション（4B） Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** サッカーの試合ページに、予報の確率から抽選した1試合を、得点板・ピッチ・実況で見せる欄を足す。

**Architecture:** `site/assets/soccersim.js` 1つ。前半は計算（乱数・抽選・出来事の並び・ボールの道すじ）で、DOM に触らないので Node でテストする。後半は画面（得点板・canvas のピッチ・実況・操作）。材料は試合ページに JSON で埋め込む（`soccer_pages.play_section`）。

**Tech Stack:** 素の JavaScript（ES5 相当、依存なし）、canvas 2D、node:test、Playwright（手元での画面の確認）。

**Spec:** docs/superpowers/specs/2026-12-06-soccer-design.md（「4B」の節）

## Global Constraints

- 選手の名前・背番号・顔・ロゴ・ユニフォームは出さない。使わない言葉：絶対・必ず・確実・儲か・鉄板・稼げる・必勝。
- 自動では動かさない。「抽選した1つの例で、実際の試合ではない」と書く。動きを減らす設定では動かさない。
- `gamesim.js` とバスケの試合ページは変えない。オッズ・投票率は出さない。

## Review Focus

1. 抽選の偏り：何度も回したときの勝ち・引き分け・負けの割合が、予報の確率と合うこと。
2. 0-0 の試合、大量得点（7-0 など）、追加時間の得点でも、出来事の並びと得点板が食い違わないこと。
3. 途中で「結果まで飛ばす」「もう一度」「一時停止」を押しても、得点板・実況・終わりの欄がそろうこと。
4. スマホの幅（390px）と暗い画面で、ピッチと文字が読めること。
5. 材料の JSON にチーム名の記号（</script> など）が入っても壊れないこと。

---

### Task 1: 計算の部分（抽選・出来事・時計）

**Files:** Create `site/assets/soccersim.js`、Test `tests/js/soccersim.test.mjs`

**Interfaces（Produces。`module.exports` と `window.SoccerSim`）:**
- `rng(seed) -> () => number`、`poisson(r, lam) -> int`、`outcomeNo(h, a) -> 1..18`、`drawScore(r, lh, la) -> [h, a]`
- `makeGame(D, seed) -> {home, away, score:[h,a], no, added:[a1,a2], total, half, events:[{t, type, side, text, score?}], stats:{shots, onTarget, corners, poss}}`
  （`t` は試合の秒。`type`：kickoff・goal・saved・wide・block・post・corner・freekick・offside・yellow・sub・ht・second・added・ft）
- `clockText(game, t) -> "前半 23分" | "前半 45+2分" | "後半 90+3分"`、`statsAt(game, t)`、`speaker(synth, Utter)`

- [ ] テスト：番号、抽選の割合、同じ種なら同じ試合、出来事の順と得点の数、0-0 と大量得点、時計の文、数字の行。
- [ ] 実装 → テスト → コミット。

### Task 2: 画面（得点板・ピッチ・実況・操作）と、試合ページへの埋め込み

**Files:** Modify `site/assets/soccersim.js`・`site/soccer_pages.py`・`site/build.py`・`site/assets/style.css`、Test `tests/test_site_soccer.py`、Create `tests/ui_soccersim.py`

- `soccer_pages.play_section(g, pred, row, ver) -> str`（材料：home・away・lh・la・labels（18個）・probs・marks・result）
- 画面の確認（Playwright）：試合開始→×4→試合終了、飛ばす、もう一度、一時停止、スマホ幅、エラーなし。

- [ ] テスト → 実装 → 画面の確認 → コミット → 公開 → 本番で確認。
