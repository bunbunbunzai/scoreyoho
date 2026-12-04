// node test/api.e2e.mjs：手元の Workers（wrangler dev --local）を起こして、HTTP で通しの確認をする。
// 架空の /vsgame/ を返す小さなサーバーを 127.0.0.1:8790 に立て、Worker の DATA_ORIGIN をそこに向ける。
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import http from "node:http";
import assert from "node:assert/strict";
import { writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const DIR = fileURLToPath(new URL("..", import.meta.url));
const DATA_PORT = 8790, API_PORT = 8787, API = `http://127.0.0.1:${API_PORT}`;
const ADMIN = "test-admin-token";
// 毎回まっさらな保存先で動かす（前の回の試合や登録の回数が残らないように）
const STATE = mkdtempSync(join(tmpdir(), "vs-e2e-"));

const jstIso = (ms) => new Date(ms + 9 * 3600e3).toISOString().slice(0, 19) + "+09:00";
const now = Date.now();
const today = new Date(now + 9 * 3600e3).toISOString().slice(0, 10).replace(/-/g, "");
const month = today.slice(0, 6);
const game = (deadline, ai, result = null) =>
  ({ sport: "basket", league: "B.PREMIER", home: "横浜BC", away: "島根", deadline, ai, result });

// サイトと同じく、版は日のファイルの中身の sha256 の先頭12文字
const files = {};
function publish(games) {
  const text = JSON.stringify({ date: today, games });
  files[`/vsgame/${today}.json`] = text;
  files["/vsgame/index.json"] = JSON.stringify({ days: { [today]: createHash("sha256").update(text).digest("hex").slice(0, 12) } });
}
publish({ "e2e-open": game(jstIso(now + 3 * 3600e3), 4), "e2e-closed": game(jstIso(now - 3600e3), 4) });

const data = http.createServer((req, res) => {
  const body = files[new URL(req.url, "http://x").pathname];
  res.writeHead(body ? 200 : 404, { "content-type": "application/json" });
  res.end(body ?? "{}");
});

let worker;
const checks = [];
const ok = (label) => { checks.push(label); console.log("OK", label); };

async function call(method, path, { body, token, origin } = {}) {
  const headers = { "content-type": "application/json" };
  if (token) headers.authorization = `Bearer ${token}`;
  if (origin) headers.origin = origin;
  const r = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* 空 */ }
  return { status: r.status, json, headers: r.headers };
}

async function main() {
  await new Promise((resolve) => data.listen(DATA_PORT, "127.0.0.1", resolve));
  writeFileSync(new URL("../.dev.vars", import.meta.url), `ADMIN_TOKEN=${ADMIN}\n`);
  worker = spawn("npx", ["wrangler", "dev", "--local", "--port", String(API_PORT), "--ip", "127.0.0.1", "--test-scheduled",
    "--persist-to", STATE, "--var", `DATA_ORIGIN:http://127.0.0.1:${DATA_PORT}`], { cwd: DIR, stdio: ["ignore", "pipe", "pipe"], detached: true,
      // 手元の配信（127.0.0.1）への読み込みが、環境の proxy を通らないように
      env: { ...process.env, NO_PROXY: "127.0.0.1,localhost", no_proxy: "127.0.0.1,localhost" } });
  let log = "";
  worker.stdout.on("data", (d) => { log += d; });
  worker.stderr.on("data", (d) => { log += d; });
  let up = false;
  for (let i = 0; i < 90 && !up; i++) {
    try { up = (await fetch(`${API}/api/board?month=${month}`)).status === 200; } catch { /* まだ */ }
    if (!up) await new Promise((r) => setTimeout(r, 1000));
  }
  if (!up) throw new Error("wrangler dev が起動しない：\n" + log.slice(-2000));

  for (const origin of ["https://www.scoreyoho.com", "http://localhost:5173"]) {
    const r = await fetch(`${API}/api/register`, { method: "OPTIONS", headers: { origin } });
    assert.equal(r.headers.get("access-control-allow-origin"), origin);
  }
  const evil = await fetch(`${API}/api/register`, { method: "OPTIONS", headers: { origin: "https://evil.example" } });
  assert.notEqual(evil.headers.get("access-control-allow-origin"), "https://evil.example");
  ok("CORS：サイトと手元だけ");

  const reg = await call("POST", "/api/register", { body: {} });
  assert.equal(reg.status, 200);
  const token = reg.json.token;
  assert.equal((await call("POST", "/api/name", { body: { name: "テスト太郎" }, token })).json.name, "テスト太郎");
  assert.equal((await call("POST", "/api/pick", { body: { date: today, gid: "e2e-open", no: 4 }, token })).status, 200);
  assert.equal((await call("POST", "/api/pick", { body: { date: today, gid: "e2e-open", no: 5 }, token })).json.no, 5);
  assert.equal((await call("GET", "/api/pick?gid=e2e-open", { token })).json.no, 5);
  assert.equal((await call("POST", "/api/pick", { body: { date: today, gid: "e2e-closed", no: 4 }, token })).status, 409);
  assert.equal((await call("POST", "/api/pick", { body: { date: today, gid: "e2e-open", no: 4 } })).status, 401);
  ok("登録・名前・選ぶ・変える・締切後は409・登録なしは401");

  publish({ "e2e-open": game(jstIso(now + 3 * 3600e3), 4, { status: "当せん", win_no: 5, payout_yen: 1000, margin: 17, est: 0 }),
            "e2e-closed": game(jstIso(now - 3600e3), 4, { status: "当せん", win_no: 5, payout_yen: 1000, margin: 17, est: 0 }) });
  assert.equal((await fetch(`${API}/__scheduled?cron=*/10+*+*+*+*`)).status, 200);
  const me = (await call("GET", `/api/me?month=${month}`, { token })).json;
  assert.deepEqual([me.name, me.games, me.stake, me.ret, me.hits, me.w], ["テスト太郎", 1, 200, 1000, 1, 1]);
  assert.deepEqual((await call("GET", "/api/pick?gid=e2e-open", { token })).json.graded, { stake: 200, ret: 1000, hit: true, vs: "win" });
  const bd = (await call("GET", `/api/board?month=${month}`)).json;
  assert.deepEqual([bd.ok, bd.final, bd.players, bd.rows.length, bd.ai.games, bd.ai.ret], [true, false, 1, 0, 2, 0]);
  ok("定時の取り込みで採点・自分の成績・ランキング");

  assert.equal((await call("POST", "/api/admin/remove", { body: { name: "テスト太郎" } })).status, 403);
  assert.equal((await call("POST", "/api/admin/remove", { body: { name: "テスト太郎" }, token: ADMIN })).json.removed, true);
  assert.equal((await call("GET", `/api/me?month=${month}`, { token })).status, 401);
  assert.equal((await call("GET", "/api/nothing")).status, 404);
  ok("管理の削除・知らない道は404");
}

main().then(() => { console.log(`全部OK（${checks.length}件）`); }, (e) => { console.error("NG", e); process.exitCode = 1; })
  .finally(() => {
    data.close();
    if (worker) { try { process.kill(-worker.pid, "SIGTERM"); } catch { /* もう止まっている */ } }
    setTimeout(() => rmSync(STATE, { recursive: true, force: true }), 1500);
  });
