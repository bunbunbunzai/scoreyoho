#!/usr/bin/env bash
# 「AI vs あなた」の参加者を、選択ごと消す。GitHub の league-admin（手動実行）から動かす。
# 環境変数：NAME（消す参加者の名前。ランキングに出ている名前でよい）、TOKEN（Secrets の LEAGUE_ADMIN_TOKEN）、
#           API_INPUT（実行のときに入れたサーバーの URL）、VS_API（リポジトリの変数。API_INPUT が空のとき使う）
set -euo pipefail

api="${API_INPUT:-}"
api="${api%/}"
if [ -n "$api" ]; then
  # 手で入れる URL は、このサイトの Worker だけ（打ち間違いで合言葉をよそへ送らない）
  if ! [[ "$api" =~ ^https://scoreyoho-league\.[a-z0-9-]+\.workers\.dev$ ]]; then
    echo "サーバーの URL は https://scoreyoho-league.<名前>.workers.dev の形で入れる：$api" >&2
    exit 1
  fi
else
  api="${VS_API:-}"
  api="${api%/}"
  if ! [[ "$api" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$ ]]; then
    echo "サーバーの URL が無い（リポジトリの変数 VS_API を入れるか、実行のときに URL を入れる）" >&2
    exit 1
  fi
fi
[ -n "${TOKEN:-}" ] || { echo "Secrets に LEAGUE_ADMIN_TOKEN が無い" >&2; exit 1; }
[ -n "${NAME:-}" ] || { echo "消す参加者の名前が空" >&2; exit 1; }

body=$(jq -cn --arg name "$NAME" '{name: $name}')
# 合言葉はコマンドの引数に出さず、ヘッダーのファイルで渡す
curl -sS --fail-with-body --max-time 30 -X POST "$api/api/admin/remove" \
  -H "content-type: application/json" -H @<(printf 'Authorization: Bearer %s\n' "$TOKEN") \
  --data "$body"
echo
