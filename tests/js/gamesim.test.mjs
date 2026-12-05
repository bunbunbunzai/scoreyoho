// 試合シミュレーションの抽選（site/assets/gamesim.js）。予報と同じ確率になるか、点数と時計の形が正しいか。
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const GS = require("../../site/assets/gamesim.js");

const BANDS = [[1, "home", 1, 3], [2, "home", 4, 6], [3, "home", 7, 9], [4, "home", 10, 14], [5, "home", 15, 19], [6, "home", 20, 24],
  [7, "home", 25, 29], [8, "home", 30, null], [9, "away", 1, 3], [10, "away", 4, 6], [11, "away", 7, 9], [12, "away", 10, 14],
  [13, "away", 15, 19], [14, "away", 20, 24], [15, "away", 25, 29], [16, "away", 30, null]]
  .map(([no, side, lo, hi]) => ({ no, side, lo, hi }));
const P = { mu: -1, sigma: 15, total: 165 };
const sum = (xs) => xs.reduce((a, b) => a + b, 0);

test("bandOf", () => {
  assert.equal(GS.bandOf(5, BANDS), 2);
  assert.equal(GS.bandOf(-30, BANDS), 16);
  assert.equal(GS.bandOf(3, BANDS), 1);
  assert.equal(GS.bandOf(-1, BANDS), 9);
  assert.equal(GS.bandOf(30, BANDS), 8);
  assert.equal(GS.bandOf(0, BANDS), 0);
});

test("same seed, same game", () => {
  assert.deepEqual(GS.draw(P, 42), GS.draw(P, 42));
  assert.notDeepEqual(GS.draw(P, 42), GS.draw(P, 43));
});

test("margins follow the forecast", () => {
  // 予報（scraper/forecast.band_probs）と同じ値。1万回で各帯の割合が ±1.5 ポイント以内
  for (const [p, want] of [[{ mu: -1, sigma: 15, total: 165 }, [9, 7, 7, 9, 7, 4, 2, 2, 9, 8, 7, 10, 8, 5, 3, 3]],
                           [{ mu: 6.5, sigma: 12, total: 165 }, [11, 10, 10, 15, 11, 7, 4, 3, 9, 6, 5, 5, 3, 1, 0, 0]]]) {
    const n = Array(17).fill(0);
    for (let s = 1; s <= 10000; s++) n[GS.bandOf(GS.draw(p, s).final.home - GS.draw(p, s).final.away, BANDS)]++;
    assert.equal(n[0], 0, "引き分けは無い");
    for (let no = 1; no <= 16; no++) {
      assert.ok(Math.abs(n[no] / 100 - want[no - 1]) <= 1.5, `mu=${p.mu} の帯${no}：${n[no] / 100}% と予報 ${want[no - 1]}%`);
    }
  }
});

test("scores add up and the clock runs forward", () => {
  for (let s = 1; s <= 300; s++) {
    const g = GS.draw(P, s);
    for (const side of ["home", "away"]) {
      assert.equal(sum(g.events.filter((e) => e.team === side).map((e) => e.pts)), g.final[side]);
      assert.equal(sum(g.periods.map((q) => q[side])), g.final[side]);
    }
    let t = 0, h = 0, a = 0;
    for (const e of g.events) {
      assert.ok(e.t >= t, "時計が戻らない");
      t = e.t;
      assert.ok(e.q >= 1 && e.q <= g.periods.length && e.left >= 0 && e.left <= g.periods[e.q - 1].len);
      if (e.team === "home") h += e.pts; else a += e.pts;
      assert.equal(e.home, h);
      assert.equal(e.away, a);
      assert.ok(["3pt", "2pt", "ft2", "ft1", "and1", "miss"].includes(e.kind));
    }
    assert.ok(t <= sum(g.periods.map((q) => q.len)));
    assert.deepEqual(g.periods.slice(0, 4).map((q) => q.len), [600, 600, 600, 600]);
  }
});

test("overtime only after a regulation tie", () => {
  let ots = 0;
  for (let s = 1; s <= 2000; s++) {
    const g = GS.draw({ mu: 0, sigma: 8, total: 160 }, s);
    assert.equal(g.ot, g.regulation.home === g.regulation.away);
    assert.notEqual(g.final.home, g.final.away);
    if (g.ot) {
      ots++;
      assert.ok(Math.abs(g.final.home - g.final.away) <= 3);
      assert.equal(g.periods.length, 5);
      assert.equal(g.periods[4].len, 300);
    } else {
      assert.equal(g.periods.length, 4);
    }
  }
  assert.ok(ots > 20, "sigma=8 なら規定での同点は5%ほど起きる");
});

test("lopsided forecasts still make valid games", () => {
  for (const mu of [25, -28]) {
    for (let s = 1; s <= 200; s++) {
      const g = GS.draw({ mu, sigma: 8, total: 160 }, s);
      for (const q of g.periods) assert.ok(q.home >= 0 && q.away >= 0);
      assert.ok(g.final.home >= 45 && g.final.away >= 45);
      assert.ok(g.final.home + g.final.away <= 260);
      assert.equal(g.band, GS.bandOf(g.final.home - g.final.away, BANDS));
    }
  }
});
