# Round 23 remote worker reconciliation (read-only)

Date: 2026-12-21. No remote workflow was triggered, no approval extended, no proof altered, no worker code changed in Round 25.

## Verified records

- `reports/round23-worker-roundtrip-JOB-0001.json`: ROUNDTRIP-0001 / JOB-0001; commit `91bb048503d2f703df2fc738c9f9d5aae0d34bae`; run `50789246231` / job `156735021702`; artifact `17433480017`; reservation `res-6c7c7b7ec0a942e1` — estimate 512, charged 0, status reconciled; approval `APR-6427385a`; `final_job_status: completed`; evidence SHA-256 `sha256:050b27b88c9692eb106fd170bd7f5e3c7c8797d5cc1411348327a8cbba8ee5b2`.
- Nested fields record `task_verification.status: verified` for TASK-0001 and `workflow_completion.status: completed` for WF-0001 with worker evidence preserved.
- `harness/workers.py` `AgentBridge.complete_job` settles accounting before transitioning to `completed`; settlement failure transitions job to `uncertain`/`accounting-failed` and raises `WorkerAccountingError`, preserving conservative reservation and preventing task/workflow evidence attachment. Regression: `test_accounting_failure_prevents_completion_and_preserves_conservative_reservation`.
- Existing offline tests cover cancellation before/after dispatch, emergency stop, lease expiry, uncertain recovery, invalid result, duplicate handling and settlement failure.

## Discrepancies requiring reviewer/owner reconciliation

1. The same JOB-0001 report has top-level `task_status: "awaiting_evidence"` and `workflow_phase: "defined"`, `workflow_status: "planned"` alongside nested verified/completed fields. Acceptance matrix T-23-015/T-23-029 says PASS. Treat the report as internally inconsistent until independently reconciled; do **not** rerun the job to “fix” it.
2. Acceptance matrix records independent review PASS, but the reviewer could not inspect private durable local state. Operational approval `APR-6427385a` was bounded to the synthetic roundtrip; proof validity remains bounded to `2026-12-22T10:38:04Z`.
3. Remote failure, timeout, cancellation and output-limit scenarios remain in `docs/ROUND23_FAILURE_RECOVERY_TESTS_PLAN.md` as **PREPARED / NOT AUTHORISED / NOT EXECUTED**. Each requires a separate owner approval and one-shot publication.
4. Trigger retirement (`.github/qualification-requests/QUAL-0001.json`, QUAL-0002-specific trigger/request paths described in `docs/ROUND23_TRIGGER_RETIREMENT_PLAN.md`) remains **PREPARED, NOT PUBLISHED**; historical evidence preserved.
5. No change was made to `foundation-hardening`, `main`, Round 23 workflows or approvals.

## Required decisions

- Independent reviewer to reconcile report fields against preserved state and confirm what remains accepted.
- Owner decision on separate remote failure scenarios (only if needed; no automatic rerun).
- Owner-approved deletion batch for consumed one-shot triggers, preserving historical docs/reports.
- Separate owner operational/production approval is still not granted.
