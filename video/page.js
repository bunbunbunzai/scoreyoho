(function () {
  var D = window.DAY, $ = function (s) { return document.querySelector(s); }, $$ = function (s) { return [].slice.call(document.querySelectorAll(s)); };
  var cl = function (x) { return Math.max(0, Math.min(1, x)); }, eo = function (x) { x = cl(x); return 1 - Math.pow(1-x,3); }, back = function (x) { x = cl(x); var c = 1.70158; return 1 + (c+1)*Math.pow(x-1,3) + c*Math.pow(x-1,2); };
  var em = function (s) { return "<em>" + s + "</em>"; }, nm = { home:D.home, away:D.away };
  // ---- 抽選：種は試合の番号と日付で決まり、引き直さない ----
  var G = SoccerSim.makeGame({ home:D.home, away:D.away, lh:D.lh, la:D.la }, D.seed), goals = G.events.filter(function (e) { return e.type === "goal"; });
  var pick = goals.slice(-3), need = 3 - pick.length;
  // 得点が3つに満たないときは、シュートの場面を試合の前半・中ごろ・終盤から足す（枠内やポストを優先）
  var ETCV = G.events.filter(function (e) { return ["saved","post","wide","block"].indexOf(e.type) >= 0; });
  while (need-- > 0) { var bst = null, bv = -1e9; ETCV.forEach(function (e) { var d = Math.min.apply(null, pick.map(function (q) { return Math.abs(q.t-e.t); }).concat([pick.length ? 1e9 : Math.abs(e.t-G.total*.15) < 900 ? 1500 : 0])); if (d < 180) return; var v = Math.min(d, 1800) + (e.type === "saved" || e.type === "post" ? 500 : 0); if (v > bv) { bv = v; bst = e; } }); if (bst) pick.push(bst); }
  pick.sort(function (a,b) { return a.t-b.t; });
  var HOW = [["クロスを頭","cross"],["こぼれ球","cutback"],["外から決","long"],["速攻","counter"],["左サイド","cutback"],["コーナー","corner"],["フリーキック","fk"],["細かいパス","passes"]], ETC = ["through","cross","long","passes","counter","cutback"];
  var HL = pick.map(function (e, i) {
    var w = HOW.filter(function (x) { return e.type === "goal" && e.text.indexOf(x[0]) >= 0; })[0], right = (e.side === "home") === (e.t < G.half);
    var play = w ? w[1] : ETC[(D.seed + i*7 + e.t) % ETC.length], left = e.text.indexOf("左") >= 0 || (e.text.indexOf("右") < 0 && (e.t & 1));   // 攻める向きから見た左は y の小さい側
    return Pitch11.build({ side:e.side, right:right, type:e.type, play:play, left:!left, seed:(D.seed ^ e.t*2654435761) >>> 0 });
  });
  var SP = 3, HD = Pitch11.LEN / SP, GAP = Math.max.apply(null, [.9].concat([0,1].map(function (i) { return (D.dur || {})["q"+i] ? D.dur["q"+i] + .75 - (Pitch11.LEN - HL[i].te)/SP : 0; }))), T = window.T = { s1:0 }, need = function (k, d) { return Math.max(d, ((D.dur || {})[k] || 0) + .25); };
  T.s2 = .5 + need("a",2.9) + .1; T.c = T.s2 + .2 + need("b",3.4) + .1; T.s3 = T.c + need("c",4.0) + .1; T.e = T.s3 + .2 + need("d",3.7) + .1; T.s4 = T.e + need("e",3.2) + .1; T.g = T.s4 + .2 + need("f",3.3) + .1; T.s5 = T.g + need("g",3.3) + .1; T.sim = T.s5 + .2 + Math.max(.7, need("h",1.6) - .6); var hs = [0,1,2].map(function (i) { return T.sim + 1.2 + i*(HD+GAP); }); T.ft = hs[2] + HD + Math.max(.8, (D.dur || {}).q2 ? D.dur.q2 + .3 - (Pitch11.LEN - HL[2].te)/SP : 0); T.s6 = T.ft + need("z",3.2) + .1; T.end = T.s6 + Math.max(5, need("y",0) + 1);
  var order = ["s1","s2","s3","s4","s5","s6"], tags = { s1:D.when + "の試合", s2:"調子と勝つ確率", s3:"見どころ", s4:"スコアの確率", s5:"試合シミュレーション", s6:"" };
  // ---- 字幕 ----
  var wdl = D.wdl, fav = wdl[0] >= wdl[2] ? "home" : "away", fp = Math.max(wdl[0],wdl[2]), gap = Math.abs(wdl[0]-wdl[2]), WX = { A:["ic-sun.png","晴れ"], B:["ic-sun-cloud.png","晴れときどきくもり"], C:["ic-cloud.png","くもり"] }[D.conf];
  var tel = [["a",.5,T.s2-.1,D.when + "の" + em(D.home + " 対 " + D.away) + "、<br>" + (gap >= 25 ? nm[fav] + "が上回る見込みです" : gap >= 10 ? nm[fav] + "がやや上回る見込みです" : "力の差は小さい見込みです")],
    ["b",T.s2+.2,T.c-.1,D.capForm],["c",T.c,T.s3-.1,nm[fav] + "が勝つ確率は" + em(fp + "%") + "。<br>引き分けは" + wdl[1] + "%です"],
    ["d",T.s3+.2,T.e-.1,D.capH2h],["e",T.e,T.s4-.1,"得点の見込みは" + D.home + em(D.lh.toFixed(1)) + "、<br>" + D.away + em(D.la.toFixed(1)) + "です"],
    ["f",T.s4+.2,T.g-.1,"いちばん起きやすいのは<br>" + em(D.rows0) + "で、" + D.top + "%です"],["g",T.g,T.s5-.1,"スコアの読みやすさは<br>" + em("「" + WX[1] + "」") + "です"],
    ["h",T.s5+.2,Math.max(hs[0]-.6,T.sim+.3),"念のため、予報の確率で<br>" + em("1試合") + "を抽選してみましょう"]];
  pick.forEach(function (e, i) {
    var c = SoccerSim.minuteLabel ? SoccerSim.minuteLabel(G, e.t) : Math.floor((e.t < G.half ? e.t : e.t-G.half+2700)/60)+1 + "分", half = e.t < G.half ? "前半" : "後半", at = hs[i] + HL[i].te/SP, x;
    if (e.type === "goal") { var w = e.text.match(/が(先制|勝ち越し|同点に追いつく|1点を返す|追加点)/)[1]; x = { "先制":"先制ゴール！","勝ち越し":"勝ち越しゴール！","同点に追いつく":"同点ゴール！","1点を返す":"1点を返すゴール！","追加点":"追加点！" }[w] + em(e.score.join("-")); }
    else x = { saved:"シュートは" + em("キーパーが止めました"), post:"シュートは" + em("枠に当たりました"), wide:"シュートは" + em("枠の外")+"です", block:"シュートは" + em("守備がブロック") }[e.type];
    tel.push(["p"+i,hs[i]-.5, at-.05, em(c) + "、<br>" + nm[e.side] + "の攻撃です"], ["q"+i, at, i < 2 ? hs[i+1]-.55 : T.ft-.1, c + "、" + nm[e.side] + "の<br>" + x, e.type === "goal" ? nm[e.side] + "の" + x : x]);
  });
  var s = G.score, mk = Object.keys(D.marks).filter(function (m) { return D.marks[m] === G.no; })[0];
  tel.push(["z",T.ft, T.s6-.1, "この回は" + em(s.join("-")) + "で" + (s[0] === s[1] ? "引き分け" : nm[s[0] > s[1] ? "home" : "away"] + "の勝ち") + "。<br>" + (mk ? mk + "の予報と同じ結果でした" : "◎〇▲とは違うスコアでした")]);
  window.telops = tel;
  // ---- 中身 ----
  document.documentElement.className = "sky-" + D.conf;
  $$("[data-t]").forEach(function (e) { e.textContent = nm[e.dataset.t]; });
  $("#s1a").textContent = D.when + "の"; $("#s1d").textContent = D.dateL; $("#s1l").textContent = [D.league,D.section].filter(Boolean).join(" "); $("#s1s").textContent = D.tipoff + " キックオフ" + (D.venue ? "・" + D.venue : ""); $("#s1w").src = WX[0];
  $("#clk").innerHTML = D.dateS + "<b>" + D.tipoff + "</b>"; $("#s2l").textContent = "今季の成績（リーグ戦）と直近5試合";
  $("#forms").innerHTML = ["home","away"].map(function (k) { var f = D.form[k]; return '<div class="fr"><div class="n ' + (k === "home" ? "h" : "aw") + '"><span class="fit" data-w="84">' + nm[k] + '</span></div><div class="w">' + f.rec + "<small>" + f.sub + '</small></div><div class="l5">' + f.l5.map(function (c) { return '<i class="' + { "勝":"o","分":"d","負":"x" }[c] + '">' + c + "</i>"; }).join("") + "</div></div>"; }).join("");
  $("#kd").innerHTML = D.pts.map(function (p, i) { return "<li><b>" + (i+1) + "</b><span>" + p + "</span></li>"; }).join("");
  $("#rows").innerHTML = D.rows.map(function (r) { return '<div class="r' + (r.m ? " on" : "") + '"><span class="mk">' + r.m + '</span><span class="lb"><span class="fit" data-w="146">' + r.l + '</span></span><span class="bx"><i class="br ' + r.s + '"></i></span><span class="pv">' + r.p + "%</span></div>"; }).join("");
  $("#wxi").src = WX[0]; $("#wxv").textContent = WX[1]; $("#wxv").style.fontSize = WX[1].length > 4 ? "28px" : "44px"; $("#sum3").textContent = D.sum3 + "%";
  $(".trk").insertAdjacentHTML("beforeend", goals.map(function (e) { return '<s class="' + (e.side === "home" ? "h" : "a") + '" data-g="' + e.t + '" style="left:' + e.t/G.total*100 + '%"></s>'; }).join(""));
  function fit(e, w) { e.style.zoom = 1; var r = w / e.scrollWidth; if (r < 1) e.style.zoom = r; }
  window.ready = function () { $$(".fit").forEach(function (e) { fit(e, +e.dataset.w); }); var v = $("#s1 .vs"), r = 404 / $$("#s1 .vs span").reduce(function (a,e) { return a + e.offsetWidth; }, 34); if (r < 1) v.style.zoom = r; $$("#s5 .n").forEach(function (e) { e.style.whiteSpace = "nowrap"; if (e.scrollWidth > 74) e.style.fontSize = 17*74/e.scrollWidth + "px"; });
    while ($("#s3 .kd").offsetHeight > 268) { var z = parseFloat(getComputedStyle($("#kd li")).fontSize) - .5; if (z < 13) { $("#kd").lastChild.remove(); $$("#kd li").forEach(function (l) { l.style.fontSize = "17px"; }); } else $$("#kd li").forEach(function (l) { l.style.fontSize = z + "px"; }); } };
  var cv = $("#cv"), DPR = 2.4; cv.width = 410*DPR; cv.height = 262*DPR;
  var K0 = Pitch11.kickoff(true), mini = function (i) { return pick[i].t - HL[i].te; }, maxE = HL[0].fr.length - 1;
  window.ev = [{ t:T.sim, k:"start" }].concat([].concat.apply([], HL.map(function (h, i) { return h.kicks.map(function (k) { return { t:hs[i]+k/SP, k:"kick" }; }).concat([{ t:hs[i]+h.te/SP, k:pick[i].type, team:pick[i].side }]); })), [{ t:T.ft, k:"end" }]);
  window.info = { score:s, picks:pick.map(function (e) { return [e.side,e.type,e.text]; }), maxv:(function () { var m = 0; HL.forEach(function (h) { for (var f = 1; f < h.fr.length; f++) h.fr[f].p.forEach(function (p,j) { m = Math.max(m, Math.hypot(p.x-h.fr[f-1].p[j].x,p.y-h.fr[f-1].p[j].y)/Pitch11.DT); }); }); return m; })() };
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
    pop($("#s2 .pb"),t,T.c-.3); var k2 = eo((t-T.c)/1.1); wdl.forEach(function (p,i) { $("#p"+i).textContent = Math.round(p*k2); $(".bar3 .b"+(i+1)).style.width = p*k2 + "%"; });
    u = t-T.s3; pop($("#s3 .kd"),u,.15); $$("#kd li").forEach(function (l,i) { var k = (u-.5-i*1.0)/.35; l.style.opacity = cl(k); l.style.transform = "translateX(" + (1-eo(k))*24 + "px)"; }); pop($("#s3 .xg"),t,T.e-.1); var k3 = eo((t-T.e-.1)/.8); $("#x0").textContent = (D.lh*k3).toFixed(1); $("#x1").textContent = (D.la*k3).toFixed(1);
    u = t-T.s4; pop($("#s4 .tb"),u,.15); $$("#s4 .r").forEach(function (r,i) { var k = eo((u-.5-i*.12)/.6); r.querySelector(".br").style.width = D.rows[i].p/D.rows[0].p*100*k + "%"; r.querySelector(".pv").style.opacity = cl((u-.7-i*.12)/.2); var m = D.rows[i].m, km = (u-1.6-"◎〇▲".indexOf(m)*.4)/.3; if (m) { r.querySelector(".mk").style.opacity = cl(km*2); r.style.background = km > 0 ? "" : "none"; } }); pop($("#s4 .wx"),t,T.g-.1);
    // シミュレーション
    u = t-T.s5; pop($("#s5 .simbox"),u,.15); var st, gt, tr = null, fl = null, veil = 0, ff = true, i, seg = -1, bump = [-9,-9];
    for (i = 0; i < 3; i++) if (t >= hs[i] && t < hs[i]+HD) seg = i;
    if (seg >= 0) { var g = (t-hs[seg])*SP, f = Math.min(maxE, Math.round(g/Pitch11.DT)), h = HL[seg]; st = h.fr[f]; gt = mini(seg)+g; ff = false; tr = h.fr.slice(Math.max(0,f-22),f+1).map(function (x) { return x.b; }); var z = (g-h.te)/SP; if (pick[seg].type === "goal" && z >= 0) fl = { t:"ゴール！", home:pick[seg].side === "home", a:Math.min(cl(z/.08), cl((1.0-z)/.2)) }; }
    else { var n = hs.filter(function (x) { return t >= x; }).length, a = n ? HL[n-1].fr[maxE] : K0, b = n < 3 ? HL[n].fr[0] : a, t0 = n ? hs[n-1]+HD : T.sim, t1 = n < 3 ? hs[n] : T.ft, k4 = cl((t-t0)/(t1-t0)), g0 = n ? mini(n-1)+Pitch11.LEN : 0, g1 = n < 3 ? mini(n) : G.total; gt = g0+(g1-g0)*k4; if (g0 < G.half && g1 >= G.half && n < 3) { st = k4 < .5 ? a : b; veil = 1-Math.abs(k4*2-1); } else st = n === 3 ? a : Pitch11.mix(a,b,k4); if (t < T.sim || t >= T.ft) ff = null; }
    gt = Math.max(0, Math.min(G.total, gt)); var sc = SoccerSim.statsAt(G, gt + 1e-4).score; $("#sh").textContent = sc[0]; $("#sa").textContent = sc[1];
    if (fl) bump[fl.home ? 0 : 1] = (t-hs[seg])-HL[seg].te/SP; ["#sh","#sa"].forEach(function (q,j) { $(q).style.transform = "scale(" + (bump[j] >= 0 ? 1.35-.35*eo(bump[j]/.5) : 1) + ")"; });
    var fin = t >= T.ft, m = gt < G.half ? Math.floor(gt/60)+1 : Math.floor((gt-G.half)/60)+46, lim = gt < G.half ? 45 : 90; $("#sq").textContent = fin ? "" : gt < G.half ? "前半" : "後半"; $("#sc").textContent = fin ? "試合終了" : m > lim ? lim + "+" + (m-lim) + "分" : m + "分";
    Pitch11.draw(cv,410,262,DPR,st,tr,fl,veil); $("#rdi").style.width = $("#rdu").style.left = gt/G.total*100 + "%"; $$(".trk s").forEach(function (e) { e.style.opacity = gt >= +e.dataset.g - .01 ? 1 : 0; });
    $("#ff").textContent = ff ? "▶▶ 早送り" : "約3倍速"; $("#ff").style.opacity = ff === null ? 0 : 1;
    var pose = seg >= 0 && fl ? "surprise" : cur === "s4" ? "point" : fin ? "happy" : "guide"; if (cas.dataset.p !== pose) { cas.src = "twin-soccer-" + pose + ".png"; cas.dataset.p = pose; }
    u = t-T.s6; pop($("#s6 .a"),u,.1); pop($("#s6 .kk"),u,.4); pop($("#s6 .pf"),u,.7); pop($("#s6 .url"),u,1.3); pop($("#s6 img"),u,1.5); $("#s6 .fine").style.opacity = cl((u-1.2)/.3);
  };
})();
