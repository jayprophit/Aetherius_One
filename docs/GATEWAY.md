# Model gateway — provider-neutral routing (implemented in `extensions/subagents.ts`)

## Policy
| Order | Provider | When | Models | Notes |
|---|---|---|---|---|
| 1 (primary) | **OpenCode Go** (subscription) | default for `tier=primary` and `advanced` | `deepseek-v4.1-flash` (primary), `deepseek-v4-pro` (advanced) | OpenAI-compatible `POST https://opencode.ai/inference/openai/v1/chat/completions` (verified against opencode.ai/docs/console/go/ + api/inference/, 19 Dec 2026); requests carry `x-opencode-session: <per-process UUID>` and a client `User-Agent: pi-agent-gateway/1.0` — both required/preferred by OpenCode Go docs |
| 2 (fallback) | **OpenRouter FREE models only** | primary missing, on quota (429/402), on transient failure | a currently listed model id ending `:free` (auto-discovered; override with `OPENROUTER_DEFAULT_MODEL` *only if it is `:free` when used as fallback*) | preserves the original OpenRouter adapter (`pickFreeModel`, `HTTP-Referer`, `X-Title` headers) |

**Refusal of paid fallback.** On quota the OpenCode Go provider is put on a 10-minute cooldown and the router falls back *only* to free OpenRouter models — even if `OPENROUTER_DEFAULT_MODEL` names a paid model the fallback ignores it. No pay-as-you-go path exists. If nothing permitted is configured or everything fails, the call returns an honest error and does nothing else.

## Configuration (Keychain secrets only — never files, never logs)
| Secret / env | Purpose |
|---|---|
| `OPENCODE_GO_API_KEY` | OpenCode Go subscription key (primary) |
| `OPENCODE_GO_MODEL` | optional override; default `deepseek-v4.1-flash` |
| `OPENCODE_GO_ADVANCED_MODEL` | optional override; default `deepseek-v4-pro` |
| `OPENCODE_GO_BASE_URL` | optional override; default `https://opencode.ai/inference/openai/v1` |
| `OPENCODE_GO_USER_AGENT` | optional override; default `pi-agent-gateway/1.0` |
| `OPENCODE_GO_SESSION` | optional fixed session id; default random UUID per process |
| `OPENROUTER_API_KEY` | free-tier key (fallback / free tier) |
| `OPENROUTER_DEFAULT_MODEL` | optional primary OpenRouter model; used directly only for explicit `provider=openrouter` requests in the old adapter behaviour, **never** as a paid fallback |

Add secrets in the app: Settings → Extensions and skills → Secrets. The gateway reads `process.env` and never prints, returns or stores key values. `gateway_status` reports only `keyConfigured: true/false`.

## Tool interface
- `subagent_run { agent, task, model?, provider?, tier?, max_tokens? }` — tier `primary` → Flash, `advanced` → V4 Pro, `free` → OpenRouter free only. `model` may be `opencode-go/<id>`, `openrouter/<id>` or an explicit id.
- `subagent_parallel { tasks:[{agent, task, label?, model?, tier?}] }`
- `gateway_status {}` — providers (names only), models, cooldowns, session id, recent attempts.
- `gateway_selftest {}` — offline deterministic tests through a mocked transport (no network, no keys).
- `gateway_models {}` — queries the public Go model list (`https://opencode.ai/inference/go/v1/models`, no key) and reports whether the configured models exist, their ids/canonical ids, input modalities and advertised tool-calling support.
- `gateway_usage {}` — reads Go usage meters (`https://opencode.ai/inference/go/v1/usage`: rolling 5-hour / weekly / monthly) with `OPENCODE_GO_API_KEY`; 401 = bad key, 403 = no active Go subscription / entitlement.
- `/agents` — list definitions.

## Tests — actual results (19 Dec 2026)
`gateway_selftest` with mocked transport, run on this iPad inside Pi: **10/10 passed**
1. primary tier selects OpenCode Go Flash — PASS (`provider=opencode-go model=deepseek-v4.1-flash`)
2. advanced tier selects OpenCode Go advanced model — PASS (`model=deepseek-v4-pro`)
3. quota (429) → fallback is an OpenRouter `:free` model — PASS (with `OPENROUTER_DEFAULT_MODEL` deliberately set to `anthropic/claude-paid-model`)
4. paid fallback never attempted — PASS (only free model called)
5. OpenCode Go placed on quota cooldown — PASS (600 s)
6. no subscription key → uses OpenRouter free — PASS
7. cancellation aborts promptly, no fallback — PASS (1 call, 61 ms)
8. transient 500 → free fallback succeeds, primary not cooled down and recovers on next call — PASS
9. no credentials → clear policy error, zero calls — PASS
10. OpenCode Go requests carry `x-opencode-session` — PASS
Regression: `/agents` discovery and `subagent_run` unknown-agent error path re-verified after reload; `repo_sync` no-token error path verified earlier.

See **Live results** below — these were run 19 Dec 2026 once the owner granted the keys to the extension.

## Note on tool calling
Sub-agents currently return text answers (no tool loop yet): the harness does not give sub-agents their own tool execution. Live "tool calling" testing is therefore reduced to verifying that models accept a tool-call style prompt; a real tool loop belongs to the Phase 1 harness (`harness/`), not this extension.


## Official OpenCode Go facts (checked live 19 Dec 2026)
- Plans: **Go $10/month**, Go Plus $40, Go Teams $20/member. Go usage limits: 5-hour window = 20% of monthly allowance; weekly = 50% (resets Monday 00:00 UTC); monthly resets each billing cycle. If a limit is hit: use a free model, or (only if you enable it) "Use balance" pay-as-you-go. **Keep "Use balance" OFF** — our gateway never enables it and never falls through to paid usage.
- OpenAI-compatible base: `https://opencode.ai/inference/openai/v1` (`/chat/completions`, `/responses`, `/embeddings`, …). Model list: `https://opencode.ai/inference/go/v1/models`. Usage: `https://opencode.ai/inference/go/v1/usage`. OpenCode-native config id format is `opencode-go/<model-id>`.
- Model ids confirmed from the **live public list (38 models)**: `deepseek-v4.1-flash` = "DeepSeek V4.1 Flash 1214" (canonical `deepseek/deepseek-v4.1-flash-1214`; input text + jpeg/png/gif/webp; `capabilities.tools.supported = true`), `deepseek-v4-pro` = "DeepSeek V4 Pro" (text; tools supported). Both are the gateway defaults.
- Go requires `x-opencode-session` for normal (decision/embedding excluded) requests so routing/prompt-caching can work; and asks that clients send their own User-Agent. The docs list **Pi as a validated client** (current builds send session info).
- Privacy: workspace Regions default Europe & United States; **DeepSeek V4.1 Flash and V4 Pro require Global regions to be enabled by an owner/admin in Settings › Privacy**. Data retention listed as 0 days for both (ZDR agreement renewed monthly, current through 31 Dec 2026).
- Chat-style (non-Rust) clients should send normal coding-agent traffic; abuse monitoring applies.
- `gateway_selftest` temporarily swaps env/transport; do not run `gateway_status` / `gateway_usage` in the same parallel batch as it (env is restored afterwards).


## Live results (19 Dec 2026, keys granted to the subagents extension)
| Test | Result |
|---|---|
| `gateway_usage` (Go meters) | OK — rolling 2% (resets 20:38Z), weekly 0%, monthly 0%; key valid, subscription active |
| Primary tier → OpenCode Go | First attempt **402**: "This model is from OpenCode API, which is billed from your balance, not your Go subscription… Switch to an OpenCode Go model". Cause: `/inference/openai/v1` is the Console (balance-billed) API; Go billing is the `/inference/go/...` endpoint family. **Fix: base default → `https://opencode.ai/inference/go/openai/v1`** (matches docs `…/inference/go/openai/v1/embeddings`, `…/inference/go/v1/models`). After fix: **PASS** — `provider=opencode-go`, `model=deepseek-v4.1-flash`, tokens 379, cost $0, correct answer |
| Advanced tier → V4 Pro | **PASS** — `model=deepseek-v4-pro`, tokens 483, cost $0, correct answer |
| `subagent_parallel` (2 agents) | **PASS** — both on `deepseek-v4.1-flash` (tokens 207 / 199, cost $0), correct outputs, separate contexts |
| `max_tokens:120` on Flash | Response came back empty (tokens 293, $0): the model's internal reasoning consumed the cap. Use ≥ ~500–900 for reasoning models; treat empty content with nonzero usage as "budget too small", not a failure. |
| `tier=free` → OpenRouter free | **429 `free-models-per-day`** (limit 50, remaining 0) — key valid, daily free allowance exhausted today. Gateway reported it honestly; **no paid fallback attempted**. Free model auto-pick chose `prime-intellect/intellect-4:free` (first available; preferred list not currently listed). |
| `gateway_selftest` after endpoint change | Initially **8/10** because the selftest's `delete process.env.*` no longer removed the real keys once present. Fixed with a test-only env overlay (`envOverlay`; real env never touched) → **10/10 PASS** |
| Cancellation (live), real Go quota exhaustion, live tool-calling loop | **Not yet observed** — cancel path is covered by offline test 7; Go quota only at 2%; sub-agents remain text-only (no tool loop in the extension). |
