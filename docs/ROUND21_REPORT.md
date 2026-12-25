# Round 21 report — transactional storage integration

## Objective
Unify execution state so `BudgetService` and `ProviderGate` no longer write independent
`budgets.json` / `provider_requests.json` authorities. All execution state now lives in the single
`execution/v1` document managed by `harness.storage.JsonExecutionStore`.

## Implemented
- `harness/storage.py`
  - Lazy `sqlite3` probe (`sqlite_available()`); the JSON store works without SQLite.
  - Locked, reloading initialisation; unsupported/malformed schema and malformed JSON fail closed
    without overwriting state.
  - Strict schema/state validation; monotonic `revision`/`generation` and compatibility `version`.
  - Durable migration backup with restrictive permissions (`0600` file / `0700` dir), integrity
    manifest (SHA-256), atomic writes, path containment, idempotent re-run and stale rollback
    refusal (version/revision/generation boundary check).
  - Legacy files become read-only compatibility views after cutover; `JsonStore.write` rejects
    legacy budget/provider-request writes; explicit stale-lock recovery documented and never
    automatic.
  - Read-only `ExecutionCompatStore` view so existing internal readers still see the unified
    budget/provider-request sections without a second writable authority.
- `harness/budgets.py`
  - Every public operation is one `JsonExecutionStore.transact` commit; in-document helpers avoid
    nested same-lock acquisition.
  - Atomic reserve/reconcile/release/emergency-stop/cooldown/retry accounting; transport calls
    never hold the store lock.
  - Release refuses dispatched/uncertain work; unknown/interrupted usage remains conservative.
- `harness/provider_gate.py`
  - Atomic authorise+reserve+retry, consume/eligibility, dispatch, expiry/cancel, settlement,
    orphan recovery and verification.
  - Irreversible dispatch decision persisted before external action; interrupted in-flight work is
    conservative.
  - Explicit state machine: requested → authorised → reserved → dispatch-ready → dispatched →
    result-received → settled → verified (plus expired/cancelled/failed/uncertain), with
    project/task/agent/identity/approval/provider/model/payload-digest/reservation/expiry/retry/
    evidence binding. Verification requires successful accounting and valid evidence.
- `harness/dashboard.py` reads the unified execution document (with legacy read fallback).

## Tests
- Added `harness/tests/test_round21.py` (16 integration tests) covering concurrent initialisation,
  concurrent authorisations, dispatch/release race, emergency stop at dispatch, atomic
  expiry+release, interrupted request creation/orphan recovery, idempotent interrupted settlement,
  uncertain recovery, retry allowance preservation, populated migration, subsequent settlement on
  the unified document, legacy writer rejection, stale rollback refusal, invalid schema/state fail
  closed, project/task/agent binding, explicit state machine/verification and no double charging.
- Full suite: 248 tests pass (232 baseline + 16 Round 21), 0 failures.
- `harness/schema.py`, `harness/crosswalk.py --check` and Mission Control generation pass.
- Live providers and `harness_llm` remain disabled; `main` untouched.
