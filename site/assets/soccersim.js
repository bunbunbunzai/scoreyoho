/* サッカーの試合シミュレーション：予報と同じ見込み（ホームとアウェイの得点の見込み lh・la。独立なポアソン分布）で1試合を抽選し、
   得点板・上から見たピッチ・実況で見せる。選手の名前・背番号・顔・ロゴは出さない（丸と色だけ）。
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

  /** 1試合ぶんの出来事を作る。D は {home, away, lh, la}。forced にスコア [h, a] を渡すと、そのスコアの試合にする（テスト用）。 */
  function makeGame(D, seed, forced) {
    var r = rng(seed), names = { home: D.home, away: D.away };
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

  var api = { rng: rng, poisson: poisson, outcomeNo: outcomeNo, drawScore: drawScore, makeGame: makeGame, minuteLabel: minuteLabel,
              clockText: clockText, statsAt: statsAt, makeLegs: makeLegs, ballAt: ballAt, speaker: speaker, PW: PW, PH: PH };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.SoccerSim = api;
})(typeof window !== "undefined" ? window : globalThis);
