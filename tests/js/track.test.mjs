// 計測（site/assets/app.js）：押された要素から、dataLayer に送るイベントを決める。
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const T = require("../../site/assets/app.js");

// 小さな DOM のまね。closest は「タグ名」「.クラス」「[属性]」の組み合わせ（例 a[data-go]、section.play）だけを見る。
function matches(x, sel) {
  const m = sel.match(/^([a-z]*)((?:\.[\w-]+)*)((?:\[[\w-]+\])*)$/);
  if (!m) throw new Error("この形の selector は見ない: " + sel);
  const [, tag, cls, attrs] = m;
  if (tag && x.tag !== tag) return false;
  const have = (x.attrs.class || "").split(/\s+/);
  for (const c of cls.split(".").filter(Boolean)) if (!have.includes(c)) return false;
  for (const a of (attrs.match(/[\w-]+/g) || [])) if (!(a in x.attrs)) return false;
  return true;
}
function el(tag, attrs = {}, parent = null) {
  return {
    tag, attrs, parent,
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    closest(sel) { for (let x = this; x; x = x.parent) if (matches(x, sel)) return x; return null; },
  };
}

test("広告のリンクは sy_pr_click、ほかの外へのリンクは sy_out_click", () => {
  const pr = el("a", { "data-go": "pr", "data-place": "game", class: "go-game" });
  assert.deepEqual(T.info(pr), { event: "sy_pr_click", go: "pr", place: "game" });
  const inner = el("span", {}, el("a", { "data-go": "official", "data-place": "footer" }));
  assert.deepEqual(T.info(inner), { event: "sy_out_click", go: "official", place: "footer" });
  assert.deepEqual(T.info(el("a", { "data-go": "x" })), { event: "sy_out_click", go: "x", place: "" });
});

test("シミュレーションの「試合開始」は、欄ごとに1回だけ送る", () => {
  const sec = el("section", { class: "play", "data-sim": "soccer" });
  const ctrl = el("div", {}, sec);
  const start = el("button", { "data-act": "start" }, ctrl);
  assert.deepEqual(T.info(start), { event: "sy_sim", sport: "soccer", act: "start" });
  assert.equal(T.info(start), null);                                    // 一時停止・再開では送らない
  assert.deepEqual(T.info(el("button", { "data-act": "again" }, ctrl)), { event: "sy_sim", sport: "soccer", act: "again" });
  assert.deepEqual(T.info(el("button", { "data-act": "again" }, ctrl)), { event: "sy_sim", sport: "soccer", act: "again" });
  assert.deepEqual(T.info(el("button", { "data-act": "skip" }, ctrl)), { event: "sy_sim", sport: "soccer", act: "skip" });
  assert.equal(T.info(el("button", { "data-act": "x2" }, ctrl)), null);  // 速さの切り替えは送らない
  const basket = el("section", { class: "play" });
  assert.deepEqual(T.info(el("button", { "data-act": "start" }, basket)), { event: "sy_sim", sport: "basket", act: "start" });
});

test("並べ替えと AI vs あなた", () => {
  assert.deepEqual(T.info(el("button", { "data-conf-mode": "a" })), { event: "sy_sort", mode: "a" });
  const game = el("section", { class: "sec vs", "data-vs-game": "" });
  assert.deepEqual(T.info(el("button", { class: "vs-b home", "data-no": "4" }, game)), { event: "sy_vs", act: "pick" });
  assert.equal(T.info(el("button", { class: "vs-b" })), null);           // 勝負の欄の外のボタンは数えない
  assert.deepEqual(T.submitInfo(el("form", { class: "vs-name" }, game)), { event: "sy_vs", act: "join" });
  assert.equal(T.submitInfo(el("form", {})), null);
});

test("関係のない要素や、要素でないものは送らない", () => {
  assert.equal(T.info(el("p", {}, el("main"))), null);
  assert.equal(T.info(null), null);
  assert.equal(T.info({}), null);
});
