"""Round 23 Agent Bridge, worker contracts and controlled delegation.

The bridge manages durable worker jobs, leases, cancellation, recovery and evidence ingestion
without introducing a competing execution-accounting authority (budgets remain in
``JsonExecutionStore``; approvals in ``Approvals``; workflow state in ``WorkflowStore``; task
state in ``TaskBoard``).

Genuine OS/process/container isolation is NOT available on this iPad runtime. Connected workers
remain disabled and dispatch fails closed until an owner-authorised isolated environment is
selected and proven (Round 23 owner gate). The durable lease/result lifecycle can be exercised
by contract tests without claiming that a connected or isolated worker ran.
"""
import hashlib
import json
import os
import re
import time
import uuid

from .workspace import (IsolationUnavailable, Workspace, WorkspaceDenied, WorkspaceRegistry,
                        require_isolated_worker)
from . import evidence as _evidence
from . import worker_results as _worker_results

WORKER_SCHEMA = "worker-job/v1"
RESULT_SCHEMA = "worker-result/v1"
JOBS_SCHEMA = "workers/v1"
JOB_STATUSES = {"queued", "leased", "running", "completed", "failed", "cancelled", "uncertain", "blocked", "rejected"}
TERMINAL_JOB_STATUSES = {"completed", "failed", "cancelled", "rejected"}

class WorkerError(Exception):
    pass

class WorkerDisabled(WorkerError):
    pass

class WorkerContractError(WorkerError):
    pass

class WorkerAuthorizationError(WorkerError):
    pass

class WorkerStateError(WorkerError):
    pass

class WorkerAccountingError(WorkerError):
    pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")

def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()

def build_job_spec(project_id, workflow_id, task_id, workspace_root, revision, commands=None,
                   acceptance=None, evidence_expected=None, limits=None, repo=None,
                   workspace_id=None, logical_workspace=False):
    if not project_id or not task_id or (not workspace_root and not logical_workspace):
        raise WorkerError("project_id, task_id and workspace_root are required")
    if not revision:
        raise WorkerError("revision binding required for worker contract")
    if not isinstance(project_id, str) or not re.fullmatch(r"PROJ-[A-Z0-9][A-Z0-9-]{0,63}", project_id):
        raise WorkerContractError("invalid project id in worker contract: %r" % (project_id,))
    if not isinstance(task_id, str) or not re.fullmatch(r"TASK-[A-Z0-9-]{1,40}", task_id):
        raise WorkerContractError("invalid task id in worker contract: %r" % (task_id,))
    lim = dict(limits or {})
    spec = {
        "schema": WORKER_SCHEMA,
        "created_at": _now(),
        "project_id": project_id,
        "workflow_id": workflow_id,
        "task_id": task_id,
        "repo": repo,
        "revision": revision,
        "commands": list(commands or []),
        "acceptance": list(acceptance or []),
        "evidence_expected": list(evidence_expected or []),
        "limits": {"network": bool(lim.get("network", False)),
                   "credentials": lim.get("credentials", "none"),
                   "max_seconds": int(lim.get("max_seconds", 300)),
                   "max_output_bytes": int(lim.get("max_output_bytes", 1_000_000))},
        "isolation": {"required": "container-or-vm", "os_sandbox_available_here": False,
                      "connected_workers_enabled": False},
    }
    if logical_workspace:
        wid = workspace_id or ("WS-" + hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:16].upper())
        if not isinstance(wid, str) or not re.fullmatch(r"WS-[A-Z0-9][A-Z0-9-]{0,63}", wid):
            raise WorkerContractError("invalid logical workspace id: %r" % (wid,))
        spec["workspace_id"] = wid
    else:
        spec["workspace_root"] = os.path.realpath(os.path.abspath(workspace_root))
        if workspace_id:
            spec["workspace_id"] = workspace_id
    return spec

def spec_digest(spec):
    return _digest(spec)

def validate_job_spec(spec):
    reasons = []
    if not isinstance(spec, dict) or spec.get("schema") != WORKER_SCHEMA:
        return {"ok": False, "reasons": ["invalid worker job schema"]}
    for k in ("project_id", "task_id", "revision"):
        if not spec.get(k):
            reasons.append("missing required worker contract field: %s" % k)
    if not spec.get("workspace_root") and not spec.get("workspace_id"):
        reasons.append("missing required worker contract field: workspace_root/workspace_id")
    if spec.get("project_id") and not re.fullmatch(r"PROJ-[A-Z0-9][A-Z0-9-]{0,63}", str(spec.get("project_id"))):
        reasons.append("invalid project id")
    if spec.get("task_id") and not re.fullmatch(r"TASK-[A-Z0-9-]{1,40}", str(spec.get("task_id"))):
        reasons.append("invalid task id")
    if spec.get("workspace_root"):
        wr = str(spec.get("workspace_root"))
        if not os.path.isabs(wr) or ".." in wr.split(os.sep):
            reasons.append("workspace_root must be an absolute canonical path")
    if spec.get("workspace_id") is not None:
        wid = str(spec.get("workspace_id"))
        if not re.fullmatch(r"WS-[A-Z0-9][A-Z0-9-]{0,63}", wid):
            reasons.append("workspace_id must be a logical workspace identifier (WS-...)")
        if spec.get("workspace_root") and os.path.isabs(wid):
            reasons.append("workspace_id must not be an absolute path")
    lim = spec.get("limits") or {}
    if lim.get("credentials") != "none":
        reasons.append("worker contract must not carry credentials")
    if lim.get("network"):
        reasons.append("worker contract network access is not authorised")
    try:
        if int(lim.get("max_seconds", 0)) <= 0:
            reasons.append("max_seconds must be positive")
        if int(lim.get("max_output_bytes", 0)) <= 0:
            reasons.append("max_output_bytes must be positive")
    except Exception:
        reasons.append("worker limits must be integers")
    if not isinstance(spec.get("commands", []), list) or any(not isinstance(c, str) for c in spec.get("commands", [])):
        reasons.append("commands must be a list of strings")
    else:
        import re as _re
        for c in spec.get("commands", []):
            if _re.search(r"(s[ ]?k-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|BEGIN [A-Z ]*PRIVATE KEY)", c):
                reasons.append("credential material embedded in commands is rejected")
                break
    try:
        if len(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")) > 1_000_000:
            reasons.append("job spec exceeds maximum payload size")
    except Exception:
        reasons.append("job spec is not JSON serialisable")
    if not isinstance(spec.get("acceptance", []), list) or not isinstance(spec.get("evidence_expected", []), list):
        reasons.append("acceptance and evidence_expected must be lists")
    if not (spec.get("isolation") or {}).get("required"):
        reasons.append("worker contract must declare isolation requirement")
    if any(k in spec for k in ("secrets", "credentials", "env")):
        reasons.append("worker contract must not embed secrets/env")
    return {"ok": not reasons, "reasons": reasons}

def dispatch_worker(spec):
    """Operational connected-worker dispatch is disabled until an owner-authorised isolated
    environment is selected and proven. Never falls back to in-process execution."""
    v = validate_job_spec(spec)
    if not v["ok"]:
        raise WorkerError("invalid worker job contract: " + "; ".join(v["reasons"]))
    require_isolated_worker("connected worker dispatch")
    raise WorkerDisabled("connected workers are disabled until an owner-authorised isolated worker environment is proven")

def capabilities():
    return {"connected_workers": False, "worker_contract_schema": WORKER_SCHEMA,
            "worker_result_schema": RESULT_SCHEMA, "durable_job_registry": True,
            "os_sandbox": False, "isolated_worker": False, "isolation_demonstrated": False,
            "adapters": ["github-actions", "crabbox", "local-container"],
            "any_operational_adapter": False,
            "note": "Agent Bridge and durable worker contracts implemented; genuine isolated execution "
                    "requires owner-authorised worker environment and is not claimed operational."}

class WorkerRegistry:
    """Durable worker job registry (state/workers.json, schema workers/v1)."""
    DOC = "workers"

    def __init__(self, state_root):
        from .store import JsonStore
        self.root = os.path.abspath(state_root)
        self.store = JsonStore(state_root)
        self._d = self.store.read(self.DOC, {"schema": JOBS_SCHEMA, "seq": 0, "jobs": {}, "client_keys": {}, "workers": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != JOBS_SCHEMA:
            self._d = {"schema": JOBS_SCHEMA, "seq": 0, "jobs": {}, "client_keys": {}, "workers": {}}

    def _lock(self):
        return self.store.lock(self.DOC, timeout=10.0)

    def _reload(self):
        d = self.store.read(self.DOC, {"schema": JOBS_SCHEMA, "seq": 0, "jobs": {}, "client_keys": {}, "workers": {}})
        if not isinstance(d, dict) or d.get("schema") != JOBS_SCHEMA:
            d = {"schema": JOBS_SCHEMA, "seq": 0, "jobs": {}, "client_keys": {}, "workers": {}}
        self._d = d

    def _save(self):
        self._d["updated_at"] = _now()
        self.store.write(self.DOC, self._d)

    def _audit(self, event, **kw):
        rec = {"at": _now(), "event": event}
        rec.update(kw)
        self.store.append_jsonl("audit", rec)

    def create(self, spec, actor="bridge", client_key=None, approval_id=None, reservation_id=None,
               requires_approval=False, estimate=None, workspace_root=None):
        v = validate_job_spec(spec)
        if not v["ok"]:
            raise WorkerContractError("invalid worker job contract: " + "; ".join(v["reasons"]))
        lock = self._lock()
        try:
            self._reload()
            if client_key and client_key in (self._d.get("client_keys") or {}):
                jid = self._d["client_keys"][client_key]
                job = self._d["jobs"].get(jid)
                if job:
                    return job
            self._d["seq"] = int(self._d.get("seq", 0)) + 1
            jid = "JOB-%04d" % self._d["seq"]
            now = _now()
            job = {"id": jid, "schema": JOBS_SCHEMA, "project_id": spec["project_id"],
                   "workflow_id": spec.get("workflow_id"), "task_id": spec.get("task_id"),
                   "actor": actor, "client_key": client_key, "spec": spec,
                   "spec_digest": spec_digest(spec), "revision": spec.get("revision"),
                   "workspace_root": workspace_root or spec.get("workspace_root"), "status": "queued",
                   "created_at": now, "updated_at": now, "attempts": 0, "lease": None,
                   "worker_id": None, "result": None, "result_digest": None, "evidence": [],
                   "approval_id": approval_id, "requires_approval": bool(requires_approval),
                   "dispatch_authorised": False,
                   "reservation_id": reservation_id, "estimate": estimate,
                   "failure_class": None, "uncertain": False, "cancelled": False,
                   "cancel_requested": False, "history": [{"at": now, "event": "queued", "by": actor}]}
            self._d["jobs"][jid] = job
            if client_key:
                self._d.setdefault("client_keys", {})[client_key] = jid
            self._save()
            self._audit("worker_job_queued", job=jid, project=spec["project_id"], task=spec.get("task_id"), by=actor)
            return job
        finally:
            self.store.unlock(lock)

    def get(self, job_id):
        d = self.store.read(self.DOC, {})
        if not isinstance(d, dict) or d.get("schema") != JOBS_SCHEMA:
            d = {"jobs": {}}
        job = (d.get("jobs") or {}).get(job_id)
        if not job:
            raise WorkerStateError("no such worker job: %s" % job_id)
        return job

    def list(self, status=None):
        d = self.store.read(self.DOC, {})
        if not isinstance(d, dict) or d.get("schema") != JOBS_SCHEMA:
            d = {"jobs": {}}
        rows = sorted((d.get("jobs") or {}).values(), key=lambda x: x.get("id", ""))
        if status:
            rows = [r for r in rows if r.get("status") == status]
        return rows

    def _transition_locked(self, job, to, actor, reason=None, **fields):
        cur = job.get("status")
        allowed = {
            "queued": {"leased", "cancelled", "blocked", "rejected", "failed"},
            "leased": {"running", "cancelled", "uncertain", "failed", "queued"},
            "running": {"completed", "failed", "cancelled", "uncertain"},
            "uncertain": {"queued", "failed", "cancelled", "blocked"},
            "blocked": {"queued", "cancelled", "failed"},
            "completed": set(), "failed": {"queued"}, "cancelled": set(), "rejected": set(),
        }
        if to not in allowed.get(cur, set()):
            raise WorkerStateError("cannot move worker job %s from %s to %s" % (job.get("id"), cur, to))
        job["status"] = to
        job["updated_at"] = _now()
        for k, v in fields.items():
            if k in ("id", "schema", "created_at", "history"):
                continue
            job[k] = v
        if to == "uncertain":
            job["uncertain"] = True
        if to == "cancelled":
            job["cancelled"] = True
        if to == "failed":
            job["failure_class"] = fields.get("failure_class") or job.get("failure_class") or "failed"
        job.setdefault("history", []).append({"at": _now(), "event": "transition", "from": cur, "to": to, "by": actor, "reason": reason})
        self._save()
        self._audit("worker_job_" + to, job=job.get("id"), by=actor)
        return job

    def transition(self, job_id, to, actor="bridge", reason=None, **fields):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            return self._transition_locked(job, to, actor, reason=reason, **fields)
        finally:
            self.store.unlock(lock)

    def update_fields(self, job_id, actor="bridge", **fields):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            for k, v in fields.items():
                if k in ("id", "schema", "created_at", "history", "status"):
                    continue
                job[k] = v
            job["updated_at"] = _now()
            job.setdefault("history", []).append({"at": _now(), "event": "updated", "by": actor, "fields": sorted(fields.keys())})
            self._save()
            return job
        finally:
            self.store.unlock(lock)

    def lease(self, job_id, worker_id, lease_seconds=60, actor="worker", approval_id=None, reservation_id=None):
        if not worker_id or not isinstance(worker_id, str):
            raise WorkerContractError("worker_id required")
        if lease_seconds <= 0:
            raise WorkerContractError("lease_seconds must be positive")
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            if job.get("status") != "queued":
                raise WorkerStateError("duplicate or invalid dispatch rejected: job %s is %s" % (job_id, job.get("status")))
            now = time.time()
            lease = {"id": "lease-" + uuid.uuid4().hex[:16], "worker_id": worker_id,
                     "acquired_at": now, "expires_at": now + float(lease_seconds), "heartbeats": 0}
            job["lease"] = lease
            job["worker_id"] = worker_id
            job["attempts"] = int(job.get("attempts", 0)) + 1
            if approval_id is not None:
                job["approval_id"] = approval_id
            if reservation_id is not None:
                job["reservation_id"] = reservation_id
            self._transition_locked(job, "leased", actor, reason="worker lease acquired")
            self._d.setdefault("workers", {})[worker_id] = {"worker_id": worker_id, "last_job": job_id,
                                                            "last_seen": _now(), "lease_id": lease["id"]}
            self._save()
            return job
        finally:
            self.store.unlock(lock)

    def heartbeat(self, job_id, lease_id, extend_seconds=60):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            lease = job.get("lease") or {}
            if job.get("status") not in ("leased", "running"):
                raise WorkerStateError("job %s is not leased/running (%s)" % (job_id, job.get("status")))
            if not lease_id or lease.get("id") != lease_id:
                raise WorkerStateError("lease mismatch for job %s" % job_id)
            if lease.get("expires_at", 0) < time.time():
                raise WorkerStateError("lease expired for job %s" % job_id)
            lease["expires_at"] = time.time() + float(extend_seconds)
            lease["heartbeats"] = int(lease.get("heartbeats", 0)) + 1
            job["updated_at"] = _now()
            self._save()
            return job
        finally:
            self.store.unlock(lock)

    def start(self, job_id, lease_id, actor="worker"):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            lease = job.get("lease") or {}
            if job.get("status") != "leased" or lease.get("id") != lease_id:
                raise WorkerStateError("job %s is not leased with this lease" % job_id)
            if lease.get("expires_at", 0) < time.time():
                raise WorkerStateError("lease expired for job %s" % job_id)
            return self._transition_locked(job, "running", actor, reason="worker started job")
        finally:
            self.store.unlock(lock)

    def update_lease_job(self, job_id, lease_id, actor, to, reason=None, **fields):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            lease = job.get("lease") or {}
            if lease.get("id") != lease_id:
                raise WorkerStateError("lease mismatch for job %s" % job_id)
            return self._transition_locked(job, to, actor, reason=reason, **fields)
        finally:
            self.store.unlock(lock)

    def recover_expired(self, now=None):
        now = time.time() if now is None else now
        lock = self._lock()
        try:
            self._reload()
            recovered = []
            for job in self._d["jobs"].values():
                if job.get("status") in ("leased", "running"):
                    lease = job.get("lease") or {}
                    if lease.get("expires_at", 0) < now:
                        job["lease_expired"] = True
                        self._transition_locked(job, "uncertain", "bridge",
                                                reason="worker lease expired; outcome uncertain",
                                                failure_class="lease-expired")
                        recovered.append(job["id"])
            return recovered
        finally:
            self.store.unlock(lock)

    def requeue(self, job_id, actor="bridge", reason="explicit recovery requeue", reservation_id=None):
        lock = self._lock()
        try:
            self._reload()
            job = self._d["jobs"].get(job_id)
            if not job:
                raise WorkerStateError("no such worker job: %s" % job_id)
            if job.get("status") != "uncertain":
                raise WorkerStateError("only uncertain jobs may be requeued (job is %s)" % job.get("status"))
            if job.get("reservation_id") and reservation_id is None:
                raise WorkerStateError("requeue requires a new reservation after conservative settlement")
            job["lease"] = None
            job["uncertain"] = False
            if reservation_id is not None:
                job["reservation_id"] = reservation_id
            return self._transition_locked(job, "queued", actor, reason=reason)
        finally:
            self.store.unlock(lock)

class AgentBridge:
    """Controlled delegation bridge between durable workflows/tasks and worker job contracts."""
    def __init__(self, workspace, state_root, budget=None, approvals=None, actor="bridge", task_actor="genesis", clock=None, result_store=None):
        import time as _time
        if clock is not None and not callable(clock):
            raise WorkerDisabled("bridge clock must be callable when explicitly supplied")
        self.clock = clock or _time.time
        self.ws = os.path.abspath(workspace)
        self.st = os.path.abspath(state_root)
        self.registry = WorkerRegistry(self.st)
        self.budget = budget
        self.approvals = approvals
        self.actor = actor
        self.task_actor = task_actor
        self.workspaces = WorkspaceRegistry(self.st)
        self.result_store = result_store

    def _authorised_project(self, project_id):
        from .projects import ProjectRegistry
        try:
            p = ProjectRegistry(self.st).get(project_id)
        except Exception:
            raise WorkerAuthorizationError("unregistered/unauthorised project: %s" % project_id)
        if p.get("pending_verification") or p.get("access_mode") != "local-synthetic":
            raise WorkerAuthorizationError("project %s is not authorised for worker execution" % project_id)
        return p

    def _check_workspace(self, project_id, workspace_root, revision):
        if not workspace_root:
            w = self.workspaces.allocate(project_id, revision=revision, actor=self.actor)
            return w.root
        if os.path.islink(os.path.abspath(workspace_root)):
            raise WorkerAuthorizationError("workspace_root must not be a symlink")
        real = os.path.realpath(os.path.abspath(workspace_root))
        rec = self.workspaces.record(project_id)
        if not rec:
            w = self.workspaces.allocate(project_id, revision=revision, actor=self.actor)
            rec = self.workspaces.record(project_id)
            own_root = w.root
        else:
            own_root = rec["root"]
        if not (real == own_root or real.startswith(own_root + os.sep)):
            # Reject cross-project access explicitly.
            try:
                self.workspaces.assert_project_path(project_id, real)
            except WorkspaceDenied as e:
                raise WorkerAuthorizationError(str(e))
            raise WorkerAuthorizationError("workspace_root is outside the authorised project workspace")
        if not os.path.exists(real):
            os.makedirs(real, exist_ok=True)
        return real

    def _check_controls(self, project_id, task_id, reservation_id):
        if self.budget is not None:
            st = self.budget.status()
            if st.get("emergency_stop"):
                raise WorkerAuthorizationError("emergency stop active — worker delegation refused")
            if reservation_id:
                bd = self.budget.store.read(self.budget.DOC, {}) or {}
                rr = (bd.get("reservations") or {}).get(reservation_id)
                if not rr or rr.get("status") != "reserved":
                    raise WorkerAuthorizationError("worker delegation refused: reservation is not active/reserved")
                if rr.get("project") != project_id or rr.get("task") != task_id:
                    raise WorkerAuthorizationError("worker delegation refused: reservation binding mismatch")

    def submit_job(self, project_id, workflow_id=None, task_id=None, workspace_root=None, revision=None,
                   commands=None, acceptance=None, evidence_expected=None, limits=None, repo=None,
                   client_key=None, actor=None, approval_id=None, reservation_id=None,
                   requires_approval=False, estimate=None, attach_task_evidence=True,
                   logical_workspace=False, workspace_id=None):
        actor = actor or self.actor
        self._authorised_project(project_id)
        if workflow_id:
            from .workflow import WorkflowStore
            try:
                WorkflowStore(self.st).get(workflow_id)
            except Exception as e:
                raise WorkerAuthorizationError("unknown workflow binding: %s" % e)
        if task_id:
            from .tasks import TaskBoard
            try:
                TaskBoard(self.st).get(task_id)
            except Exception as e:
                raise WorkerAuthorizationError("unknown task binding: %s" % e)
        workspace_root = self._check_workspace(project_id, workspace_root, revision)
        self._check_controls(project_id, task_id, reservation_id)
        spec = build_job_spec(project_id, workflow_id, task_id, workspace_root, revision,
                              commands=commands, acceptance=acceptance,
                              evidence_expected=evidence_expected, limits=limits, repo=repo,
                              workspace_id=workspace_id, logical_workspace=logical_workspace)
        v = validate_job_spec(spec)
        if not v["ok"]:
            raise WorkerContractError("invalid worker job contract: " + "; ".join(v["reasons"]))
        # No secrets/credential material may be embedded in job specs.
        if any(isinstance(c, str) and re.search(r"(sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|BEGIN [A-Z ]*PRIVATE KEY)", c)
               for c in spec.get("commands", [])):
            raise WorkerContractError("worker contract must not embed credential material")
        rid = reservation_id
        if self.budget is not None and not rid and task_id:
            rid = self.budget.reserve("worker", task_id, project_id, int(estimate if estimate is not None else 512))
        job = self.registry.create(spec, actor=actor, client_key=client_key, approval_id=approval_id,
                                   reservation_id=rid, requires_approval=requires_approval, estimate=estimate,
                                   workspace_root=workspace_root)
        job["attach_task_evidence"] = bool(attach_task_evidence)
        return job

    def request_dispatch_approval(self, job_id, agent="genesis", task=None, ttl_seconds=300, reason=None):
        from .approvals import Approvals
        aps = self.approvals if isinstance(self.approvals, Approvals) else Approvals(self.st)
        job = self.registry.get(job_id)
        resource = "%s@%s" % (job["project_id"], job.get("revision"))
        req = aps.request(agent, "dispatch_worker", task=task if task is not None else job.get("task_id"),
                          reason=reason or ("worker dispatch %s" % job_id), uses=1,
                          ttl_seconds=ttl_seconds, resource=resource, payload_digest=job["spec_digest"])
        self.registry.update_fields(job_id, actor=agent, approval_id=req["id"])
        return req

    def authorise_dispatch(self, job_id, agent, approval_id, task=None):
        from .approvals import Approvals
        aps = self.approvals if isinstance(self.approvals, Approvals) else Approvals(self.st)
        job = self.registry.get(job_id)
        resource = "%s@%s" % (job["project_id"], job.get("revision"))
        ok = aps.consume(approval_id, agent, "dispatch_worker",
                         task=task if task is not None else job.get("task_id"),
                         resource=resource, payload_digest=job["spec_digest"])
        if not ok:
            raise WorkerAuthorizationError("worker dispatch not authorised: approval missing, expired, consumed or binding mismatch")
        self.registry.update_fields(job_id, actor=agent, approval_id=approval_id, dispatch_authorised=True)
        return {"authorised": True, "job_id": job_id, "approval_id": approval_id,
                "spec_digest": job["spec_digest"], "resource": resource}

    def dispatch_job(self, job_id, adapter=None, actor="bridge", qualification_id=None):
        """Operational connected-worker dispatch. Fails closed unless an authoritative
        OPERATIONALLY_APPROVED qualification record validates the exact adapter, worker,
        environment, workflow, runtime configuration and job policy (ISO-019). Caller-supplied
        booleans/strings/self-declared proof objects are not accepted as substitutes."""
        import inspect
        from .worker_qualification import validate_operational_dispatch
        job = self.registry.get(job_id)
        if job.get("status") != "queued":
            raise WorkerStateError("duplicate or invalid dispatch rejected: job %s is %s" % (job_id, job.get("status")))
        if job.get("requires_approval") and not job.get("dispatch_authorised"):
            raise WorkerAuthorizationError("worker dispatch requires consumed owner approval bound to this job")
        if adapter is None:
            raise WorkerDisabled("connected worker dispatch disabled: no owner-authorised isolated adapter")
        qid = qualification_id or getattr(adapter, "qualification_id", None)
        # One trusted bridge clock value is used for both qualification validation and the
        # adapter's immediate preflight; a second clock cannot re-open an expired decision.
        decision_now = self.clock()
        qualification = validate_operational_dispatch(self.st, qid, adapter, job, now=decision_now)
        self._check_controls(job["project_id"], job.get("task_id"), job.get("reservation_id"))
        worker_id = getattr(adapter, "worker_id", None) or ("adapter-" + getattr(adapter, "kind", "unknown"))
        leased = self.lease_job(job_id, worker_id,
                                lease_seconds=float(getattr(adapter, "lease_seconds", 120)),
                                actor=actor)
        try:
            # Final freshness check immediately before external dispatch; lease acquisition can
            # cross an expiry or revocation boundary. One fresh timestamp is propagated to adapter.
            final_now = self.clock()
            qualification = validate_operational_dispatch(self.st, qid, adapter, job, now=final_now)
            decision_now = final_now
            params = inspect.signature(adapter.dispatch).parameters
            kwargs = {}
            if "qualification" in params:
                kwargs["qualification"] = qualification
            if "now" in params:
                kwargs["now"] = decision_now
            result = adapter.dispatch(job, job.get("spec"), **kwargs)
        except Exception:
            try:
                self.registry.transition(job_id, "failed", actor, reason="adapter dispatch failed",
                                         failure_class="dispatch-failed")
                self._settle_budget(job, conservative=True)
            except Exception:
                pass
            raise
        return {"job": leased, "adapter": getattr(adapter, "kind", "unknown"),
                "dispatch": result, "qualification_id": qualification.get("id"),
                "proof_mechanism": (qualification.get("proof") or {}).get("mechanism")}

    def lease_job(self, job_id, worker_id, lease_seconds=60, actor="worker", approval_id=None, reservation_id=None):
        job = self.registry.get(job_id)
        if job.get("status") != "queued":
            raise WorkerStateError("duplicate or invalid dispatch rejected: job %s is %s" % (job_id, job.get("status")))
        if job.get("requires_approval") and not job.get("dispatch_authorised"):
            raise WorkerAuthorizationError("worker dispatch requires consumed owner approval bound to this job")
        self._check_controls(job["project_id"], job.get("task_id"), reservation_id or job.get("reservation_id"))
        return self.registry.lease(job_id, worker_id, lease_seconds=lease_seconds, actor=actor,
                                   approval_id=approval_id, reservation_id=reservation_id)

    def heartbeat(self, job_id, lease_id, extend_seconds=60):
        return self.registry.heartbeat(job_id, lease_id, extend_seconds=extend_seconds)

    def start_job(self, job_id, lease_id, actor="worker"):
        return self.registry.start(job_id, lease_id, actor=actor)


    def _persist_worker_result(self, job, result, worker_id, validation_status="validated"):
        """Persist a completed worker response through the durable go_task_save component."""
        if not self.result_store:
            return None
        revision = str(job.get("revision") or "")
        if re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision):
            base_commit = revision
        else:
            base_commit = hashlib.sha256(revision.encode("utf-8")).hexdigest()
        now = time.time()
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        task_id = job.get("task_id") or job["id"]
        deliverable = {
            "job_id": job["id"],
            "status": result.get("status"),
            "exit_code": result.get("exit_code"),
            "tests": result.get("tests"),
            "evidence": [{"path": e.get("path"), "sha256": e.get("sha256")}
                         for e in (result.get("evidence") or []) if isinstance(e, dict)],
        }
        return _worker_results.go_task_save(
            self.result_store,
            worker_id=worker_id,
            task_id=task_id,
            parent_task_id=job.get("parent_task_id"),
            batch_id=job.get("batch_id") or job.get("workflow_id") or "agent-bridge",
            repository=(job.get("spec") or {}).get("repo") or job.get("project_id") or "unknown",
            base_commit=base_commit,
            input_digest=_digest(job.get("spec") or job),
            raw_response=result,
            structured_deliverable=deliverable,
            provider="agent-bridge",
            model="worker",
            started_at=stamp,
            completed_at=stamp,
            validation_status=validation_status,
            evidence_references=[{"kind": "worker_evidence", "path": e.get("path"), "sha256": e.get("sha256")}
                                 for e in (result.get("evidence") or []) if isinstance(e, dict)],
            resource_consumption={"attempts": job.get("attempts"), "exit_code": result.get("exit_code")},
            retry_state={"attempts": job.get("attempts"), "status": job.get("status")},
        )

    def _validate_result(self, job, result, worker_id):
        if not isinstance(result, dict) or result.get("schema") != RESULT_SCHEMA:
            raise WorkerContractError("invalid worker result schema")
        limit = ((job.get("spec") or {}).get("limits") or {}).get("max_output_bytes", 1_000_000)
        try:
            if len(json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")) > int(limit):
                raise WorkerContractError("worker result exceeds max_output_bytes")
        except WorkerContractError:
            raise
        except Exception:
            raise WorkerContractError("worker result is not JSON serialisable")
        if result.get("job_id") != job["id"]:
            raise WorkerContractError("worker result job binding mismatch")
        if result.get("worker_id") != worker_id:
            raise WorkerContractError("worker result worker binding mismatch")
        if result.get("revision") != job.get("revision"):
            raise WorkerContractError("worker result revision binding mismatch")
        exit_code = result.get("exit_code")
        if not isinstance(exit_code, int) or isinstance(exit_code, bool):
            raise WorkerContractError("worker result exit_code must be an integer")
        status = result.get("status", "ok")
        if status not in ("ok", "failed", "cancelled", "uncertain"):
            raise WorkerContractError("invalid worker result status")
        if status == "ok" and exit_code != 0:
            raise WorkerContractError("worker result claims success with non-zero exit code")
        tests = result.get("tests")
        if tests is not None:
            if not isinstance(tests, dict):
                raise WorkerContractError("worker tests summary malformed")
            if tests.get("total", 0) <= 0 or tests.get("skipped", 0) != 0 or tests.get("failed", 0) != 0 or tests.get("errors", 0) != 0 or not tests.get("ok"):
                raise WorkerContractError("worker acceptance tests did not pass cleanly")
        # Validate/rebuild evidence records bound to project/workflow/task/worker/revision/attempt.
        workspace_root = job["workspace_root"]
        try:
            ws = Workspace(workspace_root, project_id=job["project_id"], revision=job.get("revision"))
        except WorkspaceDenied as e:
            raise WorkerContractError("job workspace invalid: %s" % e)
        expected = {"project_id": job["project_id"], "workflow_id": job.get("workflow_id"),
                    "task_id": job.get("task_id"), "revision": job.get("revision"),
                    "agent": worker_id, "attempt": job.get("attempts")}
        records = []
        raw_evidence = result.get("evidence") or []
        if not isinstance(raw_evidence, list):
            raise WorkerContractError("worker evidence must be a list")
        for rec in raw_evidence:
            if not isinstance(rec, dict):
                raise WorkerContractError("worker evidence record must be an object")
            try:
                verified = _evidence.verify_record(rec, ws.root, expected=expected)
            except _evidence.EvidenceError as e:
                raise WorkerContractError("worker evidence invalid: %s" % e)
            verified = dict(verified)
            verified["kind"] = verified.get("kind") or "worker_evidence"
            records.append(verified)
        raw_artifacts = result.get("artifacts") or []
        if not isinstance(raw_artifacts, list):
            raise WorkerContractError("worker artifacts must be a list")
        for art in raw_artifacts:
            if not isinstance(art, dict) or not art.get("path"):
                raise WorkerContractError("worker artifact record malformed")
            try:
                made = _evidence.make_record(os.path.join(ws.root, art["path"]), ws.root,
                                             project_id=job["project_id"], workflow_id=job.get("workflow_id"),
                                             task_id=job.get("task_id"), agent=worker_id,
                                             repo=(job.get("spec") or {}).get("repo"),
                                             revision=job.get("revision"), workspace=ws.root,
                                             attempt=job.get("attempts"),
                                             acceptance=(job.get("spec") or {}).get("acceptance") or [],
                                             kind="worker_artifact")
            except _evidence.EvidenceError as e:
                raise WorkerContractError("worker artifact invalid: %s" % e)
            want = _evidence._norm_hash(art.get("sha256"))
            if not want or want != _evidence._norm_hash(made["sha256"]):
                raise WorkerContractError("worker artifact digest mismatch: %s" % art.get("path"))
            records.append(made)
        expected_evidence = (job.get("spec") or {}).get("evidence_expected") or []
        if expected_evidence and not records:
            raise WorkerContractError("worker result omitted expected evidence/artifacts")
        if status == "ok" and not records:
            raise WorkerContractError("successful worker result must include bound evidence or artifacts")
        return {"records": records, "tests": tests, "status": status, "exit_code": exit_code}

    def complete_job(self, job_id, lease_id, worker_id, result, actor=None):
        actor = actor or worker_id
        job = self.registry.get(job_id)
        if job.get("status") in ("completed",):
            if job.get("result_digest") and isinstance(result, dict):
                if _digest(result) == job.get("result_digest"):
                    out = dict(job); out["already_completed"] = True; return out
            raise WorkerStateError("duplicate finalisation rejected: job %s already completed" % job_id)
        if job.get("status") not in ("leased", "running"):
            raise WorkerStateError("job %s is not leased/running (%s)" % (job_id, job.get("status")))
        lease = job.get("lease") or {}
        if lease.get("id") != lease_id:
            raise WorkerStateError("lease mismatch for job %s" % job_id)
        if job.get("worker_id") != worker_id:
            raise WorkerStateError("worker id mismatch for job %s" % job_id)
        try:
            validated = self._validate_result(job, result, worker_id)
        except WorkerContractError as e:
            # Invalid/forged/stale worker evidence is never accepted; preserve conservative accounting.
            try:
                self.registry.transition(job_id, "uncertain", actor, reason=str(e), failure_class="invalid-worker-result")
            except Exception:
                pass
            if self.budget is not None and job.get("reservation_id"):
                try:
                    self.budget.reconcile(job["reservation_id"], None)
                except Exception:
                    pass
            raise
        if validated["status"] in ("failed", "cancelled", "uncertain"):
            to = "failed" if validated["status"] == "failed" else "uncertain"
            try:
                settlement = self._settle_budget(job, conservative=True)
            except Exception as e:
                # Never conceal a settlement failure. The job is not successful; mark uncertain so
                # explicit recovery is required and leave the reservation conservative.
                try:
                    self.registry.transition(job_id, "uncertain", actor,
                                             reason="conservative accounting settlement failed: %s" % e,
                                             failure_class="accounting-failed", result=result,
                                             result_digest=_digest(result), evidence=validated["records"],
                                             accounting_error=str(e))
                except Exception:
                    pass
                raise WorkerAccountingError("conservative accounting settlement failed for %s: %s" % (job_id, e))
            updated = self.registry.transition(job_id, to, actor, reason="worker reported %s" % validated["status"],
                                               result=result, result_digest=_digest(result), evidence=validated["records"],
                                               failure_class=validated["status"], settlement=settlement)
            durable = self._persist_worker_result(updated, result, worker_id,
                                                  "validated" if validated["status"] == "ok" else "failed")
            if durable is not None:
                updated["durable_result"] = durable
            return updated
        # Accounting MUST settle successfully before a job is marked completed. If settlement
        # fails, no successful final verification or task/workflow evidence attachment occurs.
        try:
            settlement = self._settle_budget(job, conservative=False, result=result)
        except Exception as e:
            try:
                self.registry.transition(job_id, "uncertain", actor,
                                         reason="accounting settlement failed before completion: %s" % e,
                                         failure_class="accounting-failed", result=result,
                                         result_digest=_digest(result), evidence=validated["records"],
                                         tests=validated["tests"], exit_code=validated["exit_code"],
                                         accounting_error=str(e))
            except Exception:
                pass
            raise WorkerAccountingError("accounting settlement failed for %s; job not completed: %s" % (job_id, e))
        updated = self.registry.transition(job_id, "completed", actor, reason="worker result accepted",
                                           result=result, result_digest=_digest(result), evidence=validated["records"],
                                           tests=validated["tests"], exit_code=validated["exit_code"],
                                           settlement=settlement)
        self._attach_task_evidence(updated)
        self._attach_workflow_evidence(updated)
        durable = self._persist_worker_result(updated, result, worker_id, "validated")
        if durable is not None:
            updated["durable_result"] = durable
        return updated

    def _settle_budget(self, job, conservative=False, result=None):
        if self.budget is None or not job.get("reservation_id"):
            return None
        tokens = None
        if not conservative and isinstance(result, dict):
            usage = result.get("usage") or {}
            t = usage.get("total_tokens") if isinstance(usage, dict) else None
            if isinstance(t, int) and not isinstance(t, bool) and t >= 0:
                tokens = t
        # Do not suppress reconciliation failures: callers decide conservative state handling.
        return self.budget.reconcile(job["reservation_id"], tokens)

    def _attach_task_evidence(self, job):
        if not job.get("attach_task_evidence", True) or not job.get("task_id") or not job.get("evidence"):
            return
        try:
            from .tasks import TaskBoard
            board = TaskBoard(self.st)
            t = board.get(job["task_id"])
            if t.get("status") in ("in_progress", "awaiting_evidence"):
                paths = []
                for rec in job["evidence"]:
                    # Evidence paths are relative to the job workspace; TaskBoard requires paths under state root.
                    ws = Workspace(job["workspace_root"])
                    paths.append(ws.resolve(rec["path"], must_exist=True))
                board.submit_evidence(job["task_id"], paths, actor=self.task_actor)
                self.registry.update_fields(job["id"], actor=self.task_actor,
                                            task_evidence_attached=True)
        except Exception:
            pass

    def _attach_workflow_evidence(self, job):
        if not job.get("workflow_id") or not job.get("evidence"):
            return
        try:
            from .workflow import WorkflowStore
            ws = WorkflowStore(self.st)
            rec = ws.get(job["workflow_id"])
            ev = list(rec.get("evidence") or [])
            ev.extend(job["evidence"])
            ws.checkpoint(job["workflow_id"], rec.get("phase") or "worker_result",
                          data={"evidence": ev[-100:]}, actor=job.get("worker_id") or "worker")
        except Exception:
            pass

    def fail_job(self, job_id, lease_id, worker_id, reason, failure_class="worker-failed", actor=None):
        actor = actor or worker_id
        job = self.registry.get(job_id)
        lease = job.get("lease") or {}
        if lease.get("id") != lease_id or job.get("worker_id") != worker_id:
            raise WorkerStateError("lease/worker mismatch for job %s" % job_id)
        if job.get("status") not in ("leased", "running"):
            raise WorkerStateError("job %s is not leased/running" % job_id)
        updated = self.registry.transition(job_id, "failed", actor, reason=reason, failure_class=failure_class)
        self._settle_budget(job, conservative=True)
        return updated

    def cancel_job(self, job_id, reason="cancelled", actor="bridge"):
        job = self.registry.get(job_id)
        status = job.get("status")
        if status == "completed":
            raise WorkerStateError("completed worker job cannot be cancelled")
        if status == "cancelled":
            return dict(job, already_terminal=True)
        if status in ("queued", "leased"):
            if self.budget is not None and job.get("reservation_id"):
                try:
                    self.budget.release_unused(job["reservation_id"], reason="worker job cancelled before dispatch")
                except Exception:
                    pass
            return self.registry.transition(job_id, "cancelled", actor, reason=reason, failure_class="cancelled",
                                            cancel_requested=True)
        if status == "running":
            # Dispatched/running work is never released as unused; settle conservatively.
            updated = self.registry.transition(job_id, "cancelled", actor, reason=reason,
                                               failure_class="cancelled-after-dispatch", cancel_requested=True)
            self._settle_budget(job, conservative=True)
            return updated
        if status in ("uncertain", "blocked"):
            return self.registry.transition(job_id, "cancelled", actor, reason=reason, failure_class="cancelled")
        raise WorkerStateError("cannot cancel worker job %s in status %s" % (job_id, status))

    def recover_orphans(self):
        """Release reserved worker budget reservations not linked to any durable job."""
        released = []
        jobs = self.registry.list()
        linked = {j.get("reservation_id") for j in jobs if j.get("reservation_id")}
        if self.budget is not None:
            bd = self.budget.store.read(self.budget.DOC, {}) or {}
            for rid, rr in (bd.get("reservations") or {}).items():
                if rr.get("status") == "reserved" and rr.get("agent") == "worker" and rid not in linked:
                    if self.budget.release_unused(rid, reason="orphan worker reservation").get("released"):
                        released.append(rid)
        return released

    def recover_expired_leases(self, now=None):
        recovered = self.registry.recover_expired(now=now)
        for jid in recovered:
            try:
                job = self.registry.get(jid)
                self._settle_budget(job, conservative=True)
            except Exception:
                pass
        return recovered

    def requeue_job(self, job_id, actor="bridge", reason="explicit recovery requeue", reservation_id=None):
        job = self.registry.get(job_id)
        if job.get("reservation_id") and reservation_id is None:
            raise WorkerStateError("requeue requires a new reservation after conservative settlement")
        return self.registry.requeue(job_id, actor=actor, reason=reason, reservation_id=reservation_id)

    def status(self, job_id):
        job = self.registry.get(job_id)
        return {"job": job, "terminal": job.get("status") in TERMINAL_JOB_STATUSES,
                "uncertain": bool(job.get("uncertain")),
                "recovery_required": bool(job.get("uncertain") or job.get("status") in ("uncertain", "blocked")),
                "isolation": capabilities()}

    def list(self, status=None):
        return self.registry.list(status)
