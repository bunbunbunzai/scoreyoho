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
