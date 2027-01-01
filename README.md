# スコア予報

WINNER（スポーツくじの1試合予想）の対象になるBリーグ（B.PREMIER・B.ONE）の全試合を、AIがスコア（点差の区分）で予報し、外れも含めた的中率と回収率を公開するサイトです。Jリーグは2027年2月の再開から加える予定です。

- サイト：https://www.scoreyoho.com/
- 姉妹サイト：[競馬全頭ログ](https://www.ai-keiba-log.com/)

## 仕組み

1. GitHub Actions が公式サイトから対象試合・締切・試合結果・くじ結果を取る（`scraper/`）
2. Claude の定期タスクが [PREDICT.md](PREDICT.md) に沿って、試合ごとに「ホームから見た点差の見込み」と「ばらつき」を決める
3. プログラムが16通りの確率と◎〇▲を計算し、結果から採点して台帳（`results_ledger.csv`）を作る
4. `site/build.py` で静的サイトを作り、GitHub Pages で公開する
5. 予報がそろった試合の動画を1本ずつ作り、YouTube の「スコア予報」に公開する（`video/`、`.github/workflows/youtube.yml`。変数 `YT_POST_ON` が 1 のときだけ動く）

設計は [docs/superpowers/specs](docs/superpowers/specs)、作る手順は [docs/superpowers/plans](docs/superpowers/plans) にあります。

## 注意

予報は情報提供を目的としたもので、的中や利益を保証するものではありません。19歳未満の方はスポーツくじを購入できません。WINNERは独立行政法人日本スポーツ振興センターの商標です。当サイトはJSC・各リーグ・各クラブとは関係ありません。
