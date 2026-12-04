# AI vs あなた（点差でAIと勝負・月間ランキング）

読者が試合ページで点差の16通りから1つ選び、試合後にAIの◎と答え合わせする。月ごとに、選んだ点差を1回200円で買ったとしたときの回収率で順位を出す（月10試合以上の人だけ）。設計は `docs/superpowers/specs/2026-12-04-ai-vs-anata-design.md`。

| 部分 | 場所 | 備考 |
|---|---|---|
| ルール | `src/rules.js` | 16通りの帯、採点（scraper/score.py と同じ）、AIとの対戦（実際の点差に近いほうの勝ち）、名前、順位、月の締め |
| 記録と採点 | `src/store.js` | Durable Object の SQLite。登録・名前・選択・自分の成績・ランキング・取り込み・月の締め・管理の削除 |
| API | `src/index.js` | `/api/register`・`/api/name`・`/api/pick`・`/api/me`・`/api/board`・`/api/admin/remove`。10分おきの定時実行で取り込み |
| データ | サイトの `/vsgame/index.json` と `/vsgame/<日付>.json` | site/build.py が毎回書く。サーバーはこれだけを読む（手入力なし） |
| テスト | `test/rules.test.mjs`・`test/store.test.mjs`（`npm test`）、`test/api.e2e.mjs`（手元の Workers で HTTP の通し） | |

## 配備と公開の手順

1. GitHub Secrets に `CLOUDFLARE_API_TOKEN`・`CLOUDFLARE_ACCOUNT_ID`（競馬と同じ値でよい）と `LEAGUE_ADMIN_TOKEN`（長いランダムな文字列）を登録する。
2. Actions →「league」→ Run workflow（deploy=`yes`）。出てきた `https://scoreyoho-league.<サブドメイン>.workers.dev` を控える。
3. Actions の **league-check** を手動実行して、本番のサーバーで登録・選択・締切後の拒否（mode=full）と、その夜の採点（夜の取得のあとに mode=read で AI の成績）を確かめる。確かめた参加者は、Actions の **league-admin** を手動実行して消す（名前と、公開前ならサーバーの URL を入れる。管理の合言葉は Secrets から読むので手で扱わない）。
4. GitHub の repository variable `VS_API` にその URL を入れ、サイトを作り直す（ここで一般公開。`VS_API` が空のあいだは、サイトにゲームを一切出さない）。
