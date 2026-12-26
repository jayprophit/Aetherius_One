# Stage 38 — Authoritative programme control synchronisation (P0)

Baseline: `jayprophit/Aetherius_One` main `48b32b0c001404d5951defb14e7d8412a3611b1a0825203078de6aee6f69d208`.

## 1. Defect reproduced

| Measure | Before | After |
| --- | ---: | ---: |
| `programme/TASKS.json` tasks | 161 | 161 |
| Control-state registered tasks | 10 | **161** |
| Control-state revision | 40 | **197** |
| Control-state blockers | 0 | **6** |
| Completed tasks | 10 | 10 (preserved) |
| Queued tasks | 151 (unregistered) | 151 (registered) |
| Journal events | 40 | 197 (all digests valid) |

The 151 queued tasks existed only in the registry file and were absent from the
ProgrammeControlStore authoritative state. The control-state blocker registry was
empty despite six known open/partial blockers in `programme/tracking/blockers-register.json`.

## 2. Implementation

New `harness/programme_sync.py` uses only the existing `ProgrammeControlStore` APIs:

* `analyse_tasks`: schema validation, duplicate ID detection, unknown dependency
  detection, deterministic dependency-cycle detection, and status/evidence rules
  (completed tasks require completion evidence; queued tasks cannot carry completion
  data).
* `build_plan`: non-mutating dry-run plan comparing the registry with control state;
  detects conflicts against already-registered records; preserves the 10 completed
  tasks and their evidence; plans missing tasks and missing blockers.
* `apply_sync`: registers only missing tasks in dependency order through
  `register_task`, registers missing blockers through `register_blocker`, writes an
  auditable receipt with before/after state, plan digest, verification flags and
  receipt digest. Partial failure returns a receipt and is resumable by re-running
  because registration is idempotent.
* Blocker mapping preserves source fields (`affects`, `evidence`,
  `required_action`) and maps the six existing blockers to valid blocker-resolution
  registry categories/strategies (e.g. BLK-001 missing_verification, BLK-002
  missing_acceptance_criteria, BLK-004/005 platform_restriction).

No second task or blocker authority was created.

## 3. Applied state and evidence

Applied to `programme/control-state/programme-control.json` and
`programme-events.jsonl`; receipt:
`programme/reconciliation/stage38-control-sync-receipt.json`.

Verification recorded in receipt: 161 tasks, 10 completed / 151 queued, 6 blockers,
197 journal events all digest-valid, completed evidence digests preserved. A second
run registers 0 tasks / 0 blockers and leaves state and journal byte-identical.

## 4. Tests

* `harness/tests/test_programme_sync.py` — 9 tests: dry-run non-mutation and plan;
  full apply + completion/evidence/journal preservation; idempotent second run;
  conflict detection; duplicate IDs / unknown dependencies / cycles; queued and
  completed status semantics; blocker mapping/idempotence; injected partial failure
  and resume; concurrent thread application.
* `harness/tests/test_stage38_requirements_baseline.py` — 3 tests verifying the
  recovered 620-record requirement baseline.
* Existing `harness/tests/test_programme_control.py` — 7 tests (6 pass, 1 process
  test skipped on iOS) still pass.

Local execution (iPad, Python 3.14, stdlib only): new 12 tests pass; existing suite
unaffected.

## 5. Original requirements baseline recovery (P0)

Recovered and structurally verified:

* `audit/2026-12-25/requirements_baseline.json` — 620 unique records, `INF-001`..`INF-620`,
  source revision `f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6`.
* `programme/recovered/REQUIREMENT_CROSSWALK.recovered-fd11f78.json` and
  `registry/REQUIREMENT_CROSSWALK.json` are byte-identical
  (SHA-256 `50ca97b76dd8453fd33713017f6dbac2e4e60a832815174b7899e7c0247afda1`),
  620 records, IDs match the baseline exactly.
* 585/620 have no evidence_status (title-only), 620/620 have no description or
  acceptance criteria fields; 35 carry partial/experimental/not_implemented status;
  0 independently verified.
* Pi-Agent repository is HTTP 404, but its recovered crosswalk and mirror manifest
  are retained in the canonical repository. No replacement requirement IDs were created.

Receipt: `programme/reconciliation/stage38-requirements-recovery.json`.

## 6. Verification boundary

Observed locally; CI result recorded after push. This stage does not claim runtime
functional integrations (Genesis inference, kernel compute, MAT CI, virtual
infrastructure, five-repository interoperability) as completed. Independent
acceptance remains 0/620; task completion remains 10/161 (registration 161/161).
