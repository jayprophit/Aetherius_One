"""Independent, versioned harness interface (Round 7 Deliverable D).
Operates WITHOUT the Pi conversation UI: structured JSON commands in, JSON out, via Python API or CLI.
Layers: engine (harness modules) · provider adapters (harness/llm.py, budgets gate) · execution adapters
(in-process synthetic only in this round) · presentation (dashboard.py / web / future native clients).
No native Android/iPad/web client exists yet; this interface is what they will call."""
import json, os, sys, time, shutil

VERSION = "harness-iface/1.0"
ENGINE = "pce-0.2"

class InterfaceError(Exception): pass

def capabilities():
    from . import workspace as _workspace
    can = {"python": sys.version.split()[0], "subprocess": False, "in_process_synthetic": True,
           "isolated_remote_worker": False, "live_providers": False, "android_client": False, "native_ipad_client": False,
           "logical_workspace_confinement": True, "os_sandbox": False, "durable_workflows": True,
           "connected_workers": False, "evidence_binding": True}
    try:
        import subprocess
        subprocess.run(["/usr/bin/true"], capture_output=True, timeout=2); can["subprocess"] = True
    except Exception: can["subprocess"] = False
    return {"interface": VERSION, "engine": ENGINE, "capabilities": can,
            "isolation": _workspace.capabilities(),
            "execution_policy": "deny-by-default; in-process allowed only for approved synthetic fixtures (%s)" % ", ".join(sorted(_approved())),
            "live_providers": "DISABLED until budget service enforced end-to-end in every runtime (TS gateway path disabled)"}

def _approved():
    from .project_engine import APPROVED_SYNTHETIC
    return APPROVED_SYNTHETIC

def _ctx(workspace, state_dir=None):
    ws = os.path.abspath(workspace)
    st = os.path.abspath(state_dir or os.path.join(ws, ".harness-state"))
    os.makedirs(st, exist_ok=True)
    return ws, st

def dispatch(cmd, workspace=".", state_dir=None):
    """cmd = {"op": "...", "args": {...}}. Returns {"ok": true, "interface": VERSION, "result": ...} or {"ok": false, "error": ...}."""
    try:
        op = (cmd or {}).get("op"); args = (cmd or {}).get("args") or {}
        if not op or not isinstance(args, dict): raise InterfaceError("command must be {op, args}")
        ws, st = _ctx(workspace, state_dir)
        fn = _OPS.get(op)
        if not fn: raise InterfaceError("unknown operation: %s (see 'interface.describe')" % op)
        res = fn(ws, st, args)
        return {"ok": True, "interface": VERSION, "op": op, "result": res, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    except Exception as e:
        return {"ok": False, "interface": VERSION, "op": (cmd or {}).get("op"), "error": type(e).__name__ + ": " + str(e)}

def _describe(ws, st, a):
    return {"interface": VERSION, "operations": sorted(_OPS), "usage": "python3 -c \"from harness.iface import main; main()\" '{\"op\":\"project.list\",\"args\":{}}'",
            "layers": {"engine": "harness/* modules", "providers": "harness/llm.py gated by harness/budgets.py", "execution": "in-process synthetic adapter only", "presentation": "Mission Control dashboard + this JSON interface"},
            "clients_present": ["Pi extension bridge (harness_bridge.ts)", "local CLI/JSON"], "clients_planned_not_built": ["Aetherius ONE iPad UI", "Android companion", "web client", "desktop/laptop clients", "isolated workers"]}

def _proj_reg(ws, st, a):
    from .projects import ProjectRegistry
    return ProjectRegistry(st)
def _op_proj_seed(ws, st, a): return {"projects": _proj_reg(ws, st, a).seed_defaults()}
def _op_proj_register(ws, st, a): return _proj_reg(ws, st, a).register(a.get("project") or {}, actor=a.get("actor", "client"))
def _op_proj_list(ws, st, a): return {"projects": _proj_reg(ws, st, a).list()}
def _op_proj_get(ws, st, a): return {"project": _proj_reg(ws, st, a).get(a.get("id"))}
def _op_proj_select(ws, st, a):
    p=_proj_reg(ws,st,a).get(a.get("id"))
    from .store import JsonStore
    JsonStore(st).write("selection",{"project_id":p["id"],"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())})
    return {"selected":p["id"],"project":p}
def _op_proj_selected(ws, st, a):
    from .store import JsonStore
    sel=JsonStore(st).read("selection",{}) or {}
    if not sel.get("project_id"): return {"selected":None}
    return {"selected":sel["project_id"],"project":_proj_reg(ws,st,a).get(sel["project_id"])}
def _op_task_create(ws, st, a):
    title=str(a.get("title") or "").strip()
    if not title: raise InterfaceError("task title required")
    from .tasks import TaskBoard
    t=TaskBoard(st).create(title,agent=a.get("agent") or "owner",acceptance=a.get("acceptance") or [],client_key=a.get("client_key"))
    return {"task":t}
def _op_task_start(ws, st, a):
    from .tasks import TaskBoard
    return {"task":TaskBoard(st).start(a.get("id"), agent=a.get("actor") or "genesis")}
def _op_proj_search(ws, st, a): return {"projects": _proj_reg(ws, st, a).search(a.get("query", ""))}
def _op_proj_update(ws, st, a): return _proj_reg(ws, st, a).update(a.get("id"), a.get("fields") or {}, expected_rev=a.get("expected_rev"), actor=a.get("actor", "client"))
def _op_proj_export(ws, st, a):
    path = os.path.join(st, "projects-export.json")
    return _proj_reg(ws, st, a).export_state(path)
def _op_proj_import(ws, st, a):
    path = a.get("path") or os.path.join(st, "projects-export.json")
    return _proj_reg(ws, st, a).import_state(path)

def _op_assess(ws, st, a):
    import re as _re
    from .assess import write_report
    raw = a.get("root") or ws
    root = os.path.abspath(os.path.join(ws, raw) if not os.path.isabs(raw) else raw)
    if os.path.islink(root): raise InterfaceError("assessment root is a symlink; canonical directory required")
    rp = os.path.realpath(root); wsr = os.path.realpath(ws)
    if not (rp == wsr or rp.startswith(wsr + os.sep)): raise InterfaceError("assessment root escapes the authorised workspace")
    name = a.get("name") or os.path.basename(rp)
    if not _re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$", str(name)) or ".." in str(name):
        raise InterfaceError("invalid assessment report name")
    adir = os.path.join(st, "assessments")
    if not os.path.realpath(adir).startswith(os.path.realpath(st) + os.sep): raise InterfaceError("report directory escapes state root")
    prefix = os.path.join(adir, str(name))
    if not os.path.realpath(prefix).startswith(os.path.realpath(adir) + os.sep): raise InterfaceError("report output escapes assessment directory")
    rep = write_report(rp, prefix, name=str(name), authorized_root=ws)
    if not rep["source_unchanged"]: raise InterfaceError("source changed during assessment")
    return {"json": prefix + ".json", "markdown": prefix + ".md", "digest": rep["digest"], "source_unchanged": rep["source_unchanged"],
            "backlog": rep["backlog"], "overview": rep["overview"]}

def _budget(st):
    from .budgets import BudgetService
    return BudgetService(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY"), require_registry=True, strict_owner=True)
def _op_budget_status(ws, st, a):
    return _budget(st).status()
def _owner_receipt_ok(st, a, binding, action=None):
    rec=a.get("owner_receipt")
    if not rec: return False
    from .identity import IdentityStore
    v=IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).verify(rec.get("signed_payload"), rec.get("signature"), action=action, binding_digest=binding)
    if v.get("role") != "owner": raise InterfaceError("owner role required for this action")
    return True
def _op_budget_limits(ws, st, a):
    from .identity import action_digest
    limits=a.get("limits") or {}; binding=action_digest("budget.set_limits", {"limits": limits})
    receipt_ok=_owner_receipt_ok(st, a, binding, "budget.set_limits")
    return {"limits": _budget(st).set_limits(limits, owner_key=a.get("owner_key"), receipt_ok=receipt_ok)}
def _op_budget_reserve(ws, st, a):
    return {"reservation": _budget(st).reserve(a.get("agent", ""), a.get("task", ""), a.get("project", ""), int(a.get("estimate", 512)), max_output=a.get("max_output"))}
def _op_budget_reconcile(ws, st, a):
    return _budget(st).reconcile(a.get("reservation"), a.get("actual_tokens"))
def _op_budget_stop(ws, st, a):
    return _budget(st).emergency_stop(a.get("reason", "owner requested"))
def _op_budget_clear(ws, st, a):
    from .identity import action_digest
    binding=action_digest("budget.clear_emergency_stop", {"reason": a.get("reason", "")})
    receipt_ok=_owner_receipt_ok(st, a, binding, "budget.clear_emergency_stop")
    return _budget(st).clear_emergency_stop(owner_key=a.get("owner_key"), receipt_ok=receipt_ok)

def _op_identity_enroll(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).enroll(a.get("role"), a.get("actor"), a.get("public_key"), owner_key=a.get("owner_key"))
def _op_identity_revoke(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).revoke(a.get("role"), a.get("actor"), owner_key=a.get("owner_key"))
def _op_identity_challenge(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).request_challenge(a.get("role"), a.get("actor"), a.get("action"), a.get("binding_digest"), int(a.get("ttl", 120)))
def _op_identity_verify(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).verify(a.get("signed_payload"), a.get("signature"), action=a.get("action"), binding_digest=a.get("binding_digest")).copy()
def _op_identity_recovery_issue(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).issue_recovery_codes(int(a.get("count", 8)), owner_key=a.get("owner_key"))
def _op_identity_recovery_status(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).recovery_status()
def _op_identity_recovery_redeem(ws, st, a):
    from .identity import IdentityStore
    return IdentityStore(st, owner_key=os.environ.get("AETHERIUS_OWNER_KEY")).redeem_recovery_code(a.get("actor"), a.get("new_public_key"), a.get("recovery_code"))

def _board(ws, st): 
    from .tasks import TaskBoard
    return TaskBoard(st)
def _workflow_for(st, tid):
    import glob
    for wp in glob.glob(os.path.join(st,"workflow-*.json")):
        try:
            q=json.load(open(wp))
            if q.get("task_id")==tid:return q
        except Exception:pass
    return None

def _validated_task(st, t):
    import glob
    from .tasks import TaskBoard
    if t.get("status") != "verified": return t
    from .validation import validate_checkpoint
    b=TaskBoard(st); found=False
    for cp in glob.glob(os.path.join(st,"*-run-*","checkpoint.json"))+glob.glob(os.path.join(st,"iface-run-*","checkpoint.json")):
        try:
            raw=json.load(open(cp))
            if raw.get("task_id") != t.get("id"): continue
            found=True
            from .budgets import BudgetService
            g=validate_checkpoint(cp,board=b,budget=BudgetService(st),workflow=_workflow_for(st,t.get("id")))
            t=dict(t); t["validation_gate"]=g
            if not g["ready"]: t["effective_status"]="stale-unverified"; t["verification_stale"]=True
            else: t["effective_status"]="verified"
            break
        except Exception: continue
    if not found:
        t=dict(t);t["effective_status"]="stale-unverified";t["verification_stale"]=True;t["validation_error"]="no authoritative checkpoint"
    return t
def _op_task_list(ws, st, a):
    from .tasks import TaskBoard
    rows=[_validated_task(st,t) for t in _board(ws,st).list(a.get("status"))]
    # authoritative filter: status='verified' never returns stale verification
    if a.get("status") == "verified":
        rows=[t for t in rows if t.get("effective_status") == "verified"]
    return {"tasks":rows}
def _op_task_get(ws, st, a):
    from .tasks import TaskBoard
    return {"task":_validated_task(st,_board(ws,st).get(a.get("id")))}
def _op_plan_tasks(ws, st, a):
    from .planner import plan as plan_tasks
    reg = _proj_reg(ws, st, a)
    p = reg.get(a.get("project"))
    allp = {x["id"]: x for x in reg.list()}
    tasks = p.get("tasks") or {}
    if a.get("tasks"): tasks = a["tasks"]
    res = plan_tasks(tasks, allp, p["id"])
    res["project"] = p["id"]
    return res
def _op_task_pause(ws, st, a):
    b = _board(ws, st); return {"task": b.save_checkpoint(a.get("id"), {"paused_by": "interface client", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, actor=a.get("actor", "reviewer"))}
def _op_task_resume(ws, st, a):
    b = _board(ws, st); return {"task": b.resume(a.get("id"), actor=a.get("actor", "reviewer"))}
def _op_task_cancel(ws, st, a):
    b = _board(ws, st); return {"task": b.fail(a.get("id"), a.get("reason", "cancelled by client"), a.get("actor", "reviewer"))}
def _op_task_evidence(ws, st, a):
    t=_validated_task(st,_board(ws,st).get(a.get("id")))
    return {"id":t["id"],"status":t.get("effective_status",t["status"]),"validation_gate":t.get("validation_gate"),"verification":{k:t.get(k) for k in ("verified","verified_at","source_revision","evidence","verification_error","verification_stale") if k in t}}
def _op_run_synth(ws, st, a):
    from .project_engine import CompletionEngine
    from .tasks import TaskBoard
    from .demo_project import make_demo_project, make_expenses_project, FIXES, FIXES_EXPENSES
    name = a.get("project")
    if name not in _approved(): raise InterfaceError("execution denied: project is not an approved synthetic fixture")
    src = os.path.join(st, "iface-synth-src"); lock = os.path.join(st, "iface-run.lock")
    os.makedirs(src, exist_ok=True)
    shared = TaskBoard(st)
    if name == "expenses": make_expenses_project(os.path.join(src, "expenses")); eng = CompletionEngine(os.path.join(src, "expenses"), os.path.join(st, "iface-run-" + name), fixes=FIXES_EXPENSES, board=shared)
    else: make_demo_project(os.path.join(src, name)); eng = CompletionEngine(os.path.join(src, name), os.path.join(st, "iface-run-" + name), fixes=FIXES, board=shared)
    state = eng.run(a.get("name", "demo-inventory") if name != "expenses" else "expenses", resume=bool(a.get("resume")))
    return {"verdict": state.get("verdict"), "task_id": state.get("task_id"), "patch_digest": state.get("patch_digest"), "client_key": state.get("client_key"), "idempotent_resume": state.get("idempotent_resume")}
def _op_patch(ws, st, a):
    import glob
    from .validation import validate_checkpoint
    from .tasks import TaskBoard
    board = TaskBoard(st)
    tid = a.get("id")
    for cp in sorted(glob.glob(os.path.join(st, "*-run-*", "checkpoint.json"))):
        try: state = json.load(open(cp, encoding="utf-8"))
        except Exception: continue
        if tid and state.get("task_id") != tid: continue
        from .budgets import BudgetService
        gate = validate_checkpoint(cp, board=board, budget=BudgetService(st), workflow=_workflow_for(st,state.get("task_id")))
        if not gate["ready"]:
            raise InterfaceError("validation gate rejected patch: " + "; ".join(gate["reasons"]))
        pp = gate["patch_path"]
        return {"patch_path": pp, "patch": open(pp, encoding="utf-8", errors="replace").read(), "digest": gate["patch_digest"], "task_id": gate["task_id"], "gate": gate}
    raise InterfaceError("no verified patch available for task; run an approved synthetic task first")

def _op_handover(ws, st, a):
    import glob
    from .validation import validate_checkpoint
    from .tasks import TaskBoard
    board = TaskBoard(st)
    for cp in sorted(glob.glob(os.path.join(st, "*-run-*", "checkpoint.json"))):
        try: state = json.load(open(cp, encoding="utf-8"))
        except Exception: continue
        if a.get("id") and state.get("task_id") != a.get("id"): continue
        from .budgets import BudgetService
        gate = validate_checkpoint(cp, board=board, budget=BudgetService(st), workflow=_workflow_for(st,state.get("task_id")))
        if not gate["ready"]:
            raise InterfaceError("validation gate rejected handover: " + "; ".join(gate["reasons"]))
        h = state.get("handover_path")
        if not h or not os.path.isfile(h): raise InterfaceError("handover artefact missing")
        return {"handover_path": h, "markdown": open(h, encoding="utf-8", errors="replace").read(), "gate": gate}
    raise InterfaceError("no handover generated yet; run an approved synthetic task first")

def _op_workflow(ws, st, a):
    from .workflow import run as wf_run
    out = wf_run(ws, st, fixture=a.get("fixture", "demo-inventory"), repo_root=a.get("repo_root"),
                 project_id=a.get("project_id"), workflow_id=a.get("workflow_id"))
    return out

def _op_receipt(ws, st, a):
    """Runtime consistency receipt: installed vs committed vs loaded extension states."""
    import hashlib
    def sha(p):
        try: return hashlib.sha256(open(p, "rb").read()).hexdigest()
        except Exception: return None
    out = capabilities()
    repo_ext = os.path.join(a.get("repo_root") or ws, "extensions"); inst_ext = os.path.join(a.get("installed_dir") or os.path.join(ws, ".pi", "extensions"))
    files = {}
    for f in ("repo_sync.ts", "repo_batch.ts", "subagents.ts"):
        c = sha(os.path.join(repo_ext, f)); i = sha(os.path.join(inst_ext, f))
        files[f] = {"committed_digest": c, "installed_digest": i,
                    "reload_required": (c != i) if (c and i) else None}
    out["extensions"] = files
    out["installation_note"] = "loaded instance cannot be introspected from Python; if installed_digest differs from committed_digest a reload is REQUIRED before claiming the new policy is active"
    out["harness_interface"] = VERSION
    out["budget_gate"] = {"python_path": "authoritative (harness/budgets.py)", "typescript_gateway": "refuses live transport without an authoritative reservation; no live calls enabled"}
    out["owner_key_configured"] = bool(os.environ.get("AETHERIUS_OWNER_KEY"))
    return out

def _op_workflow_create(ws, st, a):
    from .workflow import WorkflowEngine
    from .projects import ProjectRegistry
    reg = ProjectRegistry(st); reg.seed_defaults()
    pid = a.get("project_id") or a.get("project")
    if not pid: raise InterfaceError("project_id required")
    if pid == "PROJ-SYNTHETIC-DEMO":
        try: reg.get(pid)
        except Exception: reg.register({"id": pid, "name": "Synthetic demonstration", "description": "Pinned local test fixture; not Pi-Agent", "repo": None, "access_mode": "local-synthetic", "pending_verification": False})
    eng = WorkflowEngine(ws, st)
    return {"workflow": eng.create(pid, fixture=a.get("fixture") or "demo-inventory", tasks=a.get("tasks"),
                                   client_key=a.get("client_key"), actor=a.get("actor") or "client")}
def _op_workflow_status(ws, st, a):
    from .workflow import WorkflowEngine
    return WorkflowEngine(ws, st).status(a.get("id"))
def _op_workflow_list(ws, st, a):
    from .workflow import WorkflowEngine
    return {"workflows": WorkflowEngine(ws, st).list(a.get("status"))}
def _op_workflow_cancel(ws, st, a):
    from .workflow import WorkflowEngine
    return {"workflow": WorkflowEngine(ws, st).cancel(a.get("id"), a.get("reason") or "cancelled", actor=a.get("actor") or "client")}
def _op_workflow_execute(ws, st, a):
    from .workflow import WorkflowEngine
    return WorkflowEngine(ws, st).execute(a.get("id"), repo_root=a.get("repo_root"), stop_after=a.get("stop_after"), actor=a.get("actor") or "client")
def _op_workflow_plan(ws, st, a):
    from .workflow import WorkflowEngine
    from .projects import ProjectRegistry
    reg = ProjectRegistry(st)
    try: reg.get(a.get("project_id") or a.get("project"))
    except Exception: raise InterfaceError("project must be registered before planning")
    return WorkflowEngine(ws, st).plan(a.get("project_id") or a.get("project"), a.get("tasks"))
def _op_workspace_allocate(ws, st, a):
    from .workspace import WorkspaceRegistry, capabilities as wcaps
    pid = a.get("project_id") or a.get("project")
    reg = WorkspaceRegistry(st)
    w = reg.allocate(pid, revision=a.get("revision"), actor=a.get("actor") or "client")
    return {"project_id": pid, "root": w.root, "revision": w.revision, "isolation": wcaps()}
def _op_workspace_status(ws, st, a):
    from .workspace import WorkspaceRegistry, capabilities as wcaps
    reg = WorkspaceRegistry(st)
    return {"isolation": wcaps(), "workspaces": reg._d.get("workspaces", {})}
def _op_workspace_verify(ws, st, a):
    from .workspace import WorkspaceRegistry
    reg = WorkspaceRegistry(st)
    pid = a.get("project_id") or a.get("project")
    path = a.get("path")
    if path is None:
        rec = reg.record(pid); return {"ok": bool(rec), "workspace": rec}
    return {"ok": True, "path": reg.assert_project_path(pid, path)}
def _op_evidence_verify(ws, st, a):
    from .evidence import verify_completion
    from .tasks import TaskBoard
    from .approvals import Approvals
    cp_path = a.get("checkpoint")
    if not cp_path: raise InterfaceError("checkpoint path required")
    import json as _json
    stt = _json.load(open(cp_path, encoding="utf-8"))
    board = TaskBoard(st)
    return verify_completion(stt, base_root=board.store.root, board=board, approvals=Approvals(st),
                             approval_id=a.get("approval_id"), publication=bool(a.get("publication")))
def _op_change_verify(ws, st, a):
    from .changes import verify_change_proposal
    import json as _json
    path = a.get("path")
    if not path: raise InterfaceError("proposal path required")
    prop = _json.load(open(path, encoding="utf-8"))
    return verify_change_proposal(prop, source_dir=a.get("source_dir"), expected_baseline=a.get("expected_baseline"),
                                  expected_digest=a.get("expected_digest"))
def _op_change_request_approval(ws, st, a):
    from .changes import request_publication_approval
    from .approvals import Approvals
    import json as _json
    path = a.get("path")
    if not path: raise InterfaceError("proposal path required")
    prop = _json.load(open(path, encoding="utf-8"))
    return request_publication_approval(Approvals(st), prop, a.get("agent") or "genesis", task=a.get("task"),
                                        ttl_seconds=float(a.get("ttl_seconds", 300)))
def _op_change_authorise(ws, st, a):
    from .changes import authorise_publication
    from .approvals import Approvals
    import json as _json
    path = a.get("path")
    if not path: raise InterfaceError("proposal path required")
    prop = _json.load(open(path, encoding="utf-8"))
    return authorise_publication(Approvals(st), prop, a.get("agent") or "genesis", a.get("approval_id"), task=a.get("task"))
def _op_change_publish(ws, st, a):
    from .changes import publish_change_proposal
    raise InterfaceError("direct publication is prohibited; use repo_batch dry-run and explicit owner approval")
def _op_completion_verify(ws, st, a):
    return _op_evidence_verify(ws, st, a)
def _op_worker_contract(ws, st, a):
    from .workers import capabilities as wcaps, build_job_spec, validate_job_spec
    if not a.get("build"):
        return {"capabilities": wcaps()}
    spec = build_job_spec(a.get("project_id"), a.get("workflow_id"), a.get("task_id"),
                          a.get("workspace_root"), a.get("revision"), commands=a.get("commands"),
                          acceptance=a.get("acceptance"), evidence_expected=a.get("evidence_expected"),
                          limits=a.get("limits"), repo=a.get("repo"))
    return {"spec": spec, "validation": validate_job_spec(spec), "capabilities": wcaps()}
def _op_worker_dispatch(ws, st, a):
    from .workers import dispatch_worker
    dispatch_worker(a.get("spec") or {})
    return {"dispatched": True}
def _bridge(ws, st, a):
    from .workers import AgentBridge
    from .approvals import Approvals
    budget = None
    if a.get("use_budget") or a.get("reservation_id") or a.get("estimate"):
        from .budgets import BudgetService
        budget = BudgetService(st)
    return AgentBridge(ws, st, budget=budget, approvals=Approvals(st))
def _op_worker_submit(ws, st, a):
    b = _bridge(ws, st, a)
    job = b.submit_job(a.get("project_id") or a.get("project"), workflow_id=a.get("workflow_id"),
                       task_id=a.get("task_id"), workspace_root=a.get("workspace_root"),
                       revision=a.get("revision"), commands=a.get("commands"),
                       acceptance=a.get("acceptance"), evidence_expected=a.get("evidence_expected"),
                       limits=a.get("limits"), repo=a.get("repo"), client_key=a.get("client_key"),
                       actor=a.get("actor"), approval_id=a.get("approval_id"),
                       reservation_id=a.get("reservation_id"), requires_approval=bool(a.get("requires_approval")),
                       estimate=a.get("estimate"), attach_task_evidence=bool(a.get("attach_task_evidence", True)))
    return {"job": job}
def _op_worker_lease(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.lease_job(a.get("job_id") or a.get("id"), a.get("worker_id"), lease_seconds=float(a.get("lease_seconds", 60)),
                               actor=a.get("actor") or a.get("worker_id") or "worker", approval_id=a.get("approval_id"),
                               reservation_id=a.get("reservation_id"))}
def _op_worker_start(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.start_job(a.get("job_id") or a.get("id"), a.get("lease_id"), actor=a.get("worker_id") or "worker")}
def _op_worker_heartbeat(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.heartbeat(a.get("job_id") or a.get("id"), a.get("lease_id"), extend_seconds=float(a.get("extend_seconds", 60)))}
def _op_worker_complete(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.complete_job(a.get("job_id") or a.get("id"), a.get("lease_id"), a.get("worker_id"), a.get("result") or {})}
def _op_worker_fail(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.fail_job(a.get("job_id") or a.get("id"), a.get("lease_id"), a.get("worker_id"),
                              a.get("reason") or "worker failed", failure_class=a.get("failure_class") or "worker-failed")}
def _op_worker_cancel(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.cancel_job(a.get("job_id") or a.get("id"), a.get("reason") or "cancelled", actor=a.get("actor") or "client")}
def _op_worker_recover(ws, st, a):
    b = _bridge(ws, st, a)
    return {"recovered": b.recover_expired_leases(now=a.get("now"))}
def _op_worker_requeue(ws, st, a):
    b = _bridge(ws, st, a)
    return {"job": b.requeue_job(a.get("job_id") or a.get("id"), reason=a.get("reason") or "explicit recovery requeue",
                                 reservation_id=a.get("reservation_id"))}
def _op_worker_status(ws, st, a):
    b = _bridge(ws, st, a)
    return b.status(a.get("job_id") or a.get("id"))
def _op_worker_list(ws, st, a):
    b = _bridge(ws, st, a)
    return {"jobs": b.list(a.get("status"))}
def _op_worker_approval_request(ws, st, a):
    b = _bridge(ws, st, a)
    return {"approval": b.request_dispatch_approval(a.get("job_id") or a.get("id"), agent=a.get("agent") or "genesis",
                                                    task=a.get("task"), ttl_seconds=float(a.get("ttl_seconds", 300)),
                                                    reason=a.get("reason"))}
def _op_worker_approval_authorise(ws, st, a):
    b = _bridge(ws, st, a)
    return b.authorise_dispatch(a.get("job_id") or a.get("id"), a.get("agent") or "genesis", a.get("approval_id"), task=a.get("task"))
def _op_worker_adapters(ws, st, a):
    from .worker_adapters import adapter_capabilities
    from . import workers
    return {"adapters": adapter_capabilities(), "worker_capabilities": workers.capabilities()}
def _op_qualification_states(ws, st, a):
    from . import worker_qualification as wq
    return {"states": sorted(wq.STATES), "transitions": {k: sorted(v) for k, v in wq.TRANSITIONS.items()},
            "fixed_probe_version": wq.FIXED_PROBE_VERSION, "fixed_policy_version": wq.FIXED_POLICY_VERSION,
            "note": "Qualification is separate from general worker dispatch and cannot enable connected workers automatically."}
def _op_qualification_list(ws, st, a):
    from .worker_qualification import QualificationStore
    return {"qualifications": QualificationStore(st).list()}
def _op_qualification_status(ws, st, a):
    from .worker_qualification import QualificationController
    qid = a.get("id") or a.get("qualification_id")
    ctl = QualificationController(st)
    rec = ctl.store.get(qid)
    return {"qualification": rec, "operational_status": ctl.operational_status(qid)}
def _op_bridge_status(ws, st, a):
    from .workers import capabilities as wcaps
    b = _bridge(ws, st, a)
    jobs = b.list()
    return {"capabilities": wcaps(), "jobs_total": len(jobs),
            "pending_jobs": [j["id"] for j in jobs if j.get("status") in ("queued", "leased", "running")],
            "uncertain_jobs": [j["id"] for j in jobs if j.get("uncertain") or j.get("status") == "uncertain"],
            "recovery_required": [j["id"] for j in jobs if j.get("uncertain") or j.get("status") in ("uncertain", "blocked")]}

_OPS = {"interface.describe": _describe, "runtime.capabilities": lambda ws, st, a: capabilities(),
        "project.seed_defaults": _op_proj_seed, "project.register": _op_proj_register, "project.list": _op_proj_list, "project.get": _op_proj_get,
        "project.search": _op_proj_search, "project.update": _op_proj_update, "project.export": _op_proj_export, "project.import": _op_proj_import,
        "project.select": _op_proj_select, "project.selected": _op_proj_selected, "task.create": _op_task_create, "task.start": _op_task_start,
        "project.assess": _op_assess, "plan.tasks": _op_plan_tasks,
        "budget.status": _op_budget_status, "budget.set_limits": _op_budget_limits, "budget.reserve": _op_budget_reserve,
        "budget.reconcile": _op_budget_reconcile, "budget.emergency_stop": _op_budget_stop, "budget.clear_stop": _op_budget_clear,
        "task.list": _op_task_list, "task.get": _op_task_get, "task.pause": _op_task_pause, "task.resume": _op_task_resume,
        "task.cancel": _op_task_cancel, "task.evidence": _op_task_evidence, "run.synthetic": _op_run_synth, "patch.generate": _op_patch, "handover.generate": _op_handover,
        "workflow.run": _op_workflow, "workflow.create": _op_workflow_create, "workflow.status": _op_workflow_status,
        "workflow.list": _op_workflow_list, "workflow.cancel": _op_workflow_cancel, "workflow.execute": _op_workflow_execute,
        "workflow.plan": _op_workflow_plan,
        "workspace.allocate": _op_workspace_allocate, "workspace.status": _op_workspace_status, "workspace.verify": _op_workspace_verify,
        "evidence.verify": _op_evidence_verify, "completion.verify": _op_completion_verify,
        "change.verify": _op_change_verify, "change.request_approval": _op_change_request_approval,
        "change.authorise_publication": _op_change_authorise, "change.publish": _op_change_publish,
        "worker.contract": _op_worker_contract, "worker.dispatch": _op_worker_dispatch,
        "worker.submit": _op_worker_submit, "worker.lease": _op_worker_lease, "worker.start": _op_worker_start,
        "worker.heartbeat": _op_worker_heartbeat, "worker.complete": _op_worker_complete, "worker.fail": _op_worker_fail,
        "worker.cancel": _op_worker_cancel, "worker.recover": _op_worker_recover, "worker.requeue": _op_worker_requeue,
        "worker.status": _op_worker_status, "worker.list": _op_worker_list,
        "worker.approval.request": _op_worker_approval_request, "worker.approval.authorise": _op_worker_approval_authorise,
        "worker.adapters": _op_worker_adapters,
        "qualification.states": _op_qualification_states, "qualification.list": _op_qualification_list,
        "qualification.status": _op_qualification_status,
        "bridge.status": _op_bridge_status,
        "runtime.receipt": _op_receipt,
        "identity.enroll": _op_identity_enroll, "identity.revoke": _op_identity_revoke,
        "identity.challenge": _op_identity_challenge, "identity.verify": _op_identity_verify,
        "identity.recovery.issue": _op_identity_recovery_issue, "identity.recovery.status": _op_identity_recovery_status,
        "identity.recovery.redeem": _op_identity_recovery_redeem}

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv: print(json.dumps(capabilities(), indent=2)); return 0
    arg = argv[0]
    cmd = json.loads(arg if arg.strip().startswith("{") else open(arg, encoding="utf-8").read())
    ws = argv[1] if len(argv) > 1 else os.environ.get("AETHERIUS_WORKSPACE", ".")
    out = dispatch(cmd, workspace=ws)
    print(json.dumps(out, indent=2, sort_keys=True)); return 0 if out.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
