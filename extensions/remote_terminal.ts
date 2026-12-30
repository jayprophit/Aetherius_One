// Stage 70: autonomous remote terminal tool backed by the isolated GitHub Actions workflow.
// Dispatches .github/workflows/remote-terminal.yml, polls completion, downloads the
// result artifact and extracts bounded stdout/stderr/result evidence. Never returns tokens.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";

const API = "https://api.github.com";

function sleep(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const t = setTimeout(() => { cleanup(); resolve(); }, ms);
    const onAbort = () => { cleanup(); reject(new Error("aborted")); };
    function cleanup() { clearTimeout(t); signal?.removeEventListener("abort", onAbort); }
    if (signal) { if (signal.aborted) onAbort(); else signal.addEventListener("abort", onAbort, { once: true }); }
  });
}

export default function (pi: any) {
  pi.registerTool({
    name: "remote_terminal_run",
    description:
      "Execute a command in the qualified isolated remote terminal (GitHub Actions Docker container: network none, read-only root, CPU/memory/PID limits, only /work writable, credentials absent). Optionally materializes the repository at /work/repo. Persists result artifact in workspace and returns bounded result JSON.",
    parameters: Type.Object({
      command: Type.String({ description: "Shell command to execute in isolated container (max 10000 bytes)" }),
      timeout_seconds: Type.Optional(Type.Number({ description: "1..120 seconds (default 30)" })),
      materialize_repo: Type.Optional(Type.Boolean({ description: "Materialize repo snapshot at /work/repo" })),
      owner: Type.Optional(Type.String()),
      repo: Type.Optional(Type.String()),
      out_dir: Type.Optional(Type.String({ description: "Workspace-relative directory for saved artifact evidence (default .harness-state/remote-terminal)" })),
      max_wait_seconds: Type.Optional(Type.Number({ description: "Max wait for workflow completion (default 180)" })),
    }),
    async execute(_id: string, params: any, signal: AbortSignal, _u: any, ctx: any) {
      let token = process.env.GITHUB_TOKEN || process.env.GH_TOKEN || "";
      if (!token) { try { token = (await pi.secrets.get("GITHUB_TOKEN")) || ""; } catch {} }
      if (!token) return { content: [{ type: "text", text: JSON.stringify({ ok: false, error: "GITHUB_TOKEN unavailable" }) }] };
      const owner = params.owner || "jayprophit";
      const repo = params.repo || "Aetherius_One";
      if (!/^[A-Za-z0-9_.-]+$/.test(owner) || !/^[A-Za-z0-9_.-]+$/.test(repo)) throw new Error("invalid owner/repo");
      const command = String(params.command || "");
      if (!command.trim() || Buffer.byteLength(command, "utf8") > 10000) throw new Error("command must be 1..10000 bytes");
      const timeout = Number.isInteger(params.timeout_seconds) && params.timeout_seconds >= 1 && params.timeout_seconds <= 120 ? params.timeout_seconds : 30;
      const maxWait = Number.isInteger(params.max_wait_seconds) && params.max_wait_seconds >= 15 && params.max_wait_seconds <= 900 ? params.max_wait_seconds : 240;
      const outDir = path.resolve(ctx.cwd, params.out_dir || ".harness-state/remote-terminal");
      fs.mkdirSync(outDir, { recursive: true, mode: 0o700 });
      const headers = { Authorization: "Bearer " + token, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "pi-stage70-remote-terminal" };
      const startedIso = new Date(Date.now() - 5000).toISOString().replace(/\.\d{3}Z$/, "Z");
      const dispatchBody = {
        ref: "main",
        inputs: {
          command_b64: Buffer.from(command, "utf8").toString("base64"),
          timeout_seconds: String(timeout),
          materialize_repo: params.materialize_repo ? "1" : "0",
        },
      };
      let res = await fetch(`${API}/repos/${owner}/${repo}/actions/workflows/remote-terminal.yml/dispatches`, { method: "POST", headers, body: JSON.stringify(dispatchBody), signal });
      if (!res.ok) return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "dispatch", status: res.status, body: (await res.text()).slice(0, 300) }) }] };
      let run: any = null;
      const deadline = Date.now() + maxWait * 1000;
      while (Date.now() < deadline) {
        await sleep(3000, signal);
        res = await fetch(`${API}/repos/${owner}/${repo}/actions/workflows/remote-terminal.yml/runs?event=workflow_dispatch&per_page=10`, { headers, signal });
        if (!res.ok) continue;
        const data: any = await res.json();
        run = (data.workflow_runs || []).find((r: any) => r.created_at >= startedIso && r.head_branch === "main");
        if (run && (run.status === "completed")) break;
      }
      if (!run) return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "poll", error: "workflow run not observed before deadline" }) }] };
      if (run.status !== "completed") return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "poll", run_id: run.id, status: run.status, url: run.html_url }) }] };
      res = await fetch(`${API}/repos/${owner}/${repo}/actions/runs/${run.id}/artifacts`, { headers, signal });
      const arts: any = await res.json();
      const art = (arts.artifacts || []).find((a: any) => a.name === "remote-terminal-result" && !a.expired);
      if (!art) return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "artifact", run_id: run.id, conclusion: run.conclusion, error: "artifact missing" }) }] };
      res = await fetch(`${API}/repos/${owner}/${repo}/actions/artifacts/${art.id}/zip`, { headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json", "User-Agent": "pi-stage70-remote-terminal" }, redirect: "follow", signal });
      if (!res.ok) return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "artifact_download", status: res.status }) }] };
      const zpath = path.join(outDir, `run-${run.id}.zip`);
      fs.writeFileSync(zpath, Buffer.from(await res.arrayBuffer()), { mode: 0o600 });
      const extractDir = path.join(outDir, `run-${run.id}`);
      const py = "import sys,zipfile\nz=zipfile.ZipFile(sys.argv[1])\nz.extractall(sys.argv[2])\nprint('\\n'.join(sorted(z.namelist())))";
      const ex: any = await pi.exec("python3", ["-c", py, zpath, extractDir], { signal });
      const exOut = typeof ex === "string" ? ex : (ex && (ex.stdout ?? ex.output ?? ex.text)) || "";
      let result: any = null;
      try { result = JSON.parse(fs.readFileSync(path.join(extractDir, "result.json"), "utf8")); } catch (e: any) {
        return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "parse", run_id: run.id, error: String(e?.message || e).slice(0, 200), files: String(exOut).slice(0, 500) }) }] };
      }
      const files = fs.existsSync(extractDir) ? fs.readdirSync(extractDir).sort() : [];
      return {
        content: [{
          type: "text",
          text: JSON.stringify({
            ok: run.conclusion === "success" && result.exit_code === 0,
            run_id: run.id, conclusion: run.conclusion, artifact_id: art.id,
            evidence_dir: path.relative(ctx.cwd, extractDir), files,
            result,
          }, null, 1),
        }],
      };
    },
  });
}
