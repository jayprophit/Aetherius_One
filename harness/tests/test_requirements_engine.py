import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness.requirements_engine import RequirementsEngine, RequirementsEngineError
from web import app
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRequirementsEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = os.path.join(self.tmp.name, "state"); os.makedirs(self.st)
        self.eng = RequirementsEngine(REPO, self.st)

    def test_ingest_all_620_preserves_ids_and_dependency_graph(self):
        r = self.eng.ingest()
        self.assertEqual(r["total"], 620)
        self.assertEqual(len(self.eng._d["requirements"]), 620)
        self.assertIn("INF-003", self.eng._d["requirements"])
        g = self.eng.build_dependency_graph()
        self.assertEqual(g["nodes"], 620)
        self.assertGreaterEqual(g["edges"], 0)
        self.assertEqual(g["cycles"], [])

    def test_repository_index_and_reconcile_batch_cursor(self):
        self.eng.ingest()
        st = self.eng.index_repositories()
        self.assertGreater(st["files"], 10)
        out = self.eng.reconcile_batch(5)
        self.assertEqual(out["processed"], 5)
        self.assertEqual(out["cursor"]["processed_unmapped"], 5)
        self.assertEqual(len(out["results"]), 5)
        # persisted checkpoint
        e2 = RequirementsEngine(REPO, self.st)
        self.assertEqual(e2._d["cursor"]["processed_unmapped"], 5)

    def test_plan_schedule_execute_independent_verify_and_complete(self):
        self.eng.ingest(); self.eng.reconcile_batch(3)
        rid = "INF-003"
        self.eng.set_mode("continuous")
        self.eng.plan_work_package(rid)
        def executor(rec, pkg):
            return {"ok": True, "artifacts": ["artifacts/%s.txt" % rec["requirement_id"]],
                    "tests": [{"name": "unit", "ok": True}], "tokens": 10}
        def verifier(rec, ex):
            return {"verdict": "PASS", "verifier": "independent-reviewer", "evidence": {"tests": ex["tests"]}}
        out = self.eng.execute(executor=executor, verifier=verifier, worker="impl-worker", limit=1)
        self.assertEqual(out["executed"], 1)
        rec = self.eng._d["requirements"][rid]
        self.assertEqual(rec["status"], "COMPLETE")
        self.assertTrue(rec["verification"]["independent"])
        self.assertEqual(self.eng._d["resources"]["tokens_used"], 10)
        pkg = self.eng.prepare_publication_package()
        self.assertIn(rid, pkg["requirement_ids"]); self.assertTrue(pkg["approval_required"])

    def test_self_verification_rejected_and_retry_blocks(self):
        self.eng.ingest(); self.eng.reconcile_batch(1); self.eng.set_mode("continuous"); self.eng.plan_work_package("INF-003")
        def ex(rec, pkg): return {"ok": True, "tests": [{"ok": True}], "artifacts": ["x"]}
        def bad_verifier(rec, e): return {"verdict": "PASS", "verifier": "impl-worker"}
        self.eng.execute(executor=ex, verifier=bad_verifier, worker="impl-worker", limit=1)
        rec = self.eng._d["requirements"]["INF-003"]
        self.assertEqual(rec["status"], "READY")  # retry pending -> ready
        self.assertEqual(rec["attempts"], 1)
        self.eng.execute(executor=ex, verifier=bad_verifier, worker="impl-worker", limit=1)
        self.eng.execute(executor=ex, verifier=bad_verifier, worker="impl-worker", limit=1)
        self.assertEqual(self.eng._d["requirements"]["INF-003"]["status"], "BLOCKED")


    def test_journal_import_no_duplicate_and_cli_commands(self):
        from harness import requirements_cli
        self.eng.ingest()
        # write synthetic journal for first 2 requirements
        rid1, rid2 = list(self.eng._d["requirements"].keys())[:2]
        journal = {"batch_results": [{"requirement_id": rid1, "status": "Partial implementation", "evidence": ["harness/tasks.py"], "next_action": "verify"},
                                     {"requirement_id": rid2, "status": "Missing", "evidence": [], "next_action": "implement"}],
                   "cursor": {"processed_unmapped": 2, "last_requirement_id": rid2, "remaining_unmapped": 605}}
        jp = os.path.join(self.tmp.name, "journal.json"); json.dump(journal, open(jp, "w"))
        out = self.eng.import_journal(jp)
        self.assertEqual(out["imported"], 2); self.assertEqual(out["cursor"]["processed_unmapped"], 2)
        out2 = self.eng.import_journal(jp); self.assertEqual(out2["imported"], 0)
        self.assertEqual(self.eng._d["cursor"]["processed_unmapped"], 2)
        # CLI init/status/plan/reconcile/pause/resume/stop/blockers/evidence
        st = os.path.join(self.tmp.name, "cli-state")
        r = requirements_cli.main(["init"], repo_root=REPO, state_root=st); self.assertTrue(r["ok"])
        r = requirements_cli.main(["status"], repo_root=REPO, state_root=st); self.assertEqual(r["result"]["total"], 620)
        r = requirements_cli.main(["reconcile", "--batch-size", "2"], repo_root=REPO, state_root=st); self.assertEqual(r["result"]["processed"], 2)
        r = requirements_cli.main(["plan", "--limit", "1"], repo_root=REPO, state_root=st); self.assertEqual(r["result"]["generated"], 1)
        self.assertTrue(requirements_cli.main(["pause"], repo_root=REPO, state_root=st)["paused"])
        self.assertTrue(requirements_cli.main(["resume"], repo_root=REPO, state_root=st)["paused"] is False)
        self.assertTrue(requirements_cli.main(["stop"], repo_root=REPO, state_root=st)["stopped"])
        self.assertTrue(requirements_cli.main(["blockers"], repo_root=REPO, state_root=st)["ok"])
        self.assertTrue(requirements_cli.main(["evidence", "INF-003"], repo_root=REPO, state_root=st)["ok"])
        self.assertFalse(requirements_cli.main(["run", "--once"], repo_root=REPO, state_root=st)["ok"])

    def test_automatic_continuation_resource_limit_and_simulated_label(self):
        self.eng.ingest(); self.eng.reconcile_batch(2); self.eng.set_mode("continuous")
        self.eng.set_resources(max_tokens=10, max_workers=1, max_cost=0)
        def ex(rec, pkg):
            return {"ok": True, "simulated": True, "tests": [{"ok": True}], "artifacts": ["sim/%s" % rec["requirement_id"]], "tokens": 10}
        def ver(rec, e): return {"verdict": "PASS", "verifier": "independent-reviewer", "evidence": {"simulated": True}}
        out = self.eng.run_cycle(ex, ver, worker="sim-worker", batch_size=1, continuous=True, max_cycles=3)
        self.assertEqual(out["executed"], 1)  # token limit 10 stops after first 10
        self.assertEqual(self.eng._d["resources"]["tokens_used"], 10)
        done = [r for r in self.eng._d["requirements"].values() if r["status"] == "COMPLETE"]
        self.assertEqual(len(done), 1); self.assertEqual(done[0]["execution_kind"], "simulated")
        # next eligible remains ready and can execute when token budget raised
        self.eng.set_resources(max_tokens=100)
        out2 = self.eng.run_cycle(ex, ver, worker="sim-worker", batch_size=1, continuous=True, max_cycles=2)
        self.assertGreaterEqual(out2["executed"], 1)

    def test_pause_resume_stop_recovery_dashboard_and_web_api(self):
        self.eng.ingest(); self.eng.reconcile_batch(1); self.eng.plan_work_package("INF-003")
        self.eng.pause(); self.assertEqual(self.eng.execute(executor=lambda r,p:{}, verifier=lambda r,e:{})["executed"], 0)
        self.eng.resume(); self.eng.set_resources(max_workers=2, max_cost=0, max_tokens=100)
        rec = self.eng._d["requirements"]["INF-003"]; rec["status"] = "IMPLEMENTING"; rec["lease"] = {"expires": 0}
        self.eng._save(); recovered = self.eng.recover(); self.assertIn("INF-003", recovered)
        dash = self.eng.dashboard_summary(); self.assertEqual(dash["total"], 620); self.assertIn("counts", dash)
        st, ct, body = app.route("GET", "/api/requirements", self.st)
        self.assertEqual(st, 200); self.assertIn("INF-003", body)

    def test_crosswalk_verify_rejects_tampered_registry(self):
        import shutil
        from harness import crosswalk
        with tempfile.TemporaryDirectory() as td:
            shutil.copytree(os.path.join(REPO, "registry"), os.path.join(td, "registry"))
            cw = os.path.join(td, "registry", "REQUIREMENT_CROSSWALK.json")
            d = json.load(open(cw, encoding="utf-8"))
            d["requirements"] = d["requirements"][:-1]
            json.dump(d, open(cw, "w", encoding="utf-8"))
            res = crosswalk.verify(td)
            self.assertFalse(res["ok"])
            self.assertTrue(any("620" in r for r in res["reasons"]))

    def test_implementation_reference_rejects_missing_path_or_symbol(self):
        from harness import crosswalk
        self.assertFalse(crosswalk.implementation_reference_valid(REPO, "harness/does_not_exist.py:missing"))
        self.assertFalse(crosswalk.implementation_reference_valid(REPO, "harness/ternary.py:no_such_symbol"))
        self.assertTrue(crosswalk.implementation_reference_valid(REPO, "harness/ternary.py:add"))

if __name__ == "__main__":
    unittest.main()
