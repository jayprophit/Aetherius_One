# Master to-do & progress tracker

Living document. Status: ✅ done (with evidence ref) · 🟡 in progress · ⬜ next · 🔵 owner input needed · ⛔ blocked.
Update after every session; evidence lives in `registry/CAPABILITIES.yaml`. Canonical map: `second-brain/INDEX.md`.

## 0. MVP — where we are now (19 Dec 2026)
MVP is **reached at the foundation layer**: repo live with all specs/registries; working gateway with live-verified OpenCode Go Flash/V4 Pro + free-only fallback; sub-agent teams; first-party harness v0.1 (30 tests OK) with live end-to-end loop and independent reviewer; encrypted backup + tested restore; second brain + to-do.

## 1. Owner-supplied material — coverage check ("is everything in?")
| Supplied input | Applied where | Status |
|---|---|---|
| Hermes Live Agent Complete Guide v1.0 ZIP (Nat Atlas) | converted text in workspace; `research/HERMES_PI_GAP_ANALYSIS.md`; procedures in `docs/SETUP_GUIDE.md`; not installed/executed | ✅ |
| Aetherius_ONE_Mobile_Setup_Guide.md / Pi_Bootstrap_Prompt.md | referenced + superseded by `docs/SETUP_GUIDE.md` (same stages, real device facts) | ✅ |
| Genesis_Mobile_Aetherius_Deep_Dive.md + Genesis_Research_Link_Register.csv | verbatim in `research/genesis/`; abstract in `docs/GENESIS_DEEP_DIVE_ABSTRACT.md`; concepts in `docs/GENESIS_RECOVERED_IDEAS.md` | ✅ |
| Master Build Prompt (§1–26) | `docs/MASTER_BUILD_PROMPT.md`; Phase 0 report `docs/PHASE0_BASELINE.md` | ✅ |
| Full conversation requirement batches (INF-001…620) | `registry/INFRASTRUCTURE.yaml` (620 sequential ids) | ✅ |
| Patent research batches (PAT-001…090) | `registry/PATENTS.yaml` | ✅ |
| Open-resource lists (GitHub/HF/datasets/security/science…) | `registry/RESOURCES.yaml` + rubric + lifecycle | ✅ |
| Polsia-inspired mechanisms / departments / workforce | `departments/departments.yaml`; SPEC §4–5, §16 | ✅ |
| God's Eye, JARVIS, UCE, permissions, finance mandates, harness plan, UCSE, quantum/ternary/time-crystal, Genesis ideas | `docs/MASTER_SPEC.md` §6–§24 | ✅ as specification |
| Dedupe rule ("don't duplicate work") | `second-brain/` + `registry/COMPONENT_MAP.yaml` | ✅ |
| Obsidian / Graphite / Demobase | `registry/RESOURCES.yaml` (candidate/unverified); `second-brain/README.md` vault design | ✅ registered 🔵 identity for Graphite/Demobase needs owner |
| REA (Reverse Engineer Anything) | `second-brain/notes/REA.md`; `registry/COMPONENT_MAP.yaml`; `registry/RESOURCES.yaml`; `INF-018` | ✅ specified |
| Craft Anything | `second-brain/notes/CRAFT-ANYTHING.md`; component map; `INF-019` | ✅ specified |
| OpenCode Go + DeepSeek V4.1 Flash / V4 Pro ($10) | gateway live-verified (CAP-AGT-0007) | ✅ |
| JEV (own free version) | `harness/decision.py` + 11 tests; note `second-brain/notes/JEV.md` (CAP-HRN-0004) | ✅ |
| Laya | unverified placeholder note `second-brain/notes/LAYA.md`; identity unknown | 🔵 owner input needed |
| Hive Mind REA Template ([jayprophit/hive-mind](https://github.com/jayprophit/hive-mind)) | inspected read-only; reuse map in `second-brain/notes/HIVE-MIND-REA-TEMPLATE.md`; COMPONENT_MAP/RESOURCES updated (CAP-KNW-0004) | ✅ |

## 0b. Scope decision (owner, 19 Dec 2026)
**Android deferred** until the Pi-Agent build is complete. The Android/Termux node, Orbot/onion routing on Android, and Android device tests are parked in §Device-dependent (later date), not blockers. Everything on iPad Pro + GitHub Actions (remote) continues.

## 2. Build backlog (senior-dev order)
**P0 — done**
- ✅ GitHub repo live + manifest + push (CAP-INF-0008)
- ✅ Model gateway: Go primary, V4 Pro advanced, free-only fallback, session header, usage tool (CAP-AGT-0003/0005/0007)
- ✅ Independent sub-agents incl. parallel (CAP-AGT-0001, live CAP-AGT-0007)
- ✅ Harness v0.1: store/policy/tasks/providers/cli/vault + 30 tests (CAP-HRN-0001)
- ✅ Live harness loop w/ reviewer verdict + idempotent repeat (CAP-HRN-0002)
- ✅ Encrypted backup + tested restore on real state (CAP-HRN-0003)
- ✅ Second Brain + to-do + component map + Obsidian/Graphite/Demobase registered (CAP-KNW-0002)
- ✅ REA & Craft Anything entries added (CAP-KNW-0003)

**P1 — next (do without waiting)**
- ✅ Laya decision engine (soft-evidence alternative to JEV) — harness/decision.py evaluate_laya + 6 tests (CAP-HRN-0005)
- ✅ Second-brain SQLite FTS5 index (harness/kbindex.py; hive pattern reused) + 3 tests (CAP-HRN-0006)
- ✅ Browser pagination contract (harness/pagination.py) + 3 tests; bug fixed: loop didn't stop when done (CAP-HRN-0007)
- ✅ Skills registry loader (harness/skills.py, Agent Skills-compatible SKILL.md, rejects unrestricted permissions) + 3 tests (CAP-HRN-0008)
- ✅ GitHub Actions runs the harness tests (validate.yml)
- ✅ Harness-native HTTP adapter harness/llm.py + harness_llm bridge tool — LIVE call via harness to Go V4 Pro (333 tok, $0, billing_source go); quota→free-only fallback tested (CAP-AGT-0010)
- ⬜ Investigate `python3 -m harness.cli` segfault (embedded runpy); fallback = `main([...])`
- ✅ Reviewer-agent review retry (1600 tok): verdict INCONCLUSIVE → 3 findings; TOCTOU + gating + locking/fsync fixed, 2 tests added; identity authenticity recorded as accepted limitation pending signed receipts (CAP-AGT-0009)
- ✅ Signed execution receipts: extensions/receipts.ts receipt_sign/receipt_verify (Secure Enclave P-256, WebCrypto verify) — live sign+verify valid (CAP-HRN-0009)
- ✅ Aetherius ONE Mission Control MVP: harness/dashboard.py → self-contained HTML snapshot (620/90/30caps/1 task/audit/usage), 3 tests (CAP-HRN-0010)
- ✅ Approval inbox MVP: harness/approvals.py owner-only approvals, single-use consume, audit trail, 3 tests (CAP-GOV-0001)
- ⬜ `harness` → Android/Termux port: install git+python, clone, run 30 tests
- ⬜ GitHub Actions: run harness tests + registry validation on push (validate workflow extended)
- ⬜ Port hive-mind knowledge.db builder (`scripts/build_index.py`) to index second-brain + docs; don't build another search engine
- ⬜ Skills/plugin minimal manifest loader (Agent Skills-compatible import → UCE spec) + tests
- ⬜ Browser pagination contract module (cursor/checkpoint/dedupe) with tests

**P2 — product layer**
- ✅ Aetherius ONE minimal web UI (read-only dashboards from registries + task board) — harness/dashboard.py (CAP-HRN-0010); next: generate on demand via tool + GitHub Pages/Working Copy
- ✅ God's Eye MVP snapshot: usage meters folded into Mission Control (live rolling 4%/weekly 1%/monthly 0% shown) (CAP-HRN-0012); watcher/alerts still next
- ✅ JARVIS text MVP: harness/jarvis.py intent router (status/tasks/task/route/help) via Laya, 5 tests (CAP-HRN-0011); voice later
- ✅ mission_control tool: regenerates dashboard with live Go usage meters + shows in-app panel (CAP-HRN-0012)
- ⬜ Encryption key from Keychain secret HARNESS_BACKUP_KEY wired to CLI backup command (currently passphrase param/env only)
- ✅ REA workbench MVP: harness/rea.py read-only authorised inspection → VERIFIED/INFERRED/UNKNOWN spec md+json, 3 tests (CAP-REA-0001)
- ✅ Craft Anything planner MVP: harness/craft.py spec → parent+5 child harness tasks with clean-room criteria, idempotent, 2 tests (CAP-CRAFT-0001)
- ⬜ Second-brain graph export (nodes/edges JSON from registries) → Obsidian graph view; optional Graphite/Demobase import/export

- ✅ Web access MVP harness/web.py (real fetch, limits, injection flags; live example.com) (CAP-WEB-0001)
- ✅ Ops & Full-stack catalogue: onion/Tor, data analysis, DevOps/CodeOps/MLOps/AIOps, containers/Docker/K8s (remote-only decision), Ordinals/opcodes (research), stacks (CAP-KNW-0005)
- ⬜ Tor/onion routing on Android node (Orbot + SOCKS5 fetch adapter) — when phone available
- ⬜ web/ project scaffold (FastAPI + React/Vite consuming dashboard snapshot) built in Actions — when UI grows beyond static page
- ⬜ Container build pipeline (Dockerfile + compose + k8s manifest, built by Actions) — when a deployable service exists

- ✅ Brave Search API client + robots_allowed helper harness/search.py (5 tests); **live test skipped by owner 19 Dec 2026 — Brave free plan needs card in Stripe checkout; fallback = SearXNG/other keyed APIs** (CAP-WEB-0002)
- ✅ Brave/deep-research/monetisation policy note (lawful paths only; traffic-sharing apps & deceptive scraping rejected) (CAP-KNW-0006)
- ⬜ Deep-research pipeline wired as agent tool (search→robots→fetch→evidence note→task) — next
- ⬜ Live Brave test once BRAVE_API_KEY is in Settings → Secrets (owner action)

- ✅ Coverage audit `docs/COVERAGE_AUDIT.md`; foundation zip registered in second-brain (not absorbed; IDE-Workspace track) (CAP-KNW-0007)
- ✅ Deep-research pipeline MVP harness/research.py (2 tests) — wiring as tool next (CAP-WEB-0003)
- ⬜ Wire research_run as an extension tool + CLI command; first live Brave run after BRAVE_API_KEY
- ⬜ Harness-native HTTP provider adapter (removes last Pi dependency in model path)
- ✅ kb-build / kb-search CLI commands added
- ✅ Mission Control artefact generated in CI (upload-artifact mission-control) (CAP-WEB-0004)
- ✅ web/ MVP read-only router (web/app.py, 3 tests) + SSRF guard in web.fetch_text (reviewer #3 finding fixed) (CAP-HRN-0013)
- ⬜ web/ FastAPI+React/Vite upgrade on Actions; Mission Control CI artefact already done

**Device-dependent / deferred (not code)**
- ⏳ **ANDROID DEFERRED (owner 19 Dec 2026)** — Termux node, Orbot/onion on Android, device tests: add at a later date, not blockers
- ⏳ Voice/camera JARVIS, God's Eye watcher/service (needs host), marketplace, blockchain/Nostr adapters — specified, not built

- ✅ God's Eye live sources: harness/live.py + mission_control fold (real endpoints: Go models 38, OpenRouter 479/14 free, GitHub 614 repos; HTTP status+latency per source; errors recorded) (CAP-GE-0001)
- ⬜ God's Eye watcher/scheduled collection (needs host/Actions)
- ⬜ Live data in JARVIS replies (status currently from local registries only)

**Owner actions / open questions**
- 🔵 IDE-Workspace mobile-agent track (zip M0→M1) needs a session scoped to that repo; never master branch
- 🔵 Optional: add BRAVE_API_KEY (Brave Search API free tier account) to Settings → Extensions and skills → Secrets for web search
- ✅ Graphite = graphify (owner confirmed) — registered as candidate graph layer; reuse, don't rebuild
- ✅ Laya = alternative to JEV (owner confirmed) — implemented as soft-evidence engine (CAP-HRN-0005)
- 🔵 Delete old token `Aetherius-Pi-Agent` (expires 26 Dec, mis-scoped, unused now)
- 🔵 Confirm SEC-01…SEC-10 closure (two leaked historical credentials) + enable secret scanning on Agent-Bridge & IDE-Workspace; licence decisions
- 🔵 Decide role of `Aetherius_One` repo (currently untouched)
- 🔵 OpenRouter free tier resets daily (50/day); add credits only if owner chooses (gateway stays free-only regardless)

## 3. Working rules for the loop (senior-dev autonomy)
Plan → identify owner in COMPONENT_MAP → build smallest testable slice → run tests on device → record CAP entry w/ evidence → refresh manifest → push via repo_sync → update TODO/HANDOVER/DECISIONS → next item. Never force-push; never touch other repos; never spend; ask only for owner-only blockers (keys, money, identity of unknown tools).

## Round 9 operational blockers
- [x] Reserve before synthetic execution; emergency stop blocks execution; durable recovery/accounting.
- [x] Budget-gated Python provider lifecycle under mocked transport; disable unbudgeted TS/bridge transport.
- [x] Exact staging/amendment trust and handover/budget validation.
- [x] Global dependency graph and safe atomic assessment reports.
- [x] 620-INF machine-readable crosswalk and real Pi-Agent static assessment.
- [ ] Secure Enclave owner challenge/response for budget recovery and consequential approvals.
- [ ] Cross-runtime one-use TypeScript→Python reservation protocol (until then TS transport disabled).
- [ ] Isolated worker before any imported project execution.
- [ ] Owner approval for TASK-PROPOSAL-R9-001 and first supervised real task.

## Round 10 follow-ups
- [x] Explicit attribution vocabulary; no autonomous-execution relabelling.
- [x] iPad app (`/aetherius`) and JSON ops for project selection/task create/start/cancel.
- [x] Evidence-bound crosswalk: 13 INF mapped, 607 preserved unmapped.
- [x] Capability reconciliation notes + Pi-Agent backlog PI-001…PI-006.
- [ ] Independent review walking through the iPad app JSON contract.
- [ ] Owner approval for PI-001/PI-003 before TypeScript budget protocol work.

## Round 11 (PI-004 / PI-005) — implemented, self-tested
- [x] Mission Control derives verified/stale status from the authoritative validation gate and shows reasons.
- [x] CI crosswalk guard checks mapped paths/tests/fields/counts and blocks evidence-free operational claims.
- [ ] Independent review of Round 11 commit; PI-001/PI-002/PI-003 remain owner-approval pending.

## Round 13 (Phase 1 slice) — self-tested
- [x] Structural schema validation for registries, crosswalk, backlog, project/budget/task state; CI step.
- [x] task.list(status="verified") excludes stale verification after gate check.
- [x] Honest milestone/release map (`docs/MILESTONE_STATUS.md`).
- [ ] PI-003/PI-008 Secure Enclave owner/reviewer challenge-response; PI-002 isolated worker; independent review pending.
