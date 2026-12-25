# Round 23 report — Agent Bridge, isolated worker contracts and controlled delegation

## Baseline
- Repository: `jayprophit/Pi-Agent`, branch `foundation-hardening`
- Verified baseline commit: `185ba922155017a6d074aa4481f9ffe22d03a7c2`
- Published Round 23 commit (remotely verified): `d3b4c06a78150cf2db952887cfc9dcb0195d9c10`
- Baseline suite: **267/267 passing**, 0 failures, 0 skipped.
- Preserved: single `JsonExecutionStore` execution-accounting authority; existing `Approvals`,
  `TaskBoard`, `WorkflowStore`, `Policy` and `repo_batch` protocols; live providers/`harness_llm`
  disabled; `main` untouched.

## Implemented

### Worker contracts (`harness/workers.py`, `harness/agent_bridge.py`)
- `worker-job/v1` contract validation: project/task IDs, absolute canonical workspace root,
  revision binding, command/acceptance/evidence lists, positive time/output limits, no credentials,
  no network unless separately owner-authorised (currently refused), no embedded secrets/env.
- `worker-result/v1` result validation: job/worker/revision binding, exit code/status consistency,
  clean acceptance-test summary, bound evidence records and artifact digest verification.
- `WorkerRegistry` durable job registry (`state/workers.json`, schema `workers/v1`) with permanent
  `JOB-####` IDs, idempotent `client_key` submission, explicit transitions, history and audit.

### Agent Bridge and controlled delegation
- `AgentBridge.submit_job`: authorised local-synthetic project check, workflow/task existence
  binding, project-workspace containment/cross-project rejection, Round 21 emergency-stop and
  reservation binding checks, optional budget reservation via `BudgetService`.
- Approval-bound dispatch: `request_dispatch_approval` / `authorise_dispatch` use the existing
  `Approvals` inbox action `dispatch_worker`, bound to exact job spec digest, project/revision
  resource and task; single-use, expiry and binding enforcement.
- Durable lease lifecycle: `lease_job` (duplicate dispatch rejected under lock), `heartbeat`,
  `start_job`, `complete_job`, `fail_job`, `cancel_job`, `recover_expired_leases`, `requeue_job`,
  `status`, `list`.
- Evidence/artifact ingestion: worker evidence is verified and bound to project/workflow/task/
  worker/revision/attempt; artifacts are hashed and recorded; invalid/forged/stale evidence leaves
  the job uncertain (conservative), never completed.
- Task/workflow integration: accepted evidence can attach to an in-progress task via the existing
  `TaskBoard` and is appended to the existing `WorkflowStore` record (no competing state store).
- Budget integration: worker usage settles through `BudgetService` in the unified execution
  document; cancellation before dispatch releases unused reservation; cancellation after dispatch
  and expired/invalid worker outcomes settle conservatively; duplicate completion never
  double-charges.
- Cancellation/emergency stop: queued/leased jobs release unused reservations; running jobs are
  never released as unused; emergency stop blocks new delegation and leases.

### Fail-closed isolation boundary and adapter contracts
- `harness/worker_adapters.py` implements three owner-selectable adapter contracts:
  `GitHubActionsAdapter`, `CrabboxAdapter` and `LocalContainerAdapter`. All fail closed unless
  explicit owner authorisation, configured environment and a validated non-simulated
  `worker-isolation-proof/v1` are supplied. Simulated/mocked proofs are rejected.
- `AgentBridge.dispatch_job` validates the proof and owner authorisation, acquires a durable lease
  before external dispatch, and rejects duplicate dispatch. No in-process fallback for untrusted
  code exists.
- `harness/worker_isolation_probe.py` and `.github/workflows/isolated-worker.yml` prepare a bounded
  GitHub Actions synthetic probe candidate (manual dispatch, restricted Docker container with
  `--network none`, read-only root/workspace, tmpfs, memory/CPU/PID limits). The workflow is a
  candidate only: it is untested and unpublished; it is not accepted as isolation proof until
  owner-approved, run, and independently reviewed.
- `workers.capabilities()` and `iface` capabilities report `connected_workers: false`,
  `isolated_worker: false`, `os_sandbox: false`, `isolation_demonstrated: false`,
  `any_operational_adapter: false`.

### Interface, schema and Mission Control
- New JSON interface operations: `worker.submit`, `worker.lease`, `worker.start`,
  `worker.heartbeat`, `worker.complete`, `worker.fail`, `worker.cancel`, `worker.recover`,
  `worker.requeue`, `worker.status`, `worker.list`, `worker.approval.request`,
  `worker.approval.authorise`, `bridge.status`. Existing `worker.dispatch` remains fail-closed.
- `harness/schema.py` validates optional `workers/v1` state.
- Mission Control adds an observational Agent Bridge / worker jobs section, pending/uncertain job
  counts, recovery requirements and honest disabled-isolation capability reporting.

## Verification and acceptance matrix

| Requirement | Test |
|---|---|
| Unsupported/unauthorised isolation fails closed; dispatch refused | `test_unsupported_and_unauthorised_isolation_fail_closed` |
| Worker contract validation, project/workspace authorisation, secret rejection | `test_worker_contract_validation_and_authorisation` |
| Controlled delegation approval + full durable job lifecycle + task/workflow/budget integration + duplicate completion idempotency | `test_controlled_delegation_approval_and_full_job_lifecycle` |
| Evidence binding to worker/revision, invalid result/artifact rejection, conservative accounting | `test_evidence_binding_to_worker_and_revision_and_invalid_results` |
| Duplicate/concurrent job dispatch rejection | `test_duplicate_job_dispatch_and_concurrent_lease_rejection` |
| Cancellation before/after dispatch, emergency stop, conservative settlement | `test_cancellation_before_and_after_dispatch_and_emergency_stop` |
| Interrupted worker lease recovery and explicit requeue with fresh reservation | `test_interrupted_worker_recovery_and_explicit_requeue` |
| Interface ops, state schema and Mission Control visibility | `test_iface_bridge_ops_schema_and_mission_control_visibility` |
| Isolation proof validation rejects simulated/incomplete proof | `test_isolation_proof_validation_rejects_simulated_and_incomplete` |
| GitHub Actions adapter fails closed and builds secret-free payload | `test_github_actions_adapter_fails_closed_and_builds_safe_payload` |
| Crabbox/local-container adapters fail closed on iPad | `test_crabbox_and_local_container_adapters_fail_closed_on_ipad` |
| Bridge dispatch requires valid proof + owner authorisation | `test_bridge_dispatch_requires_valid_proof_and_owner_authorisation` |

- Full suite: **301 tests pass** (275 baseline + 4 adapter-contract tests + 7 qualification tests), 0 failures, 0 skipped.
- `harness/schema.py`, `harness/crosswalk.py --check` and Mission Control generation pass.
- Live providers/`harness_llm` and connected workers remain disabled; `main` unchanged.

## Operational status — honest assessment
- **Implemented and self-tested:** Agent Bridge, durable worker job registry, worker contracts,
  approval-bound delegation, lease/heartbeat/cancellation/recovery, evidence/artifact binding,
  unified budget settlement, interface/schema/Mission Control integration.
- **Not operationally demonstrated:** genuine OS/process/container-isolated worker execution.
  The iPad runtime has no sandbox and no owner-authorised isolated worker environment was
  connected in this round. Connected-worker dispatch therefore fails closed.
- **Owner action required for operational isolation:** authorise and provide an isolated worker
  environment (for example Crabbox/Linux, GitHub Actions ephemeral worker or container host), then
  implement/prove the adapter behind `harness/workers.py` contracts. Until then Round 23 remains
  **contract/bridge complete, operational isolated execution pending owner authorisation**.

## Known limitations
- Logical workspace confinement is not an OS sandbox.
- Worker contracts/results were exercised through the durable lease/result lifecycle (simulated
  contract tests); no connected worker or external project was executed.
- Synthetic fixture revision identity remains canonical snapshot digest; real repository commit
  binding requires the future isolated worker/repository adapter.
- Owner/reviewer authentication remains the existing owner-key/approval inbox model.
- Mission Control remains read-only static HTML.

## Roadmap
- Round 21 — Unified execution authority: complete.
- Round 22 — PCE, durable workflows and logical isolation: complete.
- Round 23 — Agent Bridge and worker contracts: implemented and tested; genuine isolated worker
  demonstration blocked pending owner-authorised environment (requested).
- Round 24 — Providers and subagents: not started; live providers disabled.
- Round 25 — First real supervised project: not started.


## Operational isolation acceptance (post-publication probe)

**Status: BLOCKED — no owner-authorised isolated worker environment is available.**
The operational isolation acceptance gate has **not** passed; no connected worker, container, remote
box or external-project execution was started, and no cost or infrastructure was provisioned.

### Runtime capability probe (actual, iPad runtime)
- `iface.capabilities`: `subprocess: false`, `os_sandbox: false`, `isolated_remote_worker: false`,
  `connected_workers: false`, `live_providers: false`, `in_process_synthetic: true`,
  `logical_workspace_confinement: true`, `durable_workflows: true`.
- `workers.capabilities`: `connected_workers: false`, `isolated_worker: false`,
  `os_sandbox: false`, `isolation_demonstrated: false`, durable job registry true,
  contracts `worker-job/v1` / `worker-result/v1`.
- `workspace.capabilities`: `logical_path_confinement: true`, `symlink_escape_protection: true`,
  `cross_project_workspace_isolation: true`, `protected_file_exclusions: true`,
  `os_sandbox: false`, `process_isolation: false`, `container_isolation: false`.

### Environment assessment (no connection or provisioning attempted)
| Candidate environment | Availability | Assessment |
|---|---|---|
| iPad/Python runtime | Present | No subprocess, no OS sandbox, no container runtime. Logical path confinement is **not** security isolation; arbitrary/untrusted code remains refused. Cannot satisfy the acceptance gate. |
| Existing Crabbox/Linux | Not configured | Runtime reports Crabbox is not set up (Settings → Crabbox, broker URL, GitHub sign-in/token). Leased boxes are billed while leased per runtime guide; cost authorisation/zero-cost availability must be confirmed by owner before setup or lease. |
| GitHub Actions ephemeral Linux | Not provisioned/authorised | Would require owner-authorised workflow changes, repo write/approval, Actions permissions and bounded secret/network policy; not used. |
| Docker/container host | None available | No container host or reachable Linux worker configured on this device. |
| Desktop/laptop worker | Not connected | Future worker environment; no connection or credentials available. |

### Minimum owner decision required
Choose and authorise **one** concrete isolated environment before operational isolation can be
demonstrated:
1. **Crabbox/Linux (recommended by owner note):** owner sets up Settings → Crabbox and explicitly
   confirms cost authorisation (or zero-cost broker allocation) and permits a bounded synthetic
   verification lease.
2. **GitHub Actions ephemeral worker:** owner authorises a bounded, credential-free workflow job
   (synthetic fixture only, no live providers) and any required repository write approval.
3. **Owner-controlled Docker/Linux host:** owner provides an authorised reachable host and explicit
   permission to connect for a bounded synthetic isolation verification.

### Acceptance checklist status
| Requirement | Status |
|---|---|
| Genuine filesystem confinement in isolated worker | Pending owner-authorised environment |
| Cross-project isolation in isolated worker | Logical tests pass; isolated-worker proof pending |
| Credential protection in isolated worker | Contract/logical tests pass; isolated-worker proof pending |
| Network restrictions in isolated worker | Contract validation refuses network; isolated-worker proof pending |
| Resource limits / execution timeouts / process termination | Contract limits defined; isolated-worker proof pending |
| Cancellation / emergency stop propagation | Contract tests pass; isolated-worker proof pending |
| Worker crash recovery / lease expiration | Durable lifecycle tests pass; isolated-worker proof pending |
| Duplicate dispatch protection | Durable lifecycle tests pass; isolated-worker proof pending |
| Evidence authenticity and revision binding | Contract tests pass; isolated-worker proof pending |
| Unified accounting and settlement | Contract tests pass through `JsonExecutionStore`; isolated-worker proof pending |
| Restart consistency WorkerRegistry ↔ JsonExecutionStore | Durable state tests pass; isolated-worker proof pending |
| End-to-end PCE→workflow→Agent Bridge→isolated worker | **Blocked** — no isolated worker environment |

Live providers and `harness_llm` remain disabled; no live provider activation was begun. All 275
existing tests remain passing; this acceptance probe made no code changes to execution authority.


## Owner-authorised three-option adapter status (iPad-only constraint)

The owner requested all three options be progressed while noting only an iPad is currently available.
All three adapter contracts are implemented and fail closed; **none is operationally accepted yet**:

| Option | Implementation status | Operational status on iPad-only setup |
|---|---|---|
| A. GitHub Actions ephemeral worker | `GitHubActionsAdapter` + candidate workflow `isolated-worker.yml` + probe script prepared. Adapter requires owner-approved workflow ref, token provider callback, explicit owner authorisation and validated isolation proof. | **Not demonstrated.** Workflow is unpublished/untested and must not be triggered until owner approves publication and execution. |
| B. Crabbox/Linux | `CrabboxAdapter` prepared; requires broker configured in Settings → Crabbox, injected bounded runner, cost/zero-cost authorisation and validated proof. | **Blocked.** Crabbox is not configured on this device; runtime guide states leased boxes incur cost. |
| C. Owner Docker/Linux host | `LocalContainerAdapter` prepared; requires available docker/podman or Linux host, injected bounded runner, owner authorisation and validated proof. | **Blocked.** No container runtime/Linux host is available on iPad; only iPad access confirmed by owner. |

No adapter connects, leases, provisions or executes externally by default. The candidate workflow
and probe are not proof of security isolation until executed in an authorised environment and
independently reviewed. Operational isolation acceptance remains **BLOCKED**.


## Qualification hardening and bootstrap resolution (self-assessed)

### Bootstrap deadlock (ISO-001) — resolved by separate qualification path
The previous GitHub Actions adapter required an existing isolation proof before dispatch, while
the proof required executing the workflow — a bootstrap deadlock. This is resolved by
`harness/worker_qualification.py`:
- General `AgentBridge.dispatch_job` still requires an already validated proof and owner
  authorisation; it never dispatches a qualification probe.
- `QualificationController` is a separate, narrowly authorised mechanism that can dispatch ONLY a
  fixed reviewed synthetic probe workflow with allowlisted repository/ref/workflow/image and no
  arbitrary commands, job specs or project payloads.
- Qualification requires explicit owner approval via `Approvals` (`qualify_worker_isolation`),
  then independent verification, then a separate owner operational approval
  (`approve_operational_worker`). It never auto-enables connected workers.

### Qualification lifecycle (ISO-001/002/003/011)
States implemented and transition-validated in `state/worker_qualifications.json`
(`worker-qualifications/v1`, schema-checked):
`UNCONFIGURED`, `CANDIDATE`, `QUALIFICATION_AUTHORISED`, `QUALIFICATION_RUNNING`,
`QUALIFICATION_FAILED`, `PROOF_PENDING_REVIEW`, `QUALIFIED`, `OPERATIONALLY_APPROVED`,
`SUSPENDED`, `REVOKED`, `EXPIRED`.

Proof provenance strengthened to `worker-isolation-proof/v2`:
- Binds adapter/worker identity, repository, source revision, workflow ref/revision, workflow run
  id/attempt, container image and pinned image digest, runtime config digest, probe version,
  policy version, challenge nonce, validity window, verification identity, evidence digest,
  provider evidence (run/artifact/conclusion) and claims/limitations.
- Legacy v1, simulated/mocked, incomplete, expired, mismatched, replayed proofs are rejected.
- Provider execution evidence requires an independent verifier callback; self-reported proof alone
  is not accepted. Challenge nonces and proof digests are one-use in durable state.
- Config changes revoke qualification; suspension/revocation/expiry invalidate operational status.

### GitHub Actions default-branch restriction (ISO-012) — important blocker
Official GitHub documentation checked 2026-12-20 confirms:
> "To trigger the workflow_dispatch event, your workflow must be in the default branch."

`Pi-Agent` default branch is `main`; the development branch is `foundation-hardening`. Therefore the
candidate qualification workflow on `foundation-hardening` **cannot be manually dispatched** unless
the workflow also exists on the default branch. Per protocol, `main` was **not** modified to work
around this. `GitHubActionsQualificationTransport.preflight` explicitly refuses with this reason
unless an owner-authorised default-branch workflow availability decision is recorded. Safe
alternatives requiring owner decision: (a) owner authorises a narrowly scoped qualification
workflow file on `main` (not a merge of development work), or (b) owner authorises a controlled
push-trigger route on `foundation-hardening` with owner-approved commit only. No route was bypassed.

### Container/workflow hardening (ISO-004/005/006/007/008/013)
Updated both candidate workflows (`.github/workflows/isolated-worker.yml` and
`.github/workflows/isolated-worker-qualification.yml`):
- Immutable image digest pinned from Docker Hub manifest metadata checked 2026-12-20:
  `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14`.
- `--network none`, `--read-only`, `--user 65534:65534`, `--cap-drop ALL`,
  `--security-opt no-new-privileges:true`, `--tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m`,
  `--memory 256m`, `--memory-swap 256m`, `--cpus 1`, `--pids-limit 64`,
  `--ulimit nofile/nproc`, `--ipc none`, read-only workspace mount, no Docker socket, no
  privileged/host PID/network flags, no inherited secrets (`-e` only explicit non-secret values).
- `permissions: contents: read`; `actions/checkout` with `persist-credentials: false`; fixed input
  regex validation; no `${{ secrets.* }}` references.
- Qualification workflow accepts only `qualification_id`, `challenge_nonce`, `config_digest`; it
  runs only the fixed probe script; no commands/job specs.
- Distinction documented: container isolation is not VM isolation; a finite synthetic probe does
  not prove absolute isolation or safe arbitrary code execution.

### Official sources checked (2026-12-20)
- GitHub Docs — Manually running a workflow: workflow_dispatch requires workflow on default branch.
  https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow
- GitHub Docs — Workflow syntax / GitHub-hosted runners and free standard runners for public
  repositories. https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- GitHub Docs — Billing for GitHub Actions (public repo standard runners free independently;
  private repo usage measured against included compute/storage).
  https://docs.github.com/en/billing/concepts/product-billing/github-actions
- GitHub Docs — GITHUB_TOKEN permissions.
  https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication
- Docker Hub registry manifest metadata for `library/python:3.12-slim`
  (`Docker-Content-Digest: sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14`).
- Pi runtime environment guide: Crabbox not set up; leased boxes cost money while leased.

### Infrastructure comparison (verified vs unverified)
| Option | Cost basis (as verified) | iPad accessibility | Isolation status | Recommendation |
|---|---|---|---|---|
| A. GitHub Actions hosted runner + restricted container | Standard GitHub-hosted runners free for public repositories per GitHub billing docs checked 2026-12-20; account/billing terms may still apply | Yes (remote via GitHub) | Candidate; container restrictions defined but not executed/proven; workflow_dispatch default-branch blocker | **First candidate** after owner authorises default-branch/qualification route |
| B. Crabbox/Linux | Runtime guide says leased boxes cost money while leased; pricing/zero-cost not verified | Potentially via Pi Crabbox tools after owner setup | Not configured; isolation mechanism/VM guarantees unverified | Second; requires owner setup + cost authorisation |
| C. Owner-controlled Linux/Docker host | Hardware/electricity/host cost; no host available | Requires external host; unavailable on iPad-only | Docker/Podman hardened container candidate; not available | Third |
| D. Ephemeral cloud VM | Provider pricing not verified in this pass | Remote via API | VM isolation candidate; credentials/billing/cleanup unverified | Evaluate later |
| E. MicroVM/hardened sandbox service | Provider pricing/availability not verified | Remote via API | Potential stronger isolation; unverified | Evaluate later |

Smallest suitable infrastructure to complete M1/Phase 1: an authorised ephemeral Linux/container
worker route with owner-approved fixed probe. GitHub Actions remains first candidate but is
currently blocked by the default-branch workflow_dispatch requirement until owner decides the safe
route. No service was provisioned, leased or charged.

### Qualification readiness
- Implemented and self-tested: qualification lifecycle, proof v2 binding/replay/expiry/revocation,
  restricted qualification transport contract, hardened workflow candidates, pinned image digest,
  adapter fail-closed contracts.
- Not demonstrated: real external qualification run, provider evidence retrieval, independent
  verification of actual isolation proof, operational approval.
- **Operational isolation remains BLOCKED.** No external execution occurred; live providers,
  `harness_llm`, connected workers and external project execution remain disabled.


## Option B controlled push-trigger qualification route (prepared, awaiting owner approval)

Owner selected Option B: controlled GitHub Actions qualification on `foundation-hardening`, with
`main` unchanged. A one-shot push-trigger route is prepared in the candidate workspace but **not
published and not triggered**:

- `.github/workflows/isolated-worker-qualification-push.yml`
  - `on: push` restricted to `foundation-hardening` and path
    `.github/qualification-requests/QUAL-0001.json`; no `main` trigger; no `workflow_dispatch`.
  - `permissions: contents: read`, `persist-credentials: false`, `timeout-minutes: 10`, one
    standard `ubuntu-latest` runner, concurrency group for the qualification id.
  - Validates exact request file values, rejects forced push, requires `github.event.before ==`
    approved baseline `4c3c5632fa0592c8caca3186f5c35150fef6ddbd`, requires `run_attempt == 1`
    (GitHub workflow re-runs are rejected before the container), requires changed files to equal
    the exact approved **8-file** publication scope (workflow + request + 6 modified docs/test/code
    files), rejects any additional/missing changed file, rejects if request already existed at
    `before`, verifies blob digests for all 7 non-request publication files including the workflow
    revision, then checks out the exact approved baseline and runs the fixed probe in the hardened
    container with no credentials/network.
  - **Correction:** an earlier candidate incorrectly required exactly two changed files while the
    publication batch had eight; that manifest `004170c7…` is invalidated. The corrected preflight
    is implemented in `harness/worker_qualification.validate_publication_preflight` and tested for
    exact-scope pass plus extra/missing/re-run/forced/replay/blob-mismatch rejection.
- `.github/qualification-requests/QUAL-0001.json`
  - Binds repository, branch, workflow, approved baseline/source revision/parent `4c3c5632…`,
    qualification id `QUAL-0001`, challenge nonce `qual-yFwjiuQQjHHJa2sO_8IcpTb4`, config digest
    `sha256:27f3bc248b1121fdc2ac0a6cb385ed24dd4101a3c645f25dc781f9d5242d3ea9`, **baseline**
    publication manifest `f3c412c7…` (previously published), pinned image digest, fixed runtime
    config digest, probe/policy versions, network policy `none`, `one_shot: true`, exact 8-file
    `publication_changed_files` scope and `publication_blob_shas` for all non-request files.
  - The **new** qualification publication manifest is bound externally by the owner approval of
    the corrected repo_batch dry-run (`qualification_publication_manifest_binding`); a commit
    cannot embed its own manifest digest self-referentially.
- Publication of the candidate batch containing both files is the single approval request: it
  publishes the trigger route AND causes exactly one GitHub Actions qualification run for
  `QUAL-0001`. It is not published yet; no external execution has occurred.
- Existing workflows: `validate.yml` runs on push/pull_request and already ran for publication
  `4c3c5632…` (push run `50756954303`, PR run `50756960075`), not qualification. `ui-security.yml`
  is listed on GitHub but not present on this branch; it did not trigger for this push.
- GitHub repository checks: visibility public; Actions enabled; allowed actions all; default
  workflow permissions `read`; standard GitHub-hosted runners free for public repositories per
  official billing docs (no charge expected). No billing usage API access was available through
  the current token in this pass; zero additional expenditure is expected for one standard Linux
  public-repo run but owner should confirm repository billing state.


## QUAL-0001 operational qualification evidence (self-assessed; pending independent review)

The authorised one-shot GitHub Actions qualification ran successfully:
- Trigger commit `ccd1debdc034d5806a5cc3fa1389c68fd2f4fde4` (parent/approved baseline `4c3c5632…`)
- Run `50768991023`, attempt `1`, conclusion **success**, URL
  https://github.com/jayprophit/Pi-Agent/actions/runs/50768991023
- Probe step completed in ~4s; job ~10s; run ~17s.
- Artifact `qualification-proof-QUAL-0001` id `17423891958`, API digest
  `sha256:51c365d0de238c7faa4264ac84830215cdca20b064f4c15e3187275a2946123c`
- Extracted `proof.json` SHA-256
  `55accf12860f839efd6ed8ba8391f9f6e7dc17316c2f52f9768fb521c0adaf60`
- Proof schema `worker-isolation-proof/v2`, `isolation_verified: true`, all seven probe flags true,
  nonce/config/revision/image/runtime bindings match, internal digest matches, valid until
  `2026-12-22T09:22:09Z`.
- Full evidence report: `docs/ROUND23_QUALIFICATION_EVIDENCE.md`,
  `reports/round23-qualification-evidence.json`,
  `reports/round23-qualification-proof-QUAL-0001.json`.

**Operational status remains NOT APPROVED / pending independent review.** Mechanical
self-verification is not independent verification. Connected workers, live providers,
`harness_llm` and external-project execution remain disabled. A separate retirement batch deleting
the one-shot request/workflow is prepared but not published; it requires independent review and
explicit owner approval.


## Independent review corrections (ISO-017..ISO-020) — self-assessed

Kai/ChatGPT independently verified the QUAL-0001 artifact/run and returned PASS for the bounded
synthetic isolation demonstration, FAIL for full operational acceptance due to source defects.
Corrections implemented in this candidate:

- **ISO-017 revision binding:** proof schema upgraded to `worker-isolation-proof/v3`; separates
  `source_revision` (approved baseline code under test), `trigger_commit` (publication/run head),
  `workflow_commit`, `workflow_file_blob_sha`, `workflow_run_head_sha` and provider evidence
  run id/attempt/head SHA. QualificationController accepts the legitimate two-revision design and
  rejects mismatched trigger/workflow/source bindings. Legacy v1/v2 proofs remain historical only.
- **ISO-018 proof authenticity:** `validate_isolation_proof` now independently recomputes the proof
  content digest; `QualificationController.ingest_proof` requires exact downloaded proof artifact
  bytes and artifact ZIP SHA-256, verifies them against independently retrieved provider metadata,
  rejects modified payloads/substituted artifacts, and stores raw proof and provider evidence
  separately.
- **ISO-019 authoritative operational approval:** `AgentBridge.dispatch_job` no longer accepts
  adapter booleans/self-declared proof/owner strings. It requires `qualification_id`, loads the
  authoritative durable qualification record, and validates state `OPERATIONALLY_APPROVED`,
  proof v3, expiry/revocation/suspension/config-change invalidation, exact adapter/worker/
  environment/workflow/runtime-config binding and applicable job policy.
- **ISO-020 general worker contract:** `GitHubActionsAdapter` workflow defaults to
  `.github/workflows/isolated-worker.yml`; dispatch payload inputs now exactly match the workflow
  contract (`job_id`, `spec_digest`, `project_id`, `task_id`, `workflow_id`, `revision`,
  `job_spec_b64`) with fixed synthetic validation. General worker operation remains disabled and
  subject to the workflow_dispatch default-branch restriction; no arbitrary workloads or external
  projects enabled.
- **QUAL-0001 preserved immutable:** original proof/artifact/evidence not modified or rerun.
- **QUAL-0002 prepared:** `docs/QUAL-0002_PREPARATION.md` records planned new nonce `qual-GM1lMQP3u4P3x-gFgAHy_r2I` and
  corrected bindings; request generation helper `prepare_push_qualification_request` added; actual
  QUAL-0002 request waits for the published correction commit SHA and separate owner approval.
- **Retirement batch prepared (not published):** delete `.github/qualification-requests/QUAL-0001.json`
  and `.github/workflows/isolated-worker-qualification-push.yml` via fresh repo_batch with
  `allow_deletions=true` and exact `delete_paths`.
- Probe limitations documented accurately: resource checks verify memory/PID upper bounds, not
  every exact configured limit; child-process termination/temp cleanup do not establish remote job
  cancellation or full host cleanup; finite synthetic probe does not prove all escapes or safety
  of arbitrary untrusted code.
- Tests: **301 passing, 0 failures, 0 skipped** (287 preserved + ISO-017/018/019/020 regression
  tests). Operational acceptance remains **BLOCKED / pending fresh qualification + independent
  review + separate owner approval**.


## Expanded worker contract verification and final acceptance status (self-assessed)

Added `harness/tests/test_round23_contracts.py` (7 tests) covering worker-job/v1 and
worker-result/v1 contracts, canonical spec digests, transport payload/workflow input parity,
proof v3 digest/revision/expiry rejection, authoritative operational approval, lifecycle/restart/
orphan/duplicate/accounting behaviour and the security-negative matrix. Also added
`docs/ROUND23_ACCEPTANCE_MATRIX.md` with explicit unit/integration/synthetic/remote/independent/
operational statuses.

Current suite: **301 passing, 0 failures, 0 skipped** (291 baseline preserved + 7 contract tests).

Operational acceptance remains **BLOCKED**:
- QUAL-0002 is prepared in `.github/qualification-requests/QUAL-0002.json` and the one-shot push
  workflow updated for v3 bindings/source revision `6c45487…` with fresh nonce
  `qual-GM1lMQP3u4P3x-gFgAHy_r2I`. Publication of this batch will trigger exactly one QUAL-0002
  run and requires explicit owner approval (publication + execution).
- Genuine provider evidence through the actual QualificationController, independent review of the
  correction commit, separate owner operational approval, and an actual restricted Agent
  Bridge-to-worker synthetic roundtrip remain pending.
- QUAL-0001 remains immutable historical evidence; retirement deletion batch is prepared but not
  published. `main` unchanged; live providers/`harness_llm`/production workers/external projects
  disabled; no expenditure.


## Final QUAL-0002 preflight corrections (self-assessed)

Before QUAL-0002 publication, four final preflight checks were verified/corrected:
1. **Proof object ↔ authenticated bytes:** `QualificationController.ingest_proof` now parses the
   verified downloaded proof bytes and rejects any mismatch with the supplied proof object
   (`proof-bytes-object-mismatch`), even when each has a valid independent digest. Regression test:
   `test_final_preflight_proof_object_must_equal_authenticated_bytes`.
2. **Durable QUAL-0002 controller binding:** added `bind_push_qualification_request` (creates real
   CANDIDATE record with exact nonce/config/digest via store; idempotent; rejects mismatch) and
   `mark_push_qualification_dispatched` (requires QUALIFICATION_AUTHORISED; transitions to
   QUALIFICATION_RUNNING with publication commit/manifest dispatch binding). Regression test:
   `test_final_preflight_qual0002_binds_real_durable_controller_record`. The push request is
   therefore bound to the real lifecycle, not reconstructed after execution.
3. **No circular digest:** workflow does not embed the config digest; preflight recomputes config
   digest from request fields plus the actual workflow git blob at the trigger commit. Test:
   `test_final_preflight_qual0002_scope_and_no_circular_digest` (also checks changed workflow blob
   invalidates binding).
4. **Exact 10-file scope:** QUAL-0002 request/workflow preflight accepts the exact 10-file proposed
   publication scope and rejects unauthorised additional files; tested in the same regression test.

Current suite: **301 passing, 0 failures, 0 skipped** (298 preserved + 3 final-preflight tests).
Operational acceptance remains BLOCKED pending approved publication/execution of QUAL-0002,
controller ingestion of genuine provider evidence, independent review, separate owner operational
approval and actual restricted Agent Bridge-to-worker synthetic roundtrip.


## QUAL-0002 evidence collection and independent review (self-assessed)
- Published commit `8e57cce5c0fd1ad8ff463339b5ec8af6d068f778`; GitHub Actions run `50782047807`
  attempt 1 success, artifact `17427829983`.
- Artifact ZIP SHA-256 `sha256:15e41c5deaebf4d377a37ac613d52d7cdef8b34a2cc53040f4a6e83556627c98`;
  proof SHA-256 `sha256:494a864cb80d0aab562fb0587f1ea50ad966a00a83e239f0d16d5d5e286d8720`;
  internal evidence digest `sha256:6954e89277a736de321a9f9a1234724c981403d52c5cb6318d65e69cd28f04fc`;
  config digest `sha256:43c31414d7f7fb270f58e1d83d6faffb0ec04a8397fa1300fedaf104d22f3343`.
- Genuine evidence ingested through actual `QualificationController.ingest_proof` to
  `PROOF_PENDING_REVIEW`; independent reviewer Kai/ChatGPT verdict
  **PASS_WITH_NON_BLOCKING_FINDINGS** recorded through controller → `QUALIFIED`.
- Proof validity verified (valid until `2026-12-22T10:38:04Z`; not extended/rewritten).
- Owner operational approval request **APR-6427385a** created and pending; no operational approval
  granted; no production workers/live providers/`harness_llm`/external-project execution enabled.
- Operational workflow blob `3453b868843ef18469c5a2ec50c1628dd68b5484` verified against fixed
  runtime config/image and adapter contract inputs; `workflow_dispatch` default-branch restriction
  still blocks actual remote roundtrip pending approved operational trigger publication.
- Added simulated local roundtrip contract test (injected transport; clearly not remote):
  **302 passing, 0 failures, 0 skipped**.
- Round 23 operational acceptance remains BLOCKED until owner operational approval, approved
  operational trigger publication, and actual restricted remote roundtrip acceptance.


## Final Round 23 remote roundtrip, workflow completion and settlement hardening (self-assessed)
- Actual remote synthetic worker roundtrip **ROUNDTRIP-0001 / JOB-0001** executed at published
  commit `91bb048503d2f703df2fc738c9f9d5aae0d34bae`; GitHub Actions run `50789246231` attempt 1
  success; job `156735021702`; artifact `17433480017` (`worker-result-JOB-0001`), ZIP SHA-256
  `sha256:e8035bc891b0735e9d671a4c7dd24aaab400bb8ffde5742e169de3ccc466d0de`; logs ZIP SHA-256
  `sha256:12fc471f34d0117ac48c5acb817a26798829f213ec0ff3cf92eb4e4bf873571d`.
- Worker result: valid `worker-result/v1`, 2/2 remote tests passed, 0 failed, canonical result
  digest `sha256:9debb1c85ed7c15df5ba15892a7435662af7c3a3988e89427688713bbcd92aa0`, evidence
  SHA-256 `sha256:050b27b88c9692eb106fd170bd7f5e3c7c8797d5cc1411348327a8cbba8ee5b2`, size 807.
- Independent reviewer Kai/ChatGPT verdict: **PASS** for bounded remote synthetic worker execution.
- Independent verification recorded on JOB-0001. TASK-0001 verified through TaskBoard evidence +
  independent reviewer mechanism (source revision `6c45487…`). WF-0001 resumed through
  authoritative `WorkflowEngine`/PCE lifecycle and reached `completed`/`complete` with validation
  gate ready; worker evidence preserved alongside PCE evidence; no remote execution repeated.
- Confirmed settlement defect corrected in `harness/workers.py`: successful `complete_job` now
  reconciles accounting before committing `completed`; reconciliation failure transitions job to
  `uncertain` / `accounting-failed`, raises `WorkerAccountingError`, leaves reservation
  conservative and does not attach task/workflow evidence. Regression test added.
- Operational workflow now enforces `max_seconds` (container `timeout`, hard cap 120) and
  `max_output_bytes` (hard cap 200000), and future public payloads use logical `workspace_id`
  without absolute device-local workspace paths. Regression tests added.
- Remote failure/timeout/cancellation-recovery acceptance tests prepared in
  `docs/ROUND23_FAILURE_RECOVERY_TESTS_PLAN.md`; not executed; each requires separate owner
  approval and one-shot publication. Remote limit verification pending that approval.
- Consumed one-shot triggers (QUAL-0001, QUAL-0002, ROUNDTRIP-0001) and the qualification push
  workflow are retired in the final approved deletion batch (`allow_deletions=true`, exact
  delete_paths), preserving historical evidence.
- Tests: **379 passing, 0 failures, 0 skipped** (348 + 1 canonical policy authority test).
- `main` unchanged; no production workers, live providers, `harness_llm`, external-project
  execution or additional expenditure. Round 23 operational closure remains subject to the
  separately authorised remote failure/timeout/cancellation tests if the owner requires them.
