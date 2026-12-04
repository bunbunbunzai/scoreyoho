#!/usr/bin/env bash
# daily の回（phase）と対象日（date）を決める。使い方: bash scripts/daily_plan.sh <phase> <date> <schedule>
# - phase が空なら schedule（cron の文字列。UTC）から決める。表に無い cron は失敗。手入力の phase も4種類以外なら失敗
# - date が空なら日本時間の今日。夜（night）が0時を過ぎてから始まったとき（6時より前）は前日
# - 時刻指定（schedule）の起動は、起動した時刻ではなく予定の時刻（その cron の直近の回）の日本時間の日付にする。
#   GitHub の時刻指定は何時間も遅れることがあり（2026-12-05：22:50 の night が翌朝 6:41 に動いた）、
#   起動した日の回として完了印を付けると、その日の正しい回が止まるため
# - NOW_EPOCH（UNIX時刻）があれば、その時刻を今として扱う（テスト用）
set -eu
PHASE="${1:-}"; D="${2:-}"; SCHED="${3:-}"
now() { if [ -n "${NOW_EPOCH:-}" ]; then TZ=Asia/Tokyo date -d "@$NOW_EPOCH" "$@"; else TZ=Asia/Tokyo date "$@"; fi; }
if [ -z "$PHASE" ]; then
  case "$SCHED" in
    "10 22 * * *"|"50 22 * * *") PHASE=morn ;;
    "40 3 * * *"|"20 4 * * *")   PHASE=noon ;;
    "20 9 * * *"|"0 10 * * *")   PHASE=eve ;;
    "50 13 * * *"|"30 14 * * *") PHASE=night ;;
    *) echo "::error::どの回か決められない（schedule: ${SCHED:-なし}）" >&2; exit 1 ;;
  esac
fi
case "$PHASE" in
  morn|noon|eve|night) ;;
  *) echo "::error::phase は morn / noon / eve / night のどれか（指定: $PHASE）" >&2; exit 1 ;;
esac
if [ -z "$D" ] && [ -n "$SCHED" ]; then
  EPOCH="${NOW_EPOCH:-$(date +%s)}"
  read -r MIN HR _ <<< "$SCHED"
  SLOT=$(date -u -d "$(date -u -d "@$EPOCH" +%F) $HR:$MIN" +%s)
  if [ "$SLOT" -gt "$EPOCH" ]; then SLOT=$((SLOT - 86400)); fi
  D=$(TZ=Asia/Tokyo date -d "@$SLOT" +%Y%m%d)
fi
if [ -z "$D" ]; then
  D=$(now +%Y%m%d)
  if [ "$PHASE" = night ] && [ "$(now +%-H)" -lt 6 ]; then
    D=$(TZ=Asia/Tokyo date -d "$D -1 day" +%Y%m%d)
  fi
fi
if ! [[ "$D" =~ ^[0-9]{8}$ ]] || [ "$(date -d "$D" +%Y%m%d 2>/dev/null)" != "$D" ]; then
  echo "::error::日付は YYYYMMDD の実在する日（指定: $D）" >&2; exit 1
fi
echo "phase=$PHASE"
echo "date=$D"
