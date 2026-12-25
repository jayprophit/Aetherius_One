# Independent review package — Round 26 Agent Bridge integration

Date: 2026-12-21. Prepared by implementation agent; not independent approval.

## Review objects and dependency order

1. **Pi-Agent PR #2** (`foundation-hardening`) — base `main` `3ecaef2fe0e83a813eb9a0b5fe7a43fb6e402ac8` → `1c164d40eee98e0c18fd989c49669e85fbe84a23` (current base; 328 tests). Broad hardening + concurrent reconciliation.
2. **Pi-Agent PR #4** (`feat/mcp-tool-execution-security`) — base `foundation-hardening` `2b131b7e…` originally; current PR base is `1c164d40…`; head `85a4a7bd779c71c99890c43dcc489be0043c86be`; 6 added files; 341 tests after base merge. Implements candidate `tool_boundary.py` and 13 tests.
3. **Round 26 draft PR** (`feat/agent-bridge-tool-boundary-integration`) — base/head exact SHAs and manifests are on the draft PR/commit records. Adds/modifies 8 code/test/doc files; 353 tests on local run.
4. **Pi-Agent PR #3** (`feat/skill-security-preflight-hardening`) — head `75e591a8eafe8c9c8c0c99dd74ff06d851cb35d3`; now overlaps skill changes already present in `foundation-hardening` `1c164d40`. Needs owner/reviewer disposition; not modified by us.
5. **Agent-Bridge PR #3** — base `main` `fda42f3f52115df1c8080ecaa84c005ee904af14`; head `release/agent-bridge-1.0-candidate` `5b86db78e898e4dbe69cc09fcf964c018ed5a8e1`; unchanged.

## Round 26 files

Modified:
- `harness/tool_boundary.py`: execution/delegation/cancel state moved into single `JsonExecutionStore` (`tool_executions`), atomic begin+delegation reservation, conservative rollback before executor, skill/contract digest binding.
- `harness/storage.py`: optional validated `tool_executions` schema in `execution/v1`.
- `harness/mcp_client.py`: endpoint userinfo refusal, response ID correlation, error redaction, `tools_list_raw`, `call_tool_transport`.

Added:
- `harness/agent_bridge_integration.py`: offline unified MCP/registry/skill/budget/boundary/audit adapter.
- `harness/audit_chain.py`: local hash chain over existing audit JSONL.
- `harness/tests/test_agent_bridge_integration.py`: 12 tests.
- `docs/ROUND26_AGENT_BRIDGE_INTEGRATION_REPORT.md`
- `docs/reviews/INDEPENDENT_REVIEW_PACKAGE_ROUND26.md`

## Trust boundaries and flow

MCP response/tool metadata are untrusted data; `MCPSession` binds catalog digest; `ToolRegistry` binds each raw descriptor to manifest digest; changed definitions become `pending_review`; `ToolBoundary` enforces project, schema, secrets, delegated permissions, side-effect levels/trust, approval digest binding, and isolation proof; `BudgetService` reserves before dispatch; `JsonExecutionStore` is single tool execution/delegation authority; external callback execution is outside the local atomic transaction and failure leaves conservative terminal state; `AuditChain` appends local hash-chained events over existing audit file.

## Security-sensitive changes to inspect

1. `ToolBoundary.execute` begin transaction, delegation reservation/rollback and duplicate request handling.
2. `AuthoritativeToolExecutor._refresh` and `_mark_changed_definitions` detection of changed MCP definitions.
3. `SkillClearance.snapshot/scan/verify` and TOCTOU checks before and after transport call.
4. Budget reserve/release/reconcile paths on denial vs uncertain callback failure.
5. MCP endpoint/response/error hardening and absence of live network transport.
6. Audit chain verification semantics and limitations.

## Threat model / residual risks

Covered deterministically: unregistered/changed/revoked tools; malformed/oversized/wrong-ID/error MCP responses; private/loopback/userinfo endpoints; missing permissions/wrong project; secret args/output/error/audit; duplicate request IDs; concurrent delegation call budget; skill blocked/incomplete/symlink/tamper/TOCTOU; budget limits; audit tamper/delete/reorder.

Residual: no OS sandbox; synchronous callback cannot pre-empt cancel/timeout; no live transport/TLS/DNS-rebinding verification; two-transaction boundary between budget reserve and tool request begin; audit chain local only, not signed/anchored; actor identity string-based; external execution unknown outcomes require conservative reconciliation; skill scan heuristic; Agent Bridge and other repos not integrated.

## Reproduction

```sh
python3 -m unittest discover -s harness/tests -p 'test_*.py'
python3 harness/schema.py .
python3 harness/crosswalk.py --check .
```

Expected locally on this branch: **353 tests pass**, 0 failures, 0 skipped; schema ok; crosswalk 13 mapped / 607 unmapped / 620 total.

## Acceptance criteria and required reviewer decisions

1. Verify exact base/head and diff scope; no protected/main/prior PR branch modified.
2. Verify single execution authority (`JsonExecutionStore`), no legacy `tool_boundary.json` execution path.
3. Verify changed MCP definitions and skill content cannot execute under previous clearance/approval.
4. Verify concurrent delegation budget and duplicate request guarantees under review.
5. Verify denied/uncertain budget and request state transitions are conservative.
6. Verify audit chain detects tamper/delete/reorder and limitations are accurately documented.
7. Decide whether Round 26 adapter is suitable to move into Agent Bridge authoritative implementation.
8. Decide disposition of PR #3 overlap and review order for PR #2/#4/integration.
9. Confirm independent identity/approval and operational gates remain blocked; do not treat CI as approval.
