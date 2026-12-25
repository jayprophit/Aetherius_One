# Pi-Agent — step-by-step setup guide (own "Hermes-equivalent" on Pi, free → hybrid → full ecosystem)

**Devices:** iPad Pro (primary) + Android phone (secondary). No Hermes, no desktop/laptop, no paid server required. **Status of this guide:** instructions are written but only the runtime facts marked ✅ have been tested on this device. Each stage ends with a **gate**: do not advance until the evidence exists; record it in `registry/CAPABILITIES.yaml`.

## 0. The pathway

| Phase | What | Gate (evidence required) |
|---|---|---|
| 1 | Free Pi setup + runtime audit | Environment report, read-only |
| 2 | Own Hermes-equivalent foundation (memory, tasks, skills, permissions, backups, verification) | Each item has a test and a written result |
| 3 | Sequential sub-agents → parallel workforce | Independent contexts verified; cost controlled |
| 4 | Android secondary node (Termux) | Shared project + handover file visible on both devices |
| 5 | Free cloud compute (only when needed) | GitHub Actions test run passes; usage noted |
| 6 | Pi designs our own harness in a separate folder/repo | Independence test passes (see §7) |
| 7 | Hybrid upgrade only at a measured bottleneck | Owner approves spend; cap set |
| 8 | Everything else in dependency order | Per-item acceptance tests |

## 1. Stage 0 — prepare what you already have (£0)

| App | Purpose | Priority |
|---|---|---|
| Pi | primary AI agent / tool execution | essential |
| Working Copy | GitHub clone/commit/push | essential |
| Files | local workspace | essential |
| Safari | web access, cloud consoles | essential |
| PocketPal / Locally | local models (optional) | optional |
| a-Shell / iSH | extra shell tools | optional |
| Swift Playgrounds | native iPad apps | later |

Do not buy anything at this stage.

## 2. Stage 1 — prove Pi can see the repository before changing it (read-only)

Runtime facts verified in this session (19 Dec 2026, Pi on iPad Pro iPadOS 27.2):

- ✅ Shell (dash) + Python 3.14.7 stdlib + threads/asyncio + outbound HTTPS work.
- ✅ Authenticated GitHub API **reads** work (`github_api` → `/user` returned account).
- ⛔ **GitHub API writes from the app fail**: every POST/PATCH/PUT with a JSON body returns `400 "Body should be a JSON object"` because the body arrives as a string. Workaround: create/commit via the GitHub web UI in the Pi browser, or commit from Working Copy, or update the app. Recorded as CAP-INF-0001 (failed).
- ⛔ Subprocesses unsupported: `OSError [Errno 45] ios does not support processes`. ⛔ no node/npm CLI, no gcc, no ffmpeg, no native wheels. ⛔ `ssh` binary unusable.
- ✅ Pi extensions (`.pi/extensions/*.ts|js`, compiled by the app), skills (`.pi/skills/<name>/SKILL.md`), `/commands`, HTML apps, widgets, background checks, Keychain secrets (`pi.secrets`), Secure Enclave keys, MCP client available.
- The session workspace is private to the session and **not visible in the Files app**.

**Gate:** a written environment report such as the one in `docs/MASTER_SPEC.md` §1. Nothing modified.

## 3. Stage 2 — safe first write and our own "Hermes-equivalent" foundation

From the Hermes guide we keep: standing orders (→ `AGENTS.md`), host/model/interface split, client-side keys, least privilege (→ permission levels L0–L7 instead of Linux accounts), encrypted backups **with a tested restore**, verification contract (→ L0–L7 completion levels), failure table (→ troubleshooting KB).

1. Create the private repo `Pi-Agent` and push this folder (web UI or Working Copy).
2. Add the sub-agent extension: copy `extensions/subagents.ts` → `.pi/extensions/`, add it with `extension_add`; `/agents` lists definitions. ✅ (verified: loads, lists agents, clean error for unknown agent)
3. Add an OpenRouter key in **Settings → Extensions and skills → Secrets** as `OPENROUTER_API_KEY`. Never paste keys in chat, files or commits. Then run one live `subagent_run` task and record token usage + result.
4. Foundation checklist to build (each with a test):
   1. persistent identity (one Genesis/JARVIS identity record) · 2. permanent project memory (`memory/` + registries) · 3. task management with checkpoints (`tasks/`) · 4. skills/plugin registry · 5. model switching & routing (free-first) · 6. resource/budget management · 7. agent workforce management · 8. permission/approval system · 9. audit logs + verification · 10. **encrypted backups + tested restore** · 11. GitHub integration · 12. portable handovers (`sessions/` handover template).
   Reuse anything that already exists in Genesis / Agent Bridge instead of re-implementing.
   **Backup test procedure (adopt verbatim):** create encrypted archive → list/verify integrity → decrypt to scratch dir → restore → compare hashes → record result. Untested backups don't count.

## 4. Stage 3 — sub-agents: sequential first, then parallel (£0)

Start with three roles and run **sequentially** to conserve free-model requests:
- Coordinator (plan, accept criteria) → Researcher (evidence) → Developer (implementation) → Verifier (independent check; never the author).
Use `subagent_run` with `agents/supervisor.md`, `researcher.md`, `engineer.md`, `reviewer.md`, `security.md`. Each call is a separate model request with its own context window; cost/usage is reported. Only move to `subagent_parallel` (2–5 tasks) after one sequential round works and rate limits are understood. Free-model allowance note: OpenRouter free variants have daily request caps (commonly ~50/day) — one task can consume several requests.
**Gate:** one real task (e.g. "review registry YAML and list errors") produced by researcher→engineer→reviewer with reviewer finding something and the loop correcting it.

## 5. Stage 4 — Android secondary node (£0)

1. Install Termux from its official source; `pkg update`; `pkg install git python`; check `python --version`, `git --version`; add `pkg install openssh` later if needed.
2. Share the approved GitHub repo (`git clone`) and a `sessions/handover-*.md` file.
3. Later: device pairing (Tailscale/WireGuard + key fingerprints), shared state, delegated worker tasks, capability detection, notifications, sync, remote approvals. **Not verified here** — record results when tested.
**Gate:** same repo and handover file readable on both devices; a task started on iPad resumed on Android from written state.

## 6. Stage 5 — free cloud compute only if needed

GitHub Actions (CI, tests, scheduled workflows), Codespaces (metered free hours for personal accounts — bounded), Colab/Kaggle (bounded experiments), Hugging Face Spaces. Not persistent agent hosts; allowances change — check before relying. Anything that needs Linux/Node/compilers/Playwright runs here, under the same approval rules.

## 7. Stage 6 — Pi designs its own replacement (first-party harness)

Have Pi build the harness in a **separate folder/repo** (`aetherius-one/harness`), not inside its own execution path. Components: Genesis intelligence · model gateway · agent controller · memory system · skill engine · plugin manager · task scheduler (queues, checkpoints, recovery) · authority plane (independent permission gates that the model cannot edit) · Agent Bridge execution · device manager · verification engine · Aetherius ONE UI.
Rules: Pi designs and tests it but cannot grant itself authority, remove safety controls, or promote untested changes; every change is versioned and independently reviewed. First version = lightweight CLI; graphical UI after.
**Independence test:** start a task through Pi → hand over → resume with the own harness with the same identity, approved task state and artefacts; the harness selects a model provider itself and enforces a permission denial (e.g. refuses an unapproved spend) with output proving it.
**Prompt to give Pi for this stage:**
> Using AGENTS.md and docs/MASTER_SPEC.md, create the minimal first-party harness in ./harness as pure-Python stdlib code: (1) task record schema + queue + checkpoint save/resume; (2) model adapter calling an OpenAI-compatible endpoint with model routing and usage logging; (3) tool registry with schema validation; (4) a deterministic permission gate evaluating a policy file, outside the model loop; (5) a verification step that refuses to mark a task complete without recorded evidence; (6) tests for each. Do not modify AGENTS.md, SECURITY.md or any policy file. Report what is untested.

## 8. Stage 7 — hybrid upgrade, only at a measured bottleneck

Owner's chosen hybrid configuration (recorded 19 Dec 2026, unverified on this device): **OpenCode Go $10/month plan** — DeepSeek V4.1 Flash as primary implementation model, DeepSeek V4 Pro for complex architecture/reasoning/security/debugging — as a fallback when ChatGPT and OpenRouter credits are capped/exhausted, plus OpenRouter free models otherwise.
Setup: subscribe via the official OpenCode Go page → create a key in that subscription workspace → Pi Settings → model providers → choose **OpenCode Go** (not pay-as-you-go OpenCode) → enter key → select DeepSeek V4.1 Flash → keep any "use balance"/top-up option **disabled** so no extra pay-as-you-go charges occur. Confirm this Pi iOS build actually exposes the OpenCode Go provider before paying (the desktop Pi docs do; mobile is unverified). Review the provider's data-processing/region terms before sending confidential project material.
Spend rules: single paid subscription at a time; caps documented in `SECURITY.md`/mandate; no additional charges without owner authorisation. Model routing intent: Flash for day-to-day, Pro for hard problems, free OpenRouter as fallback, local models for offline/sensitive.
**Gate:** measured evidence of the bottleneck (rate-limit/cap messages, task failure counts), then a receipt + cap + fallback test.

## 9. Stage 8 — everything else (dependency order)

1 research/knowledge graph/memory · 2 browser automation + pagination · 3 skills, plugins, MCP/UTCP · 4 God's Eye monitoring/mission control · 5 JARVIS voice/conversation · 6 Aetherius ONE UI/UX · 7 camera + microphone (permissioned) · 8 chat integrations (Telegram/WhatsApp where supported) · 9 VoIP, voice, video · 10 Nostr · 11 blockchain + wallets (read-only first) · 12 REA software analysis · 13 Polsia-inspired business ops (simulated first) · 14–18 documents, images, audio/music, video/animation, game development · 19 authorised financial access (mandate only) · 20 advanced cybersecurity · 21 scientific research/simulation · 22 MAT integration · 23 Genesis native intelligence/model training · 24 ternary computing · 25 quantum research · 26 time-crystal research · 27 controlled self-improvement · 28 patent/invention research.
Cybersecurity, privacy, permissions and verification run from the first phase — not item 20.

## 10. Continuity, backups, verification (every stage)
- State lives in versioned files + GitHub, not only in chat. Each session ends with a handover note.
- Backups: encrypted, with a dated restore test.
- Evidence register updated per stage; a checkbox is not implementation.
- Emergency stop: `AGENTS.md` + permission levels; no agent can self-escalate.

## 11. Honest limitations
Nothing in this guide beyond the marked ✅ has been executed. Android, OpenCode Go/DeepSeek, GitHub web writes, backup encryption and harness tests are all pending. iPadOS restrictions (no subprocesses/background services) are permanent design constraints, not bugs to fix.
