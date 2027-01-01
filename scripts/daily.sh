#!/usr/bin/env bash
# その回の取得と採点。使い方: bash scripts/daily.sh <phase> <date>
#   morn ：試合の一覧 → 今日と明日のオッズ → Bリーグの結果（B.PREMIER・B.ONE）→ Bリーグ公式の離脱の一覧（けが人の補正）
#          → くじの結果（2週分）
#          → 予報を締切の時点の内容にそろえる → 採点 → 前日の試合の結果がそろったかの見張り
#          → Jリーグ公式の日程（先出し予報のもと。data/fixtures/jleague.json）
#          → 月曜と木曜はBリーグ公式の日程（順位予報の残りの試合。data/schedule/bleague.json。
#            一覧を10秒おきに40ページほど読むので7分ほどかかる。毎日は取らない）
#   noon ：試合の一覧 → 今日のオッズ
#   eve  ：試合の一覧 → 明日と今日のオッズ → Bリーグ公式の離脱の一覧（21時台の前日夜の予報で使う）
#   night：くじの結果（2週分）→ Bリーグの結果 → 予報を締切の時点の内容にそろえる → 採点
#   res  ：Bリーグ公式の速報スコア（表示だけに使う。取れなくても失敗にしない）→ くじの結果（今週の分）→ 予報を締切の時点の内容にそろえる → 採点（試合のあとの結果の取得。
#          scripts/watch_results.py が、試合が終わる見込みの時刻から10分おきに呼ぶ。Bリーグ公式の結果は night と morn に任せる）
# 「そろえる」は、締切の後に書き換えた・消した・作った予報を見つけたら直して失敗にする（daily.yml が直したものを保存し、alert が知らせる）。
# 途中で失敗しても残りは続け、1つでも失敗があれば最後に終了コード1（完了印は付かず、予備の回が取り直す）。
# 取得と採点は済んだが、前日の結果がそろっていないだけのときは終了コード3（取り直しても変わらないので完了印は付け、知らせだけ出す）。
set -u
PHASE="${1:?phase}"; D="${2:?date}"
cd "$(dirname "$0")/.."
NEXT=$(TZ=Asia/Tokyo date -d "$D +1 day" +%Y%m%d)
PREV=$(TZ=Asia/Tokyo date -d "$D -1 day" +%Y%m%d)
rc=0; watch=0
run() { echo "::group::$*"; python "$@" || { echo "::warning::失敗: $*"; rc=1; }; echo "::endgroup::"; }
case "$PHASE" in
  morn)  run scraper/toto.py list; run scraper/toto.py odds --date "$D"; run scraper/toto.py odds --date "$NEXT"
         run scraper/bleague.py --league premier; run scraper/bleague.py --league one; run scraper/injury.py
         run scraper/toto.py results --weeks 2; run scraper/validate.py --freeze --strict; run scraper/score.py
         python scripts/check_runs.py --results --date "$PREV" || watch=1
         run scraper/jschedule.py
         if [[ "$(TZ=Asia/Tokyo date -d "$D" +%u)" =~ ^[14]$ ]]; then run scraper/bschedule.py; fi ;;
  noon)  run scraper/toto.py list; run scraper/toto.py odds --date "$D" ;;
  eve)   run scraper/toto.py list; run scraper/toto.py odds --date "$NEXT"; run scraper/toto.py odds --date "$D"; run scraper/injury.py ;;
  night) run scraper/toto.py results --weeks 2; run scraper/bleague.py --league premier; run scraper/bleague.py --league one
         run scraper/validate.py --freeze --strict; run scraper/score.py ;;
  res)   python scraper/quick.py --date "$D" || echo "::warning::速報スコアを取れなかった（くじの結果は続けて取る）"
         run scraper/toto.py results --weeks 1; run scraper/validate.py --freeze --strict; run scraper/score.py ;;
  *)     echo "::error::知らない回: $PHASE"; exit 1 ;;
esac
if [ "$rc" = 0 ] && [ "$watch" = 1 ]; then exit 3; fi
exit $rc
