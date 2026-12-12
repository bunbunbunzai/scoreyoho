# 自信度の組み直し Implementation Plan

**Goal:** 自信度の高い試合ほど◎〇▲が当たるように、バスケの式とサッカーの自信度の決め方を変える。

**Spec:** docs/superpowers/specs/2026-12-13-confidence-rebuild-design.md

## Global Constraints
- 締め切った予報・過去の成績は書き換えない（`model` の無い予報は前の式で扱う）。
- 追加の依存は入れない（連立方程式は自前で解く）。
- オッズ・投票の割合は使わない・出さない。「必ず当たる」等の言葉は使わない。

## Tasks
- [x] 1. `scraper/form.py`：`ratings`・`rating_guide`・`guide_errors`、`sigma_guide` を新しい目安に（tests/test_form.py）
- [x] 2. `scraper/forecast.py`：`MODEL`・`BAND_MULT`・`raw_band_probs`・`band_probs(mult)`・`confidence(model)`・`model_of`・`finalize`（tests/test_forecast.py）
- [x] 3. `scraper/soccer.py`：`gap`・`confidence(lh, la)`・`confidence_v1`（tests/test_soccer.py・test_soccer_flow.py）
- [x] 4. `scraper/validate.py`：予報の版に合わせた点検、`model` の点検（tests/test_validate.py）
- [x] 5. `scraper/digest.py`：材料の「データからの目安」を `rating_guide` に
- [x] 6. `scripts/fit_forecast.py`：補正と区切りを決め直す計算
- [x] 7. サイト：予報の方法・試合ページの一言・答え合わせと確かさの「いまの式／前の式」の分け（tests/test_site.py）
- [x] 8. `PREDICT.md`：目安の意味と、動かし方の決まり

## Review Focus
- 前の式の予報を朝の見直しで書き直したとき → 前の式のまま（test_a_forecast_made_with_the_old_formula_is_not_rewritten）
- リーグの試合が少ない・チームが3試合未満 → ホームの平均点差に戻る（test_rating_guide_falls_back_to_the_league_average）
- 当てはめにあとの日の結果が混ざる → 混ざらない（test_guide_errors_use_only_earlier_games）
- 小数の誤差で自信度の区切りがずれる → 100倍の整数で比べる（test_confidence_by_the_gap_…）
- `model` を手で書いた予報 → 点検で止める（test_model_is_written_by_the_program）
