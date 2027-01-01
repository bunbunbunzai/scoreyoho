/* 見本4：選手10人が1人ずつ動くコート。
   どの攻撃で何点入るかは gamesim.js の抽選（予報と同じ確率）のまま。選手の動き・作戦はこの動画用の演出。 */
(function (root) {
  "use strict";
  var CW = 28, CH = 15, HOOP = 1.575, DT = 1 / 120, DUR = 4.3, REL = 3.85;
  function cl(x, a, b) { return Math.max(a, Math.min(b, x)); }
  // 作戦。[時刻, ゴールからの奥行き, 横]。s は左右の向き。ball は [時刻, 持つ人]
  var PLAYS = {
    // スクリーンを使って外から切れ込み、ゴール下へ走る5番に渡す
    pick: { shooter: 4, ball: [[.62, 0], [2.95, 4]], wp: [
      [[.6, 9.2, .6], [1.95, 7.9, 1.6], [2.3, 6.2, -2.6], [2.7, 4.4, -3.0], [3.3, 6.0, -4.6]],
      [[0, 5.4, -5.6], [2.0, 2.4, -6.6], [2.9, .3, -6.7]],
      [[0, 4.6, 6.2], [2.2, 6.6, 4.6], [3.0, 7.6, 1.8]],
      [[.75, 7.6, 4.2], [1.9, 2.6, 5.4], [2.7, .6, 6.6]],
      [[0, 4.2, 2.6], [1.65, 7.3, .2], [2.5, 3.6, .9], [3.1, .9, .9]]] },
    // 4番に当てて、逆の外にいた2番がゴールへ走りこむ
    cut: { shooter: 1, ball: [[.62, 0], [2.2, 3], [3.15, 1]], wp: [
      [[.6, 8.8, 1.6], [2.0, 7.6, 3.4], [2.5, 8.2, 5.4], [3.3, 7.8, 2.2]],
      [[0, 6.2, -5.2], [1.9, 7.9, -6.2], [2.65, 3.2, -2.6], [3.15, .9, -.9]],
      [[0, 1.4, 6.7], [2.2, 3.8, 6.4], [3.0, 6.2, 5.2]],
      [[.75, 6.4, -1.0], [1.75, 4.9, .4], [3.3, 2.6, 1.9]],
      [[0, 1.4, 2.8], [2.1, .8, 4.6], [3.1, 3.2, 4.4]]] },
    // 1番が中へ切れこんで守りを集め、外で待ち直した3番へ。シュートのあと4・5番はリバウンドへ
    kick: { shooter: 2, ball: [[.62, 0], [3.0, 2]], wp: [
      [[.6, 9.0, -1.0], [2.05, 7.2, -2.2], [2.45, 3.4, -1.2], [3.1, 1.8, -2.8], [3.6, 4.2, -4.6]],
      [[0, 5.6, -5.8], [2.3, 1.2, -6.7], [3.3, 4.2, -6.2]],
      [[0, 3.0, 6.0], [2.1, .6, 6.6], [2.6, 5.0, 5.75]],
      [[.75, 7.8, 2.6], [2.3, 8.0, .4], [3.5, 2.6, .8]],
      [[0, 2.0, -2.6], [2.2, 1.2, 2.6], [3.4, 1.5, 1.6]]] }
  };
  var MAX = [14.5, 15.5, 15, 13.4, 12.8], ACC = [62, 66, 60, 52, 48];
  function build(list) {          // list: [{team, right, play, s, made}]
    var P = [], i, t, out = [];   // P[0..4]=home, P[5..9]=away
    for (i = 0; i < 10; i++) P.push({ x: 14 + (i % 5 - 2) * 2.2, y: 2 + (i * 5 % 11), vx: 0, vy: 0, hist: [] });
    var ball = { x: 14, y: 7.5, h: 0 }, total = 0;
    list.forEach(function (ps, n) {
      var pl = PLAYS[ps.play], s = ps.s, off = ps.team === "home" ? 0 : 5, def = 5 - off, dur = ps.dur || DUR;
      var C = function (d, l) { return [ps.right ? CW - HOOP - d : HOOP + d, 7.5 + l * s]; };
      var hoop = C(0, 0), rear = C(CW - 2 * HOOP, 0), rel0 = null, from = { x: ball.x, y: ball.y };
      for (t = 0; t < dur - 1e-9; t += DT) {
        var hold = null, k, pass = null;
        pl.ball.forEach(function (b, bi) { if (t >= b[0]) hold = b[1]; if (t >= b[0] - .24 && t < b[0]) pass = [bi ? pl.ball[bi - 1][1] : 3, b[1], (t - b[0] + .24) / .24]; });
        for (k = 0; k < 10; k++) {
          var me = P[k], mine = k >= off && k < off + 5, r = k % 5, tx, ty, slow = 1;
          if (mine) {
            var w = null; pl.wp[r].forEach(function (q) { if (t >= q[0]) w = q; });
            if (!w) { var g = r === 3 ? C(CW - 2 * HOOP + .5, ps.afterMiss ? 1.2 : .7) : C(19.8, -2.2); w = [0, 0, 0]; tx = g[0]; ty = g[1]; }
            else { var c = C(w[1], w[2]); tx = c[0]; ty = c[1]; }
            if (ps.hold && t > 1.0) slow = .28;
          } else {
            var m = P[off + r], h = m.hist[Math.max(0, m.hist.length - 11)] || [m.x, m.y];
            var dx = hoop[0] - h[0], dy = hoop[1] - h[1], dist = Math.hypot(dx, dy) || 1;
            if (dist > 11.5) { var gd = C([6.8, 4.6, 4.2, 2.6, 1.8][r], [0, -3.2, 3.0, -1.2, 1.3][r]); tx = gd[0]; ty = gd[1]; }
            else {
              var far = Math.hypot(ball.x - h[0], ball.y - h[1]), on = hold === r;      // ボールから遠い人ほど中へ寄る
              var sag = on ? 1.15 : 1.25 + Math.min(2.3, Math.max(0, far - 3.5) * .33); sag = Math.min(sag, dist * .62);
              tx = h[0] + dx / dist * sag + m.vx * .05; ty = h[1] + dy / dist * sag + m.vy * .05;
            }
          }
          tx += Math.sin(total * 2.1 + k * 1.9) * .22 + Math.sin(total * 4.3 + k * 2.7) * .09;
          ty += Math.cos(total * 1.8 + k * 2.3) * .26 + Math.sin(total * 3.9 + k * 1.3) * .09;
          var ex = tx - me.x, ey = ty - me.y, d = Math.hypot(ex, ey) || 1e-6, sp = Math.min(MAX[r] * slow, d * 5.2);
          var ax = (ex / d * sp - me.vx) * 11, ay = (ey / d * sp - me.vy) * 11, a = Math.hypot(ax, ay), A = ACC[r];
          if (a > A) { ax *= A / a; ay *= A / a; }
          for (var j = 0; j < 10; j++) if (j !== k) {     // ぶつからないように離れる（スクリーンでは守る人が引っかかる）
            var rx = me.x - P[j].x, ry = me.y - P[j].y, rd = Math.hypot(rx, ry) || .01;
            if (rd < 1.35) { var f = (1.35 - rd) * 190; ax += rx / rd * f; ay += ry / rd * f; }
          }
          me.ax = ax; me.ay = ay;
        }
        P.forEach(function (q) {
          q.vx += q.ax * DT; q.vy += q.ay * DT; q.x = cl(q.x + q.vx * DT, .35, CW - .35); q.y = cl(q.y + q.vy * DT, .45, CH - .45);
          q.hist.push([q.x, q.y]); if (q.hist.length > 80) q.hist.shift();
        });
        // ボール
        P.forEach(function (q) { var v = Math.hypot(q.vx, q.vy), hx = hoop[0] - q.x, hy = hoop[1] - q.y, hd = Math.hypot(hx, hy) || 1;
          var ux = v > 1.5 ? q.vx / v : hx / hd, uy = v > 1.5 ? q.vy / v : hy / hd; q.ox = (q.ox || 0) + (ux - (q.ox || 0)) * .07; q.oy = (q.oy || 0) + (uy - (q.oy || 0)) * .07; });
        var at = function (r) { var q = P[off + r]; return [q.x + q.ox * .5 - q.oy * .42, q.y + q.oy * .5 + q.ox * .42]; };
        var bp, bh = 0, carrier = -1;
        if (!ps.hold && t >= REL) {
          if (!rel0) rel0 = [ball.x, ball.y];
          var u = (t - REL) / (dur - REL), e = ps.made ? hoop : [hoop[0] + (ps.right ? -.3 : .3), hoop[1] + .15 * s];
          bp = [rel0[0] + (e[0] - rel0[0]) * u, rel0[1] + (e[1] - rel0[1]) * u]; bh = Math.sin(Math.PI * u) * Math.min(1, .35 + Math.hypot(rel0[0] - hoop[0], rel0[1] - hoop[1]) * .11);
        } else if (pass) {
          var p0 = at(pass[0]), p1 = at(pass[1]); if (pass[2] < .06 || !ps.p0) ps.p0 = p0;
          bp = [ps.p0[0] + (p1[0] - ps.p0[0]) * pass[2], ps.p0[1] + (p1[1] - ps.p0[1]) * pass[2]]; bh = Math.sin(Math.PI * pass[2]) * .3;
          if (pass[2] > .97) ps.p0 = null;
        } else if (hold == null) {         // 入ったボール・外れたボールを4番が拾う
          var g3 = at(3), v2 = cl(t / .32, 0, 1); bp = [from.x + (g3[0] - from.x) * v2, from.y + (g3[1] - from.y) * v2]; bh = ps.afterMiss ? Math.sin(Math.PI * v2) * .6 : 0;
          if (v2 >= 1) carrier = off + 3;
        } else { bp = at(hold); carrier = off + hold; bh = Math.abs(Math.sin(t * 11)) * .1; }
        if (carrier >= 0) { ball.x += (bp[0] - ball.x) * .35; ball.y += (bp[1] - ball.y) * .35; } else { ball.x = bp[0]; ball.y = bp[1]; }
        ball.h = bh;
        out.push({ n: n, p: P.map(function (q) { return [q.x, q.y]; }), b: [ball.x, ball.y, bh], c: carrier });
        total += DT;
      }
    });
    return out;
  }
  function draw(cv, W, H, dpr, F, i, pops) {
    var ctx = cv.getContext("2d"), X = function (x) { return x / CW * W; }, Y = function (y) { return y / CH * H; };
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#fbf3e6"; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "#b99f7c"; ctx.lineWidth = 1.2;
    ctx.strokeRect(.6, .6, W - 1.2, H - 1.2);
    ctx.beginPath(); ctx.moveTo(X(14), 0); ctx.lineTo(X(14), H); ctx.stroke();
    ctx.beginPath(); ctx.arc(X(14), Y(7.5), X(1.8), 0, 7); ctx.stroke();
    [0, 1].forEach(function (sd) {
      var bx = sd ? CW : 0, dr = sd ? -1 : 1, hx = bx + dr * HOOP, a0 = Math.asin(6.6 / 6.75);
      ctx.fillStyle = "rgba(242,107,29,.13)"; ctx.fillRect(Math.min(X(bx), X(bx + dr * 5.8)), Y(5.05), X(5.8), Y(4.9));
      ctx.strokeRect(Math.min(X(bx), X(bx + dr * 5.8)), Y(5.05), X(5.8), Y(4.9));
      ctx.beginPath(); ctx.arc(X(bx + dr * 5.8), Y(7.5), X(1.8), 0, 7); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(X(bx), Y(.9)); ctx.lineTo(X(bx + dr * 2.99), Y(.9));
      if (sd) ctx.arc(X(hx), Y(7.5), X(6.75), Math.PI + a0, Math.PI - a0, true); else ctx.arc(X(hx), Y(7.5), X(6.75), -a0, a0, false);
      ctx.lineTo(X(bx), Y(14.1)); ctx.stroke();
      ctx.save(); ctx.strokeStyle = "#14202e"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(X(bx + dr * 1.2), Y(6.6)); ctx.lineTo(X(bx + dr * 1.2), Y(8.4)); ctx.stroke();
      ctx.strokeStyle = "#f26b1d"; ctx.beginPath(); ctx.arc(X(hx), Y(7.5), X(.3), 0, 7); ctx.stroke(); ctx.restore();
    });
    var f = F[i], k, col = function (k) { return k < 5 ? "8,103,209" : "240,110,30"; };
    for (k = 0; k < 10; k++) for (var q = 1; q <= 14; q++) {     // 1人ずつの足あと
      var a = F[Math.max(0, i - q * 4)].p[k], b = F[Math.max(0, i - (q - 1) * 4)].p[k];
      ctx.strokeStyle = "rgba(" + col(k) + "," + (.34 * (1 - q / 15)) + ")"; ctx.lineWidth = X(.62) * (1 - q / 20); ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(X(a[0]), Y(a[1])); ctx.lineTo(X(b[0]), Y(b[1])); ctx.stroke();
    }
    for (k = 0; k < 10; k++) {
      var p = f.p[k];
      if (f.c === k) { ctx.beginPath(); ctx.arc(X(p[0]), Y(p[1]), X(.86), 0, 7); ctx.fillStyle = "rgba(255,216,74,.85)"; ctx.fill(); }
      ctx.beginPath(); ctx.arc(X(p[0]), Y(p[1]), X(.54), 0, 7); ctx.fillStyle = "rgb(" + col(k) + ")"; ctx.fill();
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.4; ctx.stroke();
    }
    var z = f.b;
    ctx.beginPath(); ctx.ellipse(X(z[0]), Y(z[1]) + 2, X(.26), X(.15), 0, 0, 7); ctx.fillStyle = "rgba(0,0,0,.25)"; ctx.fill();
    ctx.beginPath(); ctx.arc(X(z[0]), Y(z[1] - z[2] * 1.5), X(.3 + z[2] * .16), 0, 7); ctx.fillStyle = "#8a3d0c"; ctx.fill(); ctx.strokeStyle = "#fff"; ctx.lineWidth = 1; ctx.stroke();
    (pops || []).forEach(function (o) {
      if (o.u < 0 || o.u > 1) return;
      ctx.globalAlpha = Math.min(1, (1 - o.u) * 3); ctx.font = "700 26px NSJ"; ctx.textAlign = "center"; ctx.lineWidth = 5; ctx.strokeStyle = "#fff"; ctx.fillStyle = "rgb(" + col(o.home ? 0 : 9) + ")";
      var px = X(o.right ? CW - 4 : 4), py = Y(3.2) - o.u * 12; ctx.strokeText(o.t, px, py); ctx.fillText(o.t, px, py); ctx.globalAlpha = 1;
    });
  }
  function chart(cv, W, H, dpr, ev, t, names, TT) {       // 早送りのあいだの、点差の移り変わり
    var ctx = cv.getContext("2d"), mx = ev.reduce(function (a, e) { return Math.max(a, Math.abs(e.home - e.away)); }, 12) * 1.15, M = H / 2, X = function (s) { return s / TT * W; }, Y = function (m) { return M - m / mx * (M - 14); };
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, W, H);
    ctx.font = "700 12px NSJ"; ctx.textAlign = "center"; ctx.strokeStyle = "#e3ebf3"; ctx.lineWidth = 1;
    [1, 2, 3, 4].forEach(function (q) { ctx.fillStyle = "#8696a8"; ctx.fillText("第" + q + "Q", X(600 * q - 300), H - 8); if (q < 4 || TT > 2400) { ctx.beginPath(); ctx.moveTo(X(600 * q), 0); ctx.lineTo(X(600 * q), H); ctx.stroke(); } });
    var pts = [[0, 0]], m = 0; ev.forEach(function (e) { if (e.t <= t) { pts.push([e.t, m]); m = e.home - e.away; pts.push([e.t, m]); } }); pts.push([t, m]);
    [[1, "8,103,209"], [-1, "240,110,30"]].forEach(function (z) {
      ctx.beginPath(); ctx.moveTo(0, M); pts.forEach(function (p) { ctx.lineTo(X(p[0]), Y(z[0] > 0 ? Math.max(0, p[1]) : Math.min(0, p[1]))); }); ctx.lineTo(X(t), M); ctx.fillStyle = "rgba(" + z[1] + ",.3)"; ctx.fill();
    });
    ctx.strokeStyle = "#8696a8"; ctx.beginPath(); ctx.moveTo(0, M); ctx.lineTo(W, M); ctx.stroke();
    ctx.beginPath(); pts.forEach(function (p, i) { ctx[i ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])); }); ctx.strokeStyle = "#14202e"; ctx.lineWidth = 2; ctx.stroke();
    ctx.beginPath(); ctx.arc(X(t), Y(m), 5, 0, 7); ctx.fillStyle = "#f26b1d"; ctx.fill();
    ctx.textAlign = "left"; ctx.font = "700 13px NSJ"; ctx.fillStyle = "#0867d1"; ctx.fillText(names[0] + "のリード", 8, 20); ctx.fillStyle = "#d9530a"; ctx.fillText(names[1] + "のリード", 8, H - 26);
  }
  root.Court4 = { build: build, draw: draw, chart: chart, DUR: DUR, DT: DT };
})(window);
