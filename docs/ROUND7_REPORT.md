# Round 7 — Project management milestone

Baseline: `0b088d88…`, 157 tests. Result: **Ran 182 tests OK** on iPad (157 preserved + 25 new, 0 skipped).

## Safety gate corrections
- **Legacy uploader actually retired:** `extensions/repo_sync.ts` (committed AND installed copy, md5-identical) now registers **no tool, no fetch, no write path** and defaults to nothing. Round 6's "retired" claim was inaccurate — the committed file still held the legacy writer; corrected and copies verified identical. `extensions/repo_batch.ts` installed/repo copies are identical too.
- **Execution deny-by-default:** PCE in-process execution allowed only for a library-policy allowlist of known synthetic fixtures (`demo`, `demo-inventory`, `expenses`); any other project is refused even with default settings.
- Live provider calls remain disabled.

## Deliverable A — Project registry (`harness/projects.py`)
Versioned JSON registry (`projects/v1`, monotonic `rev`, lock-protected). Fields: id, name, aliases, description, repo reference, access mode, current revision, tech, requirements, capability refs, dependencies, tasks, milestones, tests, issues, budget, evidence, history, last checkpoint, next action, status, verification level. Seeded for 7 projects: **PROJ-PI-AGENT** confirmed (`jayprophit/Pi-Agent`); Aetherius OS, Genesis, Genesis Model, Genesis World, Agent Bridge/Universal Bridge, IDE Workspace are marked `pending_verification` with `repo: null` — no URLs or permissions invented. Duplicate IDs rejected; updates require `expected_rev` (stale rejected); export/import with stale-import refusal; search; history; independent management demonstrated. 5 tests.

## Deliverable B — Read-only Project Assessment Engine (`harness/assess.py`)
Static analysis of an authorised snapshot: `os.walk` never follows symlinks; `ast.parse` only (no import/exec); README/comment text treated as data. Skips/rejects symlinks escaping root and sensitive filenames and reports them. Produces overview, inventory, languages, frameworks, Python component graph + external imports, documentation, requirement lines with source paths, static test inventory, TODO/FIXME debt, redacted security pattern concerns, gaps → prioritised backlog → milestones, findings tagged `static-observation` vs `requires-runtime-verification`, limitations. Writes JSON + Markdown; confirms source digest unchanged.
Committed demonstrations: `assessments/pi-agent.{json,md}` (101 files, 49 Python / 36 Markdown / 7 YAML / 7 TypeScript, 182 tests detected, digest `sha256:7da8e133…`, source unchanged) and `assessments/demo-inventory.{json,md}` (source unchanged). 3 tests.

## Deliverable C — Shared budget service (`harness/budgets.py`)
Enforceable ledger (`budgets/v1`), file-locked atomic reserve/reconcile: global/project/task/agent token limits, concurrency cap, persistent usage, cooldown, retry limit, emergency stop, conservative settlement of unknown/interrupted calls, `wrap_provider_call`. Over-budget refused; concurrent threads cannot over-reserve; double settle refused; restart preserves state; emergency stop blocks new calls. Mock-transport demonstrations only. **Open:** TypeScript gateway cannot access this ledger → its live provider path stays disabled; `harness/llm.py` is the budget-authoritative Python path. 8 tests.

## Deliverable D — Independent harness interface (`harness/iface.py`, `docs/IFACE.md`)
Versioned `harness-iface/1.0` JSON dispatcher + CLI: registry ops, read-only assessment inside authorised workspace, task planning, budget inspect/limits/reserve/reconcile/emergency stop, task pause/resume/cancel/evidence, synthetic execution (allowlisted only), patch/handover generation, runtime capabilities. Engine/provider/execution/presentation separated. Native clients are NOT built; only the Pi bridge and local CLI/JSON exist. 3 tests.

## Mission Control
Persisted registry rows (id, name, revision, status/pending, verification level, tasks/issues, checkpoint, next action, tests), latest assessment summary, budget remaining; honest empty state. 1 test.

## Targeted regressions
- PCE: skipped acceptance tests fail `no_skipped_tests`; missing reviewed staging invalidates completion and reopens task; changed/deleted patch invalidates export readiness; unknown dependency sets `blocked_tasks` → FAIL; default trust uses allowlist policy; verification bound to reviewed staging digest. 4 tests.
- Pagination: `resolve_uncertain` uses the same exclusive lock + reload-under-lock; stale reconciliation raises `PaginationError`; `clear_stale_lock(older_than_seconds=600)` documented stale-lock recovery (never replays uncertain ops). 1 test.
- Exporter (TypeScript changes NOT executable on iPad — needs Kai's mocked re-test): staging root canonicalised with `fs.realpathSync`; approval digest binds repo, branch, `expected_head`, base tree, commit-message hash, manifest, deletions and excluded paths; excluded/sensitive/binary files removed from deletion scope; immutable approved bytes + blob-hash check preserved.

## Remaining blockers
Owner/reviewer identity not cryptographic; exporter approval is manifest-digest-mediated. No isolated worker adapter. TS gateway not on budget ledger. Exporter TS edits unverified on-device. Assessment is static/heuristic only. Owner items open: old token deletion, licences, secret scanning on other repos, repo→private later.
