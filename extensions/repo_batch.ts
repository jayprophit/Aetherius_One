// Round 5 Phase B — secure atomic repository export (single commit via Git Data API).
// Replaces the per-file Contents API uploader for this repository. All GitHub calls use fetch with
// the Keychain PAT; token never printed. Policy: repo allowlist, explicit branch (never main),
// staging containment, sensitive-file deny list, secret scan (redacted), read-only dry-run with a
// manifest digest, owner approval bound to that digest, expected-head binding, non-forced ref update.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";
import * as crypto from "node:crypto";

const API = "https://api.github.com";
const OWNER = "jayprophit";
const ALLOWED_REPOS = new Set(["Pi-Agent"]);
const ALLOWED_BRANCHES = new Set(["foundation-hardening"]);
const DENY_NAME = /(^\.env|\.env\.|\.key$|\.pem$|\.p12$|\.pfx$|\.a1bk$|^credentials|^secrets?$|^id_rsa|\.sqlite$|\.db$|\.log$|\.jsonl$)/;
const DENY_DIR = new Set([".git", ".harness-state", ".work", ".work-demo", "node_modules", "__pycache__", ".pytest_cache", "dist", "attachments"]);
const SECRET_PATTERNS = [
  /s[ ]?k-[A-Za-z0-9_-]{20,}/, /gh[pousr]_[A-Za-z0-9]{20,}/, /github_pat_[A-Za-z0-9_]{20,}/,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/, /AKIA[0-9A-Z]{16}/,
];

function gitBlobSha(buf: Buffer): string {
  return crypto.createHash("sha1").update(Buffer.concat([Buffer.from(`blob ${buf.length}\0`), buf])).digest("hex");
}
function sha256(s: string): string { return crypto.createHash("sha256").update(s).digest("hex"); }

export default function (pi: any) {
  pi.registerTool({
    name: "repo_batch",
    description:
      "Secure atomic export of ./repo to the allowlisted GitHub repository/branch in ONE commit (Git Data API). Read-only dry-run by default: returns a preview (destination, base head, added/modified/deleted, excluded, redacted secret scan, manifest digest, required approval phrase). Publishing requires approve='APPROVE <manifest_digest>', expected_head matching current remote head, branch in the allowlist (never main) and passes secret scan. Deletions are excluded unless allow_deletions=true.",
    parameters: Type.Object({
      dry_run: Type.Optional(Type.Boolean({ description: "Preview only (default true)" })),
      repo: Type.Optional(Type.String({ description: "Repository name (allowlist: Pi-Agent)" })),
      branch: Type.Optional(Type.String({ description: "Destination branch (allowlist: foundation-hardening). Never main." })),
      message: Type.Optional(Type.String({ description: "Commit message" })),
      approve: Type.Optional(Type.String({ description: "'APPROVE <manifest_digest>' from the dry-run preview" })),
      expected_head: Type.Optional(Type.String({ description: "Remote branch head SHA the approval was bound to" })),
      allow_deletions: Type.Optional(Type.Boolean({ description: "Allow deletions (separate explicit authorisation)" })),
      delete_paths: Type.Optional(Type.Array(Type.String({ description: "Exact remote paths authorised for deletion (required with allow_deletions)" }))),
      src_dir: Type.Optional(Type.String({ description: "Staging folder relative to workspace (default repo)" })),
    }),
    async execute(_id: string, p: any, signal: AbortSignal, _u: any, ctx: any) {
      try {
        const token = process.env.GITHUB_TOKEN || "";
        if (!token) return { content: [{ type: "text", text: "repo_batch: GITHUB_TOKEN missing" }] };
        const repo = String(p.repo || "Pi-Agent");
        if (!ALLOWED_REPOS.has(repo)) return { content: [{ type: "text", text: `repo_batch: repository not in allowlist (${repo})` }] };
        const branch = String(p.branch || "");
        if (!branch) return { content: [{ type: "text", text: "repo_batch: explicit destination branch required (no default)" }] };
        if (branch === "main" || !ALLOWED_BRANCHES.has(branch)) return { content: [{ type: "text", text: `repo_batch: branch not permitted (${branch}) — policy forbids writing main` }] };
        const gh = async (method: string, url: string, body?: any, allow?: number[]): Promise<{ ok: boolean; status: number; json?: any; text?: string }> => {
          const r = await fetch(url, { method, headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined, signal });
          const text = await r.text();
          let json: any; try { json = text ? JSON.parse(text) : null; } catch { json = null; }
          return { ok: r.ok || (allow || []).includes(r.status), status: r.status, json, text };
        };
        // 1) remote head
        const ref = await gh("GET", `${API}/repos/${OWNER}/${repo}/git/ref/heads/${encodeURIComponent(branch)}`);
        if (!ref.ok) return { content: [{ type: "text", text: `repo_batch: branch ref lookup failed ${ref.status} (${branch})` }] };
        const headSha: string = ref.json.object.sha;
        const commit = await gh("GET", `${API}/repos/${OWNER}/${repo}/git/commits/${headSha}`);
        const baseTree: string = commit.json.tree.sha;
        const rtree = await gh("GET", `${API}/repos/${OWNER}/${repo}/git/trees/${baseTree}?recursive=1`);
        const remote = new Map<string, string>();
        for (const e of (rtree.json.tree || [])) if (e.type === "blob") remote.set(e.path, e.sha);
        // 2) staging files (containment + deny rules + secret scan)
        const srcRoot = fs.realpathSync(path.resolve(ctx.cwd, String(p.src_dir || "repo")));
        const ws = fs.realpathSync(path.resolve(ctx.cwd));
        if (!(srcRoot === ws || srcRoot.startsWith(ws + path.sep))) return { content: [{ type: "text", text: "repo_batch: refused — staging root is outside the workspace (canonical path check)" }] };
        const files: { rel: string; abs: string; sha: string; size: number; b64?: string }[] = [];
        const excluded: string[] = []; const excludedRel = new Set<string>(); const findings: string[] = []; let totalBytes = 0;
        const walk = (dir: string) => {
          for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
            const abs = path.join(dir, e.name);
            const rel = path.relative(srcRoot, abs).split(path.sep).join("/");
            if (e.isSymbolicLink()) { excluded.push(rel + " (symlink)"); excludedRel.add(rel); continue; }
            if (e.isDirectory()) { if (DENY_DIR.has(e.name)) { excluded.push(rel + "/"); excludedRel.add(rel); } else walk(abs); continue; }
            if (DENY_NAME.test(e.name)) { excluded.push(rel + " (sensitive name)"); excludedRel.add(rel); continue; }
            const buf = fs.readFileSync(abs);
            if (buf.includes(0)) { excluded.push(rel + " (binary)"); excludedRel.add(rel); continue; }
            const text = buf.toString("utf8");
            for (let i = 0; i < SECRET_PATTERNS.length; i++) if (SECRET_PATTERNS[i].test(text)) findings.push(`${rel} rule${i + 1}`);
            totalBytes += buf.length;
            files.push({ rel, abs, sha: gitBlobSha(buf), size: buf.length, b64: buf.toString("base64") });
          }
        };
        walk(srcRoot);
        if (findings.length) return { content: [{ type: "text", text: JSON.stringify({ ok: false, refused: "secret scan found possible secrets (redacted locations)", findings, excluded }, null, 2) }] };
        // 3) diff vs remote
        const added: string[] = [], modified: string[] = [], deleted: string[] = [];
        for (const f of files) {
          const rs = remote.get(f.rel);
          if (!rs) added.push(f.rel); else if (rs !== f.sha) modified.push(f.rel);
        }
        const localSet = new Set(files.map((f) => f.rel));
        for (const rp of remote.keys()) if (!localSet.has(rp)) deleted.push(rp);
        const allowDel = !!p.allow_deletions;
        // explicit deletion list only; sensitive/excluded paths are never included in deletion scope
        const explicitDel: string[] = Array.isArray(p.delete_paths) ? p.delete_paths.map(String) : [];
        const willDelete = allowDel ? explicitDel.filter((dp) => deleted.includes(dp) && !DENY_NAME.test(path.basename(dp)) && !dp.split("/").some((seg) => DENY_DIR.has(seg)) && !excludedRel.has(dp) && !excludedRel.has(dp.split("/").slice(0, -1).join("/"))) : [];
        // approval digest binds repository, branch, remote head, base tree, commit message, file manifest, deletions and exclusions
        const manifest = sha256(`REPO\0${OWNER}/${repo}\nBRANCH\0${branch}\nHEAD\0${headSha}\nTREE\0${baseTree}\nMSG\0${sha256(String(p.message || ""))}\n` +
          files.slice().sort((a, b) => a.rel.localeCompare(b.rel)).map((f) => `${f.rel}\0${f.sha}\n`).join("") +
          `DEL\0${willDelete.slice().sort().join("\n")}\nEXCL\0${Array.from(excludedRel).sort().join("\n")}`);
        const preview = {
          repo: `${OWNER}/${repo}`, branch, expected_head: headSha, base_tree: baseTree,
          added, modified, deleted, deletions_applied: allowDel, excluded, secret_scan: "clean",
          files_total: files.length, total_bytes: totalBytes, manifest_digest: manifest,
          approval_phrase: `APPROVE ${manifest}`,
        };
        if (p.dry_run !== false) return { content: [{ type: "text", text: JSON.stringify({ dry_run: true, ...preview }, null, 2) }] };
        // 4) publishing gates
        if ((p.approve || "") !== `APPROVE ${manifest}`) return { content: [{ type: "text", text: "repo_batch: refused — approve must equal the dry-run approval_phrase (owner approval bound to this exact preview)" }] };
        if (!p.expected_head) return { content: [{ type: "text", text: "repo_batch: refused — expected_head is mandatory (approval must be bound to a remote commit)" }] };
        if (p.expected_head !== headSha) return { content: [{ type: "text", text: `repo_batch: refused — stale head (expected ${p.expected_head}, remote ${headSha}); re-run dry-run` }] };
        if (!added.length && !modified.length && !willDelete.length) return { content: [{ type: "text", text: JSON.stringify({ ok: true, no_op: true, head: headSha, manifest_digest: manifest }, null, 2) }] };
        // 5) blobs for changed/new files (immutable, content-addressed)
        const changed = files.filter((f) => added.includes(f.rel) || modified.includes(f.rel));
        const treeEntries: any[] = [];
        for (const f of changed) {
          // upload the EXACT approved bytes captured during the dry-run scan snapshot (never re-read)
          const buf = Buffer.from(f.b64 || "", "base64");
          if (gitBlobSha(buf) !== f.sha) return { content: [{ type: "text", text: `repo_batch: refused — approved snapshot no longer matches expected hash for ${f.rel}` }] };
          const b = await gh("POST", `${API}/repos/${OWNER}/${repo}/git/blobs`, { content: f.b64, encoding: "base64" });
          if (!b.ok) return { content: [{ type: "text", text: `repo_batch: blob failed ${b.status} for ${f.rel} (nothing referenced, branch untouched)` }] };
          if (b.json.sha !== f.sha) return { content: [{ type: "text", text: `repo_batch: refused — remote blob hash mismatch for ${f.rel} (expected ${f.sha}, got ${b.json.sha})` }] };
          treeEntries.push({ path: f.rel, mode: "100644", type: "blob", sha: b.json.sha });
        }
        for (const dp of willDelete) treeEntries.push({ path: dp, mode: "100644", type: "blob", sha: null });
        const tr = await gh("POST", `${API}/repos/${OWNER}/${repo}/git/trees`, { base_tree: baseTree, tree: treeEntries });
        if (!tr.ok) return { content: [{ type: "text", text: `repo_batch: tree failed ${tr.status}; branch untouched` }] };
        const message = String(p.message || "Atomic export");
        const cm = await gh("POST", `${API}/repos/${OWNER}/${repo}/git/commits`, { message: `${message}\n\nmanifest-sha256: ${manifest}`, tree: tr.json.sha, parents: [headSha] });
        if (!cm.ok) return { content: [{ type: "text", text: `repo_batch: commit failed ${cm.status}; branch untouched` }] };
        // 6) non-forced ref update (fails if head moved, never force)
        const upd = await gh("PATCH", `${API}/repos/${OWNER}/${repo}/git/refs/heads/${encodeURIComponent(branch)}`, { sha: cm.json.sha, force: false });
        if (!upd.ok) return { content: [{ type: "text", text: `repo_batch: ref update rejected ${upd.status} (stale head or not fast-forward); branch untouched` }] };
        return { content: [{ type: "text", text: JSON.stringify({ ok: true, commit: cm.json.sha, branch, files_changed: changed.length, deletions: willDelete.length, manifest_digest: manifest, url: `https://github.com/${OWNER}/${repo}/commit/${cm.json.sha}` }, null, 2) }] };
      } catch (e: any) {
        return { content: [{ type: "text", text: `repo_batch failed: ${e?.message || e}` }] };
      }
    },
  });
}
