import test from "node:test";
import assert from "node:assert/strict";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import * as crypto from "node:crypto";
import { Type } from "@earendil-works/pi-ai";
import registerRepoBatch from "../extensions/repo_batch.ts";

// Minimal runtime probes for extensions/repo_batch.ts. All GitHub I/O is mocked;
// no token is sent anywhere and no network request leaves this process.

function gitBlobSha(buf: Buffer): string {
  return crypto.createHash("sha1")
    .update(Buffer.concat([Buffer.from(`blob ${buf.length}\0`), buf]))
    .digest("hex");
}
function gitBlobShaStr(s: string): string { return gitBlobSha(Buffer.from(s)); }

type Handler = (method: string, url: string, body: any, headers: any) => { status: number; json?: any };

function installFetch(handler: Handler) {
  const calls: { method: string; url: string; body: any }[] = [];
  (globalThis as any).fetch = async (url: string, init: any = {}) => {
    const method = init.method || "GET";
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ method, url: String(url), body });
    const resp = handler(method, String(url), body, init.headers || {});
    return {
      ok: resp.status >= 200 && resp.status < 300,
      status: resp.status,
      text: async () => JSON.stringify(resp.json ?? {}),
    };
  };
  return calls;
}

function loadTool() {
  let captured: any = null;
  const pi = { registerTool: (tool: any) => { captured = tool; } };
  registerRepoBatch(pi);
  assert.ok(captured, "repo_batch did not register a tool");
  assert.equal(captured.name, "repo_batch");
  assert.ok(captured.parameters, "tool schema missing");
  return captured;
}
function makeWorkspace(files: Record<string, string>, extra = "") {
  const ws = fs.mkdtempSync(path.join(os.tmpdir(), "repo-batch-ts-"));
  const root = path.join(ws, "repo");
  fs.mkdirSync(root, { recursive: true });
  for (const [rel, text] of Object.entries(files)) {
    const abs = path.join(root, rel);
    fs.mkdirSync(path.dirname(abs), { recursive: true });
    fs.writeFileSync(abs, text);
  }
  if (extra) fs.mkdirSync(extra, { recursive: true });
  return { ws, root };
}
function resultPayload(r: any) {
  return JSON.parse(r.content[0].text);
}
async function run(tool: any, params: any, cwd: string) {
  return tool.execute("test-call", params, AbortSignal.timeout(10000), {}, { cwd });
}

test("typescript exporter runtime gates, secret scan, policy and publish", async () => {
  const tool = loadTool();
  const { ws } = makeWorkspace({ "keep.txt": "hello existing\n", "new.txt": "new file\n", ".env": "IGNORED=1\n" });
  const keepSha = gitBlobShaStr("hello existing\n");
  const baseHead = "a".repeat(40), baseTree = "b".repeat(40);
  const baseRemote: Handler = (method, url) => {
    if (method === "GET" && url.includes("/git/ref/heads/foundation-hardening")) return { status: 200, json: { object: { sha: baseHead } } };
    if (method === "GET" && url.includes("/git/commits/")) return { status: 200, json: { tree: { sha: baseTree } } };
    if (method === "GET" && url.includes("/git/trees/")) return { status: 200, json: { tree: [{ type: "blob", path: "keep.txt", sha: keepSha }] } };
    return { status: 404, json: {} };
  };
  installFetch(baseRemote);
  process.env.GITHUB_TOKEN = "test-token-not-real";
  const dry = await run(tool, { dry_run: true, repo: "Pi-Agent", branch: "foundation-hardening" }, ws);
  const preview = resultPayload(dry);
  assert.equal(preview.dry_run, true);
  assert.equal(preview.secret_scan, "clean");
  assert.ok(preview.added.includes("new.txt"));
  assert.ok(!preview.added.includes("keep.txt"));
  assert.ok(preview.excluded.some((x: string) => x.includes(".env")));
  assert.match(preview.manifest_digest, /^[0-9a-f]{64}$/);
  assert.equal(preview.approval_phrase, `APPROVE ${preview.manifest_digest}`);

  // policy refusals: repo allowlist, branch main, containment, missing/incorrect approval, stale head
  const badRepo = resultPayload(await run(tool, { dry_run: true, repo: "Other", branch: "foundation-hardening" }, ws));
  assert.match(badRepo.repo_batch ?? badRepo.content?.[0]?.text ?? JSON.stringify(badRepo), /not in allowlist/);
  const mainBranch = resultPayload(await run(tool, { dry_run: true, repo: "Pi-Agent", branch: "main" }, ws));
  assert.match(mainBranch.content?.[0]?.text ?? JSON.stringify(mainBranch), /not permitted|forbids/);
  const outside = await run(tool, { dry_run: true, repo: "Pi-Agent", branch: "foundation-hardening", src_dir: ".." }, ws);
  assert.match(outside.content[0].text, /outside the workspace/);
  const noApprove = resultPayload(await run(tool, { dry_run: false, repo: "Pi-Agent", branch: "foundation-hardening", expected_head: baseHead }, ws));
  assert.match(noApprove.content?.[0]?.text ?? JSON.stringify(noApprove), /approve must equal/);
  const stale = resultPayload(await run(tool, { dry_run: false, repo: "Pi-Agent", branch: "foundation-hardening", approve: preview.approval_phrase, expected_head: "c".repeat(40) }, ws));
  assert.match(stale.content?.[0]?.text ?? JSON.stringify(stale), /stale head/);

  // secret scan refusal before any write
  const secretWs = makeWorkspace({ "leak.txt": "ghp_" + "A".repeat(30) }).ws;
  installFetch(baseRemote);
  const secret = resultPayload(await run(tool, { dry_run: true, repo: "Pi-Agent", branch: "foundation-hardening" }, secretWs));
  assert.equal(secret.ok, false);
  assert.equal(secret.refused.includes("secret scan"), true);

  // full publish path with mocked Git Data API; verifies SHA checks and non-forced ref update
  const newSha = gitBlobShaStr("new file\n");
  let patchBody: any = null;
  installFetch((method, url, body) => {
    if (method === "GET") return baseRemote(method, url, body, {});
    if (method === "POST" && url.endsWith("/git/blobs")) return { status: 201, json: { sha: newSha } };
    if (method === "POST" && url.endsWith("/git/trees")) return { status: 201, json: { sha: "d".repeat(40) } };
    if (method === "POST" && url.endsWith("/git/commits")) return { status: 201, json: { sha: "e".repeat(40) } };
    if (method === "PATCH" && url.includes("/git/refs/heads/")) { patchBody = body; return { status: 200, json: { object: { sha: "e".repeat(40) } } }; }
    return { status: 404, json: {} };
  });
  const pub = resultPayload(await run(tool, { dry_run: false, repo: "Pi-Agent", branch: "foundation-hardening", expected_head: baseHead, approve: preview.approval_phrase, message: "test export" }, ws));
  assert.equal(pub.ok, true);
  assert.equal(pub.commit, "e".repeat(40));
  assert.equal(pub.files_changed, 1);
  assert.equal(patchBody.force, false);
  assert.equal(patchBody.sha, "e".repeat(40));
});
