# スコア予報 第1段階A（Bリーグの予報と成績のサイト） Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** WINNER対象のBリーグ（B.PREMIER・B.ONE）全試合について、締切前にAIのスコア予報（16通りの確率と◎〇▲）を出し、くじ結果から的中率・回収率を集計して、www.scoreyoho.com で自動で公開し続ける。

**Architecture:** keiba-ai と同じ流れ。GitHub Actions が公式から取得し、Claude の定期タスク（Opus）が予報を書く。間に合わない試合は Actions が API（Sonnet）で予備の予報を出す。確率・印・採点はプログラムが決め、site/build.py で静的サイトを作って Pages に公開する。AI が決めるのは「ホームから見た点差の見込み（mu）とばらつき（sigma）」だけで、16通りの確率・◎〇▲・自信度は forecast.py が正規分布から計算する（同じ入力なら同じ印になり、点検できる）。

**Tech Stack:** Python 3.12、requests・beautifulsoup4・pillow、pytest、GitHub Actions（Pages はワークフローで公開）、Claude の定期タスク、Anthropic API。

**Spec:** docs/superpowers/specs/2026-12-03-scoreyoho-design.md（設計書の第1段階のうち「予報・成績・サイト」。細部はこの計画で決めた）

## この計画の範囲

- 入れる：くじの対象試合と締切・選択肢・オッズの保存、Bリーグの試合結果、予報の材料と手順書、予備の予報、採点と台帳、サイト（トップ・試合・日付・答え合わせ・買い方別・説明ページ・サイトマップ・RSS・共有画像・IndexNow）、自動運用（取得・公開・失敗の通知・大きさの見張り）、公開の準備。
- 次の計画（第1段階B。この計画を作り終えてから書く）：速報（見張り役ジョブ・記事・公示・記録・公式発表）、Xへの投稿、記事数によるAI利用料の上限。
- 公示（けが人の登録・抹消）は第1段階Bで取り込む。それまでの予報の材料は、チームの試合結果だけ（PREDICT.md に書いて読者にも説明する）。
- 「試合終了から30分以内に結果と成績を更新」（設計書8.12）は、第1段階Bの見張り役ジョブで満たす。この計画では夜（22:50）と翌朝（7:10）に採点する。

## 調べて決めたこと（2026-12-03 に実物で確認）

- **くじの情報**（store.toto-dream.com。robots.txt は /knowledge/ 以外を許可）
  - ページは「入口で接続を作る → リンクを開く → `CC07Form` という自動送信フォームが出る → そのフォームを POST すると本当のページ」の順でしか見られない。入口：`https://store.toto-dream.com/dcs/subos/screen/pi31/spin049/PGSPIN04901InitWinnerTop.form`
  - バスケの販売中の一覧：`…/pi31/spin049/PGSPIN04901LnkChooseFromScheduleBasket.form`（行き先 `…/pi36/spin054/PGSPIN05401InitGameSchedule.form`）。試合ごとに `onclick="doFieldSetSubmitOnce('PGSPIN05401Form','fwdVictoryForecast','','52','0440')"`（52＝commodityId、0440＝holdCntId＝開催回）、チームの略称（`p#abbHmTeamNm` など）、チームの番号（`team_emb/basketball/323_emb_b.png` の 323）、試合開始、会場、締切（ネット決済は開始の10分前・コンビニ・売り場）、日付の見出し「試合開催日 12月4日（金）」、リーグの見出し「B.PREMIER」「B.ONE 第13節」。
  - 試合ページ：`…/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId=51&holdCntId=0440`（行き先 `…/pl33/spsl019/PGSPSL01901InitSelectBuyUnitKuji.form`）。正式なチーム名（「横浜ビー・コルセアーズ （ホーム）」）、16通りの選択肢とオッズ（「1 横浜BC VS 島根 横浜BC勝利1～3点差 6.3」…）、オッズの時刻（「2026年12月03日(木) 16時38分時点」。5分ごとに更新）、投票率（「横浜BC 勝利 44 % 島根 勝利 56 %」）、「開催回 第440回」。
  - 16通り：ホーム勝利・アウェイ勝利 × 点差 1～3・4～6・7～9・10～14・15～19・20～24・25～29・30点差以上（番号1〜8がホーム、9〜16がアウェイ）。延長を含む結果で判定。
  - くじ結果（バスケ1試合予想）：`…/pi40/spin058/PGSPIN05801LnkBasketballMatch.form`（行き先 `…/pi49/spin067/PGSPIN06701InitResultListBasketballMatch.form`）。1週間（月〜日）ごとの一覧で、前の週は `a.SPIN067__select__week__btn--prev` の href（`PGSPIN06701WeekSubtract.form?dateFrom=…`）。1試合のリンク `PGSPIN06701LnkBasketballMatchDetail.form?…&commodityId=5N&holdCntId=0439` の文は「福島 vs 山形 福島勝利20～24点差 91 - 67 6 当せん金：760円」の形で、中止は「信州 vs 茨城 不成立 ー」。
- **Bリーグ公式**（www.bleague.jp。1リクエスト10秒以上）
  - 結果の一覧（JSON）：`https://www.bleague.jp/schedule/?data_format=json&year=2026&mon=all&event=2&club=&tab=1&ha=&fb=2&index=0`。`{"topics": [HTMLの断片…], "index": 次の位置}` が20試合ずつ返る。B.PREMIER は tab=1・event=2、B.ONE は tab=2・event=7。日付は断片の頭の `<div class="champion-box …"><span class="title">2026.09.22(火) </span></div>`（日付が変わる試合の前にだけ付く）。1試合は `li.list-item#506543` で、`.team.home .team-name`・`.home-score span`・`.away-score span`・`.team.away .team-name`・`.info-arena span`（「島根県 | BNアリ」「13:55」）・`.info-scorestate span`（「FINAL」）。チーム名は略称でくじ側とほぼ同じ（「A千葉」「千葉J」「東京SR」）。
- **この作業環境からは両サイトに接続できない**（許可された接続先だけ）。解析の見本（実物のページ）は Actions で取り、リポジトリに置く（Task 1 の capture）。

## 始める前にユーザーがすること

- GitHub に公開リポジトリ bunbunbunzai/scoreyoho を作る（空のまま）。Settings → Pages → Source を「GitHub Actions」にする。
- Settings → Secrets に `ANTHROPIC_API_KEY` を登録する（keiba-ai と同じ鍵でよい）。
- ドメインと DNS は Task 17 まででよい。

## ファイルの形

```
README.md / PREDICT.md（予報の手順・定期タスク用）/ requirements.txt / pytest.ini / .gitignore
scraper/  common.py（取得・自動送信フォーム・JSON・日本時間）  ai.py（API と使用量の記録。keiba-ai から）
          capture.py（解析の見本を保存）  bands.py（16通り）  toto.py（くじの一覧・試合・結果）
          bleague.py（Bリーグの結果）  teams.py（表記合わせ）  form.py（チームの調子・目安）
          forecast.py（確率・印・自信度）  digest.py（予報の材料）  validate.py（予報の点検）
          backup.py（予備の予報）  score.py（採点・台帳）
site/     config.py（設定はここだけ）  sitekit.py（文を作る小さな関数）  build.py（サイトの生成）
          og.py・imgutil.py・indexnow.py（keiba-ai から）  indexnow_key.txt  fonts/  assets/style.css・app.js
scripts/  daily.sh  daily_plan.sh  check_runs.py  push_retry.sh（keiba-ai から）
.github/workflows/  capture.yml  daily.yml  backup.yml  pages.yml  alert.yml  size.yml
data/     winner/games/<日付>.json  winner/odds/<日付>/<gid>.jsonl  winner/results.json
          winner/basket_options.json  bleague/<シーズン>/<premier|one>.json  runs/  ai_usage.jsonl
predictions/<日付>/<gid>.json   results_ledger.csv
tests/    conftest.py（scraper と site を import できるようにする）  fixtures/raw/（実物の見本）
          fixtures/site/（サイトの点検用の小さなデータ）  test_*.py  site_smoke.py
docs/superpowers/specs/2026-12-03-scoreyoho-design.md  docs/superpowers/plans/（この計画）
```

## データの形（以後のタスクはこの名前と形を使う）

- **gid**：`"{holdCntId}-{commodityId}"`（例 `"0440-51"`）。試合ページのパスにも使う。
- **Game**（data/winner/games/<YYYYMMDD>.json は `{gid: Game}`）：`gid, hold, commodity, league（"B.PREMIER"|"B.ONE"）, section（""|"第13節"）, date（"20261204"）, tipoff（"19:05"）, venue（"横浜BT"）, home, away（略称）, home_tid, away_tid（数字の文字）, deadline（"2026-12-04T18:55:00+09:00"。ネット決済の締切）`。試合ページを取ったあとに `kai（440）, home_full, away_full` が加わる。
- **オッズの記録**（data/winner/odds/<YYYYMMDD>/<gid>.jsonl の1行）：`{"at": "2026-12-03T16:38:00+09:00", "odds": [16個の小数], "vote": [44, 56]}`。サイトには出さない。
- **Result**（data/winner/results.json は `{gid: Result}`）：`gid, home, away, status（"当せん"|"不成立"|"特払"）, label（"福島勝利20～24点差"|"不成立"。ページの表示のまま）, home_score, away_score, win_no（1〜16）, payout_yen（1口200円あたりの当せん金。特払なら特払金）`。不成立は数値の欄が None。特払の文の形はまだ見本が無いので、出るまでは「知らない形」として通知される。
- **Options**（data/winner/basket_options.json）：`[{"no": 1, "side": "home", "lo": 1, "hi": 3}, …, {"no": 16, "side": "away", "lo": 30, "hi": null}]`
- **BGame**（data/bleague/<season>/<premier|one>.json は `{key: BGame}`）：`key（"506543"）, league, date, tipoff, home, away, home_score, away_score（未定なら None）, state（"FINAL" など表示のまま）, pref, arena`
- **予報ファイル**（predictions/<YYYYMMDD>/<gid>.json）：AI が書くのは `gid, date, league, home, away, phase（"前日夜"|"当日朝"|"予備"）, mu, sigma, summary, points（2〜4個）, updates（[{"at": ISO時刻, "text": …}]）, made_by（"定期タスク"|"予備"）`。forecast.py が `probs（16個の整数・合計100）, marks（{"◎": n, "〇": n, "▲": n}）, confidence（"A"|"B"|"C"）` を書き足す。印の字は keiba-ai と同じ「〇」（U+3007）。
- **台帳の列**（results_ledger.csv）：`date, gid, league, home, away, status, win_no, label, home_score, away_score, payout_yen, est（推定の払戻なら1）, honmei, taikou, tanana（◎〇▲の番号）, confidence, made_by`

## Global Constraints

- サイト名・ドメイン・ロゴ・ヘッダーに「WINNER」「toto」「BIG」「DUNK」「スポーツくじ」を使わない。本文での商品名は説明に必要な範囲だけ。
- 全ページのフッター：「WINNERは独立行政法人日本スポーツ振興センターの商標です。当サイトはJSC・各リーグ・各クラブとは関係ありません。」「19歳未満の方はスポーツくじを購入できません。」と、相談先 https://www.ncasa-japan.jp/you-do/treatment/treatment-map/（依存症対策全国センター）へのリンク。
- 公式サイトへのリンクは https://www.toto-dream.com/ だけ。深いページや store.toto-dream.com へのリンクは張らない。
- 公式のオッズ・投票率・払戻の表を載せない（保存して分析にだけ使う）。試合ページに出すのは、自前の確率・印と、自前の買い方での購入額・払戻だけ。
- 取得の間隔：store.toto-dream.com は3秒以上（/knowledge/ は取らない）、www.bleague.jp は10秒以上。
- 締切＝ネット決済の締切（ティップオフの10分前）。締切後に予報を変えない。余裕を見て、書き換えは締切の20分前まで（Claudeの判断）。締切後に書き換えられた予報は公開しない。
- 既定の買い方は ◎〇▲ を各1口（200円×3）。回収率＝払戻の合計÷購入の合計。不成立は購入・払戻から除き、件数を別に出す。特払金が出たら払戻に入れる。
- 予報の材料は digest に出たものだけ。他媒体の記事・SNS・Web検索は使わない。
- 表現：「絶対」「必ず」「確実」「儲か」「鉄板」を使わない。読者向けの文はだ・である調で、mu・sigma などの内部の言葉を出さない。言葉は「予報」でそろえる（スコア予報・予報の更新・予報の答え合わせ）。
- AI の呼び出しは data/ai_usage.jsonl に記録する。予備の予報は1日40試合まで（Claudeの判断）。
- サイト名・ドメイン・アカウント・計測ID・成績の開始日は site/config.py の1か所に置く。
- 生のHTMLはリポジトリに入れない。例外は tests/fixtures/raw の見本だけ（script・style を除いて保存）。
- 試合ごとの共有画像は試合日から30日まで。古い試合はサイト共通の画像にする。

## Review Focus

- くじ結果が「不成立 ー」の試合 → 採点から除き、不成立の件数に数える。試合ページは「不成立（試合中止）」と出す（Task 12 `test_cancelled_excluded`、Task 13 `test_game_page_cancelled`）
- くじ結果の文が知らない形（特払・表記の変更）→ その試合を推測で採点しない。ほかの試合の結果は保存し、取得を失敗で終えて通知する（Task 4 `test_unknown_text_kept_out`）
- Bリーグ公式とくじ側でチーム名の表記が違う → そのチームの成績が0試合になる。取得の最後に、対応の取れない名前を警告として出す（Task 6 `test_unknown_team_listed`）
- 締切後に予報ファイルが書き換えられた（定期タスクの遅れ・手作業）→ 公開を止めて通知する（Task 10 `test_frozen_after_deadline`）
- 予報が無いまま締切を過ぎた試合 → ページに「予報なし」と出し、成績に数えない（Task 12 `test_no_forecast_not_scored`、Task 13 `test_day_page_no_forecast`）

---

### Task 1: 土台と、解析の見本（実物のページ）の取得

このリポジトリはまだ公開していないので、作業は main に直接積む（capture.yml は main に無いと手で起動できないため）。

**Files:**
- Create: `README.md`、`requirements.txt`（requests==2.32.3・beautifulsoup4==4.12.3・pillow・pytest）、`pytest.ini`（`testpaths = tests`）、`.gitignore`（`_site/ .imgcache/ .indexnow/ __pycache__/`）
- Create: `scraper/common.py`、`scraper/capture.py`、`.github/workflows/capture.yml`、`tests/conftest.py`、`tests/test_common.py`
- Copy: keiba-ai の `scripts/push_retry.sh`、`scraper/ai.py`（MODELS は `{"backup": 環境変数 ANTHROPIC_MODEL_BACKUP か "claude-sonnet-5-5"}` だけにし、期間限定の格上げ BOOST を消す。`count_today(kind: str) -> int` を足す）
- Copy: 設計書（claude.ai のプロジェクトの `claude/設計書_WINNER全試合AI予想サイト.md`）→ `docs/superpowers/specs/2026-12-03-scoreyoho-design.md`、この計画（プロジェクトの `claude/計画_スコア予報_第1段階A_前半.md` と `claude/計画_スコア予報_第1段階A_後半.md` の本文をこの順につなげる）→ `docs/superpowers/plans/2026-12-03-scoreyoho-forecast-site.md`

**Interfaces:**
- Produces：`common.ROOT: Path`、`common.DATA_DIR: Path`（環境変数 `SCORE_DATA_DIR` で差し替え）、`common.JST`
- `common.PoliteSession(min_interval: float)`、`.get(url, **kw) -> requests.Response`、`.post(url, data: dict, **kw) -> requests.Response`（keiba-ai の scraper/common.py と同じ作り。USER_AGENT は `"scoreyoho-research/0.1 (+https://github.com/bunbunbunzai/scoreyoho)"`）
- `common.autopost_form(html: str, base_url: str) -> tuple[str, dict[str, str]] | None`：`form[name="CC07Form"]` の送り先（絶対URL）と hidden の値。無ければ None
- `common.follow(sess: PoliteSession, url: str, max_hops: int = 3) -> tuple[str, str]`：GET し、自動送信フォームがあれば POST でたどって（最終URL, HTML）。最終ページに「システムでエラーが発生しました」があれば `RuntimeError`
- `common.save_json(rel: str, obj) -> Path`、`common.load_json(rel: str, default=None)`（rel は DATA_DIR からの相対パス）
- `common.now_jst() -> datetime`（環境変数 `NOW_JST="2026-12-04T18:00"` があればその時刻）
- `common.strip_page(html: str) -> str`（script と style を除く）
- `ai.ask(kind, system, user, max_tokens=2000, temperature=0.3) -> str | None`、`ai.parse_json(text, kind="{")`、`ai.count_today(kind) -> int`（ai_usage.jsonl の今日の件数）
- tests/conftest.py：`raw(name: str) -> str`（tests/fixtures/raw のファイルを読む）、`capture_day() -> date`（見本を取った日。tests/fixtures/raw/captured.txt の YYYYMMDD）、fixture `tmp_data`（SCORE_DATA_DIR を tmp_path にする）、fixture `fake_session`（get と post の呼び出しを calls に記録し、決めた HTML を返す偽物）

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_common.py`）

```python
CC07 = """<html><body onload="javascript:document.CC07Form.submit();"> 画面が遷移しない場合は次へをクリックしてください。
<form name="CC07Form" method="post" action="/dcs/subos/screen/pl33/spsl019/PGSPSL01901InitSelectBuyUnitKuji.form">
<input type="hidden" name="REDIRECT_FLAG" value="REDIRECT_FLAG" /><input type="hidden" name="op" value="initSelectBuyUnitKuji" />
<input type="hidden" name="commodityId" value="51" /><input type="hidden" name="holdCntId" value="0440" /></form>
<form name="CC07Form_Manual_Redirect" method="post" action="/x?MANUAL_REDIRECT_FLAG=true"><button>次へ</button></form></body></html>"""
BASE = "https://store.toto-dream.com/dcs/subos/screen/pi31/spin049/PGSPIN04901LnkChooseSaleClosingGameBaskect.form?commodityId=51&holdCntId=0440"
FINAL = "https://store.toto-dream.com/dcs/subos/screen/pl33/spsl019/PGSPSL01901InitSelectBuyUnitKuji.form"

def test_autopost_form_reads_cc07():
    assert common.autopost_form(CC07, BASE) == (FINAL, {"REDIRECT_FLAG": "REDIRECT_FLAG", "op": "initSelectBuyUnitKuji", "commodityId": "51", "holdCntId": "0440"})

def test_autopost_form_none_on_normal_page():
    assert common.autopost_form("<html><form name='x'></form></html>", BASE) is None

def test_follow_posts_then_returns_final(fake_session):   # get→CC07、post→"<html>本文</html>" を返す偽物（conftest に置く）
    assert common.follow(fake_session, BASE) == (FINAL, "<html>本文</html>")
    assert fake_session.calls == [("GET", BASE), ("POST", FINAL)]

def test_follow_raises_on_error_page(fake_session):
    fake_session.post_html = "<html>システムでエラーが発生しました。</html>"
    with pytest.raises(RuntimeError):
        common.follow(fake_session, BASE)
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_common.py -v` / Expected: FAIL（`common` が無い）
- [ ] **Step 3: `scraper/common.py` を作る**（フォームの読み取りは BeautifulSoup、送り先は `urljoin(base_url, action)`）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_common.py -v` / Expected: PASS
- [ ] **Step 5: `scraper/capture.py` と `capture.yml` を作る**
  - `python scraper/capture.py` は次を `strip_page` してから `tests/fixtures/raw/` に保存する：`toto_list.html`（入口→一覧）、`toto_game.html`（一覧の最初の試合の試合ページ）、`toto_results.html`（今週のくじ結果）、`toto_results_cancel.html`（前の週へ最大8週たどり、「不成立」を含む最初の週）、`bleague_premier.json`・`bleague_one.json`（結果の一覧 JSON の index=0）、`captured.txt`（取った日の YYYYMMDD）。toto は3秒、bleague は10秒あける。
  - capture.yml：`workflow_dispatch` だけ。checkout → setup-python 3.12 → `pip install -r requirements.txt` → `python scraper/capture.py` → `git add tests/fixtures/raw && git commit -m "fixtures: 解析の見本を保存" && bash scripts/push_retry.sh`。`permissions: contents: write`。
- [ ] **Step 6: 見本を取る** — `git push` → `gh workflow run capture.yml` → `gh run watch` → `git pull`。Expected：6ファイルがそろい、`grep -c fwdVictoryForecast tests/fixtures/raw/toto_list.html` が1以上、`grep -c 当せん金 tests/fixtures/raw/toto_results.html` が1以上、`grep -c 不成立 tests/fixtures/raw/toto_results_cancel.html` が1以上
- [ ] **Step 7: Commit** — `git add -A && git commit -m "土台：取得の共通処理と解析の見本"`

### Task 2: 16通りの選択肢（点差の区分）

**Files:** Create `scraper/bands.py`、`tests/test_bands.py`

**Interfaces:**
- Produces：`bands.normalize(text: str) -> str`（NFKC のあと「〜」を「~」に）
- `bands.parse_band(text: str) -> tuple[int, int | None]`：「1～3点差」→(1, 3)、「30点差以上」→(30, None)、それ以外は ValueError
- `bands.options_from_labels(labels: list[str]) -> list[dict]`：試合ページの16個の文（前の8個がホーム勝利、後ろの8個がアウェイ勝利）→ Options。16個でなければ ValueError
- `bands.option_for(home_score: int, away_score: int, options: list[dict]) -> int`（同点は ValueError）
- `bands.band_text(o: dict) -> str`（「1～3点差」「30点差以上」）、`bands.label(no: int, options, home: str, away: str) -> str`（「奈良勝利10～14点差」）
- `bands.save_options(options) -> None`：data/winner/basket_options.json。前と違えば RuntimeError（「点差の区分が変わった。公式の説明を確かめてから basket_options.json を消して取り直す」）。`bands.load_options() -> list[dict]`

- [ ] **Step 1: 失敗するテストを書く**

```python
B = ["1～3点差", "4～6点差", "7～9点差", "10～14点差", "15～19点差", "20～24点差", "25～29点差", "30点差以上"]
OPTS = bands.options_from_labels([f"横浜BC勝利{b}" for b in B] + [f"島根勝利{b}" for b in B])

def test_options_from_labels():
    assert OPTS[0] == {"no": 1, "side": "home", "lo": 1, "hi": 3}
    assert OPTS[7] == {"no": 8, "side": "home", "lo": 30, "hi": None}
    assert OPTS[8] == {"no": 9, "side": "away", "lo": 1, "hi": 3}
    assert OPTS[15] == {"no": 16, "side": "away", "lo": 30, "hi": None}

@pytest.mark.parametrize("h,a,no", [(91, 67, 6), (79, 93, 12), (73, 113, 16), (84, 87, 9), (82, 76, 2), (107, 70, 8), (72, 63, 3)])
def test_option_for_matches_real_results(h, a, no):   # 2026年11〜12月のくじ結果の実例
    assert bands.option_for(h, a, OPTS) == no

def test_label():
    assert bands.label(12, OPTS, "香川", "奈良") == "奈良勝利10～14点差"

def test_save_options_rejects_change(tmp_data):     # tmp_data：SCORE_DATA_DIR を tmp_path にする fixture
    bands.save_options(OPTS); bands.save_options(OPTS)
    changed = [dict(o) for o in OPTS]; changed[0]["hi"] = 2
    with pytest.raises(RuntimeError):
        bands.save_options(changed)
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_bands.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/bands.py` を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_bands.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git commit -am "16通りの選択肢"`（新しいファイルは git add してから）

### Task 3: くじの対象試合と試合ページ（toto.py の list・odds）

**Files:** Create `scraper/toto.py`、`tests/test_toto.py`

**Interfaces:**
- Consumes：`common.follow`・`PoliteSession`・`save_json`・`load_json`・`now_jst`、`bands.options_from_labels`・`save_options`
- Produces：定数 `TOP, LIST, GAME（"…?commodityId={c}&holdCntId={h}"）, RESULTS, MIN_INTERVAL = 3.0`（URL は「調べて決めたこと」のとおり）
- `toto.parse_onclick(s: str) -> tuple[str, str]`：（hold, commodity）
- `toto.infer_date(mmdd: str, today: date) -> str`：年を補う。月の差が6を超えたら前後の年にする
- `toto.parse_list(html: str, today: date) -> list[dict]`：Game の並び
- `toto.parse_game(html: str) -> dict`：`{"kai": int, "home_full": str, "away_full": str, "odds_at": ISO, "odds": [16個のfloat], "vote": [int, int], "labels": [16個の選択肢の文]}`
- CLI：`python scraper/toto.py list` → 一覧の全日付について data/winner/games/<日付>.json に足す（前に入れた kai・home_full などは残す）。最後に `teams.unknown_teams` の結果を `::warning::` で出す（Task 6 のあとでつなぐ）。`python scraper/toto.py odds --date YYYYMMDD` → その日の締切前の試合ごとに試合ページを取り、Game に kai・正式名を足し、オッズを1行追記し、`bands.save_options(options_from_labels(labels))`

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_parse_onclick():
    s = "doFieldSetSubmitOnce('PGSPIN05401Form','fwdVictoryForecast','','52','0440');return false;"
    assert toto.parse_onclick(s) == ("0440", "52")

@pytest.mark.parametrize("mmdd,today,want", [("12/04", date(2026, 12, 3), "20261204"), ("01/02", date(2026, 12, 30), "20270102"), ("12/30", date(2027, 1, 2), "20261230")])
def test_infer_date(mmdd, today, want):
    assert toto.infer_date(mmdd, today) == want

def test_parse_list_fixture():
    games = toto.parse_list(raw("toto_list.html"), capture_day())   # capture_day：captured.txt の日付（Task 1 の conftest）
    assert games and len({g["gid"] for g in games}) == len(games)
    for g in games:
        assert re.fullmatch(r"\d{4}-[0-9A-Z]{2}", g["gid"]) and g["league"] in ("B.PREMIER", "B.ONE")
        tip = datetime.strptime(g["date"] + g["tipoff"], "%Y%m%d%H:%M").replace(tzinfo=JST)
        assert datetime.fromisoformat(g["deadline"]) == tip - timedelta(minutes=10)
        assert g["home"] != g["away"] and g["home_tid"].isdigit() and g["away_tid"].isdigit()

def test_parse_game_fixture():
    p = toto.parse_game(raw("toto_game.html"))
    assert p["kai"] > 0 and len(p["odds"]) == 16 and all(x > 1.0 for x in p["odds"])
    assert sum(p["vote"]) == 100 and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", p["odds_at"])
    o = bands.options_from_labels(p["labels"])
    assert [(x["lo"], x["hi"]) for x in o[:8]] == [(1, 3), (4, 6), (7, 9), (10, 14), (15, 19), (20, 24), (25, 29), (30, None)]
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_toto.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/toto.py` の list・odds を作る**（一覧は日付の見出し→リーグの見出し→試合のかたまりの順に読む。締切は「当サイト(ネット決済) 12/04 18:55」の欄）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_toto.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/toto.py tests/test_toto.py && git commit -m "くじの対象試合と試合ページ"`

### Task 4: くじ結果（toto.py の results）

**Files:** Modify `scraper/toto.py`、`tests/test_toto.py`

**Interfaces:**
- Produces：`toto.parse_result_text(text: str) -> dict`（Result から gid を除いた形。label は表示のまま。知らない形は ValueError。特払の形は見本が出てから足す）
- `toto.parse_results(html: str) -> tuple[list[dict], list[str]]`：（リンクの holdCntId・commodityId から gid を付けた Result の並び, 読めなかった文の並び）
- `toto.prev_week_url(html: str, base_url: str) -> str | None`
- CLI：`python scraper/toto.py results [--weeks 2]` → 今週から前へたどって data/winner/results.json に足す。読めなかった文があれば、読めた分を保存したあと `::error::` で出して終了コード1

- [ ] **Step 1: 失敗するテストを書く**

```python
@pytest.mark.parametrize("text,want", [
    ("福島 vs 山形 福島勝利20～24点差 91 - 67 6 当せん金：760円",
     {"home": "福島", "away": "山形", "status": "当せん", "label": "福島勝利20～24点差", "home_score": 91, "away_score": 67, "win_no": 6, "payout_yen": 760}),
    ("香川 vs 奈良 奈良勝利10～14点差 79 - 93 12 当せん金：1,600円",
     {"home": "香川", "away": "奈良", "status": "当せん", "label": "奈良勝利10～14点差", "home_score": 79, "away_score": 93, "win_no": 12, "payout_yen": 1600}),
    ("信州 vs 茨城 不成立 ー",
     {"home": "信州", "away": "茨城", "status": "不成立", "label": "不成立", "home_score": None, "away_score": None, "win_no": None, "payout_yen": None}),
])
def test_parse_result_text(text, want):
    assert toto.parse_result_text(text) == want

def test_unknown_text_kept_out():
    a = '<a href="PGSPIN06701LnkBasketballMatchDetail.form?dateFrom=x&commodityId={c}&holdCntId=0439">{t}</a>'
    html = a.format(c="5N", t="岡山 vs FE名古屋 岡山勝利7～9点差 72 - 63 3 当せん金：1,040円") + a.format(c="5P", t="A vs B 特払 ー")
    res, unknown = toto.parse_results(html)
    assert [r["gid"] for r in res] == ["0439-5N"] and unknown == ["A vs B 特払 ー"]

def test_results_fixtures():
    res, unknown = toto.parse_results(raw("toto_results_cancel.html"))
    assert not unknown and any(r["status"] == "不成立" for r in res)
    assert "WeekSubtract.form" in toto.prev_week_url(raw("toto_results.html"), toto.RESULTS)
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_toto.py -v` / Expected: FAIL（新しいテストだけ）
- [ ] **Step 3: results を作る**（文は `bands.normalize` してから正規表現で読む）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_toto.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git commit -am "くじ結果"`

### Task 5: Bリーグの試合結果（bleague.py）

**Files:** Create `scraper/bleague.py`、`tests/test_bleague.py`

**Interfaces:**
- Produces：`LEAGUES = {"premier": {"tab": 1, "event": 2, "name": "B.PREMIER"}, "one": {"tab": 2, "event": 7, "name": "B.ONE"}}`、`URL`（「調べて決めたこと」の形で year・mon・event・tab・index を差し込む）、`MIN_INTERVAL = 10.0`
- `bleague.season_of(d: date) -> int`（7月以降はその年、それより前は前の年）
- `bleague.parse_topics(topics: list[str], league: str, cur_date: str | None) -> tuple[list[dict], str | None]`：BGame の並びと、最後に読んだ日付（次のページへ引き継ぐ）
- `bleague.fetch(league: str, year: int, mon: str) -> list[dict]`：index を進めて、topics が空か index が進まなくなるまで
- CLI：`python scraper/bleague.py --league premier|one [--mon all|MM]`（既定は今月。3日までは先月も）→ data/bleague/<season>/<league>.json に足す

- [ ] **Step 1: 失敗するテストを書く**

```python
HEAD = '<div class="champion-box box-container" data-pc-mt="15"><span class="title">2026.11.01(日) </span></div> '
LI = ('<li class="list-item" id="{k}"><div class="inner"><a class="data-game click_schedule_report" href="/game_detail/?ScheduleKey={k}&tab=2">'
      '<div class="game "><span class="team home"><span class="team-name">{h}</span></span> <span class="point font-blg">'
      '<span class="number home-score gr"><span>{hs}</span></span> <span class="hifun"></span> <span class="number away-score "><span>{as_}</span></span></span>'
      '<span class="team away"><span class="team-name">{a}</span></span></div><div class="info"><div class="info-arena"><span class="setu-none"></span>'
      '<span>島根県 | BNアリ</span> <span>13:55</span></div><div class="info-scorestate"><span>{st}</span></div></div></a></div></li>')

def test_parse_topics_reads_game_and_carries_date():
    t1 = HEAD + LI.format(k="506543", h="島根", a="広島", hs="73", as_="74", st="FINAL")
    t2 = LI.format(k="506544", h="仙台", a="東京SR", hs="87", as_="79", st="FINAL")
    games, cur = bleague.parse_topics([t1, t2], "B.PREMIER", None)
    assert games[0] == {"key": "506543", "league": "B.PREMIER", "date": "20261101", "tipoff": "13:55", "home": "島根", "away": "広島",
                        "home_score": 73, "away_score": 74, "state": "FINAL", "pref": "島根県", "arena": "BNアリ"}
    assert games[1]["date"] == "20261101" and cur == "20261101"

def test_parse_topics_without_scores():
    g, _ = bleague.parse_topics([HEAD + LI.format(k="1", h="信州", a="茨城", hs="", as_="", st="中止")], "B.PREMIER", None)
    assert g[0]["home_score"] is None and g[0]["state"] == "中止"

def test_fixture_page():
    d = json.loads(raw("bleague_premier.json"))
    games, _ = bleague.parse_topics(d["topics"], "B.PREMIER", None)
    assert len(games) == len(d["topics"]) and all(g["key"].isdigit() and len(g["date"]) == 8 for g in games)
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_bleague.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/bleague.py` を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_bleague.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/bleague.py tests/test_bleague.py && git commit -m "Bリーグの試合結果"`

### Task 6: チーム名の表記合わせと試合の対応付け（teams.py）

**Files:** Create `scraper/teams.py`、`tests/test_teams.py`。Modify `scraper/toto.py`（list の最後に警告）

**Interfaces:**
- Produces：`teams.ALIASES: dict[str, str]`（Bリーグ公式の表記 → くじの表記。見本で違いが見つかったら足す）
- `teams.norm(name: str) -> str`（NFKC・前後の空白を除く・ALIASES）
- `teams.match(game: dict, bgames: list[dict]) -> dict | None`：同じ日付で、norm したホーム・アウェイが同じ BGame がちょうど1つならそれ。0か2つ以上なら None
- `teams.unknown_teams(games: list[dict], bgames: list[dict]) -> list[str]`：同じリーグの BGame に一度も出てこないくじ側のチーム名（並べ替えて重複なし）

- [ ] **Step 1: 失敗するテストを書く**

```python
BG = [{"key": "1", "league": "B.PREMIER", "date": "20261204", "home": "横浜BC", "away": "島根"},
      {"key": "2", "league": "B.PREMIER", "date": "20261205", "home": "横浜BC", "away": "島根"}]

def test_match_same_day():
    assert teams.match({"date": "20261204", "home": "横浜BC", "away": "島根"}, BG)["key"] == "1"

def test_match_none_when_ambiguous():
    assert teams.match({"date": "20261204", "home": "横浜BC", "away": "島根"}, BG + [dict(BG[0], key="3")]) is None

def test_unknown_team_listed():
    games = [{"league": "B.PREMIER", "home": "横浜BC", "away": "シマネ"}]
    assert teams.unknown_teams(games, BG) == ["シマネ"]
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_teams.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/teams.py` を作り、toto.py の list の最後に `unknown_teams` の警告をつなぐ**。見本（toto_list.html と bleague の2ファイル）で名前の違いを調べ、見つかれば ALIASES に足して、その組をテストに1つ加える
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_teams.py tests/test_toto.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add -A scraper tests && git commit -m "チーム名の表記合わせ"`

### Task 7: チームの調子と点差の目安（form.py）

**Files:** Create `scraper/form.py`、`tests/test_form.py`

**Interfaces:**
- Consumes：BGame、`teams.norm`
- Produces：`form.team_games(bgames, team: str, before: str) -> list[dict]`：state が "FINAL" で before（YYYYMMDD）より前の、そのチームの試合を新しい順に `{"date", "opp", "home": bool, "pf", "pa", "margin"}`
- `form.team_form(bgames, team, before) -> dict`：`{"n", "w", "l", "home_w", "home_l", "away_w", "away_l", "pf", "pa", "margin"（今季平均・小数1桁）, "margin5"（直近5試合の平均。5試合未満は None）, "rest_days"（(before − 直前の試合日).days − 1。試合が無ければ None）, "b2b"（rest_days == 0）, "last10"}`
- `form.league_baseline(bgames, before) -> dict`：`{"n", "hca"（ホームの平均点差）, "sigma"（点差の標準偏差。母標準偏差）}`。30試合未満は hca=2.0・sigma=12.0
- `form.mu0(hf: dict, af: dict, base: dict) -> float`：両チームとも3試合以上なら `round(base["hca"] + 0.5 * (hf["margin"] - af["margin"]), 1)`、そうでなければ `base["hca"]`
- `form.h2h(bgames, home, away, before) -> list[dict]`（今季の直接対決。新しい順）

- [ ] **Step 1: 失敗するテストを書く**

```python
G = [{"date": "20261101", "home": "A", "away": "B", "home_score": 80, "away_score": 70, "state": "FINAL"},
     {"date": "20261102", "home": "B", "away": "A", "home_score": 75, "away_score": 77, "state": "FINAL"},
     {"date": "20261105", "home": "A", "away": "C", "home_score": 60, "away_score": 66, "state": "FINAL"},
     {"date": "20261106", "home": "C", "away": "A", "home_score": None, "away_score": None, "state": "中止"}]

def test_team_form():
    f = form.team_form(G, "A", "20261106")
    assert (f["n"], f["w"], f["l"], f["home_w"], f["home_l"], f["away_w"], f["away_l"]) == (3, 2, 1, 1, 1, 1, 0)
    assert (f["pf"], f["pa"], f["margin"], f["margin5"], f["rest_days"], f["b2b"]) == (72.3, 70.3, 2.0, None, 0, True)
    assert f["last10"][0] == {"date": "20261105", "opp": "C", "home": True, "pf": 60, "pa": 66, "margin": -6}

def test_baseline_defaults_when_few_games():
    assert form.league_baseline(G, "20261106") == {"n": 3, "hca": 2.0, "sigma": 12.0}

def test_mu0():
    assert form.mu0({"n": 5, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 6.4
    assert form.mu0({"n": 2, "margin": 6.0}, {"n": 5, "margin": -2.0}, {"hca": 2.4}) == 2.4
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_form.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/form.py` を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_form.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/form.py tests/test_form.py && git commit -m "チームの調子と点差の目安"`

### Task 8: 16通りの確率・◎〇▲・自信度（forecast.py）

**Files:** Create `scraper/forecast.py`、`tests/test_forecast.py`

**Interfaces:**
- Consumes：Options、予報ファイル
- Produces：`forecast.band_probs(mu: float, sigma: float, options: list[dict]) -> list[int]`：16個の整数（%）で合計100
- `forecast.marks_from(probs: list[int]) -> dict[str, int]`：確率の大きい順に ◎〇▲。同じ確率は番号の小さいほうを先に
- `forecast.confidence(probs: list[int], marks: dict) -> str`：◎〇▲の確率の合計が40以上→"A"、36〜39→"B"、35以下→"C"（最初の値。200試合たまったら成績で見直す）
- `forecast.finalize(pred: dict, options: list[dict]) -> dict`：pred に probs・marks・confidence を入れて返す
- CLI：`python scraper/forecast.py --date YYYYMMDD --write`（その日の予報ファイルを全部 finalize して書き戻す）

確率の求め方（テストだけでは決まらないので固定する）：ホームから見た点差を平均 mu・標準偏差 sigma の正規分布とし、整数の点差 k の確率を Φ((k+0.5−mu)/σ) − Φ((k−0.5−mu)/σ) とする。ホーム勝ちの区分 [lo, hi] は Φ((hi+0.5−mu)/σ) − Φ((lo−0.5−mu)/σ)（hi が None なら 1 − Φ((lo−0.5−mu)/σ)）、アウェイ勝ちの区分は点差 [−hi, −lo] の確率。規定時間の同点の確率 Φ((0.5−mu)/σ) − Φ((−0.5−mu)/σ) は、延長が小差で決まるので、ホームの1～3点差とアウェイの1～3点差に半分ずつ足す。最後に100倍して切り捨て、足りない分を端数の大きい順（同じなら番号の小さい順）に1ずつ配る。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_band_probs_values():
    assert forecast.band_probs(3.0, 12.0, OPTS) == [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
    assert forecast.band_probs(10.0, 12.0, OPTS) == [9, 9, 10, 16, 14, 10, 6, 5, 7, 5, 3, 3, 2, 1, 0, 0]
    assert forecast.band_probs(0.0, 12.0, OPTS) == [12, 9, 8, 10, 6, 3, 1, 1, 12, 9, 8, 10, 6, 3, 1, 1]

def test_marks_and_confidence():
    p = [12, 10, 9, 12, 8, 5, 2, 1, 11, 8, 7, 8, 4, 2, 1, 0]
    assert forecast.marks_from(p) == {"◎": 1, "〇": 4, "▲": 9} and forecast.confidence(p, forecast.marks_from(p)) == "C"
    p = [10, 6, 5, 5, 2, 1, 0, 0, 12, 11, 11, 15, 11, 6, 3, 2]          # band_probs(-6.0, 11.0)
    assert forecast.marks_from(p) == {"◎": 12, "〇": 9, "▲": 10} and forecast.confidence(p, forecast.marks_from(p)) == "B"
    p = [9, 9, 10, 16, 14, 10, 6, 5, 7, 5, 3, 3, 2, 1, 0, 0]
    assert forecast.marks_from(p) == {"◎": 4, "〇": 5, "▲": 3} and forecast.confidence(p, forecast.marks_from(p)) == "A"
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_forecast.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/forecast.py` を作る**（Φ は `math.erf` で書く。外部の数値ライブラリは入れない）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_forecast.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/forecast.py tests/test_forecast.py && git commit -m "確率・印・自信度"`

### Task 9: 予報の材料（digest.py）と手順書（PREDICT.md）

**Files:** Create `scraper/digest.py`、`PREDICT.md`、`tests/test_digest.py`

**Interfaces:**
- Consumes：Game、BGame、Options、`form.*`、`teams.norm`・`match`、`bands.label`
- Produces：`digest.digest(game: dict, bgames: list[dict], options: list[dict]) -> str`
- `digest.pending(games: dict[str, dict], have: set[str], now: datetime) -> list[str]`：予報ファイルが無く、now が締切の20分前より前の gid（ティップオフ順）
- CLI：`python scraper/digest.py --date YYYYMMDD --pending`（gid・リーグ・時刻・対戦を1行ずつ）、`--game <gid>`（digest）

digest の中身（この順。数字は form.py の結果だけ）：1行目「■ {gid}　{league}{section}　{md}{tipoff}　{venue}（締切 {締切の時刻}）」、正式名と略称、両チームの「今季 {w}勝{l}敗（ホーム…・アウェイ…）　平均 {pf}得点・{pa}失点（点差 {margin:+}）　直近5試合の点差 …　前の試合から {rest_days}日（連戦なら「連戦」）」と直近10試合、今季の直接対決、「リーグの目安：今季 {n}試合・ホームの平均点差 {hca:+}・点差のばらつき {sigma}」、「データからの目安：mu0 = {mu0:+}　sigma の目安 {sigma}」、16通りの番号と選択肢の文。3試合未満のチームには「データ不足：…」の行を足す。

PREDICT.md に書くこと（keiba-ai の PREDICT.md の形にそろえる）：
1. 回：前日夜の回（21時台）は翌日の全試合。当日朝の回（8時前）は当日の未予報の試合と、前日夜の予報の見直し（新しく終わった試合で材料が変わったときだけ。変えたら updates に理由）。締切の20分前を過ぎた試合は触らない。
2. 材料は digest に出たものだけ。Web検索・他媒体の記事・SNSは使わない。表示されていない数値は作らない。けが人などの公示は、今は材料に無い（第1段階Bで入る）。
3. 決めるのは mu（ホームから見た点差の見込み。ホームが勝つ見込みなら正）と sigma（8〜18。ふつうは digest の目安）。mu は「データからの目安」から始め、直近の調子・連戦・直接対決で動かし、動かした理由を points に書く。
4. 予報ファイルの形（「データの形」の AI が書く部分）と、updates の最初の行は「前日夜の予報」または「当日朝の予報」。
5. 手順：`python scraper/digest.py --date D --pending` → 1試合ずつ `--game` を読んで書く → `python scraper/forecast.py --date D --write` → `python scraper/validate.py --date D` → `git add predictions && git commit -m "predict D 回" && bash scripts/push_retry.sh`
6. 文体：だ・である調、短く。読者向けの言葉で書く（×「mu=+4.5」→〇「横浜BCが4点ほど上回る見込み」、×「sigma大」→〇「点差がぶれやすい」）。「予報」でそろえる。「絶対」「必ず」「確実」「儲か」「鉄板」を使わない。選択肢を「買い」と書かない。
7. 困ったとき：取得の欠けは daily.yml を workflow_dispatch（phase・date）で再実行してよい。プログラムの不具合は直さずに報告する（このサイトでは自動で直す許可をまだもらっていない — Claudeの判断）。

- [ ] **Step 1: 失敗するテストを書く**（Game・BGame は小さな手作りのデータ）

```python
def test_digest_lines():
    text = digest.digest(GAME, BG, OPTS)    # GAME：0440-51 横浜BC vs 島根 12/04 19:05 締切 18:55、BG：横浜BC 3勝0敗・島根 1勝2敗
    assert text.startswith("■ 0440-51　B.PREMIER　12月4日（金）19:05　横浜BT（締切 18:55）")
    assert "今季 3勝0敗" in text and "データからの目安：mu0 =" in text and "16 島根勝利30点差以上" in text

def test_digest_marks_thin_data():
    assert "データ不足" in digest.digest(GAME, BG[:2], OPTS)

def test_pending():
    now = datetime(2026, 12, 4, 18, 30, tzinfo=JST)
    games = {"0440-51": dict(GAME), "0440-52": dict(GAME, gid="0440-52", deadline="2026-12-04T19:25:00+09:00")}
    assert digest.pending(games, set(), now) == ["0440-52"]          # 51 は締切20分前を過ぎている
    assert digest.pending(games, {"0440-52"}, now) == []
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_digest.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/digest.py` と `PREDICT.md` を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_digest.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/digest.py PREDICT.md tests/test_digest.py && git commit -m "予報の材料と手順書"`

### Task 10: 予報ファイルの点検と、締切後の書き換えの検出（validate.py）

**Files:** Create `scraper/validate.py`、`tests/test_validate.py`

**Interfaces:**
- Consumes：`forecast.finalize`
- Produces：`validate.check(pred: dict, game: dict, options: list[dict]) -> list[str]`：エラーの文の並び（無ければ空）。調べること：必要な欄と値の範囲（mu は −40〜40、sigma は 8〜18、points は2〜4個、summary は10〜200字、phase・made_by の値）、gid・日付・チームが Game と同じ、probs・marks・confidence が `finalize` の結果と同じ（違えば「forecast.py --write をやり直す」）、summary・points・updates に禁止の言葉が無い、updates の最後の時刻が締切の20分前以前
- `validate.frozen_violations(items: list[tuple[str, str, str]]) -> list[str]`：（ファイルのパス, 最後のコミット時刻 ISO, 締切 ISO）で、コミットが締切より後のもの
- CLI：`python scraper/validate.py --date D`（エラーがあれば終了コード1）、`python scraper/validate.py --frozen [--days 3]`（直近の予報ファイルごとに `git log -1 --format=%cI -- <file>` を取り、違反があれば終了コード1）

- [ ] **Step 1: 失敗するテストを書く**

```python
def good():
    p = {"gid": "0440-51", "date": "20261204", "league": "B.PREMIER", "home": "横浜BC", "away": "島根", "phase": "前日夜",
         "mu": 3.0, "sigma": 12.0, "summary": "横浜BCがわずかに上回る見込みだ。", "points": ["ホームで5勝2敗", "島根は前の試合から中1日"],
         "updates": [{"at": "2026-12-03T21:15:00+09:00", "text": "前日夜の予報"}], "made_by": "定期タスク"}
    return forecast.finalize(p, OPTS)

def test_valid_prediction_passes():
    assert validate.check(good(), GAME, OPTS) == []

def test_probs_must_match_mu_sigma():
    p = good(); p["mu"] = 9.0
    assert any("forecast.py" in e for e in validate.check(p, GAME, OPTS))

def test_banned_words():
    p = good(); p["summary"] = "横浜BCが必ず勝つ。差は大きくなる見込みだ。"
    assert validate.check(p, GAME, OPTS)

def test_update_after_cutoff():
    p = good(); p["updates"].append({"at": "2026-12-04T18:40:00+09:00", "text": "見直し"})
    assert validate.check(p, GAME, OPTS)

def test_frozen_after_deadline():
    f = "predictions/20261204/0440-51.json"
    assert len(validate.frozen_violations([(f, "2026-12-04T19:00:00+09:00", "2026-12-04T18:55:00+09:00")])) == 1
    assert validate.frozen_violations([(f, "2026-12-04T18:30:00+09:00", "2026-12-04T18:55:00+09:00")]) == []
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_validate.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/validate.py` を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_validate.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/validate.py tests/test_validate.py && git commit -m "予報の点検"`

### Task 11: 予備の予報（backup.py・backup.yml）

**Files:** Create `scraper/backup.py`、`.github/workflows/backup.yml`、`tests/test_backup.py`

**Interfaces:**
- Consumes：`ai.ask`・`parse_json`・`count_today`、`digest.digest`、`forecast.finalize`、`validate.check`
- Produces：`backup.MAX_PER_DAY = 40`、`backup.system_prompt() -> str`（PREDICT.md の 3・6 の節と、返してほしい JSON の形 `{"mu", "sigma", "summary", "points"}`）
- `backup.targets(games: list[dict], have: set[str], now: datetime, hours: float = 3.0) -> list[dict]`：予報が無く、締切が「now＋20分」より後で「now＋hours」以内の試合（ティップオフ順）
- `backup.make(game: dict, digest_text: str, now: datetime) -> dict | None`：phase "予備"・made_by "予備"・updates `[{"at": now, "text": "予備の予報（定期の予報が間に合わなかったため）"}]` の予報。API の失敗や欄の欠けは None
- CLI：`python scraper/backup.py --write`：今日の対象を、今日の件数が MAX_PER_DAY に達するまで作り、finalize と check を通ったものだけ書く。API の失敗が3回続いたら打ち切って終了コード1
- backup.yml：cron `"5 23 * * *"` と `"5 0-10 * * *"`（日本時間8:05〜19:05の毎時）と workflow_dispatch。`concurrency: backup`。checkout → python → pip → `python scraper/backup.py --write` → 書いた予報があれば commit（"predict <日付> 予備"）→ push_retry。`ANTHROPIC_API_KEY` を渡す

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_targets():
    now = datetime(2026, 12, 5, 9, 5, tzinfo=JST)
    g = lambda gid, dl: {"gid": gid, "tipoff": dl[11:16], "deadline": dl}
    games = [g("a", "2026-12-05T09:20:00+09:00"), g("b", "2026-12-05T11:55:00+09:00"), g("c", "2026-12-05T14:25:00+09:00"), g("d", "2026-12-05T11:55:00+09:00")]
    assert [x["gid"] for x in backup.targets(games, {"d"}, now)] == ["b"]     # a は締切間近、c は3時間より先、d は予報あり

def test_make_reads_json(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *a, **k: '{"mu": 4.0, "sigma": 12.0, "summary": "横浜BCがやや上回る見込みだ。", "points": ["ホームで5勝2敗", "島根は連戦"]}')
    p = backup.make(GAME, "材料", NOW)
    assert (p["phase"], p["made_by"], p["mu"]) == ("予備", "予備", 4.0)

def test_make_returns_none_on_bad_json(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *a, **k: "わかりません")
    assert backup.make(GAME, "材料", NOW) is None
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_backup.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/backup.py` と backup.yml を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_backup.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add scraper/backup.py tests/test_backup.py .github/workflows/backup.yml && git commit -m "予備の予報"`

### Task 12: 採点と台帳（score.py）

**Files:** Create `scraper/score.py`、`tests/test_scoring.py`

**Interfaces:**
- Consumes：予報ファイル、Game、Result、BGame、オッズの記録、`bands.option_for`、`teams.match`
- Produces：`score.STRATEGIES = {"◎": ["◎"], "◎〇": ["◎", "〇"], "◎〇▲": ["◎", "〇", "▲"]}`、`score.DEFAULT = "◎〇▲"`
- `score.stake_return(row: dict, strategy: str = DEFAULT) -> tuple[int, int] | None`：row は台帳の1行（honmei・taikou・tanana・status・win_no・payout_yen）。不成立と結果待ちは None。当せんは（200×口数, 選んだ番号に win_no があれば payout_yen、無ければ0）。特払は（200×口数, payout_yen×口数）
- `score.score_game(pred, game, res, bgame, odds_last, options, today: str) -> dict | None`：台帳の1行。res が無いときは、試合日が today の2日前以前で、bgame が FINAL で、締切前のオッズの記録があれば、`option_for` の番号とそのオッズ×200（四捨五入）で est=1 の行。そうでなければ None（結果待ち）
- `score.build_ledger(root: Path) -> list[dict]`（予報ファイルのある試合だけ。日付・gid の順）、`score.write_ledger(rows, path)`（列は「データの形」の順）
- `score.summary(rows: list[dict], strategy: str, since: str) -> dict`：`{"games", "hits", "stake", "ret", "roi"（小数1桁の%。購入0なら None）, "cancelled", "hit_honmei"（◎が当たった試合の数）}`
- CLI：`python scraper/score.py`（results_ledger.csv を作り直す）。`python tests/test_scoring.py`（公開の前に走らせる。決まりの検算と、台帳が予報と結果から計算し直したものと同じかの照合。照合のずれは警告だけ）

- [ ] **Step 1: 失敗するテストを書く**

```python
ROW = {"date": "20261204", "honmei": 6, "taikou": 5, "tanana": 7, "status": "当せん", "win_no": 6, "payout_yen": 760}
# PRED：GAME（0440-51・20261204）の予報で marks は ◎6・〇5・▲7。GAME・OPTS・tmp_root はこのファイルか conftest に置く

def test_hit_with_payout():
    assert score.stake_return(ROW) == (600, 760)
    assert score.stake_return(ROW, "◎") == (200, 760) and score.stake_return(ROW, "◎〇") == (400, 760)

def test_miss():
    assert score.stake_return(dict(ROW, win_no=12)) == (600, 0)

def test_special_payout():                     # 特払：買った口数の分だけ特払金
    assert score.stake_return(dict(ROW, status="特払", win_no=None, payout_yen=140)) == (600, 420)

def test_cancelled_excluded():
    rows = [ROW, dict(ROW, status="不成立", win_no=None, payout_yen=None)]
    assert score.stake_return(rows[1]) is None
    s = score.summary(rows, "◎〇▲", "20261201")
    assert (s["games"], s["cancelled"], s["stake"], s["ret"], s["roi"]) == (1, 1, 600, 760, 126.7)

def test_no_forecast_not_scored(tmp_root):   # 予報ファイルの無い試合と、ある試合を1つずつ置いたデータ
    assert [r["gid"] for r in score.build_ledger(tmp_root)] == ["0440-51"]

def test_estimated_payout():
    odds = {"odds": [2.0] * 5 + [3.8] + [2.0] * 10}
    bg = {"state": "FINAL", "home_score": 91, "away_score": 67}
    row = score.score_game(PRED, GAME, None, bg, odds, OPTS, today="20261207")
    assert (row["win_no"], row["payout_yen"], row["est"]) == (6, 760, 1)
    assert score.score_game(PRED, GAME, None, bg, odds, OPTS, today="20261205") is None   # まだ2日たっていない
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_scoring.py -v` / Expected: FAIL
- [ ] **Step 3: `scraper/score.py` を作り、test_scoring.py の `__main__` に台帳の照合を足す**（keiba-ai の tests/test_scoring.py と同じ形）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_scoring.py -v && python tests/test_scoring.py` / Expected: PASS と「採点の決まり: OK」
- [ ] **Step 5: Commit** — `git add scraper/score.py tests/test_scoring.py && git commit -m "採点と台帳"`

### Task 13: サイトの枠・試合ページ・日付ページ

見た目は frontend-design のスキルを読んでから作る（色は下の2色を軸に。読みやすさを優先し、飾りは控えめ）。

**Files:** Create `site/config.py`、`site/sitekit.py`、`site/build.py`、`site/assets/style.css`、`site/assets/app.js`（テーマの切り替えと「上へ」だけ）、`tests/fixtures/site/`（4試合の小さなデータ）、`tests/test_site.py`

**Interfaces:**
- Consumes：`score.build_ledger`・`stake_return`・`summary`、`form.team_form`、`bands.label`、`teams.match`
- Produces（config.py。ここ以外に同じ値を書かない）：

```python
SITE_NAME = "スコア予報"
HEADER_SUB = "Bリーグの全試合をAIが予報"            # 名前・ロゴのそばに商品名を入れない
DESC = "WINNER対象のBリーグ（B.PREMIER・B.ONE）全試合をAIが予報し、外れも含めた的中率と回収率を公開しています。Jリーグは2月の再開から予報します。"
DOMAIN = "www.scoreyoho.com"; BASE_URL = f"https://{DOMAIN}"; REPO = "https://github.com/bunbunbunzai/scoreyoho"
X_URL = "https://x.com/scoreyoho"; IG_URL = "https://www.instagram.com/scoreyoho/"
SISTER = ("競馬全頭ログ", "https://www.ai-keiba-log.com/")
OFFICIAL_URL = "https://www.toto-dream.com/"
HELP_URL = "https://www.ncasa-japan.jp/you-do/treatment/treatment-map/"
GA_ID = os.environ.get("GA_ID", ""); CONTACT_MAIL = os.environ.get("CONTACT_MAIL", "")
STATS_FROM = "20261210"   # 成績を数え始める日。Task 17 で公開初日に直す
OG_DAYS = 30
BRAND = "#0b5cad"; ACCENT = "#f26b1d"      # ホーム勝ちの帯は BRAND、アウェイ勝ちの帯は ACCENT
FOOT_DISCLAIMER = "予報は情報提供を目的としたもので、的中や利益を保証するものではありません。くじの購入はご自身の判断と責任で行ってください。"
FOOT_AGE = "19歳未満の方はスポーツくじを購入できません。"
FOOT_TM = "WINNERは独立行政法人日本スポーツ振興センターの商標です。当サイトはJSC・各リーグ・各クラブとは関係ありません。"
```

- `sitekit.fmt_md(d: str) -> str`（"20261204" → "12月4日（金）"）、`sitekit.roi_text(stake: int, ret: int) -> str`（購入0は「—」、ほかは "126.7%"）
- `sitekit.result_line(row: dict | None, deadline_passed: bool) -> str`：row が無く締切前は「試合前」、締切後は「結果待ち」。不成立は「不成立（試合中止）」。当せんは `f"{hs}-{as}　{label}　{◎的中|〇的中|▲的中|外れ}（◎〇▲を各200円：購入600円・払戻{ret:,}円）"`、est=1 なら末尾に「※払戻は推定」。購入・払戻は `score.stake_return(row)` で出す（計算を2か所に書かない）
- `sitekit.lead_text(game: dict, pred: dict, options: list[dict]) -> str`：`f"{md}{tipoff}ティップオフ（{venue}）。AIの予報では「{◎の選択肢}」が最も起きやすく、{p}%。"`
- `build.page(title: str, body: str, path: str, desc: str = "", noindex: bool = False, og_image: str = "/og/default.png") -> str`：keiba-ai の page() と同じ組み立て（canonical・OG・twitter・GA_ID があるときだけ計測タグ）。ヘッダーは SITE_NAME と HEADER_SUB、ナビは「今日の予報」「予報の答え合わせ」「予報の方法」。フッターは FOOT_DISCLAIMER・FOOT_AGE と HELP_URL（「困ったときの相談先（依存症対策全国センター）」）・FOOT_TM・「くじの購入と正式な結果は公式サイト（OFFICIAL_URL）で」・姉妹サイト・X・運営者情報・プライバシー・お問い合わせ
- `build.write(path: str, html: str) -> None`、`build.load(root: Path) -> dict`（Game・予報・台帳・Options・BGame をまとめて読む。キーは games・preds・ledger・options・bgames）、`build.build_game(g: dict, pred: dict, row: dict | None, data: dict) -> None`、`build.build_day(date: str, data: dict) -> None`、`build.main()`（出力先は環境変数 `SITE_OUT`、既定 `_site`。「今日」は `common.now_jst()`）
- 試合ページ `/game/<gid>/`（予報ファイルがある試合だけ）：題名 `f"{home} vs {away}の予報（{md}・{league}）｜スコア予報"`。h1 `f"{home} vs {away}"`、lead_text、「スコア予報」（ホーム勝ち8行・アウェイ勝ち8行。選択肢の文・帯・%・印）、「見立て」（summary と points）、「チームの調子」（両チームの team_form の勝敗・ホーム／アウェイ・平均点差・直近5試合・前の試合からの日数）、「予報の更新」（updates）、「結果」（result_line）
- 日付ページ `/day/<YYYYMMDD>/`：題名 `f"{md}のBリーグ全試合の予報｜スコア予報"`。リーグごとに時刻・対戦・◎の選択肢（予報ファイルが無ければ「予報なし」）・自信度・結果

- [ ] **Step 1: 失敗するテストを書く**（fixtures/site：20261204 に 0440-51＝◎的中・払戻1,040円、0440-52＝不成立、0440-53＝予報なし、20261205 に 0441-51＝試合前。`NOW_JST=2026-12-05T10:00`）

```python
def test_footer_has_required_notes(site):     # site：fixtures/site で build.main() を走らせた出力
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert config.FOOT_TM in t and config.FOOT_AGE in t and config.HELP_URL in t

def test_no_deep_links_to_official(site):
    for f in site.rglob("*.html"):
        t = f.read_text()
        assert "store.toto-dream.com" not in t and not re.search(r'href="https://www\.toto-dream\.com/[^"]', t)

def test_header_has_no_product_names(site):
    head = re.search(r"<header.*?</header>", (site / "index.html").read_text(), re.S).group(0)
    assert not re.search("WINNER|toto|BIG|DUNK|スポーツくじ", head)

def test_game_page_shows_forecast_and_result(site):
    t = (site / "game/0440-51/index.html").read_text()
    assert "スコア予報" in t and "見立て" in t and "◎的中" in t and "払戻1,040円" in t

def test_game_page_cancelled(site):
    assert "不成立（試合中止）" in (site / "game/0440-52/index.html").read_text()

def test_day_page_no_forecast(site):
    assert "予報なし" in (site / "day/20261204/index.html").read_text()
    assert not (site / "game/0440-53").exists()

def test_no_odds_or_votes_shown(site):         # fixtures の odds に入れた 26.1 と、投票率の「44 %」
    t = (site / "game/0440-51/index.html").read_text()
    assert "26.1" not in t and "投票率" not in t
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_site.py -v` / Expected: FAIL
- [ ] **Step 3: config.py・sitekit.py・build.py（枠・試合・日付）・style.css・app.js を作る**（sitekit の関数は tests/test_site.py に単体のテストも置く）
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_site.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git add site tests && git commit -m "サイトの枠・試合ページ・日付ページ"`

### Task 14: トップ・予報の答え合わせ・買い方別・説明ページ・サイトマップ・RSS

**Files:** Modify `site/build.py`、`site/sitekit.py`、`tests/test_site.py`

**Interfaces:**
- Consumes：`score.summary`・`STRATEGIES`、Task 13 の page・write
- Produces：`sitekit.next_day(games_by_date: dict[str, list[dict]], now: datetime) -> str | None`：締切前の試合がある、いちばん近い日付
- トップ `/`：題名 `"スコア予報｜Bリーグ全試合のスコアをAIが予報"`、description は DESC。冒頭に DESC、「次の試合日の予報」（next_day の試合のカード：時刻・リーグ・対戦・◎の選択肢と%・自信度。予報がまだなら「予報は前日の夜（21時台）に出します。」）、「直近の答え合わせ」（台帳の最新の日付の試合）、「これまでの成績」（STATS_FROM 以降の ◎〇▲ の回収率・◎の的中率・試合数）
- `/results/`「予報の答え合わせ」：全体（summary の DEFAULT）、リーグ別・月別・自信度別、不成立の件数、直近50試合の表（日付・対戦・◎〇▲・結果・購入・払戻）
- `/strategy/`「買い方別の回収率」：3つの買い方の試合数・的中・購入・払戻・回収率
- `/about/`「予報の方法」：材料は公式の記録だけ、AI が決めるのは点差の見込みとばらつき、16通りの確率の出し方（正規分布・延長の扱い）、◎〇▲は確率の上位3つ、自信度の基準（40%・36%）、出す時刻（前日夜・当日朝・予備）、締切の20分前より後は変えない、採点の決まり（◎〇▲各200円・不成立は除く）、けが人の情報はまだ材料に無いこと、Jリーグは2月から
- `/operator/`・`/privacy/`（GA を使うときの説明）・`/contact/`（CONTACT_MAIL が空なら X の DM を案内）・`/404.html`
- `/sitemap.xml`（noindex 以外の全ページ。lastmod つき）、`/robots.txt`（全部許可と Sitemap の行）、`/feed.xml`（新しい試合ページ30件）、`/build-stats.json`（`sitekit.dir_stats` と同じ形：bytes・files・built）

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_next_day():
    gb = {"20261204": [{"deadline": "2026-12-04T18:55:00+09:00"}], "20261205": [{"deadline": "2026-12-05T11:55:00+09:00"}]}
    assert sitekit.next_day(gb, datetime(2026, 12, 3, 22, 0, tzinfo=JST)) == "20261204"
    assert sitekit.next_day(gb, datetime(2026, 12, 4, 19, 0, tzinfo=JST)) == "20261205"
    assert sitekit.next_day(gb, datetime(2026, 12, 6, 9, 0, tzinfo=JST)) is None

def test_top_shows_next_day(site):     # NOW 2026-12-05T10:00 → 20261205 の 0441-51（予報あり）
    assert "/game/0441-51/" in (site / "index.html").read_text()

def test_results_page_counts_cancelled(site):
    assert "不成立" in (site / "results/index.html").read_text()

def test_sitemap_lists_game_pages(site):
    t = (site / "sitemap.xml").read_text()
    assert f"{config.BASE_URL}/game/0440-51/" in t and "/game/0440-53/" not in t
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_site.py -v` / Expected: FAIL（新しいテストだけ）
- [ ] **Step 3: ページを足す**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest tests/test_site.py -v` / Expected: PASS
- [ ] **Step 5: Commit** — `git commit -am "トップ・答え合わせ・説明ページ・サイトマップ"`

### Task 15: 共有画像・IndexNow・できたサイトの点検

**Files:** Copy-and-adapt `site/og.py`・`site/imgutil.py`・`site/indexnow.py`・`site/fonts/`（keiba-ai から）。Create `site/indexnow_key.txt`、`tests/site_smoke.py`。Modify `site/build.py`

**Interfaces:**
- Produces：`og.game_image(out: Path, date_txt: str, league: str, home: str, away: str, top_label: str, top_pct: int, result: str | None) -> None`（1200×630。上に SITE_NAME、色は config.BRAND・ACCENT）、`og.site_image(out, title, lines)`（/og/default.png）
- `indexnow.HOST = config.DOMAIN`（ほかは keiba-ai と同じ。build.py が `_site/indexnow-state.json` を書く）。鍵は `python -c "import secrets; print(secrets.token_hex(16))"` で作って indexnow_key.txt に置き、build が `/<鍵>.txt` を出す
- build：試合日から OG_DAYS 日以内の試合ページだけ試合の画像を作り、ほかは /og/default.png
- `tests/site_smoke.py <サイトのフォルダ>`：全HTMLに title・description・canonical があること、フッターの3つの文と相談先、ヘッダーに商品名が無いこと、公式の深いリンクが無いこと、sitemap.xml と feed.xml が読めること、build-stats.json があること。問題を1行ずつ出し、あれば終了コード1（標準ライブラリだけで動かす）

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_site.py` に足す）

```python
def test_og_image_size(site):
    from PIL import Image
    assert Image.open(site / "og/game/0441-51.png").size == (1200, 630)

def test_smoke_passes(site):
    assert subprocess.run([sys.executable, "tests/site_smoke.py", str(site)]).returncode == 0
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_site.py -v` / Expected: FAIL（新しいテストだけ）
- [ ] **Step 3: 画像・IndexNow・点検を作る**
- [ ] **Step 4: 通ることを確かめる** — Run: `pytest -q` / Expected: 全部 PASS
- [ ] **Step 5: Commit** — `git add site tests && git commit -m "共有画像・IndexNow・サイトの点検"`

### Task 16: 自動運用（取得・採点・公開・通知・大きさの見張り）

**Files:** Create `scripts/daily.sh`、`scripts/daily_plan.sh`、`scripts/check_runs.py`、`.github/workflows/daily.yml`・`pages.yml`・`alert.yml`・`size.yml`、`tests/test_daily_plan.py`

**Interfaces:**
- Produces：`bash scripts/daily_plan.sh <phase> <date> <schedule>` → `phase=…` と `date=…` を出す（keiba-ai と同じ作り。phase は morn・noon・eve・night。cron からの決め方は下の表。night が0時を過ぎて始まったら前日。`NOW_EPOCH` でテストできる）
- `bash scripts/daily.sh <phase> <date>`：
  - morn：`toto.py list` → `toto.py odds --date <今日>` → `odds --date <明日>` → `bleague.py --league premier` → `--league one` → `toto.py results --weeks 2` → `score.py`
  - noon：`toto.py list` → `toto.py odds --date <今日>`
  - eve：`toto.py list` → `toto.py odds --date <明日>` → `odds --date <今日>`
  - night：`toto.py results --weeks 2` → `bleague.py --league premier` → `--league one` → `score.py`
  - 途中で失敗しても残りは続け、最後に失敗があれば終了コード1
- daily.yml：cron（UTC）と phase の対応。2本目は1本目が遅れたり落ちたりしたときの予備で、`data/runs/<date>-<phase>.done` があれば何もしない

| phase | 日本時間 | cron（1本目／予備） |
|---|---|---|
| morn | 7:10 | `"10 22 * * *"` ／ `"50 22 * * *"` |
| noon | 12:40 | `"40 3 * * *"` ／ `"20 4 * * *"` |
| eve | 18:20 | `"20 9 * * *"` ／ `"0 10 * * *"` |
| night | 22:50 | `"50 13 * * *"` ／ `"30 14 * * *"` |

  手順：checkout → python 3.12 → pip → daily_plan.sh → 完了印があれば終わり → daily.sh → 完了印を書く → `git add data results_ledger.csv && git commit -m "data <date> <phase>"` → push_retry。workflow_dispatch（phase・date）。`concurrency: daily`（打ち切らない）
- pages.yml：keiba-ai の pages.yml を元に、push の対象を `predictions/**`・`data/winner/**`・`data/bleague/**`・`results_ledger.csv`・`site/**` にし、日付の切り替え `"3 15 * * *"` と workflow_dispatch。checkout は `fetch-depth: 0`。build の前に `python scraper/validate.py --frozen --days 3`（違反なら公開しない）と `python tests/test_scoring.py`。build → `python tests/site_smoke.py _site` → IndexNow → 公開（失敗したら45秒待って1回やり直す）。`concurrency: {group: pages, cancel-in-progress: false}`（打ち切ると、こまめな push のときに公開が終わらないまま続くため — Claudeの判断）。環境変数 GA_ID・CONTACT_MAIL は repository variables から
- alert.yml：keiba-ai と同じ。見張る workflow は daily・backup・pages・size。毎日 1:23 JST の見張りは `check_runs.py --date <前日>`（試合のあった日に morn と night の完了印があるか）と、最後の公開から6時間以上たっていないか
- size.yml：keiba-ai と同じ。URL は `https://www.scoreyoho.com/build-stats.json`、800MB で失敗

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_daily_plan.py`）

```python
@pytest.mark.parametrize("sched,now,want", [
    ("10 22 * * *", "2026-12-04T07:10", ("morn", "20261204")),
    ("20 9 * * *", "2026-12-04T18:20", ("eve", "20261204")),
    ("30 14 * * *", "2026-12-05T00:10", ("night", "20261204")),    # 0時を過ぎた予備の night は前日
])
def test_plan(sched, now, want):
    assert run_plan("", "", sched, now) == want            # run_plan：NOW_EPOCH を付けて daily_plan.sh を呼ぶ小さな関数

def test_plan_rejects_bad_phase():
    with pytest.raises(subprocess.CalledProcessError):
        run_plan("lunch", "", "", "2026-12-04T12:00")
```

- [ ] **Step 2: 失敗を確かめる** — Run: `pytest tests/test_daily_plan.py -v` / Expected: FAIL
- [ ] **Step 3: スクリプトとワークフローを作る**
- [ ] **Step 4: 確かめる** — Run: `pytest -q && bash -n scripts/*.sh && python -c "import yaml,glob; [yaml.safe_load(open(f)) for f in glob.glob('.github/workflows/*.yml')]"`（pyyaml が無ければ入れる）/ Expected: 全部 PASS、構文エラーなし
- [ ] **Step 5: Commit と試運転** — `git add -A && git commit -m "自動運用" && git push` → `gh workflow run daily.yml -f phase=morn` → 終わったら `git pull` して data/winner/games・odds・results.json・bleague・results_ledger.csv ができていることを確かめる

### Task 17: 公開の準備（ドメイン・定期タスク・最初の予報）

- [ ] **Step 1: ユーザーにお願いする**（済んでいなければ）：scoreyoho.com を取得して Cloudflare に追加。DNS は `www` を `bunbunbunzai.github.io` への CNAME、`scoreyoho.com` を GitHub Pages の A レコード（185.199.108.153・185.199.109.153・185.199.110.153・185.199.111.153）にし、どちらもプロキシなし（DNS only）。リポジトリの Settings → Pages で独自ドメイン `www.scoreyoho.com` と「Enforce HTTPS」。任意で repository variables に GA_ID・CONTACT_MAIL
- [ ] **Step 2: 成績の開始日を決める** — site/config.py の STATS_FROM を、最初に予報を公開する試合日にする。Commit
- [ ] **Step 3: 最初の予報を出す** — 次の試合日について PREDICT.md の手順を手で1回通す（digest → 予報を書く → forecast → validate → push）。Expected：pages が成功し、https://www.scoreyoho.com/ に次の試合日の予報が出る
- [ ] **Step 4: 定期タスクを登録する**（create_trigger。ユーザーの承認が要る。モデルは Opus — 設計書8.11）
  - 「スコア予報 前日夜の予報」：`CRON_TZ=Asia/Tokyo 13 21 * * *`。依頼文「リポジトリ bunbunbunzai/scoreyoho の PREDICT.md に沿って、前日夜の回として翌日の全試合の予報を書き、検証して push する。対象が無ければ何もしない。最後に、予報した試合数と問題を報告する。」
  - 「スコア予報 当日朝の予報」：`CRON_TZ=Asia/Tokyo 53 7 * * *`。依頼文は同じで「当日朝の回として、当日の未予報の試合と前日夜の予報の見直し」
- [ ] **Step 5: 1日回して確かめる** — 試合のあった翌朝に、results_ledger.csv に行が増え、/results/ の数字が台帳と合い、alert の Issue が無いことを確かめる
- [ ] **Step 6: JSC への連絡文を用意する** — 設計書10章のとおり、リンクを張った連絡のメール文（宛先 toto-koho@jpnsport.go.jp、サイト名・URL・リンク先 https://www.toto-dream.com/ ・運営者・連絡先）を docs/jsc-link-mail.md に書き、ユーザーに渡す（送るのはユーザー）
