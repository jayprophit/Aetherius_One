import os, sys, json, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import jarvis

class TestJarvis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "registry"))
        open(os.path.join(self.root, "registry", "INFRASTRUCTURE.yaml"), "w").write("  - id: INF-001\n    name: a\n")
        open(os.path.join(self.root, "registry", "PATENTS.yaml"), "w").write("  - {id: PAT-001}\n")
        open(os.path.join(self.root, "registry", "CAPABILITIES.yaml"), "w").write("capabilities:\n  - capability_id: CAP-1\n    status: tested\n")
        os.makedirs(os.path.join(self.root, "state"))
        json.dump({"tasks": {"TASK-0001": {"id": "TASK-0001", "status": "verified", "title": "Compute 17*23"}}}, open(os.path.join(self.root, "state", "tasks.json"), "w"))

    def test_parse_intents(self):
        self.assertEqual(jarvis.parse("status"), "status"); self.assertEqual(jarvis.parse("show tasks"), "tasks")
        self.assertEqual(jarvis.parse("task TASK-0001"), "task"); self.assertEqual(jarvis.parse("route free"), "route")
        self.assertEqual(jarvis.parse("help"), "help"); self.assertEqual(jarvis.parse("make me a sandwich"), "unknown")

    def test_status_reply_has_real_counts(self):
        r = jarvis.handle("status", self.root, self.root)
        self.assertEqual(r["intent"], "status"); self.assertIn("1 requirement IDs", r["reply"]); self.assertIn("1 harness task", r["reply"])

    def test_tasks_and_task_lookup(self):
        r = jarvis.handle("tasks", self.root, self.root); self.assertIn("TASK-0001", r["reply"]); self.assertEqual(len(r["tasks"]), 1)
        r2 = jarvis.handle("task TASK-0001", self.root, self.root); self.assertEqual(r2["task"]["status"], "verified")
        self.assertIn("No such task", jarvis.handle("task TASK-9999", self.root, self.root)["reply"])

    def test_route_free_skips_subscription(self):
        r = jarvis.handle("route free", self.root, self.root)
        self.assertEqual(r["tier"], "free"); self.assertTrue(r["candidates"]); self.assertEqual(r["candidates"][0]["provider"], "openrouter-free")

    def test_unknown_is_honest(self):
        r = jarvis.handle("dance for me", self.root, self.root); self.assertEqual(r["intent"], "unknown"); self.assertIn("did not recognise", r["reply"])
