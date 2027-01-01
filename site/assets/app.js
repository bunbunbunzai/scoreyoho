// 画面の明るさの切り替えと「上へ」。どちらも無くてもページは読める。
(function () {
  if (typeof document === "undefined") return;     // node でテストするとき（下の計測の関数だけを使う）
  var root = document.documentElement;
  try {
    var saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") root.setAttribute("data-theme", saved);
  } catch (e) {}
  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-theme-toggle]"), function (btn) {
      btn.addEventListener("click", function () {
        var dark = root.getAttribute("data-theme") === "dark" ||
          (!root.getAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
        var next = dark ? "light" : "dark";
        root.setAttribute("data-theme", next);
        try { localStorage.setItem("theme", next); } catch (e) {}
      });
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

// お気に入り（星）・検索・試合カードの絞り込みと並べ替え。どれも無くてもページは読める（ボタンは、ここが動いてから出す）。
// お気に入りと表示方法は、この端末（ブラウザ）の localStorage にだけ覚える。サーバーへは送らない。
(function () {
  if (typeof document === "undefined") return;
  var KEY = "sy-favs", VIEW = "sy-view";
  function read() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  }
  function write(list) { try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 200))); } catch (e) {} }
  function has(id) { return read().some(function (x) { return x.id === id; }); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function toast(msg) {
    var t = document.querySelector(".toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toast.timer);
    toast.timer = setTimeout(function () { t.classList.remove("show"); }, 2300);
  }
  function paint() {
    var list = read();
    Array.prototype.forEach.call(document.querySelectorAll("[data-fav]"), function (b) {
      var on = list.some(function (x) { return x.id === b.getAttribute("data-fav"); });
      var title = b.getAttribute("data-fav-title") || "";
      b.hidden = false;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      var team = String(b.getAttribute("data-fav")).indexOf("team:") === 0;      // チームは「応援するチーム」、試合は「お気に入り」と呼ぶ
      b.title = team ? (on ? "応援するチームから外す" : "応援するチームに登録") : (on ? "お気に入りから外す" : "お気に入りに追加");
      b.setAttribute("aria-label", title + (team ? (on ? "を応援するチームから外す" : "を応援するチームに登録") : (on ? "をお気に入りから外す" : "をお気に入りに追加")));
      var lab = b.getAttribute(on ? "data-fav-on" : "data-fav-off"), span = b.querySelector("span");
      if (lab && span) span.textContent = lab;
      var wrap = b.closest ? b.closest("[data-follow]") : null;
      if (wrap) wrap.hidden = false;
    });
    var head = document.querySelector("[data-open-favs]");
    if (head) head.classList.toggle("has-favs", list.length > 0);
  }
  function toggle(b) {
    var id = b.getAttribute("data-fav"), list = read();
    var on = list.some(function (x) { return x.id === id; });
    if (on) list = list.filter(function (x) { return x.id !== id; });
    else list.unshift({ id: id, t: b.getAttribute("data-fav-title") || "", u: b.getAttribute("data-fav-href") || "/", s: b.getAttribute("data-fav-sub") || "" });
    write(list);
    paint();
    return !on;
  }

  // 下から出る窓
  var sheet, body, titleEl;
  function open(title) {
    if (!sheet || typeof sheet.showModal !== "function") return false;
    titleEl.textContent = title;
    while (body.firstChild) body.removeChild(body.firstChild);
    if (!sheet.open) sheet.showModal();
    return true;
  }
  function safeHref(u) { return typeof u === "string" && u.charAt(0) === "/" && u.charAt(1) !== "/" ? u : "/"; }
  function hit(item, withStar) {
    var a = el("a", "hit");
    a.href = safeHref(item.u);
    var box = el("span");
    box.appendChild(el("b", "", item.t));
    if (item.s) box.appendChild(el("small", "", item.s));
    a.appendChild(box);
    if (withStar) {
      var b = el("button", "icon-btn", "×");
      b.type = "button";
      var out = String(item.id).indexOf("team:") === 0 ? "応援するチームから外す" : "お気に入りから外す";
      b.title = out;
      b.setAttribute("aria-label", item.t + "を" + out);
      b.addEventListener("click", function (e) {
        e.preventDefault();
        write(read().filter(function (x) { return x.id !== item.id; }));
        paint();
        showFavs();
      });
      a.appendChild(b);
    }
    return a;
  }
  function showFavs() {
    if (!open("応援するチーム・お気に入りの試合")) return;
    var list = read();
    var groups = [["応援するチーム", "team:", "チームのページの「応援するチームに登録」か、チームの一覧の星を押すと、ここに並びます。"],
                  ["お気に入りの試合", "game:", "試合カードの星を押すと、ここからすぐに試合を開けます。"]];
    groups.forEach(function (g) {
      body.appendChild(el("h3", "", g[0]));
      var mine = list.filter(function (x) { return String(x.id).indexOf(g[1]) === 0; });
      if (!mine.length) body.appendChild(el("p", "", g[2]));
      mine.forEach(function (x) { body.appendChild(hit(x, true)); });
    });
    loadFeed().then(function (d) {       // チームには、次の試合を書き足す
      Array.prototype.forEach.call(body.querySelectorAll("a.hit"), function (a, i) {
        var m = /^\/team\/([^/]+)\/$/.exec(a.getAttribute("href") || ""), f = m && d[m[1]], sm = a.querySelector("small");
        if (f && f.nx && sm && !sm.getAttribute("data-nx")) {
          sm.setAttribute("data-nx", "1");
          sm.textContent += "　次は" + f.nx.w + " " + f.nx.o;
        }
      });
    });
    body.appendChild(el("p", "note", "応援するチームとお気に入りの試合は、この端末のこのブラウザにだけ保存されます。"));
  }
  // 応援するチーム：登録したチームの次の試合と最新の結果（/myteam.json）
  var feed = null, feedWait = null;
  function loadFeed() {
    if (feed) return Promise.resolve(feed);
    if (typeof fetch !== "function") return Promise.resolve({});
    if (!feedWait) {
      feedWait = fetch("/myteam.json").then(function (r) { return r.ok ? r.json() : {}; })
        .then(function (d) { feed = d && typeof d === "object" ? d : {}; return feed; }, function () { return {}; });
    }
    return feedWait;
  }
  function teamFavs() { return read().filter(function (x) { return String(x.id).indexOf("team:") === 0; }); }
  function line(cls, label, href, text) {
    var a = el("a", cls);
    a.href = safeHref(href);
    a.appendChild(el("small", "", label));
    a.appendChild(el("span", "", text));
    return a;
  }
  function myTeams() {
    var box = document.querySelector("[data-myteams]");
    if (!box) return;
    var list = box.querySelector("[data-myteams-list]"), empty = box.querySelector("[data-myteams-empty]");
    var mine = teamFavs();
    box.hidden = false;
    box.classList.toggle("is-empty", !mine.length);
    if (empty) empty.hidden = mine.length > 0;
    // 枠の高さを覚えておき、次に開いたときは head の小さなスクリプトがはじめからその高さを取る（下がずれないように）
    var keep = function (h) { try { if (h) localStorage.setItem("sy-mth", window.innerWidth + ":" + h); else localStorage.removeItem("sy-mth"); } catch (e) {} };
    if (!mine.length || !list) { keep(0); document.documentElement.style.removeProperty("--mth"); return; }
    loadFeed().then(function (d) {
      while (list.firstChild) list.removeChild(list.firstChild);
      mine.slice(0, 6).forEach(function (x) {
        var f = d[String(x.id).slice(5)] || {};
        var card = el("div", "mt-card");
        var head = el("a", "mt-name", x.t);
        head.href = safeHref(x.u);
        card.appendChild(head);
        if (f.nx) card.appendChild(line("mt-next", "次の試合", f.nx.u, f.nx.w + "　" + f.nx.o + "　" + f.nx.p));
        else card.appendChild(el("p", "mt-none", "次の試合は、くじの対象が発表されると出ます。"));
        if (f.ls) card.appendChild(line("mt-last", "最新の結果", f.ls.u, f.ls.t));
        list.appendChild(card);
      });
      document.documentElement.style.removeProperty("--mth");
      keep(box.offsetHeight);
    });
  }
  var index = null;
  function norm(q) { return String(q).normalize("NFKC").toLowerCase().replace(/\s+/g, ""); }
  function showSearch() {
    if (!open("チーム・試合を検索")) return;
    var label = el("label", "search-box");
    var input = el("input");
    input.type = "search";
    input.autocomplete = "off";
    input.placeholder = "チーム名・リーグ名で検索";
    input.setAttribute("aria-label", "チーム名・リーグ名で検索");
    label.appendChild(input);
    body.appendChild(label);
    var out = el("div");
    out.setAttribute("aria-live", "polite");
    body.appendChild(out);
    var draw = function () {
      while (out.firstChild) out.removeChild(out.firstChild);
      if (!index) { out.appendChild(el("p", "", "読み込み中…")); return; }
      var q = norm(input.value);
      var found = index.filter(function (x) { return !q ? x.g : norm(x.t + (x.s || "") + (x.k || "")).indexOf(q) >= 0; }).slice(0, 30);
      if (!found.length) out.appendChild(el("p", "", "一致するチーム・試合はありません。別の名前で検索してください。"));
      found.forEach(function (x) { out.appendChild(hit(x, false)); });
    };
    input.addEventListener("input", draw);
    draw();
    input.focus();
    if (!index && typeof fetch === "function") {
      fetch("/search.json").then(function (r) { return r.ok ? r.json() : []; }).then(function (d) {
        index = Array.isArray(d) ? d : [];
        draw();
      }, function () { index = []; draw(); });
    }
  }

  // 試合カード：競技の絞り込み・並べ替え・カードとリストの切り替え
  function cardBar(bar) {
    var list = bar.parentNode.querySelector(".cards");
    if (!list) return;
    var rows = Array.prototype.slice.call(list.children);
    var empty = bar.parentNode.querySelector("[data-cards-empty]");
    var state = { sport: "all", order: "time", view: "cards" };
    try { if (localStorage.getItem(VIEW) === "list") state.view = "list"; } catch (e) {}
    var rank = { A: 0, B: 1, C: 2 };
    var apply = function () {
      var favs = read().map(function (x) { return x.id; });
      var sorted = rows.slice();
      var by = {
        top: function (a, b) { return Number(b.getAttribute("data-top")) - Number(a.getAttribute("data-top")); },
        conf: function (a, b) {
          var x = rank[a.getAttribute("data-conf")], y = rank[b.getAttribute("data-conf")];
          return (x === undefined ? 9 : x) - (y === undefined ? 9 : y);
        },
        fav: function (a, b) { return (favs.indexOf(b.getAttribute("data-id")) >= 0) - (favs.indexOf(a.getAttribute("data-id")) >= 0); }
      }[state.order];
      if (by) sorted.sort(function (a, b) { return by(a, b) || rows.indexOf(a) - rows.indexOf(b); });
      var shown = 0;
      sorted.forEach(function (r) {
        r.hidden = state.sport !== "all" && r.getAttribute("data-sport") !== state.sport;
        if (!r.hidden) shown++;
        list.appendChild(r);
      });
      if (empty) empty.hidden = shown > 0;
      list.classList.toggle("as-list", state.view === "list");
      Array.prototype.forEach.call(bar.querySelectorAll("[data-sport-pick]"), function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-sport-pick") === state.sport ? "true" : "false");
      });
      Array.prototype.forEach.call(bar.querySelectorAll("[data-view]"), function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-view") === state.view ? "true" : "false");
      });
    };
    bar.addEventListener("click", function (e) {
      var s = e.target.closest("[data-sport-pick]"), v = e.target.closest("[data-view]");
      if (s) state.sport = s.getAttribute("data-sport-pick");
      if (v) { state.view = v.getAttribute("data-view"); try { localStorage.setItem(VIEW, state.view); } catch (err) {} }
      if (s || v) apply();
    });
    var sel = bar.querySelector("[data-order]");
    if (sel) sel.addEventListener("change", function () { state.order = sel.value; apply(); });
    bar.hidden = false;
    apply();
    return apply;
  }

  // チームの一覧：リーグ・お気に入り・名前での絞り込み。リーグの見出しは、出すチームが無ければ隠す
  function teamBar(bar) {
    var root = bar.parentNode;
    var groups = Array.prototype.slice.call(root.querySelectorAll("[data-league]"));
    if (!groups.length) return;
    var empty = root.querySelector("[data-teams-empty]"), input = bar.querySelector("[data-team-find]");
    var jump = root.querySelector("[data-team-jump]");
    var state = { pick: "all", q: "" };
    var apply = function () {
      var favs = read().map(function (x) { return x.id; }), shown = 0;
      groups.forEach(function (g) {
        var n = 0, off = state.pick !== "all" && state.pick !== "fav" && g.getAttribute("data-league") !== state.pick;
        Array.prototype.forEach.call(g.querySelectorAll(".tcard"), function (c) {
          c.hidden = off || (state.pick === "fav" && favs.indexOf(c.getAttribute("data-id")) < 0) ||
            (state.q && norm(c.getAttribute("data-name") || "").indexOf(state.q) < 0);
          if (!c.hidden) n++;
        });
        g.hidden = n === 0;
        var count = g.querySelector("[data-team-count]");
        if (count) count.textContent = n + "チーム";
        shown += n;
      });
      if (empty) {
        empty.hidden = shown > 0;
        empty.textContent = shown ? "" : state.pick === "fav" && !state.q ? "応援するチームは、まだありません。チームの星を押すと、ここに出ます。"
          : "当てはまるチームはありません。別の名前や、別のリーグで試してください。";
      }
      Array.prototype.forEach.call(bar.querySelectorAll("[data-league-pick]"), function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-league-pick") === state.pick ? "true" : "false");
      });
    };
    bar.addEventListener("click", function (e) {
      var b = e.target.closest("[data-league-pick]");
      if (b) { state.pick = b.getAttribute("data-league-pick"); apply(); }
    });
    if (input) input.addEventListener("input", function () { state.q = norm(input.value); apply(); });
    var m = /^#lg-(\d+)$/.exec(location.hash || "");       // 古いリンク（#lg-0 など）は、そのリーグに絞って開く
    if (m && bar.querySelector('[data-league-pick="' + m[1] + '"]')) state.pick = m[1];
    if (jump) jump.hidden = true;
    bar.hidden = false;
    apply();
    return apply;
  }

  document.addEventListener("DOMContentLoaded", function () {
    sheet = document.getElementById("sy-sheet");
    if (sheet) {
      body = sheet.querySelector(".sheet-body");
      titleEl = sheet.querySelector("h2");
      sheet.addEventListener("click", function (e) {
        if (e.target === sheet || e.target.closest("[data-sheet-close]")) sheet.close();
      });
    }
    var canSheet = sheet && typeof sheet.showModal === "function";
    var s = document.querySelector("[data-open-search]"), f = document.querySelector("[data-open-favs]");
    if (s && canSheet) { s.hidden = false; s.addEventListener("click", showSearch); }
    if (f && canSheet) { f.hidden = false; f.addEventListener("click", showFavs); }
    var applies = Array.prototype.map.call(document.querySelectorAll("[data-cardbar]"), cardBar)
      .concat(Array.prototype.map.call(document.querySelectorAll("[data-teambar]"), teamBar));
    document.addEventListener("click", function (e) {
      var b = e.target.closest && e.target.closest("[data-fav]");
      if (!b) return;
      e.preventDefault();
      var team = String(b.getAttribute("data-fav")).indexOf("team:") === 0;
      toast(toggle(b) ? (team ? "応援するチームに登録しました" : "お気に入りに追加しました") : (team ? "応援するチームから外しました" : "お気に入りから外しました"));
      myTeams();
      applies.forEach(function (a) { if (a) a(); });
    });
    paint();
    myTeams();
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
    var sp = el.closest("[data-sport-pick]");
    if (sp) return { event: "sy_sort", mode: "sport-" + sp.getAttribute("data-sport-pick") };
    var f = el.closest("[data-fav]");
    if (f) return { event: "sy_fav", kind: String(f.getAttribute("data-fav")).split(":")[0] };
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
