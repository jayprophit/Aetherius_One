import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import research
from harness.tasks import TaskBoard

class TestResearch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.board = TaskBoard(self.root)

    def test_happy_path_writes_evidence_note_and_task(self):
        s = lambda q: {"ok": True, "count": 1, "results": [{"title": "T", "url": "https://ex.org/a", "description": "d"}]}
        rbt = lambda b, p: {"checked": True, "allowed": True}
        ft = lambda u: {"ok": True, "http_status": 200, "title": "T", "chars": 42, "text": "hello world", "injection_markers": []}
        note = research.run_research("test topic", os.path.join(self.root, "notes"), board=self.board, search_fn=s, robots_fn=rbt, fetch_fn=ft, founder="genesis")
        text = open(note["note_path"]).read()
        self.assertIn("VERIFIED (fetched HTTP 200", text); self.assertIn("REPORTED", text); self.assertIn("hello world", text)
        self.assertTrue(note["task_id"].startswith("TASK-")); self.assertEqual(self.board.get(note["task_id"])["status"], "queued")

    def test_search_failure_marks_failed_and_robots_blocked_unknown(self):
        bad = lambda q: {"ok": False, "error": "BRAVE_API_KEY not configured", "results": []}
        n1 = research.run_research("x topic", os.path.join(self.root, "notes"), search_fn=bad)
        self.assertIn("FAILED: BRAVE_API_KEY", open(n1["note_path"]).read())
        s = lambda q: {"ok": True, "count": 1, "results": [{"title": "T", "url": "https://ex.org/private/x", "description": "d"}]}
        rbt = lambda b, p: {"checked": True, "allowed": False}
        ft = lambda u: (_ for _ in ()).throw(AssertionError("fetch must not run when robots disallow"))
        n2 = research.run_research("blocked", os.path.join(self.root, "notes"), search_fn=s, robots_fn=rbt, fetch_fn=ft)
        self.assertIn("robots permission not established", open(n2["note_path"]).read())

    def test_owner_supplied_urls_work_without_search_key(self):
        def no_search(q): raise AssertionError("search must not be called when urls given")
        ft = lambda u: {"ok": True, "http_status": 200, "title": "T", "chars": 10, "text": "page text", "injection_markers": []}
        rbt = lambda b, p: {"checked": True, "allowed": True}
        n = research.run_research("owner topic", os.path.join(self.root, "notes"), search_fn=no_search, robots_fn=rbt, fetch_fn=ft, urls=["https://ex.org/page"])
        txt = open(n["note_path"]).read()
        self.assertIn("owner-supplied URLs", txt); self.assertIn("VERIFIED (fetched HTTP 200", txt); self.assertIn("page text", txt)
