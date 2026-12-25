# Round 22 report — Project Completion Engine, durable workflows and isolation

## Baseline
- Repository: `jayprophit/Pi-Agent`, branch `foundation-hardening`
- Baseline commit: `91b44f316b8051b8af995a9c2f1bc0c50263a2ed`
- Baseline suite: 248/248 passing (232 original regressions + 16 Round 21 integration tests)
- Verified: `JsonExecutionStore` remains the single writable execution-accounting authority.
- No blocking Round 21 defect was found requiring modification of its accounting model.

## Implemented

### Project Completion Engine (PCE)
Extended `harness/project_engine.py` without creating a competing engine:
- Lifecycle remains trusted-synthetic only; untrusted trust modes and unsupported execution refuse.
- Checkpoints now bind project, workflow, workspace, repository/source revision, staged snapshot,
  evidence manifest and change proposal.
- Staging is copied through logical workspace confinement (`harness/workspace.py`), excluding
  protected/credential files and symlink escapes; the original project is never modified.
- Optional Round 21 authority preflight: when supplied with a `BudgetService` and reservation, PCE
  refuses execution unless the reservation is active, bound to the same project/task and no
  emergency stop is active.
- Produces a structured `CHANGE_PROPOSAL.json` and `COMPLETION_REPORT.md` with baseline revision,
  added/modified/removed files, acceptance criteria/results, test output, evidence references,
  known limitations, risk assessment, remaining tasks, recovery instructions and handover.

### Durable workflow and task state
Extended `harness/workflow.py`:
- `WorkflowStore` (state `workflows.json`, schema `workflows/v1`) with permanent `WF-####` IDs,
  trace IDs, explicit ordered lifecycle (`defined → planned → reserved → running → reconciled →
  verified → completed`) plus `blocked`, `failed`, `cancelled`, `uncertain`, checkpoints, history
  and audit events.
- `WorkflowEngine` facade for planning (dependency ordering + cycle/missing rejection), create,
  execute/resume, cancel and status.
- Existing `workflow.run` remains the durable checkpoint runner (same `workflow-*.json` files and
  output shape), now serialised with a run lock, synced to the workflow registry, and enforcing:
  stale source-revision rejection, cancellation events, emergency stop, active/bound reservation
  before execution, accounting failure invalidation, and fail-closed validation.
- Failed/cancelled/blocked/uncertain work is never converted into successful completion.
- Worker execution contracts are prepared in `harness/workers.py`; connected workers remain disabled.

### Project and workspace isolation
Added `harness/workspace.py`:
- `Workspace` canonical realpath confinement, absolute-path/traversal/backslash rejection, symlink
  escape protection, protected/credential exclusions and safe staging preparation/cleanup.
- `WorkspaceRegistry` durable per-project workspace roots and cross-project access rejection.
- Explicit capability statement: logical path confinement only, **not** an OS sandbox; isolated
  worker requests fail closed (`require_isolated_worker`).

### Evidence and completion verification
Added `harness/evidence.py`:
- Evidence records bound to project/workflow/task/agent/repo/revision/workspace/attempt/acceptance
  and artefact digest; rejects missing, malformed, changed, traversal, symlink, stale, wrong-task,
  wrong-project and wrong-revision evidence.
- `verify_completion` aggregates verdict, tests (non-zero, passing, no skips), acceptance criteria,
  task verification, evidence and optional publication approval.
- `harness/validation.py` extended to verify bound evidence manifests, workflow failure/uncertain/
  cancelled/blocked states, project/workflow identity and change proposals when present.

### Controlled change production
Added `harness/changes.py`:
- Builds/writes read-only change proposals and completion reports; verifies proposal digest and
  rejects stale baselines/conflicting changes.
- Publication approval requests/consumption use the existing `Approvals` inbox bound to exact
  proposal digest, resource and task, with expiry and single-use enforcement.
- Direct publication is always refused; repository publication remains the existing `repo_batch`
  dry-run → `APPROVE <manifest_digest>` → `expected_head` owner protocol.

### Mission Control
Extended `harness/dashboard.py` observationally with workflow progress, next eligible task,
pending/blocked tasks, uncertain operations, required approvals, recent failures, recovery
requirements, acceptance criteria and the status taxonomy (Defined / Implemented / Tested /
Operationally verified / Blocked / Deferred). No independent writable state.

### Interface
Added JSON interface operations: `workflow.create/status/list/cancel/execute/plan`,
`workspace.allocate/status/verify`, `evidence.verify`, `completion.verify`,
`change.verify/request_approval/authorise_publication/publish` (publish always refused), and
`worker.contract/dispatch` (dispatch fails closed). Capabilities now report logical confinement,
no OS sandbox, durable workflows, connected workers disabled and live providers disabled.

## Verification and acceptance matrix

| # | Required scenario | Test |
|---|---|---|
| 1 | Successful synthetic end-to-end PCE lifecycle | `test_synthetic_end_to_end_pce_lifecycle_and_change_proposal` |
| 2 | Workflow recovery after interruption/reinitialisation | `test_workflow_recovery_after_interruption_and_reinitialisation` |
| 3 | Dependency enforcement and cycle rejection | `test_dependency_enforcement_and_cycle_rejection` |
| 4 | Duplicate task execution/finalisation rejection | `test_duplicate_task_execution_and_finalisation_rejection` |
| 5 | Cross-project workspace access rejection | `test_cross_project_workspace_access_rejection` |
| 6 | Path traversal and symlink escape rejection | `test_path_traversal_and_symlink_escape_rejection` |
| 7 | Staging isolation and original preservation | `test_staging_isolation_and_original_file_preservation` |
| 8 | Stale repository revision rejection | `test_stale_repository_revision_rejection` |
| 9 | Invalid/mismatched evidence rejection | `test_invalid_or_mismatched_evidence_rejection` |
| 10 | Failed acceptance criteria preventing completion | `test_failed_acceptance_criteria_preventing_completion` |
| 11 | Cancellation and emergency-stop enforcement | `test_cancellation_and_emergency_stop_enforcement` |
| 12 | Uncertain outcomes require recovery | `test_uncertain_outcomes_require_recovery_not_automatic_success` |
| 13 | Approval binding and expiry enforcement | `test_approval_binding_and_expiry_enforcement` |
| 14 | Unauthorised publication rejection | `test_unauthorised_publication_rejection` |
| 15 | Unsupported execution capabilities fail closed | `test_unsupported_execution_capabilities_fail_closed` |
| 16 | Unified Round 21 accounting authoritative | `test_unified_round21_accounting_remains_authoritative` |
| 17 | Mission Control authoritative visibility | `test_mission_control_reports_workflows_recovery_and_approvals` |
| 18 | Concurrent workflow attempts / no duplicate charge | `test_concurrent_workflow_attempts_no_duplicate_charge` |
| 19 | Project workflow workspace isolation / authorisation | `test_project_workflow_workspace_isolation_and_authorisation` |

- Full suite: **267 tests pass** (248 baseline + 19 Round 22 tests), 0 failures, 0 skipped.
- `harness/schema.py` (including optional workflow/workspace state validation),
  `harness/crosswalk.py --check` and Mission Control generation pass.
- Live providers, `harness_llm`, connected workers and external project execution remain disabled.
- `main` remains unchanged.

## Known limitations and remaining defects
- **No OS/process/container sandbox** on the iPad/Python runtime; in-process execution remains
  restricted to trusted synthetic fixtures. Genuine isolated execution is Round 23.
- Repository revision identity for synthetic fixtures is the canonical snapshot digest; real git
  commit binding for external repositories requires the Round 23 worker/repository adapter.
- Approvals use the existing owner key / inbox model; cryptographic owner/reviewer signing UX and
  key-loss recovery remain a Phase 1 open item (existing limitation, not introduced here).
- Mission Control is read-only static HTML; live streaming/native clients remain future work.
- No unresolved blocking defect was identified within Round 22 scope.

## Operational capabilities
- Trusted synthetic PCE completion end to end with durable workflow state and restart recovery.
- Logical per-project workspace confinement and staging isolation (explicitly not OS isolation).
- Bound evidence verification, completion gate, change proposal generation and approval-bound
  publication authorisation (no direct write).
- Round 21 execution controls enforced around workflow/PCE execution; no second accounting authority.

## Round roadmap
- **Round 21 — Unified execution authority:** complete (248 tests at delivery).
- **Round 22 — PCE, durable workflows and isolation:** complete within the stated runtime limits
  (267 tests).
- **Round 23 — Agent Bridge, worker contracts and genuine isolated execution:** next.
- **Round 24 — Providers and subagents:** not started; live providers disabled.
- **Round 25 — First real supervised project:** not started.
