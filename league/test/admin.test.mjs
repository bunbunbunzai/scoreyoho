// scripts/remove-player.sh（GitHub の league-admin から動かす参加者の削除）を、偽の curl で確かめる。
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, existsSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT = fileURLToPath(new URL("../scripts/remove-player.sh", import.meta.url));
const OURS = "https://scoreyoho-league.example-sub.workers.dev";

// 偽の curl：受け取った引数と、@ で渡されたヘッダーの中身を記録する
function run(env) {
  const dir = mkdtempSync(join(tmpdir(), "vs-admin-"));
  const log = join(dir, "curl.log");
  writeFileSync(join(dir, "curl"), `#!/usr/bin/env bash
for a in "$@"; do
  printf 'ARG %s\\n' "$a" >> "${log}"
  case "$a" in @*) printf 'HDR %s\\n' "$(cat "\${a#@}")" >> "${log}";; esac
done
echo '{"ok":true}'
`);
  chmodSync(join(dir, "curl"), 0o755);
  const r = spawnSync("bash", [SCRIPT], { env: { PATH: `${dir}:${process.env.PATH}`, ...env }, encoding: "utf8" });
  return { status: r.status, out: r.stdout + r.stderr, calls: existsSync(log) ? readFileSync(log, "utf8") : "" };
}

test("removes a player at the site's server, with the token only in a header file", () => {
  const r = run({ VS_API: OURS, TOKEN: "secret-123", NAME: "テスト\"太郎" });
  assert.equal(r.status, 0, r.out);
  assert.match(r.calls, new RegExp(`ARG ${OURS}/api/admin/remove\\n`));
  assert.match(r.calls, /ARG \{"name":"テスト\\"太郎"\}\n/);        // 引用符が入っても正しい JSON
  assert.match(r.calls, /HDR Authorization: Bearer secret-123\n/);
  assert.doesNotMatch(r.calls, /ARG [^\n]*secret-123/);            // 合言葉はコマンドの引数に出さない
});

test("a server URL typed in by hand must be this site's Worker", () => {
  assert.equal(run({ API_INPUT: OURS + "/", VS_API: "", TOKEN: "t", NAME: "ab" }).status, 0);
  for (const bad of ["https://evil.example", "http://scoreyoho-league.x.workers.dev", "https://scoreyoho-league.x.workers.dev.evil.example",
                     "https://other.x.workers.dev", "https://scoreyoho-league.x.workers.dev/path?q=1"]) {
    const r = run({ API_INPUT: bad, VS_API: "", TOKEN: "t", NAME: "ab" });
    assert.notEqual(r.status, 0, bad);
    assert.equal(r.calls, "", bad);                                   // 送る前に止まる
  }
});

test("missing token, name or server stops before sending", () => {
  for (const env of [{ VS_API: OURS, TOKEN: "", NAME: "ab" }, { VS_API: OURS, TOKEN: "t", NAME: "" }, { VS_API: "", TOKEN: "t", NAME: "ab" }]) {
    const r = run(env);
    assert.notEqual(r.status, 0, JSON.stringify(env));
    assert.equal(r.calls, "");
  }
});
