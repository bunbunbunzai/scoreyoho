# AI vs あなた Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 読者が試合ページで点差の16通りから1つ選び、試合後にAIの◎と答え合わせし、月間の回収率ランキングで競えるようにする。

**Architecture:** サーバーは Cloudflare Workers `scoreyoho-league`＋Durable Object 1つ（SQLite）。keiba-ai の `league/` と同じ形を scoreyoho の `league/` に作る。サイト（GitHub Pages）は試合ごとのデータ `/vsgame/` を毎回のビルドで書き、サーバーは10分おきにそれを読んで採点する。画面は素の JavaScript（`site/assets/vs.js`）で、サーバーの URL（`VS_API`）が空なら何も出さない。

**Tech Stack:** JavaScript（Workers・Node 22 の `node:test` と `node:sqlite`）、wrangler 4、Python 3.12（site/build.py）、pytest、Playwright（手元の通しの確認だけ）。

**Spec:** `docs/superpowers/specs/2026-12-04-ai-vs-anata-design.md`

## Global Constraints

- 読者向けの文は だ・である。見出し・本文の言葉は「予報」。ヘッダーに商品名（WINNER・toto・BIG・DUNK・スポーツくじ）を出さない。
- 1回200円（STAKE = 200）。順位の対象は月10試合以上（MIN_GAMES = 10）。称号は1〜3位、今月は「暫定」。
- 採点は scraper/score.py と同じ：当せんは番号が当たれば払戻・違えば0円、特払はどの番号でも特払の額、不成立と結果待ちは数えない。
- AIとの対戦：当せん・特払の試合で、実際の点差と帯の近さ（帯の中なら0、外なら近い端までの点数、「30点差以上」は上に端なし）を比べ、近いほうの勝ち、同じなら引き分け。AIの◎が無い試合は対戦に数えない。
- 名前：2〜12文字（NFKC・前後の空白を除いて数える）。`< > & " ' \ /`・制御文字・URL（`http:` `https:` `www.`）は不可。「AI」「スコア予報」「運営」「管理者」「admin」は不可。重複不可（NFKC・小文字・空白除去で同じなら同じ名前）。
- 締切：`/vsgame/` の `deadline` とサーバーの時刻で判断（今 ≥ 締切なら拒否）。締切前は本人の選択だけを返す。
- 月は試合の日付（日本時間）。月は翌月4日0時（日本時間）に締め、順位を保存して確定。確定後は読み直さない。
- 受け付ける相手（CORS）：`https://www.scoreyoho.com` と、手元の確認用の `http://localhost:*`・`http://127.0.0.1:*`。
- 回数の制限：登録は同じ IP から1時間に5回まで（IP は保存しない。ハッシュだけを1時間だけ持つ）。選択は1人1分に30回まで、全体で1分に300回まで。
- `/vsgame/` に入れる結果は、採点に要る `status`・`win_no`・`payout_yen`・`margin`・`est` だけ。オッズ・投票率は入れない。
- `VS_API` が空のときは、サイトに部品・ページ・入口・vs.js を一切出さない（`/vsgame/` のデータは出す。公開前の確認でサーバーが読むため）。
- ゲームの画面（試合ページの「AI vs あなた」の節と `/vs/`）に、くじの購入のリンクを置かない。射幸心をあおる言い方（「稼げる」「必勝」など）を使わない。

## Review Focus

1. くじの結果が数日後に直った（版が変わった）→ その日だけ読み直し、二重に数えずに採点が直る（Task 2 `sync re-reads only changed days and re-scores without doubling`）。
2. 月末の試合が翌月に採点される・翌月4日0時に締める・締めた後の訂正は反映しない（Task 2 `month closes on the 4th and is frozen`）。
3. サイトの読み込みに失敗した日 → 版を進めず、次の定時実行で読み直す（Task 2 `failed load keeps the old version`）。
4. 締切ちょうどの選択は拒否（Task 2 `pick at the deadline is refused`）。
5. 名前は画面に textContent でだけ入れる（innerHTML を使わない）。Task 5 のテスト `test_vs_js_never_uses_innerhtml` で vs.js に `innerHTML` が無いことを確かめる。

---

### Task 1: 採点とランキングのルール（league/src/rules.js）

**Files:**
- Create: `league/package.json`（`{"type":"module","private":true,"scripts":{"test":"node --no-warnings --test test/*.test.mjs"},"devDependencies":{"wrangler":"^4.171.0"}}`）、`league/.gitignore`（`node_modules/`・`.wrangler/`・`.dev.vars`）、`league/src/rules.js`
- Test: `league/test/rules.test.mjs`

**Interfaces:**
- Produces（すべて純粋関数）：
  - `STAKE = 200`、`MIN_GAMES = 10`、`BANDS`：`[{no, side: "home"|"away", lo, hi|null}]` 16件（basket_options.json と同じ）
  - `distance(no: number, margin: number) -> number`（margin はホームから見た点差）
  - `stakeReturn(result: {status, win_no, payout_yen} | null, no: number) -> [stake, ret] | null`
  - `versus(result: {status, margin} | null, mine: number, ai: number | null) -> "win" | "lose" | "draw" | null`
  - `checkName(raw: string) -> {name, key}`（不正なら `RuleError(400, 文)` を投げる。`RuleError` も export）
  - `nameKey(name: string) -> string`
  - `rankRows(rows: [{name, games, hits, stake, ret, w, l, d}], minGames = MIN_GAMES) -> [{rank, title, name, roi, games, hits, w, l, d}]`（対象外は除く。roi は ret/stake。同じ roi は同じ順位。並びは roi 降順→games 降順→name 昇順。title は rank 1〜3 なら "1位"〜"3位"、ほかは ""）
  - `monthOf(date: "YYYYMMDD") -> "YYYYMM"`、`closeAt(month: "YYYYMM") -> epoch ms`（翌月4日0時 JST）

- [ ] **Step 1: 失敗するテストを書く**

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as R from "../src/rules.js";

test("bands match the site's basket_options.json", () => {
  const site = JSON.parse(readFileSync(new URL("../../data/winner/basket_options.json", import.meta.url)));
  assert.deepEqual(R.BANDS.map(b => [b.no, b.side, b.lo, b.hi]), site.map(o => [o.no, o.side, o.lo, o.hi]));
});
test("distance: inside is 0, outside is points to the nearest edge", () => {
  assert.equal(R.distance(4, 12), 0);   // ホーム10〜14、実際ホーム12点差
  assert.equal(R.distance(2, 12), 6);   // ホーム4〜6
  assert.equal(R.distance(9, 12), 13);  // アウェイ1〜3（-3〜-1）
  assert.equal(R.distance(8, 45), 0);   // ホーム30点差以上
  assert.equal(R.distance(16, 12), 42); // アウェイ30点差以上（-∞〜-30）
});
test("stakeReturn follows the site's scoring", () => {
  assert.deepEqual(R.stakeReturn({ status: "当せん", win_no: 4, payout_yen: 940 }, 4), [200, 940]);
  assert.deepEqual(R.stakeReturn({ status: "当せん", win_no: 4, payout_yen: 940 }, 5), [200, 0]);
  assert.deepEqual(R.stakeReturn({ status: "特払", win_no: null, payout_yen: 160 }, 7), [200, 160]);
  assert.equal(R.stakeReturn({ status: "不成立" }, 4), null);
  assert.equal(R.stakeReturn(null, 4), null);
});
test("versus: closer pick wins, same distance draws, no AI or no result is not counted", () => {
  const r = { status: "当せん", margin: 12 };
  assert.equal(R.versus(r, 4, 2), "win");
  assert.equal(R.versus(r, 9, 2), "lose");
  assert.equal(R.versus(r, 4, 4), "draw");
  assert.equal(R.versus(r, 4, null), null);
  assert.equal(R.versus({ status: "不成立", margin: null }, 4, 2), null);
});
test("names: length, symbols, URLs, reserved, width-insensitive key", () => {
  assert.equal(R.checkName("  ｽｺｱ太郎 ").name, "スコア太郎");
  for (const bad of ["あ", "あいうえおかきくけこさしす", "<b>x</b>", "http://x", "www.abc", "AI", "ａｄｍｉｎ", "スコア予報"])
    assert.throws(() => R.checkName(bad), e => e instanceof R.RuleError && e.status === 400);
  assert.equal(R.nameKey("Ｓｃｏｒｅ Ｋｉｎｇ"), R.nameKey("scoreking"));
});
test("rankRows: min games, ties share a rank, titles", () => {
  const row = (name, games, ret) => ({ name, games, hits: 1, stake: games * 200, ret, w: 0, l: 0, d: 0 });
  const out = R.rankRows([row("A", 10, 4000), row("B", 10, 4000), row("C", 12, 1000), row("D", 9, 99999)]);
  assert.deepEqual(out.map(r => [r.name, r.rank, r.title]), [["A", 1, "1位"], ["B", 1, "1位"], ["C", 3, "3位"]]);
  assert.equal(out[0].roi, 2);
});
test("months close on the 4th 00:00 JST of the next month", () => {
  assert.equal(R.monthOf("20261231"), "202612");
  assert.equal(R.closeAt("202612"), Date.parse("2027-01-04T00:00:00+09:00"));
});
```

- [ ] **Step 2: 失敗を確かめる** — Run: `cd league && node --no-warnings --test test/rules.test.mjs` / Expected: FAIL（`../src/rules.js` が無い）
- [ ] **Step 3: `league/src/rules.js` を作る**（上の Interfaces どおり。BANDS は定数で持つ）
- [ ] **Step 4: 通ることを確かめる** — 同じコマンド / Expected: PASS
- [ ] **Step 5: Commit** — `git add league && /home/claude/gc "AI vs あなた：採点とランキングのルール"`

### Task 2: 記録と採点（league/src/store.js）

**Files:**
- Create: `league/src/store.js`
- Test: `league/test/store.test.mjs`（`node:sqlite` の `DatabaseSync(":memory:")` を DO の `sql.exec(q, ...b).toArray()` の形に包む。包み方は keiba-ai の `league/test/versus.test.mjs` の `make()` と同じ）

**Interfaces:**
- Consumes：Task 1 の rules.js すべて
- Produces：`export class League`、`export { RuleError as LeagueError }`
  - `constructor(sql, now = () => Date.now(), load = async (path) => null, tx = fn => fn())`（`load("/vsgame/index.json")`・`load("/vsgame/20261205.json")` はサイトの JSON か null）
  - `async register(ip: string) -> {token}`（429：同じ IP から1時間に6回目）
  - `async auth(token) -> uid`（401：無い・知らないトークン。トークンは SHA-256 のハッシュだけを保存）
  - `setName(uid, name) -> {name}`（409：他人と同じ名前）
  - `async pick(uid, date, gid, no) -> {gid, no, deadline}`（400：名前が無い・番号が1〜16でない、404：その日のデータに無い試合、409：締切を過ぎた、429：1分に31回目）
  - `myPick(uid, gid) -> {gid, no: number|null, graded: null | {stake, ret, hit: bool, vs: "win"|"lose"|"draw"|null}}`
  - `me(uid, month) -> {name, month, games, hits, stake, ret, roi, w, l, d, recent: [{date, gid, home, away, no, ai, status, hit, ret, vs}]}`（recent は新しい順10件。結果待ちも含む）
  - `board(month) -> {month, final: bool, min_games, players, ai: {games, stake, ret, roi}, rows: rankRows(...)}`
  - `async sync() -> {read: [date], closed: [month]}`
  - `removePlayer(name) -> {removed: true}`（404：いない名前。確定済みの月の保存した順位からもその行を消す）
- テーブル（作る側で名前を変えてよい）：users・players・games（gid, date, sport, league, home, away, deadline, ai, status, win_no, payout, margin, est）・days（date, version）・picks（user_id, gid, date, no, updated_at）・months（month, closed_at, board）・limits

- [ ] **Step 1: 失敗するテストを書く** — テスト名と確かめること：
  - `register, name and auth`：登録→トークンで uid が引ける／知らないトークンは401／名前の重複（全角・半角違い）は409／自分の名前は変えられる
  - `register is limited per IP per hour`：同じ IP の6回目は429、1時間たつと（時計を進めて）通る、別の IP は通る
  - `pick before the deadline, change it, and refuse after`：締切前は選べて変えられる（2回目の番号が残る）／`pick at the deadline is refused`（今＝締切で409）／番号0と17は400／データに無い gid は404／名前が無いと400
  - `picks are limited to 30 per minute per player`
  - `sync re-reads only changed days and re-scores without doubling`：index の版が同じ日は load しない／結果が入った版で採点される／同じ版でもう一度 sync しても数字が変わらない／払戻が直った版（推定→公式）で ret が直る
  - `failed load keeps the old version`：その日の load が null なら版を進めず、次の sync で読む
  - `me and board numbers`：架空の10試合で、回収率・的中数・AIとの対戦（勝ち・負け・引き分け）・AIの◎の回収率が手計算と合う。9試合の人は rows に出ない（me には出る）。特払・不成立・結果待ちの扱いが Global Constraints どおり
  - `month closes on the 4th and is frozen`：翌月3日23:59は final=false、4日0:00の sync で final=true になり保存した順位を返す。その後に結果が直った版が来ても順位は変わらない
  - `before the deadline only your own pick is visible`：board と me は他人の未確定の選択を出さない（board は採点済みだけで数える）
  - `removePlayer drops the player everywhere`：選択・名前・確定済みの月の行から消える
- [ ] **Step 2: 失敗を確かめる** — Run: `cd league && node --no-warnings --test test/store.test.mjs` / Expected: FAIL（`../src/store.js` が無い）
- [ ] **Step 3: `league/src/store.js` を作る** — 採点は保存した games と picks から SQL で毎回数える（月の数字は小さい）。ボードは「月＋データの版」をキーに60秒だけメモリに持つ。締切の判断は `load` で読んだその日のデータの `deadline`（60秒だけメモリに持つ）。IP は `sha256(ip + その時間の区切り)` だけを1時間持つ。
- [ ] **Step 4: 通ることを確かめる** — Run: `cd league && npm test` / Expected: 全部 PASS
- [ ] **Step 5: Commit** — `git add league && /home/claude/gc "AI vs あなた：記録と採点"`

### Task 3: Worker・配備の設定・HTTP の通しテスト

**Files:**
- Create: `league/src/index.js`、`league/wrangler.toml`、`league/test/api.e2e.mjs`、`league/README.md`（短い説明と、鍵・配備・`VS_API` の手順）、`.github/workflows/league.yml`

**Interfaces:**
- Consumes：Task 2 の `League`
- Produces（サイトの vs.js が使う。JSON の本体は `{ok: true, ...}` か `{ok: false, error}`、トークンは `Authorization: Bearer`）：
  - `POST /api/register` → `{token}`
  - `POST /api/name` `{name}` → `{name}`
  - `POST /api/pick` `{date, gid, no}` → `{gid, no, deadline}`
  - `GET /api/pick?gid=` → `myPick`
  - `GET /api/me?month=YYYYMM` → `me`
  - `GET /api/board?month=YYYYMM` → `board`（トークン不要）
  - `POST /api/admin/remove` `{name}`（`ADMIN_TOKEN` のときだけ）
- wrangler.toml：`name = "scoreyoho-league"`、`main = "src/index.js"`、`compatibility_date = "2025-10-01"`、Durable Object `LEAGUE` → `LeagueDO`（`new_sqlite_classes`）、vars `SITE_ORIGIN = "https://www.scoreyoho.com"`・`DATA_ORIGIN = "https://www.scoreyoho.com"`、`[triggers] crons = ["*/10 * * * *"]`、秘密は `ADMIN_TOKEN`（wrangler secret）
- `load(path)` は `${DATA_ORIGIN}${path}?t=<分>` を10秒で打ち切って読む（配信の古い内容を避ける。keiba-ai の index.js と同じ）

- [ ] **Step 1: 失敗するテストを書く** — `league/test/api.e2e.mjs`：自分で `127.0.0.1:8790` に架空の `/vsgame/index.json`・`/vsgame/<日付>.json` を返す小さな HTTP サーバーを立て、`npx wrangler dev --local --port 8787 --test-scheduled --var DATA_ORIGIN:http://127.0.0.1:8790` を子プロセスで起こし（`.dev.vars` に `ADMIN_TOKEN=test-admin`）、確かめる：
  - `Origin: https://www.scoreyoho.com` と `http://localhost:5173` には CORS の許可が返り、`https://evil.example` には返らない
  - 登録→名前→締切前の試合を選ぶ→変える→締切を過ぎた試合は409
  - 架空のデータを結果入りの版に替えて `GET /__scheduled?cron=*/10+*+*+*+*` → `/api/me` と `/api/board` の数字が合う
  - `/api/admin/remove` はトークン無しで403、`ADMIN_TOKEN` で消える
  - 終わったら子プロセスとサーバーを止める
- [ ] **Step 2: 失敗を確かめる** — Run: `cd league && npm install --no-audit --no-fund && node test/api.e2e.mjs` / Expected: FAIL（index.js・wrangler.toml が無い）
- [ ] **Step 3: index.js と wrangler.toml を作る** — 形は keiba-ai の `league/src/index.js`（ROUTES の表、`readPost` の大きさの上限16KB、`safeEqual`、DO 1つ `idFromName("league")`、`scheduled` から `sync`）にならう。
- [ ] **Step 4: 通ることを確かめる** — 同じコマンド / Expected: 全部の確認が OK と出て終了コード0
- [ ] **Step 5: league.yml を作る** — keiba-ai の `league.yml` と同じ形：push（`league/**`・`.github/workflows/league.yml`）で `npm ci`・`npm test`・`node test/api.e2e.mjs`。手動実行で `deploy=yes` のときだけ `cloudflare/wrangler-action@v3` で配備（`CLOUDFLARE_API_TOKEN`・`CLOUDFLARE_ACCOUNT_ID`、秘密 `ADMIN_TOKEN` ← `secrets.LEAGUE_ADMIN_TOKEN`）。`npm install` で package-lock.json を作ってコミットする。
- [ ] **Step 6: Commit** — `git add league .github/workflows/league.yml && /home/claude/gc "AI vs あなた：サーバーの入口と配備の設定"`

### Task 4: サイトが公開するデータ（/vsgame/）

**Files:**
- Modify: `site/build.py`（`vsgame_day`・`build_vsgame` を足し、`main` から呼ぶ）
- Test: `tests/test_site.py`

**Interfaces:**
- Produces：
  - `build.vsgame_day(date: str, data: dict) -> dict`（`{"date", "games": {gid: {"sport": "basket", "league", "home", "away", "deadline", "ai", "result"}}}`。対象は予報のある試合だけ。`ai` は予報の◎。`result` は台帳の行が無ければ null、あれば `{"status", "win_no", "payout_yen", "margin", "est"}`（不成立は status 以外 null。margin は home_score − away_score）
  - `build.build_vsgame(data: dict) -> None`：今の日本時間の月と前の月の日付で、予報のある試合がある日だけ `/vsgame/<日付>.json` を書き、`/vsgame/index.json` に `{"days": {日付: 版}}`（版は日のファイルの中身の sha256 の先頭12文字）
- サイトマップと feed に `/vsgame/` を入れない

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_vsgame_day_file(site):                     # fixtures：12/4 は 0440-51（当せん）・0440-52（不成立）・0440-53（予報なし）
    d = json.loads((site / "vsgame/20261204.json").read_text())
    g = d["games"]
    assert set(g) == {"0440-51", "0440-52"} and d["date"] == "20261204"
    assert g["0440-51"]["ai"] == 1 and g["0440-51"]["sport"] == "basket" and g["0440-51"]["deadline"] == "2026-12-04T18:55:00+09:00"
    assert g["0440-51"]["result"] == {"status": "当せん", "win_no": 1, "payout_yen": 1040, "margin": 2, "est": 0}
    assert g["0440-52"]["result"]["status"] == "不成立" and g["0440-52"]["result"]["win_no"] is None


def test_vsgame_index_and_no_odds(site):
    idx = json.loads((site / "vsgame/index.json").read_text())["days"]
    assert set(idx) == {"20261204", "20261205"} and all(len(v) == 12 for v in idx.values())
    t = (site / "vsgame/20261204.json").read_text()
    assert "26.1" not in t and "投票" not in t and "odds" not in t
    assert "/vsgame/" not in (site / "sitemap.xml").read_text()
```

- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_site.py -q -k vsgame` / Expected: FAIL（ファイルが無い）
- [ ] **Step 3: 作る**（`VS_API` が空でも書く）
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest -q` / Expected: 全部 PASS
- [ ] **Step 5: Commit** — `git add site tests && /home/claude/gc "AI vs あなた：試合と結果のデータ（/vsgame/）"`

### Task 5: 画面（試合ページの部品・/vs/・入口）

**Files:**
- Modify: `site/config.py`（`VS_API`）、`site/build.py`（`vs_section`・`build_vs`・ナビ・トップの入口・プライバシーの1節・vs.js の読み込み）、`site/assets/style.css`、`.github/workflows/pages.yml`（`VS_API: ${{ vars.VS_API }}`）
- Create: `site/assets/vs.js`
- Test: `tests/test_site.py`（`VS_API` を入れて作る fixture `site_vs` を足す）

**Interfaces:**
- Consumes：Task 3 の API、Task 4 の `/vsgame/`
- Produces：
  - `config.VS_API`：環境変数 `VS_API`。`https://` か `http://localhost`・`http://127.0.0.1` で始まるときだけ使い、ほかは空にして警告を出す
  - `build.vs_section(g: dict, pred: dict, options: list[dict]) -> str`：`VS_API` が空なら ""。`<section class="sec vs" id="vs" data-vs-game data-api data-date data-gid data-deadline data-ai>`。見出し「AI vs あなた」。16個の `<button type="button" class="vs-b h|a" data-no>`：左から 8,7,…,1（ホーム）、9,10,…,16（アウェイ）。AIの◎のボタンに class `ai` と「AI◎」。`aria-label` は帯の名前（例「島根勝利10～14点差」）。メッセージは `<p class="vs-msg" aria-live="polite">`。`/vs/` へのリンク
  - `build.build_vs() -> None`：`/vs/`。ルール（設計 6.3 の文）、「無料で、賞品はない。実際のくじの購入とは関係ない」「ブラウザのデータを消すと、別の参加者になる」、今月・先月のランキングと自分の成績の入れ物（`data-vs-board`・`data-vs-me`）
  - 試合ページの「スコア予報」の節の直後に `vs_section`。ナビに `<a href="/vs/">AI vs あなた</a>`、トップのリードの後ろに入口「AIと点差で勝負する（無料・登録なし）」、プライバシーのページに「AI vs あなた」で扱う情報（名前とブラウザに保存する合言葉だけ。メールは取らない。IP は回数の制限に一時的に使うだけ）。どれも `VS_API` があるときだけ
  - `vs.js`：トークンは localStorage の `vs_token`。初めて選ぶ人には名前の入力欄を出し、`/api/register`→`/api/name`→`/api/pick` の順。読み込み時に `/api/pick?gid=` で自分の選択と採点結果を出す（「あなたの◎：…（締切 18:55 まで変えられる）」「的中（払戻 1,040円）／外れ」「AIとの勝負：勝ち／負け／引き分け」）。締切を過ぎたらボタンを使えなくする。`/vs/` では今月・先月の `/api/board` と、トークンがあれば `/api/me` を表にする（今月は「暫定」）。サーバーに届かないときは「いまは選べない（時間をおいてもう一度）」。文字は textContent でだけ入れる

- [ ] **Step 1: 失敗するテストを書く** — テスト名と確かめること：
  - `test_vs_absent_without_api(site)`：どの HTML にも `vs.js`・`data-vs-game`・`href="/vs/"` が無く、`/vs/` が無い
  - `test_game_page_has_vs_section(site_vs)`：0440-51 の `data-vs-game` の節に `data-no` が 8,7,6,5,4,3,2,1,9,…,16 の順で16個、`data-no="1"` のボタンに class `ai`、`data-deadline="2026-12-04T18:55:00+09:00"`・`data-date="20261204"`・`data-gid="0440-51"`
  - `test_vs_page_and_entries(site_vs)`：`/vs/index.html` に「1回200円」「月10試合以上」「近いほうの勝ち」「賞品はない」、トップに「AIと点差で勝負する（無料・登録なし）」、ナビに `/vs/`、プライバシーに「AI vs あなた」
  - `test_vs_api_must_be_https(monkeypatch)`：`https://x.workers.dev` と `http://127.0.0.1:8787` は使い、`http://evil.example` と `javascript:x` は空
  - `test_vs_js_never_uses_innerhtml`：`site/assets/vs.js` に `innerHTML` が無い
- [ ] **Step 2: 失敗を確かめる** — Run: `python -m pytest tests/test_site.py -q -k vs_` / Expected: FAIL
- [ ] **Step 3: 作る**（見た目はいまのサイトの色にそろえる：ホームのボタンは空色、アウェイは橙、選んだボタンは塗りつぶし、AIの◎は小さな「AI◎」）
- [ ] **Step 4: 通ることを確かめる** — Run: `python -m pytest -q && python tests/site_smoke.py _site`（`SITE_OUT=_site python site/build.py` のあと）/ Expected: 全部 PASS、点検は問題なし
- [ ] **Step 5: Commit** — `git add site tests .github/workflows/pages.yml && /home/claude/gc "AI vs あなた：試合ページの部品・ランキングのページ・入口"`

### Task 6: 手元での通しの確認（サイトとサーバーをつなぐ）

**Files:**
- Create: `league/test/ui_walkthrough.py`（手元だけで動かす Playwright の確認。CI では動かさない）

- [ ] **Step 1: 確認の台本を書く** — 架空のデータ（締切が数時間後の試合1つ・締切を過ぎた試合1つ）で作ったサイトを `127.0.0.1:8765` で配り、`wrangler dev`（`DATA_ORIGIN=http://127.0.0.1:8765`）につないで、ブラウザで：名前の入力→選ぶ→変える→再読み込みで選択が残る→締切を過ぎた試合はボタンが使えない→データを結果入りにして定時実行→試合ページに「的中」か「外れ」と「AIとの勝負」→`/vs/` に自分の成績。375px と 900px で画面を撮る
- [ ] **Step 2: 動かす** — Run: `python league/test/ui_walkthrough.py` / Expected: 各段階が OK、画面の写真が `/home/claude/shots/vs-*.png` にできる（写真を見て、崩れが無いことを確かめる）
- [ ] **Step 3: Commit** — `git add league/test/ui_walkthrough.py && /home/claude/gc "AI vs あなた：手元での通しの確認"`

## 実装のあと（この計画の外。最終レビューのあとに行う）

1. ユーザーが scoreyoho の GitHub Secrets に `CLOUDFLARE_API_TOKEN`・`CLOUDFLARE_ACCOUNT_ID`・`LEAGUE_ADMIN_TOKEN` を登録する。
2. Actions →「league」→ Run workflow（deploy=yes）で配備し、出てきた URL を控える（この時点では `VS_API` は空のまま）。
3. 手元で `VS_API=<本番の URL>` のサイトを作り、本番のサーバーで登録・選択・変更・締切後の拒否と、その夜の採点を確かめる。確かめた参加者は `/api/admin/remove` で消す。
4. repository variable `VS_API` を入れてサイトを作り直す（ここで一般公開。トップとヘッダーに入口が出る）。
