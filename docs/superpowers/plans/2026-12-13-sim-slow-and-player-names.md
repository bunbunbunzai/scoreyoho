# シミュレーションの「ゆっくり」と選手名 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 試合シミュレーション（バスケ・サッカー）に「ゆっくり（×0.5）」を足し、公式の出場記録から選んだ選手名を、実況・丸の下・選手の一覧に出す。

**Architecture:** 速さは各 JS の `S.speed` に 0.5 を足すだけ。選手は、新しい `scraper/players.py` が試合ごとの出場記録を `data/players/<sport>.json` にため（チームごとに直近5試合）、`site/` が試合ページの JSON に `players` を埋め込む。JS は、抽選とは別の乱数で「誰のプレーか」を決める（最終スコアの抽選は1ビットも変えない）。

**Tech Stack:** Python 3.12（requests・BeautifulSoup、pytest）、素の JavaScript（canvas、Node 22 の node:test）、GitHub Actions（公式サイトへの接続はここからだけ）、Playwright（tests/ui_*.py）。

**Spec:** docs/superpowers/specs/2026-12-13-sim-slow-and-player-names-design.md

## Global Constraints

- 出すのは選手名（文字）だけ。背番号・顔・ロゴ・ユニフォームは出さない。
- 警告・退場・オフサイド・交代・コーナー・フリーキックの実況には選手名を付けない（チーム名だけ）。
- 選手データが足りない試合では、作り物の名前を出さない。**両チームとも**そろったときだけ名前を出し、片方でも足りなければ、これまでと同じ表示（バイト単位で同じ実況）。
- 最終スコアの抽選を変えない。名前を決める乱数は `rng((seed ^ 0x5eed1e) >>> 0)` で別に作る。
- 取得は robots.txt を守り、1リクエスト10秒以上あける（`common.PoliteSession(10.0)`）。取った HTML はリポジトリに入れない（見本は `common.strip_page` を通す）。
- 文はだ・である調。誇大・断定の言葉（絶対・必ず・確実・儲か・鉄板・稼げる・必勝）を使わない。
- 注意書きの文（そのまま）：「選手名は登録選手から選んだもので、実際の出場やプレーを表すものではない。」
- ボタンの文字（そのまま）：「ゆっくり」。`data-act="slow"`、`aria-pressed`。速さは 0.5。
- 人数：バスケ5人、サッカー11人（GK 1人＋フィールド10人）。直近5試合で数える。

## Review Focus

1. 「ゆっくり」のあとに「×2」を押す・同じボタンを2回押す → 押したものだけが効き、2回目でふつう（1）に戻る。`aria-pressed` は3つのうち高々1つが true → Task 1。
2. 選手名に `"`・`</script>`・`<b>` が入る → ページが壊れず、文字のまま出る → Task 5。
3. 片方のチームだけ選手がそろう・今季の試合が3試合しかない → `players` を埋め込まず、これまでと同じ表示 → Task 3・5。
4. 外国籍の選手の登録名（「ジョシュ・ホーキンソン」「レオ セアラ」）と、同じチームに同じ名字が2人 → 名字が同じ2人は両方ともフルネームで出す → Task 3。
5. 公式のページの形が変わって0人しか読めない → その試合をためず、警告を出して終了コード1（daily.sh が知らせる）。古いデータは消さない → Task 4。

---

### Task 1: 「ゆっくり」のボタン（両方のシミュレーション）

**Files:**
- Modify: `site/assets/gamesim.js`（`mount` の `btn(...)` の並び・`setSpeed`・クリックの分岐）
- Modify: `site/assets/soccersim.js`（同じ場所）
- Modify: `site/build.py`・`site/soccer_pages.py`（`play_section` の説明文）
- Test: `tests/js/gamesim.test.mjs`、`tests/js/soccersim.test.mjs`、`tests/ui_gamesim.py`、`tests/ui_soccersim.py`

**Interfaces:**
- Produces: 両方の `api` に `nextSpeed(cur: number, pressed: number): number`（`cur === pressed ? 1 : pressed`）。`S.speed` は 0.5・1・2・4 のどれか。Task 6・7 は `S.speed < 1` を「ゆっくり」として読む。

- [ ] **Step 1: 落ちるテストを書く**（両方の .test.mjs に）

```js
test("nextSpeed：押したものだけが効き、同じものをもう一度でふつうに戻る", () => {
  assert.equal(sim.nextSpeed(1, 0.5), 0.5);
  assert.equal(sim.nextSpeed(0.5, 0.5), 1);
  assert.equal(sim.nextSpeed(0.5, 2), 2);
  assert.equal(sim.nextSpeed(4, 0.5), 0.5);
});
```

- [ ] **Step 2:** `node --test tests/js/*.test.mjs` → `nextSpeed is not a function` で落ちる。
- [ ] **Step 3: 実装。** `bSlow = btn("slow", "ゆっくり")` を `bX2` の左に置く。`setSpeed(v)` は `S.speed = nextSpeed(S.speed, v)` のあと、3つのボタンの `aria-pressed` を `S.speed === 0.5 / 2 / 4` で付け直す。「もう一度」では速さを保つ（いまの ×2・×4 と同じ扱い）。
- [ ] **Step 4: 説明文を直す。** サッカー：「90分を1分半ほどに縮めて見せる。」→「90分を1分半ほどに縮めて見せる（「ゆっくり」で約3分）。」。バスケの欄の説明にも「「ゆっくり」で約2分20秒」を同じ形で足す。
- [ ] **Step 5: 画面のテストを足す**（`tests/ui_gamesim.py`・`tests/ui_soccersim.py`。いまある ×2 の確かめ方にならう）：「ゆっくり」を押す → `aria-pressed="true"`、×2 は false。×2 を押す → ゆっくりが false。同じ実時間で進む試合時計が、ふつうの半分±20%。
- [ ] **Step 6:** `python -m pytest -q` と、ui の2本 → 全部通る。
- [ ] **Step 7: Commit** `sim: 「ゆっくり」（×0.5）を足す`

### Task 2: 出場記録の見本を取る（Actions で。ここで取得先を決める）

**Files:**
- Modify: `scraper/capture.py`（`players()` を足し、`main` から呼ぶ）
- Create（Actions が保存）: `tests/fixtures/raw/bleague_box.html`、`tests/fixtures/raw/jleague_list.html`、`tests/fixtures/raw/jleague_match.html`

この作業環境から公式サイトには届かない。ブランチを push し、`gh workflow run capture.yml --ref <branch>` で動かして、保存された見本を pull する。

- [ ] **Step 1: `players()` を書く。** 保存するもの：
  - Bリーグ：`https://www.bleague.jp/game_detail/?ScheduleKey={key}&tab=4`（key は `data/bleague/2026/premier.json` の FINAL のうち最新）。2026-12-13 に外から見た限り、この HTML に選手の表は入っていない（あとから読み込む形）。HTML の中の script を保存前に走査し、`ScheduleKey`・`boxscore`・`api`・`.json` を含む URL を全部 print する。見つかった URL も1つずつ取って `bleague_box_<n>.txt` に保存する。
  - Jリーグ：`https://www.jleague.jp/match/`（日程・結果の入口）と、そこからリンクされた終了済みの試合ページ1つ（メンバーの出ているタブがあればその URL も）。robots.txt は `/match/*/201*` などを禁じているだけ（2026-12-13 確認）。
- [ ] **Step 2:** Actions で動かし、見本を pull する。
- [ ] **Step 3: 見本を読んで、取得先を決める。** 計画のこの下に「決まったこと」を3行で書き足す（Bリーグの出場記録の URL と形、Jリーグの試合一覧の URL と試合ページの URL、先発・出場時間・ポジションの取り方）。
- [ ] **Step 4: 止まる条件。** どちらかの競技で、ふつうの GET で選手の出場記録が取れない（ログインが要る・robots.txt で禁じられている・ブラウザでしか出ない）ときは、その競技の Task 4 を作らず、ユーザーに知らせる。もう片方の競技は進める。
- [ ] **Step 5: Commit** `fixtures: 出場記録の見本`

**決まったこと（2026-12-13、Actions の実行 49111271474 ほか計7回（最後は 49113321897）で取った見本から）**

- **Jリーグ：ふつうの GET で取れる。** URL は `https://www.jleague.jp/match/<大会>/<年>/<試合番号>/`（例 `https://www.jleague.jp/match/j1/2026/121201/`）。一覧の入口は `https://www.jleague.jp/match/`（`jleague_list.html`。終了した試合に「試合終了」と点が出ていて、`<a href="/match/j1/2026/121201/">` で試合ページへ行く）。形は HTML。試合ページには `/match/j1/2026/121201/#lineup` へのタブリンクがあり、先発は同じ HTML の中に出る（別 URL を取る必要は、この見本ではなかった）。**先発**は「スターティングメンバー発表」（`id="starting-members"`）の `div.o-lineup-widget` にあり、見本ではホーム 11 人・アウェイ 11 人。1 人は `.o-lineup-widget__content__players__home-player__details`（アウェイは `away-player__details`）で、中の `...__position` に「GK 16」（ポジション 背番号）、`...__name` に「梅田 透吾」。見本（`jleague_match.html`）：`<p class="...home-player__details__position">GK 16</p><p class="...home-player__details__name">梅田 透吾</p>`。この見本の先発 22 人のポジションは GK・DF・MF・FW のどれかだった（1 試合分の見本からの観察）。**出場時間は無い**（見本に「交代」「出場時間」「ベンチ」の語は 0 回）。控え選手の一覧・交代の記録もこの 1 枚には見つからなかった。Task 4 のサッカーは、先発 11 人（GK 1＋フィールド 10）だけを使う形で進められる。
- **Bリーグ：ふつうの GET で取れる（1 試合につき 2〜3 回の GET）。ただしホストは www.bleague.jp ではなくリーグの S3。** `https://www.bleague.jp/game_detail/?ScheduleKey=<key>&tab=4`（`bleague_box.html`）のボックススコア欄は `id="boxscore"` の空の div で、表は JavaScript が組み立てる。その JS（`genius_game_new2208.js`、`bleague_box_source.txt` に手がかりだけ残した）が読むデータは、**`https://b-league.s3.amazonaws.com/web_json/v2_genius_contexts/<ScheduleKey>/<maxId>.json`**（2026-12-13 の実行 49113321897 で https の 200 を確認。JS 自身は `http://` で書いている。B.NEXT など一部の大会は `v1_contexts`、今回は試していない）。`<maxId>` は、ページに `_contexts_s3id[<key>]` があればそれ（実行 49113321897 では見つからなかった。取得時のログで観察したもので、script を除いた保存見本からは確かめられない）、無ければ `https://b-league.s3.amazonaws.com/web_json/v2_genius_contexts/<ScheduleKey>/latestid` の本文（実行 49113321897 のログで `142` と観察した）。見本 `bleague_box_data.json`（506645 長崎 92-88 滋賀。大きいので `_top_keys`・`HomeBoxscores`・`AwayBoxscores`・`Game`・`Summaries` のうち 1500 字未満の項目だけに絞ってある）：トップのキーは `PlayByPlays`・`HomeBoxscores`・`AwayBoxscores`・`Summaries`・`Game`。チーム側は `Game.HomeTeamNameJ`（長崎ヴェルカ、`HomeTeamID` 2488）と `Game.AwayTeamNameJ`（滋賀レイクス、698）で、選手の行（`Category` 1）の `TeamID`・`TeamNameJ` もこれと一致する（チーム合計の行 `Category` 3 は `TeamID` が `null`）。`HomeBoxscores`・`AwayBoxscores` は選手ごとの行が `PeriodCategory` ごとに並ぶ（`Category` 1 が選手の行、2・3 は空欄の行とチーム合計の行。`PeriodCategory` は 1〜4＝各クォーター、15・16＝前半・後半と思われる、18＝試合全体と思われる。後者2つは値からの推測）。試合全体の選手の行は `Category == 1 and PeriodCategory == 18` で、ホーム側 13 人（先発 5・DNP 3）、アウェイ側 11 人（先発 5・DNP 1）。項目名：選手名 `PlayerNameJ`（「ジャレル・ブラントリー」「森川 正明」。ローマ字は `PlayerNameE`）、背番号 `PlayerNo`、`PlayerID`、先発 `StartingFlg`（先発は `1`、そうでなければ `null`。ホーム 13 人中 5 人、アウェイ 11 人中 5 人が 1）、出場時間 `PlayTime`（`"MM:SS"` の文字列、例 `"29:18"`。出なかった選手は `"DNP"`。出た選手かどうかは `PlayTime != "DNP"` で見る）。`PlayingFlg` は出場の有無を表さない：見本では、出場時間のある選手のうちホーム 5 人・アウェイ 5 人も false で、「今コートにいるか」の旗に見える（この解釈は推測）ため使わない、得点 `Point`。**ポジションの項目は見本の行に無い**（表の見出しには「ポジション」があるが、データには入っていない。キーに position 系は 0 個）。スニペット（試合全体の 1 行、抜粋）：`{"TeamID": "2488", "TeamNameJ": "長崎ヴェルカ", "PlayerNo": "7", "PlayerNameJ": "ジャレル・ブラントリー", "StartingFlg": 1, "PlayTime": "29:18", "PeriodCategory": 18, "Point": 26}`。→ **選手名・先発・出場時間は取れる。ポジションは取れない。バスケの Task 4 は進められる（ポジションを使わない形で。チームごとに 5 人を選ぶ設計なら先発と出場時間で足りる）。** 確認していないこと：試合中・試合前の JSON の形、`v1_contexts` の形、S3 の利用条件（robots.txt に相当するものがあるか。今回の見本では GET は拒否されなかった）。

### Task 3: 選手の選び方（純粋な関数）

**Files:**
- Create: `scraper/players.py`
- Test: `tests/test_players.py`

**Interfaces:**
- Produces:
  - 保存の形 `data/players/<sport>.json`（sport は `basket`・`soccer`）：`{"teams": {チーム名: [{"key": str, "date": "YYYYMMDD", "players": [{"name": str, "st": bool, "sec": int, "pos": str}]}]}, "seen": [key…]}`。チームごとに日付の新しい順で5試合まで。`pos` はサッカーが `GK/DF/MF/FW`、バスケは空文字でよい。チーム名は `teams.norm` を通したくじの表記。
  - `add_game(store: dict, key: str, date: str, sides: dict[str, list[dict]]) -> None`（同じ key は2回入れない。6試合目からは古いものを落とす）
  - `lineup(games: list[dict], sport: str) -> list[dict]`：返すのは `[{"n": フルネーム, "s": 表示名, "pos": pos}]`。足りなければ `[]`。
  - `short_name(name: str) -> str`
  - `for_game(store: dict, home: str, away: str, sport: str) -> dict | None`：両方そろえば `{"home": […], "away": […]}`、片方でも `[]` なら `None`。

決めたこと：
- `lineup`：直近5試合（3試合未満なら `[]`）で、先発の回数の多い順 → 出場秒数の合計の多い順 → 名前の順。バスケは上から5人。サッカーは GK を1人、残りから10人選び、DF・MF・FW の順（同じ中では選んだ順）に並べ、GK を先頭に置く。GK が1人もいない・フィールドが10人に足りないときは `[]`。
- `short_name`：NFKC して前後の空白を除く。漢字かひらがなを含み、空白で区切られていれば最初の区切り（名字）。そうでなく「・」を含めば最後の区切り。どちらでもなければそのまま。
- `lineup` の中で、表示名が同じ選手が2人以上いたら、その選手たちの `s` はフルネーム（空白は除く）。

- [ ] **Step 1: 落ちるテストを書く**

```python
def test_short_name():
    assert players.short_name("比江島 慎") == "比江島"
    assert players.short_name("ジョシュ・ホーキンソン") == "ホーキンソン"
    assert players.short_name("レオ セアラ") == "レオ セアラ"
    assert players.short_name("　河村　勇輝 ") == "河村"

def test_lineup_basket_orders_by_starts_then_seconds(): ...   # 5試合・8人。先発4回の人が、先発3回で出場時間の長い人より前
def test_lineup_needs_three_games(): ...                       # 2試合なら []
def test_lineup_soccer_gk_first_then_df_mf_fw(): ...           # 11人、[0].pos == "GK"、残りの pos が DF…MF…FW の順
def test_lineup_soccer_without_gk_is_empty(): ...
def test_same_short_name_shows_full_names(): ...               # 「田中 大貴」「田中 力」→ s は「田中大貴」「田中力」
def test_add_game_keeps_five_newest_and_ignores_seen_key(): ...
def test_for_game_none_when_one_side_short(): ...
```

- [ ] **Step 2:** `python -m pytest tests/test_players.py -q` → import で落ちる。
- [ ] **Step 3:** 実装する。
- [ ] **Step 4:** 通ることを確かめる。
- [ ] **Step 5: Commit** `players: 出場記録から選手を選ぶ`

### Task 4: 出場記録の取得（競技ごと。Task 2 で取れると決まった競技だけ）

**Files:**
- Modify: `scraper/players.py`（解析と取得、`main`）
- Modify: `scripts/daily.sh`（`morn` と `night` の、結果の取得のあとに `run scraper/players.py --sport basket --max 12` と `--sport soccer --max 12`）
- Create: `.github/workflows/players.yml`（`workflow_dispatch`、入力 `sport`・`max`。最初のため込み用。保存と push は capture.yml と同じ形で `data/players` を対象に）
- Test: `tests/test_players.py`（Task 2 の見本を使う）

**Interfaces:**
- Consumes: Task 3 の `add_game`、`common.PoliteSession`・`common.load_json`・`common.save_json`、`teams.norm`。
- Produces:
  - `parse_bleague_box(text: str) -> dict[str, list[dict]]`（キーは `"home"`・`"away"`、値は `{"name","st","sec","pos"}` の並び）
  - `parse_jleague_list(html: str) -> list[dict]`（`{"key","date","home","away","url"}`、終了した試合だけ）
  - `parse_jleague_match(html: str) -> dict[str, list[dict]]`（先発は `st=True, sec=5400`、ベンチは入れない。交代の時刻が読めれば `sec` に反映、読めなければ先発 5400 のまま）
  - `main(argv) -> int`：`--sport basket|soccer --max N`。まだ `seen` に無い終了済みの試合を、日付の新しい順に N 試合まで取って `add_game`。1試合でも0人なら、その試合はためずに `::warning::` を出し、最後に1を返す。

バスケの対象の試合は `data/bleague/2026/{premier,one}.json` の `state == "FINAL"`（home・away はくじの表記と同じ）。サッカーは Jリーグの一覧から。

- [ ] **Step 1: 見本を使う落ちるテスト**：各解析器が、見本から両チームとも（バスケ5人以上の先発ちょうど5人／サッカー先発ちょうど11人・GK 1人）を返す。空の HTML では `{"home": [], "away": []}`。`main` は、取得を差し替えて（`monkeypatch`）、0人の試合をためずに1を返し、前からあるデータを残す。
- [ ] **Step 2:** 落ちることを確かめる。
- [ ] **Step 3:** 実装する（選ぶ場所は見本から決める）。
- [ ] **Step 4:** `python -m pytest -q` → 通る。
- [ ] **Step 5:** push して `gh workflow run players.yml -f sport=basket -f max=150`（約25分）、続けて soccer。`data/players/*.json` に、今季のチームの9割以上で5試合ぶん入ったことを確かめる。
- [ ] **Step 6: Commit** `players: 公式の出場記録を取る`

### Task 5: 試合ページへの埋め込み・注意書き・選手の一覧

**Files:**
- Modify: `site/build.py`（`play_data`・`play_section`、データの読み込み）
- Modify: `site/soccer_pages.py`（`play_data`・`play_section`）
- Modify: `site/assets/style.css`（`.play-roster`）
- Test: `tests/test_site.py`、`tests/test_site_soccer.py`

**Interfaces:**
- Consumes: `players.for_game(store, home, away, sport)`。
- Produces: 埋め込みの JSON に、そろったときだけ `"players": {"home": [{"n","s","pos"}…], "away": […]}`（無いときはキーごと無い）。`play_section` は、`players` があるときだけ、欄の説明に注意書きの文を足し、欄の最後に `<div class="play-roster">`（両チームの見出しと、フルネームの `<ul>`）を出す。

- [ ] **Step 1: 落ちるテスト**：そろった試合で JSON に `players`（バスケ5人ずつ、サッカー11人ずつ）と、注意書きの文・`play-roster` が出る。片方が足りない試合では `players`・注意書き・`play-roster` のどれも出ず、出力がこの変更の前と同じ。名前が `A"</script><b>x` の選手で、ページの `</script>` の数が増えず、一覧には `&lt;b&gt;` として出る。
- [ ] **Step 2:** 落ちることを確かめる。
- [ ] **Step 3:** 実装する。もとの説明文「丸は選手の位置のめやすで、実在の選手を表すものではない。」は、`players` があるとき「丸は選手の位置のめやす。」にする。
- [ ] **Step 4:** `python -m pytest -q`、`python tests/site_smoke.py` → 通る。
- [ ] **Step 5: Commit** `site: 試合ページに選手を埋め込む`

### Task 6: バスケのシミュレーションに名前を出す

**Files:**
- Modify: `site/assets/gamesim.js`
- Test: `tests/js/gamesim.test.mjs`、`tests/ui_gamesim.py`

**Interfaces:**
- Consumes: `D.players`（Task 5）、`S.speed`（Task 1）。
- Produces: `api.assignPlayers(game, seed) -> game`（得点のある各 event に `who: 0..4` を付ける。乱数は Global Constraints の別の種）。`commentary(game, names, players?)`（第3引数があるときだけ名前入り）。`courtFactory(box, names, players?)` と、その `setSlow(on: boolean)`。

決めたこと：
- 丸と選手の対応は固定（チームの i 番目の丸＝ `players[side][i]`）。得点した選手は、その攻撃のシュートを打つ丸（`layout(kind, i)` が選ぶシュート役）の番号。`assignPlayers` は同じ番号を `who` に入れる（乱数は、シュート役が決まらない得点＝フリースローだけに使う）。
- 実況：得点のチーム名のところを「チーム名・表示名」にする（例「神戸・◯◯が3点シュートで逆転。」）。「◯点連続」「リードが広がる」「試合終了」はチーム名のまま。
- 丸の下の名前：`players` があるとき、ゆっくりなら全員、それ以外はボールを持つ丸（いまの攻撃のシュート役）だけ。文字は 10px（幅 420px 未満は 9px）、色は `--ink`、丸の真下。下の端にかかる丸は上に出す。

- [ ] **Step 1: 落ちるテスト**

```js
test("assignPlayers：抽選した試合を変えない", () => {
  const a = sim.draw(P, 7), b = sim.assignPlayers(sim.draw(P, 7), 7);
  assert.deepEqual(b.final, a.final);
  assert.deepEqual(b.events.map(e => [e.t, e.team, e.pts, e.kind]), a.events.map(e => [e.t, e.team, e.pts, e.kind]));
  assert.ok(b.events.filter(e => e.pts > 0).every(e => Number.isInteger(e.who) && e.who >= 0 && e.who < 5));
});
test("commentary：players があると得点の文に「チーム名・表示名が」が入り、無ければ今までと同じ", ...);
test("commentary：連続得点・リード・試合終了の文には選手名が入らない", ...);
test("200試合で、得点した who が3種類以上", ...);
```

- [ ] **Step 2:** 落ちることを確かめる。
- [ ] **Step 3:** 実装する。`mount` は `D.players` があれば `start()` の中で `assignPlayers` を呼び、`setSpeed` のあとに `S.court.setSlow(S.speed < 1)`。
- [ ] **Step 4:** 画面のテスト（`tests/ui_gamesim.py`）：`players` つきの見本ページで、ゆっくりのとき canvas に名前が描かれる（`fillText` を数えるフックを `window.__simLabels` に置いて、10 と 1 を確かめる）。幅 375px のスクリーンショットを1枚保存して、目で読めることを確かめる。`prefers-reduced-motion` で「実況をすべて見る」に名前が入る。
- [ ] **Step 5:** `python -m pytest -q` → 通る。
- [ ] **Step 6: Commit** `gamesim: 選手名を実況とコートに出す`

### Task 7: サッカーのシミュレーションに名前を出す

**Files:**
- Modify: `site/assets/soccersim.js`
- Test: `tests/js/soccersim.test.mjs`、`tests/ui_soccersim.py`

**Interfaces:**
- Consumes: `D.players`、`S.speed`。
- Produces: `makeGame(D, seed, forced)` が、`D.players` があるとき、シュートの種類の event（`SHOT_TYPES[e.type] === 1`）に `who: 0..10` を付け、その `text` を名前入りにする。`Pitch(box, names, players?)` と `setSlow(on)`。

決めたこと：
- 誰のシュートか：別の種の乱数で、重みは FW 5・MF 3・DF 1・GK 0。
- 実況：シュートの文は「チーム名・表示名、…」、ゴールは「ゴール！チーム名・表示名が…」。画面の「ゴール！」の帯と、終わりの得点の一覧（`minuteLabel + チーム名`）にも表示名を足す。コーナー・フリーキック・オフサイド・警告・交代は変えない。
- 丸との対応：`players[side][0]`（GK）が `FORM[0]`、残りは `FORM` の x の小さい順に DF→MF→FW。
- 丸の下の名前：ゆっくりなら22人、それ以外はボールにいちばん近い、ボールを持つ側の1人。文字の大きさと色は Task 6 と同じ。

- [ ] **Step 1: 落ちるテスト**：`players` の有無で `final`・event の `t/type/side` が同じ。`who` が GK（0）にならない。コーナー・警告・交代の `text` に、どの選手の表示名も入らない。`players` が無いとき `text` がこの変更の前と同じ（いまあるテストがそのまま通る）。
- [ ] **Step 2:** 落ちることを確かめる。
- [ ] **Step 3:** 実装する。
- [ ] **Step 4:** 画面のテスト（Task 6 と同じ形で、22 と 1。375px のスクリーンショット）。
- [ ] **Step 5:** `python -m pytest -q` → 通る。
- [ ] **Step 6: Commit** `soccersim: 選手名を実況とピッチに出す`

### Task 8: 仕上げと公開

**Files:**
- Modify: `docs/superpowers/specs/2026-12-05-game-sim-design.md`・`2026-12-06-soccer-design.md`（「選手名は出さない」の行に「2026-12-13 に変更。…-sim-slow-and-player-names-design.md」と1行足す）
- Modify: `site/assets/soccersim.js` の先頭のコメント（「選手の名前…は出さない」）
- Modify: `/guide/` のよくある質問にシミュレーションの説明があれば、注意書きに合わせる（`site/entry_pages.py`）

- [ ] **Step 1:** 上の文を直す。
- [ ] **Step 2:** `python -m pytest -q`、`python tests/site_smoke.py`、ui の2本 → 全部通る。
- [ ] **Step 3:** 手元で作ったサイトで、選手のある試合・無い試合（バスケ・サッカー1つずつ）を、明るい画面・暗い画面・スマホの幅で見る。
- [ ] **Step 4:** main に入れて push（`scripts/push_retry.sh`）。公開のあと、本番の試合ページ2つで「ゆっくり」と名前を確かめる。
- [ ] **Step 5:** プロジェクトの資料に、進み具合を1つ書く。
