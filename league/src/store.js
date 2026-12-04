/* 「AI vs あなた」の記録と採点（Durable Object の SQLite に保存する）。
 *
 * - 読者は名前を登録し、試合ごとに点差の番号（1〜16）を1つ選ぶ。締切（試合ごとの deadline）までは変えられる。
 * - 試合と結果は、サイトが公開する /vsgame/index.json（日付ごとの版）と /vsgame/<日付>.json だけから取る。
 *   版が変わった日だけ読み直し、保存した試合を上書きする（採点は保存した試合と選択から毎回数えるので、二重にならない）。
 *   版は日のファイルの中身の sha256 の先頭12文字。読んだ中身が版と合わないとき（配信が古い中身を返したとき）は保存せず、次の回に読む。
 * - 月は翌月4日0時（日本時間）に締め、そのときの順位を保存して確定する。確定した月は読み直さない。
 * - 締切前は本人の選択だけを返す。ランキングは採点済みの試合だけで数える。
 */
import { RuleError, STAKE, MIN_GAMES, BANDS, stakeReturn, versus, checkName, nameKey, rankRows, rerank, monthOf, closeAt } from "./rules.js";

export { RuleError as LeagueError };

const SCHEMA = [
  "CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, created_at INTEGER NOT NULL)",
  "CREATE TABLE IF NOT EXISTS players (user_id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE)",
  "CREATE TABLE IF NOT EXISTS games (gid TEXT PRIMARY KEY, date TEXT NOT NULL, sport TEXT, league TEXT, home TEXT, away TEXT, deadline TEXT, ai INTEGER, status TEXT, win_no INTEGER, payout INTEGER, margin INTEGER, est INTEGER)",
  "CREATE INDEX IF NOT EXISTS games_date ON games (date)",
  "CREATE TABLE IF NOT EXISTS days (date TEXT PRIMARY KEY, version TEXT NOT NULL)",
  "CREATE TABLE IF NOT EXISTS picks (user_id TEXT NOT NULL, gid TEXT NOT NULL, date TEXT NOT NULL, no INTEGER NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY (user_id, gid))",
  "CREATE INDEX IF NOT EXISTS picks_date ON picks (date)",
  "CREATE TABLE IF NOT EXISTS months (month TEXT PRIMARY KEY, closed_at INTEGER NOT NULL, board TEXT NOT NULL)",
  "CREATE TABLE IF NOT EXISTS limits (k TEXT PRIMARY KEY, n INTEGER NOT NULL, exp INTEGER NOT NULL)",
  // 登録の回数の目印に混ぜる、1時間ごとの秘密の値（IP から目印を逆算できないように。1時間で消す）
  "CREATE TABLE IF NOT EXISTS salts (hour INTEGER PRIMARY KEY, salt TEXT NOT NULL)",
];

const REG_PER_HOUR = 5, PICKS_PER_MIN = 30, ALL_PICKS_PER_MIN = 300;
const DAY_CACHE_MS = 60_000, BOARD_CACHE_MS = 60_000;
const DATE_RE = /^\d{8}$/, MONTH_RE = /^\d{6}$/;

const bad = (status, message) => { throw new RuleError(status, message); };

function randomId(bytes) {
  const a = crypto.getRandomValues(new Uint8Array(bytes));
  return btoa(String.fromCharCode(...a)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function sha256(text) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(text))));
  return Array.from(d, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** 登録の回数を数える単位：IPv4 はそのまま、IPv6 は /64（同じ回線の中で番号を変えても同じ場所として数える）。 */
export function ipPlace(ip) {
  const s = String(ip || "").trim();
  const mapped = /^::ffff:(\d+\.\d+\.\d+\.\d+)$/i.exec(s);
  if (mapped) return mapped[1];
  if (!s.includes(":")) return s || "-";
  const [head, tail] = s.split("::");
  const h = head ? head.split(":") : [];
  const tl = tail === undefined ? [] : tail ? tail.split(":") : [];
  const groups = tail === undefined ? h : [...h, ...Array(Math.max(0, 8 - h.length - tl.length)).fill("0"), ...tl];
  return groups.slice(0, 4).map((g) => (g.toLowerCase().replace(/^0+(?=.)/, "") || "0")).join(":") + "::/64";
}

const parse = (text) => {
  if (typeof text !== "string") return null;
  try { return JSON.parse(text); } catch { return null; }
};

/** /vsgame/ の1試合を、保存する行の値にする（結果が無ければ結果の欄は null）。 */
function gameRow(date, gid, g) {
  const r = g.result || null;
  const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  return [gid, date, String(g.sport || "basket"), String(g.league || ""), String(g.home || ""), String(g.away || ""),
          String(g.deadline || ""), num(g.ai), r ? String(r.status || "") || null : null, r ? num(r.win_no) : null,
          r ? num(r.payout_yen) : null, r ? num(r.margin) : null, r ? (r.est ? 1 : 0) : null];
}

const resultOf = (g) => (g.status ? { status: g.status, win_no: g.win_no, payout_yen: g.payout, margin: g.margin } : null);

export class League {
  /** sql：{ exec(query, ...binds) → { toArray() } }、now：() → epoch ms、load：async (path) → サイトが配る文字列か null、tx：同期の一括処理 */
  constructor(sql, now = () => Date.now(), load = async () => null, tx = (fn) => fn()) {
    this.sql = sql; this.now = now; this.load = load; this.tx = tx;
    for (const q of SCHEMA) this.sql.exec(q);
    this.dayCache = new Map();
    this.boardCache = new Map();
    this.ver = 0;     // 採点に関わるデータが変わるたびに増やす（ランキングの一時保存の目印）
  }
  all(q, ...b) { return this.sql.exec(q, ...b).toArray(); }
  one(q, ...b) { return this.all(q, ...b)[0] || null; }
  run(q, ...b) { this.sql.exec(q, ...b); }

  // ---------------- 回数の制限 ----------------
  hit(key, max, exp, message) {
    const now = this.now();
    this.run("DELETE FROM limits WHERE exp <= ?", now);
    const r = this.one("SELECT n FROM limits WHERE k = ?", key);
    if (r && r.n >= max) bad(429, message);
    this.run("INSERT INTO limits (k, n, exp) VALUES (?, 1, ?) ON CONFLICT(k) DO UPDATE SET n = n + 1", key, exp);
  }

  // ---------------- 登録・名前 ----------------
  salt(hour) {
    this.run("DELETE FROM salts WHERE hour < ?", hour);
    this.run("INSERT OR IGNORE INTO salts (hour, salt) VALUES (?, ?)", hour, randomId(24));
    return this.one("SELECT salt FROM salts WHERE hour = ?", hour).salt;
  }

  async register(ip) {
    const hour = Math.floor(this.now() / 3600e3);
    // IP はそのまま保存しない。その時間だけの秘密の値と混ぜたハッシュを目印にし、1時間で消す
    const key = "reg:" + await sha256(`${this.salt(hour)}|${ipPlace(ip)}`);
    this.hit(key, REG_PER_HOUR, (hour + 1) * 3600e3, "登録が続いている。時間をおいてからもう一度。");
    const id = "u_" + randomId(9), token = randomId(24);
    this.run("INSERT INTO users (id, token_hash, created_at) VALUES (?, ?, ?)", id, await sha256(token), this.now());
    return { token };
  }

  async auth(token) {
    if (!token) bad(401, "参加の登録が見つかりません。");
    const u = this.one("SELECT id FROM users WHERE token_hash = ?", await sha256(token));
    if (!u) bad(401, "参加の登録が見つかりません。もう一度、名前を入れてください。");
    return u.id;
  }

  setName(uid, raw) {
    const { name, key } = checkName(raw);
    const dup = this.one("SELECT user_id FROM players WHERE name_key = ?", key);
    if (dup && dup.user_id !== uid) bad(409, "その名前はすでに使われています。");
    this.run("INSERT INTO players (user_id, name, name_key) VALUES (?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, name_key = excluded.name_key",
      uid, name, key);
    this.ver++;
    return { name };
  }

  // ---------------- 選ぶ ----------------
  async day(date) {
    const c = this.dayCache.get(date);
    if (c && this.now() - c.at < DAY_CACHE_MS) return c.data;
    const data = parse(await this.load(`/vsgame/${date}.json`));
    if (data && data.games) this.dayCache.set(date, { at: this.now(), data });
    return data && data.games ? data : null;
  }

  async pick(uid, date, gid, no) {
    if (!DATE_RE.test(String(date || ""))) bad(400, "試合の日付が正しくありません。");
    const n = typeof no === "number" ? no : typeof no === "string" && no.trim() !== "" ? Number(no) : NaN;
    if (!Number.isInteger(n) || n < 1 || n > BANDS.length) bad(400, "点差の番号が正しくありません。");
    const minute = Math.floor(this.now() / 60e3), exp = (minute + 1) * 60e3;
    this.hit(`pick:${uid}:${minute}`, PICKS_PER_MIN, exp, "選び直しが続いている。1分ほど待ってからもう一度。");
    // 締切は取り込み済みの試合の行から読む（サイトが止まっていても選べる）。まだ無い試合だけサイトの日のデータを読む
    let g = this.one("SELECT deadline FROM games WHERE gid = ? AND date = ?", gid, date);
    if (!g) {
      const data = await this.day(date);
      if (!data) bad(503, "いまは選べない（時間をおいてもう一度）。");
      g = data.games[gid];
      if (!g || typeof g !== "object") bad(404, "この試合は対象外だ。");
    }
    // 読み込みを待つあいだに消された参加者の選択を残さないよう、名前の確認は待ったあとに行う
    if (!this.one("SELECT 1 AS x FROM players WHERE user_id = ?", uid)) bad(400, "先に名前を入れてください。");
    const dl = Date.parse(g.deadline);
    if (!Number.isFinite(dl) || this.now() >= dl) bad(409, "締切を過ぎたので、選べない。");
    // 全体の上限は、受け付けた選択だけで数える（でたらめな選択で、ほかの人が選べなくならないように）
    this.hit(`pick:all:${minute}`, ALL_PICKS_PER_MIN, exp, "いま混み合っている。1分ほど待ってからもう一度。");
    this.tx(() => {
      // 試合の行が無ければ足す（結果は定時の取り込みで入る）
      this.run("INSERT OR IGNORE INTO games (gid, date, sport, league, home, away, deadline, ai, status, win_no, payout, margin, est) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ...gameRow(date, gid, { ...(g.sport ? g : {}), deadline: g.deadline, result: null }));
      this.run("INSERT INTO picks (user_id, gid, date, no, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id, gid) DO UPDATE SET no = excluded.no, date = excluded.date, updated_at = excluded.updated_at",
        uid, gid, date, n, this.now());
    });
    return { gid, no: n, deadline: g.deadline };
  }

  myPick(uid, gid) {
    const p = this.one("SELECT p.no, g.status, g.win_no, g.payout, g.margin, g.ai FROM picks p LEFT JOIN games g ON g.gid = p.gid WHERE p.user_id = ? AND p.gid = ?", uid, gid);
    if (!p) return { gid, no: null, graded: null };
    return { gid, no: p.no, graded: this.grade(p, p.no) };
  }

  /** 採点：数えない試合は null。 */
  grade(g, no) {
    const result = resultOf(g);
    const sr = stakeReturn(result, no);
    if (!sr) return null;
    return { stake: sr[0], ret: sr[1], hit: result.status === "当せん" && Number(result.win_no) === Number(no), vs: versus(result, no, g.ai) };
  }

  // ---------------- 自分の成績・ランキング ----------------
  scoredPicks(month) {
    return this.all(`SELECT p.user_id, pl.name, p.no, g.status, g.win_no, g.payout, g.margin, g.ai
      FROM picks p JOIN players pl ON pl.user_id = p.user_id JOIN games g ON g.gid = p.gid
      WHERE p.date >= ? AND p.date <= ? AND g.status IN ('当せん', '特払')`, month + "01", month + "31");
  }

  static total(rows, pickOf) {
    const t = { games: 0, stake: 0, ret: 0, hits: 0, w: 0, l: 0, d: 0 };
    for (const r of rows) {
      const no = pickOf(r);
      if (no === null || no === undefined) continue;
      const result = resultOf(r);
      const sr = stakeReturn(result, no);
      if (!sr) continue;
      t.games++; t.stake += sr[0]; t.ret += sr[1];
      if (result.status === "当せん" && Number(result.win_no) === Number(no)) t.hits++;
      const vs = versus(result, no, r.ai);
      if (vs === "win") t.w++; else if (vs === "lose") t.l++; else if (vs === "draw") t.d++;
    }
    return { ...t, roi: t.stake ? t.ret / t.stake : null };
  }

  me(uid, month) {
    if (!MONTH_RE.test(String(month || ""))) bad(400, "月の指定が正しくありません。");
    const name = this.one("SELECT name FROM players WHERE user_id = ?", uid)?.name ?? null;
    const t = League.total(this.scoredPicks(month).filter((r) => r.user_id === uid), (r) => r.no);
    const recent = this.all(`SELECT p.date, p.gid, p.no, g.home, g.away, g.ai, g.status, g.win_no, g.payout, g.margin
      FROM picks p LEFT JOIN games g ON g.gid = p.gid WHERE p.user_id = ? ORDER BY p.date DESC, g.deadline DESC, p.gid DESC LIMIT 10`, uid)
      .map((r) => {
        const gr = this.grade(r, r.no);
        return { date: r.date, gid: r.gid, home: r.home, away: r.away, no: r.no, ai: r.ai, status: r.status || null,
                 hit: gr ? gr.hit : null, ret: gr ? gr.ret : null, vs: gr ? gr.vs : null };
      });
    return { name, month, ...t, recent };
  }

  /** 月の順位。保存用（確定）の表には、参加者の id を _uid・_uids に持たせる（外に出すときは public() で外す）。 */
  computeBoard(month) {
    const picks = this.scoredPicks(month);
    const byUser = new Map();
    for (const r of picks) {
      if (!byUser.has(r.user_id)) byUser.set(r.user_id, { name: r.name, rows: [] });
      byUser.get(r.user_id).rows.push(r);
    }
    const rows = rankRows([...byUser.entries()].map(([uid, u]) => ({ uid, name: u.name, ...League.total(u.rows, (r) => r.no) })), MIN_GAMES);
    const games = this.all("SELECT ai, status, win_no, payout, margin FROM games WHERE date >= ? AND date <= ? AND ai IS NOT NULL",
      month + "01", month + "31");
    const ai = League.total(games, (g) => g.ai);
    return { month, final: false, min_games: MIN_GAMES, players: byUser.size,
             ai: { games: ai.games, stake: ai.stake, ret: ai.ret, roi: ai.roi }, rows, _uids: [...byUser.keys()] };
  }

  static public(b) {
    const { _uids, ...rest } = b;
    return { ...rest, rows: b.rows.map(({ _uid, ...r }) => r) };
  }

  board(month) {
    if (!MONTH_RE.test(String(month || ""))) bad(400, "月の指定が正しくありません。");
    const closed = this.one("SELECT board FROM months WHERE month = ?", month);
    if (closed) return League.public(JSON.parse(closed.board));
    const c = this.boardCache.get(month);
    if (c && c.ver === this.ver && this.now() - c.at < BOARD_CACHE_MS) return c.value;
    const value = League.public(this.computeBoard(month));
    this.boardCache.set(month, { at: this.now(), ver: this.ver, value });
    return value;
  }

  // ---------------- 取り込みと月の締め ----------------
  async sync() {
    const out = { read: [], closed: [] };
    // 回数の目印と秘密の値は、期限が過ぎたら消す（「1時間だけ持つ」を、次の登録を待たずに守る）
    this.run("DELETE FROM limits WHERE exp <= ?", this.now());
    this.run("DELETE FROM salts WHERE hour < ?", Math.floor(this.now() / 3600e3));
    const idx = parse(await this.load("/vsgame/index.json"));
    if (!idx || typeof idx.days !== "object" || !idx.days) return out;
    const closed = new Set(this.all("SELECT month FROM months").map((r) => r.month));
    for (const date of Object.keys(idx.days).sort()) {
      const version = String(idx.days[date]);
      if (!DATE_RE.test(date) || closed.has(monthOf(date))) continue;
      if (this.one("SELECT version FROM days WHERE date = ?", date)?.version === version) continue;
      const text = await this.load(`/vsgame/${date}.json`);
      if (typeof text !== "string" || (await sha256(text)).slice(0, 12) !== version) continue;   // 読めない・古い中身の日は版を進めず、次の回に読む
      const data = parse(text);
      if (!data || !data.games || typeof data.games !== "object") continue;
      this.tx(() => {
        for (const [gid, g] of Object.entries(data.games)) {
          this.run(`INSERT INTO games (gid, date, sport, league, home, away, deadline, ai, status, win_no, payout, margin, est) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(gid) DO UPDATE SET date=excluded.date, sport=excluded.sport, league=excluded.league, home=excluded.home, away=excluded.away,
            deadline=excluded.deadline, ai=excluded.ai, status=excluded.status, win_no=excluded.win_no, payout=excluded.payout, margin=excluded.margin, est=excluded.est`,
            ...gameRow(date, gid, g));
        }
        this.run("INSERT INTO days (date, version) VALUES (?, ?) ON CONFLICT(date) DO UPDATE SET version = excluded.version", date, version);
      });
      this.dayCache.set(date, { at: this.now(), data });
      this.ver++;
      out.read.push(date);
    }
    // 月の締め：翌月4日0時を過ぎた、まだ締めていない月
    const months = this.all("SELECT DISTINCT substr(date, 1, 6) AS m FROM games UNION SELECT DISTINCT substr(date, 1, 6) AS m FROM picks").map((r) => r.m);
    for (const m of months.sort()) {
      if (closed.has(m) || this.now() < closeAt(m)) continue;
      const snap = { ...this.computeBoard(m), final: true };
      this.run("INSERT OR IGNORE INTO months (month, closed_at, board) VALUES (?, ?, ?)", m, this.now(), JSON.stringify(snap));
      out.closed.push(m);
    }
    return out;
  }

  // ---------------- 管理 ----------------
  removePlayer(name) {
    // いまの名前のほか、確定した順位の表に出ている名前（そのあとに名前を変えた人）でも探す
    const key = nameKey(String(name || ""));
    let uid = this.one("SELECT user_id FROM players WHERE name_key = ?", key)?.user_id;
    if (!uid) {
      for (const m of this.all("SELECT board FROM months")) {
        const row = JSON.parse(m.board).rows.find((r) => nameKey(r.name) === key && r._uid);
        if (row) { uid = row._uid; break; }
      }
    }
    if (!uid) bad(404, "その名前の参加者はいない。");
    this.tx(() => {
      this.run("DELETE FROM picks WHERE user_id = ?", uid);
      this.run("DELETE FROM players WHERE user_id = ?", uid);
      this.run("DELETE FROM users WHERE id = ?", uid);
      for (const m of this.all("SELECT month, board FROM months")) {
        const b = JSON.parse(m.board);
        const uids = (b._uids || []).filter((u) => u !== uid);
        if (uids.length === (b._uids || []).length && !b.rows.some((r) => r._uid === uid)) continue;
        const rows = rerank(b.rows.filter((r) => r._uid !== uid));
        this.run("UPDATE months SET board = ? WHERE month = ?", JSON.stringify({ ...b, rows, _uids: uids, players: uids.length }), m.month);
      }
    });
    this.ver++;
    this.boardCache.clear();
    return { removed: true };
  }
}

export { STAKE };
