// 「AI vs あなた」：試合ページで点差を選ぶ部品と、/vs/ のランキング・自分の成績。
// 文字は textContent でだけ入れる（名前などをそのまま HTML として扱わない）。サーバーに届かないときは一言だけ出す。
(function () {
  var KEY = "vs_token";
  var SPANS = [[1, 3], [4, 6], [7, 9], [10, 14], [15, 19], [20, 24], [25, 29], [30, 0]];
  var OFFLINE = "いまは選べない（時間をおいてもう一度）。";
  var VS = { win: "勝ち", lose: "負け", draw: "引き分け" };

  function token(v) {
    try {
      if (v === undefined) return localStorage.getItem(KEY);
      if (v === null) localStorage.removeItem(KEY); else localStorage.setItem(KEY, v);
    } catch (e) { /* 保存できないブラウザ */ }
    return null;
  }

  function api(base, method, path, body) {
    var h = { "content-type": "application/json" };
    var t = token();
    if (t) h.authorization = "Bearer " + t;
    return fetch(base + path, { method: method, headers: h, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) { j.status = r.status; return j; });
      });
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  function label(no, home, away) {
    var s = SPANS[(no - 1) % 8];
    return (no <= 8 ? home : away) + "勝利" + s[0] + (s[1] ? "～" + s[1] + "点差" : "点差以上");
  }

  function yen(n) { return Number(n || 0).toLocaleString("ja-JP") + "円"; }
  function pct(r) { return r === null || r === undefined ? "—" : (Math.round(r * 1000) / 10).toFixed(1) + "%"; }

  function jstMonth(offset) {
    var d = new Date(Date.now() + 9 * 3600e3);
    var y = d.getUTCFullYear(), m = d.getUTCMonth() + 1 + offset;
    while (m < 1) { m += 12; y -= 1; }
    return String(y) + (m < 10 ? "0" : "") + m;
  }

  function hhmm(ms) {
    var d = new Date(ms + 9 * 3600e3);
    var h = d.getUTCHours(), m = d.getUTCMinutes();
    return h + ":" + (m < 10 ? "0" : "") + m;
  }

  // ---------------- 試合ページ ----------------
  function game(sec) {
    var base = sec.getAttribute("data-api"), gid = sec.getAttribute("data-gid"), date = sec.getAttribute("data-date");
    var home = sec.getAttribute("data-home"), away = sec.getAttribute("data-away");
    var deadline = Date.parse(sec.getAttribute("data-deadline"));
    var msg = sec.querySelector(".vs-msg"), form = sec.querySelector(".vs-name");
    var btns = Array.prototype.slice.call(sec.querySelectorAll(".vs-b"));
    var pending = null;

    function say(t) { msg.textContent = t; }
    function closed() { return !(Date.now() < deadline); }
    function lock() { btns.forEach(function (b) { b.disabled = true; }); }
    function mark(no) {
      btns.forEach(function (b) {
        var on = Number(b.getAttribute("data-no")) === no;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    function show(r) {
      if (r.no) mark(r.no);
      if (r.graded) {
        var g = r.graded;
        var res = g.hit ? "的中（払戻 " + yen(g.ret) + "）" : g.ret > 0 ? "特払い（払戻 " + yen(g.ret) + "）" : "外れ";
        say("あなたの◎：" + label(r.no, home, away) + "　" + res + (g.vs ? "　AIとの勝負：" + VS[g.vs] : ""));
      } else if (r.no) {
        say("あなたの◎：" + label(r.no, home, away) + (closed() ? "（締切を過ぎた）" : "（締切 " + hhmm(deadline) + " まで変えられる）"));
      } else if (closed()) {
        say("締切を過ぎたので、選べない。");
      }
    }
    function ask(no) {
      pending = no;
      form.hidden = false;
      say("ランキングに出す名前を入れてから選ぶ。");
      var input = form.querySelector("input");
      if (input) input.focus();
    }
    function send(no) {
      api(base, "POST", "/api/pick", { date: date, gid: gid, no: no }).then(function (r) {
        if (r.ok) { show({ no: r.no, graded: null }); return; }
        if (r.status === 401) { token(null); ask(no); return; }
        if (r.status === 400 && /名前/.test(r.error || "")) { ask(no); return; }
        if (r.status === 409) lock();
        say(r.error || OFFLINE);
      }).catch(function () { say(OFFLINE); });
    }

    if (closed()) lock();
    if (token()) {
      api(base, "GET", "/api/pick?gid=" + encodeURIComponent(gid)).then(function (r) {
        if (r.ok) show(r);
        else if (r.status === 401) token(null);
      }).catch(function () { say(OFFLINE); });
    } else if (closed()) {
      say("締切を過ぎたので、選べない。");
    }

    btns.forEach(function (b) {
      b.addEventListener("click", function () {
        if (closed()) { lock(); say("締切を過ぎたので、選べない。"); return; }
        var no = Number(b.getAttribute("data-no"));
        if (!token()) { ask(no); return; }
        send(no);
      });
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var name = form.querySelector("input").value;
      var ready = token() ? Promise.resolve({ ok: true }) : api(base, "POST", "/api/register", {}).then(function (r) {
        if (r.ok) token(r.token);
        return r;
      });
      ready.then(function (r) {
        if (!r.ok) { say(r.error || OFFLINE); return null; }
        return api(base, "POST", "/api/name", { name: name });
      }).then(function (r) {
        if (!r) return;
        if (!r.ok) { say(r.error || OFFLINE); return; }
        form.hidden = true;
        if (pending) send(pending);
      }).catch(function () { say(OFFLINE); });
    });
  }

  // ---------------- /vs/：ランキングと自分の成績 ----------------
  function table(heads, rows) {
    var t = el("table", "tbl vs-board"), thead = el("thead"), tr = el("tr");
    heads.forEach(function (h) { tr.appendChild(el("th", h[1] || "", h[0])); });
    thead.appendChild(tr);
    t.appendChild(thead);
    var tb = el("tbody");
    rows.forEach(function (r) {
      var row = el("tr");
      r.forEach(function (c, i) { row.appendChild(el("td", heads[i][1] || "", c)); });
      tb.appendChild(row);
    });
    t.appendChild(tb);
    return t;
  }

  function board(box) {
    var base = box.getAttribute("data-api"), which = box.getAttribute("data-vs-board");
    var month = jstMonth(which === "last" ? -1 : 0);
    api(base, "GET", "/api/board?month=" + month).then(function (b) {
      box.textContent = "";
      if (!b.ok) { box.appendChild(el("p", "note", OFFLINE)); return; }
      var head = Number(month.slice(0, 4)) + "年" + Number(month.slice(4)) + "月（" + (b.final ? "確定" : "暫定") + "）";
      box.appendChild(el("p", "vs-month", head));
      box.appendChild(el("p", "note", "AIの◎の回収率 " + pct(b.ai.roi) + "（" + b.ai.games + "試合）。参加 " + b.players + "人。順位は月" + b.min_games + "試合以上の人だけ。"));
      if (!b.rows.length) { box.appendChild(el("p", "", "まだ順位の対象の人はいない。")); return; }
      box.appendChild(table(
        [["順位", "num"], ["名前"], ["回収率", "num"], ["試合", "num"], ["的中", "num"], ["AIとの勝負"]],
        b.rows.map(function (r) {
          return [(r.title || r.rank + "位"), r.name, pct(r.roi), r.games, r.hits, r.w + "勝" + r.l + "敗" + r.d + "分"];
        })));
    }).catch(function () { box.textContent = ""; box.appendChild(el("p", "note", OFFLINE)); });
  }

  function me(box) {
    if (!token()) return;
    var base = box.getAttribute("data-api"), month = jstMonth(0);
    api(base, "GET", "/api/me?month=" + month).then(function (m) {
      if (m.status === 401) { token(null); return; }
      if (!m.ok) return;
      box.textContent = "";
      box.appendChild(el("p", "vs-me", (m.name || "（名前なし）") + "：今月 " + m.games + "試合・回収率 " + pct(m.roi) +
        "・的中 " + m.hits + "・AIとの勝負 " + m.w + "勝" + m.l + "敗" + m.d + "分"));
      if (!m.recent.length) return;
      box.appendChild(table([["日付"], ["試合"], ["あなたの◎"], ["結果"]], m.recent.map(function (r) {
        var res = r.status === null ? "結果待ち" : r.status === "不成立" ? "不成立" :
          (r.hit ? "的中 " + yen(r.ret) : r.ret > 0 ? "特払い " + yen(r.ret) : "外れ") + (r.vs ? "（AIに" + VS[r.vs] + "）" : "");
        return [Number(r.date.slice(4, 6)) + "/" + Number(r.date.slice(6)), (r.home || "") + " vs " + (r.away || ""),
                label(r.no, r.home || "ホーム", r.away || "アウェイ"), res];
      })));
    }).catch(function () { /* 取れなければ、初めの文のまま */ });
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-vs-game]"), game);
    Array.prototype.forEach.call(document.querySelectorAll("[data-vs-board]"), board);
    Array.prototype.forEach.call(document.querySelectorAll("[data-vs-me]"), me);
  });
})();
