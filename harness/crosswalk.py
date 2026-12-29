"""Evidence-bound requirement mapping (Round 10, Phase C). Only mappings whose implementation and
test files exist are merged; every other requirement stays unmapped. Mapping is PARTIAL evidence,
not proof that the entire requirement is implemented or operational."""
import json, os, re, sys
if __package__:
    from .evidence_paths import implementation_reference_valid, test_reference_valid
    from . import crosswalk_evolution
else:  # supported direct invocation: python3 harness/crosswalk.py --check .
    from evidence_paths import implementation_reference_valid, test_reference_valid
    import crosswalk_evolution

REVIEWED = "7e3ef72788e2dafab1190c7a94ec0c143bb1d61e"
CURRENT_REVIEWED = "b4fe4f2c192ff6b10343c6c3b7c6a15bb36eb1f4"
NEW_REVIEWED = "9cd641ca104e6bfb18731d4129ff2ad75ecc7777"
KAI_CONTROL_REVIEWED = "5aca0a068c7032521470a62d78c9277c1f3d0a0a"

def _rec(rid, name, caps, impl, tests, limits, evidence, integration, blockers, next_action, reviewed=REVIEWED,
         attribution="Pi-assisted work in the ordinary Pi session; not autonomous Aetherius execution"):
    return {"requirement_id": rid, "requirement_name": name, "capability_ids": caps,
            "implementation_paths": impl, "test_paths": tests, "known_limitations": limits,
            "reviewed_source_revision": reviewed, "evidence_status": evidence,
            "integration_status": integration, "outstanding_blockers": blockers, "next_action": next_action,
            "attribution": attribution}

EVIDENCE = [
    _rec("INF-001", "Pi orchestration", ["CAP-HRN-0001", "CAP-GOV-0009"], ["harness/tasks.py:TaskBoard", "harness/iface.py:dispatch", "harness/workflow.py:run"],
         [["harness/tests/test_round8.py", "TestIntegratedWorkflow.test_end_to_end_workflow_shared_state"]],
         ["Pi conversation UI is not replaced; ordinary Pi model access is outside the Aetherius budget ledger", "execution is deterministic synthetic fixtures only"],
         "partial", "self-tested", ["no isolated worker", "no native Aetherius UI"], "independent Round 10 review of shared workflow tests"),
    _rec("INF-002", "Multi-agent teams", ["CAP-AGT-0001", "CAP-GOV-0009"], ["harness/planner.py:plan", "harness/tasks.py:TaskBoard", "extensions/subagents.ts"],
         [["harness/tests/test_round9.py", "R9.test_global_cycles_blocked_descendants_and_cancelled_not_done"]],
         ["subagent gateway transport is disabled in Round 9; only task/agent identities and planning are exercised"],
         "partial", "self-tested", ["subagent transport not budget-gated across runtimes"], "review planner/task tests; keep gateway disabled"),
    _rec("INF-004", "GitHub", ["CAP-INF-0001", "CAP-INF-0008", "CAP-GOV-0006"], ["extensions/repo_batch.ts:repo_batch"],
         [["harness/tests/test_ts_repo_batch_runtime.py", "RepoBatchTSRuntimeTest.test_typescript_exporter_runtime_gates"]], ["TypeScript exporter runs in clean GitHub Actions Node runner; local iPad still lacks Node", "owner authentication is manifest digest, not cryptographic"],
         "partial", "restricted/manual", ["no on-device TS test run", "no trusted owner-auth boundary"], "re-run mocked exporter suite against committed file"),
    _rec("INF-008", "Local-first computing", ["CAP-HRN-0001", "CAP-GOV-0008"], ["harness/store.py:JsonStore", "harness/projects.py:ProjectRegistry"],
         [["harness/tests/test_round7.py", "TestProjectRegistry.test_export_import_roundtrip_and_stale_import_rejected"]],
         ["single-device local state; cross-device sync not implemented"], "partial", "self-tested",
         ["no device synchronisation"], "independent review of local state tests"),
    _rec("INF-017", "Browser automation and pagination", ["CAP-HRN-0007", "CAP-WEB-0001"], ["harness/pagination.py:Paginator.run", "harness/pagination.py:Paginator.resolve_uncertain"],
         [["harness/tests/test_round6.py", "TestPaginationRound6.test_stale_second_paginator_instance_cannot_reprocess"], ["harness/tests/test_round6.py", "TestPaginationRound6.test_concurrent_worker_lock_blocks_second"]],
         ["no live browser automation driver; pagination is a state/transaction contract only"], "partial", "self-tested",
         ["browser driver not integrated"], "review paginator tests"),
    _rec("INF-022", "Knowledge and capability registry", ["CAP-KNW-0002", "CAP-GOV-0008"], ["harness/projects.py:ProjectRegistry", "registry/CAPABILITIES.yaml", "registry/REQUIREMENT_CROSSWALK.json"],
         [["harness/tests/test_round7.py", "TestProjectRegistry.test_defaults_pending_verification_and_no_invented_repos"]],
         ["most requirements remain evidence-unmapped; registry records include historical and superseded claims"], "partial", "self-tested",
         ["semantic crosswalk requires continued review"], "continue evidence-bound mapping of remaining INF records"),
    _rec("INF-023", "Continuous improvement", ["CAP-GOV-0009", "CAP-GOV-0010"], ["harness/validation.py:validate_checkpoint", "docs/FOUNDATION_HARDENING_REPORT.md"],
         [["harness/tests/test_round8.py", "TestTrustAndValidationGate.test_gate_detects_changed_staging_patch_and_task"]],
         ["improvement is human/reviewer-driven; no autonomous self-modification is implemented"], "partial", "self-tested",
         ["no autonomous improvement loop"], "review recovery tests"),
    _rec("INF-024", "Independent verification", ["CAP-HRN-0001", "CAP-GOV-0009"], ["harness/validation.py:validate_checkpoint", "harness/tasks.py:TaskBoard.verify", "harness/dashboard.py:project_view"],
         [["harness/tests/test_round8.py", "TestTrustAndValidationGate.test_gate_detects_changed_staging_patch_and_task"]],
         ["PCE reviewer is deterministic self-review; Kai's external review is a separate manual process", "status staleness across dashboard is structurally checked, not proven for every UI"], "partial", "self-tested",
         ["no cryptographic reviewer identity"], "independent verification of gate tests"),
    _rec("INF-025", "Free-paid-hybrid routing", ["CAP-AGT-0003", "CAP-GOV-0010"], ["harness/providers.py:ProviderRegistry", "harness/llm.py:route_and_call", "harness/provider_gate.py:ProviderGate"],
         [["harness/tests/test_llm.py", "TestLLM.test_quota_falls_back_to_free_only"], ["harness/tests/test_llm.py", "TestLLM.test_unknown_cost_openrouter_model_rejected"]],
         ["live calls disabled", "OpenCode Go is a paid subscription primary, OpenRouter free-only fallback", "TypeScript gateway disabled"], "partial", "self-tested",
         ["cross-runtime reservation protocol absent"], "independent mocked-transport verification"),
    _rec("INF-026", "Security and governance", ["CAP-GOV-0001", "CAP-GOV-0010"], ["harness/policy.py", "harness/budgets.py:BudgetService", "harness/provider_gate.py:ProviderGate", "harness/approvals.py"],
         [["harness/tests/test_round8.py", "TestBudgetAuthority.test_overrun_reported_and_suspends"], ["harness/tests/test_round9.py", "R9.test_python_transport_requires_real_bound_one_use_authorisation"]],
         ["owner authority is configured secret comparison, not Secure Enclave challenge-response", "no isolated worker"], "partial", "self-tested",
         ["production identity/authorisation outstanding"], "independent security review"),
    _rec("INF-027", "Cross-device communication", ["CAP-GOV-0010"], ["docs/ANDROID_COMPANION_INTERFACE.md"], [],
         ["design document only; no pairing, transport, Android client or sync implementation"], "not_implemented", "design_only",
         ["native iPad UI and Android companion absent"], "owner selects implementation round after Round 10 review"),
    _rec("INF-028", "Backup and disaster recovery", ["CAP-HRN-0003"], ["harness/vault.py", "harness/tests/test_vault.py"],
         [["harness/tests/test_vault.py", "TestBackupRestore.test_restore_roundtrip_hashes_match"], ["harness/tests/test_vault.py", "TestBackupRestore.test_tampered_archive_rejected"]],
         ["custom ChaCha20-Poly1305/scrypt vault is experimental and unaudited; no scheduled off-device backup"], "experimental", "self-tested",
         ["cryptography audit", "automated off-device backup missing"], "review tests; keep marking experimental"),
    _rec("INF-005", "Centralised infrastructure", ["CAP-GOV-0008", "CAP-GOV-0009"], ["harness/workflow.py:run", "harness/store.py:JsonStore"], 
         [["harness/tests/test_round8.py", "TestIntegratedWorkflow.test_end_to_end_workflow_shared_state"]],
         ["centralisation is local shared harness state, not a hosted service"], "partial", "self-tested", ["no hosted/central deployment"], "review workflow evidence"),
    _rec("INF-047", "Evidence and provenance tracking", ["CAP-HRN-0001", "CAP-GOV-0008"], ["harness/evidence.py:verify_record", "harness/changes.py:verify_change_proposal"],
         [["harness/tests/test_round22.py", "test_invalid_or_mismatched_evidence_rejection"]],
         ["hash-bound evidence/change proposals; not every event cryptographically receipted"], "partial", "self-tested",
         ["independent verification of full provenance chain pending"], "review evidence tests; keep partial"),
    _rec("INF-049", "Resource and budget monitoring", ["CAP-GOV-0009"], ["harness/budgets.py:BudgetService", "harness/storage.py:JsonExecutionStore"],
         [["harness/tests/test_round7.py", "test_over_budget_reservation_fails"], ["harness/tests/test_round22.py", "test_unified_round21_accounting_remains_authoritative"], ["harness/tests/test_targeted_requirement_slice.py", "test_enforces_aggregate_request_token_and_session_limits"], ["harness/tests/test_targeted_requirement_slice.py", "test_standing_policy_uses_canonical_execution_store_and_authority"]],
         ["live provider cost telemetry disabled; synthetic/mock usage only"], "partial", "self-tested",
         ["live provider integration disabled"], "verify canonical budget bridge with live/mock provider tests"),
    _rec("INF-140", "Durable workflow execution", ["CAP-GOV-0009"], ["harness/workflow.py:WorkflowEngine", "harness/workflow.py:run"],
         [["harness/tests/test_round22.py", "test_workflow_recovery_after_interruption_and_reinitialisation"]],
         ["single-device durable state; no distributed saga/compensation layer"], "partial", "self-tested",
         ["distributed execution host absent"], "review workflow recovery tests"),
    _rec("INF-296", "Approval inbox", ["CAP-GOV-0001"], ["harness/approvals.py:Approvals"],
         [["harness/tests/test_round22.py", "test_approval_binding_and_expiry_enforcement"], ["harness/tests/test_hardening2.py", "test_approval_expiry"]],
         ["owner identity caller/owner-key based; no Secure Enclave UI challenge in approvals path"], "partial", "self-tested",
         ["native identity UX incomplete"], "review approval binding tests"),
    _rec("INF-357", "Tool execution security", ["CAP-GOV-0001"], ["harness/sandbox.py:ToolSandbox", "harness/engineering_tools.py:WorkspaceTools"],
         [["harness/tests/test_tools_authority.py", "test_path_confinement_and_operations"], ["harness/tests/test_roadmap_modules.py", "test_sandbox_permissions_and_output_limit"], ["harness/tests/test_targeted_requirement_slice.py", "test_tool_bridge_runs_real_unittest_inprocess"]],
         ["logical permission/output sandbox only; not OS/container isolation for untrusted tools"], "partial", "self-tested",
         ["OS-level isolation requires qualified remote worker"], "review tool confinement tests"),
    _rec("INF-064", "Universal command interface", ["CAP-HRN-0001"], ["harness/cli.py:main", "harness/requirements_engine.py:RequirementsEngine"],
         [["harness/tests/test_requirements_cli_commands.py", "test_req_status_and_evidence"]],
         ["bounded local CLI slice only: req-status/req-evidence; original registry contains title/status only, no complete universal command interface spec; trusted-test execution was Pi-assisted with injected authenticator, not independent security acceptance"], "partial", "self-tested",
         ["full universal command interface specification and independent acceptance pending", "independent verification required"], "independent review of INF-064 bounded slice; do not mark complete"),
    _rec("INF-003", "Agent Bridge", ["CAP-GOV-0001"], ["harness/workers.py:AgentBridge", "harness/worker_adapters.py:validate_isolation_proof", "harness/worker_qualification.py:validate_operational_dispatch"],
         [["harness/tests/test_round23.py", "TestDelegationLifecycle.test_controlled_delegation_approval_and_full_job_lifecycle"], ["harness/tests/test_round23.py", "TestCancellationRecoveryAndControl.test_interrupted_worker_recovery_and_explicit_requeue"], ["harness/tests/test_round23_isolation.py", "TestAdapterContracts.test_bridge_dispatch_requires_valid_proof_and_owner_authorisation"]],
         ["durable job lifecycle and controlled dispatch are tested with local/synthetic contracts; connected remote worker execution remains disabled until valid qualification proof and owner approval", "no hosted persistent Agent Bridge daemon"], "partial", "self-tested",
         ["no operational isolated remote worker dispatch", "independent verification pending"], "complete remote-isolation-requalification binding and execute authorised remote qualification", reviewed=CURRENT_REVIEWED),
    _rec("INF-138", "Provider failover", ["CAP-AGT-0003", "CAP-GOV-0010"], ["harness/llm.py:route_and_call", "harness/providers.py:ProviderRegistry"],
         [["harness/tests/test_llm.py", "TestLLM.test_quota_falls_back_to_free_only"], ["harness/tests/test_llm.py", "TestLLM.test_no_keys_reports_errors_never_invents"]],
         ["failover ordering and quota fallback are covered with injected transports; no live paid failback is authorised", "live provider path requires explicit budget/approval ledger"], "partial", "self-tested",
         ["live failover rehearsal under authorised zero-cost allowance pending", "independent verification pending"], "verify live OpenCode Go routing with conservative reservation and preserved failures", reviewed=CURRENT_REVIEWED),
    _rec("INF-161", "Integrated development environment", ["CAP-HRN-0001"], ["harness/ide.py:IDEView", "web/app.py:route", "harness/engineering_tools.py:WorkspaceTools"],
         [["harness/tests/test_ide_surface.py", "TestIDESurface.test_tree_read_search_and_private_filter"], ["harness/tests/test_ide_surface.py", "TestIDESurface.test_web_routes_functional_and_read_only"]],
         ["initial read-only IDE slice only: explorer, file digest viewer and search; no code editing, terminal, git UI or authenticated project selection", "web surface lacks authenticated session/project isolation", "project isolation and XSS-hardening not yet independently assessed"], "partial", "self-tested",
         ["authenticated access and project isolation missing", "write/edit must use canonical ToolBoundary approval", "terminal and Git integration pending", "independent verification pending"], "implement authenticated project selection, secure edit-through-approval and integrate existing IDE Workspace capabilities", reviewed=CURRENT_REVIEWED),
    _rec("INF-176", "Requirements traceability", ["CAP-GOV-0008", "CAP-GOV-0009"], ["harness/crosswalk.py:verify", "harness/crosswalk.py:merge", "harness/requirements_engine.py:RequirementsEngine"],
         [["harness/tests/test_requirements_engine.py", "TestRequirementsEngine.test_ingest_all_620_preserves_ids_and_dependency_graph"], ["harness/tests/test_requirements_cli_commands.py", "TestRequirementCommands.test_req_status_and_evidence"]],
         ["crosswalk guard verifies path/test existence but is not proof of functional or independent completion", "597 requirements remain evidence-unmapped at this review", "mapping eligibility does not equal full specification acceptance"], "partial", "self-tested",
         ["substantive evidence mapping for remaining requirements pending", "independent verification pipeline absent"], "continue evidence-bound mapping batches and connect each implementation to exact revision/tests", reviewed=CURRENT_REVIEWED),
    _rec("INF-032", "System observability", ["CAP-GOV-0008"], ["harness/observability.py:Tracer"],
         [["harness/tests/test_roadmap_modules.py", "TestMemoryObservabilityQueueSDK.test_tracer_metrics_alerts_and_export"]],
         ["local tracer/metrics/alerts/export only; no operational deployment monitoring or external telemetry backend"], "partial", "self-tested",
         ["persistent monitoring backend absent", "independent verification pending"], "integrate tracer with durable execution events and review export evidence", reviewed=NEW_REVIEWED),
    _rec("INF-081", "MCP integration", ["CAP-GOV-0001"], ["harness/mcp.py:build_plugin_manifest", "harness/mcp.py:validate_message", "harness/mcp_client.py:MCPHttpClient"],
         [["harness/tests/test_skillscan_mcp.py", "TestMCPContracts.test_mcp_tools_convert_to_safe_plugin_manifest"], ["harness/tests/test_agent_bridge_integration.py", "TestMCPClientSecurity.test_endpoint_userinfo_private_and_response_controls"]],
         ["transport and manifest contracts tested with injected/mock HTTP; no live third-party MCP server interoperability acceptance", "SSRF/security checks are partial and require independent review"], "partial", "self-tested",
         ["live MCP interoperability and independent security verification pending"], "review transport security and test against qualified MCP server", reviewed=NEW_REVIEWED),
    _rec("INF-133", "Agent execution loop", ["CAP-HRN-0001"], ["harness/agent_runtime.py:AgentRuntime", "harness/agent_runtime.py:MessageBus"],
         [["harness/tests/test_roadmap_modules.py", "TestAgentRuntime.test_tool_loop_handoff_and_guardrails"]],
         ["bounded deterministic runtime/tool-loop contract only; live model-directed execution remains gated by budgets and suspension", "no operational remote worker loop"], "partial", "self-tested",
         ["live provider-backed execution acceptance unavailable", "independent verification pending"], "connect runtime to canonical ToolBoundary and authorised provider path; test recovery", reviewed=NEW_REVIEWED),
    _rec("INF-149", "Distributed task leasing", ["CAP-GOV-0009"], ["harness/queue.py:DurableQueue", "harness/workers.py:AgentBridge"],
         [["harness/tests/test_roadmap_modules.py", "TestMemoryObservabilityQueueSDK.test_queue_lease_ack_nack_idempotent"], ["harness/tests/test_round23.py", "TestDelegationLifecycle.test_duplicate_job_dispatch_and_concurrent_lease_rejection"]],
         ["durable local lease/ack/nack and local worker lease contracts; no operational distributed remote queue"], "partial", "self-tested",
         ["distributed persistent broker absent", "remote worker qualification pending", "independent verification pending"], "integrate qualified remote workers with lease heartbeats and recovery", reviewed=NEW_REVIEWED),
    _rec("INF-016", "Computer-use automation", [], ["tools/computer_use_adapter.py:VirtualDisplayAdapter"],
         [["harness/tests/test_computer_use_adapter.py", "AdapterTests.test_actions_are_argv_only_and_audited"]],
         ["X11/Xvfb virtual-display control only; physical desktop and multi-OS native control not qualified"], "partial", "self-tested",
         ["physical/multi-OS desktop qualification pending", "independent verification pending"], "extend to full persistent development workflows", reviewed=CURRENT_REVIEWED),
    _rec("INF-039", "Knowledge graphs", [], ["harness/memory.py:MemoryStore"],
         [["harness/tests/test_roadmap_modules.py", "TestMemoryObservabilityQueueSDK.test_memory_vector_graph_citations"]],
         ["local SQLite vector/graph memory store; no distributed knowledge graph or semantic evaluation"], "partial", "self-tested",
         ["distributed knowledge graph federation pending", "independent verification pending"], "connect knowledge graph to federated Hive Mind", reviewed=CURRENT_REVIEWED),
    _rec("INF-069", "Universal Capability Engine", [], ["harness/capability_registry.py:CapabilityRegistry"],
         [["harness/tests/test_stage66_universal.py", "CapabilityRegistryTests.test_default_inventory_and_dynamic_registration"]],
         ["registry and permission gate only; live third-party capability backends not qualified"], "partial", "self-tested",
         ["live backends and independent review pending"], "connect qualified external capability adapters", reviewed=CURRENT_REVIEWED),
    _rec("INF-084", "Intelligent capability discovery", [], ["harness/capability_registry.py:CapabilityRegistry"],
         [["harness/tests/test_stage66_universal.py", "CapabilityRegistryTests.test_default_inventory_and_dynamic_registration"]],
         ["deterministic capability/environment/permission filtering; no semantic model-ranked discovery"], "partial", "self-tested",
         ["semantic ranking and external capability discovery pending"], "add ranked discovery with independent evaluation", reviewed=CURRENT_REVIEWED),
    _rec("INF-120", "Granular resource permissions", [], ["harness/capability_registry.py:CapabilityRegistry"],
         [["harness/tests/test_stage66_universal.py", "CapabilityRegistryTests.test_request_enforces_environment_permissions_and_untrusted_boundary"]],
         ["capability environment/permission checks only; OS-level resource isolation is not provided"], "partial", "self-tested",
         ["OS-level resource enforcement pending"], "integrate capability permissions with sandbox/resource limits", reviewed=CURRENT_REVIEWED),
    _rec("INF-202", "Memory consolidation engine", ["CAP-HRN-0001"], ["harness/memory.py:MemoryStore", "harness/memory.py:embed_text"],
         [["harness/tests/test_roadmap_modules.py", "TestMemoryObservabilityQueueSDK.test_memory_vector_graph_citations"]],
         ["local deterministic vector/graph/citation storage; no background consolidation scheduler or independently validated memory-quality metrics"], "partial", "self-tested",
         ["persistent storage and scheduled consolidation absent", "independent verification pending"], "add durable persistence/consolidation tests and independent evaluation", reviewed=NEW_REVIEWED)
]

# The review branch's controller tests and the existing workflow/budget tests
# were executed from the same hash-verified tree. Do not upgrade these slices to
# independent or operational status: callbacks are synthetic, control is cooperative.
CONTROL_ATTRIBUTION = "Pi-assisted harness lineage; Kai-assisted controller implementation, exact-revision tests and evidence mapping; not autonomous Aetherius execution"
EVIDENCE.extend([
    _rec("INF-067", "Emergency stop mechanism", ["CAP-GOV-0009", "CAP-GOV-0010"],
         ["harness/budgets.py:BudgetService.emergency_stop", "harness/continuous_controller.py:ContinuousController.stop"],
         [["harness/tests/test_round22.py", "test_cancellation_and_emergency_stop_enforcement"],
          ["harness/tests/test_continuous_controller_controls.py", "TestContinuousControllerControls.test_stop_between_packages_is_persisted"],
          ["harness/tests/test_continuous_controller_controls.py", "TestContinuousControllerControls.test_stop_during_selection_prevents_dispatch"]],
         ["local budget and cooperative batch stop only; no preemption of an already dispatched package", "not a validated distributed or physical emergency stop"],
         "partial", "self-tested", ["atomic dispatch-authority binding and live worker cancellation pending", "independent verification pending"],
         "exercise stop against qualified worker and in-flight callbacks; independently review fail-closed controls",
         reviewed=KAI_CONTROL_REVIEWED, attribution=CONTROL_ATTRIBUTION),
    _rec("INF-142", "Execution checkpointing", ["CAP-HRN-0001", "CAP-GOV-0009"],
         ["harness/requirements_engine.py:RequirementsEngine.export_checkpoint", "harness/continuous_controller.py:ContinuousController._record_batch", "harness/tasks.py"],
         [["harness/tests/test_continuous_controller_controls.py", "TestContinuousControllerControls.test_normal_batch_and_pause_preserve_checkpoint"],
          ["harness/tests/test_harness.py", "test_save_load_resume_after_disconnect"],
          ["harness/tests/test_harness.py", "test_checkpoint_sequence_increments"]],
         ["batch-boundary checkpoint and local task recovery tests only; no atomic multi-package commit or remote crash recovery"],
         "partial", "self-tested", ["crash-window and distributed checkpoint reconciliation pending", "independent verification pending"],
         "test crash between package completion and checkpoint persistence, then qualified-worker recovery",
         reviewed=KAI_CONTROL_REVIEWED, attribution=CONTROL_ATTRIBUTION),
    _rec("INF-147", "Concurrency management", ["CAP-HRN-0001", "CAP-GOV-0008"],
         ["harness/store.py:JsonStore.lock", "harness/continuous_controller.py:ContinuousController.run", "harness/budgets.py:BudgetService"],
         [["harness/tests/test_continuous_controller_controls.py", "TestContinuousControllerControls.test_concurrent_runner_lock_fails_closed"],
          ["harness/tests/test_continuous_controller_controls.py", "TestContinuousControllerControls.test_runner_lock_released_on_exception"],
          ["harness/tests/test_round22.py", "test_concurrent_workflow_attempts_no_duplicate_charge"]],
         ["exclusive local filesystem locks and budget/workflow tests; stale runner lock needs explicit recovery", "no distributed consensus or multi-host exclusivity guarantee"],
         "partial", "self-tested", ["distributed worker coordination and independent concurrency verification pending"],
         "rehearse multi-process crash/lock recovery and qualified multi-host scheduling",
         reviewed=KAI_CONTROL_REVIEWED, attribution=CONTROL_ATTRIBUTION),
])

# Recovered exact-revision software arithmetic; native execution is not implied.
TERNARY_REVIEWED = "16eda013ecd15e98b287e38998e3e4ff181cc78a"
TERNARY_ATTRIBUTION = "Pi-assisted feature lineage; Kai-assisted recovery and exact-revision tests; not autonomous Aetherius execution"
EVIDENCE.extend([
    _rec("INF-411", "Balanced ternary arithmetic", [],
         ["harness/ternary.py:int_to_balanced", "harness/ternary.py:balanced_to_int",
          "harness/ternary.py:add", "harness/ternary.py:multiply", "harness/ternary.py:negate"],
         [["harness/tests/test_ternary.py", "T.test_roundtrip_and_ops"],
          ["harness/tests/test_ternary.py", "T.test_unbalanced_and_errors"],
          ["harness/tests/test_ternary.py", "T.test_public_validation_bound"]],
         ["bounded exact Python integer arithmetic; no native ternary device, division or full instruction set"],
         "partial", "self-tested", ["independent verification and native hardware testing pending"],
         "compare arithmetic against independent vectors and measured hardware when available",
         reviewed=TERNARY_REVIEWED, attribution=TERNARY_ATTRIBUTION),
    _rec("INF-412", "Unbalanced ternary arithmetic", [],
         ["harness/ternary.py:int_to_unbalanced", "harness/ternary.py:from_unbalanced",
          "harness/ternary.py:add_unbalanced", "harness/ternary.py:multiply_unbalanced"],
         [["harness/tests/test_ternary.py", "T.test_unsigned_arithmetic_and_roundtrip"],
          ["harness/tests/test_ternary.py", "T.test_public_validation_bound"]],
         ["nonnegative bounded integer software reference only; no native processor"],
         "partial", "self-tested", ["independent verification and native hardware testing pending"],
         "compare exact unsigned arithmetic and overflow against independent vectors",
         reviewed=TERNARY_REVIEWED, attribution=TERNARY_ATTRIBUTION),
    _rec("INF-413", "Ternary logic engine", [],
         ["harness/compute_reference.py:ternary_logic", "harness/compute_reference.py:execute"],
         [["harness/tests/test_compute_reference.py", "TestComputeReference.test_complete_kleene_truth_tables"],
          ["harness/tests/test_compute_reference.py", "TestComputeReference.test_strict_shape_and_unsupported_backends"]],
         ["scalar strong Kleene three-valued logic only; no general-purpose programmable logic engine or hardware"],
         "partial", "self-tested", ["independent verification and wider logic integration pending"],
         "independently verify truth tables and integrate only through reviewed computation contracts",
         reviewed="325ed1f57fc3bb675419c4e40e4804a018c515b4", attribution=TERNARY_ATTRIBUTION),
    _rec("INF-414", "Binary-ternary conversion", [],
         ["harness/compute_reference.py:encode_binary", "harness/compute_reference.py:decode_binary",
          "harness/compute_reference.py:execute", "harness/ternary.py:int_to_balanced",
          "harness/ternary.py:balanced_to_int", "harness/ternary.py:int_to_unbalanced",
          "harness/ternary.py:from_unbalanced"],
         [["harness/tests/test_ternary.py", "T.test_roundtrip_and_ops"],
          ["harness/tests/test_ternary.py", "T.test_unsigned_arithmetic_and_roundtrip"],
          ["harness/tests/test_compute_reference.py", "TestComputeReference.test_binary_known_vectors_and_range"],
          ["harness/tests/test_compute_reference.py", "TestComputeReference.test_explicit_cross_format_conversion"]],
         ["bounded exact classical software conversion; signed two's-complement and canonical ternary digit arrays only"],
         "partial", "self-tested", ["independent verification and native-device compatibility testing pending"],
         "verify cross-format boundary vectors independently and against actual supported device adapters",
         reviewed="325ed1f57fc3bb675419c4e40e4804a018c515b4", attribution=TERNARY_ATTRIBUTION),
])

def merge(root):
    if os.path.isfile(os.path.join(root, crosswalk_evolution.OVERLAY_PATH)):
        # The historical EVIDENCE table must not erase explicit later mappings.
        return crosswalk_evolution.materialize(root)
    p = os.path.join(root, "registry", "REQUIREMENT_CROSSWALK.json")
    d = json.load(open(p, encoding="utf-8"))
    by = {r["requirement_id"]: r for r in d["requirements"]}
    mapped = []
    for rec in EVIDENCE:
        rid = rec["requirement_id"]
        if rid not in by: raise ValueError("unknown requirement %s" % rid)
        for ip in rec["implementation_paths"]:
            if not implementation_reference_valid(root, ip): raise ValueError("mapped implementation reference missing or invalid: %s" % ip)
        for tp, tn in rec["test_paths"]:
            if not test_reference_valid(root, tp, tn): raise ValueError("mapped test missing or invalid: %s::%s" % (tp, tn))
        row = dict(by[rid]); row.update({
            "capability_refs": rec["capability_ids"], "implementation_evidence": rec["implementation_paths"],
            "test_evidence": [{"path": tp, "test": tn} for tp, tn in rec["test_paths"]],
            "independent_verification": rec["evidence_status"] == "independently_verified",
            "integration_status": rec["integration_status"], "evidence_status": rec["evidence_status"],
            "known_limitations": rec["known_limitations"], "outstanding_blockers": rec["outstanding_blockers"],
            "next_action": rec["next_action"], "reviewed_source_revision": rec["reviewed_source_revision"],
            "attribution": rec["attribution"], "blocker": "; ".join(rec["outstanding_blockers"]) or None})
        by[rid] = row; mapped.append(rid)
    # mapped rows were updated in place above; unmapped rows are untouched
    ovr = {rid: by[rid] for rid in mapped}
    d["requirements"] = [ovr.get(r["requirement_id"], r) for r in d["requirements"]]
    caps = re.findall(r'capability_id:\s*(CAP-[A-Z]+-\d+)', open(os.path.join(root, "registry", "CAPABILITIES.yaml"), encoding="utf-8").read())
    pats = re.findall(r'PAT-\d+', open(os.path.join(root, "registry", "PATENTS.yaml"), encoding="utf-8").read())
    d["counts"]["capability_records"] = len(set(caps)); d["counts"]["patent_research_candidates"] = len(set(pats))
    d["counts"]["evidence_mapped"] = len(mapped); d["counts"]["unmapped_or_unverified"] = len(d["requirements"]) - len(mapped)
    d["mapping_round"] = "Continuous evidence reconciliation (partial; unmapped preserved)"
    d["evidence_note"] = "A mapping is partial evidence at the stated reviewed revision; it is not a claim of full implementation or operational status."
    json.dump(d, open(p, "w", encoding="utf-8"), indent=2, sort_keys=True)
    lines = ["# Requirement crosswalk summary", "",
             "- Total requirement records: **%d**" % d["counts"]["requirements"],
             "- Evidence-mapped in this round: **%d** (%s)" % (len(mapped), ", ".join(mapped)),
             "- Remaining unmapped/unverified: **%d**" % d["counts"]["unmapped_or_unverified"],
             "- Capability records: **%d**" % d["counts"]["capability_records"],
             "- PAT research candidates: **%d** (not granted patents or implemented features)" % d["counts"]["patent_research_candidates"],
             "- Reviewed source revision for mapping evidence: `%s`" % REVIEWED, "",
             "A textual reference is not implementation proof. Each mapped row lists paths, tests, limitations, blockers and next action.", ""]
    open(os.path.join(root, "docs", "REQUIREMENT_CROSSWALK.md"), "w", encoding="utf-8").write("\n".join(lines))
    return {"mapped": len(mapped), "total": len(d["requirements"]), "unmapped": d["counts"]["unmapped_or_unverified"]}

def verify(root="."):
    """CI guard (PI-005): mapped evidence paths/tests must exist; unmapped records must stay explicit."""
    reasons = []
    if os.path.isfile(os.path.join(root, crosswalk_evolution.BASELINE_PATH)) or os.path.exists(os.path.join(root, crosswalk_evolution.OVERLAY_PATH)):
        try:
            crosswalk_evolution.verify(root)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            reasons.append("crosswalk evolution integrity: " + str(exc))
    try:
        d = json.load(open(os.path.join(root, "registry", "REQUIREMENT_CROSSWALK.json"), encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reasons": ["crosswalk unreadable: %s" % e]}
    reqs = d.get("requirements") or []
    if len(reqs) != 620: reasons.append("expected 620 requirement records, found %d" % len(reqs))
    ids = {r.get("requirement_id") for r in reqs}
    inf = open(os.path.join(root, "registry", "INFRASTRUCTURE.yaml"), encoding="utf-8").read()
    declared = set(re.findall(r"^\s*- id: (INF-\d+)", inf, re.M))
    if declared - ids: reasons.append("registry requirements missing from crosswalk: %s" % sorted(declared - ids)[:5])
    mapped = 0; unmapped = 0
    for r in reqs:
        rid = r.get("requirement_id")
        impl = r.get("implementation_evidence") or []
        if not impl:
            unmapped += 1
            if r.get("integration_status") not in ("unmapped", "requires_verification"):
                reasons.append("%s has no evidence but status %r" % (rid, r.get("integration_status")))
            if r.get("independent_verification"): reasons.append("%s claims independent verification without evidence" % rid)
            continue
        mapped += 1
        for ip in impl:
            if not implementation_reference_valid(root, ip): reasons.append("%s implementation path missing or invalid symbol: %s" % (rid, ip))
        for te in r.get("test_evidence") or []:
            if not isinstance(te, dict):
                reasons.append("%s test evidence invalid" % rid); continue
            tp, tn = te.get("path"), te.get("test")
            if not test_reference_valid(root, tp, tn):
                reasons.append("%s test missing: %s::%s" % (rid, tp, tn))
        for f in ("capability_refs", "known_limitations", "reviewed_source_revision", "evidence_status", "integration_status", "outstanding_blockers", "next_action"):
            if f not in r: reasons.append("%s mapped record missing field %s" % (rid, f))
        if r.get("integration_status") == "operational": reasons.append("%s is mapped but must not claim operational without accepted evidence" % rid)
    counts = d.get("counts") or {}
    if counts.get("evidence_mapped") != mapped: reasons.append("counts.evidence_mapped=%s but found %d" % (counts.get("evidence_mapped"), mapped))
    if counts.get("unmapped_or_unverified") != unmapped: reasons.append("counts.unmapped_or_unverified=%s but found %d" % (counts.get("unmapped_or_unverified"), unmapped))
    return {"ok": not reasons, "mapped": mapped, "unmapped": unmapped, "total": len(reqs), "reasons": reasons}

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--check" in args:
        root = next((a for a in args if a != "--check"), ".")
        out = verify(root); print(json.dumps(out))
        sys.exit(0 if out["ok"] else 1)
    root = args[0] if args else "."
    print(json.dumps(merge(root)))
