# VS-F001–VS-F025 remediation evidence

Revision: Aetherius_One branch `consolidation/pi-agent-into-aetherius-one-2026-12-25`.
Tests: `harness/tests/test_visual_studio.py` (20 tests, implementer self-tests).
Independent qualification remains outstanding.

| Finding | Remediation implemented | Evidence / residual |
| --- | --- | --- |
| VS-F001 | All executable blocks now run through authoritative `ToolBoundary.execute` with atomic request records, output schema validation, audit and resource limits; manifests are registered per project/config. | `test_execute_arithmetic_through_tool_boundary_and_ledger`; `tool_boundary` receipts recorded. |
| VS-F002 | Blocks with `cost_tokens > 0` reserve through migrated `BudgetService` before ToolBoundary execution, settle on success and use conservative settlement on failure. Engine default budget is zero. | `test_budget_service_enforced_for_paid_block`. |
| VS-F003 | `VisualExecutionEngine` requires `agent` and an `identity_verifier`; `execute` requires `actor_proof`; missing/wrong/non-True proof denies. Production must supply an IdentityStore-backed verifier. | `test_identity_authentication_fail_closed`. |
| VS-F004 | Policy decisions other than exact `allow`/`needs_approval` fail closed. | `test_policy_unexpected_decision_fails_closed`. |
| VS-F005 | Approvals are bound to `resource = visual:<graph sha256>` and `payload_digest = sha256(graph_digest,node_id,block_id,version,params,pass)`; preflight and consume enforce exact fields. | `test_approval_bound_to_graph_node_pass_and_not_consumed_on_preflight_failure`; `approval_binding()` helper. |
| VS-F006 | Full preflight (authentication, validation, executability, policy, approval bindings) occurs before any approval consumption; approvals are consumed at node execution time. | Same test verifies later preflight failure leaves grant `approved`/`uses_left=1`. |
| VS-F007 | Required input connections must exist (or have a default) during `validate_graph`, before execution starts. | `test_typed_connections_required_inputs_duplicate_inputs`. |
| VS-F008 | Duplicate incoming edges to the same `(node, input_port)` are rejected. | Same test. |
| VS-F009 | `condition` edges guard downstream execution: non-true condition skips target and recursively skips dependants. | `test_condition_security_physical_ai_delegation_and_execution_connections`. |
| VS-F010 | `security` edges require permission/approval/any ports and fail closed on false/denied values; `physical` edges require physical/energy/material ports; `ai_delegation` targets must be AI/Hive category; `execution` edges use execution ports and order start/end blocks. | Same test. |
| VS-F011 | Feedback limits are applied per edge; an edge stops updating after its declared `max_iterations` while other edges continue. | `test_bounded_feedback_per_edge_and_unrelated_not_repeated` plus implementation freeze logic. |
| VS-F012 | Feedback repeat scope is limited to nodes on feedback cycles; unrelated nodes execute once. | Same test verifies unrelated node executes only once. |
| VS-F013 | Policy and approval checks execute for every pass; per-pass approval bindings/consumption verified across two feedback passes. | `test_approval_checked_consumed_each_feedback_pass`. |
| VS-F014 | Workspace traversal walks each component with directory file descriptors and `O_NOFOLLOW`/`O_DIRECTORY`; absolute, traversal and symlink escapes rejected. | `test_workspace_atomic_write_backup_confinement_and_denial`. |
| VS-F015 | Writes use same-directory temp file, fsync, atomic replace, directory fsync and a `.bak` copy of existing content. | Same test verifies `.bak` retains previous content and new content is active. |
| VS-F016 | Nodes must declare explicit `version`; registry lookup with missing version is refused. | `test_explicit_version_pinning_required`. |
| VS-F017 | Specialised types now validate domain shapes: permission/approval IDs, event objects, ternary trits, quantum descriptor, physical/energy units, material IDs, error objects, paths. | `test_domain_types_and_nested_nonfinite_rejected`. |
| VS-F018 | Recursive finite-JSON validation applies to any/json/list/specialised objects; nested NaN/Inf rejected. | Same test. |
| VS-F019 | Engine limits include max nodes, edges, serialized graph bytes, execution seconds, node seconds, output bytes and feedback iterations; ToolBoundary manifests carry resource limits. | `test_graph_size_and_execution_limits`. |
| VS-F020 | `VisualProjectStore` requires an identity verifier and authenticates actor for save/get/rollback/list; first saver becomes owner and other actors are refused. | `test_project_history_access_control_and_persistence`. |
| VS-F021 | `VisualExecutionLedger` persists runs, per-node checkpoints, ToolBoundary request receipts and final state in `state/execution.json`; failed runs support checkpoint resume for non-feedback graphs; cancellation check exists. | `test_execution_receipts_ledger_and_resume`. |
| VS-F022 | Added `export_application_html()` compiling declarative text/button/panel nodes into a standalone interactive HTML artifact. | `test_application_export_and_authenticated_browser_service_dispatch`; **partial**: not yet a full data-bound application builder/deployment system. |
| VS-F023 | Mode switch preserves canonical graph and records history for all modes. | `test_mode_switch_preserves_graph`; **partial**: dedicated voice/spatial/touch OS environments are not yet implemented in this repository. |
| VS-F024 | Executable blocks carry trust classification; untrusted executable code is refused; reviewed plugins require owner approval bound to provenance digest; ToolBoundary boundary remains in front of execution. | `test_registry_real_implementations_and_trust_boundary`; **partial**: OS/container isolation for untrusted third-party code requires qualified isolated worker, not simulated boundary. |
| VS-F025 | Added `VisualExecutionService.dispatch()` authenticated request handler for `/api/visual/validate` and `/api/visual/execute`, delegating to the authoritative engine and ledger. | `test_application_export_and_authenticated_browser_service_dispatch`; **partial**: actual browser fetch + HTTP transport mount + Playwright test still outstanding. |

## Release boundary

No claim of full production readiness. VS-F001–VS-F021 and VS-F024 mechanism-level mitigations are implemented and self-tested; VS-F022/023/025 are partially addressed with clear remaining work. Independent review, browser automation and physical-device Touch OS qualification remain required.
