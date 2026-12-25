"""Round 8 tests: unified workflow, topological planner, budget authority, assessment boundaries,
fixture-digest trust, validation gate, runtime receipt."""
import copy, json, os, shutil, sys, tempfile, time, unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import assess, budgets, iface, planner, projects, validation
from harness.demo_project import make_demo_project, make_expenses_project, FIXES
from harness.project_engine import CompletionEngine
from harness.tasks import TaskBoard

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class TestIntegratedWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name

    def test_end_to_end_workflow_shared_state(self):
        r = iface.dispatch({"op": "workflow.run", "args": {"fixture": "demo-inventory", "repo_root": REPO}}, workspace=self.ws)
        self.assertTrue(r["ok"], r.get("error"))
        res = r["result"]
        tid = res["task_id"]
        self.assertTrue(tid)
        # phase order reflects actual execution: reserve precedes execution; reconciliation precedes validation
        self.assertLess(res["steps"].index("reserved"), res["steps"].index("executed"))
        self.assertLess(res["steps"].index("reconciled"), res["steps"].index("validated"))
        self.assertTrue(res["idempotent_resume"])
        self.assertTrue(res["validation_gate"]["ready"])
        # general interface resolves the SAME task id (Priority A)
        g = iface.dispatch({"op": "task.get", "args": {"id": tid}}, workspace=self.ws)
        self.assertTrue(g["ok"], g.get("error")); self.assertEqual(g["result"]["task"]["id"], tid)
        self.assertEqual(g["result"]["task"]["status"], "verified")
        lst = iface.dispatch({"op": "task.list", "args": {}}, workspace=self.ws)
        self.assertTrue(any(t["id"] == tid for t in lst["result"]["tasks"]))
        # patch + handover through the gate
        p = iface.dispatch({"op": "patch.generate", "args": {"id": tid}}, workspace=self.ws)
        self.assertTrue(p["ok"], p.get("error")); self.assertIn("qty", p["result"]["patch"])
        h = iface.dispatch({"op": "handover.generate", "args": {"id": tid}}, workspace=self.ws)
        self.assertTrue(h["ok"], h.get("error"))
        # mission control shows project and task
        page = open(res["mission_control"], encoding="utf-8").read()
        self.assertIn("PROJ-SYNTHETIC-DEMO", page); self.assertIn(tid, page)
        # second full workflow run is idempotent (no duplicate tasks/charges)
        r2 = iface.dispatch({"op": "workflow.run", "args": {"fixture": "demo-inventory", "repo_root": REPO}}, workspace=self.ws)
        self.assertTrue(r2["ok"], r2.get("error"))
        b = budgets.BudgetService(os.path.join(self.ws, ".harness-state"))
        self.assertEqual(len(TaskBoard(os.path.join(self.ws, ".harness-state")).list()), 1)
        self.assertEqual(b.status()["usage"]["global"], 180)


class TestPlanner(unittest.TestCase):
    def test_chain_branch_and_priority(self):
        tasks = {"b": {"depends_on": ["a"], "priority": 0}, "c": {"depends_on": ["a"], "priority": 1},
                 "a": {"depends_on": [], "priority": 2}, "d": {"depends_on": ["b", "c"], "priority": 0}}
        p = planner.plan(tasks)
        self.assertLess(p["ordered"].index("a"), p["ordered"].index("b"))
        self.assertLess(p["ordered"].index("b"), p["ordered"].index("d"))
        self.assertLess(p["ordered"].index("c"), p["ordered"].index("d"))
        self.assertTrue(p["blocked"] == [] and p["missing"] == [])

    def test_cycle_missing_and_blocked_status(self):
        p = planner.plan({"a": {"depends_on": ["b"]}, "b": {"depends_on": ["a"]}})
        self.assertTrue(p["cycles"]); self.assertIn("a", p["blocked_tasks"])
        p2 = planner.plan({"x": {"depends_on": ["nope"]}})
        self.assertEqual(p2["missing"][0]["missing_dependency"], "nope"); self.assertIn("x", p2["blocked_tasks"])
        p3 = planner.plan({"a": {"status": "pending", "depends_on": []}, "b": {"depends_on": ["a"]}})
        self.assertEqual(p3["ready"], ["a"]); self.assertNotIn("b", p3["ready"])

    def test_cross_project_dependency(self):
        allp = {"PROJ-A": {"tasks": {"t1": {"status": "pending", "depends_on": []}}}}
        p = planner.plan({"x": {"depends_on": ["PROJ-A:t1"]}}, allp, "PROJ-B")
        self.assertEqual(p["missing"], []); self.assertIn("x", p["ordered"])
        p2 = planner.plan({"x": {"depends_on": ["PROJ-Z:missing"]}}, allp, "PROJ-B")
        self.assertTrue(p2["missing"])


class TestBudgetAuthority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = self.tmp.name
        self.reg = projects.ProjectRegistry(self.st); self.reg.seed_defaults()
        self.board = TaskBoard(self.st); self.tid = self.board.create("budget task")["id"]
        self.b = budgets.BudgetService(self.st, require_registry=True)

    def test_mandatory_registered_references(self):
        with self.assertRaises(budgets.BudgetError): self.b.reserve("", self.tid, "PROJ-PI-AGENT", 10)
        with self.assertRaises(budgets.BudgetError): self.b.reserve("a", "TASK-NOPE", "PROJ-PI-AGENT", 10)
        with self.assertRaises(budgets.BudgetError): self.b.reserve("a", self.tid, "PROJ-NOPE", 10)
        self.assertTrue(self.b.reserve("a", self.tid, "PROJ-PI-AGENT", 10, max_output=100))

    def test_overrun_reported_and_suspends(self):
        rid = self.b.reserve("a", self.tid, "PROJ-PI-AGENT", 100)
        rec = self.b.reconcile(rid, 150)
        self.assertTrue(rec["overrun"]); self.assertTrue(rec["suspended"]); self.assertEqual(rec["charged"], 150)
        with self.assertRaises(budgets.BudgetError): self.b.reserve("a", self.tid, "PROJ-PI-AGENT", 10)
        self.assertTrue(self.b.status()["emergency_stop"])

    def test_wrapper_cooldown_retry_timeout_and_conservative(self):
        self.b.mark_cooldown("opencode-go", 60)
        with self.assertRaises(budgets.BudgetError):
            self.b.wrap_provider_call("a", self.tid, "PROJ-PI-AGENT", 100, lambda: {"usage": {"total_tokens": 5}}, provider="opencode-go")
        self.assertEqual(self.b.status()["usage"]["global"], 0)   # refused before reserve
        self.b2 = budgets.BudgetService(self.tmp.name, require_registry=True); self.b2.set_limits({"max_retries": 1})
        self.b2.wrap_provider_call("a", self.tid, "PROJ-PI-AGENT", 50, lambda: {"usage": {"total_tokens": 10}}, timeout=2)
        self.b2.wrap_provider_call("a", self.tid, "PROJ-PI-AGENT", 50, lambda: {"usage": {"total_tokens": 10}}, timeout=2)
        with self.assertRaises(budgets.BudgetError):
            self.b2.wrap_provider_call("a", self.tid, "PROJ-PI-AGENT", 50, lambda: {"usage": {"total_tokens": 10}}, timeout=2)
        self.b2.reset_attempts("a:%s" % self.tid)
        with self.assertRaises(budgets.BudgetError):
            self.b2.wrap_provider_call("a", self.tid, "PROJ-PI-AGENT", 77, lambda: time.sleep(0.02) or {}, timeout=0.001)
        self.assertGreaterEqual(self.b2.status()["usage"]["global"], 10 + 10 + 77)

    def test_status_reports_pending_projects_and_owner_authority(self):
        self.reg.register({"id": "PROJ-X", "name": "X"})
        rid = self.b.reserve("a", self.tid, "PROJ-X", 99)
        stt = self.b.status()
        self.assertIn("PROJ-X", stt["reserved"]["project"]); self.assertEqual(stt["reserved"]["project"]["PROJ-X"], 99)
        self.assertIn("PROJ-X", stt["pending_projects"])
        self.b.owner_key = "owner-secret"
        self.b.emergency_stop("test")
        with self.assertRaises(budgets.BudgetError): self.b.clear_emergency_stop("wrong")
        with self.assertRaises(budgets.BudgetError): self.b.set_limits({"global": 999999}, owner_key="wrong")
        self.assertFalse(self.b.clear_emergency_stop("owner-secret")["emergency_stop"])


class TestAssessmentBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name
        self.out = os.path.join(self.tmp.name, "outside"); os.makedirs(self.out)

    def test_symlinked_root_and_report_traversal_rejected(self):
        link = os.path.join(self.ws, "link")
        os.symlink(self.out, link)
        r = iface.dispatch({"op": "project.assess", "args": {"root": link}}, workspace=self.ws)
        self.assertFalse(r["ok"])
        # direct call too
        with self.assertRaises(ValueError): assess.assess(link, authorized_root=self.ws)
        d = os.path.join(self.ws, "proj"); make_demo_project(d)
        bad = iface.dispatch({"op": "project.assess", "args": {"root": d, "name": "../../escape"}}, workspace=self.ws)
        self.assertFalse(bad["ok"])

    def test_digest_never_reads_excluded_or_symlinked_files(self):
        d = os.path.join(self.ws, "proj"); make_demo_project(d)
        dig = assess.tree_digest(d)
        open(os.path.join(d, ".env"), "w").write("SECRET=changed-secret-value\n")
        outside = os.path.join(self.out, "private.txt"); open(outside, "w").write("private")
        os.symlink(outside, os.path.join(d, "link.txt"))
        self.assertEqual(dig, assess.tree_digest(d))

    def test_redaction_and_registry_recognition(self):
        d = os.path.join(self.ws, "proj"); os.makedirs(d)
        open(os.path.join(d, "README.md"), "w").write("# P\n- password = supersecretvalue123\n- Implements INF-001 and CAP-GOV-0008 and PAT-001\n")
        open(os.path.join(d, "x.py"), "w").write("# TODO: api_key = " + "s" + "k-abcdef1234567890abcdef123456\n")
        r = assess.write_report(d, os.path.join(self.ws, ".harness-state", "assessments", "x"), name="x", authorized_root=self.ws)
        blob = json.dumps(r)
        self.assertNotIn("supersecretvalue123", blob); self.assertNotIn("s" + "k-abcdef1234567890", blob)
        self.assertGreaterEqual(r["overview"]["registries"]["INF"], 1)
        self.assertGreaterEqual(r["overview"]["registries"]["CAP"], 1)
        self.assertIn("NOT executed", r["overview"]["tests_note"])
        # pi-agent snapshot recognises its registries
        repo_rep = assess.assess(REPO)
        self.assertGreater(repo_rep["overview"]["registries"]["INF"], 100)


class TestTrustAndValidationGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name

    def test_name_label_does_not_grant_trust(self):
        src = make_demo_project(os.path.join(self.root, "orig"))
        open(os.path.join(src, "evil.txt"), "w").write("arbitrary imported code")
        st = CompletionEngine(src, os.path.join(self.root, "w"), fixes=FIXES).run("demo-inventory")
        self.assertFalse(st["verdict"]["PASS"]); self.assertIn("fixture digest", st.get("blocker", ""))

    def test_gate_detects_changed_staging_patch_and_task(self):
        src = make_demo_project(os.path.join(self.root, "orig")); work = os.path.join(self.root, "w")
        board = TaskBoard(self.root)
        st = CompletionEngine(src, work, fixes=FIXES, board=board).run("demo-inventory")
        cp = os.path.join(work, "checkpoint.json")
        g = validation.validate_checkpoint(cp, board=board)
        self.assertTrue(g["ready"], g["reasons"])
        # patch tamper
        open(st["patch_path"], "a").write("\n# changed\n")
        g2 = validation.validate_checkpoint(cp, board=board)
        self.assertFalse(g2["ready"]); self.assertTrue(any("patch" in x for x in g2["reasons"]))
        # staging tamper
        open(os.path.join(work, "staging", "inventory.py"), "a").write("\n# changed\n")
        g3 = validation.validate_checkpoint(cp, board=board)
        self.assertFalse(g3["ready"]); self.assertTrue(any("staging" in x for x in g3["reasons"]))

    def test_iface_patch_refused_after_source_change(self):
        ws = self.tmp.name
        r = iface.dispatch({"op": "workflow.run", "args": {"fixture": "demo-inventory", "repo_root": REPO}}, workspace=ws)
        self.assertTrue(r["ok"], r.get("error")); tid = r["result"]["task_id"]
        staging = os.path.join(ws, ".harness-state", "wf-run-demo-inventory", "staging", "inventory.py")
        open(staging, "a").write("\n# changed after approval\n")
        p = iface.dispatch({"op": "patch.generate", "args": {"id": tid}}, workspace=ws)
        self.assertFalse(p["ok"]); self.assertIn("staging", p["error"])


class TestRuntimeReceipt(unittest.TestCase):
    def test_reload_required_detected(self):
        tmp = tempfile.TemporaryDirectory(); ws = tmp.name
        os.makedirs(os.path.join(ws, "repo", "extensions")); os.makedirs(os.path.join(ws, ".pi", "extensions"))
        open(os.path.join(ws, "repo", "extensions", "repo_sync.ts"), "w").write("new")
        open(os.path.join(ws, ".pi", "extensions", "repo_sync.ts"), "w").write("old")
        r = iface.dispatch({"op": "runtime.receipt", "args": {"repo_root": os.path.join(ws, "repo"), "installed_dir": os.path.join(ws, ".pi", "extensions")}}, workspace=ws)
        self.assertTrue(r["ok"])
        self.assertTrue(r["result"]["extensions"]["repo_sync.ts"]["reload_required"])
        self.assertIn("reload", r["result"]["installation_note"].lower())
        open(os.path.join(ws, ".pi", "extensions", "repo_sync.ts"), "w").write("new")
        r2 = iface.dispatch({"op": "runtime.receipt", "args": {"repo_root": os.path.join(ws, "repo"), "installed_dir": os.path.join(ws, ".pi", "extensions")}}, workspace=ws)
        self.assertFalse(r2["result"]["extensions"]["repo_sync.ts"]["reload_required"])


if __name__ == "__main__":
    unittest.main()
