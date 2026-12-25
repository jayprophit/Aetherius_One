# Phase 0 — Environment and repository baseline (read-only)

**Date:** 19 Dec 2026 · **Device:** iPad Pro (`iPad13,10`), iPadOS 27.2, inside the Pi app · **Method:** read-only tests in the session shell + authenticated GitHub API **reads** only. No repository, account or file in any existing project was modified.

## A. Pi runtime on this iPad (tested here)

| Capability | Result | Evidence |
|---|---|---|
| Shell | works | dash; `git` (libgit2), `curl`, `tar`, `zip/unzip` present |
| Python | works | 3.14.7; stdlib ssl/sqlite3/threading/asyncio/concurrent.futures OK; pip 26.2.1 pure-Python only; numpy/requests/yaml absent |
| Parallelism | threads only | ThreadPoolExecutor ran; `mp.cpu_count()` = 8; **no subprocesses**: `OSError [Errno 45] ios does not support processes` |
| Missing | node, npm, gcc, ffmpeg, native wheels; `ssh` binary fails to load |
| Disk | 104 GB free of 512 GB | `shutil.disk_usage` |
| Network | outbound HTTPS OK; api.github.com 200, openrouter.ai 200 | curl |
| GitHub API reads | work | `/user` → jayprophit, 613 public repos; repo metadata reads OK |
| GitHub API writes | **broken in-app** | POST/PATCH/PUT with JSON body → 400 "Body should be a JSON object" (4 endpoints). Workarounds: web UI in Pi browser (signed in), `extensions/repo_sync.ts` + `GITHUB_TOKEN` secret, Working Copy |
| Pi extensions | available | `subagents.ts` and `repo_sync.ts` added this session; tools listed; error paths tested |
| Skills / commands / HTML apps / widgets / background checks / Keychain secrets / Enclave keys / MCP client | available per app docs; not yet exercised except secrets path |
| Background execution | OS-limited | no services; background checks ≥15 min best-effort; GitHub Actions for real schedules |
| Working Copy / Files integration | **unverified here** (not visible to session shell) | to test on-device |
| Available providers | model providers configured in app settings; **not inspected** (no API key available to me) | test in Settings |
| Android | **not connected/verified** | pending |

## B. Existing repositories — live metadata (read-only, 19 Dec 2026)

| Repo | Size | Lang | Default branch | Last push | Licence | Open issues | Notes from API |
|---|---|---|---|---|---|---|---|
| Genesis | 782 KB | Python | main | 2026-12-17 | none | 2 | description "A.I"; secret scanning on |
| Agent-Bridge | 5.7 MB | Python | main | **2026-12-19** | none | 1 | "framework for connecting AI agents, models, tools and local resources through a unified runtime"; **secret scanning disabled** |
| Aetherius-OS | 11.4 MB | TypeScript | master | 2026-11-09 | AGPL-3.0 | 1 | "Ai operating system"; created from `google-gemini/aistudio-repository-template`; homepage aetherius-os.vercel.app |
| IDE-Workspace | 53.0 MB | TypeScript | master | **2026-12-18** | none | 1 | no description; **secret scanning disabled** |
| Universal-Bridge | 7.0 MB | C++ | main | 2026-12-01 | other (NOASSERTION) | 4 | "universal bridge for DAW's, Devices & other" |
| Poietek | 28.6 MB | TypeScript | main | 2026-10-21 | none | 16 | "Music production suite" |
| Materials-Atlas-Table-Codex---MAT | 164.9 MB | JavaScript | main | 2026-10-21 | none | 1 | "A detailed metrics of data" |

No GitHub Releases or tags were observed on these repos in earlier review; **not re-checked here**. README/architecture contents were **not** fetched in this pass — the earlier independent review (GAP-ANALYSIS-HANDOFF in the conversation) found: Genesis = 1.2M-param from-scratch LM prototype with one measured CPU run (held-out ppl 82–262, tool-format 0/4); Agent-Bridge = ~119K LOC Python with 2,183 tests passing on clean Linux but 32 Windows-coupled failures; Aetherius-OS = Vite/Tauri app suite with self-declared `NOT_RELEASABLE` gate; IDE-Workspace not standalone. Treat those as prior findings to re-verify, not as fresh measurements.

## C. Security observations from this read
1. **Unclosed gate:** Dec 18 remediation SEC-01–SEC-10 and the earlier independent review report exposed credentials in git history (`self-building-ai`: OpenAI key; `aetherial-platform`: GitHub token). Nothing checked here proves revocation. **Owner action required before granting new credentials.**
2. GitHub API shows **secret scanning / push protection disabled** on `Agent-Bridge` and `IDE-Workspace` (enabled on Genesis, Aetherius-OS, Universal-Bridge, Poietek, MAT). Recommend enabling on all.
3. No LICENSE on Genesis, Agent-Bridge, IDE-Workspace, Poietek, MAT; Universal-Bridge marks "Other"; Aetherius-OS AGPL-3.0. Decide per repo before outside collaboration.

## D. Proposed development location and baseline
- **Canonical workspace:** private repo `jayprophit/Pi-Agent` (created 19 Dec 2026; docs + registries + extensions). Everything new for the mobile foundation lives here; existing projects are only read until an audit of each is approved.
- **Registry reuse:** `registry/INFRASTRUCTURE.yaml` (INF-001…620), `registry/PATENTS.yaml` (PAT-001…090), `registry/CAPABILITIES.yaml`, `registry/RESOURCES.yaml` are the canonical registers for this programme; reconcile against any existing project registries before adding duplicates (per deep-dive: do not mint parallel INF/PAT ids — crosswalk instead).
- **State files to be created at Phase 1** (not yet): TASK_QUEUE, DECISION_LOG, TEST_EVIDENCE, HANDOFF.md under `state/` — mapped to MASTER_PLAN / REQUIREMENTS_REGISTRY (= INFRASTRUCTURE.yaml) / SECURITY_REGISTER (= SECURITY.md + CAP-… entries).

## E. Prioritised backlog (smallest useful first)

| # | Task | Depends on | Acceptance evidence |
|---|---|---|---|
| B0 | Owner revokes/purges two leaked credentials; enables secret scanning on Agent-Bridge + IDE-Workspace | owner | revocation confirmation; repo settings show enabled |
| B1 | Push staged `Pi-Agent` files (GitHub write path) | `GITHUB_TOKEN` secret or Working Copy | remote tree matches local; CI `validate` workflow runs green |
| B2 | Add `OPENROUTER_API_KEY` secret; run one live `subagent_run` and one `subagent_parallel` (2 agents) | B1 | tool output includes model id + token usage; recorded in CAPABILITIES.yaml |
| B3 | Phase 1 foundation prototype in pure Python stdlib: task record schema (json) + queue file + checkpoint save/resume + provider registry + permission gate file + evidence check refusing "complete" without recorded test output; tests | B1 | `python3 -m unittest` passes on device; independence test from SETUP_GUIDE §7 partly met |
| B4 | Backup: encrypted archive (AES-GCM via python stdlib? not in stdlib — use `hashlib`+`hmac`+pure-python? decide at design; else age-like not available) + **tested restore round-trip** documented | B3 | restore test log with hashes |
| B5 | Android/Termux: git + python installed; clone repo; handover read proven | owner device time | screenshot/text evidence; CAP record |
| B6 | OpenCode Go $10: verify provider exposed in this Pi build **before paying** | B2 | provider visible in Settings; cap set; balance top-up disabled |
| B7 | Audit Genesis, Agent-Bridge, IDE-Workspace, Aetherius-OS READMEs + tests against our registries; produce crosswalk (no new duplicate ids) | read-only | evidence-tagged report per repo, revisions listed |
| B8 | Own harness ADR comparing with Genesis/Agent Bridge modules | B3, B7 | ADR file; decision recorded |

## F. Smallest functional "Hermes-equivalent" foundation (candidate for first implementation)
Genesis identity record (id, aliases, devices, avatar version) · project memory folder + registries · task JSON + queue + checkpoints/resume · config + provider registry (free-first) · agent role registry (from `departments/departments.yaml`) · permission gate (deterministic L0–L7 map, evaluated outside model) · approval request records · audit log (append-only JSONL) · artifact hashes + evidence requirement · error/rollback notes · GitHub sync via `repo_sync` or Working Copy · encrypted backup + restore test · state import/export (zip of state/). No Hermes code, no Node, no external service.

## G. Proposed first controlled implementation + verification test
**Implement** `harness/` (pure Python, stdlib only, no subprocesses): `tasks.py` (create → in_progress → awaiting_evidence → verified; JSON file store with mkdir lock), `checkpoint.py` (save/restore state dict atomically via temp file + rename), `policy.py` (reads `policy.json`; `allow(agent, action, resource)` returning allow/deny/needs_approval; agents cannot write the policy file — enforced by refusing any path under `policy/` inside tool exec), `evidence.py` (`complete(task_id, evidence)` fails unless evidence file exists and matches recorded hash), `providers.py` (provider registry + free-first selection; network call injected as a function so tests run offline). `tests/` with `unittest`: 8 tests incl. resume-after-disconnect, duplicate-request idempotency (same task id cannot produce second completion), permission denial for undeclared action, refusal to complete without evidence.
**Verify:** run tests on this iPad → record command, output, pass counts in `registry/CAPABILITIES.yaml`; then a second agent (reviewer definition) reviews the code and tries to make a false completion, reporting whether it succeeded.
**Stop points:** anything needing money, new credentials, existing-repo writes, or network posting to third parties.

## H. Requested approval
Approve: (1) development location = `jayprophit/Pi-Agent` (+ `harness/` and `state/` inside it); (2) starting with B0–B4 in that order; (3) no changes to Genesis, Agent-Bridge, Aetherius-OS, IDE-Workspace, Universal-Bridge, Poietek, MAT until the B7 audit is delivered.
