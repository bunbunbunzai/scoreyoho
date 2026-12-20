// 画面の明るさの切り替えと「上へ」。どちらも無くてもページは読める。
(function () {
  if (typeof document === "undefined") return;     // node でテストするとき（下の計測の関数だけを使う）
  var root = document.documentElement;
  try {
    var saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") root.setAttribute("data-theme", saved);
  } catch (e) {}
  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.querySelector("[data-theme-toggle]");
    if (btn) btn.addEventListener("click", function () {
      var dark = root.getAttribute("data-theme") === "dark" ||
        (!root.getAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      var next = dark ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("theme", next); } catch (e) {}
    });
    var top = document.querySelector(".to-top");
    if (top) {
      var show = function () { top.hidden = window.scrollY < 600; };
      window.addEventListener("scroll", show, { passive: true });
      show();
      top.addEventListener("click", function (e) { e.preventDefault(); window.scrollTo(0, 0); });
    }
  });
})();

// 読みやすさでの並べ替え・絞り込み（日付のページの表と、トップの「今日の予報」）。行の data-conf は自信度（A＝晴れ・B・C）。無くてもページは読める。
(function () {
  if (typeof document === "undefined") return;
  var rank = { A: 0, B: 1, C: 2 };
  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-confpick]"), function (box) {
      var scope = box.parentNode;
      var lists = Array.prototype.map.call(scope.querySelectorAll("tbody, ol.nx-list"), function (el) {
        return { el: el, rows: Array.prototype.slice.call(el.children) };
      });
      if (!lists.length) return;
      box.hidden = false;
      var buttons = box.querySelectorAll("[data-conf-mode]");
      var apply = function (mode) {
        lists.forEach(function (l) {
          var rows = l.rows.slice();
          if (mode !== "time") {
            rows.sort(function (a, b) {
              var x = rank[a.getAttribute("data-conf")], y = rank[b.getAttribute("data-conf")];
              return (x === undefined ? 9 : x) - (y === undefined ? 9 : y) || l.rows.indexOf(a) - l.rows.indexOf(b);
            });
          }
          rows.forEach(function (r) {
            r.hidden = mode === "a" && r.getAttribute("data-conf") !== "A";
            l.el.appendChild(r);
          });
        });
        Array.prototype.forEach.call(buttons, function (b) {
          b.setAttribute("aria-pressed", b.getAttribute("data-conf-mode") === mode ? "true" : "false");
        });
      };
      Array.prototype.forEach.call(buttons, function (b) {
        b.addEventListener("click", function () { apply(b.getAttribute("data-conf-mode")); });
      });
    });
  });
})();

// 「この試合のくじ」の箱：ページを作ったあとに締切が来たら、「販売は終わった」に替える（data-deadline は日本時間の ISO 8601）。
// リンクのコピーのボタン（共有の欄）。どちらも無くてもページは読める。
(function () {
  if (typeof document === "undefined") return;
  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll(".buybox[data-deadline]"), function (box) {
      var t = Date.parse(box.getAttribute("data-deadline"));
      if (isNaN(t) || Date.now() < t) return;
      var open = box.querySelector(".bb-open"), after = box.querySelector(".bb-after");
      if (open) open.hidden = true;
      if (after) after.hidden = false;
      box.classList.add("is-closed");
    });
    Array.prototype.forEach.call(document.querySelectorAll("button[data-copy]"), function (b) {
      if (!(navigator.clipboard && navigator.clipboard.writeText)) { b.hidden = true; return; }
      b.hidden = false;
      b.addEventListener("click", function () {
        navigator.clipboard.writeText(b.getAttribute("data-copy")).then(function () {
          var old = b.textContent;
          b.textContent = "コピーしました";
          setTimeout(function () { b.textContent = old; }, 1600);
        }, function () {});
      });
    });
  });
})();

// 計測：外へのリンク（広告・公式サイトなど）、試合シミュレーション、AI vs あなた、読みやすさの並べ替えが使われたことを、
// GTM（dataLayer）へ送る。GTM のタグが GA4 に渡す（設定は docs/superpowers/specs/2026-12-18-measure-and-soccer-break-design.md）。
// ページの動きは変えない。名前など入力した文字は送らない。送れなくても何もしない。
(function (root) {
  var started = [];      // 「試合開始」を送ったシミュレーションの欄（1ページで1回だけ送る。一時停止・再開は数えない）

  function info(el) {
    if (!el || typeof el.closest !== "function") return null;
    var a = el.closest("a[data-go]");
    if (a) {
      var go = a.getAttribute("data-go"), place = a.getAttribute("data-place") || "";
      return { event: go === "pr" ? "sy_pr_click" : "sy_out_click", go: go, place: place };
    }
    var b = el.closest("button[data-act]");
    var sec = b && b.closest("section.play");
    if (sec) {
      var act = b.getAttribute("data-act");
      if (act !== "start" && act !== "again" && act !== "skip") return null;
      if (act === "start") {
        if (started.indexOf(sec) >= 0) return null;
        started.push(sec);
      }
      return { event: "sy_sim", sport: sec.getAttribute("data-sim") === "soccer" ? "soccer" : "basket", act: act };
    }
    var c = el.closest("button[data-copy]");
    if (c) return { event: "sy_share", go: "copy", place: c.getAttribute("data-place") || "" };
    var m = el.closest("[data-conf-mode]");
    if (m) return { event: "sy_sort", mode: m.getAttribute("data-conf-mode") };
    var v = el.closest(".vs-b");
    if (v && v.closest("[data-vs-game]")) return { event: "sy_vs", act: "pick" };
    return null;
  }

  function submitInfo(form) {
    return form && typeof form.closest === "function" && form.closest("[data-vs-game]") ? { event: "sy_vs", act: "join" } : null;
  }

  function push(x) {
    if (!x) return;
    try { (root.dataLayer = root.dataLayer || []).push(x); } catch (e) {}
  }

  if (typeof document !== "undefined") {
    document.addEventListener("click", function (e) { push(info(e.target)); }, true);
    document.addEventListener("submit", function (e) { push(submitInfo(e.target)); }, true);
  }
  if (typeof module !== "undefined" && module.exports) module.exports = { info: info, submitInfo: submitInfo };
})(typeof window !== "undefined" ? window : globalThis);
