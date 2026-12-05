/* スコア予報：試合シミュレーション（gamesim.js）
   予報と同じ確率（ホームから見た規定40分の点差 ~ N(mu, sigma) を整数に丸める。規定で同点のときだけ延長5分で、
   延長の点差は1〜3を半々）で1試合を抽選する。ブラウザでは window.GameSim、Node のテストでは module.exports。 */
(function (root) {
  "use strict";

  // くじの16通り（前の8つがホームの勝ち、後ろの8つがアウェイの勝ち）。ページの材料に bands が無いときに使う
  var DEFAULT_BANDS = [[1, "home", 1, 3], [2, "home", 4, 6], [3, "home", 7, 9], [4, "home", 10, 14], [5, "home", 15, 19],
    [6, "home", 20, 24], [7, "home", 25, 29], [8, "home", 30, null], [9, "away", 1, 3], [10, "away", 4, 6], [11, "away", 7, 9],
    [12, "away", 10, 14], [13, "away", 15, 19], [14, "away", 20, 24], [15, "away", 25, 29], [16, "away", 30, null]]
    .map(function (b) { return { no: b[0], side: b[1], lo: b[2], hi: b[3] }; });

  var PERIOD = 600, OT_LEN = 300;                 // 1クォーター10分、延長5分（秒）
  var PLAYS = [["3pt", 3, 0.32], ["and1", 3, 0.03], ["2pt", 2, 0.50], ["ft2", 2, 0.10], ["ft1", 1, 0.05]];

  /** 種から決まる乱数（mulberry32）。0以上1未満。 */
  function rng(seed) {
    var a = (seed >>> 0) || 1;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /** 標準正規分布（ボックス＝ミュラー法）。 */
  function normal(r) {
    var u = 0;
    while (u === 0) u = r();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * r());
  }

  function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }

  /** ホームから見た点差 → 16通りの番号（0点差は 0）。 */
  function bandOf(margin, bands) {
    if (!margin) return 0;
    var side = margin > 0 ? "home" : "away", m = Math.abs(margin);
    var list = bands || DEFAULT_BANDS;
    for (var i = 0; i < list.length; i++) {
      var b = list[i];
      if (b.side === side && m >= b.lo && (b.hi == null || m <= b.hi)) return b.no;
    }
    return 0;
  }

  /** points を4つに分ける（重みは 1 ± 0.15 のばらつき。最大剰余法で整数に）。 */
  function split4(points, r) {
    var w = [], sw = 0, i;
    for (i = 0; i < 4; i++) { w.push(clamp(1 + 0.15 * normal(r), 0.6, 1.4)); sw += w[i]; }
    var raw = w.map(function (x) { return points * x / sw; });
    var out = raw.map(Math.floor), rest = points - out.reduce(function (a, b) { return a + b; }, 0);
    var order = raw.map(function (x, k) { return [x - out[k], k]; }).sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; });
    for (i = 0; i < rest; i++) out[order[i][1]]++;
    return out;
  }

  /** その期の得点を、プレー（3pt・and1・2pt・ft2・ft1）に分ける。 */
  function playsFor(points, r) {
    var out = [], left = points;
    while (left > 0) {
      var cands = PLAYS.filter(function (p) { return p[1] <= left; });
      var sw = cands.reduce(function (a, p) { return a + p[2]; }, 0), x = r() * sw, pick = cands[cands.length - 1];
      for (var i = 0; i < cands.length; i++) { x -= cands[i][2]; if (x < 0) { pick = cands[i]; break; } }
      out.push({ kind: pick[0], pts: pick[1] });
      left -= pick[1];
    }
    return out;
  }

  function shuffle(xs, r) {
    for (var i = xs.length - 1; i > 0; i--) {
      var j = Math.floor(r() * (i + 1)), t = xs[i];
      xs[i] = xs[j]; xs[j] = t;
    }
    return xs;
  }

  /** 1つの期の攻撃の列（両チームのプレーと外れを交互に並べ、長さの合計を期の長さにそろえる）。 */
  function periodEvents(q, len, start, pts, first, r) {
    var teams = ["home", "away"], lists = {};
    teams.forEach(function (side) {
      var plays = playsFor(pts[side], r);
      var n = Math.max(plays.length, Math.round((18 + (r() * 4 - 2)) * len / PERIOD));
      while (plays.length < n) plays.push({ kind: "miss", pts: 0 });
      lists[side] = shuffle(plays, r);
    });
    var other = first === "home" ? "away" : "home", seq = [], i = 0;
    while (i < lists[first].length || i < lists[other].length) {
      if (i < lists[first].length) seq.push([first, lists[first][i]]);
      if (i < lists[other].length) seq.push([other, lists[other][i]]);
      i++;
    }
    var durs = seq.map(function () { return 8 + 16 * r(); });
    var scale = len / durs.reduce(function (a, b) { return a + b; }, 0), cum = 0;
    return seq.map(function (s, k) {
      cum += durs[k] * scale;
      var t = k === seq.length - 1 ? len : Math.min(len, Math.round(cum * 10) / 10);
      return { t: start + t, q: q, left: Math.max(0, Math.round((len - t) * 10) / 10), team: s[0], pts: s[1].pts, kind: s[1].kind };
    });
  }

  /** 予報と同じ確率で1試合を抽選する。p = {mu, sigma, total, bands?}、seed は整数。 */
  function draw(p, seed) {
    var r = rng(seed);
    var m = Math.round(p.mu + p.sigma * normal(r));
    if (m === 0) m = 0;                                     // -0 をそろえる
    var T = clamp(Math.round(p.total + 12 * normal(r)), 120, 220);
    if (m === 0 && T % 2) T += 1;
    var home = Math.round((T + m) / 2), away = home - m;
    var low = Math.min(home, away);
    if (low < 45) { home += 45 - low; away += 45 - low; }
    var reg = { home: home, away: away };
    var hq = split4(home, r), aq = split4(away, r);
    var periods = [0, 1, 2, 3].map(function (k) { return { home: hq[k], away: aq[k], len: PERIOD }; });
    var ot = m === 0;
    if (ot) {
      var d = 1 + Math.floor(r() * 3), s = r() < 0.5 ? 1 : -1;
      var To = clamp(Math.round(18 + 4 * normal(r)), 8, 30);
      if ((To + d) % 2) To += 1;
      var ho = (To + s * d) / 2;
      periods.push({ home: ho, away: ho - s * d, len: OT_LEN });
    }
    var first = r() < 0.5 ? "home" : "away", events = [], start = 0;
    periods.forEach(function (pd, k) {
      var f = k % 2 === 0 ? first : (first === "home" ? "away" : "home");
      events = events.concat(periodEvents(k + 1, pd.len, start, pd, f, r));
      start += pd.len;
    });
    var h = 0, a = 0;
    events.forEach(function (e) {
      if (e.team === "home") h += e.pts; else a += e.pts;
      e.home = h; e.away = a;
    });
    var final = { home: h, away: a };
    return { final: final, regulation: reg, ot: ot, periods: periods, events: events, band: bandOf(h - a, p.bands) };
  }

  var KIND = { "3pt": "3点シュート", "2pt": "シュート", "ft2": "フリースロー", "ft1": "フリースロー", "and1": "バスケットカウント" };

  /** 実況の文（古い順）。出来事から、先制・逆転・同点・勝ち越し・連続得点・リードの広がり・残り1分・期の終わり・試合終了を作る。 */
  function commentary(game, names) {
    var out = [{ t: 0, text: "試合開始。" }], h = 0, a = 0, run = { team: null, pts: 0, told: false };
    var told = { home: {}, away: {} }, start = 0, k = 0, evs = game.events;
    function sc() { return h + "-" + a; }
    function leader() { return h > a ? "home" : a > h ? "away" : null; }
    game.periods.forEach(function (pd, idx) {
      var q = idx + 1, end = start + pd.len, lastMin = q < 4;
      function minuteLeft() {
        if (!lastMin) { lastMin = true; out.push({ t: end - 60, text: "残り1分、" + sc() + "。" }); }
      }
      for (; k < evs.length && evs[k].q === q; k++) {
        var e = evs[k];
        if (e.left <= 60) minuteLeft();
        if (!e.pts) continue;
        var before = leader();
        if (e.team === "home") h += e.pts; else a += e.pts;
        var now = leader(), name = names[e.team], how = KIND[e.kind] || "シュート";
        if (h + a === e.pts) out.push({ t: e.t, text: name + "が" + how + "で先制。" + sc() });
        else if (now === null) out.push({ t: e.t, text: name + "が追いつき、" + sc() + "の同点。" });
        else if (before === null) out.push({ t: e.t, text: name + "が" + how + "で勝ち越し。" + sc() });
        else if (before !== now) out.push({ t: e.t, text: name + "が" + how + "で逆転。" + sc() });
        if (run.team === e.team) run.pts += e.pts; else run = { team: e.team, pts: e.pts, told: false };
        if (run.pts >= 8 && !run.told) { run.told = true; out.push({ t: e.t, text: name + "が" + run.pts + "点連続。" }); }
        [10, 15, 20].forEach(function (th) {
          if (now && Math.abs(h - a) >= th && !told[now][th]) {
            told[now][th] = true;
            out.push({ t: e.t, text: names[now] + "のリードが" + th + "点に広がる。" });
          }
        });
      }
      minuteLeft();
      if (q === 1 || q === 3) out.push({ t: end, text: "第" + q + "クォーター終了。" + sc() });
      else if (q === 2) out.push({ t: end, text: "前半終了。" + sc() });
      else if (q === 4 && game.ot) out.push({ t: end, text: "同点で延長戦へ。" + sc() });
      start = end;
    });
    var w = game.final.home > game.final.away ? "home" : "away";
    out.push({ t: start, text: "試合終了。" + names[w] + "が" + Math.abs(game.final.home - game.final.away) + "点差で勝利" +
                              (game.ot ? "（延長）" : "") + "。" });
    return out.map(function (l, i) { return [l, i]; })
      .sort(function (x, y) { return x[0].t - y[0].t || x[1] - y[1]; }).map(function (x) { return x[0]; });
  }

  var api = { rng: rng, normal: normal, bandOf: bandOf, draw: draw, commentary: commentary, DEFAULT_BANDS: DEFAULT_BANDS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.GameSim = api;
})(typeof window !== "undefined" ? window : globalThis);
