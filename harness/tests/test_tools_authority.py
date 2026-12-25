import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import engineering_tools, projects
from harness.requirements_authority import RequirementsAuthority, AuthorityError

class TestEngineeringTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name
        os.makedirs(os.path.join(self.ws, "sub"))
        open(os.path.join(self.ws, "a.py"), "w").write("print('hello')\n")
    def test_path_confinement_and_operations(self):
        t = engineering_tools.WorkspaceTools(self.ws)
        self.assertEqual(t.list_dir({"path": "."})[0]["name"], "a.py")
        self.assertIn("hello", t.read_file({"path": "a.py"}))
        self.assertTrue(t.search_text({"query": "hello"}))
        r = t.write_file({"path": "sub/b.txt", "content": "x\n"})
        self.assertTrue(r["changed"])
        p = t.apply_patch({"path": "sub/b.txt", "find": "x", "replace": "y"})
        self.assertIn("-x", p["diff"]); self.assertIn("+y", p["diff"])
        for bad in ("../x", "/etc/passwd", "sub/../../x"):
            with self.assertRaises(engineering_tools.ToolError):
                t.read_file({"path": bad})
        with self.assertRaises(engineering_tools.ToolError):
            t.run_tests({"target": "../outside"})
        sb = t.sandbox()
        self.assertEqual(sb.call("read_file", {"path": "a.py"}).strip(), "print('hello')")
        with self.assertRaises(Exception):
            sb.call("write_file", {"path": "../escape", "content": "x"})

class TestRequirementsAuthority(unittest.TestCase):
    def test_reserve_settle_emergency_stop(self):
        with tempfile.TemporaryDirectory() as td:
            st = os.path.join(td, "state"); os.makedirs(st)
            projects.ProjectRegistry(st).register({"id": "PROJ-AUTH", "name": "auth", "access_mode": "local-synthetic", "pending_verification": False})
            from harness.tasks import TaskBoard
            task = TaskBoard(st).create("auth task")
            a = RequirementsAuthority(st)
            rid = a.reserve("PROJ-AUTH", task["id"], estimate=10)
            res = a.settle(rid, 4)
            self.assertEqual(a.status()["usage"]["global"], 4)
            with self.assertRaises(AuthorityError):
                a.settle(rid, 1)
            rid2 = a.reserve("PROJ-AUTH", task["id"], estimate=5)
            a.budget.emergency_stop("test")
            with self.assertRaises(AuthorityError):
                a.reserve("PROJ-AUTH", task["id"], estimate=1)

if __name__ == "__main__":
    unittest.main()
