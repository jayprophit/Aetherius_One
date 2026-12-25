import os, sys, tempfile, json, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import dashboard

class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "registry"))
        os.makedirs(os.path.join(self.root, "second-brain"))
        open(os.path.join(self.root, "registry", "INFRASTRUCTURE.yaml"), "w").write("requirements:\n  - id: INF-001\n    name: a\n  - id: INF-002\n    name: b\n")
        open(os.path.join(self.root, "registry", "PATENTS.yaml"), "w").write("candidates:\n  - {id: PAT-001, title: t}\n")
        open(os.path.join(self.root, "registry", "CAPABILITIES.yaml"), "w").write("capabilities:\n  - capability_id: CAP-X-0001\n    status: tested\n  - capability_id: CAP-X-0002\n    status: tested\n  - capability_id: CAP-X-0003\n    status: proposed\n")
        os.makedirs(os.path.join(self.root, "state"))
        json.dump({"tasks": {"TASK-0001": {"status": "verified"}, "TASK-0002": {"status": "in_progress"}}}, open(os.path.join(self.root, "state", "tasks.json"), "w"))
        open(os.path.join(self.root, "state", "audit.jsonl"), "w").write('{"at":"t","event":"task_created","task":"TASK-0001","by":"genesis"}\n')
        self.state = self.root

    def test_snapshot_counts_are_real(self):
        s = dashboard.snapshot(self.root, self.state)
        self.assertEqual(s["registries"]["inf_total"], 2); self.assertEqual(s["registries"]["pat_total"], 1)
        self.assertEqual(s["registries"]["cap_total"], 3); self.assertEqual(s["registries"]["cap_status"], {"tested": 2, "proposed": 1})
        self.assertEqual(s["harness"]["tasks"], 2); self.assertEqual(s["harness"]["status"], {"verified": 1, "in_progress": 1})
        self.assertEqual(s["harness"]["audit_events"], 1); self.assertTrue(s["registries"]["has_second_brain"])

    def test_generate_writes_html_and_json(self):
        out = os.path.join(self.root, "dash", "mission.html")
        res = dashboard.generate(self.root, self.state, out, usage={"rolling": {"percent": 2}})
        page = open(out).read()
        self.assertIn("AETHERIUS ONE", page); self.assertIn("Mission Control", page)
        self.assertNotIn("<script", page); self.assertNotIn("http://", page); self.assertNotIn("https://", page.replace("https://github.com/jayprophit/Aetherius_One", ""))
        self.assertIn("rolling", page)
        self.assertTrue(os.path.exists(os.path.join(self.root, "dash", "mission.json")))
        j = json.load(open(os.path.join(self.root, "dash", "mission.json")))
        self.assertEqual(j["registries"]["inf_total"], 2)

    def test_missing_state_is_safe(self):
        s = dashboard.snapshot(self.root, os.path.join(self.root, "nope"))
        self.assertEqual(s["harness"]["tasks"], 0)
        out = os.path.join(self.root, "d2.html"); dashboard.generate(self.root, os.path.join(self.root, "nope"), out)
        self.assertIn("no audit events", open(out).read())
