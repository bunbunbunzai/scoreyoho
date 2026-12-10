# 案内役のふたごをサイトに出す Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 正式に決まったキャラクター（もちボールのふたご。頭に雨つぶと太陽のしるし）を、トップ・試合ページの結果・はじめての方へ・404 に出す。

**Architecture:** ふたごの絵を出す部品を `site/twins.py` に置き、ページを作る関数（`site/build.py`・`site/entry_pages.py`）から呼ぶ。出す先（`twins.OUT_DIR`）は `build.main` が決める。絵は見出し画像と同じく、使ったものだけを webp（表示の幅とその2倍）にして `_site/img/` に出す。

**Tech Stack:** Python 3.12（標準ライブラリ＋Pillow）、pytest、素の CSS。絵は Codex（ChatGPT アプリ）で作ったもの。

**Spec:** docs/superpowers/specs/2026-12-07-twins-on-site-design.md

## Global Constraints

- 見出しと本文は「予報」。文は「だ・である」（トップのふきだしは、今の説明の文をそのまま使う）。あおる言葉を使わない。
- ヘッダー（`<header>`）・フッター・OG 画像・アイコンは変えない。予報の確率・◎〇▲・採点は変えない。
- 名前と性格は書かない（決まっていない）。絵に文字・数字・ロゴを入れない。
- `site/build.py` の直しは小さく、場所を限る。新しいテストは `tests/test_twins.py` に書く。
- 既存のテスト（`python -m pytest -q`）を通したまま進める。テストは先に書いて失敗させる。
- 公開（main への push）は最後のタスクで行う。`site/**` を push すると、そのまま公開される。

## Review Focus

1. 元の絵が無い（名前の打ち間違い・絵を消した）：`twins.img()` は空文字を返し、ページは絵なしで出る（Task 2 のテスト）。
2. 試合前・結果待ち・不成立・特払い：顔を出さない。的中と外れだけに出す（Task 3 のテスト）。
3. サッカーの試合（`sport: "soccer"`）：サッカーの子の顔になる。`sport` の無いバスケの試合はバスケの子（Task 3 のテスト）。
4. ページに出した絵のファイルが、どのページでも必ずサイトにある。使っていない絵と元の PNG は公開しない（Task 4 のテスト）。
5. 暗い画面：紺の線が背景に溶けない（白いふち。Task 5 のテストと、目で見る確認）。

---

### Task 1: 絵をそろえる（stock の入れ替えと、サイト用の元の絵）

**Files:** Replace `stock/twins/*.png`（19枚）／Modify `stock/tools/manifest.py`・`stock/tools/build.py` → `python stock/tools/build.py`／Create `stock/tools/sitetwin.py`、`site/assets/img/{twins-wave,twins-pair,twins-lost,twin-basket-happy,twin-basket-sad,twin-soccer-happy,twin-soccer-sad}.png`／Test `tests/test_twins.py`

- [x] `test_site_pictures_are_trimmed_and_transparent`：7枚それぞれ、長い辺が640px、まわりに余白が無い、上の角が透明、60KB以下。→ 失敗を確かめる
- [x] 19枚を目で確かめ（basket-point と basket-surprise は形が少し違う。stock の注記に「作り直しの候補」と書く）、`cutout.py` → `stock/twins/`、`sitetwin.py` → `site/assets/img/`
- [x] stock の README・index.json・見本を作り直す → テストが通る

### Task 2: 絵を出す部品（`twins.img`）

**Interfaces:**
- `twins.img(name: str, w: int, alt: str = "") -> str`（`twins.OUT_DIR/<name>-<w>.webp` と `-<2w>.webp` を作る。元の絵が無ければ `""`）
- `twins.OUT_DIR: Path`（`build.main` が `OUT / "img"` にする）
- `twins.face(g: dict, hit: bool) -> str`（`twin-<soccer|basket>-<happy|sad>`）

- [x] `test_img_tag_and_webp_files`・`test_img_without_a_picture_is_empty`・`test_img_alt_is_escaped` → 失敗 → 実装 → 通る

### Task 3: 試合ページの結果に顔を出す

- [x] `build.result_section(g, row, passed) -> str`。`test_result_faces`（的中・外れ・試合前・不成立・特払い）、`test_result_face_follows_the_sport`、`test_game_pages_show_the_face`（バスケの的中・サッカーの的中・不成立）
- [x] 目で見て、64px では1倍の画面で顔の違いが読みにくかったので、テストを80pxに変えて失敗させ、80pxにした

### Task 4: トップのふきだし・はじめての方へ・404

- [x] `build.greet()`：`test_top_has_the_twins_greeting`（見出し画像の下、最初の節より前。ふきだしに説明の文と「はじめての方へ」へのリンク）
- [x] `entry_pages.twins_intro()`：`test_guide_introduces_the_twins`（説明の文の下、「どんなくじか」より前。絵の alt は空でない）
- [x] `build.not_found_body()`：`test_404_shows_the_puzzled_twins`
- [x] `test_only_the_pictures_on_the_pages_are_published`

### Task 5: 見た目（CSS）と、目で見る確認

- [x] `test_twin_css_keeps_the_outline_on_dark_screens` → 失敗 → CSS（`.twin`、`.greet`、`.bubble`、`.result`、`.twins-in`、`h1 + .twin`）
- [x] 本物のデータで `python site/build.py` → Chrome（Playwright）で、幅 390 と 1280、明るい画面と暗い画面の、トップ・バスケとサッカーの的中と外れ・はじめての方へ・404 を確かめる

### Task 6: 公開と確認

- [ ] `python -m pytest -q` と `python tests/site_smoke.py _site` → 問題なし
- [ ] main に push（公開）→ Pages の実行が終わるのを待つ → https://www.scoreyoho.com/ のトップ・試合ページ・はじめての方へ・404 を確かめる
- [ ] プロジェクトの資料（素材ストック・キャラクターデザインの調査）を、決まったことに合わせて書き直す
