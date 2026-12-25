# Round 23 acceptance matrix (self-assessed; independent/operational gates separate)

Legend: PASS self-tested, BLOCKED pending external/independent/owner gate, DEFERRED not authorised.
Levels: U=unit, I=integration, S=synthetic remote execution verified, R=actual remote worker
roundtrip verified, V=independently verified, O=operationally approved.

| Test ID | Requirement / contract | Environment | Expected | Actual | Evidence | Status | Level | Limitation |
|---|---|---|---|---|---|---|---|---|
| T-23-001 | Worker-job/v1 schema required/optional fields, IDs, bindings, canonical digest | local Python | valid passes, malformed rejected | pass | `test_round23_contracts.py::test_job_spec_schema_fields_bindings_and_canonical_digest` | PASS | U/I | no remote execution |
| T-23-002 | Worker-result/v1 schema, evidence/artifact/test validation, max output size | local Python | invalid results rejected/uncertain | pass | `test_worker_result_schema_and_artifact_contract` | PASS | U/I | injected callbacks only |
| T-23-003 | Transport payload inputs exactly match isolated-worker.yml contract; canonical base64/digest | local Python + workflow source | exact input set/encoding | pass | `test_transport_payload_inputs_match_workflow_and_encode_canonical_spec` | PASS | U/I | workflow_dispatch default-branch restriction still applies |
| T-23-004 | Proof v3 digest recomputation, tamper/legacy/expiry/revision rejection | local Python | reject invalid, accept valid | pass | `test_proof_v3_recomputes_digest_and_rejects_tamper_expiry_and_legacy` | PASS | U | finite probe |
| T-23-005 | Authoritative OPERATIONALLY_APPROVED qualification required for dispatch | local Python | reject unapproved/mismatch | pass | `test_authoritative_operational_dispatch_rejects_unapproved_and_mismatches` | PASS | U/I | no real operational worker |
| T-23-006 | Worker lifecycle: lease, heartbeat, start, completion, restart, duplicates, orphans, expiry, accounting | local Python | deterministic transitions/conservative | pass | `test_lifecycle_restart_orphans_duplicate_and_accounting` | PASS | I | in-process durable state |
| T-23-007 | Security negative matrix: forged specs, secrets, network, credentials, cross-project, unsupported trust | local Python | fail closed | pass | `test_security_negative_matrix` | PASS | U/I | logical path confinement not OS sandbox |
| T-23-008 | QUAL-0001 restricted container isolation probe (7/7 checks) | GitHub Actions ubuntu-latest restricted Docker container | all checks true | 7/7 true, run 50768991023 success | `docs/ROUND23_QUALIFICATION_EVIDENCE.md`, artifact 17423891958 | PASS | S | finite probe; not arbitrary code; resource upper bounds only |
| T-23-009 | QUAL-0001 independent artifact/log provenance review | Kai/ChatGPT separate reviewer | verify run/artifact/hashes | PASS synthetic isolation / FAIL operational due ISO-017..020 | independent review report; corrected in commit `6c45487…` | PASS (historical) / defects corrected | V (QUAL-0001 only) | QUAL-0001 not operationally approved |
| T-23-010 | ISO-017 revision binding (source/trigger/workflow/blob/provider head) | local Python | distinct bindings validated | pass | `test_iso017_distinct_source_trigger_workflow_revision_binding` | PASS | U/I | requires fresh QUAL-0002 for real evidence |
| T-23-011 | ISO-018 proof authenticity (recompute digest, artifact ZIP/proof bytes/provider metadata) | local Python + genuine QUAL-0002 evidence | reject modified/substituted/fabricated | pass | `test_iso018_proof_content_and_artifact_byte_authenticity`; QUAL-0002 controller ingestion | PASS | U/I/V | real evidence verified; proof expires 2026-12-22T10:38:04Z |
| T-23-012 | ISO-019 authoritative operational approval gate | local Python | reject bypass/unapproved/revoked/expired/config-change | pass | `test_iso019_authoritative_operational_approval_gate` | PASS | U/I | no operational approval granted |
| T-23-013 | ISO-020 general worker adapter/workflow input contract | local Python + workflow source | exact match, fixed synthetic only | pass contract | `test_general_worker_adapter_inputs_match_workflow_contract` | PASS contract; operational route BLOCKED | U/I | workflow_dispatch default-branch restriction; no arbitrary workloads |
| T-23-014 | QUAL-0002 fresh qualification with v3 bindings through actual controller | GitHub Actions external | genuine proof accepted via controller | run 50782047807 success; artifact 17427829983; controller PROOF_PENDING_REVIEW; independent review PASS_WITH_NON_BLOCKING_FINDINGS; state QUALIFIED | `docs/ROUND23_QUALIFICATION_EVIDENCE_QUAL-0002.md`, `reports/round23-qualification-evidence-qual0002.json`, `reports/round23-qualification-proof-QUAL-0002.json` | PASS | S/V | bounded synthetic isolation; proof expires 2026-12-22T10:38:04Z; not operational approval |
| T-23-015 | Actual remote Agent Bridge → isolated worker roundtrip (result retrieval, evidence, accounting) | GitHub Actions external | genuine remote job success | run 50789246231 success; artifact 17433480017; worker-result/v1 verified; JOB-0001 completed; TASK-0001 verified; WF-0001 completed via WorkflowEngine/PCE with worker evidence preserved; independently reviewed PASS | `reports/round23-worker-roundtrip-JOB-0001.json`, `docs/ROUND23_WORKER_ROUNDTRIP_PLAN.md` | PASS | R/V | bounded synthetic fixture only; remote failure/timeout/cancel tests prepared separately, not executed |
| T-23-016 | Independent review of corrected ISO fixes and QUAL-0002 | external reviewer (Kai/ChatGPT) | inspect published correction commit and evidence | PASS_WITH_NON_BLOCKING_FINDINGS | reviewer verdict recorded via QualificationController; commit `8e57cce…` | PASS | V | reviewer could not inspect private local qual-state or rerun 302 tests; operational approval separate |
| T-23-017 | Separate owner operational approval | owner | explicit scoped approval | APR-6427385a granted and consumed for QUAL-0002; state OPERATIONALLY_APPROVED | Approvals lifecycle; `qual0002_record_operationally_approved.json` | PASS | O | bounded synthetic roundtrip only; proof expires 2026-12-22T10:38:04Z |
| T-23-018 | Consumed one-shot trigger retirement (QUAL-0001, QUAL-0002, ROUNDTRIP-0001) | owner-approved deletion batch | remove triggers without deleting historical evidence | prepared in final deletion batch; pending explicit owner approval | `docs/ROUND23_TRIGGER_RETIREMENT_PLAN.md` | BLOCKED pending approval | — | allow_deletions=true with exact delete_paths; historical docs/reports preserved |
| T-23-019 | Full Python regression suite | local iPad Python 3.14.7 | all pass | 379 passing, 0 failed, 0 skipped | full suite output | PASS | U/I | self-run |
| T-23-020 | Schema / crosswalk / Mission Control validation | local Python | all pass | schema ok, crosswalk 620/19/601 ok, dashboard ok | validation output | PASS | U/I | no independent rerun |

## Baseline preservation
- 291 baseline tests preserved (all previous 287 + ISO-017..020 regression tests).
- Added contract/transport/security/lifecycle tests (`harness/tests/test_round23_contracts.py`): 7 tests.
- Added settlement-failure, logical-workspace-payload and workflow-limit regression tests (3 tests).
- Added benchmark/plugin manifest tests (3 tests).
- Added MCP/skill-security tests (4 tests).
- Added roadmap modules tests (7 tests).
- Added MCP client/web control-plane tests (2 tests).
- Added provider-stream tests (2 tests).
- Integrated PR #3 skill-security tests (5 tests).
- Added Requirements Completion Engine tests (5 tests).
- Added Requirements CLI/journal/resource tests (2 tests).
- Added programme runner/adapters/dependency discovery tests (4 tests).
- Added readiness/checkpoint/OpenRouter transport tests (3 tests).
- Added engineering tools/authority bridge tests (2 tests).
- Added PCE adapter/tool bridge tests (2 tests).
- Added targeted requirement slice tests (2 tests).
- Added canonical policy authority test (1 test).
- Current total: 349 passing, 0 failures, 0 skipped.

## Operational gate status
QUAL-0002 qualification and independent evidence review are complete (PASS_WITH_NON_BLOCKING_FINDINGS;
state QUALIFIED). Round 23 full operational acceptance remains **BLOCKED** until separate owner
operational approval is recorded, an approved operational trigger route is published, and an actual
restricted Agent Bridge-to-worker synthetic roundtrip succeeds with evidence/accounting reconciliation.
Proof validity must not be extended or rewritten.

| T-23-021 | Proof object equals authenticated downloaded proof bytes | local Python + QUAL-0002 | reject mismatch | pass | `test_final_preflight_proof_object_must_equal_authenticated_bytes`; controller ingestion | PASS | U/I | QUAL-0002 evidence verified |
| T-23-022 | QUAL-0002 bound to durable QualificationController record/nonce/config/owner lifecycle | local Python + durable qual-state | real lifecycle transitions | pass | `test_final_preflight_qual0002_binds_real_durable_controller_record`; `qual0002_record_qualified.json` | PASS | U/I | independent reviewer could not inspect private qual-state |
| T-23-023 | No circular config digest; exact 10-file scope accepted, extra files rejected | local Python | preflight passes exact scope/rejects extra | pass | `test_final_preflight_qual0002_scope_and_no_circular_digest` | PASS | U/I | published in `8e57cce…` |
| T-23-024 | Operational workflow exact revision/runtime config/contract compatibility | local Python + workflow source | matches fixed runtime config/image and adapter inputs | operational workflow blob `3453b868843ef18469c5a2ec50c1628dd68b5484`; runtime digest/image match; trigger route `workflow_dispatch` still BLOCKED on non-default branch | source inspection; `test_transport_payload_inputs_match_workflow_and_encode_canonical_spec` | PASS config; trigger route BLOCKED | U/I | must not transfer qualification to changed workflow; owner-approved operational trigger publication required |
| T-23-025 | Local simulated Agent Bridge-to-worker roundtrip contract | local Python injected transport | dispatch, start, result, evidence, task/workflow, accounting, duplicate reject | pass | `test_simulated_agent_bridge_to_worker_roundtrip_contract` | PASS simulated | U/I | not actual remote; actual remote pending approval |

| T-23-026 | Accounting settlement failure prevents successful completion; conservative reservation preserved | local Python | complete_job raises and marks uncertain; no task/workflow evidence | pass | `test_accounting_failure_prevents_completion_and_preserves_conservative_reservation` | PASS | U/I | regression for confirmed defect |
| T-23-027 | Logical workspace identifiers in future public job payloads | local Python + workflow source | no absolute device-local workspace path; digest matches | pass | `test_logical_workspace_payload_minimisation`, `test_operational_workflow_enforces_limits_and_logical_workspace` | PASS | U/I | future remote failure runs must use logical mode |
| T-23-028 | Worker-job/v1 time and output limits enforced in operational workflow | workflow source + local test | timeout/max_output_bytes hard caps checked | pass enforcement logic | `test_operational_workflow_enforces_limits_and_logical_workspace` | PASS local; remote verification pending | U/I | remote limit verification requires separately authorised run |
| T-23-029 | Independent verification of JOB-0001; TASK-0001 verified; WF-0001 completed via WorkflowEngine/PCE | local durable state + independent review | job verification recorded; task verified; workflow completed without remote rerun | PASS | `reports/round23-worker-roundtrip-JOB-0001.json`, `workflow_resume_engine_result.json` | PASS | V/R | local state not independently inspectable by reviewer |
| T-23-030 | Remote failure / timeout / cancellation-recovery acceptance | GitHub Actions external | separately authorised bounded remote tests | not executed; plan prepared | `docs/ROUND23_FAILURE_RECOVERY_TESTS_PLAN.md` | BLOCKED pending explicit owner authorisation | — | no automatic repeat; each scenario one-shot |
