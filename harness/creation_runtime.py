"""Connected creation runtime: idea -> spec -> generated app -> change -> safety gate.

Integrates idea_engine, application/inventory builders, generation manifest,
app_change_manager checkpoints and deployment_gate. Persists project identity
and stage history in `<app>/.creation/project.json`.
"""
from __future__ import annotations
import hashlib, json, os, time
from pathlib import Path
from harness.idea_engine import interpret_idea
from harness.application_builder import generate_from_idea, build_application_spec
from harness.inventory_builder import build_inventory_spec, generate_inventory_application
from harness import app_change_manager as cm
from harness.deployment_gate import assess, generated_app_evidence, assert_public_deployment_allowed, DeploymentRefused

class CreationRuntimeError(ValueError): pass

def _write_project_state(app: Path, state: dict):
    p = app / ".creation" / "project.json"; p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp"); tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n"); os.replace(tmp, p)

def create_project(idea, app_type, out_dir, project_name=None):
    out = Path(out_dir)
    if app_type == "inventory-equipment-manager":
        spec = build_inventory_spec(idea, project_name=project_name); manifest = generate_inventory_application(spec, out)
    elif app_type == "project-research-manager":
        result = generate_from_idea(idea, out, app_type="project-research-manager", project_name=project_name); spec, manifest = result["spec"], result["manifest"]
    else: raise CreationRuntimeError("unsupported app type")
    cm.ensure_baseline(out)
    pid = "PROJ-" + hashlib.sha256((idea + app_type + str(out)).encode()).hexdigest()[:12].upper()
    state = {"schema": "aetherius.creation-project/v1", "project_id": pid, "idea": idea, "app_type": app_type,
             "project_name": spec["name"], "spec": spec, "stage": "generated", "deployment": assess(generated_app_evidence(spec, False)),
             "history": [{"event": "generated", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}],
             "output": "generated"}
    _write_project_state(out, state)
    return state

def load_project(out_dir):
    p = Path(out_dir) / ".creation" / "project.json"
    if not p.is_file(): raise CreationRuntimeError("not a managed creation project")
    return json.loads(p.read_text())

def record_evidence(out_dir, functional_tests_pass, auth_tests_pass=False):
    out = Path(out_dir); st = load_project(out); gates = generated_app_evidence(st["spec"], functional_tests_pass)
    gates["auth_tests_pass"] = bool(auth_tests_pass) and gates["auth_implemented"]
    st["deployment"] = assess(gates); st["stage"] = "functionally_qualified" if functional_tests_pass else "generated"
    st["history"].append({"event": "evidence_recorded", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "functional_tests_pass": functional_tests_pass})
    _write_project_state(out, st); return st

def request_change(out_dir, request_key, mutate, verify=None, label="change"):
    out = Path(out_dir); st = load_project(out)
    res = cm.apply_change_request(out, request_key, mutate, verify, label)
    st["history"].append({"event": "change_request", "request": request_key, "status": res["status"], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    _write_project_state(out, st)
    return res

def request_public_deployment(out_dir):
    out = Path(out_dir); st = load_project(out)
    try:
        assert_public_deployment_allowed(st["deployment"].get("gates", {}))
    except DeploymentRefused as exc:
        st["history"].append({"event": "public_deployment_refused", "blockers": st["deployment"].get("blockers", []), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        _write_project_state(out, st)
        return {"allowed": False, "blockers": st["deployment"].get("blockers", []), "status": st["deployment"].get("max_status")}
    return {"allowed": True}
