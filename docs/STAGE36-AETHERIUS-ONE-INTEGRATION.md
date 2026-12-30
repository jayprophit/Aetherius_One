# Stage 36 — Aetherius ONE scheduling and IDE functional workflow

Base canonical commit: `cadfc4efd92ca762318a31e4334b539f2bd7c1a735995091e0ae0a493c1ef965`.

## Delivered

- Extended existing authoritative `ProgrammeControlStore` with `scheduling_report()`: ready/blocked task detection, dependency-unblocking counts, critical-path chain, security/verification/functional/administrative classification, environment-compatible ordering and deterministic suggested order. It reads the same task/lease state; it does not create a competing scheduler authority.
- Added `harness/ide_workflow.py`: a real local project workflow using existing `WorkspaceTools` and IDE `proposal_adapter` (write source and test, run trusted in-process test, observe failure, adapt a Genesis proposal with digest verification, apply bounded patch, retest, emit evidence). Execution boundary is labelled trusted-in-process, not an OS sandbox.
- Tests: 10 programme-control/scheduling tests (local: 9 pass, 1 process-fork test skipped on iPad) and 1 IDE workflow test pass locally.

## Boundaries

No independent acceptance verdict is claimed. Cross-repo ledger wiring with OS bridge remains outstanding; no claimed replacement for authoritative task/budget stores.

## Follow-up: read-only registry planning

`scheduling_report(registry_tasks=...)` and `harness/schedule_registry.py` analyse `programme/TASKS.json` without mutating authoritative control state. Applied to the canonical 161-task registry on the iPad worker it reported 151 queued tasks ready, 10 completed, 0 blocked/dependency-blocked, with security/verification AUDF review tasks ranked first. No task status was changed.
