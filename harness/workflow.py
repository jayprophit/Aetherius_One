"""Round 9/22 durable operational workflow.

Budget/policy BEFORE execution, durable recovery, shared permanent IDs/state, explicit workflow
lifecycle, cancellation/emergency-stop enforcement, stale-revision rejection and fail-closed
accounting. Synthetic accounting is explicitly MOCK accounting and is not provider-reported live
usage. Workflow records live in state/workflows.json; the run checkpoint remains the durable
resume file used by existing interfaces (no competing execution-accounting authority)."""
import json
import os
import re
import time

from . import assess, budgets, dashboard, projects, validation
from .demo_project import make_demo_project, make_expenses_project, FIXES, FIXES_EXPENSES
from .project_engine import CompletionEngine, snapshot_digest
from .tasks import TaskBoard

DEMO_PROJECT = "PROJ-SYNTHETIC-DEMO"

class WorkflowError(Exception):
    pass

class WorkflowStateError(WorkflowError):
    pass

class WorkflowBlockedError(WorkflowError):
    pass

WF_SCHEMA = "workflows/v1"
WF_ORDER = ["defined", "planned", "reserved", "running", "reconciled", "verified", "completed"]
WF_EXCEPTIONAL = {"blocked", "failed", "cancelled", "uncertain"}
WF_TERMINAL = {"completed", "cancelled"}

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

class WorkflowStore:
    """Durable workflow registry with permanent IDs, explicit transitions and audit history."""
    DOC = "workflows"

    def __init__(self, state_root):
        from .store import JsonStore
        self.root = os.path.abspath(state_root)
        self.store = JsonStore(state_root)
        self._d = self.store.read(self.DOC, {"schema": WF_SCHEMA, "seq": 0, "workflows": {}, "client_keys": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != WF_SCHEMA:
            self._d = {"schema": WF_SCHEMA, "seq": 0, "workflows": {}, "client_keys": {}}

    def _lock(self):
        return self.store.lock(self.DOC, timeout=10.0)

    def _reload(self):
        d = self.store.read(self.DOC, {"schema": WF_SCHEMA, "seq": 0, "workflows": {}, "client_keys": {}})
        if not isinstance(d, dict) or d.get("schema") != WF_SCHEMA:
            d = {"schema": WF_SCHEMA, "seq": 0, "workflows": {}, "client_keys": {}}
        self._d = d

    def _save(self):
        self._d["updated_at"] = _now()
        self.store.write(self.DOC, self._d)

    def _audit(self, event, **kw):
        rec = {"at": _now(), "event": event}
        rec.update(kw)
        self.store.append_jsonl("audit", rec)

    def create(self, project_id, fixture=None, client_key=None, actor="workflow", plan=None,
               acceptance=None, task_id=None, revision=None, workspace=None, run_id=None):
        if not project_id or not isinstance(project_id, str):
            raise WorkflowError("project_id required for workflow")
        lock = self._lock()
        try:
            self._reload()
            if client_key and client_key in self._d.get("client_keys", {}):
                wf = self._d["workflows"].get(self._d["client_keys"][client_key])
                if wf:
                    return wf
            self._d["seq"] = int(self._d.get("seq", 0)) + 1
            wf_id = "WF-%04d" % self._d["seq"]
            now = _now()
            rec = {"id": wf_id, "schema": WF_SCHEMA, "project_id": project_id, "fixture": fixture,
                   "run_id": run_id or ("RUN-" + (fixture or wf_id)), "client_key": client_key,
                   "status": "defined", "phase": "defined", "steps": [], "actor": actor,
                   "created_at": now, "updated_at": now, "revision": revision, "workspace": workspace,
                   "task_id": task_id, "reservation_id": None, "approval_id": None,
                   "plan": plan or [], "acceptance": list(acceptance or []),
                   "trace_id": "trace-%s-%s" % (wf_id, os.urandom(4).hex()),
                   "evidence": [], "checkpoints": [], "history": [{"at": now, "event": "created", "by": actor, "status": "defined"}],
                   "blocked": None, "failure_class": None, "uncertain": False, "cancelled": False,
                   "attempts": 0, "retry_count": 0}
            self._d["workflows"][wf_id] = rec
            if client_key:
                self._d.setdefault("client_keys", {})[client_key] = wf_id
            self._save()
            self._audit("workflow_created", workflow=wf_id, project=project_id, by=actor)
            return rec
        finally:
            self.store.unlock(lock)

    def get(self, wf_id):
        self._reload()
        rec = self._d["workflows"].get(wf_id)
        if not rec:
            raise WorkflowError("no such workflow: %s" % wf_id)
        return rec

    def find(self, client_key):
        self._reload()
        wf_id = (self._d.get("client_keys") or {}).get(client_key)
        return self._d["workflows"].get(wf_id) if wf_id else None

    def list(self, status=None):
        self._reload()
        rows = sorted(self._d["workflows"].values(), key=lambda x: x.get("id", ""))
        if status:
            rows = [r for r in rows if r.get("status") == status]
        return rows

    def advance(self, wf_id, to, actor="workflow", reason=None, **fields):
        """Advance forward through the ordered lifecycle or enter an exceptional state."""
        lock = self._lock()
        try:
            self._reload()
            rec = self._d["workflows"].get(wf_id)
            if not rec:
                raise WorkflowError("no such workflow: %s" % wf_id)
            cur = rec.get("status", "defined")
            if cur in WF_TERMINAL and to != cur:
                raise WorkflowStateError("cannot move terminal workflow %s from %s to %s" % (wf_id, cur, to))
            if to in WF_EXCEPTIONAL:
                pass
            elif to in WF_ORDER and cur in WF_ORDER:
                if WF_ORDER.index(to) < WF_ORDER.index(cur):
                    raise WorkflowStateError("cannot move workflow %s backwards from %s to %s" % (wf_id, cur, to))
            elif to in WF_ORDER and cur == "uncertain":
                pass
            elif to in WF_ORDER and cur in ("blocked", "failed"):
                if to not in ("defined", "planned"):
                    raise WorkflowStateError("workflow %s in %s can only be replanned or cancelled" % (wf_id, cur))
            else:
                raise WorkflowStateError("unknown workflow state: %s" % to)
            rec["status"] = to
            rec["updated_at"] = _now()
            for k, v in (fields or {}).items():
                if k in ("id", "schema", "created_at", "history"):
                    continue
                rec[k] = v
            if to == "cancelled":
                rec["cancelled"] = True
            if to == "uncertain":
                rec["uncertain"] = True
            if to == "failed":
                rec["failure_class"] = fields.get("failure_class") or rec.get("failure_class") or "failed"
            if to == "blocked":
                rec["blocked"] = fields.get("blocked") or reason or "blocked"
            rec.setdefault("history", []).append({"at": _now(), "event": "transition", "from": cur, "to": to, "by": actor, "reason": reason})
            self._save()
            self._audit("workflow_transition", workflow=wf_id, from_state=cur, to=to, by=actor)
            return rec
        finally:
            self.store.unlock(lock)

    def transition(self, wf_id, to, actor="workflow", reason=None, **fields):
        return self.advance(wf_id, to, actor=actor, reason=reason, **fields)

    def checkpoint(self, wf_id, phase, data=None, actor="workflow"):
        lock = self._lock()
        try:
            self._reload()
            rec = self._d["workflows"].get(wf_id)
            if not rec:
                raise WorkflowError("no such workflow: %s" % wf_id)
            rec["phase"] = phase
            rec["updated_at"] = _now()
            rec.setdefault("checkpoints", []).append({"at": _now(), "phase": phase})
            rec["checkpoints"] = rec["checkpoints"][-50:]
            if isinstance(data, dict):
                for k in ("task_id", "reservation_id", "approval_id", "revision", "workspace", "evidence",
                          "plan", "acceptance", "source_digest", "failure_class", "blocked", "uncertain",
                          "change_proposal_path", "patch_path", "handover_path"):
                    if k in data and data[k] is not None:
                        rec[k] = data[k]
            self._save()
            return rec
        finally:
            self.store.unlock(lock)

    def cancel(self, wf_id, reason="cancelled", actor="workflow"):
        return self.advance(wf_id, "cancelled", actor=actor, reason=reason, failure_class="cancelled")

    def mark_uncertain(self, wf_id, reason, actor="workflow"):
        return self.advance(wf_id, "uncertain", actor=actor, reason=reason, failure_class="uncertain")

    def mark_failed(self, wf_id, reason, failure_class="failed", actor="workflow"):
        return self.advance(wf_id, "failed", actor=actor, reason=reason, failure_class=failure_class)

    def mark_blocked(self, wf_id, reason, actor="workflow"):
        return self.advance(wf_id, "blocked", actor=actor, reason=reason, blocked=reason)


PHASE_STATE = {"start": "defined", "source_validated": "planned", "run_registered": "planned",
               "assessed": "planned", "planned": "planned", "task_ready": "planned",
               "reserved": "reserved", "executed": "running", "reconciled": "reconciled",
               "validated": "verified", "state_updated": "verified", "outputs_ready": "verified",
               "complete": "completed"}

class WorkflowEngine:
    """Durable workflow facade for project completion (synthetic trusted fixtures only in Round 22)."""
    def __init__(self, workspace, state_root):
        self.ws = os.path.abspath(workspace)
        self.st = os.path.abspath(state_root)
        self.store = WorkflowStore(self.st)

    def plan(self, project_id, tasks=None, all_projects=None):
        from .planner import plan as plan_tasks
        reg = projects.ProjectRegistry(self.st)
        try:
            p = reg.get(project_id)
        except Exception:
            raise WorkflowError("unregistered/unauthorised project: %s" % project_id)
        allp = all_projects or {x["id"]: x for x in reg.list()}
        spec = tasks if tasks is not None else (p.get("tasks") or {})
        res = plan_tasks(spec, allp, project_id)
        if res.get("cycles"):
            raise WorkflowBlockedError("dependency cycle rejected: %s" % res["cycles"])
        if res.get("missing"):
            raise WorkflowBlockedError("missing dependency rejected: %s" % res["missing"])
        if res.get("blocked"):
            raise WorkflowBlockedError("blocked plan rejected: %s" % res["blocked"])
        return res

    def create(self, project_id, fixture=None, tasks=None, client_key=None, actor="workflow", run_id=None):
        reg = projects.ProjectRegistry(self.st)
        try:
            reg.get(project_id)
        except Exception:
            raise WorkflowError("unregistered/unauthorised project: %s" % project_id)
        plan = None
        if tasks is not None:
            plan = self.plan(project_id, tasks)
        rec = self.store.create(project_id, fixture=fixture, client_key=client_key, actor=actor,
                                plan=(plan or {}).get("ordered") if plan else None, run_id=run_id)
        if rec.get("status") == "defined":
            rec = self.store.advance(rec["id"], "planned", actor=actor, reason="workflow defined")
        return rec

    def execute(self, wf_id, repo_root=None, stop_after=None, cancel_event=None, actor="workflow"):
        rec = self.store.get(wf_id)
        if rec.get("status") in ("cancelled",):
            raise WorkflowStateError("workflow %s is cancelled" % wf_id)
        if rec.get("status") == "completed":
            return {"workflow_id": wf_id, "workflow_status": "completed", "idempotent_resume": True}
        return run(self.ws, self.st, fixture=rec.get("fixture") or "demo-inventory", repo_root=repo_root,
                   stop_after=stop_after, project_id=rec.get("project_id"), cancel_event=cancel_event,
                   workflow_id=wf_id, actor=actor)

    def resume(self, wf_id, repo_root=None, stop_after=None, cancel_event=None, actor="workflow"):
        return self.execute(wf_id, repo_root=repo_root, stop_after=stop_after, cancel_event=cancel_event, actor=actor)

    def cancel(self, wf_id, reason="cancelled", actor="workflow"):
        rec = self.store.get(wf_id)
        if rec.get("status") == "completed":
            raise WorkflowStateError("completed workflow cannot be cancelled")
        prior_status = rec.get("status")
        prior_phase = rec.get("phase")
        rec = self.store.cancel(wf_id, reason=reason, actor=actor)
        if rec.get("reservation_id") and prior_status in ("defined", "planned", "reserved") and prior_phase in (None, "defined", "source_validated", "run_registered", "assessed", "planned", "task_ready", "reserved"):
            try:
                budgets.BudgetService(self.st).release_unused(rec["reservation_id"], reason="workflow cancelled")
            except Exception:
                pass
        if rec.get("task_id"):
            try:
                board = TaskBoard(self.st)
                t = board.get(rec["task_id"])
                if t.get("status") in ("queued", "in_progress", "awaiting_evidence"):
                    board.fail(rec["task_id"], reason, actor=actor)
            except Exception:
                pass
        # Reflect cancellation in the durable run checkpoint if present.
        try:
            fixture = rec.get("fixture") or "demo-inventory"
            pid = rec.get("project_id")
            cp_path = os.path.join(self.st, "workflow-%s.json" % fixture) if pid == DEMO_PROJECT else os.path.join(self.st, "workflow-%s-%s.json" % (pid, fixture))
            if os.path.isfile(cp_path):
                cp = json.load(open(cp_path, encoding="utf-8"))
                cp["cancelled"] = True; cp["failure_class"] = "cancelled"
                tmp = cp_path + ".tmp"; json.dump(cp, open(tmp, "w"), indent=2, sort_keys=True); os.replace(tmp, cp_path)
        except Exception:
            pass
        return rec

    def status(self, wf_id):
        rec = self.store.get(wf_id)
        next_eligible = None
        plan = rec.get("plan") or []
        done = set(rec.get("steps") or [])
        for item in plan:
            key = item if isinstance(item, str) else (item.get("key") or item.get("task"))
            if key and key not in done:
                next_eligible = key
                break
        return {"workflow": rec, "next_eligible_task": next_eligible,
                "blocked": rec.get("blocked"), "uncertain": bool(rec.get("uncertain")),
                "recovery_required": bool(rec.get("uncertain") or rec.get("status") in ("blocked", "failed", "uncertain"))}

    def list(self, status=None):
        return self.store.list(status)


def _sync_workflow(store, wf_id, phase, cp, actor="workflow"):
    if store is None or not wf_id:
        return
    try:
        target = PHASE_STATE.get(phase)
        rec = store.get(wf_id)
        if target and rec.get("status") != target:
            # Do not move terminal workflows; allow resume to advance forward.
            if rec.get("status") not in WF_TERMINAL:
                try:
                    store.advance(wf_id, target, actor=actor, reason="phase " + phase)
                except WorkflowStateError:
                    pass
        data = {"task_id": cp.get("task_id"), "reservation_id": cp.get("reservation_id"),
                "source_digest": cp.get("source_digest"), "revision": cp.get("source_digest"),
                "workspace": cp.get("workspace")}
        refs = cp.get("evidence_refs")
        if refs is not None:
            # Preserve previously verified worker evidence when the PCE lifecycle adds its own
            # evidence manifest; never silently overwrite worker evidence on resume.
            existing = list(rec.get("evidence") or [])
            merged = existing[:]
            seen = {(e.get("path"), e.get("sha256")) for e in merged if isinstance(e, dict)}
            for e in refs:
                if isinstance(e, dict) and (e.get("path"), e.get("sha256")) not in seen:
                    merged.append(e); seen.add((e.get("path"), e.get("sha256")))
            data["evidence"] = merged[-100:]
        store.checkpoint(wf_id, phase, data=data, actor=actor)
    except Exception:
        pass


def _run_locked(ws, st, fixture="demo-inventory", repo_root=None, stop_after=None, project_id=None,
                cancel_event=None, workflow_id=None, actor="workflow"):
    os.makedirs(st, exist_ok=True)
    if project_id and project_id != DEMO_PROJECT:
        cp_path = os.path.join(st, "workflow-%s-%s.json" % (project_id, fixture))
    else:
        cp_path = os.path.join(st, "workflow-%s.json" % fixture)
    cp = json.load(open(cp_path)) if os.path.isfile(cp_path) else {"schema": "workflow/v2", "run_id": "RUN-" + fixture, "phase": "start", "steps": []}
    project_id = project_id or cp.get("project_id") or DEMO_PROJECT
    if project_id != DEMO_PROJECT:
        cp_path = os.path.join(st, "workflow-%s-%s.json" % (project_id, fixture))
    reg = projects.ProjectRegistry(st); reg.seed_defaults(); board = TaskBoard(st)
    try: reg.get(project_id)
    except Exception:
        if project_id == DEMO_PROJECT:
            reg.register({"id": DEMO_PROJECT, "name": "Synthetic demonstration", "description": "Pinned local test fixture; not Pi-Agent", "repo": None, "access_mode": "local-synthetic", "pending_verification": False})
        else:
            raise WorkflowError("unregistered/unauthorised project: %s" % project_id)
    if project_id != DEMO_PROJECT:
        proj = reg.get(project_id)
        if proj.get("pending_verification") or proj.get("access_mode") != "local-synthetic":
            raise WorkflowError("project %s is not authorised for synthetic execution (pending verification or unsupported access mode)" % project_id)
    wf_store = WorkflowStore(st)
    if not workflow_id:
        workflow_id = cp.get("workflow_id")
    if not workflow_id:
        ckey = "wf:%s:%s" % (project_id, fixture)
        rec = wf_store.find(ckey)
        if rec and rec.get("status") == "cancelled":
            rec = wf_store.create(project_id, fixture=fixture,
                                  client_key="%s:retry:%d" % (ckey, int(time.time() * 1000)),
                                  actor=actor, revision=cp.get("source_digest"))
        elif not rec:
            rec = wf_store.create(project_id, fixture=fixture, client_key=ckey,
                                  actor=actor, revision=cp.get("source_digest"))
        workflow_id = rec["id"]
    cp["workflow_id"] = workflow_id
    cp["project_id"] = project_id
    try:
        wf_rec = wf_store.get(workflow_id)
        if wf_rec.get("status") == "cancelled":
            raise RuntimeError("workflow cancelled: %s" % workflow_id)
    except WorkflowError:
        pass
    if cancel_event is not None and cancel_event.is_set():
        try:
            wf_store.cancel(workflow_id, reason="cancelled before step", actor=actor)
        except Exception:
            pass
        raise RuntimeError("workflow cancelled before step")
    def write_cp():
        tmp = cp_path + ".tmp"; json.dump(cp, open(tmp, "w"), indent=2, sort_keys=True); os.replace(tmp, cp_path)
    def save(phase, **data):
        cp.update(data); cp["phase"] = phase
        if not cp["steps"] or cp["steps"][-1] != phase: cp["steps"].append(phase)
        write_cp()
        _sync_workflow(wf_store, workflow_id, phase, cp, actor=actor)
        if stop_after == phase: raise InterruptedError("intentional checkpoint after " + phase)
    snap = os.path.join(st, "imports", fixture) if project_id == DEMO_PROJECT else os.path.join(st, "imports", project_id + "-" + fixture)
    if project_id == DEMO_PROJECT:
        work = os.path.join(st, "wf-run-" + fixture)
    else:
        from .workspace import WorkspaceRegistry
        wsreg = WorkspaceRegistry(st)
        wrec = wsreg.record(project_id)
        if wrec:
            wroot = wrec["root"]
        else:
            wobj = wsreg.allocate(project_id, revision=cp.get("source_digest"), actor=actor)
            wroot = wobj.root
        work = os.path.join(wroot, "work")
    if cp["phase"] == "start":
        os.makedirs(os.path.dirname(snap), exist_ok=True)
        (make_expenses_project if fixture == "expenses" else make_demo_project)(snap)
        save("source_validated", source_digest=snapshot_digest(snap)[0], project_id=project_id,
             workspace={"root": work, "source": snap, "revision": snapshot_digest(snap)[0]})
    # Stale repository/source revision rejection on resume.
    if cp.get("source_digest"):
        if not os.path.isdir(snap):
            cp["blocked"] = "stale source snapshot missing"; cp["failure_class"] = "stale-revision"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "stale source snapshot missing", actor=actor)
            except Exception: pass
            raise RuntimeError("stale source revision: source snapshot missing")
        cur_digest = snapshot_digest(snap)[0]
        if cur_digest != cp["source_digest"]:
            cp["blocked"] = "stale source revision"; cp["failure_class"] = "stale-revision"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "stale source revision", actor=actor)
            except Exception: pass
            raise RuntimeError("stale source revision: snapshot %s != checkpoint %s" % (cur_digest, cp["source_digest"]))
    def check_controls(phase):
        if cancel_event is not None and cancel_event.is_set():
            cp["cancelled"] = True; cp["failure_class"] = "cancelled"; save(phase + "_cancelled")
            try: wf_store.cancel(workflow_id, reason="cancel requested", actor=actor)
            except Exception: pass
            raise RuntimeError("workflow cancelled during %s" % phase)
    if cp["phase"] == "source_validated":
        check_controls(cp["phase"])
        save("run_registered")
    if cp["phase"] == "run_registered":
        check_controls(cp["phase"])
        rp = os.path.join(st, "assessments", "wf-" + fixture); rep = assess.write_report(snap, rp, name=fixture, authorized_root=ws)
        if not rep["source_unchanged"]: raise RuntimeError("source changed during assessment")
        save("assessed", assessment=rp + ".json")
    fixes = FIXES_EXPENSES if fixture == "expenses" else FIXES
    if cp["phase"] == "assessed":
        check_controls(cp["phase"])
        from .planner import plan
        spec = {k: {"depends_on": v.get("depends_on", []), "priority": i, "status": "pending"} for i, (k, v) in enumerate(fixes.items())}
        pl = plan(spec, {}, project_id)
        if pl.get("cycles") or pl.get("blocked"):
            cp["blocked"] = "plan blocked/cycle"; cp["failure_class"] = "blocked"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "plan blocked/cycle", actor=actor)
            except Exception: pass
            raise RuntimeError("blocked plan: %s" % (pl.get("blocked") or pl.get("cycles")))
        save("planned", plan=pl)
    digest = snapshot_digest(snap)[0]; ckey = "pce:%s:%s:%s" % (project_id, "expenses" if fixture == "expenses" else "demo-inventory", digest[:16])
    if cp["phase"] == "planned":
        check_controls(cp["phase"])
        t = board.create("Complete synthetic project: " + fixture, agent="engineer", acceptance=["pinned fixture", "tests pass", "evidence reviewed"], client_key=ckey, budget_tokens=400)
        save("task_ready", task_id=t["id"])
    budget = budgets.BudgetService(st, require_registry=True)
    if cp["phase"] == "task_ready":
        check_controls(cp["phase"])
        if budget.status()["emergency_stop"]:
            cp["blocked"] = "emergency stop before reservation"; cp["failure_class"] = "emergency-stop"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "emergency stop before reservation", actor=actor)
            except Exception: pass
            raise RuntimeError("emergency stop active — execution refused before reservation")
        rid = budget.reserve("engineer", cp["task_id"], project_id, 400)
        save("reserved", reservation_id=rid)
    if cp["phase"] == "reserved":
        check_controls(cp["phase"])
        if budget.status()["emergency_stop"]:
            cp["blocked"] = "emergency stop at reserved"; cp["failure_class"] = "emergency-stop"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "emergency stop at reserved", actor=actor)
            except Exception: pass
            raise RuntimeError("emergency stop active — execution refused; reservation retained conservatively")
        eng = CompletionEngine(snap, work, fixes=fixes, board=board, budget=budget,
                               reservation_id=cp.get("reservation_id"), project_id=project_id,
                               workflow_id=workflow_id, repo="synthetic/" + fixture)
        state = eng.run("expenses" if fixture == "expenses" else "demo-inventory", resume=os.path.isfile(eng.cp_path))
        if not state.get("verdict", {}).get("PASS"):
            cp["failure_class"] = "execution"; cp["blocked"] = state.get("completion_error") or state.get("blocker") or "execution incomplete"; write_cp()
            try: wf_store.mark_failed(workflow_id, cp["blocked"], failure_class="execution", actor=actor)
            except Exception: pass
            raise RuntimeError("execution incomplete: %s" % cp["blocked"])
        save("executed", engine_checkpoint=eng.cp_path, evidence_refs=state.get("evidence_manifest") or [],
             change_proposal_path=state.get("change_proposal_path"), patch_path=state.get("patch_path"),
             handover_path=state.get("handover_path"))
    if cp["phase"] == "executed":
        check_controls(cp["phase"])
        bd = budget.store.read(budget.DOC, {}) or {}
        rr = (bd.get("reservations") or {}).get(cp.get("reservation_id"))
        if not rr or rr.get("status") != "reserved" or rr.get("task") != cp.get("task_id") or rr.get("project") != project_id:
            try:
                board.set_source_revision(cp["task_id"], "accounting-failed:reservation-invalid", "reviewer")
            except Exception: pass
            try: wf_store.mark_uncertain(workflow_id, "reservation invalid before reconciliation", actor=actor)
            except Exception: pass
            cp["uncertain"] = True; cp["failure_class"] = "accounting-refused"; write_cp()
            raise RuntimeError("accounting refused: reservation not active/bound")
        # Mock demonstration accounting only; never presented as live/provider authoritative usage.
        try:
            rec = budget.reconcile(cp["reservation_id"], 180)
        except Exception as e:
            try:
                board.set_source_revision(cp["task_id"], "accounting-failed:" + str(e)[:40], "reviewer")
            except Exception: pass
            try: wf_store.mark_uncertain(workflow_id, "accounting failed: %s" % e, actor=actor)
            except Exception: pass
            cp["uncertain"] = True; cp["failure_class"] = "accounting-failed"; write_cp()
            raise
        save("reconciled", mock_reconciliation=rec)
    if cp["phase"] == "reconciled":
        check_controls(cp["phase"])
        if budget.status()["emergency_stop"]:
            cp["blocked"] = "emergency stop before validation"; cp["failure_class"] = "emergency-stop"; write_cp()
            try: wf_store.mark_blocked(workflow_id, "emergency stop before validation", actor=actor)
            except Exception: pass
            raise RuntimeError("emergency stop active — validation refused")
        eng = CompletionEngine(snap, work, fixes=fixes, board=board)
        gate = validation.validate_checkpoint(eng.cp_path, board=board, budget=budget, workflow=cp)
        if not gate["ready"]: raise RuntimeError("validation gate rejected: %s" % gate["reasons"])
        save("validated", validation=gate)
    if cp["phase"] == "validated":
        check_controls(cp["phase"])
        gate = cp["validation"]; reg.update(project_id, {"status": "synthetic-task-verified", "verification_level": "L2-deterministic-self-review", "tasks": {cp["task_id"]: {"status": "verified", "run_id": cp["run_id"]}}, "last_checkpoint": {"run_id": cp["run_id"], "task_id": cp["task_id"]}, "next_action": "independent review"}, actor="workflow")
        save("state_updated")
    if cp["phase"] == "state_updated":
        check_controls(cp["phase"])
        gate = validation.validate_checkpoint(cp["engine_checkpoint"], board=board, budget=budget, workflow=cp)
        if not gate["ready"]: raise RuntimeError("output gate rejected")
        save("outputs_ready", patch_path=gate["patch_path"], handover_path=gate["handover_path"])
    if cp["phase"] == "outputs_ready":
        check_controls(cp["phase"])
        mc = os.path.join(st, "mission.html"); dashboard.generate(repo_root or os.path.dirname(os.path.dirname(__file__)), st, mc)
        save("complete", mission_control=mc)
    # Every resume revalidates; stale verified state is never silently returned.
    gate = validation.validate_checkpoint(cp["engine_checkpoint"], board=board, budget=budget, workflow=cp)
    return {"schema": "workflow/v2", "project_id": project_id, "run_id": cp["run_id"],
            "workflow_id": workflow_id, "workflow_status": (wf_store.get(workflow_id).get("status") if wf_store else None),
            "task_id": cp["task_id"], "phase": cp["phase"], "steps": cp["steps"], "validation_gate": gate,
            "records": {"project": reg.get(project_id), "task": board.get(cp["task_id"]), "budget": budget.status()},
            "mission_control": cp.get("mission_control"), "idempotent_resume": cp["phase"] == "complete",
            "change_proposal_path": cp.get("change_proposal_path")}


def run(ws, st, fixture="demo-inventory", repo_root=None, stop_after=None, project_id=None,
        cancel_event=None, workflow_id=None, actor="workflow"):
    """Serialise durable workflow execution per project/fixture so duplicate concurrent attempts
    cannot double-reserve, double-execute or double-charge."""
    from .store import JsonStore
    os.makedirs(st, exist_ok=True)
    safe_pid = re.sub(r"[^A-Za-z0-9._-]", "_", str(project_id or "default"))[:64]
    safe_fix = re.sub(r"[^A-Za-z0-9._-]", "_", str(fixture))[:64]
    lock = JsonStore(st).lock("workflow-run-%s-%s" % (safe_pid, safe_fix), timeout=30.0)
    try:
        return _run_locked(ws, st, fixture=fixture, repo_root=repo_root, stop_after=stop_after,
                           project_id=project_id, cancel_event=cancel_event, workflow_id=workflow_id,
                           actor=actor)
    finally:
        JsonStore(st).unlock(lock)
