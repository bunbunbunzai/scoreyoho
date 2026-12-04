// node --test：「AI vs あなた」の採点とランキングのルール（純粋な関数だけ）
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
test("names: no invisible or direction characters, no operator look-alikes", () => {
  for (const bad of ["スコア​太郎", "‮abcdef", "運営公式", "管理者さん", "admin1", "スコア予報ファン", "AI公式", "ＡＩ太郎"])
    assert.throws(() => R.checkName(bad), (e) => e instanceof R.RuleError && e.status === 400, bad);
  assert.equal(R.checkName("aiko").name, "aiko");
  assert.equal(R.checkName("あいこ").name, "あいこ");
});
