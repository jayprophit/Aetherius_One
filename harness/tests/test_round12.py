"""Round 12 tests (self-review fixes): project.select returns the project for the iPad app, app source
uses authoritative selected project, initial selection refresh, and allowed-op surface is narrow."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import iface
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRound12(unittest.TestCase):
    def test_select_returns_project_and_selected_roundtrip(self):
        ws = tempfile.mkdtemp()
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=ws)
        sel = iface.dispatch({"op": "project.select", "args": {"id": "PROJ-GENESIS"}}, workspace=ws)
        self.assertTrue(sel["ok"]); self.assertEqual(sel["result"]["selected"], "PROJ-GENESIS")
        self.assertEqual(sel["result"]["project"]["id"], "PROJ-GENESIS")
        cur = iface.dispatch({"op": "project.selected", "args": {}}, workspace=ws)
        self.assertEqual(cur["result"]["project"]["name"], "Genesis")
        self.assertEqual(cur["result"]["selected"], "PROJ-GENESIS")
        # no selection yet -> honest null
        ws2 = tempfile.mkdtemp()
        self.assertEqual(iface.dispatch({"op": "project.selected", "args": {}}, workspace=ws2)["result"]["selected"], None)

    def test_app_contract_uses_project_object_and_narrow_ops(self):
        src = open(os.path.join(REPO, "extensions", "aetherius_app.ts"), encoding="utf-8").read()
        self.assertIn('project: result.project', src)
        self.assertIn("post('project.selected',{});", src)
        self.assertIn('"project.selected"', src)
        for forbidden in ("budget.", "provider", "run.synthetic", "patch.generate", "workflow.run", "project.update"):
            self.assertNotIn('"' + forbidden, src)
        self.assertIn("st==='queued'", src)   # Start only offered for queued
        iface_src = open(os.path.join(REPO, "harness", "iface.py"), encoding="utf-8").read()
        self.assertIn('return {"selected":p["id"],"project":p}', iface_src)
        docs = open(os.path.join(REPO, "docs", "IFACE.md"), encoding="utf-8").read()
        self.assertIn("Round 10–12 additions", docs)
        for op in ("project.select", "project.selected", "task.create", "task.start", "task.cancel"):
            self.assertIn(op, docs)

if __name__ == "__main__":
    unittest.main()
