"""Bounded local validation delivery packages for canonical requirements.

Deterministic, non-executable evidence checks (file digests, symbol presence, test presence,
workflow/authority/evidence registration). Does NOT claim full requirement completion; results
remain awaiting independent verification.
"""
import hashlib, json, os, time
from . import projects
from .requirements_authority import RequirementsAuthority
from .requirements_engine import RequirementsEngine
from .workflow import WorkflowStore

BOUNDED_PACKAGES = {
 "INF-047": {"title":"Evidence and provenance validation","files":["harness/evidence.py","harness/changes.py"],
             "symbols":[("harness/evidence.py","verify_record"),("harness/changes.py","verify_change_proposal")],
             "tests":["harness/tests/test_round22.py"]},
 "INF-049": {"title":"Canonical budget/policy validation","files":["harness/budgets.py","harness/storage.py","harness/standing_policy.py","harness/provider_policy_bridge.py"],
             "symbols":[("harness/budgets.py","class BudgetService"),("harness/standing_policy.py","class StandingPolicy"),("harness/storage.py","class JsonExecutionStore")],
             "tests":["harness/tests/test_targeted_requirement_slice.py","harness/tests/test_provider_policy_bridge.py"]},
 "INF-140": {"title":"Durable workflow recovery validation","files":["harness/workflow.py"],
             "symbols":[("harness/workflow.py","class WorkflowEngine")],
             "tests":["harness/tests/test_round22.py"]},
 "INF-296": {"title":"Approval inbox binding validation","files":["harness/approvals.py"],
             "symbols":[("harness/approvals.py","class Approvals")],
             "tests":["harness/tests/test_round22.py","harness/tests/test_hardening2.py"]},
 "INF-357": {"title":"Tool execution security validation","files":["harness/engineering_tools.py","harness/agent_bridge_tools.py","harness/sandbox.py","harness/tool_boundary.py"],
             "symbols":[("harness/tools" if False else "harness/engineering_tools.py","class WorkspaceTools"),("harness/sandbox.py","class ToolSandbox")],
             "tests":["harness/tests/test_targeted_requirement_slice.py","harness/tests/test_tool_boundary.py"]},
}
BOUNDED_PACKAGES.update({
 "INF-018": {"title":"REA workbench validation","files":["harness/rea.py"],"symbols":[("harness/rea.py","inspect")],"tests":["harness/tests/test_p1_modules.py"]},
 "INF-019": {"title":"Craft planner validation","files":["harness/craft.py"],"symbols":[("harness/craft.py","plan_from_spec")],"tests":["harness/tests/test_p1_modules.py"]},
 "INF-067": {"title":"Emergency stop mechanism validation","files":["harness/budgets.py"],"symbols":[("harness/budgets.py","def emergency_stop")],"tests":["harness/tests/test_round22.py"]},
 "INF-071": {"title":"Universal plugin manifest format validation","files":["harness/plugins.py"],"symbols":[("harness/plugins.py","class PluginRegistry")],"tests":["harness/tests/test_benchmark_plugins.py"]},
 "INF-081": {"title":"MCP integration contract validation","files":["harness/mcp.py","harness/mcp_client.py"],"symbols":[("harness/mcp.py","validate_message"),("harness/mcp_client.py","class MCPHttpClient")],"tests":["harness/tests/test_skillscan_mcp.py","harness/tests/test_mcp_client_web.py"]},
})

BOUNDED_PACKAGES.update({
 "INF-101": {"title":"Universal permission engine validation","files":["harness/policy.py"],"symbols":[("harness/policy.py","class Policy")],"tests":["harness/tests/test_harness.py"]},
 "INF-118": {"title":"Secure credential vault validation","files":["harness/vault.py"],"symbols":[("harness/vault.py","def create_backup"),("harness/vault.py","def verify_archive")],"tests":["harness/tests/test_vault.py"]},
 "INF-130": {"title":"Unified permission management interface validation","files":["harness/approvals.py","harness/policy.py"],"symbols":[("harness/approvals.py","class Approvals"),("harness/policy.py","class Policy")],"tests":["harness/tests/test_hardening2.py"]},
 "INF-185": {"title":"Disaster recovery verification validation","files":["harness/vault.py"],"symbols":[("harness/vault.py","def verify_archive"),("harness/vault.py","def restore_backup")],"tests":["harness/tests/test_vault.py"]},
 "INF-299": {"title":"Universal evidence viewer validation","files":["harness/dashboard.py"],"symbols":[("harness/dashboard.py","def generate")],"tests":["harness/tests/test_dashboard.py"]},
})


def _sha(p):
    h=hashlib.sha256(); h.update(open(p,'rb').read()); return "sha256:"+h.hexdigest()

def select_next(repo_root, state_root):
    eng=RequirementsEngine(repo_root, state_root); eng.ingest()
    candidates=[]
    for rid,spec in BOUNDED_PACKAGES.items():
        st=eng._d["requirements"][rid].get("status")
        if st not in ("INDEPENDENT_REVIEW","COMPLETE"):
            candidates.append(rid)
    return sorted(candidates)[0] if candidates else None

def run_package(repo_root, state_root, rid):
    spec=BOUNDED_PACKAGES[rid]; repo_root=os.path.abspath(repo_root); state_root=os.path.abspath(state_root)
    reg=projects.ProjectRegistry(state_root)
    try: reg.get("PROJ-REQUIREMENTS")
    except Exception: reg.register({"id":"PROJ-REQUIREMENTS","name":"Requirements bounded delivery","access_mode":"local-synthetic","pending_verification":False})
    ws=WorkflowStore(state_root); ckey="bounded:%s" % rid
    existing=ws.find(ckey); resv=None
    if existing and existing.get("status") in ("verified","completed"):
        wf=existing  # idempotent recovery of already-created workflow; no backward transition
    else:
        wf=ws.create("PROJ-REQUIREMENTS", fixture="bounded-validation", client_key=ckey,
                     acceptance=["deterministic files/symbols/tests digests", "workflow registered", "independent review pending"])
        wf=ws.advance(wf["id"], "planned", actor="programme-runner", reason="bounded validation package selected")
        auth=RequirementsAuthority(state_root); resv=auth.reserve("PROJ-REQUIREMENTS", rid, agent="programme-runner", estimate=10)
        wf=ws.advance(wf["id"], "reserved", actor="programme-runner", reason="canonical budget reserved %s" % resv)
        wf=ws.advance(wf["id"], "running", actor="programme-runner", reason="deterministic validation running")
    checks=[]; ok=True
    for f in spec["files"]:
        p=os.path.join(repo_root,f); exists=os.path.isfile(p); checks.append({"kind":"file_exists","path":f,"ok":exists,"sha256":_sha(p) if exists else None}); ok = ok and exists
    for f,sym in spec["symbols"]:
        p=os.path.join(repo_root,f); txt=open(p,encoding='utf-8').read() if os.path.isfile(p) else ""
        present=sym in txt; checks.append({"kind":"symbol_present","path":f,"symbol":sym,"ok":present}); ok = ok and present
    for t in spec["tests"]:
        p=os.path.join(repo_root,t); exists=os.path.isfile(p); checks.append({"kind":"test_file_exists","path":t,"ok":exists,"sha256":_sha(p) if exists else None}); ok = ok and exists
    evdir=os.path.join(state_root,"evidence"); os.makedirs(evdir, exist_ok=True)
    ev={"schema":"bounded-validation-evidence/v1","requirement_id":rid,"title":spec["title"],"workflow_id":wf["id"],
        "checks":checks,"ok":ok,"execution_kind":"deterministic-non-executable-validation","independent_verification":"pending",
        "provenance":"Pi-assisted local deterministic inspection; no untrusted code executed; full requirement not complete",
        "at":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    evp=os.path.join(evdir, rid+"-validation.json"); json.dump(ev, open(evp,'w'), indent=2, sort_keys=True)
    digest=_sha(evp)
    if resv:
        auth=RequirementsAuthority(state_root); settle=auth.settle(resv, 0)
        wf=ws.advance(wf["id"], "reconciled", actor="programme-runner", reason="deterministic checks complete; budget settled")
        wf=ws.advance(wf["id"], "verified", actor="programme-runner", reason="local deterministic validation passed" if ok else "validation failed awaiting review")
    else:
        settle={"already_settled": True, "charged": 0}
    wf=ws.checkpoint(wf["id"], "awaiting_independent_verification", data={"task_id":rid,"evidence":[{"path":evp,"sha256":digest}]}, actor="programme-runner")
    eng=RequirementsEngine(repo_root, state_root); eng.ingest()
    rec=eng._d["requirements"][rid]
    rec["status"]="INDEPENDENT_REVIEW" if ok else "RETRY_PENDING"
    rec["execution_kind"]="deterministic-non-executable-validation"
    rec["existing_evidence"]=list(spec["files"]); rec["artifacts"]=[evp]; rec["artifacts_digest"]=digest
    rec["test_results"]=[{"name":"deterministic_checks","ok":ok,"checks":len(checks)}]
    rec["verification"]=None; rec["next_action"]="independent verification required; full requirement not complete"
    rec["bounded_scope"]=spec["title"]
    eng._event("bounded_package_executed", requirement_id=rid, workflow_id=wf["id"], evidence=evp, digest=digest, ok=ok)
    eng._save()
    return {"requirement_id":rid,"workflow_id":wf["id"],"ok":ok,"checks":len(checks),"evidence":evp,"digest":digest}
