#!/usr/bin/env bash
# その回の取得と採点。使い方: bash scripts/daily.sh <phase> <date>
#   morn ：試合の一覧 → 今日と明日のオッズ → Bリーグの結果（B.PREMIER・B.ONE）→ くじの結果（2週分）→ 採点
#   noon ：試合の一覧 → 今日のオッズ
#   eve  ：試合の一覧 → 明日と今日のオッズ
#   night：くじの結果（2週分）→ Bリーグの結果 → 採点
# 途中で失敗しても残りは続け、1つでも失敗があれば最後に終了コード1（完了印は付かず、予備の回が取り直す）。
set -u
PHASE="${1:?phase}"; D="${2:?date}"
cd "$(dirname "$0")/.."
NEXT=$(TZ=Asia/Tokyo date -d "$D +1 day" +%Y%m%d)
rc=0
run() { echo "::group::$*"; python "$@" || { echo "::warning::失敗: $*"; rc=1; }; echo "::endgroup::"; }
case "$PHASE" in
  morn)  run scraper/toto.py list; run scraper/toto.py odds --date "$D"; run scraper/toto.py odds --date "$NEXT"
         run scraper/bleague.py --league premier; run scraper/bleague.py --league one
         run scraper/toto.py results --weeks 2; run scraper/score.py ;;
  noon)  run scraper/toto.py list; run scraper/toto.py odds --date "$D" ;;
  eve)   run scraper/toto.py list; run scraper/toto.py odds --date "$NEXT"; run scraper/toto.py odds --date "$D" ;;
  night) run scraper/toto.py results --weeks 2; run scraper/bleague.py --league premier; run scraper/bleague.py --league one
         run scraper/score.py ;;
  *)     echo "::error::知らない回: $PHASE"; exit 1 ;;
esac
exit $rc
