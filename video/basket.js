(function () {
  var D = window.DAY, $ = function (s) { return document.querySelector(s); }, $$ = function (s) { return [].slice.call(document.querySelectorAll(s)); };
  var cl = function (x) { return Math.max(0, Math.min(1, x)); }, eo = function (x) { x = cl(x); return 1 - Math.pow(1-x,3); }, back = function (x) { x = cl(x); var c = 1.70158; return 1 + (c+1)*Math.pow(x-1,3) + c*Math.pow(x-1,2); };
  var em = function (s) { return "<em>" + s + "</em>"; }, nm = { home:D.home, away:D.away };
  // ---- 抽選：種は試合の番号と日付で決まり、引き直さない ----
  var G = GameSim.draw({ mu:D.mu, sigma:D.sigma, total:D.total, bands:D.bands }, D.seed), EV = G.events, TT = G.ot ? 2700 : 2400, L3 = EV.slice(-3), pre = EV[EV.length-4], C5 = Court4, D4 = C5.DUR;
  var T = window.T = { s1:0 }, need = function (k, d) { return Math.max(d, ((D.dur || {})[k] || 0) + .25); };
  T.s2 = .5 + need("a",2.9) + .1; T.c = T.s2 + .2 + need("b",3.4) + .1; T.s3 = T.c + need("c",4.0) + .1; T.e = T.s3 + .2 + need("d",3.7) + .1; T.s4 = T.e + need("e",3.2) + .1; T.g = T.s4 + .2 + need("f",3.3) + .1; T.s5 = T.g + need("g",3.3) + .1; T.sim = T.s5 + .2 + Math.max(.7, need("h",2.8) - 2.1);
  T.slow = T.sim + 2.3; T.ft = T.slow + 3*D4 + Math.max(1.2, need("q2",1)); T.s6 = T.ft + need("z",3.2) + .1; T.end = T.s6 + Math.max(5.4, need("y",0) + 1);
  var two = 0, opp = function (s) { return s === "home" ? "away" : "home"; }, R5 = function (s) { return s === "away"; }, play = function (e) { return e.pts === 3 || (!e.pts && D.seed % 2) ? "kick" : (two++ + D.seed) % 2 ? "pick" : "cut"; };
  var list = [{ team:opp(L3[0].team), right:R5(opp(L3[0].team)), play:"kick", s:1, made:true }].concat(L3.map(function (e, i) { return { team:e.team, right:R5(e.team), play:play(e), s:(D.seed >> i) & 1 ? 1 : -1, made:e.pts > 0, afterMiss:!(i ? L3[i-1] : { pts:1 }).pts }; }));
  list.push({ team:opp(L3[2].team), right:R5(opp(L3[2].team)), play:"pick", s:1, afterMiss:!L3[2].pts, hold:true, dur:2.0 });
  var FR = C5.build(list), PRE = Math.round(D4/C5.DT);
  var order = ["s1","s2","s3","s4","s5","s6"], tags = { s1:D.when + "の試合", s2:"調子と勝つ確率", s3:"見どころ", s4:"点差の確率", s5:"試合シミュレーション", s6:"" };
  // ---- 字幕 ----
  var wdl = D.wdl, fav = wdl[0] >= wdl[1] ? "home" : "away", fp = Math.max(wdl[0],wdl[1]), gap = Math.abs(wdl[0]-wdl[1]), WX = { A:["ic-sun.png","晴れ"], B:["ic-sun-cloud.png","晴れときどきくもり"], C:["ic-cloud.png","くもり"] }[D.conf], am = Math.round(Math.abs(D.mu)), mw = D.mu >= 0 ? "home" : "away";
  var tel = [["a",.5,T.s2-.1,D.when + "の" + em(D.home + " 対 " + D.away) + "、<br>" + (gap >= 40 ? nm[fav] + "が上回る見込みだよ！" : gap >= 14 ? nm[fav] + "がやや上回る見込みだよ！" : "力の差は小さい見込みだよ！")],
    ["b",T.s2+.2,T.c-.1,D.capForm],["c",T.c,T.s3-.1,nm[fav] + "が勝つ確率は" + em(fp + "%") + "、<br>" + nm[opp(fav)] + "は" + (100-fp) + "%だよ"],
    ["d",T.s3+.2,T.e-.1,D.capH2h],["e",T.e,T.s4-.1,"点差の見込みは、<br>" + (am ? em(nm[mw] + "の" + am + "点リード") : em("ほぼ互角")) + "だよ！"],
    ["f",T.s4+.2,T.g-.1,"◎は" + em(D.rows0) + "で、<br>確率は" + D.top + "%だよ"],["g",T.g,T.s5-.1,"点差の読みやすさは<br>" + em("「" + WX[1] + "」") + { A:"、いい天気じゃん！", B:"だよ！", C:"。オレは苦手…" }[D.conf]],
    ["h",T.s5+.2,T.slow-.1,"予報の確率どおりに、<br>オレが" + em("1試合") + "を抽選してみるよ！"]];
  var dif = function (e) { return e.home - e.away; };
  L3.forEach(function (e, i) { var d = dif(e), q = dif(i ? L3[i-1] : pre), A = Math.abs(d), st = !e.pts ? (d ? "差は" + em(A + "点") + "のままだよ" : "まだ" + em("同点") + "だよ！") : !d ? em("同点") + "に追いついたよ！" : q*d < 0 ? em("逆転") + "して" + A + "点差だよ！" : !q ? em(A + "点") + "のリードだよ！" : "差は" + em(A + "点") + "になったよ";
    if (!i) tel.push(["p0",T.slow,T.slow+D4-.1,"最後の3回の攻撃だよ。<br>いまは" + (q ? nm[q > 0 ? "home" : "away"] + "が" + em(Math.abs(q) + "点") + "リード" : em("同点"))]);
    tel.push(["q"+i, T.slow+(i+1)*D4+.05, i < 2 ? T.slow+(i+2)*D4-.1 : T.ft-.05, (e.pts ? nm[e.team] + (/^ft/.test(e.kind) ? "がフリースローで" : "が") + e.pts + "点！" : nm[e.team] + "のシュートは外れて、") + "<br>" + st]); });
  var s = [G.final.home,G.final.away], mk = Object.keys(D.marks).filter(function (m) { return D.marks[m] === G.band; })[0];
  tel.push(["z",T.ft, T.s6-.1, "この回は" + (G.ot ? "延長で" : "") + em(s.join("-")) + "、" + nm[s[0] > s[1] ? "home" : "away"] + "の勝ち。<br>" + (mk ? mk + "の予報と同じ点差だったよ！" : "◎〇▲とは違う点差だったよ")]);
  window.telops = tel;
  // ---- 中身 ----
  document.documentElement.className = "sky-" + D.conf;
  $$("[data-t]").forEach(function (e) { e.textContent = nm[e.dataset.t]; });
  $("#s1a").textContent = D.when + "の"; $("#s1d").textContent = D.dateL; $("#s1l").textContent = [D.league,D.section].filter(Boolean).join(" "); $("#s1s").textContent = D.tipoff + " ティップオフ" + (D.venue ? "・" + D.venue : ""); $("#s1w").src = WX[0];
  $("#clk").innerHTML = D.dateS + "<b>" + D.tipoff + "</b>"; $("#s2l").textContent = "今季の成績と直近5試合";
  $("#forms").innerHTML = ["home","away"].map(function (k) { var f = D.form[k]; return '<div class="fr"><div class="n ' + (k === "home" ? "h" : "aw") + '"><span class="fit" data-w="84">' + nm[k] + '</span></div><div class="w">' + f.rec + "<small>" + f.sub + '</small></div><div class="l5">' + f.l5.map(function (c) { return '<i class="' + { "勝":"o","分":"d","負":"x" }[c] + '">' + c + "</i>"; }).join("") + "</div></div>"; }).join("");
  $("#kd").innerHTML = D.pts.map(function (p, i) { return "<li><b>" + (i+1) + "</b><span>" + p + "</span></li>"; }).join("");
  var mx = Math.max.apply(null, D.bands.map(function (x) { return x.p; })), cell = function (x) { var m = Object.keys(D.marks).filter(function (k) { return D.marks[k] === x.no; })[0] || ""; return '<span class="' + (x.side === "home" ? "L" : "R") + (m ? " on" : "") + '" data-p="' + x.p + '" data-m="' + m + '"><i class="br ' + x.side + '"></i><span class="pv">' + x.p + '%</span><b class="mk">' + m + "</b></span>"; };
  $("#rows").innerHTML = D.bands.slice(0,8).map(function (x, i) { return '<div class="m2">' + cell(x) + '<span class="c">' + (x.hi ? x.lo + "〜" + x.hi : x.lo + "〜") + "</span>" + cell(D.bands[i+8]) + "</div>"; }).join("");
  $("#mu2").textContent = am ? nm[mw] + " +" + am + "点 前後" : "ほぼ互角";
  $("#wxi").src = WX[0]; $("#wxv").textContent = WX[1]; $("#wxv").style.fontSize = WX[1].length > 4 ? "28px" : "44px"; $("#sum3").textContent = D.sum3 + "%";
  function fit(e, w) { e.style.zoom = 1; var r = w / e.scrollWidth; if (r < 1) e.style.zoom = r; }
  window.ready = function () { $$(".fit").forEach(function (e) { fit(e, +e.dataset.w); }); var v = $("#s1 .vs"), r = 404 / $$("#s1 .vs span").reduce(function (a,e) { return a + e.offsetWidth; }, 34); if (r < 1) v.style.zoom = r; $$("#s5 .n").forEach(function (e) { e.style.whiteSpace = "nowrap"; if (e.scrollWidth > 74) e.style.fontSize = 17*74/e.scrollWidth + "px"; });
    while ($("#s3 .kd").offsetHeight > 268) { var z = parseFloat(getComputedStyle($("#kd li")).fontSize) - .5; if (z < 13) { $("#kd").lastChild.remove(); $$("#kd li").forEach(function (l) { l.style.fontSize = "17px"; }); } else $$("#kd li").forEach(function (l) { l.style.fontSize = z + "px"; }); } };
  var cv = $("#cv"), DPR = 2.4; cv.width = 410*DPR; cv.height = 220*DPR;
  window.ev = [{ t:T.sim, k:"start" },{ t:T.slow, k:"slow" }].concat(L3.map(function (e, i) { return { t:T.slow+(i+1)*D4, k:e.pts ? "score" : "rim", team:e.team }; }), [{ t:T.ft-.3, k:"buzzer" }]); window.drib = []; for (var z = PRE, n0 = 0; z < FR.length; z += 34) if (FR[z].c >= 0 && z-PRE < 3*D4/C5.DT) drib.push(T.slow+(z-PRE)*C5.DT);
  window.info = { score:s, ot:G.ot, tail:L3.map(function (e) { return [e.team,e.kind,e.home+"-"+e.away]; }) };
  function pop(el, t, at, d) { var k = (t-at)/(d||.45); el.style.opacity = cl(k*2.5); el.style.transform = "translateY(" + (1-eo(k))*22 + "px) scale(" + (.94+.06*back(k)) + ")"; }
  var lt = -1;
  window.render = function (t) {
    var cur = "s1"; order.forEach(function (id, i) { var a = T[id], b = i < 5 ? T[order[i+1]] : T.end; if (t >= a) cur = id; $("#"+id).style.opacity = t < a-.001 || (t >= b && i < 5) ? 0 : Math.min(i ? cl((t-a)/.25) : 1, i < 5 ? cl((b-t)/.2) : 1); });
    $("#iso").style.transform = "translate(" + -t*3 + "px," + -t*2 + "px)";
    var tg = $("#tag"); tg.textContent = tags[cur]; tg.style.opacity = tags[cur] ? 1 : 0; tg.style.transform = "translateX(" + -(1-eo((t-T[cur])/.35))*260 + "px)";
    var ti = -1; tel.forEach(function (x, i) { if (t >= x[1] && t < x[2]) ti = i; }); var tx = $("#tx");
    if (ti >= 0) { if (ti !== lt) { tx.innerHTML = tel[ti][3]; fit(tx, 312); lt = ti; } var k = (t-tel[ti][1])/.22; tx.style.opacity = Math.min(cl(k), cl((tel[ti][2]-t)/.12)); tx.style.transform = "translateY(" + (1-eo(k))*8 + "px)"; } else tx.style.opacity = 0;
    var ik = eo((t-.3)/.4), ok = cur === "s6" ? cl((t-T.s6)/.2) : 0, talk = ti >= 0 && t-tel[ti][1] < Math.max(1.6, ((D.dur || {})[tel[ti][0]] || 0)), cas = $("#caster");
    $("#telop").style.opacity = cas.style.opacity = ik*(1-ok); $("#telop").style.transform = "translateY(" + (1-ik)*30 + "px)"; cas.style.transform = "translateY(" + ((1-ik)*40 + (talk ? -5*Math.abs(Math.sin(t*9)) : 0)) + "px)";
    var u = t; pop($("#s1 .a"),u,-.5); pop($("#s1 .b"),u,-.4); pop($("#s1 .pn"),u,-.3); pop($("#s1 .tw"),u,-.15); pop($("#s1w"),u,-.3,.6);
    u = t-T.s2; pop($("#s2 .fm"),u,.15); $$("#s2 .fr").forEach(function (r,ri) { r.style.opacity = cl((u-.45-ri*.9)/.25); [].forEach.call(r.querySelectorAll(".l5 i"), function (c,i) { var k = (u-.75-ri*.9-i*.1)/.25; c.style.opacity = cl(k*2); c.style.transform = "scale(" + (cl(k) ? .5+.5*back(k) : 0) + ")"; }); });
    pop($("#s2 .pb"),t,T.c-.3); var k2 = eo((t-T.c)/1.1); [[0,1],[1,3]].forEach(function (q) { var p = wdl[q[0]]; $("#p"+(q[0]*2)).textContent = Math.round(p*k2); $(".bar3 .b"+q[1]).style.width = p*k2 + "%"; });
    u = t-T.s3; pop($("#s3 .kd"),u,.15); $$("#kd li").forEach(function (l,i) { var k = (u-.5-i*1.0)/.35; l.style.opacity = cl(k); l.style.transform = "translateX(" + (1-eo(k))*24 + "px)"; }); pop($("#s3 .mu2"),t,T.e-.1);
    u = t-T.s4; pop($("#s4 .tb"),u,.15); $$("#s4 .m2").forEach(function (r,i) { [].forEach.call(r.querySelectorAll(".L,.R"), function (c) { var k = eo((u-.4-i*.09)/.6), m = c.dataset.m, km = (u-1.6-"◎〇▲".indexOf(m)*.4)/.3; c.querySelector(".br").style.width = c.dataset.p/mx*92*k + "px"; c.querySelector(".pv").style.opacity = cl((u-.6-i*.09)/.2); if (m) { c.querySelector(".mk").style.opacity = cl(km*2); c.style.background = km > 0 ? "" : "none"; } }); }); pop($("#s4 .wx"),t,T.g-.1);
    // シミュレーション
    u = t-T.s5; pop($("#s5 .simbox"),u,.15); var t0 = pre.t, gt, su = t-T.sim, sl = t-T.slow, ff = false;
    if (su <= 0) gt = 0; else if (sl < 0) { gt = su/2.3*t0; ff = true; } else if (sl < 3*D4) { var n = Math.floor(sl/D4), a = EV[EV.length-4+n].t, b = EV[EV.length-3+n].t; gt = a+(b-a)*(sl/D4-n); } else gt = Math.min(TT, L3[2].t+(TT-L3[2].t)*(sl-3*D4)/Math.max(.5,T.ft-T.slow-3*D4-.3));
    var sc = { home:0, away:0 }; EV.forEach(function (e) { if (e.t <= gt+1e-6) sc = e; }); $("#sh").textContent = sc.home; $("#sa").textContent = sc.away;
    var q5 = gt >= 2400 && G.ot ? 5 : Math.min(4, Math.floor(gt/600)+1), left = Math.ceil((q5 === 5 ? 2700 : q5*600)-gt-1e-6), fin = t >= T.ft-.3; $("#sq").textContent = fin ? "" : q5 === 5 ? "延長" : "第" + q5 + "Q"; $("#sc").textContent = fin ? "試合終了" : Math.floor(left/60) + ":" + ("0" + left%60).slice(-2);
    var hot = null; L3.forEach(function (e,i) { var z = sl-(i+1)*D4; if (e.pts && z >= 0 && z < .5) { $(e.team === "home" ? "#sh" : "#sa").style.transform = "scale(" + (1.3-.3*eo(z/.5)) + ")"; hot = e.team; } }); if (hot !== "home") $("#sh").style.transform = ""; if (hot !== "away") $("#sa").style.transform = "";
    if (sl < 0) C5.chart(cv,410,220,DPR,EV,gt,[D.home,D.away],TT); else C5.draw(cv,410,220,DPR,FR,Math.min(FR.length-1,PRE+Math.round(sl/C5.DT)),L3.map(function (e,i) { return { u:e.pts ? (sl-(i+1)*D4)/1.1 : -1, t:"+"+e.pts, home:e.team === "home", right:R5(e.team) }; }));
    $("#rdi").style.width = $("#rdu").style.left = gt/TT*100 + "%"; $("#ff").textContent = ff ? "▶▶ 早送り" : "約" + Math.max(1,Math.round((L3[2].t-t0)/(3*D4))) + "倍速"; $("#ff").style.opacity = su <= 0 || fin ? 0 : 1;
    var pose = hot ? "surprise" : cur === "s4" ? "point" : fin ? "happy" : "guide"; if (cas.dataset.p !== pose) { cas.src = "twin-basket-" + pose + ".png"; cas.dataset.p = pose; }
    u = t-T.s6; pop($("#s6 .a"),u,.1); pop($("#s6 .kk"),u,.4); pop($("#s6 .search"),u,.5); pop($("#s6 .pf"),u,2.0); pop($("#s6 .url"),u,2.3); pop($("#s6 img"),u,2.5); var word = "スコア予報 Bリーグ"; $("#typed").textContent = word.slice(0, Math.floor(cl((u-.8)/1)*word.length)); $("#caret").style.opacity = Math.floor(u*2.5)%2 ? 0 : 1; $("#s6 .fine").style.opacity = cl((u-1.2)/.3);
  };
})();
