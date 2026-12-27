# Stage 87 durable handoff

## Completed in this execution

- **S87-F001 fixed**: `tools/acceptance_review.py` now preserves immutable historical criteria/assessment and adds a separate `current_assessment` per review packet derived from crosswalk refs + latest clean-runner report. INF-027 packet keeps historical `NOT MET`/`no test cited` criteria untouched while current assessment records 5 refs, 10 cited tests passed, automated checks pass, contradictions detected, outstanding native/hardware/transport limits and final acceptance not granted. Acceptance decisions unchanged (43 accepted, INF-027 awaiting review). Regression test added in `harness/tests/test_stage87_evidence.py`.
- **Requirement discovery pipeline implemented and executed**: `tools/requirement_discovery.py`; report `reports/stage87-requirement-discovery.json`. All **576 unmapped** requirements investigated: **382** candidate evidence requires validation, **164** incomplete candidates, **30** absent in current evidence index. **0** automatic mappings, **0** auto-acceptances, crosswalk unchanged. Candidates are token/path name matches, not implementation proof.
- New tests: `harness/tests/test_stage87_evidence.py` (2 tests, locally passing).
- Acceptance remains **43/620 (6.94%)**; awaiting review 1 (INF-027); stale 0; invalid 0.
- Reports: `reports/stage87-master-report.json`, `reports/stage87-requirement-discovery.json`, this handoff.

## Not executed in this run (explicit)

- Ergynth Wave 8 Batch 3 integration — still not implemented. Next: inspect Ergynth commit `ab5cfacba53d47f1a6a0576e5f2c5004a1d6c6c3987b8aa176601ff45eb342c8` files `server/ai_runtime.py`, `server/fullstack_ai.py`, `server/creation.py`, tests and Wave 8 evidence; implement versioned provider-independent engineering contract with executable integration tests into Aetherius ONE while preserving standalone operation.
- Genuine AI feature modifications (equipment location, project dependencies) — not executed.
- Batch-5 acceptance — not executed; use discovery candidates with manual evidence validation and real clean-runner tests; no acceptance quota fabrication.
- Native companions, Hive Mind adapters, IDE/Poietek/Universal-Bridge absorption, repository retirement, kernel/AUDF, Genesis, MAT, Agent-Bridge — not advanced.

## Recovery

Verify latest GitHub runs for push commit before relying on local test claims. No additional spend; no repository deletion; credentials never printed.
