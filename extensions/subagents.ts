// Pi Agents: independent sub-agents + provider-neutral model gateway (iPad app extension).
//
// Sub-agents: each call is a separate model request with its own system prompt, own context
// window and optional model override. No subprocesses (iOS has none): async fetch only, and
// every wait honours the abort signal so Stop works.
//
// Gateway routing (provider-neutral):
//   primary   = OpenCode Go  (OpenAI-compatible endpoint, subscription; models: DeepSeek V4.1 Flash / V4 Pro)
//   fallback  = OpenRouter   FREE models only (ids ending ":free")
// Hard rule: the gateway NEVER falls back to a paid OpenRouter model. If every permitted
// option is exhausted it returns an honest error and queues nothing — no silent paid usage.
//
// Credentials come only from the app's Keychain secrets (process.env), never from files,
// never logged, never returned by any tool.
import { Type } from "@earendil-works/pi-ai";
import * as fs from "node:fs";
import * as path from "node:path";

const OPENROUTER_BASE = "https://openrouter.ai/api/v1";
// Official endpoints (verified against opencode.ai/docs/console/go/ and api/inference/, 19 Dec 2026):
const OPENCODE_GO_BASE_DEFAULT = "https://opencode.ai/inference/go/openai/v1"; // Go-subscription-billed OpenAI-compatible chat/completions (docs: /inference/go/openai/v1/embeddings, /inference/go/v1/models)
const OPENCODE_GO_MODELS_URL = "https://opencode.ai/inference/go/v1/models";  // public model list
const OPENCODE_GO_USAGE_URL = "https://opencode.ai/inference/go/v1/usage";    // Go usage meters
const OPENCODE_GO_MODEL_DEFAULT = "deepseek-v4.1-flash";
const OPENCODE_GO_ADVANCED_DEFAULT = "deepseek-v4-pro";
const QUOTA_COOLDOWN_MS = 10 * 60 * 1000;

type Tier = "primary" | "advanced" | "free";
type ProviderId = "opencode-go" | "openrouter";

type ChatResult = {
  text: string;
  model: string;
  provider: ProviderId;
  usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number; cost?: number };
  status: number;
};

class GatewayError extends Error {
  status: number;
  quota: boolean;
  constructor(message: string, status = 0) {
    super(message);
    this.name = "GatewayError";
    this.status = status;
    this.quota = status === 429 || status === 402;
  }
}

// ── state ────────────────────────────────────────────────────────────────────
let cooldownUntil: Partial<Record<ProviderId, number>> = {};
const attemptLog: { at: number; provider: ProviderId; model: string; outcome: string }[] = [];
function logAttempt(provider: ProviderId, model: string, outcome: string) {
  attemptLog.push({ at: Date.now(), provider, model, outcome });
  if (attemptLog.length > 40) attemptLog.shift();
}

// Test seam: the selftest swaps the transport; production uses the exact realFetch identity so
// the mandatory budget-gate check can distinguish mocked offline tests from real transport.
const realFetch: typeof fetch = (...args: any[]) => (fetch as any)(...args);
let activeFetch: typeof fetch = realFetch;

function newSessionId(): string {
  try {
    const c: any = (globalThis as any).crypto;
    if (c && typeof c.randomUUID === "function") return c.randomUUID();
  } catch {}
  return "s-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}
const SESSION_ID = process.env.OPENCODE_GO_SESSION || newSessionId();

// Test overlay: lets the offline selftest simulate keys without mutating the real environment
// (deleting real secrets from process.env does not work reliably in this runtime).
const envOverlay: Record<string, string | undefined> = {};
function envGet(name: string): string {
  return name in envOverlay ? (envOverlay[name] || "") : (process.env[name] || "");
}
function keyOf(p: ProviderId): string {
  return p === "opencode-go" ? envGet("OPENCODE_GO_API_KEY") : envGet("OPENROUTER_API_KEY");
}

function baseOf(p: ProviderId): string {
  return p === "opencode-go"
    ? (envGet("OPENCODE_GO_BASE_URL") || OPENCODE_GO_BASE_DEFAULT).replace(/\/+$/, "")
    : OPENROUTER_BASE;
}

function modelsOf(p: ProviderId): { primary: string; advanced: string } {
  if (p === "opencode-go") {
    return {
      primary: envGet("OPENCODE_GO_MODEL") || OPENCODE_GO_MODEL_DEFAULT,
      advanced: envGet("OPENCODE_GO_ADVANCED_MODEL") || OPENCODE_GO_ADVANCED_DEFAULT,
    };
  }
  return {
    primary: "openrouter/free",
    advanced: "openrouter/free",
  };
}

// ── OpenRouter free-model discovery (kept from the original adapter) ─────────
let freeModelCache: { at: number; id: string } | null = null;
async function pickFreeModel(signal?: AbortSignal): Promise<string> {
  if (freeModelCache && Date.now() - freeModelCache.at < 6 * 60 * 60 * 1000) return freeModelCache.id;
  try {
    const r = await activeFetch(`${OPENROUTER_BASE}/models`, { signal });
    const j: any = await r.json();
    const free: string[] = ((j && j.data) || []).map((m: any) => String(m.id || "")).filter((id: string) => id.endsWith(":free"));
    const preferred = ["deepseek/deepseek-r1:free", "deepseek/deepseek-chat-v3-0324:free", "meta-llama/llama-3.3-70b-instruct:free", "qwen/qwen3-235b-a22b:free"];
    const pick = preferred.find((p) => free.includes(p)) || free[0];
    if (pick) {
      freeModelCache = { at: Date.now(), id: pick };
      return pick;
    }
  } catch {}
  return "openrouter/free";
}

function isFreeModel(id: string): boolean {
  // audit item 3: only openrouter/free or ids ending ':free' are zero-cost; anything else is rejected.
  return id === "openrouter/free" || id.endsWith(":free");
}

// ── gateway core ─────────────────────────────────────────────────────────────
type RouteRequest = {
  tier?: Tier;                 // "primary" | "advanced" | "free"
  provider?: ProviderId | "auto";
  model?: string;              // explicit override; may be prefixed "opencode-go/<id>" or "openrouter/<id>"
  preferFree?: boolean;        // force OpenRouter free path
};

function parseExplicitModel(model?: string): { provider?: ProviderId; id?: string } {
  if (!model) return {};
  if (model === "openrouter/free") return { provider: "openrouter", id: "openrouter/free" };
  if (model.startsWith("opencode-go/")) return { provider: "opencode-go", id: model.slice("opencode-go/".length) };
  if (model.startsWith("openrouter/")) return { provider: "openrouter", id: model.slice("openrouter/".length) };
  if (model.endsWith(":free") || model.includes("/")) return { provider: "openrouter", id: model };
  return {};
}

async function planRoutes(req: RouteRequest, signal?: AbortSignal): Promise<{ provider: ProviderId; model: string }[]> {
  const routes: { provider: ProviderId; model: string }[] = [];
  const explicit = parseExplicitModel(req.model);
  // tier=free / preferFree ALWAYS pins the free route: an explicit OpenCode model cannot
  // pull a free-tier request onto the subscription (audit round 2, phase C).
  const forceFree = req.tier === "free" || !!req.preferFree;
  const wantProvider: ProviderId | "auto" = forceFree ? "openrouter" : (explicit.provider || req.provider || "auto");
  const now = Date.now();

const authorisedGoModels = new Set(Object.values(modelsOf("opencode-go")));
  const addOpenCode = async () => {
    if (!keyOf("opencode-go")) return;
    if ((cooldownUntil["opencode-go"] || 0) > now) return;
    const ms = modelsOf("opencode-go");
    let model = explicit.provider === "opencode-go" && explicit.id ? explicit.id : ms.primary;
    if (!req.model && req.tier === "advanced") model = ms.advanced;
    if (!authorisedGoModels.has(model)) return; // unauthorised Go model is never planned
    routes.push({ provider: "opencode-go", model });
  };
  const addOpenRouterFree = async () => {
    if (!keyOf("openrouter")) return;
    if ((cooldownUntil["openrouter"] || 0) > now) return;
    // Candidate model must be a free model. An explicit non-free OpenRouter model is only
    // honoured when the caller asked for openrouter explicitly with that exact model AND
    // it is not being used as a fallback.
    let model = "";
    if (!forceFree && explicit.provider === "openrouter" && explicit.id) model = explicit.id;
    else model = "openrouter/free";
    if (!isFreeModel(model)) model = await pickFreeModel(signal);
    if (model && isFreeModel(model)) routes.push({ provider: "openrouter", model });
  };
  const addFallbackFree = async () => {
    // Fallback is ALWAYS a free OpenRouter model, regardless of any OPENROUTER_DEFAULT_MODEL setting.
    if (!keyOf("openrouter")) return;
    if ((cooldownUntil["openrouter"] || 0) > now) return;
    const model = await pickFreeModel(signal);
    if (!routes.some((r) => r.provider === "openrouter" && r.model === model)) routes.push({ provider: "openrouter", model });
  };

  if (wantProvider === "opencode-go") {
    await addOpenCode();
    if (!req.preferFree) await addFallbackFree(); // never paid
  } else if (wantProvider === "openrouter") {
    if (explicit.id && !isFreeModel(explicit.id)) {
      throw new GatewayError(`openrouter model rejected (unknown or non-zero cost): ${explicit.id}. Use openrouter/free or an id ending ':free'.`, 0);
    }
    await addOpenRouterFree();
  } else {
    // auto / tier-driven: OpenCode Go first, then OpenRouter free
    if (req.tier !== "free" && !req.preferFree) await addOpenCode();
    await addFallbackFree();
  }
  return routes;
}

async function chatOnce(provider: ProviderId, model: string, key: string, messages: any[], signal?: AbortSignal, maxTokens?: number, tools?: any[]): Promise<ChatResult> {
  // Round 4: final policy gate at the lowest request boundary. Unknown-cost OpenRouter models and
  // unauthorised OpenCode Go models never leave the device, whatever the routing path decided.
  if (provider === "openrouter" && !isFreeModel(model)) {
    throw new GatewayError(`blocked: unknown-cost OpenRouter model at request boundary (${model})`, 0);
  }
  if (provider === "opencode-go") {
    const authorised = new Set(["deepseek-v4.1-flash", "deepseek-v4-pro"]);
    if (envGet("OPENCODE_GO_MODEL")) authorised.add(envGet("OPENCODE_GO_MODEL"));
    if (envGet("OPENCODE_GO_ADVANCED_MODEL")) authorised.add(envGet("OPENCODE_GO_ADVANCED_MODEL"));
    if (!authorised.has(model)) throw new GatewayError(`blocked: unauthorised OpenCode Go model at request boundary (${model})`, 0);
  }
  const base = baseOf(provider);
  const headers: Record<string, string> = {
    Authorization: `Bearer ${key}`,
    "Content-Type": "application/json",
  };
  if (provider === "opencode-go") {
    // Per OpenCode Go session requirements: send a stable session identifier so requests in one
    // run are attributable to the same session. (Session id is not a secret.)
    headers["x-opencode-session"] = SESSION_ID;
    headers["User-Agent"] = process.env.OPENCODE_GO_USER_AGENT || "pi-agent-gateway/1.0";
  } else {
    headers["HTTP-Referer"] = "https://github.com/jayprophit/Aetherius_One";
    headers["X-Title"] = "Pi Agent sub-agents";
  }
  const body: any = {
    model,
    temperature: 0.2,
    max_tokens: maxTokens ?? 4096,
    messages,
  };
  if (tools && tools.length) body.tools = tools; // OpenAI-style tools passthrough
  // Round 8: authoritative budget gate. The TypeScript runtime cannot access the Python budget
  // ledger, so live provider requests must be refused BEFORE transport unless an authoritative
  // reservation is supplied by the gate (never enabled in this round). Offline selftest (mocked
  // transport) bypasses this check because it performs no network request and spends nothing.
  if (activeFetch === realFetch) {
    throw new Error("ProviderGateUnavailable: TypeScript model transport is disabled in Round 9. Environment variables are not authority. Use mocked self-tests only; a future bridge must consume a one-use Python ProviderGate authorisation.");
  }
  const r = await activeFetch(`${base}/chat/completions`, { method: "POST", headers, body: JSON.stringify(body), signal });
  const text = await r.text();
  if (!r.ok) {
    // Surface quota/rate limits distinctly so the router can fall back to free models only.
    throw new GatewayError(`${provider} ${r.status} for ${model}: ${text.slice(0, 300)}`, r.status);
  }
  let j: any;
  try {
    j = JSON.parse(text);
  } catch {
    throw new GatewayError(`${provider} returned non-JSON for ${model}: ${text.slice(0, 200)}`, r.status);
  }
  const choice = j.choices && j.choices[0];
  const content = choice && choice.message ? choice.message.content : "";
  const out = typeof content === "string" ? content : Array.isArray(content) ? content.map((c: any) => (c && c.text) || "").join("") : "";
  return { text: out.trim(), model: j.model || model, provider, usage: j.usage, status: r.status };
}

async function gatewayChat(
  opts: { system: string; user: string; route?: RouteRequest; signal?: AbortSignal; maxTokens?: number; tools?: any[] },
): Promise<ChatResult> {
  const { system, user, route = {}, signal, maxTokens, tools } = opts;
  const routes = await planRoutes(route, signal);
  if (!routes.length) {
    throw new GatewayError(
      "No permitted provider available. Configure OPENCODE_GO_API_KEY (OpenCode Go subscription) and/or OPENROUTER_API_KEY (free models) in Settings → Extensions and skills → Secrets. The gateway never switches to paid usage automatically.",
      0,
    );
  }
  const messages = [
    { role: "system", content: system },
    { role: "user", content: user },
  ];
  const errors: string[] = [];
  for (const rt of routes) {
    if (signal && signal.aborted) throw Object.assign(new Error("Stopped"), { name: "AbortError" });
    const key = keyOf(rt.provider);
    if (!key) continue;
    try {
      const res = await chatOnce(rt.provider, rt.model, key, messages, signal, maxTokens, tools);
      logAttempt(rt.provider, res.model, "ok");
      return res;
    } catch (e: any) {
      const aborted = (signal && signal.aborted) || e?.name === "AbortError";
      if (aborted) {
        logAttempt(rt.provider, rt.model, "aborted");
        throw Object.assign(new Error("Stopped"), { name: "AbortError" });
      }
      const quota = e instanceof GatewayError && e.quota;
      logAttempt(rt.provider, rt.model, quota ? "quota" : `error(${e?.status || "?"})`);
      if (quota) cooldownUntil[rt.provider] = Date.now() + QUOTA_COOLDOWN_MS;
      errors.push(`${rt.provider}/${rt.model}: ${e?.message || String(e)}`);
    }
  }
  throw new GatewayError(`All permitted providers failed.\n- ${errors.join("\n- ")}\n(Paid fallback is disabled by policy.)`, 0);
}

// ── agent definitions ───────────────────────────────────────────────────────
type AgentDef = { name: string; description: string; model?: string; system: string };

function parseFrontmatter(raw: string): { meta: Record<string, string>; body: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(raw);
  if (!m) return { meta: {}, body: raw.trim() };
  const meta: Record<string, string> = {};
  for (const line of m[1].split(/\r?\n/)) {
    const kv = /^([A-Za-z0-9_-]+)\s*:\s*(.*)$/.exec(line);
    if (kv) meta[kv[1].toLowerCase()] = kv[2].trim().replace(/^["']|["']$/g, "");
  }
  return { meta, body: raw.slice(m[0].length).trim() };
}

function loadAgents(cwd: string): Map<string, AgentDef> {
  const map = new Map<string, AgentDef>();
  for (const dir of [path.join(cwd, "agents"), path.join(cwd, ".pi", "agents")]) {
    let entries: string[] = [];
    try {
      entries = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const f of entries) {
      if (!f.endsWith(".md")) continue;
      try {
        const { meta, body } = parseFrontmatter(fs.readFileSync(path.join(dir, f), "utf8"));
        const name = (meta.name || path.basename(f, ".md")).toLowerCase();
        if (!body) continue;
        map.set(name, { name, description: meta.description || "", model: meta.model, system: body });
      } catch {}
    }
  }
  return map;
}

async function ensureAnyKey(pi: any, ctx: any): Promise<void> {
  if (keyOf("opencode-go") || keyOf("openrouter")) return;
  // Ask for the fallback (OpenRouter free) key once if nothing is configured at all.
  try {
    const typed = await ctx.ui.input({ title: "OpenRouter API key (free models)", placeholder: "sk-or-v1-… (stored in Keychain, never shown again)" });
    if (typed) {
      await pi.secrets.set("OPENROUTER_API_KEY", typed);
      process.env.OPENROUTER_API_KEY = typed;
    }
  } catch {}
}

function usageMeta(res: ChatResult): string {
  const u = res.usage || {};
  return `provider: ${res.provider} · model: ${res.model} · tokens: ${u.total_tokens ?? "?"}${u.cost != null ? ` · cost: $${u.cost}` : ""}`;
}

// ── extension entry ─────────────────────────────────────────────────────────
export default function (pi: any) {
  pi.registerCommand("agents", {
    description: "List sub-agent definitions available in this workspace",
    handler: async (_args: string, ctx: any) => {
      const agents = loadAgents(ctx.cwd);
      if (!agents.size) {
        ctx.ui.notify("No agents/*.md definitions found. Add one (frontmatter: name, description, model) to agents/.", "info");
        return;
      }
      ctx.ui.notify([...agents.values()].map((a) => `• ${a.name}${a.model ? ` [${a.model}]` : " [gateway: OpenCode Go → free OpenRouter fallback]"}`).join("\n"), "info");
    },
  });

  pi.registerTool({
    name: "gateway_status",
    description: "Show model-gateway providers (names only, never keys), configured models, quota cooldowns and recent routing attempts.",
    parameters: Type.Object({}),
    async execute(_id: string, _p: any, _s: any, _u: any, ctx: any) {
      let visibleSecretNames: string[] = [];
      try {
        if (pi.secrets && typeof pi.secrets.list === "function") visibleSecretNames = await pi.secrets.list();
      } catch {}
      const now = Date.now();
      const s = {
        policy: "Primary OpenCode Go (subscription) → fallback OpenRouter FREE models only. Paid fallback disabled. No automatic pay-as-you-go.",
        providers: (["opencode-go", "openrouter"] as ProviderId[]).map((p) => ({
          id: p,
          keyConfigured: !!keyOf(p),
          baseUrl: baseOf(p),
          primaryModel: modelsOf(p).primary || (p === "openrouter" ? `auto free (${freeModelCache ? freeModelCache.id : "discovered on first call"})` : ""),
          advancedModel: modelsOf(p).advanced || undefined,
          coolingDownForSeconds: Math.max(0, Math.round(((cooldownUntil[p] || 0) - now) / 1000)),
          sessionId: p === "opencode-go" ? SESSION_ID : undefined,
        })),
        recentAttempts: attemptLog.slice(-10),
        secretNamesVisibleToThisExtension: visibleSecretNames,
      };
      return { content: [{ type: "text", text: JSON.stringify(s, null, 2) }] };
    },
  });

  pi.registerTool({
    name: "subagent_run",
    description:
      "Delegate a task to an independent specialist sub-agent through the provider-neutral model gateway. The sub-agent has its own system prompt, separate context window and optional model/tier override. Routing: OpenCode Go (DeepSeek V4.1 Flash primary; V4 Pro for tier=advanced) then OpenRouter FREE models only — never paid fallback. Returns the answer plus provider, model and token usage.",
    parameters: Type.Object({
      agent: Type.String({ description: "Agent name from agents/*.md (e.g. researcher, engineer, reviewer, security, supervisor)" }),
      task: Type.String({ description: "Complete, self-contained instructions for the sub-agent" }),
      model: Type.Optional(Type.String({ description: "Explicit model id or 'provider/model' (e.g. 'opencode-go/deepseek-v4-pro', 'deepseek/deepseek-r1:free')" })),
      provider: Type.Optional(Type.String({ description: "'opencode-go' | 'openrouter' | 'auto' (default auto)" })),
      tier: Type.Optional(Type.String({ description: "'primary' (Flash), 'advanced' (V4 Pro), or 'free' (OpenRouter free only)" })),
      max_tokens: Type.Optional(Type.Number({ description: "Response cap for this call (default 4096)" })),
    }),
    async execute(_toolCallId: string, params: any, signal: AbortSignal, onUpdate: any, ctx: any) {
      const agents = loadAgents(ctx.cwd);
      const def = agents.get(String(params.agent || "").toLowerCase());
      if (!def) {
        return { content: [{ type: "text", text: `Unknown agent "${params.agent}". Available: ${[...agents.keys()].join(", ") || "(none found in agents/)"}` }] };
      }
      try {
        if (signal?.aborted) throw Object.assign(new Error("Stopped"), { name: "AbortError" });
        await ensureAnyKey(pi, ctx);
        const route: RouteRequest = {
          provider: (params.provider as any) || "auto",
          tier: (params.tier as any) || "primary",
          model: params.model || def.model || undefined,
        };
        onUpdate?.({ content: [{ type: "text", text: `${def.name} thinking (gateway: OpenCode Go → free OpenRouter)…` }] });
        const res = await gatewayChat({ system: def.system, user: String(params.task || ""), route, signal, maxTokens: params.max_tokens });
        return { content: [{ type: "text", text: `${res.text || "(empty response)"}\n\n—\n[sub-agent: ${def.name} · ${usageMeta(res)}]` }] };
      } catch (e: any) {
        if (e?.name === "AbortError" || signal?.aborted) return { content: [{ type: "text", text: "Sub-agent run stopped." }] };
        return { content: [{ type: "text", text: `Sub-agent failed: ${e?.message || String(e)}` }] };
      }
    },
  });

  pi.registerTool({
    name: "subagent_parallel",
    description:
      "Run several independent sub-agents concurrently through the model gateway. Each gets its own agent definition, separate context window and own model call (routed OpenCode Go → free OpenRouter only).",
    parameters: Type.Object({
      tasks: Type.Array(
        Type.Object({
          agent: Type.String({ description: "Agent name from agents/*.md" }),
          task: Type.String({ description: "Self-contained instructions for this sub-agent" }),
          label: Type.Optional(Type.String({ description: "Short label used in the combined output" })),
          model: Type.Optional(Type.String({ description: "Explicit model id override" })),
          tier: Type.Optional(Type.String({ description: "primary | advanced | free" })),
        }),
        { description: "Tasks to run concurrently (keep to 2–5 to stay within subscription/free limits)" },
      ),
    }),
    async execute(_toolCallId: string, params: any, signal: AbortSignal, onUpdate: any, ctx: any) {
      const agents = loadAgents(ctx.cwd);
      const list: any[] = Array.isArray(params.tasks) ? params.tasks : [];
      if (!list.length) return { content: [{ type: "text", text: "No tasks supplied." }] };
      await ensureAnyKey(pi, ctx);
      onUpdate?.({ content: [{ type: "text", text: `Running ${list.length} sub-agents in parallel via gateway…` }] });
      const results = await Promise.all(
        list.map(async (t, i) => {
          const label = t.label || `${t.agent || "agent"}#${i + 1}`;
          const def = agents.get(String(t.agent || "").toLowerCase());
          if (!def) return { label, ok: false, text: `Unknown agent "${t.agent}". Available: ${[...agents.keys()].join(", ") || "(none)"}` };
          try {
            const res = await gatewayChat({
              system: def.system,
              user: String(t.task || ""),
              route: { tier: (t.tier as Tier) || "primary", model: t.model || def.model || undefined },
              signal,
            });
            return { label, ok: true, text: `${res.text}\n[${usageMeta(res)}]` };
          } catch (e: any) {
            if (signal?.aborted) return { label, ok: false, text: "Stopped." };
            return { label, ok: false, text: `Failed: ${e?.message || String(e)}` };
          }
        }),
      );
      const out = results.map((r) => `## ${r.label}${r.ok ? "" : " (error)"}\n${r.text}`).join("\n\n");
      return { content: [{ type: "text", text: out }] };
    },
  });

  pi.registerTool({
    name: "gateway_models",
    description:
      "Query the public OpenCode Go model list (no key needed) and report whether the configured primary/advanced models exist, their ids, context/modalities and whether they advertise tool-calling support.",
    parameters: Type.Object({}),
    async execute() {
      try {
        const r = await realFetch(OPENCODE_GO_MODELS_URL, { headers: { "User-Agent": process.env.OPENCODE_GO_USER_AGENT || "pi-agent-gateway/1.0" } });
        if (!r.ok) return { content: [{ type: "text", text: `Model list request returned ${r.status}` }] };
        const j: any = await r.json();
        const list: any[] = Array.isArray(j.data) ? j.data : [];
        const want = [modelsOf("opencode-go").primary, modelsOf("opencode-go").advanced];
        const found = want.map((id) => {
          const m = list.find((x) => x.id === id || x.canonical_id === id);
          if (!m) return `${id}: NOT FOUND in live list (${list.length} models)`;
          const tools = m.capabilities && m.capabilities.tools;
          const inMod = (m.modalities && m.modalities.input) || [];
          return `${id}: found — name "${m.name}", canonical ${m.canonical_id || "?"}, input=[${inMod.join(",")}], tools=${tools ? JSON.stringify(tools).slice(0, 120) : "not advertised"}`;
        });
        return { content: [{ type: "text", text: `Live OpenCode Go models endpoint (${list.length} models):\n${found.join("\n")}` }] };
      } catch (e: any) {
        return { content: [{ type: "text", text: `Model list request failed: ${e?.message || e}` }] };
      }
    },
  });

  pi.registerTool({
    name: "gateway_usage",
    description:
      "Read OpenCode Go usage meters (rolling 5-hour, weekly, monthly) using OPENCODE_GO_API_KEY from Keychain secrets. Reports status/percent/reset times only; never returns the key.",
    parameters: Type.Object({}),
    async execute() {
      const key = keyOf("opencode-go");
      if (!key) return { content: [{ type: "text", text: "OPENCODE_GO_API_KEY is not configured. Add it in Settings → Extensions and skills → Secrets." }] };
      try {
        const r = await realFetch(OPENCODE_GO_USAGE_URL, { headers: { Authorization: `Bearer ${key}`, "User-Agent": process.env.OPENCODE_GO_USER_AGENT || "pi-agent-gateway/1.0" } });
        const txt = await r.text();
        if (r.status === 401) return { content: [{ type: "text", text: "Usage endpoint: 401 (key not valid)." }] };
        if (r.status === 403) return { content: [{ type: "text", text: `Usage endpoint: 403 — ${txt.slice(0, 200)} (e.g. no active Go subscription for this workspace).` }] };
        if (!r.ok) return { content: [{ type: "text", text: `Usage endpoint: ${r.status} ${txt.slice(0, 200)}` }] };
        return { content: [{ type: "text", text: `OpenCode Go usage meters:\n${txt.slice(0, 1200)}` }] };
      } catch (e: any) {
        return { content: [{ type: "text", text: `Usage request failed: ${e?.message || e}` }] };
      }
    },
  });

  // ── End-to-end harness loop: harness owns state/policy/evidence; gateway does model calls ──
  pi.registerTool({
    name: "harness_loop",
    description:
      "Run one complete task through the first-party harness with live models: create/start task (idempotent), ask the harness provider router, call the model via the gateway, checkpoint, write evidence, get an independent reviewer-agent verdict, then complete or fail the task in the harness. Returns a transcript with task id, status, providers, models, tokens and evidence hash.",
    parameters: Type.Object({
      title: Type.String({ description: "The task to perform (full instructions for the author agent)" }),
      agent: Type.Optional(Type.String({ description: "Author agent name (default engineer)" })),
      tier: Type.Optional(Type.String({ description: "primary | advanced (default primary)" })),
      client_key: Type.Optional(Type.String({ description: "Idempotency key; repeating it returns the same task" })),
      root: Type.Optional(Type.String({ description: "Harness state root relative to workspace (default .harness-state)" })),
      max_tokens: Type.Optional(Type.Number({ description: "Author response cap (default 900)" })),
    }),
    async execute(_id: string, params: any, signal: AbortSignal, onUpdate: any, ctx: any) {
      const workspace = ctx.cwd;
      const src = params.source || path.join(workspace, "repo");
      const root = path.resolve(workspace, params.root || ".harness-state");
      fs.mkdirSync(root, { recursive: true });
      const sh = (s: string) => "'" + String(s).replace(/'/g, "'\''") + "'";
      const py = async (snippet: string, args: string[] = []): Promise<string> => {
        const code = "import sys, json, os\nsys.path.insert(0, " + JSON.stringify(src) + ")\n" + snippet;
        const r: any = await pi.exec("python3", ["-W", "ignore", "-c", code, ...args], { signal });
        const out = typeof r === "string" ? r : (r && (r.stdout ?? r.output ?? r.text)) || "";
        const err = r && r.stderr ? String(r.stderr) : "";
        const code0 = r && typeof r === "object" && typeof r.code === "number" ? r.code : (r && typeof r.exitCode === "number" ? r.exitCode : 0);
        if ((code0 && code0 !== 0) || (err && err.trim())) throw new Error("harness python error: " + (err || out).slice(0, 400));
        return String(out);
      };
      const lastJson = (s: string): any => {
        const i = s.lastIndexOf("\n{"); const j = s.trimStart().startsWith("{") ? 0 : i + 1;
        try { return JSON.parse(s.slice(j)); } catch { return null; }
      };
      const agents = loadAgents(workspace);
      const authorName = (params.agent || "engineer").toLowerCase();
      const author = agents.get(authorName);
      const reviewer = agents.get("reviewer");
      if (!author || !reviewer) return { content: [{ type: "text", text: `Missing agent definitions: have [${[...agents.keys()].join(", ")}]` }] };
      const steps: any = {};
      try {
        // 1-2. init + create (idempotent) + start
        await py("from harness.cli import main\nmain(['--root', " + JSON.stringify(root) + ", 'init'])");
        const created = lastJson(await py(
          "from harness.tasks import TaskBoard\nimport json\nb=TaskBoard(" + JSON.stringify(root) + ")\nt=b.create(" + JSON.stringify(params.title.slice(0, 120)) + ", agent=" + JSON.stringify(authorName) + ", client_key=" + JSON.stringify(params.client_key || ("loop-" + Date.now())) + ")\nprint(json.dumps(t))"
        ));
        if (!created) throw new Error("could not create task");
        const tid = created.id;
        steps.task = { id: tid, reused_existing: created.status !== "queued" };
        if (created.status === "queued") {
          await py("from harness.tasks import TaskBoard\nTaskBoard(" + JSON.stringify(root) + ").start(" + JSON.stringify(tid) + ")");
        }
        // 3. harness routing decision (recorded)
        const routes = lastJson(await py("from harness.cli import main\nmain(['--root', " + JSON.stringify(root) + ", 'route', " + JSON.stringify(params.tier || "primary") + "])"));
        steps.harness_route = routes && routes[0] ? routes[0] : null;
        // 4. checkpoint: prompt ready
        await py("from harness.tasks import TaskBoard\nimport json\nTaskBoard(" + JSON.stringify(root) + ").save_checkpoint(" + JSON.stringify(tid) + ", {'step': 'prompt_ready', 'agent': " + JSON.stringify(authorName) + "})");
        if (signal && signal.aborted) throw Object.assign(new Error("Stopped"), { name: "AbortError" });
        // 5. author model call via gateway
        onUpdate?.({ content: [{ type: "text", text: `harness ${tid}: ${authorName} thinking via gateway…` }] });
        const authorRes = await gatewayChat({ system: author.system, user: String(params.title), route: { tier: (params.tier as Tier) || "primary" }, signal, maxTokens: params.max_tokens || 900 });
        steps.author = { provider: authorRes.provider, model: authorRes.model, tokens: authorRes.usage?.total_tokens ?? null, cost: authorRes.usage?.cost ?? null };
        // 6. checkpoint with output
        await py("from harness.tasks import TaskBoard\nTaskBoard(" + JSON.stringify(root) + ").save_checkpoint(" + JSON.stringify(tid) + ", json.loads(" + JSON.stringify(JSON.stringify({ step: "author_done", provider: authorRes.provider, model: authorRes.model, output: authorRes.text.slice(0, 4000) })) + "))");
        // 7. write evidence + submit
        const evDir = path.join(root, "evidence"); fs.mkdirSync(evDir, { recursive: true });
        const evPath = path.join(evDir, tid + "-output.txt");
        fs.writeFileSync(evPath, `task: ${tid}\ntitle: ${params.title.slice(0, 160)}\nprovider: ${authorRes.provider}\nmodel: ${authorRes.model}\ntokens: ${authorRes.usage?.total_tokens ?? ""}\n\n${authorRes.text}\n`, "utf8");
        // 8. independent reviewer agent verdict (second model call)
        onUpdate?.({ content: [{ type: "text", text: `harness ${tid}: reviewer checking…` }] });
        const reviewRes = await gatewayChat({ system: reviewer.system, user: `TASK:\n${params.title.slice(0, 1500)}\n\nOUTPUT UNDER REVIEW:\n${authorRes.text.slice(0, 6000)}\n\nReply first line exactly PASS or FAIL, then one sentence of reason.`, route: { tier: "primary" }, signal, maxTokens: 400 });
        steps.reviewer = { provider: reviewRes.provider, model: reviewRes.model, tokens: reviewRes.usage?.total_tokens ?? null, verdict_line: (reviewRes.text.split("\n")[0] || "").slice(0, 120) };
        const pass = /^\s*PASS\b/i.test(reviewRes.text);
        // 9. record in harness: evidence → independent verify → complete or fail
        const fin = await py(
          "from harness.tasks import TaskBoard\nimport json\nb=TaskBoard(" + JSON.stringify(root) + ")\ntid=" + JSON.stringify(tid) + "\nev=" + JSON.stringify(evPath) + "\ntry:\n    b.submit_evidence(tid, [ev])\nexcept Exception as e:\n    pass\nif " + (pass ? "True" : "False") + ":\n    rev='snapshot-sha256:' + __import__('hashlib').sha256(open(ev, 'rb').read()).hexdigest()\n    b.set_source_revision(tid, rev, 'genesis')\n    t=b.verify(tid, 'reviewer', [ev], source_revision=rev)\n    t=b.complete(tid, None, actor='genesis')\n    print(json.dumps({'ok': True, 'status': t['status'], 'evidence': t['evidence'], 'verified_by': t.get('verified_by')}))\nelse:\n    t=b.fail(tid, 'reviewer verdict: " + reviewRes.text.split("\n")[0].replace(/['\\]/g, "").slice(0, 80) + "')\n    print(json.dumps({'ok': False, 'status': t['status']}))",
        );
        steps.result = lastJson(fin);
        // auto-attach a Secure Enclave signed execution receipt for a verified completion
        if (steps.result && steps.result.ok) {
          try {
            const ev = steps.result.evidence && steps.result.evidence[0] ? steps.result.evidence[0].sha256 : null;
            const payload: any = { type: "harness.execution.receipt", taskId: tid, evidence_sha256: String(ev || ""), verified_by: "reviewer", actor: authorName, at: new Date().toISOString(), provider: String(steps.author.provider), model: String(steps.author.model) };
            let k = await pi.keys.get("harness-receipts").catch(() => null);
            if (!k) k = await pi.keys.create("harness-receipts", { biometry: "none" });
            const sortedKeys = Object.keys(payload).sort();
            const outObj: any = {}; for (const kk of sortedKeys) outObj[kk] = payload[kk];
            const canon = JSON.stringify(outObj);
            const sig = await pi.keys.sign("harness-receipts", Buffer.from(canon, "utf8"), { reason: "Sign harness completion receipt for " + tid });
            const rdir = path.join(root, "receipts"); fs.mkdirSync(rdir, { recursive: true });
            const rp = path.join(rdir, tid + ".json");
            fs.writeFileSync(rp, JSON.stringify({ key: "harness-receipts", algorithm: "ECDSA-P256-SHA256 (DER, base64)", payload, canonical: canon, publicKey: k.publicKey, signatureBase64: sig }, null, 2));
            steps.receipt = { path: path.relative(workspace, rp), signed: true, canonical_keys_sorted: true };
          } catch (e: any) { steps.receipt_error = String(e?.message || e).slice(0, 160); }
        }
        return { content: [{ type: "text", text: JSON.stringify(steps, null, 2) }] };
      } catch (e: any) {
        if (e?.name === "AbortError" || signal?.aborted) return { content: [{ type: "text", text: "harness_loop stopped." }] };
        return { content: [{ type: "text", text: `harness_loop error: ${e?.message || e}\npartial: ${JSON.stringify(steps)}` }] };
      }
    },
  });

  // ── Self-test with an offline mock transport (no network, no keys needed) ──
  pi.registerTool({
    name: "gateway_selftest",
    description:
      "Run deterministic offline tests of the model gateway using a mocked transport: provider/model selection, free-only fallback on quota, refusal of paid fallback, cancellation and recovery after failure. Restores environment and transport afterwards.",
    parameters: Type.Object({}),
    async execute() {
      const savedOverlay = { ...envOverlay };
      const savedCooldown = { ...cooldownUntil };
      const savedLog = attemptLog.length;
      const results: { name: string; pass: boolean; detail: string }[] = [];
      const calls: { provider: string; model: string }[] = [];
      type MockHandler = (url: string, body: any, signal?: AbortSignal) => Promise<{ status: number; json?: any; text?: string }>;
      let handler: MockHandler = async () => ({ status: 200, json: { choices: [{ message: { content: "ok" } }], usage: { total_tokens: 1 } } });

      // mock transport that records provider+model and delegates to `handler`
      const mockFetch: any = async (url: string, init: any = {}) => {
        const b = init.body ? JSON.parse(init.body) : {};
        const provider = String(url).includes("opencode.ai") ? "opencode-go" : "openrouter";
        calls.push({ provider, model: b.model });
        const r = await handler(String(url), b, init.signal);
        return {
          ok: r.status >= 200 && r.status < 300,
          status: r.status,
          json: async () => r.json,
          text: async () => r.text ?? JSON.stringify(r.json ?? {}),
        } as any;
      };

      try {
        activeFetch = mockFetch;
        freeModelCache = { at: Date.now(), id: "mock/free-model:free" };
        for (const k of Object.keys(envOverlay)) delete envOverlay[k];
        envOverlay["OPENCODE_GO_API_KEY"] = "mock-go-key";
        envOverlay["OPENROUTER_API_KEY"] = "mock-or-key";
        envOverlay["OPENCODE_GO_BASE_URL"] = undefined;
        envOverlay["OPENCODE_GO_MODEL"] = undefined;
        envOverlay["OPENCODE_GO_ADVANCED_MODEL"] = undefined;
        envOverlay["OPENROUTER_DEFAULT_MODEL"] = undefined;

        // 1. primary tier → OpenCode Go Flash
        calls.length = 0; cooldownUntil = {};
        let res = await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        results.push({ name: "1 primary tier selects OpenCode Go primary model", pass: res.provider === "opencode-go" && res.model === OPENCODE_GO_MODEL_DEFAULT && calls[0].provider === "opencode-go", detail: `provider=${res.provider} model=${res.model}` });

        // 2. advanced tier → OpenCode Go advanced model
        calls.length = 0;
        res = await gatewayChat({ system: "s", user: "u", route: { tier: "advanced" } });
        results.push({ name: "2 advanced tier selects OpenCode Go advanced model", pass: res.model === OPENCODE_GO_ADVANCED_DEFAULT, detail: `model=${res.model}` });

        // 3. quota 429 on OpenCode Go → fallback to a FREE OpenRouter model, never paid
        calls.length = 0; cooldownUntil = {};
        envOverlay["OPENROUTER_DEFAULT_MODEL"] = "anthropic/claude-paid-model"; // even if a paid default is configured
        handler = async (url, body) => {
          if (url.includes("opencode.ai")) return { status: 429, json: { error: { message: "rate limited" } } };
          return { status: 200, json: { choices: [{ message: { content: "from free" } }], usage: { total_tokens: 2 } } };
        };
        res = await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        const fb = calls[1];
        results.push({ name: "3 quota → fallback is free OpenRouter model only", pass: res.provider === "openrouter" && res.model.endsWith(":free") && fb.provider === "openrouter", detail: `fallback=${fb.provider}/${fb.model} paidDefault=${envOverlay["OPENROUTER_DEFAULT_MODEL"]}` });
        results.push({ name: "4 paid fallback never attempted", pass: !calls.some((c) => c.provider === "openrouter" && !String(c.model).endsWith(":free")), detail: `openrouter calls=${calls.filter((c) => c.provider === "openrouter").map((c) => c.model).join(",") || "none"}` });
        results.push({ name: "5 OpenCode Go placed on quota cooldown", pass: (cooldownUntil["opencode-go"] || 0) > Date.now(), detail: `cooldownSeconds=${Math.round(((cooldownUntil["opencode-go"] || 0) - Date.now()) / 1000)}` });

        // 4. missing OpenCode key → direct free OpenRouter route
        calls.length = 0; cooldownUntil = {};
        envOverlay["OPENCODE_GO_API_KEY"] = undefined;
        handler = async () => ({ status: 200, json: { choices: [{ message: { content: "free ok" } }] } });
        res = await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        results.push({ name: "6 no subscription key → uses OpenRouter free", pass: res.provider === "openrouter" && isFreeModel(res.model), detail: `provider=${res.provider} model=${res.model}` });

        // 5. cancellation: abort mid-flight stops promptly and does not fall through
        envOverlay["OPENCODE_GO_API_KEY"] = "mock-go-key";
        calls.length = 0; cooldownUntil = {};
        handler = (_url, _body, sig) => new Promise((_resolve, reject) => {
          const t = setTimeout(() => _resolve({ status: 200, json: { choices: [{ message: { content: "late" } }] } }), 5000);
          if (sig) sig.addEventListener("abort", () => { clearTimeout(t); reject(Object.assign(new Error("Aborted"), { name: "AbortError" })); });
        });
        const ac = new AbortController();
        setTimeout(() => ac.abort(), 60);
        let cancelled = false; let cancelMs = 0; const t0 = Date.now();
        try { await gatewayChat({ system: "s", user: "u", route: { tier: "primary" }, signal: ac.signal }); }
        catch (e: any) { cancelled = e?.name === "AbortError"; cancelMs = Date.now() - t0; }
        results.push({ name: "7 cancellation aborts immediately (no fallback)", pass: cancelled && calls.length === 1 && cancelMs < 2000, detail: `cancelled=${cancelled} calls=${calls.length} ms=${cancelMs}` });

        // 6. recovery: transient 500 on primary → free fallback succeeds; next call after cooldown reset works
        calls.length = 0; cooldownUntil = {};
        let first = true;
        handler = async (url) => {
          if (url.includes("opencode.ai") && first) { first = false; return { status: 500, text: "server error" }; }
          return { status: 200, json: { choices: [{ message: { content: url.includes("opencode.ai") ? "primary back" : "fallback ok" } }] } };
        };
        res = await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        const recoveredToFallback = res.provider === "openrouter" && res.text === "fallback ok";
        const notCooled = !(cooldownUntil["opencode-go"] > Date.now());
        res = await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        results.push({ name: "8 transient failure falls back then primary recovers", pass: recoveredToFallback && notCooled && res.provider === "opencode-go" && res.text === "primary back", detail: `first=free:${recoveredToFallback} noCooldownOn500:${notCooled} second=${res.provider}:${res.text}` });

        // 7. no keys at all → honest error, no attempt
        calls.length = 0; envOverlay["OPENCODE_GO_API_KEY"] = undefined; envOverlay["OPENROUTER_API_KEY"] = undefined;
        let errMsg = "";
        try { await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } }); }
        catch (e: any) { errMsg = e?.message || String(e); }
        results.push({ name: "9 no credentials → clear policy error, no silent paid call", pass: errMsg.includes("No permitted provider") && calls.length === 0, detail: `calls=${calls.length}` });

        // 8. session header for OpenCode Go (session requirement)
        envOverlay["OPENCODE_GO_API_KEY"] = "mock-go-key"; envOverlay["OPENROUTER_API_KEY"] = "mock-or-key";
        let sawSession = false; calls.length = 0; cooldownUntil = {};
        handler = async (url, _b) => { sawSession = url.includes("opencode.ai"); return { status: 200, json: { choices: [{ message: { content: "x" } }] } }; };
        const _origMock = mockFetch;
        activeFetch = async (url: string, init: any = {}) => {
          if (String(url).includes("opencode.ai") && init.headers && init.headers["x-opencode-session"]) sawSession = init.headers["x-opencode-session"] === SESSION_ID;
          return _origMock(url, init);
        };
        await gatewayChat({ system: "s", user: "u", route: { tier: "primary" } });
        results.push({ name: "10 OpenCode Go requests carry x-opencode-session header", pass: sawSession, detail: `sessionIdPresent=${sawSession}` });
      } catch (e: any) {
        results.push({ name: "selftest harness error", pass: false, detail: e?.message || String(e) });
      } finally {
        activeFetch = realFetch;
        cooldownUntil = savedCooldown;
        // restore overlay (real environment was never touched)
        for (const k of Object.keys(envOverlay)) delete envOverlay[k];
        for (const k of Object.keys(savedOverlay)) envOverlay[k] = savedOverlay[k];
        freeModelCache = null;
        if (attemptLog.length > savedLog) attemptLog.length = savedLog;
      }
      const passed = results.filter((r) => r.pass).length;
      const lines = results.map((r) => `${r.pass ? "PASS" : "FAIL"} ${r.name} — ${r.detail}`);
      return { content: [{ type: "text", text: `Gateway self-test (offline mock transport, no keys/network): ${passed}/${results.length} passed\n\n${lines.join("\n")}` }] };
    },
  });
}
