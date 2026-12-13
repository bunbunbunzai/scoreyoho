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

  /** 1つの期の攻撃の列。両チームの攻撃の回数をそろえて必ず交互に並べ（外れも1回の攻撃）、長さの合計を期の長さにそろえる。
   *  最後の攻撃は期の終わりの0〜20秒前に終える（毎回ブザーと同時に決まる形にしない）。 */
  function periodEvents(q, len, start, pts, first, r) {
    var lists = { home: playsFor(pts.home, r), away: playsFor(pts.away, r) };
    var n = Math.max(lists.home.length, lists.away.length, Math.round((18 + (r() * 4 - 2)) * len / PERIOD));
    ["home", "away"].forEach(function (side) {
      while (lists[side].length < n) lists[side].push({ kind: "miss", pts: 0 });
      lists[side] = shuffle(lists[side], r);
    });
    var other = first === "home" ? "away" : "home", seq = [];
    for (var i = 0; i < n; i++) { seq.push([first, lists[first][i]]); seq.push([other, lists[other][i]]); }
    var durs = seq.map(function () { return 8 + 16 * r(); });
    var used = Math.round((len - 20 * r()) * 10) / 10;
    var scale = used / durs.reduce(function (a, b) { return a + b; }, 0), cum = 0;
    return seq.map(function (s, k) {
      cum += durs[k] * scale;
      var t = k === seq.length - 1 ? used : Math.min(used, Math.round(cum * 10) / 10);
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
  function commentary(game, names, players) {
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
        // 選手がそろっているときだけ、得点の文のチーム名を「チーム名・表示名」にする（連続得点・リード・試合終了はチーム名のまま）
        var who = name;
        if (players && players[e.team] && Number.isInteger(e.who) && players[e.team][e.who]) who = name + "・" + players[e.team][e.who].s;
        if (h + a === e.pts) out.push({ t: e.t, text: who + "が" + how + "で先制。" + sc() });
        else if (now === null) out.push({ t: e.t, text: who + "が追いつき、" + sc() + "の同点。" });
        else if (before === null) out.push({ t: e.t, text: who + "が" + how + "で勝ち越し。" + sc() });
        else if (before !== now) out.push({ t: e.t, text: who + "が" + how + "で逆転。" + sc() });
        if (run.team === e.team) run.pts += e.pts; else run = { team: e.team, pts: e.pts, told: false };
        if (run.pts >= 8 && !run.told) { run.told = true; out.push({ t: e.t, text: name + "が" + run.pts + "点連続。" }); }
        var crossed = 0;
        [10, 15, 20].forEach(function (th) {
          if (now && Math.abs(h - a) >= th && !told[now][th]) { told[now][th] = true; crossed = th; }
        });
        if (crossed) out.push({ t: e.t, text: names[now] + "のリードが" + Math.abs(h - a) + "点に広がる。" + sc() });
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

  /** 読み上げ。読んでいる途中の文は切らない。読み終えたら、待っている文のうちいちばん新しい1つを読む（それより古い文は飛ばす）。
   *  synth は speechSynthesis、Utter は SpeechSynthesisUtterance（テストでは偽物）。 */
  function speaker(synth, Utter) {
    var busy = false, next = null, gen = 0;
    function speakNow(text) {
      var g = gen, u = new Utter(text);
      u.lang = "ja-JP";
      busy = true;
      u.onend = u.onerror = function () {
        if (g !== gen) return;               // 止めたあとに届いた、前の文の知らせ
        busy = false;
        if (next !== null) { var t = next; next = null; speakNow(t); }
      };
      synth.speak(u);
    }
    return {
      say: function (text) { if (busy || synth.speaking) next = text; else speakNow(text); },
      stop: function () { gen++; busy = false; next = null; synth.cancel(); }
    };
  }

  // ---- 画面（ブラウザのときだけ）：得点板・点差の推移・実況・操作・終わりの表示 ----
  /* 速さのボタン：押したものだけが効き、同じものをもう一度押すとふつう（1）に戻る。 */
  function nextSpeed(cur, pressed) { return cur === pressed ? 1 : pressed; }
  var RATE = 2400 / 70;                     // 試合の秒 / 実際の秒（40分を約70秒で見せる）
  var SVGNS = "http://www.w3.org/2000/svg", uid = 0;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function svgEl(tag, attrs) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }
  function mmss(s) {
    s = Math.max(0, Math.ceil(s));
    return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2);
  }
  function bandLabel(b, names) {
    if (b.label) return b.label;
    return names[b.side] + "勝利" + b.lo + (b.hi == null ? "点差以上" : "〜" + b.hi + "点差");
  }

  // ---- コートの形。位置はゴールの中心から見た [奥行き, 横]（m）。3点の線は半径6.75m、角では横6.6m ----
  var FORM = [[7.3, 0], [5.0, -5.4], [5.0, 5.4], [0.5, -6.85], [1.8, 1.6]];                 // 攻める側のふだんの並び
  var THREE_SPOTS = [[7.5, 0], [5.2, -5.6], [5.2, 5.6], [0.4, -6.85], [0.4, 6.85]];         // 3点シュート（線の外）
  var TWO_SPOTS = [[1.6, -1.5], [1.6, 1.5], [4.0, -2.4], [4.0, 2.4], [0.9, -3.4], [0.9, 3.4]]; // 2点シュート（線の内）
  var FT_LINE = 5.8 - 1.575;                                                                   // フリースローの線

  /** シュートを打つ位置。3点は線の外（外へだけずらす）、2点（バスケットカウントを含む）は線の内。 */
  function shotSpot(kind, i) {
    var r = rng(i * 131 + 7);
    if (kind === "ft1" || kind === "ft2") return [FT_LINE, 0];
    if (kind === "miss") kind = r() < 0.38 ? "3pt" : "2pt";
    if (kind === "3pt") {
      var s = THREE_SPOTS[Math.floor(r() * THREE_SPOTS.length)], k = 1 + r() * 0.05;
      return [s[0] * k, clamp(s[1] * k, -7, 7)];                    // 角でもサイドラインの内側
    }
    var s2 = TWO_SPOTS[Math.floor(r() * TWO_SPOTS.length)];
    return [s2[0] + (r() - 0.5) * 0.6, s2[1] + (r() - 0.5) * 0.6];
  }

  /** シュートのボール [奥行き, 横, 高さ（0〜1）]。u は打ってからの進み（0〜1）。
   *  入ればゴールの中心へ落ちる。外れればリングの縁まで飛び（u=0.8）、そこから弾んで離れる。 */
  function ballOnShot(from, made, seed, u) {
    if (made) return [from[0] * (1 - u), from[1] * (1 - u), Math.sin(Math.PI * u)];
    var a0 = Math.atan2(from[1], from[0]), rim = [Math.cos(a0) * 0.25, Math.sin(a0) * 0.25];
    if (u <= 0.8) {
      var v = u / 0.8;
      return [from[0] + (rim[0] - from[0]) * v, from[1] + (rim[1] - from[1]) * v, Math.sin(Math.PI * v)];
    }
    var r = rng(seed * 17 + 3), w = (u - 0.8) / 0.2, ang = a0 + (r() - 0.5) * 1.6, L = 1.4 + r() * 1.2;
    return [Math.max(-1.2, rim[0] + Math.cos(ang) * L * w), rim[1] + Math.sin(ang) * L * w, 0.35 * Math.sin(Math.PI * w)];
  }

  /** フリースローのときの10人。打つ人は線の上、レーンの脇は守る側が手前の2か所と奥の1か所、攻める側が2か所。 */
  function ftSpots() {
    return { off: [[FT_LINE, 0], [1.7, -2.75], [1.7, 2.75], [7.6, -3.4], [7.6, 3.4]],
             def: [[0.6, -2.75], [0.6, 2.75], [2.8, -2.75], [7.0, 1.6], [8.6, -1.2]] };
  }

  /** 1回の攻撃の10人の位置（ゴールから見た形）と、ボールを持つ人の順番（最後がシュートを打つ人）。 */
  /** D.players が両チームとも5人（n・s が文字列で s は空でない）そろっているときだけ、その一覧を返す。そうでなければ null（これまでと同じ表示）。 */
  function rosterOf(D) {
    var p = D && D.players;
    if (!p || typeof p !== "object") return null;
    var ok = function (xs) {
      return Array.isArray(xs) && xs.length === 5 && xs.every(function (x) {
        return x && typeof x === "object" && typeof x.n === "string" && typeof x.s === "string" && x.s !== "";
      });
    };
    return ok(p.home) && ok(p.away) ? p : null;
  }

  function isFt(kind) { return kind === "ft1" || kind === "ft2"; }

  /** 1試合の攻撃の一覧（出来事1つにつき1回。番号 i は game.events の並び）。コートも who の割り当ても、この番号で数える。 */
  function possessions(game) {
    var starts = [], s = 0, prevEnd = {}, out = [];
    game.periods.forEach(function (pd) { starts.push(s); s += pd.len; });
    game.events.forEach(function (e) {
      var st = prevEnd[e.q] != null ? prevEnd[e.q] : starts[e.q - 1];
      out.push({ start: st, end: e.t, q: e.q, team: e.team, pts: e.pts, kind: e.kind });
      prevEnd[e.q] = e.t;
    });
    return out;
  }

  /** i 番目の攻撃でシュートを打つ丸の番号（0〜4）。フリースロー以外は layout が位置で決める。フリースローは who で決まる（無ければ0）。 */
  function shooterSlot(kind, i, who) {
    if (isFt(kind)) return Number.isInteger(who) ? who : 0;
    var seq = layout(kind, i).seq;
    return seq[seq.length - 1];
  }

  /** 得点のある出来事に who（0〜4）を付ける。名前の乱数は抽選とは別の流れ（最終スコアは変わらない）。
   *  who は、コートが i 番目の攻撃で描くシュート役と同じ。決まらないフリースローだけ乱数で選ぶ。 */
  function assignPlayers(game, seed) {
    var r = rng((seed ^ 0x5eed1e) >>> 0);
    possessions(game).forEach(function (p, i) {
      if (!(p.pts > 0)) return;
      game.events[i].who = isFt(p.kind) ? Math.floor(r() * 5) : shooterSlot(p.kind, i);
    });
    return game;
  }

  function layout(kind, i, who) {
    if (isFt(kind)) {
      var f = ftSpots(), sw = Number.isInteger(who) && who > 0 && who < 5 ? who : 0, o = f.off.slice();
      if (sw) { var tmp = o[0]; o[0] = o[sw]; o[sw] = tmp; }       // 打つ人（who）の丸が線の上に立つ
      return { off: o, def: f.def, seq: [sw] };
    }
    var r = rng(i * 97 + 11), spot = shotSpot(kind, i), sh = 0, best = Infinity;
    // シュートを打つのは、ふだんの並びでその位置にいちばん近い人（ほかの人の場所に重ならない）
    FORM.forEach(function (s, k) { var d = Math.hypot(s[0] - spot[0], s[1] - spot[1]); if (d < best) { best = d; sh = k; } });
    var off = FORM.map(function (s, k) {
      return k === sh ? spot : [clamp(s[0] + (r() - 0.5) * 0.8, -0.9, 9), clamp(s[1] + (r() - 0.5) * 0.8, -7, 7)];
    });
    // 守る側は、それぞれの相手とゴールのあいだ（相手から1〜1.5mほどゴール寄り）
    var def = off.map(function (s) {
      var d = Math.hypot(s[0], s[1]), back = 0.85 + d * 0.08 + (r() - 0.5) * 0.3, k = (d - back) / d;
      return [s[0] * k, s[1] * k];
    });
    var seq = [0], n = 2 + Math.floor(r() * 2);
    for (var k = 0; k < n; k++) { var nx; do { nx = Math.floor(r() * 5); } while (nx === seq[seq.length - 1]); seq.push(nx); }
    if (seq[seq.length - 1] !== sh) seq.push(sh);
    return { off: off, def: def, seq: seq };
  }

  // ---- 画面 B：上から見たコート（28m×15m）。攻める側の5人が攻めるゴールの半面に並び、守る側が近くにつく。
  //      ボールは2〜3回パスされてからシュートを打ち、入れば「+3」などを出す。外れはリングで弾む。フリースローは線から。----
  var CW = 28, CH = 15, HOOP = 1.575;

  function courtFactory(box, names, players) {
    var cv = el("canvas", "play-court"), ctx = cv.getContext("2d"), dpr = 1, Wp = 0, Hp = 0, G = null, poss = [], slow = false;
    cv.setAttribute("role", "img");
    cv.setAttribute("aria-label", "上から見たコート：" + names.home + "（青）と" + names.away + "（橙）");
    box.append(cv);
    function color(name, fallback) {
      var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      return v || fallback;
    }
    function size() {
      var w = Math.max(240, Math.floor(box.clientWidth || 600));
      dpr = window.devicePixelRatio || 1;
      Wp = w; Hp = Math.round(w * CH / CW);
      cv.style.height = Hp + "px";
      cv.width = Math.round(Wp * dpr); cv.height = Math.round(Hp * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    var X = function (x) { return x / CW * Wp; }, Y = function (y) { return y / CH * Hp; };
    function lines() {
      var ink = color("--muted", "#5b6b7c");
      ctx.fillStyle = color("--card", "#fff");
      ctx.fillRect(0, 0, Wp, Hp);
      ctx.strokeStyle = ink; ctx.lineWidth = 1;
      ctx.strokeRect(X(0) + .5, Y(0) + .5, X(CW) - 1, Y(CH) - 1);
      ctx.beginPath(); ctx.moveTo(X(14), Y(0)); ctx.lineTo(X(14), Y(CH)); ctx.stroke();
      ctx.beginPath(); ctx.arc(X(14), Y(7.5), X(1.8), 0, 2 * Math.PI); ctx.stroke();
      [0, 1].forEach(function (side) {
        var bx = side ? CW : 0, dir = side ? -1 : 1, hx = bx + dir * HOOP;
        ctx.strokeRect(Math.min(X(bx), X(bx + dir * 5.8)), Y(7.5 - 2.45), Math.abs(X(5.8)), Y(4.9));     // ペイント
        ctx.beginPath(); ctx.arc(X(bx + dir * 5.8), Y(7.5), X(1.8), 0, 2 * Math.PI); ctx.stroke();        // フリースローの円
        ctx.beginPath();                                                                                   // 3点の線
        ctx.moveTo(X(bx), Y(0.9)); ctx.lineTo(X(bx + dir * 2.99), Y(0.9));
        var a0 = Math.asin(6.6 / 6.75);
        if (side) ctx.arc(X(hx), Y(7.5), X(6.75), Math.PI + a0, Math.PI - a0, true);
        else ctx.arc(X(hx), Y(7.5), X(6.75), -a0, a0, false);
        ctx.lineTo(X(bx), Y(14.1)); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(X(bx + dir * 1.2), Y(6.6)); ctx.lineTo(X(bx + dir * 1.2), Y(8.4)); ctx.stroke(); // ボード
        ctx.beginPath(); ctx.arc(X(hx), Y(7.5), X(0.23), 0, 2 * Math.PI); ctx.strokeStyle = color("--sun", "#f26b1d"); ctx.stroke();
        ctx.strokeStyle = ink;
      });
    }
    function attacksRight(team, q) { return (team === "home") === (q <= 2); }     // 前半はホームが右へ、後半は左へ
    function toCourt(p, right) { return [right ? CW - (HOOP + p[0]) : HOOP + p[0], 7.5 + p[1]]; }
    function spots(pi) {
      var p = poss[pi], right = attacksRight(p.team, p.q), L = layout(p.kind, pi, p.who);
      var conv = function (a) { return toCourt(a, right); };
      return { off: L.off.map(conv), def: L.def.map(conv), hoop: toCourt([0, 0], right), rel: L, right: right };
    }
    function lerp(a, b, f) { return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]; }
    function ease(f) { return f < 0 ? 0 : f > 1 ? 1 : f * f * (3 - 2 * f); }
    function dot(p, r, fill) {
      ctx.beginPath(); ctx.arc(X(p[0]), Y(p[1]), Math.max(4, X(r)), 0, 2 * Math.PI);
      ctx.fillStyle = fill; ctx.fill();
    }
    // 丸のそばの名前（players があるとき）。ゆっくりなら10人全員、ふつう以上はボールを持つ丸だけ。
    // ホームは丸の下、アウェイは丸の上に出す（同じ位置の2人が重ならない）。はみ出すときだけ反対側へ。左右は枠の内に収め、背景色のふちを付ける
    function labels(offPos, defPos, shooter, team, other) {
      var fs = Wp < 420 ? 9 : 10, n = 0, r = Math.max(4, X(.42));
      ctx.font = fs + "px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic"; ctx.lineJoin = "round";
      var ink = color("--ink", "#14202e"), halo = color("--card", "#fff");
      function one(a, pl, side) {
        if (!pl) return;
        var below = side === "home", yb = Y(a[1]) + r + fs, ya = Y(a[1]) - r - 3, y = below ? yb : ya;
        if (below && y > Hp - 2) y = ya; else if (!below && y - fs < 2) y = yb;
        var hw = ctx.measureText(pl.s).width / 2 + 2, x = Math.max(hw, Math.min(Wp - hw, X(a[0])));
        ctx.lineWidth = 3; ctx.strokeStyle = halo; ctx.strokeText(pl.s, x, y);
        ctx.fillStyle = ink; ctx.fillText(pl.s, x, y); n++;
      }
      var oSide = team, dSide = other;
      if (slow) {
        offPos.forEach(function (a, i) { one(a, players[team][i], oSide); });
        defPos.forEach(function (a, i) { one(a, players[other][i], dSide); });
      } else one(offPos[shooter], players[team][shooter], oSide);
      window.__simLabels = n;
    }
    function frame(t) {
      lines();
      window.__simLabels = 0;
      if (!G || !poss.length) return;
      var pi = 0;
      while (pi < poss.length - 1 && poss[pi].end <= t) pi++;
      var p = poss[pi], f = Math.max(0, Math.min(1, (t - p.start) / Math.max(1, p.end - p.start)));
      if (t >= p.end) f = 1;
      var cur = spots(pi), prev = pi > 0 ? spots(pi - 1) : cur, m = ease(f / 0.3);
      var same = pi > 0 && poss[pi - 1].team === p.team, other = p.team === "home" ? "away" : "home";
      var offC = color(p.team === "home" ? "--sky" : "--sun", "#0b5cad"), defC = color(other === "home" ? "--sky" : "--sun", "#f26b1d");
      // 攻守が入れ替わるときは、前の攻撃で守っていた5人がこんどは攻める（同じチームが続けて攻めるときはそのまま）
      var offPos = cur.off.map(function (a, i) { return lerp(same ? prev.off[i] : prev.def[i], a, m); });
      var defPos = cur.def.map(function (a, i) { return lerp(same ? prev.def[i] : prev.off[i], a, m); });
      ctx.globalAlpha = .9;
      defPos.forEach(function (a) { dot(a, .42, defC); });
      offPos.forEach(function (a) { dot(a, .42, offC); });
      ctx.globalAlpha = 1;
      if (players) labels(offPos, defPos, cur.rel.seq[cur.rel.seq.length - 1], p.team, other);
      // ボール：2〜3回パスしてからシュート。外れはリングの縁で弾んで離れる
      var seq = cur.rel.seq, ft = p.kind === "ft1" || p.kind === "ft2", ball, h = 0;
      var shootAt = ft ? 0.55 : 0.78;
      if (f < shootAt) {
        var span = shootAt - 0.3, k = Math.max(0, Math.min(seq.length - 1, Math.floor((f - 0.3) / span * seq.length)));
        if (f < 0.3) ball = offPos[seq[0]];
        else {
          var local = ((f - 0.3) / span * seq.length) - k, a0 = offPos[seq[k]], a1 = offPos[seq[Math.min(k + 1, seq.length - 1)]];
          ball = local > 0.7 && k < seq.length - 1 ? lerp(a0, a1, (local - 0.7) / 0.3) : a0;
        }
      } else {
        var u = (f - shootAt) / (1 - shootAt);
        var b3 = ballOnShot(cur.rel.off[seq[seq.length - 1]], p.pts > 0, pi, u);
        ball = toCourt(b3, cur.right);
        h = b3[2];
      }
      ctx.beginPath(); ctx.ellipse(X(ball[0]), Y(ball[1]) + 2, Math.max(3, X(.2)), Math.max(2, X(.12)), 0, 0, 2 * Math.PI);
      ctx.fillStyle = "rgba(0,0,0,.18)"; ctx.fill();
      dot([ball[0], ball[1] - h * 0.9], .2 + h * .12, "#d9661f");
      ctx.strokeStyle = "#5a2c0e"; ctx.lineWidth = 1; ctx.stroke();
      // 入った直後は「+3」などを出す
      for (var q = pi; q >= 0 && q >= pi - 1; q--) {
        var e = poss[q];
        if (e.pts && t >= e.end && t < e.end + 30) {
          var hp = spots(q).hoop, c = color(e.team === "home" ? "--sky" : "--sun", "#0b5cad");
          ctx.font = "bold " + Math.max(14, Math.round(Wp / 28)) + "px sans-serif";
          ctx.fillStyle = c; ctx.textAlign = "center";
          ctx.fillText("+" + e.pts, X(hp[0] + (hp[0] > 14 ? -2.2 : 2.2)), Y(hp[1] - 1.6));
        }
      }
    }
    function reset(game) {
      G = game;
      poss = possessions(game);
      poss.forEach(function (p, i) { p.who = game.events[i].who; });
      size();
      frame(0);
    }
    size();
    lines();
    window.addEventListener("resize", function () { size(); if (G) frame(G._t || 0); else lines(); });
    return {
      reset: reset,
      onEvent: function () {},
      setSlow: function (on) { slow = !!on; if (G) frame(G._t || 0); },
      frame: function (t) { if (G) G._t = t; frame(t); }
    };
  }
  root.GameSimCourt = courtFactory;

  function mount(sec) {
    var dataEl = sec.querySelector(".play-data"), rootEl = sec.querySelector(".play-root");
    if (!dataEl || !rootEl || rootEl.getAttribute("data-ready")) return;
    rootEl.setAttribute("data-ready", "1");
    var D = JSON.parse(dataEl.textContent), names = { home: D.home, away: D.away }, id = ++uid;
    var bands = D.bands && D.bands.length === 16 ? D.bands : DEFAULT_BANDS;
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

    // 得点板
    var board = el("div", "play-board"), hScore = el("b", "pb-score", "0"), aScore = el("b", "pb-score", "0");
    var qEl = el("span", "pb-q", "第1Q"), clockEl = el("span", "pb-clock", "10:00");
    var hb = el("div", "pb-team pb-home"), ab = el("div", "pb-team pb-away"), mid = el("div", "pb-mid");
    hb.append(el("span", "pb-name", D.home), hScore);
    ab.append(aScore, el("span", "pb-name", D.away));
    mid.append(qEl, clockEl);
    board.append(hb, mid, ab);
    // コート（上から見た2D）の置き場
    var courtBox = el("div", "play-court-box");
    // 点差の推移（上がホームのリード、下がアウェイのリード）
    var W = 600, H = 120, M = H / 2;
    var chart = svgEl("svg", { "class": "play-chart", viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "点差の推移" });
    var defs = svgEl("defs"), cTop = "pc-top-" + id, cBot = "pc-bot-" + id;
    var clipT = svgEl("clipPath", { id: cTop }), clipB = svgEl("clipPath", { id: cBot });
    clipT.append(svgEl("rect", { x: 0, y: 0, width: W, height: M }));
    clipB.append(svgEl("rect", { x: 0, y: M, width: W, height: M }));
    defs.append(clipT, clipB);
    var grid = svgEl("g", { "class": "pc-grid" });
    var areaT = svgEl("path", { "class": "pc-home", "clip-path": "url(#" + cTop + ")" });
    var areaB = svgEl("path", { "class": "pc-away", "clip-path": "url(#" + cBot + ")" });
    var line = svgEl("path", { "class": "pc-line" });
    var tTop = svgEl("text", { x: 4, y: 12, "class": "pc-label" }), tBot = svgEl("text", { x: 4, y: H - 4, "class": "pc-label" });
    tTop.textContent = D.home + "のリード";
    tBot.textContent = D.away + "のリード";
    var midLine = svgEl("line", { x1: 0, y1: M, x2: W, y2: M, "class": "pc-mid" });
    chart.append(defs, grid, areaT, areaB, midLine, line, tTop, tBot);
    // 実況（最新3行）
    var log = el("ol", "play-log");
    log.setAttribute("aria-live", "polite");
    // 操作
    var ctrl = el("div", "play-ctrl");
    function btn(act, label) {
      var b = el("button", "", label);
      b.type = "button";
      b.setAttribute("data-act", act);
      ctrl.append(b);
      return b;
    }
    var bStart = btn("start", "試合開始"), bSlow = btn("slow", "ゆっくり"), bX2 = btn("x2", "×2"), bX4 = btn("x4", "×4");
    btn("skip", "結果まで飛ばす");
    btn("again", "もう一度");
    var bSpeak = btn("speak", "読み上げ");
    [bSlow, bX2, bX4, bSpeak].forEach(function (b) { b.setAttribute("aria-pressed", "false"); });
    var endSlot = el("div", "play-end-slot");
    endSlot.setAttribute("aria-live", "polite");
    rootEl.append(board, courtBox, chart, log, ctrl, endSlot);

    var S = { game: null, lines: [], t: 0, speed: 1, raf: 0, last: 0, ei: 0, li: 0, running: false, speak: false,
              total: 2400, xmax: 2400, pts: [[0, 0]], court: null, bulk: false };
    var roster = rosterOf(D);
    if (root.GameSimCourt) S.court = root.GameSimCourt(courtBox, names, roster);
    var voice = root.speechSynthesis && typeof SpeechSynthesisUtterance !== "undefined" ? speaker(root.speechSynthesis, SpeechSynthesisUtterance) : null;

    // グラフは実際の幅のまま描く（縮めて描くと、スマホで文字が小さくなる）
    function fitChart() {
      var w = Math.round(chart.getBoundingClientRect().width) || 600;
      if (w === W) return;
      W = w;
      chart.setAttribute("viewBox", "0 0 " + W + " " + H);
      clipT.firstChild.setAttribute("width", W);
      clipB.firstChild.setAttribute("width", W);
      midLine.setAttribute("x2", W);
    }
    fitChart();
    window.addEventListener("resize", function () { fitChart(); if (S.game) drawChart(Math.min(S.t, S.total)); });

    function periodAt(t) {
      var s = 0, ps = S.game.periods;
      for (var i = 0; i < ps.length; i++) {
        if (t < s + ps[i].len || i === ps.length - 1) return { q: i + 1, left: s + ps[i].len - t };
        s += ps[i].len;
      }
      return { q: 1, left: 600 };
    }
    function drawChart(t) {
      var g = S.game;
      if (g.ot && t > 2400) S.xmax = S.total;
      var maxAbs = 10;
      S.pts.forEach(function (p) { maxAbs = Math.max(maxAbs, Math.abs(p[1])); });
      maxAbs *= 1.15;
      var X = function (x) { return (Math.min(x, S.xmax) / S.xmax * W).toFixed(1); };
      var Y = function (m) { return (M - m / maxAbs * (M - 4)).toFixed(1); };
      var d = "M0 " + M, prev = 0;
      S.pts.forEach(function (p) { d += " L" + X(p[0]) + " " + Y(prev) + " L" + X(p[0]) + " " + Y(p[1]); prev = p[1]; });
      d += " L" + X(t) + " " + Y(prev);
      line.setAttribute("d", d);
      var area = d + " L" + X(t) + " " + M + " Z";
      areaT.setAttribute("d", area);
      areaB.setAttribute("d", area);
      while (grid.firstChild) grid.removeChild(grid.firstChild);
      for (var q = 600; q < S.xmax; q += 600) grid.append(svgEl("line", { x1: X(q), y1: 0, x2: X(q), y2: H }));
      if (S.xmax > 2400) grid.append(svgEl("line", { x1: X(2400), y1: 0, x2: X(2400), y2: H, "class": "pc-ot" }));
    }
    function say(text) { if (S.speak && !S.bulk && voice) voice.say(text); }
    function addLine(text) {
      log.append(el("li", "", text));
      while (log.children.length > 3) log.removeChild(log.firstChild);
      if (!S.bulk) trimLog();
      say(text);
    }
    // 実況の枠（高さは固定）に入りきらない古い行を消す。新しい行は折り返しても必ず全部見える
    function trimLog() {
      while (log.children.length > 1) {
        var used = 0;
        for (var i = 0; i < log.children.length; i++) used += log.children[i].offsetHeight;
        if (used <= log.clientHeight) break;
        log.removeChild(log.firstChild);
      }
    }
    function applyUntil(t) {
      var g = S.game;
      while (S.ei < g.events.length && g.events[S.ei].t <= t) {
        var e = g.events[S.ei++];
        if (e.pts) {
          S.pts.push([e.t, e.home - e.away]);
          hScore.textContent = e.home;
          aScore.textContent = e.away;
          (e.team === "home" ? hb : ab).classList.remove("pb-hit");
          void (e.team === "home" ? hb : ab).offsetWidth;
          (e.team === "home" ? hb : ab).classList.add("pb-hit");
        }
        if (S.court) S.court.onEvent(e);
      }
      while (S.li < S.lines.length && S.lines[S.li].t <= t) addLine(S.lines[S.li++].text);
      var pa = periodAt(Math.min(t, S.total));
      qEl.textContent = pa.q <= 4 ? "第" + pa.q + "Q" : "延長";
      clockEl.textContent = mmss(pa.left);
      drawChart(Math.min(t, S.total));
      if (S.court) S.court.frame(Math.min(t, S.total));
    }
    function stop() {
      if (S.raf) cancelAnimationFrame(S.raf);
      S.raf = 0;
      S.running = false;
      if (voice) voice.stop();
    }
    function finish() {
      stop();
      S.bulk = true;                        // 残りをまとめて進めるあいだは読み上げない
      applyUntil(Infinity);
      S.bulk = false;
      trimLog();
      if (S.lines.length) say(S.lines[S.lines.length - 1].text);
      var g = S.game, fin = g.final;
      var find = function (no) { for (var i = 0; i < bands.length; i++) if (bands[i].no === no) return bands[i]; return null; };
      var b = find(g.band), hon = find(D.marks && D.marks["◎"]);
      var box = el("div", "play-end");
      box.append(el("p", "pe-score", "最終スコア　" + D.home + " " + fin.home + "-" + fin.away + " " + D.away + (g.ot ? "（延長）" : "")));
      if (b) box.append(el("p", "", "入った帯：" + bandLabel(b, names) + (b.p != null ? "（予報では" + b.p + "%）" : "")));
      if (hon) box.append(el("p", "", g.band === hon.no ? "AIの◎と同じ点差だった。" : "AIの◎は「" + bandLabel(hon, names) + "」だった。"));
      if (D.result) {
        var rb = find(D.result.win_no);
        box.append(el("p", "pe-real", "実際の結果：" + D.result.home + "-" + D.result.away + (rb ? "（" + bandLabel(rb, names) + "）" : "")));
      }
      var det = el("details", "pe-log"), all = el("ol");
      det.open = reduce;                    // 動きを減らす設定では、実況の全文を最初から開いておく
      det.append(el("summary", "", "実況をすべて見る"));
      S.lines.forEach(function (l) { all.append(el("li", "", l.text)); });
      det.append(all);
      box.append(det);
      endSlot.replaceChildren(box);
    }
    function tick(ts) {
      if (!S.running) return;
      if (!S.last) S.last = ts;
      var dt = Math.min(0.25, (ts - S.last) / 1000);
      S.last = ts;
      S.t += dt * RATE * S.speed;
      if (S.t >= S.total) { finish(); return; }
      applyUntil(S.t);
      S.raf = requestAnimationFrame(tick);
    }
    function start() {
      stop();
      var seed = (Math.random() * 4294967296) >>> 0;
      S.game = draw({ mu: D.mu, sigma: D.sigma, total: D.total, bands: bands }, seed);
      if (roster) assignPlayers(S.game, seed);
      S.lines = commentary(S.game, names, roster);
      S.total = S.game.periods.reduce(function (a, p) { return a + p.len; }, 0);
      S.xmax = 2400;
      fitChart();
      S.t = 0; S.ei = 0; S.li = 0; S.last = 0; S.pts = [[0, 0]];
      hScore.textContent = "0";
      aScore.textContent = "0";
      log.replaceChildren();
      endSlot.replaceChildren();
      if (S.court) S.court.reset(S.game);
      S.running = true;
      bStart.textContent = "試合開始";
      if (reduce) { finish(); return; }
      applyUntil(0);
      S.raf = requestAnimationFrame(tick);
    }
    function setSpeed(v) {
      S.speed = nextSpeed(S.speed, v);
      bSlow.setAttribute("aria-pressed", String(S.speed === 0.5));
      bX2.setAttribute("aria-pressed", String(S.speed === 2));
      bX4.setAttribute("aria-pressed", String(S.speed === 4));
      if (S.court) S.court.setSlow(S.speed < 1);
    }
    ctrl.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("button") : null;
      if (!b) return;
      var act = b.getAttribute("data-act");
      if (act === "start") { if (!S.running) start(); }
      else if (act === "slow") setSpeed(0.5);
      else if (act === "x2") setSpeed(2);
      else if (act === "x4") setSpeed(4);
      else if (act === "skip") { if (S.running) finish(); }
      else if (act === "again") start();
      else if (act === "speak") {
        S.speak = !S.speak;
        bSpeak.setAttribute("aria-pressed", String(S.speak));
        if (!S.speak && voice) voice.stop();
      }
    });
  }

  var api = { nextSpeed: nextSpeed, rng: rng, normal: normal, bandOf: bandOf, draw: draw, assignPlayers: assignPlayers, commentary: commentary, DEFAULT_BANDS: DEFAULT_BANDS, mount: mount,
              speaker: speaker, rosterOf: rosterOf, court: { possessions: possessions, shooterSlot: shooterSlot, shotSpot: shotSpot, ballOnShot: ballOnShot, ftSpots: ftSpots, layout: layout } };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.GameSim = api;
  if (typeof document !== "undefined") {
    var go = function () { Array.prototype.forEach.call(document.querySelectorAll("section.play"), mount); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go);
    else go();
  }
})(typeof window !== "undefined" ? window : globalThis);
