# Round 25 — MCP / universal tool execution security boundary

Date: 2026-12-21. Branch: `feat/mcp-tool-execution-security` (isolated; originally branched from `foundation-hardening` at `2b131b7e…`, then merged latest `foundation-hardening` `1c164d40…` in merge commit `f7e81301…`; main untouched).

## 1. Executive summary

Implemented a pure-stdlib, deny-by-default candidate Agent Bridge contract for tool registration, MCP message/session validation, delegated permissions, owner approvals, isolation-proof verification, secret redaction and audit evidence. It adds **13 deterministic tests** to the current `foundation-hardening` baseline of **328** (which includes the concurrent reconciliation commit `1c164d40`), yielding **341 passing, 0 failures, 0 skipped** locally on iPad Python 3.14.7. The code was first tested against the earlier baseline `2b131b7e` (319 + 13 = 332); the final branch includes the newer base and was re-tested as 341. It does not start a transport, connect to MCP servers, execute untrusted code, claim an OS sandbox, or modify Worker/Round 23 code. Draft publication is limited to the isolated branch/PR.

## 2. Repository and branch inventory (verified 2026-12-21)

| Repository | Ref | SHA | Status |
|---|---|---|---|
| `jayprophit/Pi-Agent` | `main` | `3ecaef2fe0e83a813eb9a0b5fe7a43fb6e402ac8` | unchanged |
| `jayprophit/Pi-Agent` | `foundation-hardening` (PR #2) | `1c164d40eee98e0c18fd989c49669e85fbe84a23` | advanced concurrently with skill/MCP-client/provider-stream/web reconciliation; not modified by us; our branch merged it in `f7e81301…` |
| `jayprophit/Pi-Agent` | `feat/skill-security-preflight-hardening` (PR #3) | `75e591a8eafe8c9c8c0c99dd74ff06d851cb35d3` | unchanged; 324 baseline |
| `jayprophit/Pi-Agent` | `feat/mcp-tool-execution-security` | code `c122caa7…`, docs `51113c6b…`, merge `f7e81301233afbdfbadef063b61e18ee7cd532c2` + report reconciliation docs commit | new isolated branch; merged latest base into branch only |
| `jayprophit/Agent-Bridge` | `main` | `fda42f3f52115df1c8080ecaa84c005ee904af14` | unchanged |
| `jayprophit/Agent-Bridge` | `release/agent-bridge-1.0-candidate` (PR #3) | `5b86db78e898e4dbe69cc09fcf964c018ed5a8e1` | unchanged |
| `jayprophit/Genesis-Model` | `research/genesis-g1-tool-evaluation` | `83dc88ad63fd4eb49f5de2879ee54617bc89e854` | frozen; untouched |
| `jayprophit/Genesis-Model` | `main` | `f8484cb9afcedded805eca3d7d12c03352b1a21c` | unchanged |
| `jayprophit/Genesis` | `main` | `f8484cb9afcedded805eca3d7d12c03352b1a21c` | identical tree; not double-counted |
| `jayprophit/Aetherius-OS` | `master` | `4c138184a45fa90ef068d0d8661db6109a21b56a` | unchanged |
| `jayprophit/IDE-Workspace` | `master` | `15691f275c45f94f601922e9d44e7a72dfd125f8` | unchanged |
| `jayprophit/Universal-Bridge` | `main` | `eee144d6b8237eccf846d9340cf337c139d76268` | unchanged |
| `jayprophit/Aetherius_One` | `main` | `3f46788b03b10b07ffe918f0a9eea480d872aa5f6b7eb0022f8d69e8691c3ad3` | initial/empty representation |

## 3. Reconciled previous engineering state

- PR #3 skill-security branch exists at `75e591a8…`; its 5 skill tests are in its 324 total. Concurrent `foundation-hardening` commit `1c164d40…` applied those skill changes plus `harness/mcp_client.py`, `harness/provider_stream.py`, web control-plane changes and integration docs, reaching 328 tests. PR #3 remains an open draft and now needs reviewer/owner reconciliation because its changes are also present in the base.
- Round 25 branch originally branched from `2b131b7e` and was re-tested against `1c164d40` after merging it (merge commit `f7e81301…`). Existing `harness/mcp_client.py` is a no-live-network injected-transport HTTP client; `harness/mcp.py` is envelope validation; our new `harness/tool_boundary.py` adds registration/policy/approval/delegation/isolation/audit and does not replace them. They are not yet wired together.
- `foundation-hardening` already contains safe plugin manifests, MCP JSON-RPC shape validation, logical tool sandbox, skill static scanning and worker contracts. Round 25 reuses/extends those boundaries rather than replacing them.
- No previous reported hash was assumed to imply current remote state; references above were read through the authenticated GitHub API.

## 4. Round 23 status and outstanding acceptance criteria

Verified from repository evidence (no remote run repeated):

- `reports/round23-worker-roundtrip-JOB-0001.json` records `ROUNDTRIP-0001`, `JOB-0001`, run `50789246231`, artifact `17433480017`, published commit `91bb048503d2f703df2fc738c9f9d5aae0d34bae`, reservation `res-6c7c7b7ec0a942e1`, `charged: 0`, settlement `reconciled`, `final_job_status: completed`, TASK-0001 verification `verified`, and nested WF-0001 completion `completed` with worker evidence preserved.
- **Evidence inconsistency:** the same report also has top-level `task_status: awaiting_evidence`, `workflow_phase: defined`, `workflow_status: planned`, while the acceptance matrix marks T-23-015/T-23-029 PASS. This is a durable report consistency defect; it must not be “fixed” by rerunning or altering the remote job. An independent reviewer should reconcile the nested vs top-level fields against the preserved state.
- Settlement ordering fix is present in `AgentBridge.complete_job` and covered by `test_accounting_failure_prevents_completion_and_preserves_conservative_reservation`; no second accounting authority was added.
- Offline coverage already includes cancellation before/after dispatch, lease expiry/recovery, invalid result leaving job uncertain, duplicate handling, emergency stop and conservative accounting. Remote failure/timeout/cancellation/output-limit runs remain **PREPARED, NOT AUTHORISED, NOT EXECUTED** (`docs/ROUND23_FAILURE_RECOVERY_TESTS_PLAN.md`).
- One-shot trigger retirement remains prepared, not published. Proof validity remains bounded (reported expiry `2026-12-22T10:38:04Z`); it was not extended or reused.
- Round 23 operational completeness is **NOT CLOSED** pending the record reconciliation, separate owner-approved remote failure scenarios (if desired), trigger retirement approval, and independent review.

## 5. Architecture and ownership decisions

- **Agent Bridge** remains the authoritative interoperability/authorisation/execution boundary. `harness/tool_boundary.py` is a **candidate contract** that Pi-Agent can later consume; it is not claimed as an approved Agent Bridge implementation and does not create a competing execution service or store.
- It composes existing `JsonStore`, `Policy`, `Approvals`, `mcp` envelope validation, `plugins` permission vocabulary and `worker_adapters.validate_isolation_proof`.
- MCP/session handling is transport-neutral and no network connection is opened. Real execution still requires a separately qualified isolated worker.

## 6. Files added and modified

Relative to latest `foundation-hardening` `1c164d40…` the branch adds only six files:
- `harness/tool_boundary.py` — new module (~1,049 lines): manifest/registry, MCP session, policy/isolation/approval/execution boundary, delegation, secret redaction/audit.
- `harness/tests/test_tool_boundary.py` — 13 tests.
- `docs/ROUND25_MCP_TOOL_SECURITY_REPORT.md`
- `docs/reviews/ROUND23_RECONCILIATION.md`
- `docs/reviews/ROUND25_CROSSWALK_DEPENDENCIES.md`
- `docs/reviews/INDEPENDENT_REVIEW_PACKAGE_ROUND25.md`

Original code commit `c122caa737de03341b3d1463a9288de988d4335b` (manifest `b4fb5f20bc1f4815e0197a77b7c19abaf72db264147985a735bbc7447c0bda28`) against `2b131b7e`; docs commit `51113c6b…`; merge `f7e81301…` brings the latest base; final docs reconciliation commit records the new baseline/CI evidence. No existing base/main/PR code was edited.

## 7. Actual implemented capabilities

- Strict `tool-manifest/v1` validation: stable tool/server IDs, version, provider/provenance digest, input/output schema subset, permissions, capabilities, side-effect class, resource requirements, supported environments and allowed projects; rejects credential-like manifest values and unsafe writable paths.
- Durable `tool-registry/v1`: idempotent registration, integrity revalidation, owner-only revoke/disable/enable/accept-change/set-trust, default untrusted trust state, changed definition becomes `pending_review` and loses prior trust.
- MCP `MCPSession`: version negotiation, method allowlist, request/response ID correlation, duplicate request rejection, duplicate inbound cached response, message-size limit, pending limit, timeout, malformed/unsupported rejection, closed-session refusal, tool-list digest snapshot and unexpected definition-change detection (requires explicit `allow_change=True`).
- `ToolBoundary` authorization: deny-by-default registered/active check, project scoping, strict argument schema, secret-in-argument rejection, delegated-permission requirement, policy level by side-effect class, owner-reviewed trust for persistent/financial/device/destructive/privileged actions, approval requirement, network declaration check and isolation verification.
- Execution wrapper: durable request-ID claim (`duplicate_request`), explicit simulation flags required and labeled, worker proof validation for real environments, approval consumed with action/task/resource/tool-digest/request-digest/nonce bindings, finite delegation call budget, measured time/output limits, output schema validation, recursive output secret redaction, sanitized controlled errors and append-only audit rows without raw arguments/results.
- Delegation: child permissions must be a subset of parent, project cannot change, depth ≤3, child call cap cannot exceed parent remaining, durable call counting and owner revocation.
- Emergency stop/cancel: owner-only emergency stop blocks authorization/execution; request cancellation before/during execution fails closed; cancellation state errors fail closed.
- Honest `capabilities()` reports `mcp_transport_execution: false`, `os_sandbox: false`, `container_isolation: false`.

## 8. Security controls and threat coverage

Covered: unregistered/revoked/changed tools; missing delegated permission; wrong project; malformed/oversized/duplicate/unsupported MCP messages; response correlation/timeouts; tool-list mutation; schema failures; credential-like arguments and output/error leakage; approval reuse/binding/revocation via existing approvals; untrusted privileged tools; declared network mismatch; missing/invalid isolation proof; simulated proof incorrectly treated as genuine; recursive/delegated escalation; bounded calls; emergency stop; cancellation; request replay; timeout and output limits.

## 9. Tests added and complete test results

- Added 13 tests in `harness/tests/test_tool_boundary.py` covering manifest/registry/integrity/change, MCP negotiation/correlation/size/timeout/duplicate/change, deny-by-default/revoke/schema/secret/audit, simulation flag/label, real proof requirement, approval binding/reuse/change, timeout/output/schema/cancel/duplicate/failure, delegation/depth/revoke/emergency stop, trust/network declaration.
- Local iPad Python 3.14.7 on merged base `1c164d40`: **341 passed, 0 failures, 0 skipped** (328 existing + 13 new). Earlier run on base `2b131b7e`: 332 passed (319 + 13).
- Existing targeted suites (skill scan, MCP contracts, Round 23 contracts, etc.) remain in the full run; no existing test weakened, removed, skipped or rewritten.
- Remote CI: run `50800395813` was triggered for code commit `c122caa…`; run(s) for merge/docs heads are reported on draft PR #4. Only confirmed run conclusions count as remote CI evidence.

## 10. Schema and crosswalk results

- `python3 harness/schema.py .` → `{"errors": [], "ok": true}`.
- `python3 harness/crosswalk.py --check .` → `{"ok": true, "mapped": 13, "unmapped": 607, "total": 620, "reasons": []}`.
- Crosswalk was not artificially inflated. Dependency investigation is in `docs/reviews/ROUND25_CROSSWALK_DEPENDENCIES.md`.

## 11. Commit hashes and manifests

- Original code: `c122caa737de03341b3d1463a9288de988d4335b`; manifest `b4fb5f20bc1f4815e0197a77b7c19abaf72db264147985a735bbc7447c0bda28` (parent/base `2b131b7e`).
- Original docs: `51113c6b9de5a3fc17d94fef435f23730ed2a043`; manifest `3f620ff7b31be1482bb189bf6c4585c0070d8f7b40da92448744b78a6add279e`.
- Base reconciliation merge: `f7e81301233afbdfbadef063b61e18ee7cd532c2` (parents `51113c6b`, `1c164d40`); no base branch modified.
- Final documentation reconciliation commit follows on the branch (see PR #4 history).

## 12. CI run identifiers and evidence

- Code commit run `50800395813` (`validate.yml`) was triggered; merged/docs head run evidence is recorded on draft PR #4. No claim of success is made here without the corresponding run conclusion.

## 13. Draft PR links

Draft PR #4: https://github.com/jayprophit/Pi-Agent/pull/4 against `foundation-hardening` for `feat/mcp-tool-execution-security`; no merge/approval by the developer. Existing PR #2 and PR #3 were not modified by us (base advanced concurrently to `1c164d40`).

## 14. Independent-review readiness

Review package: `docs/reviews/INDEPENDENT_REVIEW_PACKAGE_ROUND25.md`. It lists exact base/head, files, threat model, tests, limitations, reproduction, acceptance criteria and reviewer decisions. CI/self-review are not independent security approval; authenticated reviewer identity remains outstanding.

## 15. Known flaws and residual risks

- Real OS/VM isolation is **not** provided here; `execute()` takes an injected synchronous callback. Timeout/cancel are checked before/after callback and timed after return; they cannot forcibly interrupt a synchronous iPad process. A real worker must enforce hard terminate/cleanup.
- `resource_requirements` CPU/memory/PID values are declarative here; enforcement relies on the qualified worker container/VM and proof.
- MCP session is an in-memory protocol gate, not a client/server transport; per-connection concurrency/session replication and real network faults are untested.
- JSON-Schema support is intentionally a strict subset; complex external `$ref`/combinators are rejected rather than resolved.
- Owner/reviewer checks use existing string actor/approval mechanisms; Secure Enclave/reviewer signatures and cross-device authenticated identity remain unimplemented/outstanding.
- Audit is append-only JSONL with redaction, not independently tamper-evident/signed WORM storage.
- Pattern-based secret redaction may miss novel credential formats; scoped vault credential injection/rotation is not implemented.
- Delegation call count is conservative and not transactional with execution; a crash after increment may consume a call budget without completing execution (no replay).
- Agent Bridge integration is not wired; this is a candidate contract in Pi-Agent only.

## 16. Remaining operational blockers

Missing historical Genesis checkpoints; trusted training authorization; authenticated independent reviewer; production release approval; real remote failure/timeout/cancel execution approval; trigger-retirement approval; proof expiry/renewal by authorised route; Agent Bridge merge certifying this contract; live provider/paid/contractual permissions; native iPad/device acceptance.

## 17. Exact authorisations required

1. Independent reviewer assignment/enrollment for PR #2, skill PR #3 and this draft PR.
2. Owner approval for any merge/release/operational trigger publication; no production merge is implied by this branch.
3. Separate bounded owner approval for remote failure/timeout/cancellation/output-limit tests (one-shot each) and trigger retirement batch.
4. Separate owner/budget decisions for any live provider, GPU, cloud infrastructure or Genesis training.

## 18. Next highest-value engineering tranche

Wire this candidate contract into Agent Bridge as the single authoritative execution boundary, add an Agent Bridge-side contract test/adapter, then implement one bounded real sandbox call through an already-qualified isolated worker only after independent review. Keep Round 23 remote failure tests and trigger retirement as separately approved operations.

## 19. Updated cross-project dependency status

See `docs/reviews/ROUND25_CROSSWALK_DEPENDENCIES.md`: 607 unmapped records remain unmapped; 82 keyword-relevant records identified, 78 unmapped; INF-003/070/071/081/096/101/119/122/136 relevant to this boundary. No registry status was upgraded without integration evidence.

## 20. Separation of implementation, verification and approval

- **Implemented:** tool boundary module + tests (local code).
- **Locally tested:** 332 tests, schema, crosswalk.
- **CI verified:** only when the run record confirms; recorded via PR.
- **Independently reviewed:** NOT DONE.
- **Operationally approved/released/merged:** NOT DONE.
