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

// 実況：出来事から短い文を作る
function mk(evs, periods, extra = {}) {
  let h = 0, a = 0;
  const events = evs.map(([t, q, left, team, pts, kind]) => {
    if (team === "home") h += pts; else a += pts;
    return { t, q, left, team, pts, kind, home: h, away: a };
  });
  return { final: { home: h, away: a }, regulation: { home: h, away: a }, ot: false, band: 0,
           periods: periods.map(([home, away, len]) => ({ home, away, len: len || 600 })), events, ...extra };
}
const NAMES = { home: "神戸", away: "A千葉" };

test("commentary tells the story of the game", () => {
  const g = mk([[30, 1, 570, "home", 2, "2pt"], [60, 1, 540, "away", 3, "3pt"], [90, 1, 510, "home", 1, "ft1"],
                [120, 1, 480, "away", 3, "3pt"], [150, 1, 450, "away", 3, "3pt"], [180, 1, 420, "away", 2, "2pt"],
                [400, 1, 200, "away", 2, "2pt"], [900, 2, 300, "home", 3, "3pt"], [1500, 3, 300, "home", 2, "2pt"],
                [2350, 4, 50, "away", 3, "3pt"]], [[3, 13], [3, 0], [2, 0], [0, 3]]);
  const lines = GS.commentary(g, NAMES);
  const text = lines.map((l) => l.text).join("\n");
  for (const want of ["A千葉が3点シュートで逆転。2-3", "3-3の同点", "A千葉が8点連続", "A千葉のリードが10点に広がる",
                      "第1クォーター終了。3-13", "前半終了。6-13", "第3クォーター終了。8-13", "残り1分、8-13",
                      "試合終了。A千葉が8点差で勝利"]) {
    assert.ok(text.includes(want), `「${want}」が無い：\n${text}`);
  }
  for (const bad of ["絶対", "必ず", "確実", "鉄板"]) assert.ok(!text.includes(bad));
  for (let i = 1; i < lines.length; i++) assert.ok(lines[i].t >= lines[i - 1].t, "時刻の順");
});

test("commentary sends a tied game to overtime", () => {
  const g = mk([[100, 1, 500, "home", 2, "2pt"], [700, 2, 500, "away", 2, "2pt"], [2500, 5, 200, "home", 3, "3pt"]],
               [[2, 0], [0, 2], [0, 0], [0, 0], [3, 0, 300]], { ot: true, regulation: { home: 2, away: 2 } });
  const text = GS.commentary(g, NAMES).map((l) => l.text).join("\n");
  assert.ok(text.includes("同点で延長戦へ。"), text);
  assert.ok(text.includes("試合終了。神戸が3点差で勝利"), text);
});
