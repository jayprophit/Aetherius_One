import os, sys, tempfile, unittest, json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import kbindex, pagination, skills

class TestKB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "docs")); os.makedirs(os.path.join(self.root, "second-brain"))
        open(os.path.join(self.root, "docs", "a.md"), "w").write("# Gateway\nRoutes requests to OpenCode Go first.\n")
        open(os.path.join(self.root, "second-brain", "b.txt"), "w").write("The quick brown fox jumps.\n")
        open(os.path.join(self.root, "bin.dat"), "wb").write(b"\x00\x01junk")
        self.db = os.path.join(self.root, "kb.db")

    def test_build_index_and_search(self):
        r = kbindex.build(self.root, self.db)
        self.assertEqual(r["indexed"], 2)
        hits = kbindex.search(self.db, "OpenCode")
        self.assertEqual(len(hits), 1); self.assertEqual(hits[0]["path"], "docs/a.md"); self.assertIn("[OpenCode]", hits[0]["snippet"])
        self.assertEqual(kbindex.stats(self.db)["documents"], 2)

    def test_markdown_heading_is_title(self):
        kbindex.build(self.root, self.db)
        hits = kbindex.search(self.db, "requests")
        self.assertEqual(hits[0]["title"], "Gateway")

    def test_bad_query_raises_and_empty_raises(self):
        kbindex.build(self.root, self.db)
        with self.assertRaises(kbindex.KBError): kbindex.search(self.db, "")
        with self.assertRaises(kbindex.KBError): kbindex.search(self.db, "AND (")

class TestPagination(unittest.TestCase):
    def pages(self):
        return {
            None: {"items": [{"id": "a"}, {"id": "b"}], "next": "p2"},
            "p2": {"items": [{"id": "b"}, {"id": "c"}], "next": "p3"},
            "p3": {"items": [{"id": "d"}], "next": None},
        }

    def test_multi_page_dedupe_and_done(self):
        p = pagination.Paginator(); s = p.run(lambda cur: self.pages()[cur], max_pages=10, max_items=100)
        self.assertEqual([i["id"] for i in p.items], ["a", "b", "c", "d"]); self.assertTrue(s["done"]); self.assertEqual(s["pages"], 3)

    def test_item_cap_stops_with_successor_cursor(self):
        p = pagination.Paginator(); s = p.run(lambda cur: self.pages()[cur], max_pages=10, max_items=3)
        self.assertEqual(s["items"], 3); self.assertFalse(s["done"]); self.assertEqual(s["stopped_on"], "cap"); self.assertIsNotNone(s["cursor"])

    def test_error_receipt_and_resume_without_duplicates(self):
        tmp = tempfile.TemporaryDirectory(); sp = os.path.join(tmp.name, "pg.json")
        state = {"fail": True}
        def fetch(cur):
            if cur == "p2" and state["fail"]: raise RuntimeError("network down")
            return self.pages()[cur]
        p = pagination.Paginator(sp); s = p.run(fetch, max_pages=10)
        self.assertEqual(s["stopped_on"], "error"); self.assertIn("network down", s["error"]["message"])
        p2 = pagination.Paginator(sp)  # reload from disk
        self.assertEqual(p2.cursor, "p2"); self.assertEqual([i["id"] for i in p2.items], ["a", "b"])
        state["fail"] = False
        s2 = p2.run(fetch, max_pages=10)
        self.assertEqual([i["id"] for i in p2.items], ["a", "b", "c", "d"]); self.assertTrue(s2["done"]); self.assertIsNone(s2["error"])

class TestSkills(unittest.TestCase):
    def mk(self, root, name, desc="Does a thing", perms=None, body="Do it."):
        d = os.path.join(root, name); os.makedirs(d)
        open(os.path.join(d, "SKILL.md"), "w").write("---\nname: %s\ndescription: %s\n---\n%s\n" % (name, desc, body))
        if perms is not None: json.dump(perms, open(os.path.join(d, "permissions.json"), "w"))
        return d

    def test_discover_valid_and_invalid(self):
        tmp = tempfile.TemporaryDirectory(); r = tmp.name
        self.mk(r, "good-skill"); self.mk(r, "Bad_Name"); self.mk(r, "nodesc", desc="")
        out = skills.discover(r)
        self.assertEqual([v["name"] for v in out["valid"]], ["good-skill"])
        errs = {x["folder"]: x["error"] for x in out["invalid"]}
        self.assertIn("Bad_Name", errs); self.assertIn("nodesc", errs)

    def test_unrestricted_permission_rejected(self):
        tmp = tempfile.TemporaryDirectory(); r = tmp.name
        self.mk(r, "risky", perms={"filesystem": "unrestricted"})
        out = skills.discover(r); self.assertEqual(out["valid"], []); self.assertIn("forbidden permission", out["invalid"][0]["error"])

    def test_declared_permissions_kept_and_frontmatter_parsed(self):
        tmp = tempfile.TemporaryDirectory(); d = self.mk(tmp.name, "safe", perms={"filesystem": "workspace-only"})
        s = skills.load_skill(d); self.assertEqual(s["permissions"], {"filesystem": "workspace-only"}); self.assertEqual(s["description"], "Does a thing")
