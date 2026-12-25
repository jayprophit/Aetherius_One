# Round 26 — Agent Bridge integration, unified tool execution and concurrency hardening

Date: 2026-12-21. Branch: `feat/agent-bridge-tool-boundary-integration` (isolated; based on Pi-Agent PR #4 head `85a4a7bd779c71c99890c43dcc489be0043c86be`, which includes `foundation-hardening` `1c164d40eee98e0c18fd989c49669e85fbe84a23`). `main`, `foundation-hardening`, PR #2, PR #3, PR #4, Agent-Bridge and other repositories were not modified by this branch.

## 1. Executive summary

Implemented one offline unified tool-execution integration slice connecting:

- existing `harness/mcp_client.py` injected-transport MCP client,
- existing `harness/tool_boundary.py` registry/policy/approval/isolation boundary,
- existing `harness/skills.py` static skill scan,
- existing `harness/budgets.py` `BudgetService` reservation/settlement,
- the single `JsonExecutionStore` document (`execution/v1`) for request, delegation and tool-execution state,
- a new local hash-chained audit integrity layer over the existing audit JSONL.

Result: **353 tests passed, 0 failures, 0 skipped** locally on iPad Python 3.14.7 stdlib only (341 branch baseline + 12 new integration/security tests). Schema and crosswalk pass; crosswalk remains 13 mapped / 607 unmapped / 620 total, intentionally not inflated. No live MCP server, live provider, remote worker, paid compute, training or release was started.

## 2. Verified repository and branch inventory

| Repository | Ref | Verified SHA/object | Note |
|---|---|---|---|
| Pi-Agent | `main` | `3ecaef2fe0e83a813eb9a0b5fe7a43fb6e402ac8` | unchanged |
| Pi-Agent | `foundation-hardening` (PR #2) | `1c164d40eee98e0c18fd989c49669e85fbe84a23` | current base; 328 tests |
| Pi-Agent | `feat/mcp-tool-execution-security` (PR #4) | `85a4a7bd779c71c99890c43dcc489be0043c86be` | parent branch; 341 tests; unchanged |
| Pi-Agent | `feat/agent-bridge-tool-boundary-integration` | this branch | isolated integration tranche |
| Pi-Agent | `feat/skill-security-preflight-hardening` (PR #3) | `75e591a8eafe8c9c8c0c99dd74ff06d851cb35d3` | unchanged; overlaps base after concurrent commit |
| Agent-Bridge | `main` | `fda42f3f52115df1c8080ecaa84c005ee904af14` | unchanged |
| Agent-Bridge | `release/agent-bridge-1.0-candidate` (PR #3) | `5b86db78e898e4dbe69cc09fcf964c018ed5a8e1` | unchanged |
| Genesis-Model | `research/genesis-g1-tool-evaluation` | `83dc88ad63fd4eb49f5de2879ee54617bc89e854` | frozen; untouched |
| Genesis-Model / Genesis | `main` | `f8484cb9afcedded805eca3d7d12c03352b1a21c` | identical tree; not double-counted |
| Aetherius-OS | `master` | `4c138184a45fa90ef068d0d8661db6109a21b56a` | unchanged |
| IDE-Workspace | `master` | `15691f275c45f94f601922e9d44e7a72dfd125f8` | unchanged |
| Universal-Bridge | `main` | `eee144d6b8237eccf846d9340cf337c139d76268` | unchanged |
| Aetherius_One | `main` | `3f46788b03b10b07ffe918f0a9eea480d872aa5f6b7eb0022f8d69e8691c3ad3` | **64-hex valid SHA-256 Git object ID** (GitHub API commit/tree payload confirms); initial signed commit adding 2-line README; repository object format is SHA-256, not a reporting error and not a 40-hex SHA-1. |

## 3. Baseline reconciliation

- `foundation-hardening` advanced concurrently during Round 25 from `2b131b7e` to `1c164d40`, adding PR #3 skill changes, `harness/mcp_client.py`, `harness/provider_stream.py`, web control plane and integration docs; its baseline is **328 tests**.
- Round 25 PR #4 was merged with `1c164d40` into its own branch only (`f7e81301…`) and re-tested **341**.
- This Round 26 branch starts at PR #4 final head `85a4a7bd…` and was re-verified at **341** before modification; after adding integration/security tests it is **353**.
- PR #3 (`75e591a8…`) now overlaps changes already present in `foundation-hardening`; I did not close, rebase or merge it. Owner/reviewer should reconcile its disposition.

## 4. Concurrent-development findings

- A separate workstream published `1c164d40` while Round 25 was in progress; our branch merged it without overwriting it.
- PR #4 and PR #3 are stacked/overlapping in review terms; PR #4 includes skill changes via base after merge.
- Publication uses allowlisted branch and dry-run manifest; current branch publication will be gated by fresh dry-run manifest and expected head.

## 5. Architectural ownership decisions

- Agent Bridge remains authoritative execution/authorisation/interoperability boundary.
- Pi-Agent `harness/agent_bridge_integration.py` is an **integration adapter / candidate implementation** that Agent Bridge can own or consume; it is not a second service or permanent independent authority.
- All business state for tool policy/request/delegation uses the single existing `JsonExecutionStore` document (`tool_executions` optional section) and existing `BudgetService` (`budgets`). No separate `tool_boundary.json` writable execution authority is created.
- Tool registry metadata remains `tool_registry` (manifest registry); approvals remain existing `Approvals`; audit remains existing `state/audit.jsonl` with chain fields.

## 6. Actual integrated execution flow implemented offline

`MCPHttpClient` discovery (`initialize`, `tools/list_raw`)
→ `MCPSession` protocol negotiation/catalog digest
→ `ToolRegistry` per-tool manifest validation (`provenance_digest` bound to raw MCP descriptor)
→ optional `SkillClearance.scan` snapshot + static `skills.scan_skill`
→ optional `BudgetService.reserve`
→ `ToolBoundary.authorize` (project, schema, secrets, delegated permissions, side-effect level/trust, approval)
→ single `JsonExecutionStore.transact` request creation + delegation-call reservation
→ approval consumption where required
→ injected transport `call_tool_transport`
→ pre/post skill clearance verification and MCP catalog re-verification (TOCTOU checks)
→ output schema/size/redaction
→ exactly-once request completion in execution store
→ conservative budget settlement/release
→ hash-chained audit event.

No live transport is configured by default; `AuthoritativeToolExecutor` requires an injected deterministic transport for tests. No real MCP server, network call or untrusted code execution was performed.

## 7. Files added and modified

Added:

- `harness/agent_bridge_integration.py` — unified MCP/client/boundary/skill/budget/audit integration slice.
- `harness/audit_chain.py` — local hash-chain over existing audit JSONL.
- `harness/tests/test_agent_bridge_integration.py` — 12 tests.
- `docs/ROUND26_AGENT_BRIDGE_INTEGRATION_REPORT.md`
- `docs/reviews/INDEPENDENT_REVIEW_PACKAGE_ROUND26.md`

Modified:

- `harness/tool_boundary.py` — execution request/delegation/cancel state moved to single `JsonExecutionStore` optional `tool_executions` section; atomic begin + delegation reservation; conservative rollback of delegation call on pre-execution denial; context digest binds skill clearance and contract version.
- `harness/storage.py` — optional validated `tool_executions` section in `execution/v1`; existing documents remain valid.
- `harness/mcp_client.py` — reject embedded endpoint credentials; enforce response JSON-RPC/id correlation; redact MCP error messages; add `tools_list_raw()` and `call_tool_transport()` for boundary-mediated calls (existing `call_tool` sandbox semantics preserved).

## 8. Implemented capabilities

- Unified offline MCP discovery + tool registration + execution through `ToolBoundary`.
- `SkillClearance` snapshot digest/scanner/policy binding; blocked/truncated/symlink/incomplete scans rejected; pre/post execution verification rejects content mutation during a call.
- Changed MCP tool definitions detected via `MCPSession` and registry changed manifests moved to `pending_review`, never auto-trusted.
- Decision/approval/skill/contract digest binding in `ToolBoundary` request digest; a changed manifest cannot reuse prior approval.
- Transactional local request creation + delegation call reservation in `JsonExecutionStore`; duplicate request IDs refused; concurrent delegation test yields exactly one execution.
- Optional `BudgetService` reserve/settle/release integration; conservative settlement on tool call; release on pre-dispatch policy/isolation/cancel denial.
- Audit chain local tamper-evidence; MCP endpoint/response/error hardening.

## 9. MCP integration status

- Contract defined + locally tested offline integration with `ToolBoundary`; injected transport only; **NOT live-client verified**, **NOT independently reviewed**, **NOT operationally approved**.
- Live MCP server connection remains blocked/not authorized.
- Endpoint policy still catches scheme/host/private/link-local/userinfo; real DNS-rebinding/TLS verification at connection boundary requires a controlled production transport not present on iPad; fail closed remains.

## 10. Skill-security integration status

- Snapshot + scan + clearance digest implemented and tested offline.
- Static scan is risk reduction, not proof of safety; incomplete/blocked scans and post-scan content changes are rejected.
- Not yet integrated into Agent Bridge canonical production path; candidate only.

## 11. Transactional accounting and delegation status

- Local request/delegation state uses the single `JsonExecutionStore`; delegation call and request creation are one atomic local transaction.
- External callback execution cannot share that atomic transaction; failure/cancel handling records terminal state conservatively. Duplicate request ID and pre-dispatch denial rollback are tested.
- Budget reservation/settlement uses existing `BudgetService`; tool token usage is not measured so settlement is conservative (charges reserved estimate) by default; this is documented, not misrepresented as exact usage.
- `BudgetService` reservation + `ToolBoundary` request creation are separate existing authorities (both in same execution JSON document but separate transactions); cross-authority crash window remains a residual risk for Round 27.

## 12. Runtime isolation and cancellation guarantees

- Real OS/VM isolation is NOT implemented in this tranche; only `simulated` execution is locally tested with explicit flags and labels.
- Synchronous executor callback means timeout/cancellation are checked/measured around execution; no pre-emptive kill/cleanup guarantee is claimed.
- Real worker execution still requires qualified isolated worker proof; missing/invalid proof fails closed in `ToolBoundary`.
- No hostile code executed on iPad.

## 13. Round 23 reconciliation findings

- Original records unchanged: ROUNDTRIP-0001/JOB-0001/run 50789246231/artifact 17433480017; commit 91bb0485; reservation res-6c7c7b7ec0a942e1 charged 0 reconciled; nested TASK/WF evidence recorded.
- Report internal inconsistency remains unresolved (`task_status: awaiting_evidence`, workflow `defined/planned` vs nested verified/completed and acceptance PASS). Preserved as unresolved for independent reviewer; no rerun or evidence rewrite.
- Remote failure/timeout/cancel/output-limit tests and trigger retirement remain NOT AUTHORIZED / NOT EXECUTED / NOT PUBLISHED.
- Settlement ordering fix already present and verified by existing regression test; not modified here.

## 14. Identity and approval status

- Existing string actor/owner approval contract reused; no authenticated hardware/reviewer identity implemented. No fake reviewer or self-approval created. Production identity/Secure Enclave contract remains Round 27 work.

## 15. Audit integrity status

- Local hash chain added over existing audit JSONL with canonical serialization, seq, prev digest, event digest, event ID and local head anchor; detects tamper, deletion/truncation and reordering in tests.
- This is **local tamper-evidence only**, not signed, externally anchored or immutable WORM storage. Authentication/signing/retention remain outstanding.

## 16. Cross-project integration status

- No other repository was modified. Contract version `agent-bridge-tool-execution/v1` is defined in Pi-Agent adapter; Agent Bridge authoritative adoption, Universal Bridge reconciliation, Aetherius OS/ONE/IDE consumption remain planned/integration-not-verified.
- Aetherius_One identity verified SHA-256 Git object ID.

## 17. Capability registry and crosswalk changes

- No crosswalk rows inflated. Counts remain 620 total / 13 mapped / 607 unmapped.
- Round 25 dependency list remains applicable: INF-003, INF-070, INF-071, INF-081, INF-096, INF-101, INF-119, INF-122, INF-136. This tranche advances contract/local integration evidence for INF-003/081/096/119/136 but does not mark them integrated/approved.

## 18. Tests added and complete results

Added 12 tests in `test_agent_bridge_integration.py`: skill scan/verify/tamper/incomplete/symlink; discovered-tool execute/audit/single authority; changed MCP definition pending_review/no dispatch; skill TOCTOU during call; project/permission denial and budget release; budget limit denial before transport; output secret redaction/audit; duplicate request no double dispatch; concurrent delegation exactly one; audit tamper/delete/reorder detection; MCP endpoint/response controls.

Local run: **353 passed, 0 failures, 0 skipped**. `harness/schema.py .` ok; `harness/crosswalk.py --check .` ok (13/607/620).

## 19. Commit hashes, manifests and CI evidence

- Parent branch head: `85a4a7bd779c71c99890c43dcc489be0043c86be`.
- This branch commit hashes/manifests will be recorded from the published commit and CI run on the draft PR; no fabricated hashes.
- Local verification above; remote CI evidence is reported only after the workflow run confirms.

## 20. Draft PR links and dependency relationships

Draft PR for `feat/agent-bridge-tool-boundary-integration` depends on Pi-Agent PR #4 (`feat/mcp-tool-execution-security`), which itself is based on `foundation-hardening`. PR #3 overlap reconciliation is independent and needs owner/reviewer decision. Agent-Bridge PR #3 remains separate.

## 21. Independent-review readiness

`docs/reviews/INDEPENDENT_REVIEW_PACKAGE_ROUND26.md` prepared with base/head, files, trust boundaries, threat model, tests, limitations, reproduction, acceptance criteria and required decisions. Independent review remains **NOT DONE**; CI/self-review not approval.

## 22. Known flaws and residual risks

- No real OS/VM sandbox; no pre-emptive timeout/cancel; simulated execution only.
- Live MCP client not verified; DNS rebinding/TLS/redirect safety at actual connection requires production transport.
- Budget and tool-boundary state share one document but separate transactions; crash between reservation and request begin or between callback and final settlement can leave conservative/uncertain states requiring reconciliation.
- Audit chain local only; not signed/anchored/WORM; existing legacy audit rows are not chained retroactively.
- Actor identity is string-based; no authenticated reviewer or hardware key.
- `AuthoritativeToolExecutor` lives in Pi-Agent and is not yet adopted by Agent Bridge.
- Skill scan is heuristic; pre/post content digest reduces but does not eliminate all TOCTOU/environment risks.
- Crosswalk mapping remains 13/620.

## 23. Operational blockers

Missing Genesis checkpoints; training authorization; authenticated independent reviewer; production release approval; expired/limited worker isolation proof; remote failure test authorization; trigger retirement approval; live MCP/provider authorization; paid/infrastructure authorization; no real sandbox on iPad.

## 24. Exact authorisations required

1. Independent reviewer assignment/identity enrollment for PR #2/#3/#4/PR #26-integration.
2. Owner decision on PR #3 overlap with foundation.
3. Owner approval for any merge/release or operational trigger publication.
4. Separate one-shot approvals for remote failure/timeout/cancel/output-limit tests and trigger retirement.
5. Separate budgets/authorizations for live providers, remote workers and any cloud infrastructure.

## 25. Next highest-value engineering tranche

Move ownership of the unified pipeline contract into Agent Bridge, add authenticated identity/approval conforming contract and signed/external audit anchoring, and harden the real isolated worker adapter; then run one bounded operator-authorized end-to-end verification using a valid qualification proof. Round 23 evidence inconsistency should be independently reconciled before any operational PASS.
