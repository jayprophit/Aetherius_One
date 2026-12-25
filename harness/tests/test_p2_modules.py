import os, sys, tempfile, unittest, json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import rea, craft, approvals
from harness.store import JsonStore
from harness.tasks import TaskBoard

class TestREA(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "pkg"))
        open(os.path.join(self.root, "README.md"), "w").write("# Demo Tool\nDoes demo things.\n## Usage\n")
        open(os.path.join(self.root, "pkg", "mod.py"), "w").write('"""Module doc."""\nclass Thing: pass\ndef run(): return 1\ndef _private(): return 2\n')
        open(os.path.join(self.root, "data.bin"), "wb").write(b"\x00\x01")
        self.wd = os.path.join(self.root, "work"); os.makedirs(self.wd)

    def test_inspect_is_readonly_and_evidence_tagged(self):
        before = sorted(os.listdir(self.root))
        spec = rea.inspect(self.root)
        self.assertEqual(sorted(os.listdir(self.root)), before)
        self.assertEqual(spec["schema"], "rea.spec/v1")
        self.assertEqual(spec["documentation"]["summary"]["tag"], "VERIFIED")
        self.assertTrue(spec["documentation"]["readme_present"])
        self.assertEqual(spec["inventory"]["languages"].get("Python"), 1)
        mods = {m["path"]: m for m in spec["python"]}
        self.assertIn("run", mods["pkg/mod.py"]["functions"]); self.assertNotIn("_private", mods["pkg/mod.py"]["functions"])
        self.assertEqual(mods["pkg/mod.py"]["tag"], "VERIFIED"); self.assertTrue(spec["unknown"])

    def test_write_spec_markdown_and_json(self):
        md = os.path.join(self.root, "spec.md"); js = os.path.join(self.root, "spec.json")
        spec = rea.write_spec(self.root, md, js)
        text = open(md).read()
        self.assertIn("REA spec — ", text); self.assertIn("Does demo things.", text); self.assertIn("VERIFIED", text); self.assertIn("INFERRED", text)
        self.assertEqual(json.load(open(js))["schema"], "rea.spec/v1")

    def test_missing_dir_raises(self):
        with self.assertRaises(FileNotFoundError): rea.inspect(os.path.join(self.root, "nope"))

class TestCraft(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.board = TaskBoard(self.root)
        self.spec = {"target": "demo", "inventory": {"languages": {"Python": 2}}, "languages": {"Python": 2}}

    def test_plan_creates_parent_and_steps_with_criteria(self):
        plan = craft.plan_from_spec(self.board, self.spec)
        self.assertTrue(plan["parent"].startswith("TASK-")); self.assertEqual(len(plan["steps"]), 5)
        parent = self.board.get(plan["parent"])
        self.assertTrue(any("original clean-room" in a for a in parent["acceptance"]))
        self.assertTrue(all(self.board.get(s)["status"] == "queued" for s in plan["steps"]))
        self.assertTrue(any("do not copy" in r for r in plan["clean_room_rules"]))

    def test_plan_is_idempotent(self):
        p1 = craft.plan_from_spec(self.board, self.spec); p2 = craft.plan_from_spec(self.board, self.spec)
        self.assertEqual(p1["parent"], p2["parent"]); self.assertEqual(p1["steps"], p2["steps"])
        self.assertEqual(len(self.board.list()), 6)

class TestApprovals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.aps = approvals.Approvals(self.root)

    def test_request_then_owner_approves_then_consume_once(self):
        r = self.aps.request("genesis", "git_push", task="TASK-0001", reason="publish"); self.assertEqual(r["state"], "pending")
        with self.assertRaises(approvals.ApprovalError): self.aps.decide(r["id"], by="genesis", approve=True)
        d = self.aps.decide(r["id"], by="owner", approve=True); self.assertEqual(d["state"], "approved")
        self.assertTrue(self.aps.consume(r["id"], "genesis", "git_push", task="TASK-0001"))
        self.assertFalse(self.aps.consume(r["id"], "genesis", "git_push", task="TASK-0001"))  # single use

    def test_denied_never_consumes_and_wrong_action_rejected(self):
        r = self.aps.request("genesis", "send_message"); self.aps.decide(r["id"], by="owner", approve=False)
        self.assertFalse(self.aps.consume(r["id"], "genesis", "send_message"))
        r2 = self.aps.request("genesis", "git_push"); self.aps.decide(r2["id"], by="owner", approve=True)
        self.assertFalse(self.aps.consume(r2["id"], "engineer", "git_push"))
        self.assertFalse(self.aps.consume(r2["id"], "genesis", "spend_money"))

    def test_pending_listing_and_double_decide_refused(self):
        a = self.aps.request("genesis", "git_push"); b = self.aps.request("engineer", "git_push")
        self.assertEqual(len(self.aps.pending()), 2)
        self.aps.decide(a["id"], "owner", True)
        with self.assertRaises(approvals.ApprovalError): self.aps.decide(a["id"], "owner", False)
        self.assertEqual([x["id"] for x in self.aps.pending()], [b["id"]])
