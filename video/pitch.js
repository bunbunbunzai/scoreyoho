// 22人が1人ずつ動くサッカーの攻撃。得点・シュートの中身は soccersim.js の抽選のまま、動きだけをここで演出する。
(function () {
  var F = [[5,34],[22,9],[19,25],[19,43],[22,59],[42,8],[39,26],[39,42],[42,60],[60,25],[60,43]];
  var DT = 1/30, LEN = 12, cl = function (v,a,b) { return Math.max(a, Math.min(b, v)); };
  // [選手, 受ける時刻, x, y, はなす時刻, x, y]（右へ攻める向き。最後の選手がシュート）
  var PLAY = {
    cross:   [[6,0,46,28,1.6,52,27],[5,3.2,68,9,6.6,91,7],[9,7.7,96,31,7.8,96.3,31]],
    through: [[7,0,44,42,1.8,50,40],[6,3.0,57,27,4.4,63,28],[10,6.0,81,39,7.9,93,37]],
    cutback: [[6,0,48,30,1.4,53,28],[5,2.8,67,8,4.2,74,11],[9,5.3,83,12,7.0,96,15],[10,7.8,94,33,7.95,94.3,33]],
    long:    [[7,0,50,40,1.4,56,42],[8,2.8,69,56,4.2,73,54],[6,5.4,73,36,7.2,81,35]],
    passes:  [[6,0,55,28,1.2,59,29],[9,2.3,72,27,3.2,73,29],[7,4.2,76,40,5.2,80,39],[10,6.1,88,30,6.6,89,31],[9,7.5,95,37,7.7,95.5,37]],
    counter: [[6,0,30,32,1.2,35,31],[9,3.0,58,20,6.2,78,23],[10,7.3,90,37,7.9,93,37]],
    corner:  [[5,0,104.4,.6,5.2,104.4,.6],[10,6.9,97.5,36,7.0,97.5,36]],
    fk:      [[6,0,79,28,6.6,80.5,28.6]]
  };
  function rng(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; var t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function herm(K, t) {
    var i = 0; while (i < K.length - 2 && t > K[i+1].t) i++;
    var a = K[i], b = K[i+1], h = b.t - a.t, s = cl((t - a.t) / h, 0, 1), s2 = s*s, s3 = s2*s, o = {};
    ["x","y"].forEach(function (c) { o[c] = (2*s3-3*s2+1)*a[c] + (s3-2*s2+s)*h*a["v"+c] + (-2*s3+3*s2)*b[c] + (s3-s2)*h*b["v"+c]; });
    return o;
  }
  /** 1つの攻撃。返り値は画面の向きの {p:[ホーム11人, アウェイ11人], b, h:持っている選手} の並び（1/30秒ごと、12秒ぶん）。 */
  function build(H) {
    var r = rng(H.seed), m = H.play === "fk" || H.play === "through" || H.play === "long" || H.play === "passes" ? r() < .5 : !!H.left;
    var N = PLAY[H.play].map(function (n) { return { i:n[0], a:n[1], x:n[2], y:n[3], b:n[4], x2:n[5], y2:n[6] }; }), last = N[N.length-1];
    var W = []; for (var i = 0; i < 22; i++) W.push([r()*6.3, .35 + r()*.5, r()*6.3, .3 + r()*.5]);
    var A = [], D = [], i0;
    // シュートの行き先
    var far = last.y2 > 34 ? 31.4 : 36.6, goal = { goal:[106.6,far], saved:[103.2,34+(far-34)*.7], wide:[108.5,far<34?27.5:40.5], post:[105,far<34?30.4:37.6], block:[last.x2+(100-last.x2)*.45,last.y2+(34-last.y2)*.45] }[H.type];
    var ts = last.b, dist = Math.hypot(goal[0]-last.x2, goal[1]-last.y2), te = ts + Math.max(.45, dist/22);
    // からむ選手の道
    var keys = {};
    N.forEach(function (n) { (keys[n.i] = keys[n.i] || []).push({ t:n.a, x:n.x, y:n.y }, { t:n.b, x:n.x2, y:n.y2 }); });
    F.forEach(function (f, i) { var b0 = N[0]; A.push({ x: cl(f[0] + (b0.x-52.5)*.72 + 6, i ? 14 : 4, 95), y: f[1] + (b0.y-34)*.2, vx:0, vy:0 }); });
    Object.keys(keys).forEach(function (i) { var K = keys[i], s = A[i];
      if (K[0].t > 0) { var d = Math.hypot(K[0].x-s.x, K[0].y-s.y), mx = 6.2*K[0].t; if (d > mx) { s.x = K[0].x - (K[0].x-s.x)*mx/d; s.y = K[0].y - (K[0].y-s.y)*mx/d; } K.unshift({ t:0, x:s.x, y:s.y }); } else { s.x = K[0].x; s.y = K[0].y; }
      K = keys[i] = K.filter(function (k, j) { return !j || k.t > K[j-1].t; });
      K.forEach(function (k, j) { var p = K[Math.max(0,j-1)], q = K[Math.min(K.length-1,j+1)], h = (q.t-p.t) || 1; k.vx = (q.x-p.x)/h; k.vy = (q.y-p.y)/h; if (!j) { k.vx *= .6; k.vy *= .6; } }); });
    F.forEach(function (f) { D.push({ x: cl(105-f[0]+(N[0].x-52.5)*.5, 30, 101), y: 68-f[1], vx:0, vy:0 }); });
    function ballAt(t) {
      for (var j = 0; j < N.length; j++) { var n = N[j];
        if (t <= n.b) { if (t >= n.a || !j) { var q = A[n.i]; return { x:q.x + (H.play === "corner" && !j ? 0 : .9), y:q.y, h:n.i, z:0 }; }
          var p = N[j-1], k = (t-p.b)/(n.a-p.b); return { x:p.x2+.9+(n.x-p.x2)*k, y:p.y2+(n.y-p.y2)*k, h:-1, z:Math.hypot(n.x-p.x2,n.y-p.y2) > 20 ? Math.sin(Math.PI*k) : 0 }; } }
      var k2 = cl((t-ts)/(te-ts),0,1), b = { x:last.x2+.9+(goal[0]-last.x2-.9)*k2, y:last.y2+(goal[1]-last.y2)*k2, h:-1, z:0, shot:1 }, u = t-te;
      if (u > 0 && H.type === "post") { var e = 1-Math.exp(-u*1.5); b.x = 105-11*e; b.y = goal[1]+(goal[1]<34?-9:9)*e; }
      if (u > 0 && H.type === "block") { var e2 = 1-Math.exp(-u*1.3); b.x = goal[0]-9*e2; b.y = goal[1]+(goal[1]<34?-12:12)*e2; }
      if (u > 0 && H.type === "wide") b.x += Math.min(1.2, u*2);
      return b;
    }
    function steer(p, tx, ty, v, dt) { var dx = tx-p.x, dy = ty-p.y, d = Math.hypot(dx,dy) || 1, s = Math.min(v, d*1.6), ax = dx/d*s-p.vx, ay = dy/d*s-p.vy, a = Math.hypot(ax,ay) || 1, lim = 9*dt; p.vx += ax/a*Math.min(a,lim); p.vy += ay/a*Math.min(a,lim); p.x += p.vx*dt; p.y += p.vy*dt; }
    function step(t, dt, b) {
      var w = function (i) { var k = W[i]; return [1.8*Math.sin(k[0]+k[1]*(t+9)), 2.0*Math.sin(k[2]+k[3]*(t+9))]; }, done = t > te, set = H.play === "corner" || H.play === "fk";
      var box = [0,0,[89,24],[90,42],0,[86,50],[84,20],[85,38],[88,30],[95,29],[97,37]];
      var sc = A[last.i], near = A.map(function (p,i) { return [Math.hypot(p.x-sc.x,p.y-sc.y),i]; }).sort(function (a,c) { return a[0]-c[0]; }).slice(1,6).map(function (x) { return x[1]; });
      A.forEach(function (p,i) { var q = w(i), K = keys[i];
        if (K && t <= K[K.length-1].t) { var n = herm(K, Math.max(0,t)); if (t > 0) { p.vx = (n.x-p.x)/dt; p.vy = (n.y-p.y)/dt; } p.x = n.x; p.y = n.y; return; }
        if (done && H.type === "goal") { var cy = last.y2 < 34 ? 7 : 61; if (i === last.i) return steer(p, 99, cy, 6.5, dt);
          var o = near.indexOf(i); if (o >= 0) return steer(p, sc.x-2.2-o*.7, sc.y+(o-2)*1.9, 6.3, dt); return steer(p, F[i][0]+20+q[0], F[i][1]+q[1], i ? 2.2 : 1, dt); }
        if (i === 0) return steer(p, 10+b.x*.12, 34+(b.y-34)*.08, 3, dt);
        if (done) return steer(p, F[i][0]+22+q[0], F[i][1]+q[1], 3.6, dt);
        if (set && box[i]) return steer(p, box[i][0]+q[0], box[i][1]+q[1], 5, dt);
        var x = i < 5 ? cl(b.x-26+(i===1||i===4?9:0), 18, 64) : i < 9 ? cl(b.x-7, 34, 84) : cl(b.x+11, 50, 97);
        steer(p, x+q[0]*1.4, F[i][1]+(b.y-34)*.16+(i > 4 ? (34-F[i][1])*cl((b.x-70)/60,0,.35) : 0)+q[1]*1.4, 6.4, dt); });
      var press = -1, best = 1e9; if (!b.shot && H.play !== "corner" && H.play !== "fk") D.forEach(function (p,i) { var d = Math.hypot(p.x-b.x-1.5,p.y-b.y); if (i && d < best) { best = d; press = i; } });
      D.forEach(function (p,i) { var q = w(11+i), fy = 68-F[i][1];
        if (i === 0) { var out = cl((105-b.x)*.07, .8, 4), gy = 34+(b.y-34)*.17, sp = 3.5;
          if (b.shot) { gy = H.type === "saved" ? goal[1] : H.type === "goal" ? 34+(goal[1]-34)*.55 : 34+(goal[1]-34)*.5; sp = 7; out = 1.8; }
          return steer(p, 105-out, gy, sp, dt); }
        if (done && !(H.type === "block" && t < te+1)) return steer(p, 105-F[i][0]-(H.type === "goal" ? 12 : 20)+q[0], fy+q[1], H.type === "goal" ? 1.8 : 3.4, dt);
        if (H.type === "block" && b.shot && i === 2) return steer(p, goal[0], goal[1], 8, dt);
        if (H.play === "fk" && i >= 5 && i <= 8 && !b.shot) { var l = Math.hypot(105-last.x2,34-last.y2); return steer(p, last.x2+(105-last.x2)/l*9.3+(i-6.5)*.35, last.y2+(34-last.y2)/l*9.3+(i-6.5)*1.15, 6, dt); }
        if (i === press) return steer(p, b.x+2, b.y+(34-b.y)*.05, 6.4, dt);
        var x, y = fy+(b.y-34)*.28; 
        if (i < 5) { x = cl(b.x+15, 68, 97); y += (34-y)*cl((b.x-60)/70,0,.5); }
        else if (i < 9) x = cl(b.x+6, 48, 91); else x = cl(b.x-11, 36, 72);
        if (i < 9) { var bi = -1, bd = 15; A.forEach(function (a,j) { if (!j) return; var d = Math.hypot(a.x-x,a.y-y); if (d < bd) { bd = d; bi = j; } }); if (bi >= 0) { x = x*.45+(A[bi].x+2)*.55; y = y*.45+(A[bi].y+(34-A[bi].y)*.08)*.55; } }
        steer(p, x+q[0]*.6, y+q[1]*.6, 6.4, dt); });
      var all = A.concat(D);   // 重なりをほどく（からむ選手は動かさない）
      for (var a = 0; a < 22; a++) for (var c = a+1; c < 22; c++) { var P = all[a], Q = all[c], dx = Q.x-P.x, dy = Q.y-P.y, d = Math.hypot(dx,dy) || .01; if (d < 2.3) { var f = (2.3-d)*.25, kp = a < 11 && keys[a] && t <= keys[a][keys[a].length-1].t, kq = c < 11 && keys[c] && t <= keys[c][keys[c].length-1].t; if (!kp) { P.x -= dx/d*f; P.y -= dy/d*f; } if (!kq) { Q.x += dx/d*f; Q.y += dy/d*f; } } }
    }
    for (i0 = -240; i0 < 0; i0++) { var b0 = { x:N[0].x+.9, y:N[0].y, h:N[0].i, z:0 }, sv = Object.keys(keys).map(function (i) { return [i, A[i].x, A[i].y]; }); step(i0*DT, DT, b0); sv.forEach(function (s) { A[s[0]].x = s[1]; A[s[0]].y = s[2]; A[s[0]].vx = A[s[0]].vy = 0; }); }
    function out(p) { var x = p.x, y = m ? 68-p.y : p.y; return H.right ? { x:x, y:y } : { x:105-x, y:68-y }; }
    var R = [], n = Math.round(LEN/DT);
    for (var f = 0; f <= n; f++) { var t = f*DT, b = ballAt(t); step(t, DT, b); b = ballAt(t);
      var at = A.map(out), df = D.map(out), o = out(b); R.push({ p: H.side === "home" ? at.concat(df) : df.concat(at), b:{ x:o.x, y:o.y, z:b.z }, h: b.h < 0 ? -1 : b.h + (H.side === "home" ? 0 : 11) }); }
    return { fr:R, te:te, ts:ts, kicks:N.map(function (x) { return x.b; }) };
  }
  function kickoff(right) { return { p: F.map(function (f) { return { x: cl(f[0]*.82,4,50), y:f[1] }; }).concat(F.map(function (f) { return { x:105-cl(f[0]*.82,4,50), y:f[1] }; })).map(function (q) { return right ? q : { x:105-q.x, y:68-q.y }; }), b:{ x:52.5, y:34, z:0 }, h:-1 }; }
  function mix(a, b, k) { k = k*k*(3-2*k); var l = function (p,q) { return { x:p.x+(q.x-p.x)*k, y:p.y+(q.y-p.y)*k, z:0 }; }; return { p:a.p.map(function (p,i) { return l(p,b.p[i]); }), b:l(a.b,b.b), h:-1 }; }
  function draw(cv, W, H, dpr, s, trail, flash, veil) {
    var c = cv.getContext("2d"), k = W/112, X = function (x) { return (x+3.5)*k; }, oy = (H-68*k)/2, Y = function (y) { return y*k+oy; };
    c.setTransform(dpr,0,0,dpr,0,0); c.fillStyle = "#2a8347"; c.fillRect(0,0,W,H); c.fillStyle = "#2f8f4e"; for (var i = 0; i < 10; i += 2) c.fillRect(X(i*10.5),Y(0),10.5*k,68*k);
    c.strokeStyle = "rgba(255,255,255,.8)"; c.lineWidth = 1.2; c.strokeRect(X(0),Y(0),105*k,68*k); c.beginPath(); c.moveTo(X(52.5),Y(0)); c.lineTo(X(52.5),Y(68)); c.stroke(); c.beginPath(); c.arc(X(52.5),Y(34),9.15*k,0,7); c.stroke();
    [0,1].forEach(function (g) { var x = function (d) { return g ? X(105)-d*k : X(0); }; c.strokeRect(x(16.5),Y(13.84),16.5*k,40.32*k); c.strokeRect(x(5.5),Y(24.84),5.5*k,18.32*k); c.fillStyle = "rgba(255,255,255,.35)"; c.fillRect(g ? X(105) : X(-2.4),Y(30.34),2.4*k,7.32*k); c.strokeRect(g ? X(105) : X(-2.4),Y(30.34),2.4*k,7.32*k); });
    if (trail && trail.length > 1) for (i = 1; i < trail.length; i++) { c.strokeStyle = "rgba(255,255,255," + (.55*i/trail.length) + ")"; c.lineWidth = 2.2; c.beginPath(); c.moveTo(X(trail[i-1].x),Y(trail[i-1].y)); c.lineTo(X(trail[i].x),Y(trail[i].y)); c.stroke(); }
    s.p.forEach(function (p,i) { if (i === s.h) { c.beginPath(); c.arc(X(p.x),Y(p.y),8.6,0,7); c.fillStyle = "rgba(255,216,74,.55)"; c.fill(); } c.beginPath(); c.arc(X(p.x),Y(p.y),5.4,0,7); c.fillStyle = i < 11 ? "#0b5cad" : "#f26b1d"; c.fill(); c.lineWidth = 1.6; c.strokeStyle = i % 11 ? "#fff" : "#14202e"; c.stroke(); });
    var z = s.b.z || 0; if (z) { c.beginPath(); c.arc(X(s.b.x),Y(s.b.y)+2,3,0,7); c.fillStyle = "rgba(0,0,0,.3)"; c.fill(); }
    c.beginPath(); c.arc(X(s.b.x),Y(s.b.y)-z*10,3.5+z*1.3,0,7); c.fillStyle = "#fff"; c.fill(); c.lineWidth = 1; c.strokeStyle = "#14202e"; c.stroke();
    if (flash) { c.globalAlpha = flash.a; c.fillStyle = flash.home ? "#0b5cad" : "#d9530a"; c.fillRect(0,H-42,W,42); c.fillStyle = "#fff"; c.font = "700 26px NSJ"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(flash.t,W/2,H-20); c.globalAlpha = 1; }
    if (veil > 0) { c.globalAlpha = Math.min(1, veil*2.2); c.fillStyle = "#1d5f34"; c.fillRect(0,0,W,H); c.fillStyle = "#fff"; c.font = "700 26px NSJ"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("後半へ",W/2,H/2); c.globalAlpha = 1; }
  }
  window.Pitch11 = { build:build, kickoff:kickoff, mix:mix, draw:draw, DT:DT, LEN:LEN };
})();
