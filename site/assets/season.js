// 順位予想のページの「あなたの順位予想」。AIの予報の順位から始めて、↑↓でチームを動かす。予想はこのブラウザ（localStorage）にだけ保存し、
// サーバーには送らない。AIの予報との違い（順位の差の合計）と、今の順位表との近さを出す。押されたことは dataLayer に sy_pick で送る。
(function () {
  "use strict";
  var el = document.querySelector(".pick-data");
  var root = document.querySelector(".pick-root");
  if (!el || !root) return;
  var d;
  try { d = JSON.parse(el.textContent); } catch (e) { return; }
  var key = "sy_pick_" + d.slug + "_" + d.season;
  var ai = d.ai.slice();
  var now = [];
  document.querySelectorAll(".tbl.standings tbody tr").forEach(function (tr) {
    var c = tr.children[1];
    if (c) now.push(c.textContent.trim());
  });
  var mine = null;
  try { mine = JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { mine = null; }
  if (!mine || mine.length !== ai.length || mine.some(function (t) { return ai.indexOf(t) < 0; })) mine = ai.slice();

  function track(act) {
    try { (window.dataLayer = window.dataLayer || []).push({ event: "sy_pick", act: act, league: d.slug }); } catch (e) {}
  }
  function save() {
    try { localStorage.setItem(key, JSON.stringify(mine)); } catch (e) {}
  }
  function gap(a, b) {
    var s = 0;
    a.forEach(function (t, i) { var j = b.indexOf(t); if (j >= 0) s += Math.abs(i - j); });
    return s;
  }
  function same(a, b) {
    var n = 0;
    a.forEach(function (t, i) { if (b[i] === t) n++; });
    return n;
  }
  function text(tag, s, cls) {
    var e = document.createElement(tag);
    e.textContent = s;
    if (cls) e.className = cls;
    return e;
  }
  function draw() {
    root.textContent = "";
    var ol = document.createElement("ol");
    ol.className = "pick-list";
    mine.forEach(function (t, i) {
      var li = document.createElement("li");
      li.appendChild(text("span", (i + 1) + "位", "pick-rank"));
      li.appendChild(text("span", t, "pick-team"));
      var ar = ai.indexOf(t) + 1;
      li.appendChild(text("span", "AI " + ar + "位", "pick-ai" + (ar === i + 1 ? " same" : "")));
      [["↑", -1], ["↓", 1]].forEach(function (b) {
        var btn = text("button", b[0]);
        btn.type = "button";
        btn.setAttribute("aria-label", t + "を" + (b[1] < 0 ? "上" : "下") + "へ");
        var j = i + b[1];
        btn.disabled = j < 0 || j >= mine.length;
        btn.addEventListener("click", function () {
          var x = mine[i]; mine[i] = mine[j]; mine[j] = x;
          save(); track("move"); draw();
          var again = root.querySelectorAll(".pick-list li")[j];
          if (again) { var f = again.querySelectorAll("button")[b[1] < 0 ? 0 : 1]; if (f && !f.disabled) f.focus(); }
        });
        li.appendChild(btn);
      });
      ol.appendChild(li);
    });
    var sum = document.createElement("p");
    sum.className = "pick-sum";
    sum.textContent = "AIの予報と同じ順位：" + same(mine, ai) + "チーム（順位の差の合計 " + gap(mine, ai) + "）。" +
      (now.length === mine.length ? "今の順位表と同じ順位：" + same(mine, now) + "チーム（差の合計 " + gap(mine, now) + "）。" : "");
    var ctrl = document.createElement("p");
    ctrl.className = "pick-ctrl";
    var reset = text("button", "AIの予報に戻す");
    reset.type = "button";
    reset.addEventListener("click", function () { mine = ai.slice(); save(); track("reset"); draw(); });
    ctrl.appendChild(reset);
    var top3 = mine.slice(0, 3).map(function (t, i) { return (i + 1) + "位 " + t; }).join("・");
    var msg = d.league + " " + d.season + " わたしの順位予想：" + top3 + "（AIとの順位の差 " + gap(mine, ai) + "）";
    var share = document.createElement("a");
    share.href = "https://x.com/intent/post?text=" + encodeURIComponent(msg) + "&url=" + encodeURIComponent(location.href.split("#")[0]);
    share.target = "_blank";
    share.rel = "noopener";
    share.textContent = "Xで予想を共有";
    share.addEventListener("click", function () { track("share"); });
    ctrl.appendChild(share);
    root.appendChild(sum);
    root.appendChild(ol);
    root.appendChild(ctrl);
  }
  draw();
})();
