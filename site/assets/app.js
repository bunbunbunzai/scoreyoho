// 画面の明るさの切り替えと「上へ」。どちらも無くてもページは読める。
(function () {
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
