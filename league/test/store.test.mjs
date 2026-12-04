// node --test：「AI vs あなた」の記録と採点（SQLite は node:sqlite で Durable Object の形に包む）
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import { League, LeagueError } from "../src/store.js";

const JST = (s) => Date.parse(s + "+09:00");

function make(nowStr) {
  const db = new DatabaseSync(":memory:");
  const sql = {
    exec(q, ...b) {
      const st = db.prepare(q);
      const rows = /^\s*(SELECT|WITH)/i.test(q) ? st.all(...b) : (st.run(...b), []);
      return { toArray: () => rows };
    },
  };
  const clock = { t: JST(nowStr) };
  const files = {};
  const loads = [];
  const lg = new League(sql, () => clock.t, async (p) => { loads.push(p); return files[p] ?? null; });
  return { lg, files, loads, at: (s) => { clock.t = JST(s); }, clock };
}

const game = (ai, result = null, deadline = "2026-12-05T18:55:00+09:00") =>
  ({ sport: "basket", league: "B.PREMIER", home: "横浜BC", away: "島根", deadline, ai, result });
const hit = (win_no, payout_yen, margin) => ({ status: "当せん", win_no, payout_yen, margin, est: 0 });

const ver = (text) => createHash("sha256").update(text).digest("hex").slice(0, 12);

/** その日のデータ（サイトが配る文字列）と、index.json の版（その文字列の sha256 の先頭12文字）を置く */
function publish(files, date, games) {
  const text = JSON.stringify({ date, games });
  files[`/vsgame/${date}.json`] = text;
  const idx = files["/vsgame/index.json"] ? JSON.parse(files["/vsgame/index.json"]) : { days: {} };
  idx.days[date] = ver(text);
  files["/vsgame/index.json"] = JSON.stringify(idx);
  return ver(text);
}

async function user(lg, name, ip = "1.1.1.1") {
  const { token } = await lg.register(ip);
  const uid = await lg.auth(token);
  if (name) lg.setName(uid, name);
  return uid;
}

const is = (status) => (e) => e instanceof LeagueError && e.status === status;

test("register, name and auth", async () => {
  const { lg } = make("2026-12-05T10:00:00");
  const { token } = await lg.register("1.1.1.1");
  const uid = await lg.auth(token);
  assert.ok(uid);
  await assert.rejects(() => lg.auth("nope"), is(401));
  await assert.rejects(() => lg.auth(""), is(401));
  assert.equal(lg.setName(uid, "スコア太郎").name, "スコア太郎");
  const b = await user(lg, null, "1.1.1.2");
  assert.throws(() => lg.setName(b, "ｽｺｱ太郎"), is(409));        // 全角・半角の違いは同じ名前
  assert.equal(lg.setName(uid, "スコア次郎").name, "スコア次郎");  // 自分の名前は変えられる
  assert.equal(lg.setName(b, "スコア太郎").name, "スコア太郎");    // 空いた名前は使える
});

test("register is limited per IP per hour", async () => {
  const { lg, at } = make("2026-12-05T10:00:00");
  for (let i = 0; i < 5; i++) await lg.register("9.9.9.9");
  await assert.rejects(() => lg.register("9.9.9.9"), is(429));
  await lg.register("8.8.8.8");
  at("2026-12-05T11:00:01");
  await lg.register("9.9.9.9");
});

test("pick before the deadline, change it, and refuse after", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(12) });
  const uid = await user(lg, "スコア太郎");
  assert.deepEqual(await lg.pick(uid, "20261205", "0441-51", 12), { gid: "0441-51", no: 12, deadline: "2026-12-05T18:55:00+09:00" });
  await lg.pick(uid, "20261205", "0441-51", 4);
  assert.equal(lg.myPick(uid, "0441-51").no, 4);
  for (const bad of [0, 17, 2.5, "x", null]) await assert.rejects(() => lg.pick(uid, "20261205", "0441-51", bad), is(400));
  await assert.rejects(() => lg.pick(uid, "20261205", "9999-99", 4), is(404));
  await assert.rejects(() => lg.pick(uid, "2026-12-05", "0441-51", 4), is(400));
  const nameless = await user(lg, null, "2.2.2.2");
  await assert.rejects(() => lg.pick(nameless, "20261205", "0441-51", 4), is(400));
  assert.equal(lg.myPick(nameless, "0441-51").no, null);
});

test("pick at the deadline is refused", async () => {
  const { lg, files, at } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(12) });
  const uid = await user(lg, "スコア太郎");
  await lg.pick(uid, "20261205", "0441-51", 4);
  at("2026-12-05T18:55:00");
  await assert.rejects(() => lg.pick(uid, "20261205", "0441-51", 5), is(409));
  assert.equal(lg.myPick(uid, "0441-51").no, 4);
});

test("picks are limited to 30 per minute per player", async () => {
  const { lg, files, at } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(12) });
  const uid = await user(lg, "スコア太郎");
  for (let i = 0; i < 30; i++) await lg.pick(uid, "20261205", "0441-51", (i % 16) + 1);
  await assert.rejects(() => lg.pick(uid, "20261205", "0441-51", 1), is(429));
  at("2026-12-05T10:01:00");
  await lg.pick(uid, "20261205", "0441-51", 2);
});

test("sync re-reads only changed days and re-scores without doubling", async () => {
  const { lg, files, loads, at } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(2) });
  const uid = await user(lg, "スコア太郎");
  await lg.pick(uid, "20261205", "0441-51", 4);
  assert.deepEqual((await lg.sync()).read, ["20261205"]);
  loads.length = 0;
  assert.deepEqual((await lg.sync()).read, []);                       // 版が同じ日は読まない
  assert.ok(!loads.includes("/vsgame/20261205.json"));
  at("2026-12-05T22:00:00");
  publish(files, "20261205", { "0441-51": game(2, hit(4, 940, 12)) });
  await lg.sync();
  let me = lg.me(uid, "202612");
  assert.deepEqual([me.games, me.stake, me.ret, me.hits, me.w], [1, 200, 940, 1, 1]);
  await lg.sync();                                                     // 同じ版でもう一度
  me = lg.me(uid, "202612");
  assert.deepEqual([me.games, me.ret], [1, 940]);
  publish(files, "20261205", { "0441-51": game(2, hit(4, 1000, 12)) });   // 払戻が直った
  await lg.sync();
  me = lg.me(uid, "202612");
  assert.deepEqual([me.games, me.stake, me.ret], [1, 200, 1000]);
  assert.deepEqual(lg.myPick(uid, "0441-51").graded, { stake: 200, ret: 1000, hit: true, vs: "win" });
});

test("failed load keeps the old version", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  files["/vsgame/index.json"] = JSON.stringify({ days: { "20261205": "abcdef012345" } });   // 日のファイルはまだ読めない
  assert.deepEqual((await lg.sync()).read, []);
  publish(files, "20261205", { "0441-51": game(2) });
  assert.deepEqual((await lg.sync()).read, ["20261205"]);
  delete files["/vsgame/index.json"];
  assert.deepEqual(await lg.sync(), { read: [], closed: [] });          // index が読めない回は何もしない
});

test("me and board numbers", async () => {
  const { lg, files, at } = make("2026-12-05T10:00:00");
  const ids = Array.from({ length: 12 }, (_, i) => `g${String(i + 1).padStart(2, "0")}`);
  publish(files, "20261205", Object.fromEntries(ids.map((g) => [g, game(1)])));
  const a = await user(lg, "エース", "3.3.3.1"), b = await user(lg, "ビー", "3.3.3.2");
  const aPicks = { g01: 4, g02: 5, g03: 12, g04: 1, g05: 4, g06: 4 };
  for (const g of ids) await lg.pick(a, "20261205", g, aPicks[g] ?? 9);
  for (const g of ["g01", "g02", "g03", "g04", "g07", "g08", "g09", "g10", "g11"]) await lg.pick(b, "20261205", g, 4);
  at("2026-12-05T23:00:00");
  const results = {
    g01: game(2, hit(4, 1000, 12)),                   // A 的中・AIより近い（勝ち）
    g02: game(4, hit(4, 1000, 12)),                   // A 外れ・AIが的中（負け）
    g03: game(12, hit(12, 800, -12)),                 // 同じ番号（引き分け）
    g04: game(2, { status: "特払", win_no: null, payout_yen: 150, margin: 5, est: 0 }),   // 特払（的中には数えない）
    g05: game(1, { status: "不成立", win_no: null, payout_yen: null, margin: null, est: 0 }),
    g06: game(1, null),                               // 結果待ち
  };
  for (const g of ids.slice(6)) results[g] = game(1, hit(1, 500, 2));
  publish(files, "20261205", results);
  await lg.sync();
  const me = lg.me(a, "202612");
  assert.deepEqual([me.name, me.games, me.stake, me.ret, me.hits, me.w, me.l, me.d], ["エース", 10, 2000, 1950, 2, 1, 8, 1]);
  assert.equal(me.roi, 0.975);
  assert.equal(me.recent.length, 10);
  assert.equal(lg.me(b, "202612").games, 9);
  const bd = lg.board("202612");
  assert.equal(bd.final, false);
  assert.equal(bd.min_games, 10);
  assert.equal(bd.players, 2);
  assert.deepEqual(bd.rows.map((r) => [r.rank, r.title, r.name, r.games, r.hits, r.w, r.l, r.d]), [[1, "1位", "エース", 10, 2, 1, 8, 1]]);
  assert.deepEqual([bd.ai.games, bd.ai.stake, bd.ai.ret], [10, 2000, 4950]);
});

test("before the deadline only your own pick is visible", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(2) });
  const a = await user(lg, "エース", "4.4.4.1"), b = await user(lg, "ビー", "4.4.4.2");
  await lg.pick(a, "20261205", "0441-51", 4);
  await lg.pick(b, "20261205", "0441-51", 9);
  await lg.sync();
  const bd = lg.board("202612");
  assert.deepEqual([bd.rows.length, bd.players, bd.ai.games], [0, 0, 0]);
  assert.equal(lg.myPick(b, "0441-51").no, 9);
  assert.equal(lg.me(a, "202612").recent.length, 1);
  assert.ok(!JSON.stringify(lg.me(a, "202612")).includes("ビー"));
});

test("month closes on the 4th and is frozen", async () => {
  const { lg, files, at } = make("2026-12-31T10:00:00");
  const ids = Array.from({ length: 10 }, (_, i) => `h${i}`);
  const dl = "2026-12-31T18:55:00+09:00";
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, null, dl)])));
  const a = await user(lg, "エース");
  for (const [i, g] of ids.entries()) await lg.pick(a, "20261231", g, i < 5 ? 4 : 5);
  at("2027-01-01T08:00:00");
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, hit(4, 1000, 12), dl)])));
  await lg.sync();
  assert.equal(lg.board("202612").final, false);
  at("2027-01-03T23:59:00");
  await lg.sync();
  assert.equal(lg.board("202612").final, false);
  at("2027-01-04T00:00:00");
  assert.deepEqual((await lg.sync()).closed, ["202612"]);
  const fin = lg.board("202612");
  assert.equal(fin.final, true);
  assert.equal(fin.rows[0].roi, 2.5);
  at("2027-01-04T00:10:00");
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, hit(5, 9000, 17), dl)])));  // 締めた後の訂正
  assert.deepEqual((await lg.sync()).read, []);
  assert.deepEqual(lg.board("202612"), fin);
});

test("removePlayer drops the player everywhere", async () => {
  const { lg, files, at } = make("2026-12-31T10:00:00");
  const ids = Array.from({ length: 10 }, (_, i) => `h${i}`);
  const dl = "2026-12-31T18:55:00+09:00";
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, null, dl)])));
  const a = await user(lg, "わるいな");
  for (const g of ids) await lg.pick(a, "20261231", g, 4);
  at("2027-01-04T01:00:00");
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, hit(4, 1000, 12), dl)])));
  await lg.sync();
  await lg.sync();
  assert.equal(lg.board("202612").rows.length, 1);
  assert.throws(() => lg.removePlayer("いないひと"), is(404));
  assert.deepEqual(lg.removePlayer("わるいな"), { removed: true });
  assert.equal(lg.board("202612").rows.length, 0);
  assert.equal(lg.myPick(a, "h0").no, null);
});

// ---- 最終レビューの指摘（2026-12-04） ----

test("a stale day file is not saved under a new version", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(2) });
  const uid = await user(lg, "スコア太郎");
  await lg.pick(uid, "20261205", "0441-51", 4);
  await lg.sync();
  const oldText = files["/vsgame/20261205.json"];
  publish(files, "20261205", { "0441-51": game(2, hit(4, 940, 12)) });
  const newText = files["/vsgame/20261205.json"];
  files["/vsgame/20261205.json"] = oldText;                    // 配信が、新しい版の index と古い中身を返した
  assert.deepEqual((await lg.sync()).read, []);
  assert.equal(lg.me(uid, "202612").games, 0);
  files["/vsgame/20261205.json"] = newText;
  assert.deepEqual((await lg.sync()).read, ["20261205"]);
  assert.equal(lg.me(uid, "202612").ret, 940);
});

test("junk picks do not use up everyone's limit", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { "0441-51": game(2) });
  for (let u = 0; u < 10; u++) {
    const junk = await user(lg, `じゃま${u}`, `5.5.5.${u}`);
    for (let i = 0; i < 30; i++) await assert.rejects(() => lg.pick(junk, "20261205", "nope", 4), is(404));
  }
  const ok = await user(lg, "ふつう", "6.6.6.6");
  assert.equal((await lg.pick(ok, "20261205", "0441-51", 4)).no, 4);
});

test("registration limit counts an IPv6 /64 as one place", async () => {
  const { lg } = make("2026-12-05T10:00:00");
  for (let i = 0; i < 5; i++) await lg.register(`2001:db8:1:2::${i + 1}`);
  await assert.rejects(() => lg.register("2001:db8:1:2:ffff::9"), is(429));
  await lg.register("2001:db8:1:3::1");
});

test("IP marks are salted and purged after an hour", async () => {
  const { lg, at } = make("2026-12-05T10:00:00");
  await lg.register("7.7.7.7");
  const keys = lg.all("SELECT k FROM limits").map((r) => r.k).join(" ");
  const hour = Math.floor(JST("2026-12-05T10:00:00") / 3600e3);
  const plain = createHash("sha256").update(`7.7.7.7|${hour}`).digest("hex");
  assert.ok(keys.includes("reg:") && !keys.includes(plain));
  at("2026-12-05T11:00:01");
  await lg.sync();
  assert.equal(lg.all("SELECT k FROM limits").length, 0);
});

test("site outage while picking says so, and stored games still work", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  const uid = await user(lg, "スコア太郎");
  await assert.rejects(() => lg.pick(uid, "20261205", "0441-51", 4), is(503));   // サイトに届かない（対象外とは言わない）
  publish(files, "20261205", { "0441-51": game(2) });
  await lg.sync();
  delete files["/vsgame/20261205.json"];
  assert.equal((await lg.pick(uid, "20261205", "0441-51", 9)).no, 9);            // 取り込み済みの試合は、サイトが止まっていても選べる
});

test("removePlayer works after a rename and re-ranks the confirmed board", async () => {
  const { lg, files, at } = make("2026-12-31T10:00:00");
  const ids = Array.from({ length: 10 }, (_, i) => `h${i}`);
  const dl = "2026-12-31T18:55:00+09:00";
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, null, dl)])));
  const bad = await user(lg, "わるいなまえ", "8.8.8.1"), good = await user(lg, "ふつうさん", "8.8.8.2");
  for (const g of ids) { await lg.pick(bad, "20261231", g, 4); await lg.pick(good, "20261231", g, 5); }
  at("2027-01-04T01:00:00");
  publish(files, "20261231", Object.fromEntries(ids.map((g) => [g, game(4, hit(4, 1000, 12), dl)])));
  await lg.sync();
  let b = lg.board("202612");
  assert.deepEqual(b.rows.map((r) => [r.rank, r.name]), [[1, "わるいなまえ"], [2, "ふつうさん"]]);
  assert.ok(!/_uid|"u_/.test(JSON.stringify(b)));
  lg.setName(bad, "べつのなまえ");                                          // 確定のあとに名前を変えた
  assert.deepEqual(lg.removePlayer("わるいなまえ"), { removed: true });     // 確定した表に出ている名前で消せる
  b = lg.board("202612");
  assert.deepEqual(b.rows.map((r) => [r.rank, r.title, r.name]), [[1, "1位", "ふつうさん"]]);
  assert.equal(b.players, 1);
});

test("a player removed while the day loads gets no pick saved", async () => {
  const { lg, files } = make("2026-12-05T10:00:00");
  publish(files, "20261205", { g1: game(4) });
  const uid = await user(lg, "けされる人");
  let release;
  const gate = new Promise((r) => { release = r; });
  const load = lg.load;
  lg.load = async (p) => { await gate; return load(p); };          // 日のデータの読み込みを止めておく
  const picking = lg.pick(uid, "20261205", "g1", 3);
  lg.removePlayer("けされる人");                                    // 読み込みを待つあいだに消される
  release();
  await assert.rejects(picking, is(400));
  assert.equal(lg.one("SELECT COUNT(*) AS n FROM picks").n, 0);     // 消された人の選択が残らない
});
