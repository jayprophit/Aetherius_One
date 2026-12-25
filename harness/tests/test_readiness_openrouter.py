import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness.requirements_engine import RequirementsEngine, RequirementsEngineError
from harness import openrouter, projects, provider_gate, provider_stream
from harness.tasks import TaskBoard
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestReadinessAndCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = os.path.join(self.tmp.name, "state")
        self.eng = RequirementsEngine(REPO, self.st); self.eng.ingest(); self.eng.index_repositories()
        self.eng.reconcile_batch(5); self.eng.discover_dependencies(); self.eng.generate_work_packages(limit=None)

    def test_reclassify_readiness_does_not_mark_unresolved_ready(self):
        c = self.eng.reclassify_readiness()
        self.assertIn("DEPENDENCY_INVESTIGATION_REQUIRED", c)
        ready = [r for r in self.eng._d["requirements"].values() if r["status"] == "READY"]
        for r in ready:
            self.assertEqual(r.get("execution_readiness"), "READY_FOR_AUTHORISED_EXECUTOR")
        self.assertGreater(c.get("DEPENDENCY_INVESTIGATION_REQUIRED", 0), 0)

    def test_checkpoint_export_import_digest_and_tamper(self):
        p = os.path.join(self.tmp.name, "cp.json")
        out = self.eng.export_checkpoint(p)
        self.assertEqual(out["requirements"], 620)
        e2 = RequirementsEngine(REPO, os.path.join(self.tmp.name, "state2"))
        imp = e2.import_checkpoint(p)
        self.assertEqual(imp["imported"], 620)
        d = json.load(open(p)); d["requirements"]["INF-003"]["name"] = "tampered"; json.dump(d, open(p, "w"))
        with self.assertRaises(RequirementsEngineError):
            e2.import_checkpoint(p)

class TestOpenRouterTransport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = os.path.join(self.tmp.name, "state"); os.makedirs(self.st)
        projects.ProjectRegistry(self.st).register({"id": "PROJ-OR", "name": "or", "access_mode": "local-synthetic", "pending_verification": False})
        self.task = TaskBoard(self.st).create("or task")
        self.gate = provider_gate.ProviderGate(self.st, owner_key="k")

    def test_build_parse_and_mock_gate_call(self):
        req = openrouter.build_request(openrouter.MODEL, "sys", "Reply AETHERIUS_OK", max_tokens=32)
        self.assertEqual(req["model"], "google/gemma-4-26b-a4b-it:free")
        with self.assertRaises(openrouter.OpenRouterError):
            openrouter.build_request("paid/model", "s", "u")
        p = openrouter.parse_response(json.dumps({"choices": [{"message": {"content": "AETHERIUS_OK"}}], "usage": {"total_tokens": 7}}))
        self.assertEqual(p["text"], "AETHERIUS_OK"); self.assertEqual(p["usage"]["total_tokens"], 7)
        auth = self.gate.authorise("PROJ-OR", self.task["id"], "agent", "openrouter-free", openrouter.MODEL, "sys", "Reply AETHERIUS_OK", max_output=32, ttl=60)
        def post(url, headers, body, timeout):
            self.assertEqual(url, openrouter.ENDPOINT)
            return 200, json.dumps({"choices": [{"message": {"content": "AETHERIUS_OK"}}], "usage": {"total_tokens": 7}})
        out = openrouter.call_with_gate(self.gate, auth, project="PROJ-OR", task=self.task["id"], agent="agent",
                                        system="sys", user="Reply AETHERIUS_OK", max_tokens=32, api_key="not-a-real-key",
                                        http_post=post)
        self.assertTrue(out["settled"]); self.assertEqual(out["usage"]["total_tokens"], 7)
        with self.assertRaises((openrouter.OpenRouterError, provider_stream.ProviderStreamError)):
            openrouter.call_with_gate(self.gate, auth, project="PROJ-OR", task=self.task["id"], agent="agent",
                                      system="sys", user="Reply AETHERIUS_OK", max_tokens=32, api_key="x", http_post=post)

if __name__ == "__main__":
    unittest.main()

class TestProviderGateEstimateRegression(unittest.TestCase):
    def test_reservation_estimate_includes_max_output_allowance(self):
        from harness import projects, provider_gate
        from harness.tasks import TaskBoard
        import tempfile, os
        with tempfile.TemporaryDirectory() as td:
            st=os.path.join(td,"state"); os.makedirs(st)
            projects.ProjectRegistry(st).register({"id":"PROJ-EST","name":"est","access_mode":"local-synthetic","pending_verification":False})
            task=TaskBoard(st).create("estimate regression")
            gate=provider_gate.ProviderGate(st, owner_key="k")
            a=gate.authorise("PROJ-EST", task["id"], "agent", "openrouter-free", "openrouter/free", "sys", "u", max_output=512, ttl=60)
            d=gate.budget.exec_store.read()
            rr=d["budgets"]["reservations"][a["reservation_id"]]
            self.assertGreaterEqual(rr["estimate"], 512)
            self.assertGreaterEqual(rr["estimate"], 512 + 1)
