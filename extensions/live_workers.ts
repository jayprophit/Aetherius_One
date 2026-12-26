// Stage 63 production worker gateway (S60-F008 activation).
// Uses the authorised OpenCode Go subscription key from the Pi extension environment,
// runs bounded concurrent inference for distinct engineering assignments, and persists
// EVERY completed response through tools/production_worker.py -> go_task_save BEFORE
// returning summaries.  Raw responses are validated/sanitised in the Python store.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";

const ENDPOINT = "https://opencode.ai/inference/go/openai/v1/chat/completions";
const ALLOWED_MODELS = new Set(["glm-5.3-flash", "glm-5.3", "glm-5.3-fast", "deepseek-v4.1-flash", "deepseek-v4-pro"]);
const DEFAULT_MODEL = "glm-5.3-flash";
const REQUIRED_TASK = [
  "worker_id", "task_id", "parent_task_id", "batch_id", "repository", "base_commit",
  "scope", "instruction", "context", "acceptance_criteria", "tool_permissions",
  "resource_budget", "evidence_requirements", "provider",
];
const ALLOWED_TASK = new Set([...REQUIRED_TASK, "session_id", "lead_id", "model"]);

function buildPrompt(t: any): string {
  const criteria = (t.acceptance_criteria || []).map((c: string) => `- ${c}`).join("\n");
  const evidence = (t.evidence_requirements || []).map((e: string) => `- ${e}`).join("\n");
  return (
    "You are a bounded Aetherius ONE production worker. Produce a concrete, " +
    "repository-grounded engineering deliverable for the assigned scope. Do not claim " +
    "tests were run; mark uncertainty explicitly. Never output credentials or private reasoning.\n\n" +
    `Worker: ${t.worker_id}\nTask: ${t.task_id}\nParent: ${t.parent_task_id}\n` +
    `Repository: ${t.repository} @ ${t.base_commit}\nScope: ${t.scope}\n\n` +
    `Instruction:\n${t.instruction}\n\nAcceptance criteria:\n${criteria}\n\n` +
    `Evidence requirements:\n${evidence}\n\nAuthorised context:\n${t.context}`
  );
}

function prevalidate(tasks: any[]) {
  if (!Array.isArray(tasks) || tasks.length < 1 || tasks.length > 8) throw new Error("tasks must be 1..8");
  const ids = new Set<string>();
  const workers = new Set<string>();
  for (const t of tasks) {
    if (!t || typeof t !== "object" || Array.isArray(t)) throw new Error("task must be object");
    for (const key of Object.keys(t)) if (!ALLOWED_TASK.has(key)) throw new Error("unexpected task field " + key);
    for (const key of REQUIRED_TASK) if (!(key in t)) throw new Error("missing task field " + key);
    if (!t.model || t.model === "auto") t.model = DEFAULT_MODEL;
    for (const key of ["worker_id", "task_id", "parent_task_id", "batch_id"]) {
      if (typeof t[key] !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(t[key])) throw new Error("invalid " + key);
    }
    if (t.provider !== "opencode-go") throw new Error("provider must be opencode-go");
    if (!ALLOWED_MODELS.has(t.model) && t.model !== process.env.OPENCODE_GO_MODEL && t.model !== process.env.OPENCODE_GO_ADVANCED_MODEL) throw new Error("model not authorised");
    if (ids.has(t.task_id)) throw new Error("duplicate task_id " + t.task_id);
    if (workers.has(t.worker_id)) throw new Error("duplicate worker_id " + t.worker_id);
    ids.add(t.task_id);
    workers.add(t.worker_id);
    if (!t.resource_budget || typeof t.resource_budget !== "object") throw new Error("resource_budget required");
    const mt = t.resource_budget.max_tokens;
    if (!Number.isInteger(mt) || mt < 1 || mt > 4096) throw new Error("max_tokens must be 1..4096");
    if (typeof t.instruction !== "string" || t.instruction.length > 8000) throw new Error("instruction too long or invalid");
    if (typeof t.context !== "string" || t.context.length > 20000) throw new Error("context too long or invalid");
    if (!Array.isArray(t.acceptance_criteria) || !t.acceptance_criteria.length) throw new Error("acceptance_criteria required");
    if (!Array.isArray(t.evidence_requirements) || !t.evidence_requirements.length) throw new Error("evidence_requirements required");
    if (!Array.isArray(t.tool_permissions) || !t.tool_permissions.length) throw new Error("tool_permissions required");
  }
}

export default function (pi: any) {
  pi.registerTool({
    name: "live_workers_run",
    description:
      "Run bounded concurrent OpenCode Go production worker tasks. Every completed response is validated and durably persisted through tools/production_worker.py (go_task_save) BEFORE summaries return. Never returns credentials or raw provider reasoning.",
    parameters: Type.Object({
      repo_dir: Type.Optional(Type.String({ description: "Repository directory relative to workspace (default .)" })),
      store_dir: Type.String({ description: "Durable result store directory (relative to repo or workspace; must stay inside workspace)" }),
      concurrency: Type.Optional(Type.Number({ description: "Bounded concurrent tasks 1..4 (default 4)" })),
      interrupt_after_first_persist: Type.Optional(Type.Boolean({ description: "Qualification only: abort the session immediately after the first real response is durably persisted (recover from a fresh process)" })),
      abrupt_exit_after_first_persist: Type.Optional(Type.Boolean({ description: "Qualification only: persist the first real response in a child that calls os._exit(23) before returning any summary; recover from a fresh process" })),
      tasks: Type.Array(Type.Any(), { description: "Production task assignments (max 8, distinct worker/task IDs)" }),
    }),
    async execute(_id: string, params: any, signal: AbortSignal, _u: any, ctx: any) {
      const key = process.env.OPENCODE_GO_API_KEY || "";
      if (!key) {
        return { content: [{ type: "text", text: JSON.stringify({ ok: false, error: "OPENCODE_GO_API_KEY unavailable in this extension environment" }) }] };
      }
      const workspace = ctx.cwd;
      const repoRoot = path.resolve(workspace, params.repo_dir || ".");
      const relRepo = path.relative(workspace, repoRoot);
      if (relRepo.startsWith("..") || path.isAbsolute(relRepo)) throw new Error("repo_dir escapes workspace");
      const storeDir = path.resolve(repoRoot, params.store_dir || ".harness-state/worker-results-prod");
      const relStore = path.relative(workspace, storeDir);
      if (relStore.startsWith("..") || path.isAbsolute(relStore)) throw new Error("store_dir escapes workspace");
      const script = path.join(repoRoot, "tools", "production_worker.py");
      if (!fs.existsSync(script)) throw new Error("production_worker.py not found in repo_dir");
      const tasks = params.tasks;
      prevalidate(tasks);
      const concurrency = Number.isInteger(params.concurrency) && params.concurrency >= 1 && params.concurrency <= 4 ? params.concurrency : 4;
      const tempDir = path.join(workspace, ".harness-state", "live-worker-payloads");
      fs.mkdirSync(tempDir, { recursive: true, mode: 0o700 });
      const abort = new AbortController();
      if (signal) {
        if (signal.aborted) abort.abort();
        else signal.addEventListener("abort", () => abort.abort(), { once: true });
      }
      let firstPersisted = false;
      let interrupted = false;
      let abruptExit = false;
      let abruptTriggered = false;
      const persisted: any[] = [];
      const errors: any[] = [];
      const concurrencyWindow = { started_ms: Date.now(), max_active: 0, active: 0 };

      const runOne = async (t: any) => {
        const startedEpoch = Date.now() / 1000;
        const headers: Record<string, string> = {
          Authorization: "Bearer " + key,
          "Content-Type": "application/json",
          Accept: "application/json",
          "x-opencode-session": t.session_id || `stage63-${t.worker_id}-${t.task_id}`,
          "User-Agent": "pi-agent-gateway/1.0",
        };
        const prompt = buildPrompt(t);
        const res = await fetch(ENDPOINT, {
          method: "POST",
          headers,
          body: JSON.stringify({
            model: t.model,
            messages: [{ role: "user", content: prompt }],
            max_tokens: t.resource_budget.max_tokens,
            temperature: 0,
          }),
          signal: abort.signal,
        });
        const endedEpoch = Date.now() / 1000;
        const rawText = await res.text();
        let body: any = null;
        try { body = JSON.parse(rawText); } catch { body = { raw_head: rawText.slice(0, 1000) }; }
        const response = Object.assign(
          { http_status: res.status, provider: "opencode-go" },
          body && typeof body === "object" && !Array.isArray(body) ? body : { body: body }
        );
        const payloadPath = path.join(tempDir, `save-${Date.now()}-${process.pid || 0}-${Math.random().toString(16).slice(2)}.json`);
        const payload = {
          store_dir: storeDir,
          task: t,
          response,
          started_at_epoch: startedEpoch,
          completed_at_epoch: endedEpoch,
        };
        fs.writeFileSync(payloadPath, JSON.stringify(payload), { mode: 0o600 });
        try { fs.chmodSync(payloadPath, 0o600); } catch {}
        const useAbrupt = !!params.abrupt_exit_after_first_persist && !abruptTriggered;
        if (useAbrupt) abruptTriggered = true;
        try {
          const verb = useAbrupt ? "abrupt-save-response" : "save-response";
          const r: any = await pi.exec("python3", [script, verb, payloadPath], { signal: abort.signal });
          if (useAbrupt) throw new Error("ABRUPT_PROCESS_EXIT: child did not terminate abruptly");
          const stdout = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
          const lines = String(stdout).trim().split("\n").filter(Boolean);
          let out: any = null;
          try { out = JSON.parse(lines[lines.length - 1]); } catch { out = { ok: false, error: "unparseable persistence output: " + String(stdout).slice(0, 200) }; }
          if (!out.ok) throw new Error(out.error || "go_task_save failed");
          return out.summary;
        } catch (e: any) {
          if (useAbrupt) throw new Error("ABRUPT_PROCESS_EXIT: " + String(e?.message || e).slice(0, 180));
          throw e;
        } finally {
          try { fs.rmSync(payloadPath, { force: true }); } catch {}
        }
      };

      let next = 0;
      const runner = async () => {
        while (!interrupted && next < tasks.length) {
          const task = tasks[next++];
          concurrencyWindow.active++;
          concurrencyWindow.max_active = Math.max(concurrencyWindow.max_active, concurrencyWindow.active);
          try {
            const summary = await runOne(task);
            persisted.push(summary);
            if (params.interrupt_after_first_persist && !firstPersisted) {
              firstPersisted = true;
              interrupted = true;
              abort.abort();
              return;
            }
          } catch (e: any) {
            const msg = String(e?.message || e);
            if (msg.includes("ABRUPT_PROCESS_EXIT")) {
              abruptExit = true;
              interrupted = true;
              abort.abort();
              return;
            }
            if (e?.name === "AbortError" || abort.signal.aborted) {
              if (!interrupted) errors.push({ task_id: task.task_id, error: "aborted: " + msg.slice(0, 200) });
            } else {
              errors.push({ task_id: task.task_id, error: msg.slice(0, 300) });
            }
          } finally {
            concurrencyWindow.active--;
          }
        }
      };
      await Promise.all(Array.from({ length: Math.min(concurrency, tasks.length) }, () => runner()));
      concurrencyWindow.started_ms = Date.now() - concurrencyWindow.started_ms;
      if (interrupted) {
        return {
          content: [{
            type: "text",
            text: JSON.stringify(abruptExit ? {
              ok: false,
              abrupt_process_exit: true,
              exit_code: 23,
              note: "Persistence child saved the completed response then called os._exit(23) before returning any summary. Recover from a fresh process with tools/production_worker.py recover; do not treat absence of summary as absence of persistence.",
              store_dir: storeDir,
              task_id_attempted: tasks[0].task_id,
              summary_returned: false,
            } : {
              ok: false,
              interrupted: true,
              note: "Simulated production session interruption after durable persistence; no final worker summary returned. Recover from a fresh process with tools/production_worker.py recover.",
              store_dir: storeDir,
              persisted_before_interrupt: persisted.length,
              persisted_task_ids: persisted.map((s: any) => s.task_id),
              persisted_output_digests: persisted.map((s: any) => s.output_digest),
            }, null, 1),
          }],
        };
      }
      return {
        content: [{
          type: "text",
          text: JSON.stringify({
            ok: errors.length === 0 && persisted.length === tasks.length,
            batch_id: tasks[0].batch_id,
            tasks_submitted: tasks.length,
            tasks_persisted: persisted.length,
            max_active: concurrencyWindow.max_active,
            span_ms: concurrencyWindow.started_ms,
            errors,
            summaries: persisted,
            store_dir: storeDir,
          }, null, 1),
        }],
      };
    },
  });
  pi.registerTool({
    name: "live_implementation_run",
    description:
      "Stage 65 live AI-driven closed-loop implementation: copies a target repository into an isolated workspace, drives OpenCode Go model JSON tool requests through the validated ImplementationExecutor (no shell tool), runs approved unittest targets in a credential-stripped child process, persists every operation/result, and returns an independent-review-required package.",
    parameters: Type.Object({
      repo_dir: Type.String({ description: "Target repository directory relative to workspace" }),
      bridge_repo_dir: Type.Optional(Type.String({ description: "Aetherius_One repo dir containing tools/live_implementation_cli.py (default repo_dir)" })),
      work_dir: Type.String({ description: "Isolated fresh copy directory relative to workspace" }),
      store_dir: Type.String({ description: "Durable result store directory relative to workspace" }),
      task: Type.Any({ description: "Production task assignment with authorised_paths and tool_permissions" }),
      max_steps: Type.Optional(Type.Number({ description: "1..20 model/tool steps (default 12)" })),
      max_tool_calls: Type.Optional(Type.Number({ description: "1..40 validated tool calls (default 20)" })),
      max_tokens: Type.Optional(Type.Number({ description: "Per model-step max tokens (default 1600)" })),
    }),
    async execute(_id: string, params: any, signal: AbortSignal, _u: any, ctx: any) {
      const key = process.env.OPENCODE_GO_API_KEY || "";
      if (!key) return { content: [{ type: "text", text: JSON.stringify({ ok: false, error: "OPENCODE_GO_API_KEY unavailable" }) }] };
      const workspace = ctx.cwd;
      const repoRoot = path.resolve(workspace, params.repo_dir);
      const bridgeRoot = path.resolve(workspace, params.bridge_repo_dir || params.repo_dir);
      const workRoot = path.resolve(workspace, params.work_dir);
      const storeDir = path.resolve(workspace, params.store_dir);
      for (const [name, p] of [["repo_dir", repoRoot], ["bridge_repo_dir", bridgeRoot], ["work_dir", workRoot], ["store_dir", storeDir]] as any) {
        const rel = path.relative(workspace, p);
        if (rel.startsWith("..") || path.isAbsolute(rel)) throw new Error(name + " escapes workspace");
      }
      const cli = path.join(bridgeRoot, "tools", "live_implementation_cli.py");
      if (!fs.existsSync(cli)) throw new Error("live_implementation_cli.py not found");
      const task = params.task;
      if (!task || typeof task !== "object" || typeof task.task_id !== "string" || typeof task.worker_id !== "string") throw new Error("valid task object required");
      const safeTaskId = task.task_id.replace(/[^A-Za-z0-9._-]/g, "");
      if (!safeTaskId || safeTaskId.length > 120) throw new Error("invalid task_id");
      const maxSteps = Number.isInteger(params.max_steps) && params.max_steps >= 1 && params.max_steps <= 20 ? params.max_steps : 12;
      const maxToolCalls = Number.isInteger(params.max_tool_calls) && params.max_tool_calls >= 1 && params.max_tool_calls <= 40 ? params.max_tool_calls : 20;
      const maxTokens = Number.isInteger(params.max_tokens) && params.max_tokens >= 128 && params.max_tokens <= 4096 ? params.max_tokens : 1600;
      const model = !task.model || task.model === "auto" ? "glm-5.3-flash" : task.model;
      if (!["glm-5.3-flash", "glm-5.3", "glm-5.3-fast", "deepseek-v4.1-flash", "deepseek-v4-pro"].includes(model)) throw new Error("model not authorised");
      const statePath = path.join(storeDir, "executor_state", safeTaskId + ".json");
      const tmpDir = path.join(workspace, ".harness-state", "live-implementation-payloads");
      const sandboxHome = path.join(workspace, ".harness-state", "implementation-sandbox-home");
      fs.mkdirSync(tmpDir, { recursive: true, mode: 0o700 });
      fs.mkdirSync(sandboxHome, { recursive: true, mode: 0o700 });
      fs.mkdirSync(path.dirname(statePath), { recursive: true, mode: 0o700 });
      const abort = new AbortController();
      if (signal) { if (signal.aborted) abort.abort(); else signal.addEventListener("abort", () => abort.abort(), { once: true }); }
      let tmpCounter = 0;
      const tempJson = (obj: any) => {
        const p = path.join(tmpDir, `p-${Date.now()}-${tmpCounter++}.json`);
        fs.writeFileSync(p, JSON.stringify(obj), { mode: 0o600 });
        try { fs.chmodSync(p, 0o600); } catch {}
        return p;
      };
      const execJson = async (args: string[]) => {
        const p = tempJson(args[1] === "prepare" ? args[2] : args[2]);
        return p;
      };
      const callCli = async (argv: string[], payloadObj: any, keepPayload = false) => {
        const payloadPath = tempJson(payloadObj);
        try {
          const finalArgs = argv.map((x) => (x === "__PAYLOAD__" ? payloadPath : x));
          const r: any = await pi.exec("python3", [cli, ...finalArgs], { signal: abort.signal });
          const stdout = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
          const lines = String(stdout).trim().split("\n").filter(Boolean);
          let out: any;
          try { out = JSON.parse(lines[lines.length - 1]); } catch { out = { ok: false, error: "unparseable CLI output: " + String(stdout).slice(0, 300) }; }
          return { out, payloadPath };
        } catch (e: any) {
          return { out: { ok: false, error: "CLI failure: " + String(e?.message || e).slice(0, 300) }, payloadPath };
        } finally {
          if (!keepPayload) { try { fs.rmSync(payloadPath, { force: true }); } catch {} }
        }
      };
      const runApprovedTests = async (target: string) => {
        if (typeof target !== "string" || !/^[A-Za-z0-9_.@+/-]+$/.test(target) || target.includes("..")) {
          return { ok: false, exit_code: 2, output_tail: "invalid test target" };
        }
        try {
          const r: any = await pi.exec("python3", [cli, "run-test", workRoot, target, sandboxHome], { signal: abort.signal });
          const stdout = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
          const lines = String(stdout).trim().split("\n").filter(Boolean);
          const parsed = JSON.parse(lines[lines.length - 1] || "{}");
          return parsed && typeof parsed === "object" ? parsed : { ok: false, exit_code: 2, output_tail: "invalid test runner output" };
        } catch (e: any) {
          return { ok: false, exit_code: 2, output_tail: "test runner failed: " + String(e?.message || e).slice(0, 200) };
        }
      };

      let prepared: any;
      try {
        prepared = await callCli(["prepare", "__PAYLOAD__"], {
          workspace_root: workspace, repo_dir: repoRoot, work_root: workRoot,
          store_dir: storeDir, state_path: statePath, task: { ...task, model },
          max_steps: maxSteps, max_tool_calls: maxToolCalls,
        });
      } catch (e: any) { return { content: [{ type: "text", text: JSON.stringify({ ok: false, error: String(e?.message || e).slice(0, 300) }) }] }; }
      if (!prepared.out.ok) return { content: [{ type: "text", text: JSON.stringify({ ok: false, stage: "prepare", error: prepared.out.error }) }] };
      let context = prepared.out.context;
      let lastObservation: any = null;
      let finalView: any = null;
      let calls = 0;
      let usageTotals = { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 };
      const systemPrompt = "You are a bounded Aetherius ONE implementation worker in a closed loop. You may only request validated tools; there is no shell tool. Return ONLY one JSON object, no markdown fences. Tool action schema: {\"action\":\"tool\",\"worker_id\":\"<worker_id>\",\"task_id\":\"<task_id>\",\"tool\":\"<tool>\",\"args\":{...}}. Allowed tools: list_dir {path}, read_file {path}, search_text {query,path?}, propose_patch {path,find,replace}, apply_patch {path,find,replace}, write_file {path,content}, run_tests {target}, request_review {summary,evidence}. Finish schema: {\"action\":\"finish\",\"worker_id\":\"<worker_id>\",\"task_id\":\"<task_id>\",\"summary\":\"...\"}. Inspect first; keep patches minimal; after any file change you MUST run an approved test under tests/ and fix failures before finish. Do not claim tests ran unless the tool observed it. Never output credentials or private reasoning.";
      for (let step = 1; step <= maxSteps; step++) {
        if (abort.signal.aborted) break;
        const ctxLatest = context && Array.isArray(context.latest_observation) && context.latest_observation.length ? context.latest_observation[0] : null;
        const needLast = lastObservation && JSON.stringify(lastObservation) !== JSON.stringify(ctxLatest);
        const userPrompt = "Step " + step + "/" + maxSteps + ". Task context JSON:\n" + JSON.stringify(context, null, 1) +
          (needLast ? "\n\nLast tool/kernel observation JSON:\n" + JSON.stringify(lastObservation) : "") +
          "\n\nReturn exactly one next JSON action.";
        calls++;
        let content = "";
        try {
          const res = await fetch(ENDPOINT, {
            method: "POST",
            headers: { Authorization: "Bearer " + key, "Content-Type": "application/json", Accept: "application/json",
                       "x-opencode-session": "stage65-" + task.worker_id + "-" + task.task_id, "User-Agent": "pi-agent-gateway/1.0" },
            body: JSON.stringify({ model, messages: [{ role: "system", content: systemPrompt }, { role: "user", content: userPrompt }], max_tokens: maxTokens, temperature: 0 }),
            signal: abort.signal,
          });
          const rawText = await res.text();
          let body: any = null;
          try { body = JSON.parse(rawText); } catch { body = null; }
          if (!res.ok || !body || !body.choices) {
            lastObservation = { ok: false, error: "provider response invalid HTTP " + res.status };
            continue;
          }
          const u = body.usage || {};
          usageTotals.prompt_tokens += Number(u.prompt_tokens || 0);
          usageTotals.completion_tokens += Number(u.completion_tokens || 0);
          usageTotals.total_tokens += Number(u.total_tokens || 0);
          content = String((body.choices[0] && body.choices[0].message && body.choices[0].message.content) || "").trim();
        } catch (e: any) {
          if (abort.signal.aborted) break;
          lastObservation = { ok: false, error: "model request failed: " + String(e?.message || e).slice(0, 200) };
          continue;
        }
        let parsed: any = null;
        try {
          const start = content.indexOf("{"); const end = content.lastIndexOf("}");
          if (start >= 0 && end > start) parsed = JSON.parse(content.slice(start, end + 1));
        } catch { parsed = null; }
        if (!parsed || typeof parsed !== "object") {
          lastObservation = { ok: false, error: "model did not return one valid JSON action" };
          continue;
        }
        if (parsed.worker_id !== task.worker_id || parsed.task_id !== task.task_id) {
          lastObservation = { ok: false, error: "action identity does not match task" };
          continue;
        }
        if (parsed.action === "finish") {
          const finished = await callCli(["finish", statePath, "__PAYLOAD__"], { summary: parsed.summary, step });
          if (!finished.out.ok) { lastObservation = { ok: false, error: finished.out.error }; continue; }
          finalView = finished.out.summary;
          break;
        }
        if (parsed.action !== "tool") { lastObservation = { ok: false, error: "unsupported action" }; continue; }
        const actionObj = { worker_id: parsed.worker_id, task_id: parsed.task_id, action: "tool", tool: parsed.tool, args: parsed.args };
        const validated = await callCli(["validate-tool", statePath, "__PAYLOAD__"], actionObj);
        if (!validated.out.ok) { lastObservation = { ok: false, error: validated.out.error }; continue; }
        if (validated.out.needs_test) {
          const testResult = await runApprovedTests(validated.out.target);
          actionObj.args = actionObj.args || {};
          (actionObj as any).test_result = testResult;
        }
        const applied = await callCli(["apply-tool", statePath, "__PAYLOAD__"], actionObj);
        if (!applied.out.ok) { lastObservation = { ok: false, error: applied.out.error }; continue; }
        context = applied.out.context;
        lastObservation = applied.out.observation;
      }
      if (!finalView) {
        return { content: [{ type: "text", text: JSON.stringify({ ok: false, completed: false, reason: abort.signal.aborted ? "aborted" : "step_or_finish_budget_exhausted", steps: calls, store_state: statePath, work_root: workRoot, usage: usageTotals }) }] };
      }
      return { content: [{ type: "text", text: JSON.stringify({
        ok: true, completed: true, model, model_calls: calls, usage: usageTotals,
        work_root: workRoot, state_path: statePath,
        changed_files: finalView.executor && finalView.executor.changed_files,
        tests: finalView.executor && finalView.executor.test_runs,
        tool_calls: finalView.executor && finalView.executor.tool_calls,
        output_digest: finalView.output_digest, validation_status: finalView.validation_status,
        published: finalView.published, independent_review_required: true, auto_merge: false,
        summary: finalView,
      }) }] };
    },
  });

}
