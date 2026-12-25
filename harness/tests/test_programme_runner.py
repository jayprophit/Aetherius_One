import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness.requirements_engine import RequirementsEngine
from harness.requirements_runner import ProgrammeRunner
from harness.execution_adapters import PiHostExecutor, IndependentVerifier, ExecutorBlocked
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRunnerAdapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = os.path.join(self.tmp.name, "state")
        self.eng = RequirementsEngine(REPO, self.st); self.eng.ingest()
    def test_dependency_discovery_classes_and_cycles(self):
        g = self.eng.discover_dependencies()
        self.assertEqual(g["nodes"], 620); self.assertEqual(g["cycles"], [])
        self.assertGreaterEqual(g["confirmed_edges"], 6)
        self.assertGreater(g["inferred_edges"], 0)
        self.assertGreater(g["unresolved_requirements"], 0)

    def test_pi_host_executor_blocks_without_callback_and_runs_with_callback(self):
        ex = PiHostExecutor(self.st)
        with self.assertRaises(ExecutorBlocked):
            ex({"requirement_id": "INF-003", "name": "Agent Bridge"}, {"plan": []})
        inbox = json.load(open(os.path.join(self.st, "state", "pi_host_inbox.json")))
        self.assertEqual(len(inbox["jobs"]), 1)
        ex2 = PiHostExecutor(self.st, host_callback=lambda rec, pkg: {"ok": True, "simulated": True, "tests": [{"ok": True}], "artifacts": ["a"]})
        out = ex2({"requirement_id": "INF-003", "name": "Agent Bridge"}, {"plan": []})
        self.assertTrue(out["ok"]); self.assertTrue(out["simulated"])

    def test_independent_verifier_rejects_missing_evidence(self):
        v = IndependentVerifier("reviewer-2", lambda rec, ex: {"verdict": "PASS", "evidence": {"ok": True}})
        self.assertEqual(v({"requirement_id": "INF-003"}, {"tests": [], "artifacts": []})["verdict"], "FAIL")
        self.assertEqual(v({"requirement_id": "INF-003"}, {"tests": [{"ok": True}], "artifacts": ["a"]})["verdict"], "PASS")
        self.assertEqual(IndependentVerifier("reviewer-2")({}, {"tests": [{"ok": True}], "artifacts": ["a"]})["verdict"], "FAIL")

    def test_runner_automatic_continuation_and_emergency_stop(self):
        self.eng.reconcile_batch(3); self.eng.set_mode("continuous")
        def ex(rec, pkg): return {"ok": True, "simulated": True, "tests": [{"ok": True}], "artifacts": ["sim/%s" % rec["requirement_id"]], "tokens": 1}
        def ver(rec, e): return {"verdict": "PASS", "verifier": "reviewer-2", "evidence": {"ok": True}}
        runner = ProgrammeRunner(self.eng, ex, ver, worker="fixture-worker", batch_size=2)
        out = runner.run_batch(cycles=2)
        self.assertGreaterEqual(out["executed"], 2)
        self.assertEqual(len([r for r in self.eng._d["requirements"].values() if r["status"] == "COMPLETE"]), out["executed"])
        self.eng.pause(); out2 = runner.run_batch(cycles=1); self.assertEqual(out2["executed"], 0)
        self.eng.resume(); self.assertTrue(runner.emergency_stop()["stopped"])
        self.assertEqual(runner.run_batch(cycles=1)["executed"], 0)

if __name__ == "__main__":
    unittest.main()
