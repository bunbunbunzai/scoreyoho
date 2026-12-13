// サッカーのシミュレーションの計算（site/assets/soccersim.js）。予報と同じ確率になるか、出来事の並びと時計の形が正しいか。
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const SS = require("../../site/assets/soccersim.js");

const D = { home: "柏", away: "福岡", lh: 1.6, la: 0.9 };
const SHOTS = ["goal", "saved", "wide", "block", "post"];
const count = (xs, f) => xs.filter(f).length;

test("outcomeNo is the official numbering", () => {
  const want = [[1, 0, 1], [2, 0, 2], [2, 1, 3], [3, 0, 4], [3, 1, 5], [3, 2, 6], [4, 0, 7], [4, 3, 7], [7, 1, 7],
    [0, 1, 8], [0, 2, 9], [1, 2, 10], [0, 3, 11], [1, 3, 12], [2, 3, 13], [1, 4, 14], [3, 5, 14],
    [0, 0, 15], [1, 1, 16], [2, 2, 17], [3, 3, 18], [5, 5, 18]];
  for (const [h, a, no] of want) assert.equal(SS.outcomeNo(h, a), no, `${h}-${a}`);
});

test("same seed, same game", () => {
  assert.deepEqual(SS.makeGame(D, 42), SS.makeGame(D, 42));
  assert.notDeepEqual(SS.makeGame(D, 42).events, SS.makeGame(D, 43).events);
});

test("scores follow the forecast", () => {
  // 予報（scraper/soccer.raw_probs）と同じ値（%）。2万回で、18通りそれぞれの割合が ±1.2 ポイント以内
  for (const [p, want] of [
    [{ lh: 1.6, la: 0.9 }, [13.13, 10.51, 9.46, 5.6, 5.04, 2.27, 7.8, 7.39, 3.32, 5.32, 1.0, 1.6, 1.28, 1.25, 8.21, 11.82, 4.26, 0.75]],
    [{ lh: 1.0, la: 1.8 }, [6.08, 3.04, 5.47, 1.01, 1.82, 1.64, 1.72, 10.95, 9.85, 9.85, 5.91, 5.91, 2.96, 10.72, 6.08, 10.95, 4.93, 1.1]]]) {
    const n = Array(19).fill(0), N = 20000;
    const r = SS.rng(7);
    for (let i = 0; i < N; i++) { const s = SS.drawScore(r, p.lh, p.la); n[SS.outcomeNo(s[0], s[1])]++; }
    for (let no = 1; no <= 18; no++) {
      assert.ok(Math.abs(n[no] / N * 100 - want[no - 1]) <= 1.2, `lh=${p.lh} の番号${no}：${(n[no] / N * 100).toFixed(2)}% と予報 ${want[no - 1]}%`);
    }
  }
});

function check(g) {
  const ev = g.events;
  assert.equal(ev[0].type, "kickoff");
  assert.equal(ev[ev.length - 1].type, "ft");
  assert.equal(ev[ev.length - 1].t, g.total);
  for (let i = 1; i < ev.length; i++) assert.ok(ev[i].t >= ev[i - 1].t, "時刻の順");
  assert.ok(ev.every((e) => e.t >= 0 && e.t <= g.total && typeof e.text === "string" && e.text.length > 0));
  assert.equal(count(ev, (e) => e.type === "ht"), 1);
  assert.equal(count(ev, (e) => e.type === "second"), 1);
  assert.equal(ev.find((e) => e.type === "ht").t, g.half);
  const run = [0, 0];
  for (const e of ev.filter((x) => x.type === "goal")) {
    run[e.side === "home" ? 0 : 1]++;
    assert.deepEqual(e.score, run, "得点の出来事ごとの、そこまでのスコア");
    assert.ok(e.t > 0 && e.t < g.total && e.t !== g.half);
  }
  assert.deepEqual(run, g.score);
  assert.equal(g.no, SS.outcomeNo(g.score[0], g.score[1]));
  assert.equal(g.half, (45 + g.added[0]) * 60);
  assert.equal(g.total, g.half + (45 + g.added[1]) * 60);
  assert.ok(g.added[0] >= 1 && g.added[0] <= 4 && g.added[1] >= 2 && g.added[1] <= 6);
  for (const i of [0, 1]) {
    const side = i ? "away" : "home";
    assert.equal(g.stats.shots[i], count(ev, (e) => e.side === side && SHOTS.includes(e.type)));
    assert.equal(g.stats.onTarget[i], count(ev, (e) => e.side === side && (e.type === "goal" || e.type === "saved")));
    assert.equal(g.stats.corners[i], count(ev, (e) => e.side === side && e.type === "corner"));
    assert.ok(g.stats.shots[i] >= g.stats.onTarget[i] && g.stats.onTarget[i] >= g.score[i]);
  }
  assert.equal(g.stats.poss[0] + g.stats.poss[1], 100);
  assert.ok(g.stats.poss[0] >= 35 && g.stats.poss[0] <= 65);
}

test("events are in order and the goals add up", () => {
  for (let seed = 1; seed <= 300; seed++) check(SS.makeGame(D, seed));
});

test("a goalless game and a rout stay consistent", () => {
  for (let seed = 1; seed <= 40; seed++) {
    const nil = SS.makeGame(D, seed, [0, 0]);
    check(nil);
    assert.equal(nil.no, 15);
    assert.ok(nil.events[nil.events.length - 1].text.includes("0-0"));
    const rout = SS.makeGame(D, seed, [7, 0]);
    check(rout);
    assert.equal(rout.no, 7);
    const many = SS.makeGame(D, seed, [5, 6]);
    check(many);
    assert.equal(many.no, 14);
  }
});

test("goal lines say how the score changed", () => {
  const g = SS.makeGame(D, 3, [2, 1]);
  const goals = g.events.filter((e) => e.type === "goal");
  assert.ok(goals[0].text.includes("先制") && goals[0].text.includes(goals[0].side === "home" ? "柏" : "福岡"));
  assert.ok(goals.every((e) => e.text.includes(e.score.join("-"))));
  assert.ok(g.events[g.events.length - 1].text.includes("柏 2-1 福岡"));
});

test("no line names a player or a shirt number", () => {
  for (let seed = 1; seed <= 60; seed++) {
    for (const e of SS.makeGame(D, seed).events) assert.ok(!/背番号|\d+番|選手名/.test(e.text), e.text);
  }
});

test("clock text", () => {
  const g = SS.makeGame(D, 5);
  const h = g.half;
  assert.equal(SS.clockText(g, 0), "前半 1分");
  assert.equal(SS.clockText(g, 22 * 60 + 10), "前半 23分");
  assert.equal(SS.clockText(g, 44 * 60 + 59), "前半 45分");
  assert.equal(SS.clockText(g, 45 * 60 + 30), "前半 45+1分");
  assert.equal(SS.clockText(g, h), "後半 46分");
  assert.equal(SS.clockText(g, h + 44 * 60 + 59), "後半 90分");
  assert.equal(SS.clockText(g, h + 45 * 60 + 70), "後半 90+2分");
  assert.equal(SS.clockText(g, g.total), "試合終了");
  assert.equal(SS.minuteLabel(g, 22 * 60 + 10), "23分");
  assert.equal(SS.minuteLabel(g, h + 45 * 60 + 70), "90+2分");
});

test("statsAt counts what has happened so far", () => {
  const g = SS.makeGame(D, 11, [2, 1]);
  assert.deepEqual(SS.statsAt(g, 0), { score: [0, 0], shots: [0, 0], onTarget: [0, 0], corners: [0, 0] });
  const end = SS.statsAt(g, g.total);
  assert.deepEqual(end, { score: g.score, shots: g.stats.shots, onTarget: g.stats.onTarget, corners: g.stats.corners });
  const first = g.events.find((e) => e.type === "goal");
  assert.equal(SS.statsAt(g, first.t - 1).score[0] + SS.statsAt(g, first.t - 1).score[1], 0);
  assert.equal(SS.statsAt(g, first.t).score[0] + SS.statsAt(g, first.t).score[1], 1);
});

test("ball legs cover the whole game and stay on the pitch", () => {
  for (let seed = 1; seed <= 80; seed++) {
    const g = SS.makeGame(D, seed);
    const legs = SS.makeLegs(g, seed);
    assert.equal(legs[0].t0, 0);
    assert.equal(legs[legs.length - 1].t1, g.total);
    for (let i = 0; i < legs.length; i++) {
      const L = legs[i];
      assert.ok(L.t1 > L.t0, "長さがある");
      if (i) assert.equal(L.t0, legs[i - 1].t1, "すき間が無い");
      for (const v of [L.x0, L.x1]) assert.ok(v >= -3 && v <= 108, `x=${v}`);
      for (const v of [L.y0, L.y1]) assert.ok(v >= -2 && v <= 70, `y=${v}`);
    }
    // 得点のとき、ボールはその時刻に相手のゴールの中にある（ホームは右のゴールへ攻める向きで書く）
    for (const e of g.events.filter((x) => x.type === "goal")) {
      const L = legs.find((x) => x.t1 === e.t && x.kind === "shot");
      assert.ok(L, "得点の時刻で終わるシュート");
      assert.ok(e.side === "home" ? L.x1 > 105 : L.x1 < 0);
      assert.ok(L.y1 > 30.3 && L.y1 < 37.7);
    }
  }
});

test("ballAt moves along the legs", () => {
  const g = SS.makeGame(D, 9), legs = SS.makeLegs(g, 9);
  const L = legs[3];
  const mid = SS.ballAt(legs, (L.t0 + L.t1) / 2);
  assert.ok(Math.abs(mid.x - (L.x0 + L.x1) / 2) < 1e-6 && Math.abs(mid.y - (L.y0 + L.y1) / 2) < 1e-6);
  assert.equal(mid.side, L.side);
  const end = SS.ballAt(legs, g.total + 5);
  assert.equal(end.x, legs[legs.length - 1].x1);
});

test("speaker reads the newest waiting line and never cuts a line", () => {
  const spoken = [];
  let speaking = false;
  class Utter { constructor(text) { this.text = text; this.onend = null; this.onerror = null; } }
  const synth = { speak(u) { speaking = true; spoken.push(u); }, cancel() { throw new Error("読んでいる途中で切らない"); } };
  const sp = SS.speaker(synth, Utter);
  sp.say("1行目");
  sp.say("2行目");
  sp.say("3行目");
  assert.deepEqual(spoken.map((u) => u.text), ["1行目"]);
  spoken[0].onend();
  assert.deepEqual(spoken.map((u) => u.text), ["1行目", "3行目"]);      // 待っていた行のうち、いちばん新しいものを読む
  spoken[1].onend();
  assert.equal(spoken.length, 2);
  sp.stop();
  assert.ok(speaking);
});

test("nextSpeed：押したものだけが効き、同じものをもう一度でふつうに戻る", () => {
  assert.equal(SS.nextSpeed(1, 0.5), 0.5);
  assert.equal(SS.nextSpeed(0.5, 0.5), 1);
  assert.equal(SS.nextSpeed(0.5, 2), 2);
  assert.equal(SS.nextSpeed(4, 0.5), 0.5);
});

// ---- 選手名（D.players があるとき）----
const POS = ["GK", "DF", "DF", "DF", "DF", "MF", "MF", "MF", "MF", "FW", "FW"];
const mkSide = (t) => POS.map((pos, i) => ({ n: `${t}選手${i}フルネーム`, s: `${t}${i}`, pos }));
const DP = { ...D, players: { home: mkSide("甲"), away: mkSide("乙") } };
const allShort = [...DP.players.home, ...DP.players.away].map((p) => p.s);

test("players do not change the draw (score, times, types, sides)", () => {
  for (let seed = 1; seed <= 60; seed++) {
    const a = SS.makeGame(D, seed), b = SS.makeGame(DP, seed);
    assert.deepEqual(b.score, a.score);
    assert.equal(b.no, a.no);
    assert.deepEqual(b.stats, a.stats);
    assert.deepEqual(b.events.map((e) => [e.t, e.type, e.side]), a.events.map((e) => [e.t, e.type, e.side]));
    assert.deepEqual(SS.makeLegs(b, seed), SS.makeLegs(a, seed));
  }
});

test("without players (or with a short roster) the text is unchanged and has no who", () => {
  const short = { ...D, players: { home: mkSide("甲"), away: mkSide("乙").slice(0, 10) } };
  for (let seed = 1; seed <= 20; seed++) {
    const a = SS.makeGame(D, seed), b = SS.makeGame(short, seed);
    assert.deepEqual(b, a);
    assert.ok(a.events.every((e) => !("who" in e)));
  }
});

test("shots and goals carry who and the display name; the others stay team-only", () => {
  let shots = 0, goals = 0;
  const seen = new Set();
  for (let seed = 1; seed <= 200; seed++) {
    const g = SS.makeGame(DP, seed), plain = SS.makeGame(D, seed);
    g.events.forEach((e, i) => {
      if (SHOTS.includes(e.type)) {
        shots++;
        assert.ok(Number.isInteger(e.who) && e.who >= 1 && e.who <= 10, `who=${e.who}`);   // GK（0）にならない
        seen.add(e.who);
        const nm = (e.side === "home" ? "柏" : "福岡") + "・" + DP.players[e.side][e.who].s;
        assert.ok(e.text.startsWith(e.type === "goal" ? "ゴール！" + nm + "が" : nm + "、"), e.text);
        if (e.type === "goal") goals++;
        assert.equal(e.text.replace(nm, e.side === "home" ? "柏" : "福岡"), plain.events[i].text);   // 名前を除けば同じ文
      } else {
        assert.ok(!("who" in e));
        assert.equal(e.text, plain.events[i].text);
        assert.ok(!allShort.some((s) => e.text.includes(s)), e.text);
      }
    });
  }
  assert.ok(shots > 500 && goals > 100);
  assert.ok(seen.size === 10);
});

test("shooter weights favour forwards over defenders", () => {
  const c = { FW: 0, MF: 0, DF: 0 };
  for (let seed = 1; seed <= 400; seed++) SS.makeGame(DP, seed).events.forEach((e) => { if (e.who != null) c[POS[e.who]]++; });
  // 重みは FW 5・MF 3・DF 1、人数は 2・4・4 → 1人あたりで FW > MF > DF
  assert.ok(c.FW / 2 > c.MF / 4 && c.MF / 4 > c.DF / 4, JSON.stringify(c));
});

test("same seed, same names", () => {
  assert.deepEqual(SS.makeGame(DP, 5), SS.makeGame(DP, 5));
});

test("malformed rosters are treated as no players at all", () => {
  const good = { home: mkSide("甲"), away: mkSide("乙") };
  const noS = mkSide("乙"); delete noS[3].s;
  const emptyS = mkSide("乙"); emptyS[2].s = "";
  const noN = mkSide("乙"); delete noN[1].n;
  const bad = [
    { home: good.home, away: good.away.slice(0, 10) },
    { home: good.home, away: noS },
    { home: good.home, away: emptyS },
    { home: good.home, away: noN },
    { home: good.home },
    { home: good.home, away: [...good.away, good.away[0]] },
    "x", 5, null, [],
  ];
  for (const players of bad) {
    for (let seed = 1; seed <= 10; seed++) {
      const a = SS.makeGame(D, seed), b = SS.makeGame({ ...D, players }, seed);
      assert.deepEqual(b, a);
      assert.equal(SS.rosterOf({ ...D, players }), null);
    }
  }
  assert.ok(SS.rosterOf(DP));
});
