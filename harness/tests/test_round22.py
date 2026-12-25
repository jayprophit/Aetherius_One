"""Round 22 integration/regression tests: Project Completion Engine, durable workflows,
workspace confinement, bound evidence, controlled change proposals, Mission Control and
Round 21 execution-control assurance."""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import (approvals, budgets, changes, dashboard, evidence, iface, project_engine,
                     projects, storage, validation, workflow, workspace, workers)
from harness.approvals import Approvals, ApprovalError
from harness.budgets import BudgetService, BudgetError
from harness.changes import ChangeError
from harness.demo_project import FIXES, make_demo_project
from harness.evidence import EvidenceError, EvidenceBindingError
from harness.project_engine import CompletionEngine, snapshot_digest
from harness.provider_gate import ProviderGate, ProviderGateError
from harness.tasks import TaskBoard, TaskError
from harness.workflow import WorkflowEngine, WorkflowStore, WorkflowBlockedError, WorkflowError
from harness.workspace import Workspace, WorkspaceDenied, WorkspaceRegistry, IsolationUnavailable

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class Round22Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = self.tmp.name
        self.st = os.path.join(self.ws, ".harness-state")
        os.makedirs(self.st, exist_ok=True)
        projects.ProjectRegistry(self.st).seed_defaults()
        self.owner = "owner-key"

    def wf_run(self, **kw):
        kw.setdefault("fixture", "demo-inventory")
        kw.setdefault("repo_root", REPO)
        return workflow.run(self.ws, self.st, **kw)

class TestPCELifecycle(Round22Base):
    def test_synthetic_end_to_end_pce_lifecycle_and_change_proposal(self):
        r = self.wf_run()
        self.assertEqual(r["phase"], "complete")
        self.assertTrue(r["workflow_id"].startswith("WF-"))
        self.assertEqual(r["workflow_status"], "completed")
        self.assertEqual(r["records"]["task"]["status"], "verified")
        self.assertEqual(r["validation_gate"]["ready"], True, r["validation_gate"]["reasons"])
        cp = os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json")
        state = json.load(open(cp, encoding="utf-8"))
        self.assertEqual(state["project_id"], "PROJ-SYNTHETIC-DEMO")
        self.assertEqual(state["workflow_id"], r["workflow_id"])
        self.assertEqual(state["source_revision"], state["source_digest"])
        self.assertTrue(os.path.isfile(state["change_proposal_path"]))
        self.assertTrue(os.path.isfile(state["completion_report_path"]))
        prop = json.load(open(state["change_proposal_path"], encoding="utf-8"))
        self.assertEqual(prop["schema"], "change-proposal/v1")
        self.assertEqual(prop["project_id"], "PROJ-SYNTHETIC-DEMO")
        self.assertEqual(prop["workflow_id"], r["workflow_id"])
        self.assertEqual(prop["task_id"], r["task_id"])
        self.assertEqual(prop["baseline_revision"], state["source_digest"])
        self.assertIn("inventory.py", prop["proposed_changes"]["modified"])
        self.assertTrue(prop["acceptance_criteria"])
        self.assertTrue(prop["results"]["verdict"])
        self.assertEqual(prop["results"]["tests_after"]["total"], 2)
        self.assertTrue(prop["results"]["tests_after"]["ok"])
        self.assertTrue(prop["publication"]["requires_owner_approval"])
        self.assertFalse(prop["publication"]["direct_write_permitted"])
        self.assertTrue(prop["known_limitations"])
        self.assertIn("risk_assessment", prop)
        self.assertTrue(changes.verify_change_proposal(prop, source_dir=os.path.join(self.st, "imports", "demo-inventory"))["ok"])
        # Evidence manifest is bound and verifies.
        self.assertTrue(state.get("evidence_manifest"))
        board = TaskBoard(self.st)
        m = evidence.verify_manifest(state["evidence_manifest"], board.store.root,
                                     expected={"project_id": "PROJ-SYNTHETIC-DEMO", "workflow_id": r["workflow_id"],
                                               "task_id": r["task_id"], "revision": state["source_digest"]},
                                     require_bindings=True)
        self.assertEqual(m["records"], 2)
        # Unified execution authority used; legacy files absent.
        ed = storage.JsonExecutionStore(self.st).read()
        self.assertEqual(ed["budgets"]["usage"]["global"], 180)
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "budgets.json")))
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "provider_requests.json")))

    def test_workflow_recovery_after_interruption_and_reinitialisation(self):
        with self.assertRaises(InterruptedError):
            self.wf_run(stop_after="reserved")
        b = BudgetService(self.st)
        self.assertEqual(b.status()["active_reservations"], 1)
        wf_store = WorkflowStore(self.st)
        rows = wf_store.list()
        self.assertEqual(len(rows), 1)
        wf_id = rows[0]["id"]
        self.assertEqual(rows[0]["status"], "reserved")
        # Reinitialise services (simulating application restart) and resume.
        eng = WorkflowEngine(self.ws, self.st)
        res = eng.execute(wf_id, repo_root=REPO)
        self.assertEqual(res["phase"], "complete")
        self.assertEqual(res["workflow_id"], wf_id)
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 180)
        # Idempotent second run does not duplicate task/charge.
        again = self.wf_run()
        self.assertTrue(again["idempotent_resume"])
        self.assertEqual(again["workflow_id"], wf_id)
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 180)
        self.assertEqual(len(TaskBoard(self.st).list()), 1)
        self.assertEqual(WorkflowStore(self.st).get(wf_id)["status"], "completed")


    def test_concurrent_workflow_attempts_no_duplicate_charge(self):
        barrier = threading.Barrier(2)
        out = []
        errors = []
        def attempt():
            try:
                barrier.wait(timeout=5)
                out.append(self.wf_run())
            except Exception as e:
                errors.append(e)
        ts = [threading.Thread(target=attempt) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertEqual(len(out), 2)
        self.assertTrue(all(r["phase"] == "complete" for r in out))
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 180)
        self.assertEqual(len(TaskBoard(self.st).list()), 1)
        self.assertEqual(len(WorkflowStore(self.st).list()), 1)

    def test_project_workflow_workspace_isolation_and_authorisation(self):
        reg = projects.ProjectRegistry(self.st)
        for pid in ("PROJ-LOCAL-A", "PROJ-LOCAL-B"):
            reg.register({"id": pid, "name": pid, "repo": None, "access_mode": "local-synthetic", "pending_verification": False})
        ra = self.wf_run(project_id="PROJ-LOCAL-A")
        rb = self.wf_run(project_id="PROJ-LOCAL-B")
        self.assertNotEqual(ra["workflow_id"], rb["workflow_id"])
        self.assertNotEqual(ra["task_id"], rb["task_id"])
        wa = json.load(open(os.path.join(self.st, "state", "workspaces.json"), encoding="utf-8"))["workspaces"]["PROJ-LOCAL-A"]["root"]
        wb = json.load(open(os.path.join(self.st, "state", "workspaces.json"), encoding="utf-8"))["workspaces"]["PROJ-LOCAL-B"]["root"]
        self.assertNotEqual(wa, wb)
        # Pending-verification projects are refused for synthetic execution.
        with self.assertRaises(WorkflowError):
            self.wf_run(project_id="PROJ-GENESIS")

    def test_dependency_enforcement_and_cycle_rejection(self):
        eng = WorkflowEngine(self.ws, self.st)
        cyclic = {"a": {"depends_on": ["b"], "status": "pending"}, "b": {"depends_on": ["a"], "status": "pending"}}
        with self.assertRaises(WorkflowBlockedError):
            eng.plan("PROJ-PI-AGENT", cyclic)
        missing = {"a": {"depends_on": ["nope"], "status": "pending"}}
        with self.assertRaises(WorkflowBlockedError):
            eng.plan("PROJ-PI-AGENT", missing)
        chain = {"a": {"depends_on": [], "status": "pending"}, "b": {"depends_on": ["a"], "status": "pending"}}
        p = eng.plan("PROJ-PI-AGENT", chain)
        self.assertEqual(p["ordered"], ["a", "b"])
        with self.assertRaises(WorkflowBlockedError):
            eng.create("PROJ-PI-AGENT", fixture="demo-inventory", tasks=cyclic)
        rec = eng.create("PROJ-PI-AGENT", fixture="demo-inventory", tasks=chain, client_key="chain-1")
        self.assertEqual(rec["status"], "planned")
        self.assertEqual(rec["plan"], ["a", "b"])

    def test_duplicate_task_execution_and_finalisation_rejection(self):
        board = TaskBoard(self.st)
        ev = os.path.join(self.st, "ev.txt"); open(ev, "w").write("evidence\n")
        t1 = board.create("dup", client_key="dup-key")
        t2 = board.create("dup", client_key="dup-key")
        self.assertEqual(t1["id"], t2["id"])
        board.start(t1["id"], "genesis")
        board.submit_evidence(t1["id"], [ev])
        board.verify(t1["id"], "reviewer", [ev], source_revision="rev-1")
        events_before = board.get(t1["id"])["events"]
        results = []
        barrier = threading.Barrier(2)

        def finish():
            barrier.wait(timeout=5)
            results.append(TaskBoard(self.st).complete(t1["id"])["status"])

        ts = [threading.Thread(target=finish) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(results, ["verified", "verified"])
        # Exactly one finalisation transition occurred despite two concurrent attempts.
        self.assertEqual(TaskBoard(self.st).get(t1["id"])["events"], events_before + 1)
        again = TaskBoard(self.st).complete(t1["id"])
        self.assertEqual(again["status"], "verified")
        self.assertEqual(TaskBoard(self.st).get(t1["id"])["events"], events_before + 1)

    def test_failed_acceptance_criteria_preventing_completion(self):
        src = make_demo_project(os.path.join(self.ws, "orig"))
        # A change that does not satisfy the acceptance tests.
        bad_fix = {"fix-load": {"depends_on": [], "changes": [
            {"file": "inventory.py", "find": "# BUG: ignores qty", "replace": "# still ignores qty"}]}}
        eng = CompletionEngine(src, os.path.join(self.ws, "work-bad"), fixes=bad_fix)
        state = eng.run("demo-inventory")
        self.assertFalse(state["verdict"]["PASS"])
        self.assertIsNotNone(state["completion_error"])
        self.assertNotEqual(TaskBoard(eng.state_root).get(state["task_id"])["status"], "verified")
        vc = evidence.verify_completion(state, base_root=TaskBoard(eng.state_root).store.root,
                                        board=TaskBoard(eng.state_root))
        self.assertFalse(vc["ok"])
        self.assertTrue(any("verdict" in r or "acceptance tests" in r for r in vc["reasons"]))

class TestIsolationAndEvidence(Round22Base):
    def test_cross_project_workspace_access_rejection(self):
        reg = WorkspaceRegistry(self.st)
        wa = reg.allocate("PROJ-A", revision="rev-a")
        wb = reg.allocate("PROJ-B", revision="rev-b")
        self.assertNotEqual(wa.root, wb.root)
        self.assertEqual(reg.assert_project_path("PROJ-A", os.path.join(wa.root, "x.txt")),
                         os.path.realpath(os.path.join(wa.root, "x.txt")))
        with self.assertRaises(WorkspaceDenied):
            reg.assert_project_path("PROJ-A", os.path.join(wb.root, "x.txt"))
        with self.assertRaises(WorkspaceDenied):
            wa.resolve(os.path.join(wb.root, "x.txt"))
        with self.assertRaises(WorkspaceDenied):
            wa.resolve("../PROJ-B/x.txt")
        # Symlink inside project A pointing at project B must not escape.
        os.makedirs(wb.root, exist_ok=True)
        with open(os.path.join(wb.root, "secret.txt"), "w") as f: f.write("b\n")
        link = os.path.join(wa.root, "link")
        os.symlink(wb.root, link)
        with self.assertRaises(WorkspaceDenied):
            wa.resolve("link/secret.txt")

    def test_path_traversal_and_symlink_escape_rejection(self):
        root = os.path.join(self.ws, "wsroot"); os.makedirs(root)
        w = Workspace(root, project_id="PROJ-TEST")
        for bad in ("../escape.txt", "/etc/passwd", "a/../../escape", "sub\\file", ".env", "credentials.json", "secrets", "id_rsa"):
            with self.assertRaises(WorkspaceDenied):
                w.resolve(bad)
        outside = os.path.join(self.ws, "outside.txt"); open(outside, "w").write("private\n")
        os.symlink(outside, os.path.join(root, "leak.txt"))
        with self.assertRaises(WorkspaceDenied):
            w.resolve("leak.txt")
        # Staging copy excludes protected credential files.
        src = os.path.join(self.ws, "src"); make_demo_project(src)
        open(os.path.join(src, ".env"), "w").write("SECRET=1\n")
        open(os.path.join(src, "credentials.txt"), "w").write("secret\n")
        stg = w.prepare_staging(src, rel="staging")
        self.assertTrue(os.path.isfile(os.path.join(stg.root, "inventory.py")))
        self.assertFalse(os.path.exists(os.path.join(stg.root, ".env")))
        self.assertFalse(os.path.exists(os.path.join(stg.root, "credentials.txt")))
        self.assertTrue(os.path.isfile(os.path.join(src, ".env")))  # original preserved

    def test_staging_isolation_and_original_file_preservation(self):
        src = os.path.join(self.ws, "src"); make_demo_project(src)
        before = snapshot_digest(src)[0]
        wsroot = os.path.join(self.ws, "work"); os.makedirs(wsroot)
        w = Workspace(wsroot, project_id="PROJ-ISO")
        stg = w.prepare_staging(src, rel="staging")
        open(os.path.join(stg.root, "inventory.py"), "a").write("\n# staged change\n")
        self.assertEqual(snapshot_digest(src)[0], before)
        self.assertNotEqual(snapshot_digest(stg.root)[0], before)
        # Interrupted staging recovery cleans only inside the workspace.
        w.prepare_staging(src, rel="staging", clean=True)
        self.assertEqual(snapshot_digest(src)[0], before)
        self.assertFalse(os.path.exists(os.path.join(stg.root, "inventory.py")) and
                         "# staged change" in open(os.path.join(stg.root, "inventory.py")).read())

    def test_stale_repository_revision_rejection(self):
        with self.assertRaises(InterruptedError):
            self.wf_run(stop_after="source_validated")
        snap = os.path.join(self.st, "imports", "demo-inventory")
        open(os.path.join(snap, "inventory.py"), "a").write("\n# source changed\n")
        with self.assertRaises(RuntimeError) as cm:
            self.wf_run()
        self.assertIn("stale source revision", str(cm.exception))
        cp = json.load(open(os.path.join(self.st, "workflow-demo-inventory.json"), encoding="utf-8"))
        self.assertTrue(cp.get("blocked"))
        # Change proposals also reject stale baselines.
        src = make_demo_project(os.path.join(self.ws, "p-src"))
        work = os.path.join(self.ws, "p-work")
        st = CompletionEngine(src, work, fixes=FIXES).run("demo-inventory")
        prop = changes.build_change_proposal(st, src, os.path.join(work, "staging"))
        open(os.path.join(src, "inventory.py"), "a").write("\n# drift\n")
        v = changes.verify_change_proposal(prop, source_dir=src)
        self.assertFalse(v["ok"])
        self.assertTrue(any("stale repository revision" in r for r in v["reasons"]))

    def test_invalid_or_mismatched_evidence_rejection(self):
        root = os.path.join(self.ws, "evroot"); os.makedirs(root)
        p = os.path.join(root, "tests.txt"); open(p, "w").write("ok\n")
        rec = evidence.make_record(p, root, project_id="PROJ-A", workflow_id="WF-0001", task_id="TASK-0001",
                                   agent="genesis", repo="synthetic", revision="rev-1", attempt=1,
                                   acceptance=["tests pass"], kind="tests_after")
        self.assertTrue(evidence.verify_manifest([rec], root,
                        expected={"project_id": "PROJ-A", "workflow_id": "WF-0001", "task_id": "TASK-0001",
                                  "revision": "rev-1"}, require_bindings=True)["ok"])
        # Wrong project/task/revision binding rejected.
        for exp in ({"project_id": "PROJ-B"}, {"task_id": "TASK-9999"}, {"revision": "rev-2"}):
            with self.assertRaises(EvidenceBindingError):
                evidence.verify_manifest([rec], root, expected=exp, require_bindings=True)
        # Changed evidence rejected.
        open(p, "w").write("tampered\n")
        with self.assertRaises(EvidenceError):
            evidence.verify_manifest([rec], root)
        # Traversal / malformed / missing evidence rejected.
        bad = dict(rec, path="../outside.txt")
        with self.assertRaises(EvidenceError):
            evidence.verify_manifest([bad], root)
        with self.assertRaises(EvidenceError):
            evidence.verify_manifest([], root)
        with self.assertRaises(EvidenceError):
            evidence.verify_manifest([{"path": "tests.txt", "sha256": "not-a-hash"}], root)
        # Symlink evidence rejected.
        outside = os.path.join(self.ws, "outside-ev.txt"); open(outside, "w").write("x\n")
        os.symlink(outside, os.path.join(root, "link.txt"))
        with self.assertRaises(EvidenceError):
            evidence.verify_record({"path": "link.txt", "sha256": "sha256:" + "0" * 64}, root)

    def test_unsupported_execution_capabilities_fail_closed(self):
        caps = workspace.capabilities()
        self.assertFalse(caps["os_sandbox"]); self.assertFalse(caps["isolated_worker"])
        with self.assertRaises(IsolationUnavailable):
            workspace.require_isolated_worker("untrusted code")
        spec = workers.build_job_spec("PROJ-A", "WF-0001", "TASK-0001", self.ws, "rev-1",
                                      commands=["python3 -m unittest"], acceptance=["tests pass"])
        self.assertTrue(workers.validate_job_spec(spec)["ok"])
        with self.assertRaises((IsolationUnavailable, workers.WorkerDisabled)):
            workers.dispatch_worker(spec)
        r = iface.dispatch({"op": "worker.dispatch", "args": {"spec": spec}}, workspace=self.ws)
        self.assertFalse(r["ok"])
        cap = iface.dispatch({"op": "runtime.capabilities", "args": {}}, workspace=self.ws)
        self.assertTrue(cap["ok"])
        self.assertFalse(cap["result"]["capabilities"]["connected_workers"])
        self.assertFalse(cap["result"]["capabilities"]["live_providers"])
        self.assertFalse(cap["result"]["capabilities"]["os_sandbox"])
        # Untrusted PCE trust mode refuses execution.
        src = make_demo_project(os.path.join(self.ws, "untrusted"))
        st = CompletionEngine(src, os.path.join(self.ws, "u-work"), fixes=FIXES, trust_mode="untrusted-import").run("demo-inventory")
        self.assertIn("isolated worker", st.get("blocker", ""))
        self.assertFalse(st["verdict"]["PASS"])

class TestControlsAndChangeProduction(Round22Base):
    def test_cancellation_and_emergency_stop_enforcement(self):
        ev = threading.Event(); ev.set()
        with self.assertRaises(RuntimeError) as cm:
            self.wf_run(cancel_event=ev)
        self.assertIn("cancelled", str(cm.exception))
        self.assertEqual(WorkflowStore(self.st).list()[0]["status"], "cancelled")
        # Emergency stop after reservation retains conservative reservation and blocks validation.
        with self.assertRaises(InterruptedError):
            self.wf_run(stop_after="reserved")
        b = BudgetService(self.st)
        b.emergency_stop("test stop")
        with self.assertRaises(RuntimeError):
            self.wf_run()
        self.assertEqual(BudgetService(self.st).status()["active_reservations"], 1)
        cp = json.load(open(os.path.join(self.st, "workflow-demo-inventory.json"), encoding="utf-8"))
        self.assertTrue(cp.get("blocked"))
        gate = validation.validate_checkpoint(os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json"),
                                              board=TaskBoard(self.st), budget=BudgetService(self.st), workflow=cp) if os.path.isfile(os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json")) else {"ready": False}
        self.assertFalse(gate["ready"])
        b.clear_emergency_stop()
        # Provider gate: cancellation before dispatch releases; after dispatch cannot cancel as unused.
        tid = TaskBoard(self.st).create("gate task")["id"]
        gate_obj = ProviderGate(self.st, owner_key=self.owner)
        a1 = gate_obj.authorise("PROJ-PI-AGENT", tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        c = gate_obj.cancel(a1["request_id"], "owner cancel")
        self.assertEqual(c["status"], "cancelled")
        a2 = gate_obj.authorise("PROJ-PI-AGENT", tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s2", "u2", 10)
        gate_obj.consume(a2, "PROJ-PI-AGENT", tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s2", "u2", 10)
        gate_obj.dispatch(a2["request_id"])
        with self.assertRaises(ProviderGateError):
            gate_obj.cancel(a2["request_id"], "too late")

    def test_uncertain_outcomes_require_recovery_not_automatic_success(self):
        with self.assertRaises(InterruptedError):
            self.wf_run(stop_after="executed")
        cp_path = os.path.join(self.st, "workflow-demo-inventory.json")
        cp = json.load(open(cp_path, encoding="utf-8"))
        # Simulate interrupted/uncertain accounting: reservation is no longer active.
        st_exec = storage.JsonExecutionStore(self.st)
        def tamper(d):
            d["budgets"]["reservations"][cp["reservation_id"]]["status"] = "released"
        st_exec.transact(tamper)
        with self.assertRaises(RuntimeError) as cm:
            self.wf_run()
        self.assertIn("accounting refused", str(cm.exception))
        cp2 = json.load(open(cp_path, encoding="utf-8"))
        self.assertTrue(cp2.get("uncertain"))
        self.assertEqual(cp2.get("failure_class"), "accounting-refused")
        board = TaskBoard(self.st)
        self.assertNotEqual(board.get(cp["task_id"])["status"], "verified")
        gate = validation.validate_checkpoint(os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json"),
                                              board=board, budget=BudgetService(self.st), workflow=cp2)
        self.assertFalse(gate["ready"])
        wf = WorkflowStore(self.st).list()[0]
        self.assertEqual(wf["status"], "uncertain")
        status = WorkflowEngine(self.ws, self.st).status(wf["id"])
        self.assertTrue(status["uncertain"]); self.assertTrue(status["recovery_required"])

    def test_approval_binding_and_expiry_enforcement(self):
        r = self.wf_run()
        cp = json.load(open(os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json"), encoding="utf-8"))
        prop = json.load(open(cp["change_proposal_path"], encoding="utf-8"))
        aps = Approvals(self.st)
        req = changes.request_publication_approval(aps, prop, "genesis", task=r["task_id"], ttl_seconds=60)
        self.assertEqual(req["state"], "pending")
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "genesis", req["id"], task=r["task_id"])  # not approved
        aps.decide(req["id"], "owner", True)
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "someone-else", req["id"], task=r["task_id"])
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "genesis", req["id"], task="TASK-9999")
        tampered = dict(prop, task_id="TASK-9999")
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, tampered, "genesis", req["id"], task=r["task_id"])
        ok = changes.authorise_publication(aps, prop, "genesis", req["id"], task=r["task_id"])
        self.assertTrue(ok["authorised"]); self.assertFalse(ok["direct_write_permitted"])
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "genesis", req["id"], task=r["task_id"])  # single use
        # Expiry enforcement.
        req2 = changes.request_publication_approval(aps, prop, "genesis", task=r["task_id"], ttl_seconds=0.01)
        aps.decide(req2["id"], "owner", True)
        time.sleep(0.05)
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "genesis", req2["id"], task=r["task_id"])

    def test_unauthorised_publication_rejection(self):
        r = self.wf_run()
        cp = json.load(open(os.path.join(self.st, "wf-run-demo-inventory", "checkpoint.json"), encoding="utf-8"))
        prop = json.load(open(cp["change_proposal_path"], encoding="utf-8"))
        with self.assertRaises(ChangeError):
            changes.publish_change_proposal(prop, agent="genesis", task=r["task_id"])
        aps = Approvals(self.st)
        with self.assertRaises(ChangeError):
            changes.authorise_publication(aps, prop, "genesis", "APR-missing", task=r["task_id"])
        denied = iface.dispatch({"op": "change.publish", "args": {"path": cp["change_proposal_path"]}}, workspace=self.ws)
        self.assertFalse(denied["ok"])
        # Owner approval protocol remains repo_batch dry-run + explicit approval.
        rb = open(os.path.join(REPO, "extensions", "repo_batch.ts"), encoding="utf-8").read()
        self.assertIn("dry_run", rb); self.assertIn("APPROVE", rb); self.assertIn("expected_head", rb)
        self.assertIn("force: false", rb)

    def test_unified_round21_accounting_remains_authoritative(self):
        r = self.wf_run()
        doc = storage.JsonExecutionStore(self.st).read()
        self.assertEqual(doc["budgets"]["usage"]["global"], 180)
        self.assertIn("provider_requests", doc)
        rid = json.load(open(os.path.join(self.st, "workflow-demo-inventory.json"), encoding="utf-8"))["reservation_id"]
        resv = doc["budgets"]["reservations"][rid]
        self.assertEqual(resv["status"], "reconciled")
        self.assertEqual(resv["task"], r["task_id"])
        # Duplicate settlement refused and idempotent workflow rerun does not charge again.
        b = BudgetService(self.st)
        with self.assertRaises(BudgetError):
            b.reconcile(rid, 999)
        again = self.wf_run()
        self.assertTrue(again["idempotent_resume"])
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 180)
        # PCE with a budget authority refuses execution without an active bound reservation.
        src = make_demo_project(os.path.join(self.ws, "pce-src"))
        eng = CompletionEngine(src, os.path.join(self.ws, "pce-work"), fixes=FIXES, budget=BudgetService(self.st),
                               reservation_id="res-missing", project_id="PROJ-SYNTHETIC-DEMO")
        with self.assertRaises(TaskError):
            eng.run("demo-inventory")
        # Legacy writer paths remain rejected after Round 21 cutover/migration rules.
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "budgets.json")))

    def test_mission_control_reports_workflows_recovery_and_approvals(self):
        r = self.wf_run()
        aps = Approvals(self.st)
        req = aps.request("genesis", "publish_change", task=r["task_id"], reason="owner review")
        out = os.path.join(self.ws, "mission.html")
        dashboard.generate(REPO, self.st, out)
        page = open(out, encoding="utf-8").read()
        self.assertIn("Workflows, recovery and approvals", page)
        self.assertIn(r["workflow_id"], page)
        self.assertIn("Status taxonomy", page)
        self.assertIn("operationally-verified", page)
        self.assertIn("Required approvals: 1", page)
        snap = json.load(open(os.path.join(self.ws, "mission.json"), encoding="utf-8"))
        self.assertTrue(any(w["id"] == r["workflow_id"] for w in snap["workflows"]["workflows"]))
        self.assertEqual(len(snap["workflows"]["required_approvals"]), 1)
        # Dashboard is observational: it must not mutate workflow/task/approval state files.
        wf_before = open(os.path.join(self.st, "state", "workflows.json"), encoding="utf-8").read()
        ap_before = open(os.path.join(self.st, "state", "approvals.json"), encoding="utf-8").read()
        dashboard.generate(REPO, self.st, out)
        self.assertEqual(open(os.path.join(self.st, "state", "workflows.json"), encoding="utf-8").read(), wf_before)
        self.assertEqual(open(os.path.join(self.st, "state", "approvals.json"), encoding="utf-8").read(), ap_before)

if __name__ == "__main__":
    unittest.main()
