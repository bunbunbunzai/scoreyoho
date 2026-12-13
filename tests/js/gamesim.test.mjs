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

// ---- 最終レビューの指摘（コートの形・実況の数字・攻撃の交互・ブザーの得点） ----
const C = GS.court;
const dist = (p) => Math.hypot(p[0], p[1]);   // ゴールの中心からの距離（m）

test("three-pointers start beyond the arc and twos inside", () => {
  for (let i = 0; i < 600; i++) {
    assert.ok(dist(C.shotSpot("3pt", i)) >= 6.8, `3pt ${i}: ${C.shotSpot("3pt", i)}`);
    assert.ok(dist(C.shotSpot("and1", i)) < 6.6 && dist(C.shotSpot("2pt", i)) < 6.6, `2pt ${i}`);
  }
});

test("a missed shot ends away from the basket, a made one in it", () => {
  for (let i = 0; i < 50; i++) {
    const from = C.shotSpot(i % 2 ? "3pt" : "2pt", i);
    assert.ok(dist(C.ballOnShot(from, true, i, 1)) <= 0.05);
    assert.ok(dist(C.ballOnShot(from, false, i, 1)) >= 0.8);
  }
});

test("free throws show ten separate players", () => {
  const s = C.ftSpots(), all = s.off.concat(s.def);
  assert.equal(all.length, 10);
  for (let i = 0; i < 10; i++) for (let j = i + 1; j < 10; j++) assert.ok(Math.hypot(all[i][0] - all[j][0], all[i][1] - all[j][1]) >= 0.6);
});

test("possessions alternate within a period and few quarters end with a basket at the buzzer", () => {
  let periods = 0, buzzer = 0;
  for (let s = 1; s <= 300; s++) {
    const g = GS.draw(P, s);
    for (let i = 1; i < g.events.length; i++) {
      if (g.events[i].q === g.events[i - 1].q) assert.notEqual(g.events[i].team, g.events[i - 1].team, `seed ${s} event ${i}`);
    }
    g.periods.forEach((_, k) => {
      const evs = g.events.filter((e) => e.q === k + 1);
      periods++;
      if (evs.length && evs[evs.length - 1].pts > 0 && evs[evs.length - 1].left <= 1) buzzer++;
    });
  }
  assert.ok(buzzer / periods < 0.15, `ブザーと同時の得点が ${(100 * buzzer / periods).toFixed(1)}%`);
});

test("lead lines state the actual lead on the scoreboard", () => {
  for (let s = 1; s <= 200; s++) {
    const g = GS.draw(P, s);
    for (const l of GS.commentary(g, NAMES)) {
      const m = /のリードが(\d+)点に広がる。(\d+)-(\d+)/.exec(l.text);
      if (/のリードが/.test(l.text)) assert.ok(m && +m[1] === Math.abs(+m[2] - +m[3]), l.text);
    }
  }
});

test("players never stand on top of each other and stay on the court", () => {
  for (const kind of ["3pt", "2pt", "and1", "miss", "ft1", "ft2"]) {
    for (let i = 0; i < 400; i++) {
      const L = C.layout(kind, i), all = L.off.concat(L.def);
      for (let a = 0; a < 10; a++) {
        assert.ok(Math.abs(all[a][1]) <= 7.05 && all[a][0] >= -1.2 && all[a][0] <= 12.4, `${kind} ${i}: 選手${a}がコートの外 ${all[a]}`);
        for (let b = a + 1; b < 10; b++) {
          const d = Math.hypot(all[a][0] - all[b][0], all[a][1] - all[b][1]);
          assert.ok(d >= 0.6, `${kind} ${i}: 選手${a}と${b}が重なる（${d.toFixed(2)}m）`);
        }
      }
      const sh = L.off[L.seq[L.seq.length - 1]], want = C.shotSpot(kind, i);
      assert.deepEqual(sh, want, `${kind} ${i}: 最後にボールを持つ人がシュートの位置にいる`);
    }
  }
});

test("speech never cuts a line off and reads the newest waiting line next", () => {
  const spoken = [];
  let cancels = 0;
  const synth = { speaking: false, speak(u) { spoken.push(u); }, cancel() { cancels++; } };
  function Utter(t) { this.text = t; }
  const sp = GS.speaker(synth, Utter);
  const said = () => spoken.map((u) => u.text);
  sp.say("a"); sp.say("b"); sp.say("c");
  assert.deepEqual(said(), ["a"], "b と c は a を読み終えるまで待つ");
  assert.equal(cancels, 0, "読んでいる文は切らない");
  spoken[0].onend();
  assert.deepEqual(said(), ["a", "c"], "待っていたうちの新しい方だけを読む");
  spoken[1].onend();
  sp.say("d");
  assert.deepEqual(said(), ["a", "c", "d"]);
  sp.stop();
  assert.equal(cancels, 1);
  spoken[2].onend();                       // 止めたあとに届いた、前の文の終わりの知らせは無視する
  sp.say("e");
  assert.deepEqual(said(), ["a", "c", "d", "e"]);
});

test("nextSpeed：押したものだけが効き、同じものをもう一度でふつうに戻る", () => {
  assert.equal(GS.nextSpeed(1, 0.5), 0.5);
  assert.equal(GS.nextSpeed(0.5, 0.5), 1);
  assert.equal(GS.nextSpeed(0.5, 2), 2);
  assert.equal(GS.nextSpeed(4, 0.5), 0.5);
});

// ---- 選手名（Task 6） ----
const mkP = (t) => ({ home: [0, 1, 2, 3, 4].map((i) => ({ n: `${t}H${i}姓 名`, s: `${t}H${i}`, pos: "" })),
                      away: [0, 1, 2, 3, 4].map((i) => ({ n: `${t}A${i}姓 名`, s: `${t}A${i}`, pos: "" })) });
const PPN = { home: "神戸", away: "島根" };

test("assignPlayers：抽選した試合を変えない", () => {
  const a = GS.draw(P, 7), b = GS.assignPlayers(GS.draw(P, 7), 7);
  assert.deepEqual(b.final, a.final);
  assert.deepEqual(b.events.map((e) => [e.t, e.team, e.pts, e.kind]), a.events.map((e) => [e.t, e.team, e.pts, e.kind]));
  assert.ok(b.events.filter((e) => e.pts > 0).every((e) => Number.isInteger(e.who) && e.who >= 0 && e.who < 5));
});

test("assignPlayers：who はコートが描くシュート役の丸と同じ（同じ攻撃の番号で数える）", () => {
  for (const seed of [1, 7, 99]) {
    const g = GS.assignPlayers(GS.draw(P, seed), seed);
    g.events.forEach((e, i) => {
      if (!(e.pts > 0)) return;
      const L = GS.court.layout(e.kind, i, e.who), seq = L.seq;
      assert.equal(seq[seq.length - 1], e.who, `seed ${seed} 攻撃${i} ${e.kind}`);
      if (e.kind !== "ft1" && e.kind !== "ft2") assert.equal(GS.court.shooterSlot(e.kind, i), e.who);
    });
  }
});

test("assignPlayers：同じ種なら同じ割り当て", () => {
  assert.deepEqual(GS.assignPlayers(GS.draw(P, 5), 5), GS.assignPlayers(GS.draw(P, 5), 5));
});

test("commentary：players があると得点の文に「チーム名・表示名が」が入り、無ければ今までと同じ", () => {
  const g = GS.assignPlayers(GS.draw(P, 11), 11), pl = mkP("x");
  const plain = GS.commentary(g, PPN), named = GS.commentary(g, PPN, pl);
  assert.deepEqual(plain, GS.commentary(GS.draw(P, 11), PPN), "who の有無で無しの実況は変わらない");
  assert.equal(named.length, plain.length);
  const scoring = (l) => /で先制。|の同点。|で勝ち越し。|で逆転。/.test(l.text);
  assert.ok(named.filter(scoring).length > 0);
  named.filter(scoring).forEach((l) => assert.match(l.text, /^(神戸|島根)・x[HA][0-4]/));
  assert.ok(plain.filter(scoring).every((l) => !/・x/.test(l.text)));
});

test("commentary：連続得点・リード・試合終了の文には選手名が入らない", () => {
  for (const seed of [1, 2, 3, 4, 5, 6, 7, 8]) {
    const g = GS.assignPlayers(GS.draw(P, seed), seed);
    const re = /点連続|に広がる|試合終了。/;
    const named = GS.commentary(g, PPN, mkP("x")).filter((l) => re.test(l.text));
    assert.ok(named.length > 0);
    named.forEach((l) => assert.doesNotMatch(l.text, /・x[HA]/));
    assert.deepEqual(named, GS.commentary(g, PPN).filter((l) => re.test(l.text)));
  }
});

test("200試合で、得点した who が3種類以上", () => {
  const seen = new Set();
  for (let s = 0; s < 200; s++) GS.assignPlayers(GS.draw(P, s), s).events.forEach((e) => { if (e.pts > 0) seen.add(e.who); });
  assert.ok(seen.size >= 3, `who の種類 ${seen.size}`);
});

test("rosterOf：5人ずつそろった形だけ通し、崩れていれば null（名前は出さない）", () => {
  const ok = mkP("x");
  assert.equal(GS.rosterOf({ players: ok }), ok);
  const cut = (f) => { const q = JSON.parse(JSON.stringify(ok)); f(q); return { players: q }; };
  assert.equal(GS.rosterOf(cut((q) => q.away.pop())), null, "片方が4人");
  assert.equal(GS.rosterOf(cut((q) => q.home.push(q.home[0]))), null, "6人");
  assert.equal(GS.rosterOf(cut((q) => { delete q.home[2].s; })), null, "s が無い");
  assert.equal(GS.rosterOf(cut((q) => { q.away[1].s = ""; })), null, "s が空");
  assert.equal(GS.rosterOf(cut((q) => { q.away[1].n = 5; })), null, "n が文字列でない");
  assert.equal(GS.rosterOf(cut((q) => { q.home[0] = null; })), null, "要素が null");
  assert.equal(GS.rosterOf({ players: "x" }), null);
  assert.equal(GS.rosterOf({ players: { home: ok.home } }), null);
  assert.equal(GS.rosterOf({}), null);
  assert.equal(GS.rosterOf(null), null);
});

test("攻撃の一覧：i 番目は i 番目の出来事（種類・チーム）で、コートが名前を出す丸は who と同じ", () => {
  for (const seed of [2, 13, 77, 150]) {
    const g = GS.assignPlayers(GS.draw(P, seed), seed), ps = GS.court.possessions(g);
    assert.equal(ps.length, g.events.length);
    g.events.forEach((e, i) => {
      assert.equal(ps[i].kind, e.kind); assert.equal(ps[i].team, e.team); assert.equal(ps[i].q, e.q); assert.equal(ps[i].pts, e.pts);
      if (!(e.pts > 0)) return;
      const seq = GS.court.layout(ps[i].kind, i, e.who).seq;
      assert.equal(seq[seq.length - 1], e.who, `seed ${seed} 攻撃${i}`);
    });
  }
});
