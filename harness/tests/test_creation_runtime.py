import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness import creation_runtime as cr

class CreationRuntimeTests(unittest.TestCase):
    def test_create_project_persists_state_and_refuses_public_deployment(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"proj"
            st = cr.create_project("Build an inventory and equipment management app with low-stock alerts.", "inventory-equipment-manager", out, "Runtime Inventory")
            self.assertEqual(st["app_type"], "inventory-equipment-manager"); self.assertTrue(st["project_id"].startswith("PROJ-"))
            self.assertEqual(st["stage"], "generated")
            loaded = cr.load_project(out); self.assertEqual(loaded["project_id"], st["project_id"])
            st2 = cr.record_evidence(out, True, auth_tests_pass=True)
            self.assertEqual(st2["deployment"]["max_status"], "authentication_qualified")
            self.assertFalse(st2["deployment"]["public_deployment_eligible"])
            denial = cr.request_public_deployment(out)
            self.assertFalse(denial["allowed"]); self.assertIn("security_review_complete", denial["blockers"])
            hist = cr.load_project(out)["history"]
            self.assertTrue(any(h["event"] == "public_deployment_refused" for h in hist))
    def test_change_request_integrated_and_duplicate_suppressed(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"proj"; cr.create_project("Build a project research manager app.", "project-research-manager", out)
            target = out/"README.md"; calls = {"n": 0}
            def mutate(a): calls["n"] += 1; (a/"README.md").write_text((a/"README.md").read_text()+"\n<!-- changed -->\n")
            r1 = cr.request_change(out, "req-1", mutate, lambda: None, "readme note")
            self.assertEqual(r1["status"], "applied")
            r2 = cr.request_change(out, "req-1", mutate, lambda: None, "readme note")
            self.assertEqual(r2["status"], "duplicate_suppressed"); self.assertEqual(calls["n"], 1)
            hist = cr.load_project(out)["history"]; self.assertGreaterEqual(sum(1 for h in hist if h["event"] == "change_request"), 2)
    def test_failed_change_rolls_back_project(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"proj"; cr.create_project("Build a project research manager app.", "project-research-manager", out)
            before = (out/"README.md").read_text()
            def mutate(a): (a/"README.md").write_text("broken")
            def verify(): raise RuntimeError("test failed")
            r = cr.request_change(out, "req-fail", mutate, verify, "failing")
            self.assertEqual(r["status"], "failed_rolled_back"); self.assertEqual((out/"README.md").read_text(), before)
if __name__ == "__main__": unittest.main()
