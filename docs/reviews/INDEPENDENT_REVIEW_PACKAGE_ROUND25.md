# Independent review package — Pi-Agent PR #2, PR #3 (skills) and Round 25 draft PR

Date: 2026-12-21. Prepared by the implementation agent for an authenticated **independent** reviewer. This package and CI are not independent approval.

## Review objects (freeze these exact commits)

| Item | Base | Head | Scope |
|---|---|---|---|
| Pi-Agent PR #2 (`DRAFT: Foundation hardening…`) | `main` `3ecaef2fe0e83a813eb9a0b5fe7a43fb6e402ac8` | `foundation-hardening` `1c164d40eee98e0c18fd989c49669e85fbe84a23` (advanced from `2b131b7e` during this tranche) | broad foundation hardening plus concurrent skill/MCP-client/provider-stream/web reconciliation; independent review outstanding |
| Pi-Agent PR #3 (`DRAFT: Harden static skill security preflight…`) | `foundation-hardening` originally `2b131b7e…` | `feat/skill-security-preflight-hardening` `75e591a8eafe8c9c8c0c99dd74ff06d851cb35d3` | `harness/skills.py`, `harness/tests/test_skill_security_hardening.py`; 324 tests on that branch. Note base `1c164d40` now also contains these skill changes, so PR #3 needs reviewer/owner reconciliation (close/rebase decision; not done by us). |
| Round 25 draft PR #4 (`feat/mcp-tool-execution-security`) | `foundation-hardening` `1c164d40…` | code `c122caa7…`, docs `51113c6b…`, merge `f7e81301233afbdfbadef063b61e18ee7cd532c2` + docs reconciliation head | six added files: `harness/tool_boundary.py`, `harness/tests/test_tool_boundary.py`, four docs; **341 tests** on merged base (328+13), 332 on earlier base (319+13) |
| Agent-Bridge PR #3 candidate | `main` `fda42f3f52115df1c8080ecaa84c005ee904af14` | `release/agent-bridge-1.0-candidate` `5b86db78e898e4dbe69cc09fcf964c018ed5a8e1` | Release A M1C–M1K candidate; unreviewed/unmerged |

Do not treat PR #2's earlier body figures or the Round 23 report as current proof; use branch commits and preserved records.

## Round 25 security-sensitive changes

- `harness/tool_boundary.py`: new strict tool-manifest validation, durable registry, MCP session validation, deny-by-default execution policy, delegated-permission bounds, owner approval binding, isolation-proof verification, simulated-execution labeling, redaction/audit.
- `harness/tests/test_tool_boundary.py`: 13 adversarial/negative and contract tests.

## Threat model / remaining attack surfaces

Assets: project files/workspaces, credentials/secrets, budgets/approvals, execution environment, evidence/audit. Adversaries: untrusted MCP tool manifests/descriptions/responses, compromised/changed tool definitions, confused-deputy agents/subagents, prompt-injection text in descriptions/outputs, replay/duplicate requests, approval reuse, path traversal/symlink escape, resource exhaustion, secret exfiltration.

Controls added: untrusted descriptions never authorize; manifest digest binding; changed definition requires owner review and loses trust; allowlisted permissions/deny-by-default; project allowlist; delegated permission subset; side-effect levels; owner approval binding via approvals; proof verification reuse; message/schema/size/pending limits; timeout measured; output limits/schema/redaction; duplicate request IDs; conservative audit; no transport or network.

Residual attack surface: real OS isolation not implemented; synchronous executor timeout/cancellation not pre-emptive; actor identity is existing string-based owner/approval mechanism, not Secure Enclave/Signature; audit log not WORM/signed; JSON schema subset; pattern redaction; no Agent Bridge integration; single-device JSON store; worker failure remote scenarios not executed; proof expiry.

## Test evidence and reproduction

On iPad Python 3.14.7 stdlib only, from this branch:

```sh
python3 -m unittest discover -s harness/tests -p 'test_*.py'
python3 harness/schema.py .
python3 harness/crosswalk.py --check .
```

Expected on final branch: **341 tests pass**; schema `ok: true`, errors []; crosswalk ok, 13 mapped / 607 unmapped / 620 total. Earlier 332 result applies to original base `2b131b7e`. No existing test was skipped or weakened. Round 23 docs verified read-only; no remote job rerun. Existing `harness/mcp_client.py` (concurrent base) is not yet wired to this boundary — reviewer should treat that as integration work remaining.

## Explicit acceptance criteria for reviewer

1. Verify branch hashes and diff scope; confirm only declared files changed relative to base.
2. Confirm untrusted manifest/description cannot auto-grant trust/permission/approval; changed definitions cannot reuse prior approval.
3. Confirm deny-by-default and side-effect policy, delegated subset/depth/call budget, emergency stop/cancel/duplicate replay refusals.
4. Confirm no real execution occurs in simulation unless both explicit flags set; simulation is labeled; missing/invalid isolation proof fails closed.
5. Confirm secrets are rejected in args, redacted from output/error/audit; audit has no raw args/results.
6. Confirm local tests and CI reproduce; review known limitations honestly.
7. Provide independent decision (approve / changes required / reject) with authenticated reviewer identity. Do not merge on behalf of reviewer.

## Required reviewer decisions

- Accept or reject PR #2 foundation hardening (and identify blockers).
- Accept or reject PR #3 skill preflight hardening; verify legality/scope of rules and residual limitations.
- Accept or reject Round 25 candidate boundary; specify whether it is suitable to wire into Agent Bridge as authoritative contract.
- Decide whether Round 23 report inconsistency requires re-issuance/reviewer reconciliation; no rerun implied.
- Separate owner decisions for releases, triggers, remote failure tests, and any paid/production operations remain outside reviewer authority.
