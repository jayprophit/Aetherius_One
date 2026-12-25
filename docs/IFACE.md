# Aetherius ONE — independent harness interface (harness-iface/1.0)

Round 7 Deliverable D. The interface is a **versioned structured JSON command layer** that does not
depend on the Pi conversation UI. Layers are separated:

| Layer | Where |
|---|---|
| Engine | `harness/*` (projects, assess, budgets, project_engine, tasks, pagination, …) |
| Provider adapters | `harness/llm.py`; live calls remain **disabled** until every runtime (including the TypeScript gateway) uses the authoritative budget ledger |
| Execution adapters | in-process Python runner — **deny by default**, allowed only for approved synthetic fixtures (`demo`, `demo-inventory`, `expenses`); isolated worker adapter not built |
| Presentation | `harness/dashboard.py` (Mission Control), this JSON interface |

## Usage

Python API:

```python
from harness.iface import dispatch, capabilities
reply = dispatch({"op": "project.list", "args": {}}, workspace="/path/to/workspace")
```

CLI (JSON in, JSON out; exit 0 on ok, 1 on error):

```sh
python3 -c "from harness.iface import main; main()" '{"op":"project.seed_defaults","args":{}}' /path/to/workspace
python3 -c "from harness.iface import main; main()" '{"op":"project.list","args":{}}' /path/to/workspace
python3 -c "from harness.iface import main; main()" '{"op":"project.assess","args":{"root":"/path/to/workspace/repo"}}' /path/to/workspace
python3 -c "from harness.iface import main; main()" '{"op":"budget.status","args":{}}' /path/to/workspace
python3 -c "from harness.iface import main; main()" '{"op":"runtime.capabilities","args":{}}' /path/to/workspace
```

State lives in `<workspace>/.harness-state` (override with `state_dir=`): registry `state/projects.json`,
unified execution ledger `state/execution.json` (budgets and provider requests; legacy
`state/budgets.json`/`state/provider_requests.json` are read-only views after cutover),
durable workflows `state/workflows.json`, workspaces `state/workspaces.json`, worker jobs
`state/workers.json`, assessments `assessments/`.

## Operations

- `interface.describe`, `runtime.capabilities`
- Registry: `project.seed_defaults`, `project.register`, `project.list`, `project.get`, `project.search`, `project.update` (optimistic `expected_rev`, stale rejected), `project.export`, `project.import` (stale refused)
- Assessment (read-only, no execution, no transmission): `project.assess` → JSON + Markdown under `assessments/`
- Planning: `plan.tasks` (dependency-ordered from registry tasks)
- Budgets: `budget.status`, `budget.set_limits`, `budget.reserve`, `budget.reconcile`, `budget.emergency_stop`, `budget.clear_stop`
- Tasks: `task.list`, `task.get`, `task.pause`, `task.resume`, `task.cancel`, `task.evidence`
- Execution: `run.synthetic` (approved synthetic fixtures only; anything else is refused)
- Review artefacts: `patch.generate`, `handover.generate`

Every reply: `{"ok": true, "interface": "harness-iface/1.0", "op": …, "result": …, "at": …}` or
`{"ok": false, "error": "ExceptionType: message"}`.

## Clients

Present today: Pi extension bridge (`extensions/harness_bridge.ts`) and this local Python/JSON interface.
**Not built yet** (planned consumers): Aetherius ONE iPad UI, Android companion, web client, desktop/laptop
clients, authorised isolated workers. No native client is claimed to exist.

## Round 10–12 additions

- iPad app `extensions/aetherius_app.ts` (`/aetherius`, session app **Aetherius ONE**) is presentation-only. It exposes only: `project.list`, `project.select`, `project.selected`, `task.list`, `task.create`, `task.start`, `task.cancel`, forwarded to `harness.iface.dispatch`; no budget, provider, publish or execution operations. See `docs/IPAD_USAGE.md`.
- `project.select` returns `{selected, project}` and persists `selection.json` under the state root; `project.selected` returns the same selection. Invalid project IDs are refused (`ok:false`).
- `task.create` requires a non-empty title; `task.start` transitions a queued task to `in_progress`; `task.cancel` records a failed/cancelled task with reason.
- `task.list`/`task.get` attach `validation_gate`, `effective_status` and `verification_stale` for verified tasks; stale verification is reported, never hidden. Mission Control applies the same gate (CAP-GOV-0012).

## Round 14 additions — Secure Enclave challenge-response identity

- `identity.enroll` `{role:"owner"|"reviewer", actor, public_key, owner_key}`: enrolls a P-256 public key (rawXYBase64 or SPKI DER base64); requires configured owner key.
- `identity.revoke` `{role, actor, owner_key}`: revokes an identity.
- `identity.challenge` `{role, actor, action, binding_digest, ttl?}`: returns a one-use payload `{challenge_id, role, actor, action, binding_digest, expires}` to sign as canonical JSON (sorted keys, no spaces) with the enrolled key (e.g. via Pi `receipt_sign`).
- `identity.verify` `{signed_payload, signature, action?, binding_digest?}`: checks binding, expiry, enrolled key and one-use status.
- Owner receipts for budget operations: `budget.set_limits` accepts `owner_receipt:{signed_payload,signature}` bound to `action_digest("budget.set_limits", {"limits": limits})`; `budget.clear_stop` accepts a receipt bound to `action_digest("budget.clear_emergency_stop", {"reason": reason})`. Replay, expired, wrong-role/actor, wrong-binding and tampered signatures are refused. Legacy `owner_key` still works when configured.
- Limits: enrolment/revocation require `AETHERIUS_OWNER_KEY`; recovering from loss of that key is an owner-blocked procedure. Reviewer independence still requires a distinct reviewer key enrolled and an authenticated review UI (not built).


## Round 22 additions — PCE, durable workflows, isolation and change proposals

- `workflow.create` `{project_id|project, fixture?, tasks?, client_key?, actor?}`: creates a durable workflow (`WF-####`); dependency cycles/missing dependencies are rejected.
- `workflow.status` `{id}`, `workflow.list` `{status?}`, `workflow.execute`/`workflow.resume` `{id, repo_root?, stop_after?}`, `workflow.cancel` `{id, reason?}`, `workflow.plan` `{project_id|project, tasks?}`.
- `workspace.allocate` `{project_id|project, revision?}`, `workspace.status`, `workspace.verify` `{project_id|project, path?}`: logical per-project workspace confinement (not an OS sandbox); cross-project access rejected.
- `evidence.verify`/`completion.verify` `{checkpoint, approval_id?, publication?}`: bound evidence manifest and completion gate verification.
- `change.verify` `{path, source_dir?, expected_baseline?, expected_digest?}`, `change.request_approval` `{path, agent?, task?, ttl_seconds?}`, `change.authorise_publication` `{path, approval_id, agent?, task?}`, `change.publish` (always refused — direct publication is prohibited; use `repo_batch` dry-run + owner approval).
- `worker.contract` `{build?, ...}` and `worker.dispatch` (always fails closed; connected workers remain disabled until Round 23).
- `runtime.capabilities` now reports `logical_workspace_confinement`, `os_sandbox: false`, `durable_workflows`, `evidence_binding`, `connected_workers: false` and `live_providers: false`.


## Round 23 additions — Agent Bridge and worker contracts

- `worker.submit` `{project_id|project, workflow_id?, task_id, workspace_root?, revision, commands?, acceptance?, evidence_expected?, limits?, repo?, client_key?, approval_id?, reservation_id?, requires_approval?, estimate?}`: queues a durable `JOB-####` in `state/workers.json` after project/workspace/revision/contract checks; optional budget reservation through the unified execution ledger.
- `worker.approval.request` `{job_id, agent?, task?, ttl_seconds?, reason?}` and `worker.approval.authorise` `{job_id, approval_id, agent?, task?}`: existing `Approvals` inbox action `dispatch_worker` bound to exact job spec digest, project/revision resource and task.
- `worker.lease` `{job_id, worker_id, lease_seconds?}`, `worker.start`, `worker.heartbeat`, `worker.complete`, `worker.fail`, `worker.cancel`, `worker.recover`, `worker.requeue`, `worker.status`, `worker.list`: durable lease/result lifecycle with duplicate-dispatch rejection, conservative cancellation/recovery and bound evidence/artifact validation.
- `bridge.status`: worker capabilities and pending/uncertain/recovery job summary.
- `worker.dispatch` remains **fail-closed**: connected workers are disabled until an owner-authorised genuinely isolated environment is proven. Simulated contract tests never establish operational isolation.


## Round 23 adapter contract addition

- `worker.adapters`: read-only capability report for `github-actions`, `crabbox` and
  `local-container` adapters plus worker capabilities. All adapters fail closed until owner
  authorisation, configured environment and validated non-simulated `worker-isolation-proof/v1`.


## Round 23 qualification hardening additions

- `qualification.states`: read-only qualification lifecycle states/transitions and fixed probe/policy versions.
- `qualification.list` / `qualification.status` `{id|qualification_id}`: read-only durable qualification records and operational status. No qualification dispatch operation is exposed via the general interface.
