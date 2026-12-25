# Round 23 restricted Agent Bridge-to-isolated-worker synthetic roundtrip plan

Status: **PREPARED; BLOCKED pending separate owner operational approval and publication approval.**
No remote roundtrip has been executed. Production workers, live providers, `harness_llm` and
external-project execution remain disabled.

## Preconditions already completed
- `QUAL-0002` genuine GitHub Actions qualification run `50782047807` attempt 1 succeeded
  (artifact `17427829983`); evidence ingested through actual `QualificationController` and
  independently reviewed by Kai/ChatGPT: **PASS_WITH_NON_BLOCKING_FINDINGS**.
- Durable state: `QUALIFIED`; operational approval request **APR-6427385a** pending owner.
- Proof validity: `2026-12-21T10:38:04Z` → `2026-12-22T10:38:04Z`; must not be extended/rewritten.
  Approval and dispatch must both occur before expiry; otherwise fresh qualification is required.

## Operational workflow verification (commit `8e57cce…`)
- Path: `.github/workflows/isolated-worker.yml`
- Git blob: `3453b868843ef18469c5a2ec50c1628dd68b5484`
- Runtime configuration: matches fixed digest
  `sha256:c74ce9867e6041843627a06c80344ac329833dba8a508293087e50cd91245440` and pinned image
  `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14`.
- Contract inputs: match `GitHubActionsAdapter` transport payload and worker-job/v1 spec validation.
- Trigger route: `workflow_dispatch` remains blocked because the workflow is not on the default
  branch (`main` unchanged). Do not bypass this or transfer qualification to an unverified route.

## Required owner-approved operational trigger resolution
Before actual remote dispatch, prepare and publish (with explicit owner approval) a one-shot
push-trigger route in `.github/workflows/isolated-worker.yml` on `foundation-hardening`, using the
same hardened container flags/image and the same contract input validation, gated by a one-shot
request file `.github/worker-roundtrip-requests/ROUNDTRIP-0001.json`. The trigger must:
1. bind exact operational workflow blob, source revision `6c45487…`, runtime config digest, image
   digest, job spec digest, nonce, and one-shot scope;
2. execute only the fixed trusted synthetic fixture (no arbitrary commands/external project);
3. emit worker-result/v1 plus evidence artifact via stdout/artifact (no writable host mount);
4. be retired immediately after use while preserving evidence;
5. require independent review after execution before Round 23 closure.

## Local simulated verification already performed
`test_simulated_agent_bridge_to_worker_roundtrip_contract` (injected transport, **not remote**):
- workflow creation, bridge job submit, authoritative `OPERATIONALLY_APPROVED` qualification gate,
  adapter dispatch payload, lease/start, worker-result/v1 validation, evidence record creation,
  task evidence attachment, workflow evidence attachment, unified budget settlement, duplicate
  dispatch rejection.
This is contract simulation only; actual remote result retrieval, cancellation, timeout and
failure recovery must be tested in the approved remote roundtrip and clearly reported separately.

## Actual remote acceptance sequence (after approvals)
1. Owner decides `APR-6427385a` before proof expiry; controller validates proof/approval bindings.
2. Publish approved one-shot operational trigger + request; verify exact workflow blob/revision.
3. Run fixed synthetic fixture through PCE/workflow/task → AgentBridge → qualified adapter → remote
   isolated worker → artifact retrieval → worker-result ingestion → evidence verification → task
   and workflow continuation → unified accounting settlement.
4. Exercise actual remote duplicate-dispatch rejection, cancellation/timeout and failure recovery
   paths where supported; report simulated vs actual separately.
5. Preserve 302 baseline tests; independent review; close Round 23 only after actual acceptance.
