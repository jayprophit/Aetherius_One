# Generative capabilities & agentic styles catalogue

**Recorded:** 2026-12-22 · **Status:** CATALOGUE / PLAN (not implemented claims)
Owners: Agent-Bridge = provider/model/tool execution with approvals; Pi-Agent = harness (state, budgets, checkpoints, evidence, permissions); Aetherius ONE = modes/presets in the IDE; Aetherius OS = local runtime/shell; Genesis = first-party models (text, vision, audio roadmap).

## 1. Generative capabilities (what can be generated)

| ID | Capability | First-party route | Open/local or provider route | Execution / gates |
|---|---|---|---|---|
| GEN-TEXT | Generate text, code, docs, translations, summaries | Genesis-Model (local presets, CPU/GPU) | Ollama local models; approved providers via ModelRouter | Agent-Bridge `/v1`; test/verify; no provider keys in client |
| GEN-IMAGE | Images, textures, icons, diagrams, sketch→image | Vision research (later) | **ComfyUI** (repo already forked) on GPU box; optional approved image APIs | job runs on GPU/Crabbox/owner box; outputs saved to workspace + provenance (model, seed, prompt, licence) |
| GEN-SOUND | Speech (TTS), transcription (STT), SFX, voice for assistant | Genesis-Human voice roadmap | Piper/Kokoro/Whisper local; provider TTS as approved option | TTS/STT tools via Agent-Bridge (`/v1`); attach to avatar |
| GEN-MUSIC | Songs, stems, loops, jingles, MIDI | — | MusicGen/AudioCraft-class local on GPU; approved music APIs | GPU job; provenance + licence; MIDI/audio written to workspace |
| GEN-APP | Scaffold/build apps (web, desktop, mobile), CRUD apps, dashboards | templates + Agent-Bridge generators | model-generated code + tools (npm/cargo/ci) | generated app builds in CI; smoke tests; deploy preview (Pages/Vercel MCP, owner-approved) |
| GEN-GAME | 2D/3D games, rules, assets | `aetherion-engine` / Godot (fork) / Three.js | model + engine templates | build + playable preview in browser; asset licences recorded |
| GEN-WEB | Websites, landing pages, docs sites, PWAs | static HTML/Vite generator → **GitHub Pages** | Vercel/Firebase hosting (via MCP, owner-approved) | build + Pages deploy workflow + live URL evidence |
| GEN-VIDEO | Video/animations (later) | roadmap | ffmpeg isn't on iPad; GPU box/local ffmpeg; approved video APIs | GPU/local execution; source + prompt provenance |
| GEN-3D | 3D models/avatars/scenes | Genesis-Human avatar | GLB/Three.js pipeline | validated GLB + preview |
| GEN-DATA | Synthetic data, tables, diagrams | Python tooling | local scripts | reproducible seed + tests |

**Rules for all generators:**
- Every artifact records: generator/model + version, prompt/inputs hash, seed, date, licence/provenance, output path. Nothing is presented as human-made or third-party-made falsely.
- Heavy generation (images/music/video/diffusion) never runs on iPad or GitHub-hosted CPU; it uses an owner-approved GPU box/Crabbox/VPS. No paid API calls without owner approval.
- Generated code/assets are untrusted until built/tested; generators propose, Agent-Bridge executes, Pi-Agent records evidence.
- The IDE/OS never embeds generator API keys; providers are resolved by Agent-Bridge at runtime.

## 2. Agentic styles (selectable modes)

| ID | Style | How it works | Harness/Bridge features used |
|---|---|---|---|
| AG-REACT | ReAct tool loop | think → call tool → observe → repeat, bounded steps | tool registry, step limits, approval gate, audit |
| AG-PLAN | Plan & execute | plan steps first, execute sequentially with checkpoints | Pi-Agent task board, checkpoints, planner |
| AG-ORCH | Orchestrator–workers | coordinator splits work; sub-agents parallel/sequential; aggregator verifies | Pi-Agent orchestration + budgets; Agent-Bridge parallel tool slots |
| AG-REVIEW | Evaluator–optimizer / independent review | implementer and reviewer are separate contexts/models; reviewer verdict required | Pi-Agent evidence + independent `verify()`; cannot self-approve |
| AG-TDD | Red → green → refactor | write failing test first, implement, run suite, repair | test runner tool, retries, evidence links |
| AG-SUPERVISOR | Supervisor loop | long-running monitor: inspect state, assign next task, escalate when stuck | Pi-Agent rounds/batch controller, stop conditions, budgets |
| AG-RESEARCH | Research-first | gather sources → evidence notes → decide/act | `research_run` (robots + fetch), second-brain index, citations |
| AG-CRAFT | Spec → task tree (Craft Anything style) | clean-room spec, task tree, criteria, build | Craft planner (`harness/craft.py`), criteria checks |
| AG-SAFE-EDIT | Constrained editing | expected-hash edits, conflict returns without mutation, no blind writes | Agent-Bridge safe-edit, atomic store, workspace confinement |
| AG-DEBATE | Multi-view debate/judge | several models/roles answer, judge selects or flags unknown | subagent extension / provider routing; decision engine (JEV/Laya) |
| AG-WIDE | Wide research / map-reduce | fan out many small searches/reads, reduce to report | subagent_parallel, pagination contract, budgets |
| AG-SIM | Simulation / experiment | hypothesise → run deterministic simulation → measure → iterate | kernel/sim compute, evidence ledger |

**Mode contract (every mode):** allowed tools, file scope, max steps, token/cost budget, approval policy, stop conditions, checkpoint cadence, evidence requirement, and the style's completion gate. Modes are chosen in Aetherius ONE and enforced by Pi-Agent/Agent-Bridge — never just a prompt label.

**Provider/model routing:** free/local first (Genesis-Model, Ollama), approved subscription/paid only with owner policy; router chooses model per task; no silent model switch violating cost/privacy policy.

## 3. Where each surface plugs in

- **Agent-Bridge:** provider/tool registry (370+ tools), ModelRouter, approvals, safe-edit, parallel slots, media job runner (GPU/Crabbox), MCP client for Supabase/Firebase/Vercel/GitHub servers.
- **Pi-Agent:** task board, budgets, checkpoints, failure-recovery, evidence/verification, round/batch controller, agentic-style definitions and stop conditions.
- **Aetherius ONE (IDE):** mode presets (Plan/ReAct/Review/TDD/Research/Craft/…), model picker, apply-diff approval, artifact gallery (image/audio/music/video/app/game/site), previews, deploy-to-Pages/Vercel actions.
- **Aetherius OS:** local runtimes (Ollama, ComfyUI, Piper/Whisper, Godot/aetherion-engine) and one-click install of their service units.
- **Aetherius Cloud:** identity/profile sync (one login), job/artifact sync, deploy previews.

## 4. Honest current state

- Text generation path exists locally (Ollama + Agent-Bridge verified; Genesis-Model trained-1m checkpoint).
- ComfyUI is forked on the account but not installed/wired; audio/music/video generators are not wired; app/game/website generators are templates + agent flows, not a finished product.
- The 13 agentic styles are a catalogue; most building blocks exist in Agent-Bridge/Pi-Agent, but the IDE mode presets and artifact gallery do not exist yet.
- No GPU media job has been run for this estate yet; no paid API has been called.
