/* サッカーの試合シミュレーション：予報と同じ見込み（ホームとアウェイの得点の見込み lh・la。独立なポアソン分布）で1試合を抽選し、
   得点板・上から見たピッチ・実況で見せる。背番号・顔・ロゴ・ユニフォームは出さない。選手名は、ページの JSON に players があるとき（両チームの出場記録がそろったときだけ入る）だけ、
   シュートとゴールの実況・ゴールの帯・得点の一覧・ピッチの丸の下に出す（どの選手かは抽選とは別の乱数で決める）。
   前半は計算（DOM に触らない。Node のテストでは module.exports）、後半は画面（ブラウザでは window.SoccerSim）。 */
(function (root) {
  "use strict";

  // ---- 乱数と抽選 ----
  function rng(seed) {   // mulberry32：同じ種なら同じ並び
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function poisson(r, lam) {
    var L = Math.exp(-lam), k = 0, p = 1;
    do { k++; p *= r(); } while (p > L);
    return k - 1;
  }
  var EXACT = { "1-0": 1, "2-0": 2, "2-1": 3, "3-0": 4, "3-1": 5, "3-2": 6, "0-1": 8, "0-2": 9, "1-2": 10, "0-3": 11, "1-3": 12, "2-3": 13,
                "0-0": 15, "1-1": 16, "2-2": 17 };
  /** 90分のスコアから、くじの選択肢の番号（1〜7 ホームの勝ち、8〜14 アウェイの勝ち、15〜18 引き分け）。 */
  function outcomeNo(h, a) {
    return EXACT[h + "-" + a] || (h > a ? 7 : h < a ? 14 : 18);
  }
  function drawScore(r, lh, la) {
    return [Math.min(poisson(r, lh), 15), Math.min(poisson(r, la), 15)];
  }
  function pick(r, xs) { return xs[Math.floor(r() * xs.length)]; }
  function between(r, lo, hi) { return lo + r() * (hi - lo); }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  // ---- 時計 ----
  /** 「23分」「45+2分」「90+1分」。t は試合の秒（前半のあとに後半が続く）。 */
  function minuteLabel(g, t) {
    var first = t < g.half, u = first ? t : t - g.half, m = Math.floor(u / 60) + 1, base = first ? 0 : 45;
    return m <= 45 ? (base + m) + "分" : (base + 45) + "+" + (m - 45) + "分";
  }
  function clockText(g, t) {
    if (t >= g.total) return "試合終了";
    return (t < g.half ? "前半 " : "後半 ") + minuteLabel(g, t);
  }

  // ---- 出来事の並び ----
  var SHOT_TYPES = { goal: 1, saved: 1, wide: 1, block: 1, post: 1 };
  var GOAL_HOW = ["右からのクロスを頭で合わせた", "ゴール前のこぼれ球を押し込んだ", "ペナルティエリアの外から決めた", "速攻から抜け出して決めた",
                  "左サイドを崩して流し込んだ", "コーナーキックから押し込んだ", "フリーキックを直接決めた", "細かいパスで崩して決めた"];
  var TEXT = {
    saved: ["枠をとらえたシュートを、キーパーが止めた", "近い距離のシュートはキーパーの正面", "強いシュートをキーパーがはじいた"],
    wide: ["シュートはゴールの左に外れた", "シュートは枠の上", "遠めから狙ったが、右に外れた", "ヘディングはわずかに枠の外"],
    block: ["シュートを相手の守備がブロック", "打ったボールは守備に当たった"],
    post: ["シュートがポストに当たった", "シュートがクロスバーをたたいた"],
    corner: ["コーナーキックを得た"],
    freekick: ["相手のファウルでフリーキック"],
    offside: ["裏へ抜けたが、オフサイド"],
    yellow: ["ファウルで警告（イエローカード）"]
  };

  var WHO_W = { FW: 5, MF: 3, DF: 1, GK: 0 };   // シュートを打つ選手の重み
  /** D.players が両チームとも11人そろっているときだけ、その一覧を返す。そうでなければ null（これまでと同じ表示）。 */
  function rosterOf(D) {
    var p = D && D.players;
    if (!p || typeof p !== "object") return null;
    var ok = function (xs) {
      return Array.isArray(xs) && xs.length === 11 && xs.every(function (x) {
        return x && typeof x === "object" && typeof x.n === "string" && typeof x.s === "string" && x.s !== "";
      });
    };
    return ok(p.home) && ok(p.away) ? p : null;
  }
  /** 誰のシュートか（0〜10）。重みは FW 5・MF 3・DF 1・GK 0。 */
  function pickShooter(r2, list) {
    var w = list.map(function (pl) { return WHO_W[pl && pl.pos] || 0; }), sum = w.reduce(function (a, b) { return a + b; }, 0);
    if (sum <= 0) return 1 + Math.floor(r2() * 10);
    var u = r2() * sum;
    for (var i = 0; i < w.length; i++) { u -= w[i]; if (u < 0) return i; }
    return w.length - 1;
  }

  /** 1試合ぶんの出来事を作る。D は {home, away, lh, la, players?}。forced にスコア [h, a] を渡すと、そのスコアの試合にする（テスト用）。 */
  function makeGame(D, seed, forced) {
    var r = rng(seed), names = { home: D.home, away: D.away };
    var roster = rosterOf(D), r2 = roster ? rng((seed ^ 0x5eed1e) >>> 0) : null;   // 名前の乱数は抽選とは別の流れ
    var score = forced ? [forced[0], forced[1]] : drawScore(r, D.lh, D.la);
    var added = [1 + Math.floor(r() * 4), 2 + Math.floor(r() * 5)];
    var half = (45 + added[0]) * 60, total = half + (45 + added[1]) * 60;
    var lam = { home: D.lh, away: D.la }, list = [], seq = 0;
    function add(t, type, side, text, more) {
      var e = { t: Math.round(t), type: type, side: side, text: text, _n: seq++ };
      if (more) for (var k in more) e[k] = more[k];
      list.push(e);
      return e;
    }
    // 出来事の時刻：前半終了・試合終了・キックオフのすぐそばを避ける。later なら、後ろの時間ほど少し選ばれやすい
    function when(later) {
      for (;;) {
        var t = between(r, 40, total - 40);
        if (Math.abs(t - half) < 40) continue;
        if (later && r() > (0.7 + 0.6 * t / total) / 1.3) continue;
        return t;
      }
    }
    var goalTimes = [];
    ["home", "away"].forEach(function (side, i) {
      for (var n = 0; n < score[i]; n++) {
        var t, tries = 0;
        do { t = when(true); tries++; } while (tries < 200 && goalTimes.some(function (x) { return Math.abs(x - t) < 150; }));
        goalTimes.push(t);
        add(t, "goal", side, "");
      }
      var extra = poisson(r, 4 + 3 * lam[side]);
      for (var s = 0; s < extra; s++) {
        var u = r(), type = u < 0.32 ? "saved" : u < 0.72 ? "wide" : u < 0.96 ? "block" : "post";
        var ts = when(false);
        add(ts, type, side, names[side] + "、" + pick(r, TEXT[type]));
        if ((type === "saved" || type === "block") && r() < 0.35 && ts + 45 < total - 40 && Math.abs(ts + 45 - half) > 40 && ts < half === ts + 45 < half) {
          add(ts + 45, "corner", side, names[side] + "、" + TEXT.corner[0]);
        }
      }
      var corners = poisson(r, 3);
      for (var c = 0; c < corners; c++) add(when(false), "corner", side, names[side] + "、" + TEXT.corner[0]);
      var fks = poisson(r, 4);
      for (var f = 0; f < fks; f++) add(when(false), "freekick", side, names[side] + "、" + TEXT.freekick[0]);
      var offs = poisson(r, 1.6);
      for (var o = 0; o < offs; o++) add(when(false), "offside", side, names[side] + "、" + TEXT.offside[0]);
      var cards = poisson(r, 1.4);
      for (var y = 0; y < cards; y++) add(when(true), "yellow", side, names[side] + "、" + TEXT.yellow[0]);
      var subs = 2 + Math.floor(r() * 2);
      for (var b = 0; b < subs; b++) {
        add(half + between(r, 12 * 60, 42 * 60), "sub", side, names[side] + "、選手を" + (r() < 0.4 ? "2人" : "1人") + "交代");
      }
    });
    var first = r() < 0.5 ? "home" : "away";
    add(0, "kickoff", first, "キックオフ。" + names[first] + "のボールで試合開始");
    add(45 * 60, "added", "", "前半のアディショナルタイムは" + added[0] + "分");
    add(half + 45 * 60, "added", "", "後半のアディショナルタイムは" + added[1] + "分");
    list.sort(function (a, b) { return a.t - b.t || a._n - b._n; });

    // 得点の文と、そこまでのスコア。前半終了・後半開始・試合終了は、スコアが決まってから入れる
    var run = [0, 0], events = [], htDone = false;
    function closeHalf() {
      events.push({ t: half, type: "ht", side: "", text: "前半終了。" + run[0] + "-" + run[1] + "で折り返す" });
      var other = first === "home" ? "away" : "home";
      events.push({ t: half, type: "second", side: other, text: "後半開始。" + names[other] + "のボールで再開" });
      htDone = true;
    }
    list.forEach(function (e) {
      if (!htDone && e.t >= half) closeHalf();
      delete e._n;
      if (e.type === "goal") {
        var i = e.side === "home" ? 0 : 1, j = 1 - i, was = run.slice();
        run[i]++;
        var what = was[0] + was[1] === 0 ? "先制" : was[i] === was[j] ? "勝ち越し" : was[i] + 1 === was[j] ? "同点に追いつく" :
                   was[i] < was[j] ? "1点を返す" : "追加点";
        e.score = run.slice();
        e.text = "ゴール！" + names[e.side] + "が" + what + "、" + run[0] + "-" + run[1] + "。" + pick(r, GOAL_HOW);
      }
      if (roster && SHOT_TYPES[e.type] === 1) {     // シュートとゴールだけ「チーム名・表示名」にする
        e.who = pickShooter(r2, roster[e.side]);
        var tn = names[e.side], disp = tn + "・" + roster[e.side][e.who].s;
        e.text = e.type === "goal" ? "ゴール！" + disp + e.text.slice(4 + tn.length) : disp + e.text.slice(tn.length);
      }
      events.push(e);
    });
    if (!htDone) closeHalf();
    events.push({ t: total, type: "ft", side: "", text: "試合終了。" + D.home + " " + run[0] + "-" + run[1] + " " + D.away });

    function n(side, f) { return events.filter(function (e) { return e.side === side && f(e); }).length; }
    var isShot = function (e) { return SHOT_TYPES[e.type] === 1; };
    var onT = function (e) { return e.type === "goal" || e.type === "saved"; };
    var isCk = function (e) { return e.type === "corner"; };
    var ph = Math.round(clamp(50 + 14 * (D.lh - D.la) / Math.max(D.lh + D.la, 0.4) + between(r, -4, 4), 35, 65));
    return { home: D.home, away: D.away, score: score, no: outcomeNo(score[0], score[1]), added: added, half: half, total: total, first: first,
             events: events,
             stats: { shots: [n("home", isShot), n("away", isShot)], onTarget: [n("home", onT), n("away", onT)],
                      corners: [n("home", isCk), n("away", isCk)], poss: [ph, 100 - ph] } };
  }

  /** その時刻までの数字（得点・シュート・枠内・コーナー）。 */
  function statsAt(g, t) {
    var out = { score: [0, 0], shots: [0, 0], onTarget: [0, 0], corners: [0, 0] };
    g.events.forEach(function (e) {
      if (e.t > t || !e.side) return;
      var i = e.side === "home" ? 0 : 1;
      if (e.type === "goal") out.score[i]++;
      if (SHOT_TYPES[e.type] === 1) out.shots[i]++;
      if (e.type === "goal" || e.type === "saved") out.onTarget[i]++;
      if (e.type === "corner") out.corners[i]++;
    });
    return out;
  }

  // ---- ボールの道すじ ----
  // ピッチは 105×68（メートル）。計算はずっと「ホームが右（x=105）のゴールへ攻める」向きで書き、後半の向きの入れ替えは描くときにする。
  var PW = 105, PH = 68, CX = 52.5, CY = 34;
  function flipX(side, x) { return side === "home" ? x : PW - x; }   // 「右へ攻める」向きの x を、その側の実際の x に

  /** 出来事の並びから、ボールの道すじ（すき間の無い区間の並び）を作る。区間は {t0, t1, x0, y0, x1, y1, side, kind}。
      kind は pass（つなぐ）・shot（シュート）・hold（止まっている）。得点のシュートは、得点の時刻に相手のゴールの中で終わる。 */
  function makeLegs(g, seed) {
    var r = rng((seed ^ 0x9E3779B9) >>> 0), legs = [];
    var cur = { t: 0, x: CX, y: CY, side: g.first };
    function leg(t1, x1, y1, side, kind) {
      t1 = Math.min(Math.round(t1), g.total);
      if (t1 <= cur.t) return;
      legs.push({ t0: cur.t, t1: t1, x0: cur.x, y0: cur.y, x1: x1, y1: y1, side: side, kind: kind });
      cur = { t: t1, x: x1, y: y1, side: side };
    }
    // 次の出来事の場所（tx, ty）へ、tEnd までにパスをつないで運ぶ。最後の2本は side のボール
    function carry(tEnd, tx, ty, side) {
      var gap = tEnd - cur.t;
      if (gap <= 0) return;
      var n = Math.max(1, Math.round(gap / 55)), t0 = cur.t, x0 = cur.x, y0 = cur.y, other = side === "home" ? "away" : "home";
      var own = g.stats.poss[side === "home" ? 0 : 1] / 100;
      for (var i = 1; i <= n; i++) {
        var k = i / n, last = i > n - 2;
        var who = last ? side : (r() < own ? side : other);
        var x = i === n ? tx : clamp(x0 + (tx - x0) * k + between(r, -14, 14), 4, PW - 4);
        var y = i === n ? ty : clamp(y0 + (ty - y0) * k + between(r, -16, 16), 3, PH - 3);
        leg(t0 + gap * k, x, y, who, "pass");
      }
    }
    function hold(t1, side) { leg(t1, cur.x, cur.y, side || cur.side, "hold"); }
    var SHOT = 30;   // シュートの区間の長さ（試合の秒）
    g.events.forEach(function (e, idx) {
      var next = g.events[idx + 1], limit = next ? next.t : g.total, side = e.side, opp = side === "home" ? "away" : "home";
      if (e.type === "kickoff" || e.type === "second") {
        if (e.type === "second") { cur = { t: cur.t, x: CX, y: CY, side: side }; }
        return;
      }
      if (e.type === "ht" || e.type === "ft") { carry(e.t, cur.x, cur.y, cur.side); return; }
      if (e.type === "added" || e.type === "sub" || e.type === "yellow") return;
      var room = e.t - SHOT - cur.t;                            // シュートの前に、ボールを運ぶ時間があるか
      if (room <= 5 && e.type !== "goal") return;               // 前の出来事と近すぎるときは、道すじを足さない（実況と数字には出る）
      if (SHOT_TYPES[e.type] === 1) {
        var sx = flipX(side, between(r, 84, 97)), sy = between(r, 20, 48);
        if (room > 5) carry(e.t - SHOT, sx, sy, side);          // 得点は、時間が無くても今の場所から打つ（得点の時刻にゴールの中へ）
        else { sx = cur.x; sy = cur.y; }
        var gx, gy;
        if (e.type === "goal") { gx = flipX(side, 106.5); gy = between(r, 31, 37); }
        else if (e.type === "saved") { gx = flipX(side, 103.5); gy = between(r, 32, 36); }
        else if (e.type === "wide") { gx = flipX(side, 107); gy = r() < 0.5 ? between(r, 24, 29.5) : between(r, 38.5, 44); }
        else if (e.type === "post") { gx = flipX(side, 105); gy = r() < 0.5 ? 30.4 : 37.6; }
        else { gx = flipX(side, (flipX(side, sx) + 100) / 2); gy = (sy + CY) / 2; }
        leg(e.t, gx, gy, side, "shot");
        var rest = Math.min(e.type === "goal" ? 150 : 70, limit - e.t - 1);
        if (rest > 0) hold(e.t + rest, e.type === "goal" ? side : opp);
        if (e.type === "goal") cur = { t: cur.t, x: CX, y: CY, side: opp };                       // 失点した側のキックオフ
        else if (e.type !== "block") cur = { t: cur.t, x: flipX(side, 99), y: CY, side: opp };    // ゴールキック（キーパーから）
        else cur.side = opp;
        return;
      }
      if (e.type === "corner") {
        var top = r() < 0.5;
        carry(e.t - SHOT, flipX(side, between(r, 92, 101)), top ? between(r, 3, 12) : between(r, 56, 65), side);
        leg(e.t, flipX(side, 105), top ? 0 : PH, side, "pass");                                    // コーナーへ出る
        if (limit - e.t > 50) { hold(e.t + 20, side); leg(e.t + 45, flipX(side, between(r, 93, 99)), between(r, 27, 41), side, "pass"); }
        return;
      }
      if (e.type === "freekick" || e.type === "offside") {
        var fx = flipX(side, e.type === "offside" ? between(r, 80, 92) : between(r, 38, 80)), fy = between(r, 10, 58);
        carry(e.t, fx, fy, side);
        if (limit - e.t > 40) hold(e.t + 25, e.type === "offside" ? opp : side);
        if (e.type === "offside") cur.side = opp;
      }
    });
    if (cur.t < g.total) hold(g.total, cur.side);
    return legs;
  }

  /** 時刻 t のボールの位置と、ボールを持っている側。 */
  function ballAt(legs, t) {
    var lo = 0, hi = legs.length - 1;
    if (t >= legs[hi].t1) return { x: legs[hi].x1, y: legs[hi].y1, side: legs[hi].side, kind: legs[hi].kind };
    while (lo < hi) { var m = (lo + hi) >> 1; if (legs[m].t1 <= t) lo = m + 1; else hi = m; }
    var L = legs[lo], k = L.t1 === L.t0 ? 1 : clamp((t - L.t0) / (L.t1 - L.t0), 0, 1);
    return { x: L.x0 + (L.x1 - L.x0) * k, y: L.y0 + (L.y1 - L.y0) * k, side: L.side, kind: L.kind };
  }

  // ---- 読み上げ ----
  /** 実況の読み上げ。読んでいる行は途中で切らず、終わったら、待っている行のうちいちばん新しいものを読む。
      synth は speechSynthesis、Utter は SpeechSynthesisUtterance（テストでは偽物）。 */
  function speaker(synth, Utter) {
    var busy = false, waiting = null;
    function next() {
      if (waiting === null) { busy = false; return; }
      var u = new Utter(waiting);
      waiting = null;
      busy = true;
      u.lang = "ja-JP";
      u.rate = 1.15;
      u.onend = next;
      u.onerror = next;
      synth.speak(u);
    }
    return {
      say: function (text) { waiting = text; if (!busy) next(); },
      stop: function () { waiting = null; }
    };
  }

  /* 速さのボタン：押したものだけが効き、同じものをもう一度押すとふつう（1）に戻る。 */
  function nextSpeed(cur, pressed) { return cur === pressed ? 1 : pressed; }

  var api = { rosterOf: rosterOf, nextSpeed: nextSpeed, rng: rng, poisson: poisson, outcomeNo: outcomeNo, drawScore: drawScore, makeGame: makeGame, minuteLabel: minuteLabel,
              clockText: clockText, statsAt: statsAt, makeLegs: makeLegs, ballAt: ballAt, speaker: speaker, PW: PW, PH: PH };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.SoccerSim = api;
  if (typeof document === "undefined") return;      // Node（テスト）はここまで

  // ---- 画面 ----
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function cssVar(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }
  // 4-4-2 の基本の位置（右へ攻める向き）：[x, y, ボールに合わせて動く大きさ]。0番目がキーパー
  var FORM = [[5, 34, 0.06], [22, 9, 0.5], [19, 25, 0.5], [19, 43, 0.5], [22, 59, 0.5], [42, 8, 0.62], [39, 26, 0.62], [39, 42, 0.62],
              [42, 60, 0.62], [60, 25, 0.72], [60, 43, 0.72]];
  var VX0 = -5, VY0 = -4, VW = 115, VH = 76;        // 見せる範囲（ゴールの奥と、ラインの外まで）

  /** 上から見たピッチ。step で選手をボールに合わせて動かし、draw で描く。位置はずっと「ホームが右へ攻める」向きで持ち、
      後半（second）は描くときに180度回す。 */
  /** 丸の番号（FORM の並び）ごとの、players[side] の番号。GK は0番、残りは x の小さい順（DF→MF→FW）に1〜10番。 */
  var SLOT = (function () {
    var idx = [], out = [0];
    for (var i = 1; i < FORM.length; i++) idx.push(i);
    idx.sort(function (a, b) { return FORM[a][0] - FORM[b][0] || a - b; });
    idx.forEach(function (d, k) { out[d] = k + 1; });
    return out;
  })();

  function Pitch(box, names, players) {
    var slow = false, nLabels = 0;
    var cv = el("canvas", "play-court"), ctx = cv.getContext("2d"), W = 0, H = 0, dpr = 1, k = 1;
    cv.setAttribute("role", "img");
    cv.setAttribute("aria-label", "上から見たピッチ。青が" + names.home + "、橙が" + names.away + "、白がボール");
    box.append(cv);
    var P = { home: [], away: [] };
    function reset() {
      ["home", "away"].forEach(function (s) {
        P[s] = FORM.map(function (f) { return { x: s === "home" ? f[0] : PW - f[0], y: f[1] }; });
      });
    }
    reset();
    function size() {
      var w = Math.round(box.getBoundingClientRect().width) || 600;
      dpr = window.devicePixelRatio || 1;
      W = w; H = Math.round(w * VH / VW); k = W / VW;
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
      cv.style.height = H + "px";
    }
    function sx(x) { return (x - VX0) * k; }
    function sy(y) { return (y - VY0) * k; }
    function step(ball, dt) {
      ["home", "away"].forEach(function (s) {
        var has = ball.side === s, bx = s === "home" ? ball.x : PW - ball.x, near = -1, best = 1e9;
        FORM.forEach(function (f, i) {
          var gk = i === 0;
          var x = f[0] + (bx - CX) * f[2] + (gk ? 0 : has ? 5 : -3), y = f[1] + (ball.y - CY) * (gk ? 0.1 : 0.24);
          x = gk ? clamp(x, 2, 12) : clamp(x, 9, 99);
          var p = P[s][i];
          p.tx = s === "home" ? x : PW - x;
          p.ty = clamp(y, 3, PH - 3);
          var d = (p.x - ball.x) * (p.x - ball.x) + (p.y - ball.y) * (p.y - ball.y);
          if (!gk && d < best) { best = d; near = i; }
        });
        if (near >= 0 && ball.x > 0 && ball.x < PW && ball.kind !== "shot") {    // ボールにいちばん近い選手が寄る
          var q = P[s][near];
          q.tx = clamp(ball.x + (has ? 0 : s === "home" ? -2.5 : 2.5), 1, PW - 1);
          q.ty = clamp(ball.y + (has ? 0 : 0.8), 1, PH - 1);
        }
        var a = Math.min(1, dt * 5);
        P[s].forEach(function (p) { p.x += (p.tx - p.x) * a; p.y += (p.ty - p.y) * a; });
      });
    }
    function draw(ball, second, flash) {
      var c = ctx, col = { home: cssVar("--sky", "#0b5cad"), away: cssVar("--sun", "#f26b1d") };
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.fillStyle = "#2a8347";
      c.fillRect(0, 0, W, H);
      c.fillStyle = "#2f8f4e";
      for (var i = 0; i < 10; i += 2) c.fillRect(sx(i * 10.5), sy(0), 10.5 * k, PH * k);
      c.strokeStyle = "rgba(255,255,255,.85)";
      c.lineWidth = Math.max(1, k * 0.25);
      c.strokeRect(sx(0), sy(0), PW * k, PH * k);
      c.beginPath(); c.moveTo(sx(CX), sy(0)); c.lineTo(sx(CX), sy(PH)); c.stroke();
      c.beginPath(); c.arc(sx(CX), sy(CY), 9.15 * k, 0, Math.PI * 2); c.stroke();
      [[0, 1], [PW, -1]].forEach(function (g) {
        c.strokeRect(sx(g[0]) - (g[1] < 0 ? 16.5 * k : 0), sy(CY - 20.16), 16.5 * k, 40.32 * k);
        c.strokeRect(sx(g[0]) - (g[1] < 0 ? 5.5 * k : 0), sy(CY - 9.16), 5.5 * k, 18.32 * k);
        c.strokeRect(sx(g[0]) - (g[1] > 0 ? 2 * k : 0), sy(CY - 3.66), 2 * k, 7.32 * k);
      });
      function pt(x, y) { return second ? [sx(PW - x), sy(PH - y)] : [sx(x), sy(y)]; }
      var r = Math.max(4, 1.5 * k);
      ["home", "away"].forEach(function (s) {
        P[s].forEach(function (p, i) {
          var q = pt(p.x, p.y);
          c.beginPath(); c.arc(q[0], q[1], r, 0, Math.PI * 2);
          c.fillStyle = col[s]; c.fill();
          c.lineWidth = Math.max(1, r * 0.3);
          c.strokeStyle = i === 0 ? "#14202e" : "#fff";      // キーパーは縁を濃くする
          c.stroke();
        });
      });
      nLabels = 0;
      if (players) {
        // 名前：ゆっくりなら22人、それ以外はボールを持つ側でボールにいちばん近い1人。ホームは丸の下、アウェイは上（はみ出すときだけ反対側）
        var fs = W < 420 ? 9 : 10, nearest = -1, bd = 1e9;
        c.font = fs + "px system-ui, -apple-system, 'Hiragino Sans', 'Noto Sans JP', sans-serif";
        c.textAlign = "center"; c.textBaseline = "alphabetic"; c.lineJoin = "round";
        if (!slow) {
          P[ball.side] && P[ball.side].forEach(function (p, i) {
            var d = (p.x - ball.x) * (p.x - ball.x) + (p.y - ball.y) * (p.y - ball.y);
            if (d < bd) { bd = d; nearest = i; }
          });
        }
        ["home", "away"].forEach(function (s) {
          P[s].forEach(function (p, i) {
            if (!slow && !(s === ball.side && i === nearest)) return;
            var pl = players[s][SLOT[i]];
            if (!pl) return;
            var q = pt(p.x, p.y), below = s === "home", y = below ? q[1] + r + fs : q[1] - r - 3;
            var hw = c.measureText(pl.s).width / 2 + 2, lx = Math.max(hw, Math.min(W - hw, q[0]));   // 左右にはみ出さない
            if (below && y + 2 > H) y = q[1] - r - 3; else if (!below && y - fs < 0) y = q[1] + r + fs;
            c.lineWidth = 3; c.strokeStyle = "#2a8347"; c.strokeText(pl.s, lx, y);
            c.fillStyle = cssVar("--ink", "#16202c"); c.fillText(pl.s, lx, y);
            nLabels++;
          });
        });
      }
      window.__simLabels = nLabels;
      var b = pt(ball.x, ball.y);
      c.beginPath(); c.arc(b[0], b[1], Math.max(3, 0.95 * k), 0, Math.PI * 2);
      c.fillStyle = "#fff"; c.fill();
      c.lineWidth = 1; c.strokeStyle = "#14202e"; c.stroke();
      if (flash) {
        var fs = Math.max(16, Math.round(W / 16));
        c.fillStyle = "rgba(20,32,46,.72)";
        c.fillRect(0, H / 2 - fs, W, fs * 2);
        c.fillStyle = "#fff";
        c.font = "700 " + fs + "px system-ui, -apple-system, 'Hiragino Sans', 'Noto Sans JP', sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText(flash, W / 2, H / 2);
      }
    }
    size();
    return { size: size, step: step, draw: draw, reset: reset, setSlow: function (on) { slow = !!on; } };
  }

  function mount(sec) {
    var dataEl = sec.querySelector(".play-data"), rootEl = sec.querySelector(".play-root");
    if (!dataEl || !rootEl || rootEl.getAttribute("data-ready")) return;
    rootEl.setAttribute("data-ready", "1");
    var D = JSON.parse(dataEl.textContent), names = { home: D.home, away: D.away };
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

    // 得点板
    var board = el("div", "play-board"), hScore = el("b", "pb-score", "0"), aScore = el("b", "pb-score", "0");
    var clockEl = el("span", "pb-clock", "前半 1分");
    var hb = el("div", "pb-team pb-home"), ab = el("div", "pb-team pb-away"), mid = el("div", "pb-mid");
    hb.append(el("span", "pb-name", D.home), hScore);
    ab.append(aScore, el("span", "pb-name", D.away));
    mid.append(clockEl);
    board.append(hb, mid, ab);
    // ピッチ、攻める向き、時間の帯（得点の印）、数字の行、実況、操作、終わりの欄
    var box = el("div", "play-court-box"), dir = el("p", "play-dir"), tl = el("div", "play-tl"), fill = el("span", "tl-fill"), halfMark = el("span", "tl-half");
    tl.setAttribute("role", "img");
    tl.append(fill, halfMark);
    var stats = el("p", "play-stats"), log = el("ol", "play-log"), ctrl = el("div", "play-ctrl"), endSlot = el("div", "play-end-slot");
    log.setAttribute("aria-live", "polite");
    endSlot.setAttribute("aria-live", "polite");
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
    rootEl.append(board, box, dir, tl, stats, log, ctrl, endSlot);
    var roster = rosterOf(D);
    var pitch = Pitch(box, names, roster);
    function whoName(e) { return roster && Number.isInteger(e.who) && roster[e.side][e.who] ? names[e.side] + "・" + roster[e.side][e.who].s : names[e.side]; }
    var voice = root.speechSynthesis && typeof SpeechSynthesisUtterance !== "undefined" ? speaker(root.speechSynthesis, SpeechSynthesisUtterance) : null;
    if (!voice) bSpeak.hidden = true;
    var S = { g: null, legs: null, t: 0, ei: 0, speed: 1, running: false, raf: 0, last: 0, speak: false, bulk: false, done: false,
              flash: null, flashUntil: 0 };

    function ball() { return ballAt(S.legs, S.t); }
    function render(dt) {
      var b = ball(), second = S.t >= S.g.half && S.t < S.g.total || (S.t >= S.g.total && true);
      if (dt) pitch.step(b, dt);
      pitch.draw(b, second, S.flash && performance.now() < S.flashUntil ? S.flash : null);
      clockEl.textContent = clockText(S.g, S.t);
      fill.style.width = (S.t / S.g.total * 100).toFixed(2) + "%";
      dir.textContent = "";
      var h = el("b", "t-home", second ? "← " + D.home : D.home + " →"), a = el("b", "t-away", second ? D.away + " →" : "← " + D.away);
      dir.append("攻める向き：", second ? a : h, "　", second ? h : a);
    }
    function showStats() {
      var s = statsAt(S.g, S.t), p = S.g.stats.poss;
      stats.textContent = "シュート " + s.shots[0] + "-" + s.shots[1] + "　枠内 " + s.onTarget[0] + "-" + s.onTarget[1] +
        "　コーナー " + s.corners[0] + "-" + s.corners[1] + "　ボール支配率 " + p[0] + "%-" + p[1] + "%";
    }
    function line(e) {
      var plain = { kickoff: 1, ht: 1, second: 1, ft: 1, added: 1 }[e.type];
      var text = (plain ? "" : minuteLabel(S.g, e.t) + "　") + e.text, li = el("li");
      if (e.type === "goal") li.append(el("b", "", text)); else li.textContent = text;
      log.append(li);
      while (log.children.length > 3) log.removeChild(log.firstChild);
      if (S.speak && voice && !S.bulk) voice.say(text);
    }
    function fire(e) {
      line(e);
      if (e.type === "goal") {
        hScore.textContent = e.score[0];
        aScore.textContent = e.score[1];
        var who = e.side === "home" ? hb : ab;
        who.classList.remove("pb-hit");
        void who.offsetWidth;
        who.classList.add("pb-hit");
        var m = el("i", "tl-g " + (e.side === "home" ? "h" : "a"));
        m.style.left = (e.t / S.g.total * 100).toFixed(2) + "%";
        tl.append(m);
        S.flash = "ゴール！ " + whoName(e) + "　" + e.score[0] + "-" + e.score[1];
        S.flashUntil = performance.now() + 1800;
      } else if (e.type === "ht") {
        S.flash = "前半終了";
        S.flashUntil = performance.now() + 1500;
      }
      showStats();
    }
    function advance(to) {
      S.t = Math.min(to, S.g.total);
      var ev = S.g.events;
      while (S.ei < ev.length && ev[S.ei].t <= S.t) fire(ev[S.ei++]);
    }
    function endPanel() {
      var g = S.g, box2 = el("div", "play-end"), no = g.no, mark = "";
      for (var m in D.marks) if (D.marks[m] === no) mark = m;
      box2.append(el("p", "pe-score", "試合終了　" + D.home + " " + g.score[0] + "-" + g.score[1] + " " + D.away));
      var label = D.labels && D.labels[no - 1] ? D.labels[no - 1] : "", pct = D.probs ? D.probs[no - 1] : null;
      box2.append(el("p", "", "この結果は、くじの選択肢では「" + label + "」。" +
        (mark ? "予報の" + mark + "（" + pct + "%）にあたる。" : "予報の◎〇▲には入っていない（予報の確率は" + pct + "%）。")));
      var goals = g.events.filter(function (e) { return e.type === "goal"; })
        .map(function (e) { return minuteLabel(g, e.t) + " " + whoName(e); });
      box2.append(el("p", "", goals.length ? "得点：" + goals.join("、") : "得点：なし"));
      if (D.result) {
        box2.append(el("p", "", "実際の試合は " + D.result.home + "-" + D.result.away + " だった（選択肢は「" +
          (D.labels && D.labels[D.result.no - 1] || "") + "」）。"));
      }
      box2.append(el("p", "note", "予報の確率から抽選した1つの例で、実際の試合の結果ではない。「もう一度」を押すと、別の抽選になる。"));
      endSlot.textContent = "";
      endSlot.append(box2);
    }
    function finish() {
      S.running = false;
      S.done = true;
      cancelAnimationFrame(S.raf);
      S.flash = "試合終了";
      S.flashUntil = performance.now() + 60000;
      render(0);
      bStart.textContent = "試合開始";
      endPanel();
    }
    function tick(now) {
      if (!S.running) return;
      var dt = Math.min(0.1, (now - S.last) / 1000);
      S.last = now;
      advance(S.t + dt * 60 * S.speed);
      render(dt);
      if (S.t >= S.g.total) { finish(); return; }
      S.raf = requestAnimationFrame(tick);
    }
    function reset() {
      cancelAnimationFrame(S.raf);
      var seed = (Date.now() ^ Math.floor(Math.random() * 0x7fffffff)) >>> 0;
      S.g = makeGame(D, seed);
      S.legs = makeLegs(S.g, seed);
      S.t = 0; S.ei = 0; S.running = false; S.done = false; S.flash = null;
      hScore.textContent = "0";
      aScore.textContent = "0";
      log.textContent = "";
      endSlot.textContent = "";
      Array.prototype.slice.call(tl.querySelectorAll(".tl-g")).forEach(function (m) { m.remove(); });
      halfMark.style.left = (S.g.half / S.g.total * 100).toFixed(2) + "%";
      tl.setAttribute("aria-label", "試合の進み具合と、得点の時刻");
      bStart.textContent = "試合開始";
      pitch.reset();
      showStats();
      render(0);
    }
    function skip() {
      cancelAnimationFrame(S.raf);
      S.bulk = true;
      log.setAttribute("aria-live", "off");
      advance(S.g.total);
      S.bulk = false;
      log.setAttribute("aria-live", "polite");
      pitch.step(ball(), 1);
      finish();
    }
    function start() {
      if (S.done) reset();
      if (S.running) {                      // 一時停止
        S.running = false;
        cancelAnimationFrame(S.raf);
        bStart.textContent = "再開";
        return;
      }
      if (reduce) { skip(); return; }       // 動きを減らす設定：動かさずに結果と実況だけ
      S.running = true;
      S.last = performance.now();
      bStart.textContent = "一時停止";
      if (S.t === 0 && S.ei === 0) advance(0);
      S.raf = requestAnimationFrame(tick);
    }
    ctrl.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("button") : null;
      if (!b) return;
      var act = b.getAttribute("data-act");
      if (act === "start") start();
      else if (act === "slow" || act === "x2" || act === "x4") {
        S.speed = nextSpeed(S.speed, act === "slow" ? 0.5 : act === "x2" ? 2 : 4);
        bSlow.setAttribute("aria-pressed", String(S.speed === 0.5));
        bX2.setAttribute("aria-pressed", String(S.speed === 2));
        bX4.setAttribute("aria-pressed", String(S.speed === 4));
        pitch.setSlow(S.speed < 1);
        render(0);
      } else if (act === "skip") { if (S.done) return; skip(); }
      else if (act === "again") reset();
      else if (act === "speak") {
        S.speak = !S.speak;
        bSpeak.setAttribute("aria-pressed", String(S.speak));
        if (!S.speak && voice) voice.stop();
      }
    });
    window.addEventListener("resize", function () { pitch.size(); render(0); });
    reset();
  }

  var go = function () { Array.prototype.forEach.call(document.querySelectorAll('section.play[data-sim="soccer"]'), mount); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
})(typeof window !== "undefined" ? window : globalThis);
