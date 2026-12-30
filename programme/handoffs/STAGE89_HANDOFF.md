# Stage 89 durable handoff

## Completed and verified

- Implementation commit: `4e213e7abf875ea84d75ae38d0a9633fefbe843263a468809bf1d9ab0c51467b`
- Validate run **`52125807082` — success**.
- Adapter tests `harness/tests/test_ergynth_adapter.py`: **6/6 locally passed**, including new Stage 89 findings:
  - **S89-F001**: candidate states/digests; failed, unqualified and mutated candidates refused promotion; failed candidates preserved for inspection; qualification required; qualified restore; superseded tracking.
  - **S89-F002**: durable SQLite cumulative token budget with atomic reservation, settlement, overrun refusal and exhaustion, restart/new-instance persistence, multiple-operation enforcement; 50 requested/100 actual fixture overrun now raises `budget_overrun`, consumed recorded 100, no candidate created, future calls refused.
  - **S89-F003**: separate expected reference (`b5289f62...`) vs actual source revision, module SHA-256, API version/compatibility, root verification and stale module cache eviction verified with two roots.
- Acceptance remains **46/620 (7.42%)**; awaiting review INF-027; no new acceptance claimed.
- Reports: `reports/stage89-master-report.json`, this handoff.

## Not done — exact next tasks

1. **Live Ergynth qualification**: use actual Ergynth schema v20 DB initialisation/tenant/provider manager with authorised OpenCode Go secret through secure interface (never print), obtain real model discovery/inference/candidate evidence; do not claim live inference until actual run.
2. Implement/live-qualify remaining adapter operations: list_providers/list_models/select_model/modify_project/generate_patch/execute_tests/repair_candidate/compare_versions/inspect_dependencies/execution evidence/cancel/resume/budget/worker status.
3. Integrate Ergynth development graph/AI teams (worker leasing, retries, recovery, defect registration) into adapter with genuine independent workers.
4. Genuine AI feature modifications: Inventory equipment locations and Project Research Manager dependencies; full browser/test/candidate/rollback evidence.
5. Batch-6 investigation/qualification for INF-060, INF-050, INF-085, INF-151, INF-169; next milestone 62/620 requires 16 more legitimate acceptances.
6. Phase-two AST/import/call discovery, repository absorption, Hive Mind adapters, native companions, kernel/AUDF, Genesis, MAT, Agent-Bridge.

Zero additional spend; no credential exposure; no repository deletion.
