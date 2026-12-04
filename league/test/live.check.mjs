// 本番の「AI vs あなた」サーバーを、サイトと同じ形で確かめる（GitHub の league-check から動かす）。
//   MODE=read（既定）：CORS と、今月の順位（AIの成績）だけ。登録しない。夜の取得のあとに動かすと、採点が見える。
//   MODE=full：上に加えて、登録・名前・選ぶ・変える・締切後は409・登録なしは401・自分の成績。
//              確認用の参加者（「確認用」＋数字）を1人作って残す。消すのは league-admin。
// 環境変数：API（サーバーの URL）、SITE（試合のデータを読むサイト。既定は https://www.scoreyoho.com）
import assert from "node:assert/strict";

const API = (process.env.API || "").replace(/\/$/, "");
const SITE = (process.env.SITE || "https://www.scoreyoho.com").replace(/\/$/, "");
const MODE = process.env.MODE || "read";
const URL_RE = /^(https:\/\/[A-Za-z0-9.-]+|http:\/\/(127\.0\.0\.1|localhost))(:\d+)?$/;
if (!URL_RE.test(API) || !URL_RE.test(SITE) || !["read", "full"].includes(MODE)) {
  console.error(`使い方：API=https://… MODE=read|full node test/live.check.mjs（API=${API} SITE=${SITE} MODE=${MODE}）`);
  process.exit(2);
}

const now = Date.now();
const jstDay = (ms) => new Date(ms + 9 * 3600e3).toISOString().slice(0, 10).replace(/-/g, "");
const month = jstDay(now).slice(0, 6);
const ok = (label, extra = "") => console.log("OK", label, extra);

async function call(method, path, { body, token, origin = "https://www.scoreyoho.com" } = {}) {
  const headers = { origin };
  if (body) headers["content-type"] = "application/json";
  if (token) headers.authorization = `Bearer ${token}`;
  const r = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(20_000) });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* 空 */ }
  return { status: r.status, json, text };
}

async function siteJson(path) {
  const r = await fetch(`${SITE}${path}?t=${Math.floor(now / 60000)}`, { signal: AbortSignal.timeout(20_000) });
  assert.equal(r.status, 200, `${SITE}${path} が読めない`);
  return r.json();
}

/** サイトの /vsgame/ から、締切まで15分以上ある試合と、締切を過ぎた試合を1つずつ探す */
async function findGames() {
  const idx = await siteJson("/vsgame/index.json");
  let open = null, closed = null;
  for (const date of Object.keys(idx.days || {}).sort()) {
    const day = await siteJson(`/vsgame/${date}.json`);
    for (const [gid, g] of Object.entries(day.games || {})) {
      const dl = Date.parse(g.deadline);
      if (!open && dl - now > 15 * 60e3) open = { date, gid, ...g };
      if (dl < now - 60e3) closed = { date, gid, ...g };
    }
  }
  return { open, closed };
}

async function main() {
  for (const origin of ["https://www.scoreyoho.com", "http://localhost:8765"]) {
    const r = await fetch(`${API}/api/register`, { method: "OPTIONS", headers: { origin }, signal: AbortSignal.timeout(20_000) });
    assert.equal(r.headers.get("access-control-allow-origin"), origin, `CORS：${origin}`);
  }
  const evil = await fetch(`${API}/api/register`, { method: "OPTIONS", headers: { origin: "https://evil.example" }, signal: AbortSignal.timeout(20_000) });
  assert.notEqual(evil.headers.get("access-control-allow-origin"), "https://evil.example");
  ok("CORS：サイトと手元だけ");

  const bd = await call("GET", `/api/board?month=${month}`);
  assert.equal(bd.status, 200, bd.text);
  ok(`今月の順位（${month}）`, JSON.stringify({ final: bd.json.final, players: bd.json.players, ranked: bd.json.rows.length, ai: bd.json.ai }));
  if (MODE === "read") return;

  const { open, closed } = await findGames();
  assert.ok(open, "締切まで15分以上ある試合がサイトに無い");
  assert.ok(closed, "締切を過ぎた試合がサイトに無い");
  const reg = await call("POST", "/api/register", { body: {} });
  assert.equal(reg.status, 200, reg.text);
  const token = reg.json.token;
  const name = "確認用" + String(1000 + Math.floor(Math.random() * 9000));
  const nm = await call("POST", "/api/name", { body: { name }, token });
  assert.equal(nm.json?.name, name, nm.text);
  const p1 = await call("POST", "/api/pick", { body: { date: open.date, gid: open.gid, no: 3 }, token });
  assert.equal(p1.status, 200, p1.text);
  const p2 = await call("POST", "/api/pick", { body: { date: open.date, gid: open.gid, no: 12 }, token });
  assert.equal(p2.json?.no, 12, p2.text);
  assert.equal((await call("GET", `/api/pick?gid=${encodeURIComponent(open.gid)}`, { token })).json?.no, 12);
  const late = await call("POST", "/api/pick", { body: { date: closed.date, gid: closed.gid, no: 3 }, token });
  assert.equal(late.status, 409, late.text);
  assert.equal((await call("POST", "/api/pick", { body: { date: open.date, gid: open.gid, no: 3 } })).status, 401);
  ok("登録・名前・選ぶ・変える・締切後は409・登録なしは401",
     `（${open.home} vs ${open.away} ${open.date}、締切後：${closed.home} vs ${closed.away}）`);

  const me = await call("GET", `/api/me?month=${month}`, { token });
  assert.equal(me.status, 200, me.text);
  assert.equal(me.json.name, name);
  assert.ok(JSON.stringify(me.json).includes(open.gid), "自分の成績に、選んだ試合が無い");
  ok("自分の成績に、選んだ試合が出る");
  console.log(`CHECK_PLAYER=${name}`);
}

main().then(() => console.log("全部OK"), (e) => { console.error("NG", e.message || e); process.exitCode = 1; });
