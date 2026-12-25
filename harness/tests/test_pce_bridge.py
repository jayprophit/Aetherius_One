import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import pce_adapter, engineering_tools
from harness.agent_bridge_tools import EngineeringToolBridge
from harness.requirements_authority import RequirementsAuthority, AuthorityError
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestPCEAdapter(unittest.TestCase):
    def test_pce_adapter_runs_real_synthetic_workflow(self):
        with tempfile.TemporaryDirectory() as td:
            st = os.path.join(td, "state"); os.makedirs(st)
            ad = pce_adapter.PCEAdapter(REPO, st, fixture="demo-inventory")
            out = ad({"requirement_id": "INF-003", "name": "Agent Bridge"}, {"fixture": "demo-inventory"})
            self.assertTrue(out["ok"]); self.assertTrue(out["simulated"])
            self.assertEqual(out["execution_kind"], "pce-synthetic-fixture")
            self.assertTrue(out["validation_ready"])
            self.assertEqual(out["phase"], "complete")
            with self.assertRaises(pce_adapter.PCEAdapterError):
                pce_adapter.PCEAdapter(REPO, st, fixture="arbitrary-project")

class TestEngineeringToolBridge(unittest.TestCase):
    def test_tool_bridge_confinement_audit_and_emergency_stop(self):
        with tempfile.TemporaryDirectory() as td:
            ws = os.path.join(td, "ws"); os.makedirs(ws); st = os.path.join(td, "state"); os.makedirs(st)
            open(os.path.join(ws, "a.txt"), "w").write("hello\n")
            auth = RequirementsAuthority(st)
            br = EngineeringToolBridge(ws, st, authority=auth)
            self.assertIn("hello", br.call("read_file", {"path": "a.txt"}))
            self.assertTrue(br.call("search_text", {"query": "hello"}))
            br.call("apply_patch", {"path": "a.txt", "find": "hello", "replace": "hi"})
            self.assertIn("hi", br.call("read_file", {"path": "a.txt"}))
            with self.assertRaises(Exception):
                br.call("read_file", {"path": "../outside"})
            audit = json.load(open(os.path.join(st, "state", "engineering_tool_audit.json")))
            self.assertGreaterEqual(len(audit["events"]), 4)
            self.assertFalse(audit["events"][-1]["ok"])
            auth.budget.emergency_stop("test")
            with self.assertRaises(AuthorityError):
                br.call("read_file", {"path": "a.txt"})

if __name__ == "__main__":
    unittest.main()
