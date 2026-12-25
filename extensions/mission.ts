// Aetherius ONE — Mission Control tool: regenerates the read-only dashboard snapshot from the
// registries + harness state, folds in live OpenCode Go usage meters when the key is present,
// and shows the page as an in-app panel. No writes to repo; output lives under .harness-state/dashboard/.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";

const USAGE_URL = "https://opencode.ai/inference/go/v1/usage";

export default function (pi: any) {
  pi.registerTool({
    name: "mission_control",
    description:
      "Generate and display the Aetherius ONE Mission Control dashboard (Mission Control / God's Eye snapshot): counts from registry/*.yaml (INF/PAT/CAP), harness task board + audit tail, and live OpenCode Go usage meters when OPENCODE_GO_API_KEY is in Keychain secrets. Writes .harness-state/dashboard/mission.html + mission.json and opens it as an in-app panel.",
    parameters: Type.Object({
      show: Type.Optional(Type.Boolean({ description: "Open the page as a panel (default true)" })),
    }),
    async execute(_id: string, _params: any, signal: AbortSignal, _u: any, ctx: any) {
      const workspace = ctx.cwd;
      const src = path.join(workspace, "repo");
      const stateRoot = path.join(workspace, ".harness-state");
      const outDir = path.join(stateRoot, "dashboard");
      fs.mkdirSync(outDir, { recursive: true });
      const usagePath = path.join(outDir, "usage.json");
      // 1) live Go usage meters (never prints the key)
      let usage: any = { note: "OPENCODE_GO_API_KEY not configured — usage snapshot skipped" };
      const key = process.env.OPENCODE_GO_API_KEY || "";
      if (key) {
        try {
          const r = await fetch(USAGE_URL, { headers: { Authorization: `Bearer ${key}`, "User-Agent": "pi-agent-gateway/1.0" }, signal });
          if (r.ok) usage = await r.json();
          else usage = { note: `usage meters unavailable (HTTP ${r.status})` };
        } catch (e: any) {
          usage = { note: `usage meters fetch failed: ${String(e?.message || e).slice(0, 120)}` };
        }
      }
      fs.writeFileSync(usagePath, JSON.stringify(usage));
      // 1b) live public sources (real endpoints; failures recorded, never replaced with fake data)
      const LIVE: Record<string, string> = {
        opencode_go_models: "https://opencode.ai/inference/go/v1/models",
        openrouter_models: "https://openrouter.ai/api/v1/models",
        github_user: "https://api.github.com/users/jayprophit",
      };
      const live: any = { schema: "live.sources/v1", collected_at: new Date().toISOString(), sources: {} };
      for (const [name, url] of Object.entries(LIVE)) {
        const t0 = Date.now();
        try {
          const r = await fetch(url, { headers: { "User-Agent": "pi-agent-gateway/1.0 (live data probe)", Accept: "application/json" }, signal });
          const rec: any = { url, http_status: r.status, ms: Date.now() - t0, ok: r.ok };
          if (r.ok) {
            const j: any = await r.json();
            const ids = (j.data || []).map((m: any) => String(m.id || ""));
            if (name === "opencode_go_models") { rec.models = ids.length; rec.deepseek = ids.filter((i: string) => i.includes("deepseek")); }
            else if (name === "openrouter_models") { rec.models = ids.length; rec.free_models = ids.filter((i: string) => i.endsWith(":free")).length; }
            else if (name === "github_user") { rec.login = j.login; rec.public_repos = j.public_repos; rec.followers = j.followers; }
          }
          live.sources[name] = rec;
        } catch (e: any) {
          live.sources[name] = { url, ok: false, error: String(e?.message || e).slice(0, 200), ms: Date.now() - t0 };
        }
      }
      live.all_ok = Object.values(live.sources).every((s: any) => s.ok);
      const livePath = path.join(outDir, "live_sources.json");
      fs.writeFileSync(livePath, JSON.stringify(live, null, 2));
      // 2) run the stdlib generator in-process via python -c
      const code =
        "import sys, json\n" +
        "sys.path.insert(0, " + JSON.stringify(src) + ")\n" +
        "from harness import dashboard\n" +
        "usage = json.load(open(" + JSON.stringify(usagePath) + "))\n" +
        "live = json.load(open(" + JSON.stringify(path.join(outDir, "live_sources.json")) + "))\n" +
        "res = dashboard.generate(" + JSON.stringify(src) + ", " + JSON.stringify(stateRoot) + ", " + JSON.stringify(path.join(outDir, "mission.html")) + ", usage=usage, live=live)\n" +
        "print(json.dumps(res))\n";
      try {
        const r: any = await pi.exec("python3", ["-W", "ignore", "-c", code], { signal });
        const stdout = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
        const lines = String(stdout).trim().split("\n");
        const res = JSON.parse(lines[lines.length - 1]);
        const snap = JSON.parse(fs.readFileSync(res.snapshot, "utf8"));
        const html = fs.readFileSync(res.html, "utf8");
        let shown = false;
        if (_params?.show !== false && ctx.ui && typeof ctx.ui.panel === "function") {
          try { await ctx.ui.panel({ html, title: "Aetherius ONE — Mission Control", placement: "sheet" }); shown = true; } catch {}
        }
        return {
          content: [{
            type: "text",
            text: JSON.stringify({
              generated: res.html, bytes: res.bytes, panel_shown: shown,
              registries: snap.registries,
              harness: { tasks: snap.harness.tasks, status: snap.harness.status, audit_events: snap.harness.audit_events },
              usage: snap.gods_eye_usage && snap.gods_eye_usage.usage ? snap.gods_eye_usage.usage : snap.gods_eye_usage,
              live_sources: live.sources,
            }, null, 2),
          }],
        };
      } catch (e: any) {
        return { content: [{ type: "text", text: `mission_control failed: ${e?.message || e}` }] };
      }
    },
  });
}
