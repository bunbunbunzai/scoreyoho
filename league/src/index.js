/* 「AI vs あなた」の API（Cloudflare Workers）。中身の記録と採点は Durable Object 1つ（SQLite）の League が持つ。
 *
 * - サイト（https://www.scoreyoho.com）と、手元の確認用の http://localhost・http://127.0.0.1 からだけ受け付ける（CORS）。
 * - トークンは Authorization: Bearer。管理の操作は ADMIN_TOKEN（wrangler secret）のときだけ。
 * - 10分おきの定時実行で、サイトの /vsgame/ を読んで採点する（形は keiba-ai の league/ と同じ）。
 */
import { League, LeagueError } from "./store.js";

const ROUTES = {
  "POST /api/register": "register",
  "POST /api/name": "name",
  "POST /api/pick": "pick",
  "GET /api/pick": "mypick",
  "GET /api/me": "me",
  "GET /api/board": "board",
  "POST /api/admin/remove": "admin.remove",
};
const JSON_HEADERS = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const MAX_BODY = 16384;

function cors(env, req) {
  const origin = req.headers.get("origin") || "";
  const ok = origin === env.SITE_ORIGIN || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
  return {
    "access-control-allow-origin": ok ? origin : env.SITE_ORIGIN,
    "access-control-allow-methods": "GET, POST, OPTIONS",
    "access-control-allow-headers": "content-type, authorization",
    "access-control-max-age": "86400",
    vary: "Origin",
  };
}

async function readPost(req) {
  if (Number(req.headers.get("content-length")) > MAX_BODY) throw new RangeError();
  if (!req.body) return {};
  const reader = req.body.getReader(), dec = new TextDecoder("utf-8", { fatal: true });
  let raw = "", count = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      count += value.byteLength;
      if (count > MAX_BODY) { await reader.cancel(); throw new RangeError(); }
      raw += dec.decode(value, { stream: true });
    }
    raw += dec.decode();
    return raw.trim() ? JSON.parse(raw) : {};
  } finally { reader.releaseLock(); }
}

function safeEqual(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

const json = (status, obj) => new Response(JSON.stringify(obj), { status, headers: JSON_HEADERS });

export class LeagueDO {
  constructor(state, env) {
    const origin = (env.DATA_ORIGIN || env.SITE_ORIGIN || "").replace(/\/$/, "");
    this.lg = new League(state.storage.sql, () => Date.now(), async (path) => {
      try {
        // サイトの配信は10分ほど古い内容を返すことがあるので、分ごとに違う URL で読む
        const r = await fetch(`${origin}${path}?t=${Math.floor(Date.now() / 60000)}`, { signal: AbortSignal.timeout(10_000) });
        // 中身は文字列のまま渡す（版＝中身の sha256 と照らし合わせるため）
        return r.ok ? await r.text() : null;
      } catch {
        return null;
      }
    }, (fn) => state.storage.transactionSync(fn));
  }

  async fetch(req) {
    const { op, args = {}, token = "", ip = "" } = await req.json();
    const lg = this.lg;
    try {
      let out;
      switch (op) {
        case "register": out = await lg.register(ip); break;
        case "name": out = lg.setName(await lg.auth(token), args.name); break;
        case "pick": out = await lg.pick(await lg.auth(token), args.date, String(args.gid || ""), args.no); break;
        case "mypick": out = lg.myPick(await lg.auth(token), String(args.gid || "")); break;
        case "me": out = lg.me(await lg.auth(token), String(args.month || "")); break;
        case "board": out = lg.board(String(args.month || "")); break;
        case "admin.remove": out = lg.removePlayer(args.name); break;
        case "sync": out = await lg.sync(); break;
        default: return json(404, { ok: false, error: "not found" });
      }
      return json(200, { ok: true, ...out });
    } catch (e) {
      if (e instanceof LeagueError) return json(e.status, { ok: false, error: e.message });
      console.error(e);
      return json(500, { ok: false, error: "サーバーで問題が起きました。時間をおいてからどうぞ。" });
    }
  }
}

export default {
  async scheduled(event, env) {
    const stub = env.LEAGUE.get(env.LEAGUE.idFromName("league"));
    const res = await stub.fetch("https://league/", { method: "POST", body: JSON.stringify({ op: "sync", args: {} }) });
    if (!res.ok) throw new Error("試合と結果の取り込みを完了できませんでした");
  },

  async fetch(req, env) {
    const h = cors(env, req);
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: h });
    const url = new URL(req.url);
    const op = ROUTES[`${req.method} ${url.pathname}`];
    const reply = (status, obj) => new Response(JSON.stringify(obj), { status, headers: { ...JSON_HEADERS, ...h } });
    if (!op) return reply(404, { ok: false, error: "not found" });
    const bearer = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    const admin = safeEqual(bearer, env.ADMIN_TOKEN || "");
    if (op.startsWith("admin.") && !admin) return reply(403, { ok: false, error: "管理者だけの操作です。" });
    let args = {};
    if (req.method === "POST") {
      try { args = await readPost(req); } catch (e) {
        return reply(e instanceof RangeError ? 413 : 400, { ok: false, error: "送った内容を読み取れませんでした。" });
      }
      if (!args || typeof args !== "object" || Array.isArray(args)) return reply(400, { ok: false, error: "形式が正しくありません。" });
    } else {
      args = Object.fromEntries(url.searchParams);
    }
    const stub = env.LEAGUE.get(env.LEAGUE.idFromName("league"));
    const res = await stub.fetch("https://league/", {
      method: "POST",
      body: JSON.stringify({ op, args, token: admin ? "" : bearer, ip: req.headers.get("CF-Connecting-IP") || "" }),
    });
    return new Response(res.body, { status: res.status, headers: { ...JSON_HEADERS, ...h } });
  },
};
