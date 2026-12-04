/* 「AI vs あなた」の採点とランキングのルール（純粋な関数だけ。サーバーとテストで共用）。
 *
 * - 1回200円で、選んだ点差を買ったとして採点する。決まりはサイトの答え合わせ（scraper/score.py）と同じ：
 *   当せんは番号が当たれば払戻・違えば0円、特払はどの番号でも特払の額、不成立と結果待ちは数えない。
 * - AIとの対戦は、実際の点差と帯の近さ（帯の中なら0、外なら近い端までの点数）を比べ、近いほうの勝ち。
 * - 順位はその月の回収率。月10試合以上の人だけ。同じ回収率は同じ順位（1, 1, 3…）。
 */

export const STAKE = 200;
export const MIN_GAMES = 10;
export const NAME_MIN = 2, NAME_MAX = 12;
// 運営やAIと見分けにくい名前は使えない（含んでいたら不可。「ai」は「aiko」などを残すため、ai＋英字以外の場合だけ）
const RESERVED_PARTS = ["スコア予報", "運営", "管理者", "admin"];
const RESERVED_AI = /^ai($|[^a-z])/;

// バスケの16通り（サイトの data/winner/basket_options.json と同じ。テストで一致を確かめる）。hi が null は「30点差以上」
const SPANS = [[1, 3], [4, 6], [7, 9], [10, 14], [15, 19], [20, 24], [25, 29], [30, null]];
export const BANDS = [
  ...SPANS.map(([lo, hi], i) => ({ no: i + 1, side: "home", lo, hi })),
  ...SPANS.map(([lo, hi], i) => ({ no: i + 9, side: "away", lo, hi })),
];

export class RuleError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

/** 帯（番号）と、ホームから見た実際の点差との近さ。帯の中なら0、外なら近い端までの点数。 */
export function distance(no, margin) {
  const b = BANDS[no - 1];
  if (!b) throw new RuleError(400, "点差の番号が正しくありません。");
  const top = b.hi === null ? Infinity : b.hi;
  const [low, high] = b.side === "home" ? [b.lo, top] : [-top, -b.lo];
  if (margin < low) return low - margin;
  if (margin > high) return margin - high;
  return 0;
}

const SCORED = new Set(["当せん", "特払"]);

/** その番号を1回200円で買ったとしたときの [購入, 払戻]。不成立と結果待ちは null（数えない）。 */
export function stakeReturn(result, no) {
  if (!result || !SCORED.has(result.status)) return null;
  if (result.status === "特払") return [STAKE, Number(result.payout_yen) || 0];
  return [STAKE, Number(result.win_no) === Number(no) ? Number(result.payout_yen) || 0 : 0];
}

/** AIとの対戦：あなたの◎とAIの◎の、実際の点差への近さを比べる。数えない試合は null。 */
export function versus(result, mine, ai) {
  if (!result || !SCORED.has(result.status) || ai === null || ai === undefined) return null;
  if (typeof result.margin !== "number" || !Number.isFinite(result.margin)) return null;
  const dm = distance(Number(mine), result.margin), da = distance(Number(ai), result.margin);
  return dm < da ? "win" : dm > da ? "lose" : "draw";
}

export function nameKey(name) {
  return String(name).normalize("NFKC").toLowerCase().replace(/[\s　]/g, "");
}

/** 名前を確かめて { name（表示用）, key（重複の判定用）} を返す。だめなら RuleError(400)。 */
export function checkName(raw) {
  const name = String(raw ?? "").normalize("NFKC").trim();
  const n = [...name].length;
  if (n < NAME_MIN || n > NAME_MAX) throw new RuleError(400, `名前は${NAME_MIN}〜${NAME_MAX}文字で入れてください。`);
  // 記号・URL・見えない文字や向きを変える文字（ゼロ幅・左右の向きの制御など）は不可
  if (/[<>&"'\\/\u0000-\u001f\u007f]/.test(name) || /\p{Cf}/u.test(name) || /https?:|www\./i.test(name)) throw new RuleError(400, "名前に使えない文字が入っています。");
  const key = nameKey(name);
  if (RESERVED_AI.test(key) || RESERVED_PARTS.some((w) => key.includes(w))) throw new RuleError(400, "その名前は使えません。");
  return { name, key };
}

/** 月の順位：minGames 試合以上の人だけを、回収率の高い順に。同じ回収率は同じ順位。1〜3位に称号。 */
export function rankRows(rows, minGames = MIN_GAMES) {
  const ok = rows.filter(r => r.games >= minGames && r.stake > 0);
  // 回収率の比べ方は掛け算（小数の誤差で同じ回収率が別の順位にならないように）
  const cmp = (a, b) => b.ret * a.stake - a.ret * b.stake;
  ok.sort((a, b) => cmp(a, b) || b.games - a.games || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  return ok.map(r => {
    const rank = 1 + ok.filter(o => cmp(o, r) < 0).length;
    const out = { rank, title: rank <= 3 ? `${rank}位` : "", name: r.name, roi: r.ret / r.stake,
                  games: r.games, hits: r.hits, w: r.w, l: r.l, d: r.d };
    if (r.uid !== undefined) out._uid = r.uid;   // 保存する順位の表でだけ使う（外には出さない）
    return out;
  });
}

export function monthOf(date) { return String(date).slice(0, 6); }

/** その月を締める時刻：翌月4日0時（日本時間）の epoch ms。 */
export function closeAt(month) {
  const y = Number(month.slice(0, 4)), m = Number(month.slice(4, 6));   // m は1〜12
  return Date.UTC(m === 12 ? y + 1 : y, m === 12 ? 0 : m, 4) - 9 * 3600e3;
}

/** 保存した順位の行（rank・title・roi を持つ）を、行を消したあとに付け直す。 */
export function rerank(rows) {
  return rows.map((r) => {
    const rank = 1 + rows.filter((o) => o.roi > r.roi).length;
    return { ...r, rank, title: rank <= 3 ? `${rank}位` : "" };
  });
}
