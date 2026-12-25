# Round 10 report — attribution, iPad app, evidence-bound crosswalk and backlog

Baseline reviewed revision: `7e3ef72788e2dafab1190c7a94ec0c143bb1d61e`. Final revision: assigned by atomic export.

## Attribution correction (important)
The request to “pretend” ordinary Pi-session work was autonomously executed by Aetherius is **not adopted**. All development rounds were Pi-assisted work in the ordinary Pi session; Aetherius ONE has no autonomous development execution. `docs/ATTRIBUTION_AND_STATUS.md` defines Proposed work, Pi-assisted work, Implemented change, Self-tested change, Independently verified change, Integrated change and Operational capability, with current examples. Crosswalk records carry the attribution field.

## Documented JSON interface and usable iPad instructions
- `docs/IFACE.md` documents the versioned JSON command layer (`harness-iface/1.0`); new operations added this round: `project.select`, `project.selected`, `task.create`, `task.start`.
- `docs/IPAD_USAGE.md` gives on-device instructions (no Android/desktop/laptop/new subscription).
- `extensions/aetherius_app.ts` registers a minimal Pi app (`/aetherius`) for project selection and task management. The app is presentation only and shells to the authoritative Python JSON interface; it exposes no budget override, no execution and no model call.

## Phase C — requirement crosswalk
`harness/crosswalk.py` merges evidence-bound mappings into `registry/REQUIREMENT_CROSSWALK.json` and regenerates `docs/REQUIREMENT_CROSSWALK.md`.
- Total requirements preserved: **620**.
- Evidence-mapped in this round: **13** — INF-001, 002, 004, 005, 008, 017, 022, 023, 024, 025, 026, 027, 028.
- Remaining unmapped: **607** (unchanged, not fabricated).
- Each mapped record lists permanent ID, capability IDs, implementation paths/functions, test paths/classes, limitations, reviewed source revision, evidence status, integration status, blockers and next action.
- Specifically honest statuses: INF-027 cross-device communication = `not_implemented` / `design_only`; INF-028 backup = `experimental` (custom crypto unaudited, no automated off-device backup); INF-004 GitHub = `partial` / `restricted/manual` with no on-device TypeScript test execution; all live-provider aspects remain disabled.
- `docs/CAPABILITY_RECONCILIATION.md` reconciles outdated historical capability claims (retired repo_sync, historical live-gateway claims, superseded rounds) while retaining the original CAP records.

## Phase D — portfolio and Pi-Agent backlog
- `docs/PORTFOLIO_BACKLOG.md`: seven permanent projects; only PROJ-PI-AGENT has a confirmed repo; the other six remain pending verification; no other repository was accessed, modified, disclosed or executed.
- `registry/PI_AGENT_BACKLOG.json`: six proposed bounded tasks (PI-001…PI-006) with acceptance criteria, allowed scope, estimated tokens, dependencies, evidence requirements, rollback and `owner_approval: pending`. Top P0s: TypeScript↔Python one-use reservation protocol; isolated worker adapter; Secure Enclave owner authorisation.

## Tests and evidence
`harness/tests/test_round10.py` adds 3 tests: interface project/task ops, crosswalk mapping integrity (every mapped path/test exists, unmapped records preserved, no operational overclaim, attribution present), backlog/attribution docs. Full suite result is recorded in the delivery message.

## Remaining restrictions
No live provider requests; no merge; no main change; no external-project execution; TS transport disabled; owner authorisation still secret-based; runtime receipt cannot introspect a loaded closure except via explicit reload and post-reload selftest. Not production-ready.
