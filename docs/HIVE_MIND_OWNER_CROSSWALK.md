# Owner Hive Mind REA lineage and mechanism crosswalk

## 1. Mandatory owner-original baseline

- Repository: [`jayprophit/hive-mind`](https://github.com/jayprophit/hive-mind) (formerly `hive-mind-rea-template`)
- Revision: `151e7ef36bcfd7e68533ca43019669e829b4805e` (default branch `main`)
- Licence: AGPL-3.0-or-later (see preserved snapshot and destination `THIRD_PARTY_NOTICES.md`)
- Sanitised snapshot in this repository: `migrations/consolidated/hive-mind-rea-template/`
- Migration manifest: `migration/manifests/hive-mind-rea-MANIFEST.json`
- Sanitised archive SHA-256: `aecb1d46864f8e7b…` (full value in the manifest and migration evidence)
- The original credentials/PII discovered in the historical tree were redacted; `graphify-out/` and
  `data/knowledge.db` were excluded from the portable snapshot. The previously exposed credential
  must still be treated as compromised and revoked by the owner.

Aetherius ONE's provider-neutral Hive Mind (`harness/hive_mind_rea.py`) and hardened orchestration
layer (`harness/hive_mind_orchestrator.py`) inherit this baseline; they do not replace or rename it.
Generic multi-agent terminology is never used to overwrite the owner-original identity.

## 2. Mechanism-by-mechanism crosswalk

| Original Hive Mind REA mechanism | Destination implementation / preservation | Status |
| --- | --- | --- |
| 22 specialist agent prompts | Recovered verbatim in the sanitised snapshot; prompts not yet converted into runtime team profiles | Recovered, integration partial |
| Hermes supervisor | Orchestrator registry includes `hermes` supervisor role; local provider adapter boundary exists | Partial |
| OpenCode engineering/coding agents | Migrated IDE/agent workspace and provider-neutral adapter registry; live OpenCode adapter not yet connected | Partial |
| Ollama optional local inference | `hive_mind_rea.provider_fallback_chain` local-first hardware-aware selection; live Ollama HTTP adapter not yet connected | Partial |
| Craft Anything research/reverse engineering | Recovered in snapshot; registered as capability candidate; no runtime toolkit binding yet | Recovered, not integrated |
| OpenClaw governed computer-use | Recovered in snapshot; requires permission-gated tool boundary and independent security review | Recovered, not integrated |
| Obsidian vault | Recovered in snapshot; persistent owner knowledge remains outside this portable snapshot; one authoritative vault policy documented in `hive_mind_rea.py` | Recovered, deployment dependent |
| SQLite FTS5 searchable knowledge | Recovered in snapshot; `data/knowledge.db` intentionally excluded from portable archive; local indexing integration pending | Recovered, runtime pending |
| Grafana monitoring | Recovered in snapshot; no dashboard deployment or observability exporter wired yet | Recovered, not integrated |
| REA loop | `harness/hive_mind_rea.py` implements persistent activity ledger, preflight, task graph, checkpoints, consensus/minority preservation and independent verification | Foundation implemented |
| Bootstrap and doctor | Original bootstrap/doctor recovered in snapshot; destination harness has doctor-style checks; unified installer/doctor integration pending | Partial |
| Shared blackboard | `UniversalHiveMind.blackboard_write/read` persists provenance, confidence, contradictions and task links in the authoritative execution store | Implemented foundation |
| Agent Communication Bridge | `UniversalHiveMind.cross_hive_message` authenticates senders and persists replay protection; Agent Bridge protocol/transport integration pending | Partial |
| Build facts / historical experiments | Recovered in snapshot; not yet imported into authoritative registries/backlog | Recovered, not integrated |
| Recommendations / recovered backlog | Recovered in snapshot; needs deduplication against 620 authoritative requirements and 280 research candidates before permanent IDs | Recovered, not registered |
| Aetherius ONE provider-neutral orchestration | `UniversalHiveMind`: durable authenticated agents/tasks, authoritative BudgetService reservations/settlements, teams, local provider adapters, handover, consensus, blackboard, persistent memory | Implemented hardening baseline (see limitations) |
| Genesis native cognitive Hive Mind | `Genesis/genesis_model/native_hive.py` (separate destination), hardware-aware local-first selection, team/critic, blackboard, leases, checkpoints, consensus and independent review | Implemented foundation in Genesis |

### Honest limitations

- The orchestrator and Genesis Hive Mind are executable coordination foundations with persistent state
  and regression tests. They are **not** yet live multi-provider autonomous companies or qualified
  production AI systems.
- Provider adapters in this revision are callable local adapters registered at runtime. No external
  paid provider is invoked and zero additional paid expenditure remains the default (`budget_limit=0`).
- The original 22 specialist prompts, Craft Anything, OpenClaw, Grafana, SQLite FTS5, build facts and
  recommendations require subsequent bounded integration work packages; recovery is not integration.
- Android/Linux qualification runs in GitHub Actions; independent acceptance remains with Kai and the
  owner. No repository retirement is approved by this document.

## 3. HM-F001–HM-F025 remediation evidence

All remediation is in `harness/hive_mind_orchestrator.py`; regression coverage is in
`harness/tests/test_hive_mind_orchestrator.py` (20 passing tests at the revision containing this
document).

| Finding | Remediation | Regression test |
| --- | --- | --- |
| HM-F001 budget overspend | Settlement is executed by authoritative `BudgetService._reconcile_in` inside the shared `JsonExecutionStore` transaction; actual spend above reserved estimate is rejected before mutation | `test_budget_settlement_cannot_overspend_and_stays_unchanged_on_reject` |
| HM-F002 failed settlement mutates | Validation precedes reconciliation; transaction raises without commit | `test_failed_settlement_does_not_mutate_reservation_before_raise` |
| HM-F003 NaN/inf/malformed numbers | Integer-only token validator rejects bool/float/NaN/inf/strings; JSON written with `allow_nan=False` | `test_nonfinite_and_wrong_numeric_types_rejected` |
| HM-F004 default budget 100 | Global BudgetService limits default to zero; agent registration default budget zero | `test_zero_spend_defaults_and_zero_agent_budget` |
| HM-F005 empty capability bypass | Delegation fails closed: delegator must hold capability permission and delegation authority | `test_empty_capabilities_cannot_bypass_permission_and_parent_ceiling` |
| HM-F006 duplicate task auth/equivalence | Authentication precedes duplicate lookup; only exact equivalent requests are idempotent | `test_duplicate_task_requires_authentication_and_equivalent_request` |
| HM-F007 parent task authority | Child delegation requires parent owner or `orchestrator.control` | `test_parent_task_authority_required` |
| HM-F008 parent permission ceiling | Child capability must be inside parent agent permission set; empty sets fail closed | `test_empty_capabilities_cannot_bypass_permission_and_parent_ceiling` |
| HM-F009 root self-delegation | Delegator == assignee rejected at any depth | `test_root_self_delegation_rejected` |
| HM-F010 unauthenticated completion/failure | Per-agent random token (only SHA-256 hash persisted) required for complete/fail | `test_complete_and_fail_authenticate_actor` |
| HM-F011 terminal-state guard | Completed/failed tasks cannot be re-settled or recovered | `test_terminal_tasks_cannot_be_settled_or_recovered_again` |
| HM-F012 failure assumes zero cost | `actual_cost=None` settles conservatively at full reservation; recovery reserves new budget only within limits | `test_failure_is_conservative_and_recovery_revalidates_policy` |
| HM-F013 recovery policy bypass | Replacement must be active, permitted, non-ancestor, previously non-failed and budget-available; delegator policy rechecked | `test_failure_is_conservative_and_recovery_revalidates_policy` |
| HM-F014 unauthenticated consensus | Ballots require per-voter authenticated tokens, quorum, evidence and validated weights; minority preserved | `test_consensus_requires_authenticated_voters_quorum_and_evidence` |
| HM-F015 negative/nonfinite weights | Positive integer weight validation only | `test_nonfinite_and_wrong_numeric_types_rejected` |
| HM-F016 handover no state change | Handover updates persisted `current_orchestrator`, increments generation, stores checkpoint and task history | `test_handover_changes_authoritative_state_and_checks_preconditions` |
| HM-F017 handover preconditions | Verifies actor permission, current holder, target registry availability, active task and explicit user selection | `test_handover_changes_authoritative_state_and_checks_preconditions` |
| HM-F018 unauthenticated cross-Hive sender | Sender token authentication and sender permission check required | `test_cross_hive_authenticates_sender_and_persists_replay_registry` |
| HM-F019 caller-supplied replay state | Persistent replay registry in authoritative execution document; caller `seen` ignored | `test_cross_hive_authenticates_sender_and_persists_replay_registry` |
| HM-F020 in-memory mutable state | Agents, tasks, audit, memory, blackboard, replay, teams and handover persisted in `state/execution.json`; tokens hashed | `test_state_and_tokens_survive_restart_without_leaking_hashes` |
| HM-F021 no concurrency controls | Exclusive `JsonExecutionStore` file-lock transaction covers orchestration + budget; adapter call occurs outside lock | `test_concurrent_reservations_are_serialized_without_overspend` |
| HM-F022 hardcoded orchestrators | Extensible `OrchestratorRegistry`; discovery via registry | `test_unknown_unavailable_and_extensible_registry` |
| HM-F023 separate budget state | Uses migrated `BudgetService` and `JsonExecutionStore` in one authoritative document | `test_budget_settlement_cannot_overspend_and_stays_unchanged_on_reject` |
| HM-F024 missing owner lineage | This crosswalk, module docstring, recovered snapshot and manifest | `test_owner_original_lineage_preserved` |
| HM-F025 no provider/blackboard/memory/team | Persisted shared blackboard with contradictions, persistent memory, team assembly with independent critic and local callable provider adapter execution workflow | `test_team_blackboard_memory_and_local_provider_execution` |

## 4. Qualification boundary

The tests above are implementer self-tests executed locally (stdlib) and on Ubuntu GitHub Actions.
They are **not** independent acceptance. The qualification verdict remains
**PARTIAL — remediation implemented, independent review and live integration outstanding**.
