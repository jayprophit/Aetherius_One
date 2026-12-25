# Round 24 handover — AI providers, subagents and operational isolation completion

## Exact checkpoint
- Repository: `jayprophit/Pi-Agent`, branch `foundation-hardening`
- Round 23 implementation published and remotely verified at commit
  `d3b4c06a78150cf2db952887cfc9dcb0195d9c10` (on top of baseline
  `185ba922155017a6d074aa4481f9ffe22d03a7c2`).
- Test baseline to preserve: **379 passing tests** (348 + 1 canonical policy authority test).
- Live providers/`harness_llm` remain disabled; connected workers remain disabled; `main` untouched.

## What Round 23 delivered (do not rebuild)
- `harness/worker_adapters.py`: fail-closed GitHub Actions, Crabbox and local-container adapter
  contracts with `worker-isolation-proof/v1` validation; `harness/worker_isolation_probe.py` and
  candidate `.github/workflows/isolated-worker.yml` (manual-dispatch, restricted container).
- `harness/workers.py` and `harness/agent_bridge.py`: `worker-job/v1` / `worker-result/v1`
  contracts, durable `WorkerRegistry` (`state/workers.json`, `JOB-####`), `AgentBridge` controlled
  delegation, approval-bound dispatch, leases/heartbeats/start/complete/fail/cancel, expired-lease
  recovery, explicit requeue, evidence/artifact binding, budget settlement, task/workflow evidence
  attachment and fail-closed isolation.
- `harness/iface.py`: worker/bridge operations; `worker.dispatch` remains refused.
- `harness/schema.py`: `workers/v1` state validation.
- `harness/dashboard.py`: observational Agent Bridge / worker jobs and recovery visibility.
- `docs/ROUND23_REPORT.md`.

## Qualification hardening delivered (self-assessed, unpublished candidate)
- `harness/worker_qualification.py`: separate restricted qualification lifecycle
  (`UNCONFIGURED` → `CANDIDATE` → `QUALIFICATION_AUTHORISED` → `QUALIFICATION_RUNNING` →
  `PROOF_PENDING_REVIEW` → `QUALIFIED` → `OPERATIONALLY_APPROVED`, plus FAILED/SUSPENDED/REVOKED/
  EXPIRED), owner approval gates, independent review gate, proof v2 binding, replay/expiry/revocation
  rejection, config-change invalidation and narrow GitHub Actions qualification transport.
- `harness/worker_adapters.py`: proof schema upgraded to `worker-isolation-proof/v2` with exact
  adapter/worker/repo/revision/workflow/run/image/runtime-config/probe/policy/nonce/validity/provider
  evidence bindings; v1/simulated/stale proofs rejected.
- `.github/workflows/isolated-worker.yml` and `isolated-worker-qualification.yml`: pinned image
  digest `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14`,
  non-root, cap-drop ALL, no-new-privileges, read-only root/workspace, tmpfs noexec/nosuid/nodev,
  memory/CPU/PID/ulimit limits, `--network none`, `--ipc none`, no secrets, fixed input validation.
- **GitHub Actions restriction verified:** workflow_dispatch requires the workflow on the default
  branch (`main`). No modification to `main` was made. Owner selected **Option B**: controlled
  push-trigger qualification on `foundation-hardening`. Route prepared in candidate workspace
  (`.github/workflows/isolated-worker-qualification-push.yml` +
  `.github/qualification-requests/QUAL-0001.json`) bound to approved baseline `4c3c5632…`, nonce
  `qual-yFwjiuQQjHHJa2sO_8IcpTb4`, config digest
  `sha256:27f3bc248b1121fdc2ac0a6cb385ed24dd4101a3c645f25dc781f9d5242d3ea9`, baseline manifest
  `f3c412c7…`, exact 8-file publication scope and blob digests, run_attempt=1 guard. Not
  published/triggered; owner approval of the corrected fresh manifest is required before publication
  (which will trigger exactly one qualification run). Manifest `004170c7…` was invalidated by the
  changed-file scope correction.
- **Operational isolation remains BLOCKED:** no qualification workflow was published/triggered, no
  external worker was connected, no proof was generated or independently verified.

## Blocking prerequisite carried into Round 24 (owner decision required)
Genuine worker isolation has **not** been demonstrated and the operational isolation acceptance
gate is **BLOCKED**. Post-publication runtime probe confirmed: iPad `subprocess: false`,
`os_sandbox: false`, `process_isolation: false`, `container_isolation: false`; Crabbox is not set
up; no Docker/container host or desktop worker is connected; GitHub Actions is not authorised or
provisioned. Logical path confinement is not an OS sandbox and was not accepted as proof.

Owner requested all three options be progressed while only an iPad is available. Adapter
contracts for GitHub Actions, Crabbox and local-container are implemented and self-tested
(279 tests), but operational isolation remains **BLOCKED**:
1. **GitHub Actions:** candidate workflow/probe prepared but unpublished/untested; requires explicit
   owner approval to publish via repo_batch and trigger a bounded synthetic run, then independent
   review of the proof artifact.
2. **Crabbox:** not configured in Settings → Crabbox; requires owner setup, broker sign-in,
   cost/zero-cost confirmation and bounded lease authorisation.
3. **Local Docker/Linux host:** unavailable on iPad-only setup; requires owner-provided host/runtime.

No genuine isolated worker was connected or executed; simulated/mocked proofs are rejected.

Until one is authorised and a real isolated worker is proven, connected workers remain disabled,
dispatch fails closed, and Round 24 live provider/subagent activation must not begin.

## Exact Round 24 prerequisites
1. Preserve all 275 tests and the single `JsonExecutionStore` execution-accounting authority; no
   competing budget/provider-request/approval/workflow/worker state stores.
2. Obtain explicit owner authorisation for an isolated worker environment and for any bounded live
   provider smoke test; keep `main` unchanged and publication via repo_batch owner approval only.
3. Implement the real isolated worker adapter behind `harness/workers.py` contracts:
   - job materialisation from authorised snapshot/revision into an isolated workspace,
   - proven container/VM/remote isolation (no in-process fallback for untrusted code),
   - bounded commands, no network unless owner-authorised per job, no credentials in specs,
   - cancellation/emergency-stop propagation and lease recovery,
   - artifact/evidence collection bound to project/workflow/task/worker/revision/attempt,
   - fail closed when isolation proof is absent or stale.
4. Provider/subagent work:
   - keep Python/TypeScript live transport and `harness_llm` disabled unless owner explicitly
     authorises a bounded live smoke test after gates,
   - preserve OpenCode Go Flash/Pro + verified-free OpenRouter policy, no paid fallback,
   - route all model calls through the existing `ProviderGate`/`BudgetService` authority,
   - subagents must be harness-owned task/worker contracts with isolated contexts, not Pi chat
     sessions, and must not create competing registries/buses/policy engines.
5. Add integration tests for isolated worker execution, provider gate budget/cooldown/retry/cancel
   enforcement under mocked transport, subagent delegation/limits, interrupted worker recovery,
   evidence binding, unauthorised provider/worker refusal and no double charging.
6. Run full suite, schema validation, crosswalk check and Mission Control generation; publish only
   via repo_batch dry-run → explicit owner approval → expected_head; report actual commit SHA.

## Known limitations carried forward
- No OS/process sandbox on the iPad runtime; logical path confinement only.
- Connected workers disabled until owner-authorised isolated environment is proven.
- Live providers and `harness_llm` disabled.
- Synthetic revision identity is snapshot digest; external repository commit binding needs the
  isolated worker/repository adapter.
- Owner/reviewer authentication remains owner-key/approval-inbox based.


## QUAL-0001 qualification evidence collected (pending independent review)

- Authorised run: GitHub Actions run `50768991023` attempt `1`, conclusion **success**, URL
  https://github.com/jayprophit/Pi-Agent/actions/runs/50768991023, trigger commit
  `ccd1debdc034d5806a5cc3fa1389c68fd2f4fde4`, approved baseline/source revision
  `4c3c5632fa0592c8caca3186f5c35150fef6ddbd`.
- Artifact `qualification-proof-QUAL-0001` id `17423891958`, digest
  `sha256:51c365d0de238c7faa4264ac84830215cdca20b064f4c15e3187275a2946123c`; extracted proof
  file SHA-256 `55accf12860f839efd6ed8ba8391f9f6e7dc17316c2f52f9768fb521c0adaf60`; proof
  `worker-isolation-proof/v2`, `isolation_verified: true`, all seven isolation checks true.
- Evidence files: `docs/ROUND23_QUALIFICATION_EVIDENCE.md`,
  `reports/round23-qualification-evidence.json`,
  `reports/round23-qualification-proof-QUAL-0001.json`.
- **Status: PENDING INDEPENDENT REVIEW / NOT OPERATIONALLY APPROVED.** No connected worker is
  enabled. Independent reviewer must verify logs, artifact provenance, source/config bindings and
  finite-probe limitations; then owner may separately consider operational approval.
- **Retirement batch (prepared, not published):** delete
  `.github/qualification-requests/QUAL-0001.json` and
  `.github/workflows/isolated-worker-qualification-push.yml` via a fresh repo_batch dry-run with
  `allow_deletions=true` and exact `delete_paths` after independent review/owner approval.
- Round 24 remains gated; live providers/`harness_llm` disabled; `main` unchanged.


## Independent review corrections (ISO-017..ISO-020)

- QUAL-0001 remains immutable historical evidence (PASS bounded synthetic isolation; FAIL full
  operational acceptance pending these corrections). Do not rerun/extend QUAL-0001.
- Corrected in candidate: proof v3 revision distinctions (ISO-017), recomputed proof digest +
  exact artifact/proof bytes/provider metadata binding (ISO-018), authoritative
  `OPERATIONALLY_APPROVED` qualification enforcement in `AgentBridge.dispatch_job` (ISO-019),
  reconciled GitHubActionsAdapter/isolated-worker.yml inputs (ISO-020).
- Tests: 291 passing (287 preserved + 4 regression tests ISO-017..ISO-020). Operational status:
  BLOCKED pending fresh QUAL-0002 execution, independent review and separate owner approval.
- QUAL-0002 prepared in `docs/QUAL-0002_PREPARATION.md` with new nonce `qual-GM1lMQP3u4P3x-gFgAHy_r2I` and helper
  `prepare_push_qualification_request`; not created/triggered until correction commit is published.
- Retirement batch prepared (not published): delete QUAL-0001 request and push trigger via
  `allow_deletions=true`/exact `delete_paths` with fresh manifest and owner approval.
- Limitations accurately documented (resource upper bounds vs exact limits; child termination/
  temp cleanup vs remote job cancellation/host cleanup; finite probe).


## Expanded worker contract verification + QUAL-0002 prepared

- Added `harness/tests/test_round23_contracts.py` (7 tests) and
  `docs/ROUND23_ACCEPTANCE_MATRIX.md`; total **301 passing, 0 failures, 0 skipped**.
- Corrected `harness/workers.py` contract hardening (credential scan in job specs, payload max
  size, result max_output_bytes, orphan worker reservation recovery).
- Prepared QUAL-0002 request `.github/qualification-requests/QUAL-0002.json` and updated
  one-shot push workflow for v3 bindings: source revision `6c45487d656d6bc329c79ede94afd1b22c8b325d`,
  fresh nonce `qual-GM1lMQP3u4P3x-gFgAHy_r2I`, new config digest/workflow blob and exact
  publication scope. Publishing the candidate batch triggers exactly one QUAL-0002 run; requires
  explicit owner approval for publication + execution.
- Operational acceptance remains BLOCKED pending QUAL-0002 actual run, genuine evidence through
  QualificationController, independent review, separate owner operational approval, and actual
  restricted Agent Bridge-to-worker synthetic roundtrip. QUAL-0001 remains immutable historical
  evidence; retirement batch prepared not published. main unchanged; live providers disabled.


## Final QUAL-0002 preflight hardening
- Proof object must equal authenticated downloaded proof bytes; mismatch rejected even with valid
  independent digests.
- Added durable push-qualification binding methods (`bind_push_qualification_request`,
  `mark_push_qualification_dispatched`) using real CANDIDATE -> QUALIFICATION_AUTHORISED ->
  QUALIFICATION_RUNNING lifecycle.
- Config digest recomputed from actual workflow blob (no circular self-reference); exact 10-file
  QUAL-0002 scope accepted, extra files rejected.
- Tests: 301 passing (298 preserved + 3 final-preflight tests). QUAL-0002 remains prepared/not
  published/not executed; retirement batch for QUAL-0001 remains prepared/not published.


## QUAL-0002 independent acceptance and operational approval request (self-assessed)
- QUAL-0002 run `50782047807` attempt 1 succeeded; artifact `17427829983` ZIP SHA-256
  `sha256:15e41c5d…`; proof SHA-256 `sha256:494a864c…`; internal evidence digest
  `sha256:6954e892…`; config digest `sha256:43c31414…`.
- Independent reviewer Kai/ChatGPT verdict: **PASS_WITH_NON_BLOCKING_FINDINGS** for bounded
  synthetic isolation qualification. Review recorded through actual `QualificationController`;
  durable record moved `PROOF_PENDING_REVIEW` → `QUALIFIED`.
- Proof validity verified before review/approval request: valid `2026-12-21T10:38:04Z` →
  `2026-12-22T10:38:04Z`; not extended or rewritten.
- Separate owner operational approval request **APR-6427385a** created (pending); NOT approved.
  Operational status remains `approved: false` (state `QUALIFIED`).
- Operational workflow at `8e57cce…` blob `3453b868843ef18469c5a2ec50c1628dd68b5484` matches
  fixed runtime config/image and adapter contract inputs; `workflow_dispatch` trigger remains
  blocked on non-default branch. Actual remote roundtrip is BLOCKED pending owner operational
  approval and an approved operational trigger publication.
- Added local simulated roundtrip contract test (`test_simulated_agent_bridge_to_worker_roundtrip_contract`)
  covering dispatch, start, result, evidence, task/workflow attachment, accounting settlement and
  duplicate-dispatch rejection; explicitly simulated transport, not remote execution.
- Current suite: **302 passing, 0 failures, 0 skipped**.
- QUAL-0001 and QUAL-0002 trigger retirement deletion batches remain prepared, not published.


## Final Round 23 operational roundtrip and completion (self-assessed)
- Remote roundtrip executed: commit `91bb0485…`, run `50789246231`, artifact `17433480017`,
  `JOB-0001` completed, `TASK-0001` verified, `WF-0001` completed via `WorkflowEngine`/PCE with
  worker evidence preserved; independent reviewer PASS recorded.
- Settlement failure defect fixed: `complete_job` settles accounting before `completed`;
  reconciliation failure marks job `uncertain`/`accounting-failed`, raises
  `WorkerAccountingError`, preserves conservative reservation and prevents task/workflow evidence
  attachment. Regression added.
- Future public worker payloads support logical `workspace_id`; operational workflow enforces
  `max_seconds` and `max_output_bytes` hard caps and rejects absolute workspace paths.
- Consumed one-shot triggers retired in final approved deletion batch; historical evidence
  preserved. Remote failure/timeout/cancellation-recovery tests are prepared in
  `docs/ROUND23_FAILURE_RECOVERY_TESTS_PLAN.md` and require separate explicit owner approval and
  one-shot publication before execution.
- Tests: **379 passing, 0 failures, 0 skipped**. `main` unchanged; production workers, live
  providers, `harness_llm` and external-project execution remain disabled.


## Deep-dive benchmark and safe plugin/benchmark additions
- Added `docs/DEEP_DIVE_BENCHMARK.md` and `reports/deep-dive-benchmark.json`:
  open-source comparison against 14 public systems (LangGraph, CrewAI, AutoGen, OpenHands,
  SWE-agent, Temporal, Prefect, Airflow, Dagger, Argo Workflows, OpenAI Agents SDK, MCP servers,
  LiteLLM, Aider) plus honest 0–5 local scorecard (weighted **3.14/5**, not 5 stars across the
  board yet; explicit ceilings and 5-star rubric recorded).
- Added `harness/plugins.py` safe `plugin-manifest/v1` registry (strict permissions, no secrets,
  MCP transport declarations, no execution), `harness/mcp.py` JSON-RPC/MCP tool contract validation,
  `harness/skills.py` static skill security scan (inspired by `jayprophit/SkillSpector`), and
  `harness/benchmark.py` deterministic evidence-based benchmark runner; 7 tests added. All 312 tests pass.
- Remaining 5-star gaps are documented and prioritised in `docs/DEEP_DIVE_BENCHMARK.md`; no live
  providers/production workers/external-project execution or publication without owner approval.


## Post-approval roadmap modules (self-assessed; published base `0e02acec…`)
- Added local safe slices: `agent_runtime.py` (tool loop/message bus/guardrails/eval), `sandbox.py`
  (logical permission/output sandbox), `streaming.py` (SSE/JSONL budgeted stream), `memory.py`
  (hash embeddings/SQLite vector/graph/citations), `observability.py` (spans/metrics/alerts),
  `queue.py` (durable local queue with leases/retries), `sdk.py` + `pyproject.toml`.
- Existing `identity.py` Secure Enclave-compatible P-256 challenge-response/recovery codes remain
  verified by existing tests; live Pi receipt_sign integration still requires extension/device action.
- Benchmark updated to **3.42/5.00** with honest ceilings. Tests: **319 passing, 0 failures, 0 skipped**.
- Still requires explicit owner approvals: remote failure/timeout/cancellation tests, live provider
  runtime, MCP transport/OS sandbox, Android companion, real supervised project, and licence decision.
