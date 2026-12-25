import json, os, tempfile, unittest
from harness.ide import IDEView
from harness.engineering_tools import ToolError
from web import app as webapp

class TestIDESurface(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "src"))
        open(os.path.join(self.root, "src", "main.py"), "w").write("def hello():\n    return 'world'\n")
        open(os.path.join(self.root, ".env"), "w").write("SECRET=no\n")
        os.makedirs(os.path.join(self.root, ".git")); open(os.path.join(self.root, ".git", "config"), "w").write("x")
        self.st = os.path.join(self.root, ".state"); os.makedirs(self.st)

    def tearDown(self): self.tmp.cleanup()

    def test_tree_read_search_and_private_filter(self):
        v = IDEView(self.root)
        t = v.tree(); names = [e["name"] for e in t["entries"]]
        self.assertIn("src", names); self.assertNotIn(".env", names); self.assertNotIn(".git", names)
        r = v.read_file("src/main.py")
        self.assertIn("def hello", r["content"]); self.assertFalse(r["editable"]); self.assertTrue(r["sha256"].startswith("sha256:"))
        self.assertEqual(len(v.search("hello")["results"]), 1)
        with self.assertRaises(ToolError): v.read_file("../outside")
        with self.assertRaises(ToolError): v.read_file(".env")

    def test_sensitive_content_and_symlink_components_fail_closed(self):
        open(os.path.join(self.root, "src", "config.py"), "w").write('api_key = "abcdefghijklmnop1234"\n')
        v = IDEView(self.root)
        with self.assertRaises(ToolError): v.read_file("src/config.py")
        self.assertEqual(v.search("api_key")["results"], [])
        outside = tempfile.TemporaryDirectory(); trem = self.tmp
        open(os.path.join(outside.name, "outside.py"), "w").write("secret data\n")
        os.symlink(outside.name, os.path.join(self.root, "linked"))
        try:
            with self.assertRaises(ToolError): v.read_file("linked/outside.py")
            with self.assertRaises(ToolError): v.tree("linked")
        finally:
            outside.cleanup()

    def test_single_snapshot_digest_matches_content(self):
        import hashlib
        v = IDEView(self.root)
        r = v.read_file("src/main.py")
        raw = open(os.path.join(self.root, "src", "main.py"), "rb").read()
        self.assertEqual(r["bytes"], len(raw))
        self.assertEqual(r["sha256"], "sha256:" + hashlib.sha256(raw).hexdigest())
        self.assertEqual(r["content"].encode("utf-8"), raw)

    def test_control_plane_navigation_preserved_in_ide_page(self):
        st, _, body = webapp.route("GET", "/app", self.st, workspace_root=self.root)
        self.assertEqual(st, 200)
        for label in ("Snapshot", "Tasks", "Projects", "Workflows", "Workers", "Requirements"):
            self.assertIn(label, body)
        self.assertIn("/api/snapshot.json", body)
        self.assertIn("/api/ide/capabilities", body)

    def test_web_routes_functional_and_read_only(self):
        st, ct, body = webapp.route("GET", "/api/ide/capabilities", self.st, workspace_root=self.root)
        self.assertEqual(st, 200); cap = json.loads(body)
        self.assertEqual(cap["explorer"]["status"], "available")
        self.assertEqual(cap["editor"]["status"], "read-only-viewer")
        self.assertEqual(cap["terminal"]["status"], "unavailable")
        st, _, body = webapp.route("GET", "/api/ide/file?path=src/main.py", self.st, workspace_root=self.root)
        self.assertEqual(st, 200); self.assertIn("return 'world'", json.loads(body)["content"])
        st, _, body = webapp.route("GET", "/api/ide/search?q=world", self.st, workspace_root=self.root)
        self.assertEqual(st, 200); self.assertEqual(len(json.loads(body)["results"]), 1)
        st, _, _ = webapp.route("POST", "/api/ide/file?path=src/main.py", self.st, workspace_root=self.root)
        self.assertEqual(st, 405)
        st, _, _ = webapp.route("GET", "/api/ide/file?path=.env", self.st, workspace_root=self.root)
        self.assertEqual(st, 400)
        st, _, _ = webapp.route("GET", "/api/ide/file", self.st, workspace_root=None)
        self.assertEqual(st, 503)

if __name__ == "__main__": unittest.main()
