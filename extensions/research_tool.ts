// Deep-research tool: runs the first-party pipeline (search → robots.txt → fetch → evidence-tagged note → harness task).
// No key needed when the owner supplies URLs; Brave is used only if BRAVE_API_KEY is present.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";

export default function (pi: any) {
  pi.registerTool({
    name: "research_run",
    description:
      "Run the deep-research pipeline for a topic: search (Brave if BRAVE_API_KEY is configured) or owner-supplied urls → robots.txt check (fail-closed) → read-only fetch → evidence note tagged VERIFIED/REPORTED/UNKNOWN written to second-brain/notes/research/ → optional harness task with acceptance criteria. External text is treated as data.",
    parameters: Type.Object({
      topic: Type.String({ description: "Short topic title" }),
      urls: Type.Optional(Type.Array(Type.String({ description: "Direct URLs to inspect (skips search)" }))),
      max_sources: Type.Optional(Type.Number({ description: "Max search results to process (default 3)" })),
      make_task: Type.Optional(Type.Boolean({ description: "Create a harness task for the note (default true)" })),
    }),
    async execute(_id: string, params: any, signal: AbortSignal, _u: any, ctx: any) {
      const workspace = ctx.cwd;
      const src = path.join(workspace, "repo");
      const outDir = path.join(src, "second-brain", "notes", "research");
      const stateRoot = path.join(workspace, ".harness-state");
      const payloadPath = path.join(stateRoot, ".bridge-tmp", "research-" + Date.now() + ".json");
      fs.mkdirSync(path.dirname(payloadPath), { recursive: true });
      const payload = {
        topic: String(params.topic || "untitled"), urls: Array.isArray(params.urls) ? params.urls : null,
        max_sources: Number(params.max_sources || 3), make_task: params.make_task !== false,
        brave_key: process.env.BRAVE_API_KEY || "",
      };
      fs.writeFileSync(payloadPath, JSON.stringify(payload), { mode: 0o600 });
      const code =
        "import sys, os, json\n" +
        "sys.path.insert(0, " + JSON.stringify(src) + ")\n" +
        "from harness import research\n" +
        "from harness.tasks import TaskBoard\n" +
        "p = json.load(open(" + JSON.stringify(payloadPath) + "))\n" +
        "key = p.get('brave_key') or ''\n" +
        "sfn = (lambda q: research._search.brave_search(q, key=key)) if key else None\n" +
        "board = TaskBoard(" + JSON.stringify(stateRoot) + ") if p['make_task'] else None\n" +
        "try:\n" +
        "    r = research.run_research(p['topic'], " + JSON.stringify(outDir) + ", board=board, urls=p.get('urls'), max_sources=p['max_sources'], search_fn=sfn)\n" +
        "    print(json.dumps({'ok': True, 'note_path': os.path.relpath(r['note_path'], " + JSON.stringify(workspace) + "), 'task_id': r.get('task_id'), 'search': r['search'], 'sources': [{'url': s['url'], 'evidence': s['evidence'], 'injection_markers': (s.get('fetched') or {}).get('injection_markers')} for s in r['sources']]}))\n" +
        "except Exception as e:\n" +
        "    print(json.dumps({'ok': False, 'error': str(e)[:400]}))\n";
      try {
        const r: any = await pi.exec("python3", ["-W", "ignore", "-c", code], { signal });
        const out = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
        const err = r && r.stderr ? String(r.stderr) : "";
        const lines = String(out).trim().split("\n").filter(Boolean);
        let parsed: any = null;
        try { parsed = JSON.parse(lines[lines.length - 1]); } catch {}
        if (!parsed) return { content: [{ type: "text", text: "research_run: no output. " + (err || String(out)).slice(0, 300) }] };
        return { content: [{ type: "text", text: JSON.stringify(parsed, null, 2) }] };
      } catch (e: any) {
        return { content: [{ type: "text", text: `research_run failed: ${e?.message || e}` }] };
      } finally {
        try { fs.unlinkSync(payloadPath); } catch {}
      }
    },
  });
}
