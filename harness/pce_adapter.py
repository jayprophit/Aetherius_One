"""Concrete adapter from Requirements Completion Engine work packages to the canonical Project
Completion Engine (WorkflowEngine + CompletionEngine). Uses only approved synthetic fixtures and
labels its execution as synthetic; it is not evidence of real engineering completion."""
import os, json
from . import projects
from .workflow import WorkflowEngine

APPROVED_FIXTURES = {"demo-inventory", "expenses"}
PROJECT_ID = "PROJ-REQUIREMENTS"

class PCEAdapterError(Exception): pass

class PCEAdapter:
    def __init__(self, repo_root, state_root, fixture="demo-inventory"):
        if fixture not in APPROVED_FIXTURES: raise PCEAdapterError("unapproved PCE fixture: %s" % fixture)
        self.repo_root = os.path.abspath(repo_root); self.state_root = os.path.abspath(state_root)
        self.fixture = fixture
        self.workspace = os.path.dirname(self.state_root)
        reg = projects.ProjectRegistry(self.state_root)
        try: reg.get(PROJECT_ID)
        except Exception:
            reg.register({"id": PROJECT_ID, "name": "Requirements PCE fixture",
                          "repo": None, "access_mode": "local-synthetic", "pending_verification": False})
    def __call__(self, rec, pkg):
        rid = rec.get("requirement_id")
        if not rid: raise PCEAdapterError("requirement_id required")
        fixture = (pkg or {}).get("fixture") or self.fixture
        if fixture not in APPROVED_FIXTURES: raise PCEAdapterError("work package fixture not approved")
        eng = WorkflowEngine(self.workspace, self.state_root)
        wf = eng.create(PROJECT_ID, fixture=fixture, client_key="rce:%s:%s" % (rid, fixture))
        res = eng.resume(wf["id"], repo_root=self.repo_root)
        gate = res.get("validation_gate") or {}
        ok = bool(res.get("workflow_status") == "completed" and gate.get("ready"))
        cp_path = res.get("records", {}).get("task", {})
        return {"ok": ok, "simulated": True, "execution_kind": "pce-synthetic-fixture",
                "tests": [{"name": "pce_validation_gate", "ok": bool(gate.get("ready"))}],
                "artifacts": [p for p in ("patch_path", "handover_path") if p in res],
                "workflow_id": wf["id"], "task_id": res.get("task_id"), "phase": res.get("phase"),
                "validation_ready": bool(gate.get("ready")), "tokens": 180,
                "error": None if ok else "PCE validation gate not ready: %s" % gate.get("reasons")}
