import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import search

class Fake:
    def __init__(self, body, status=200): self.body = body; self.status = status; self.headers = {"Content-Type": "application/json"}
    def read(self, n=-1): return self.body

class TestBrave(unittest.TestCase):
    def test_missing_key_is_honest(self):
        r = search.brave_search("hello", key="")
        self.assertFalse(r["ok"]); self.assertIn("BRAVE_API_KEY", r["error"]); self.assertEqual(r["results"], [])

    def test_search_parses_results_and_sends_key_header(self):
        seen = {}
        def opener(url, key, timeout=15):
            seen["url"] = url; seen["key"] = key
            return 200, {"web": {"results": [{"title": "T1", "url": "https://a", "description": "D1", "age": "1 day"}, {"title": "T2", "url": "https://b"}]}}
        r = search.brave_search("pi agent", count=2, key="k-test", opener=opener)
        self.assertTrue(r["ok"]); self.assertEqual(r["count"], 2); self.assertEqual(r["results"][0]["title"], "T1")
        self.assertIn("q=pi+agent", seen["url"]); self.assertEqual(seen["key"], "k-test")

    def test_empty_query_and_http_error(self):
        self.assertFalse(search.brave_search("", key="k")["ok"])
        def opener(url, key, timeout=15): return 429, {}
        r = search.brave_search("x", key="k", opener=opener)
        self.assertFalse(r["ok"]); self.assertEqual(r["http_status"], 429)

class TestRobots(unittest.TestCase):
    def test_robots_blocks_and_allows(self):
        robots = b"User-agent: *\nDisallow: /private\nAllow: /private/public\nDisallow: /tmp\n"
        op = lambda u: Fake(robots) if "robots.txt" in u else Fake(b"ok")
        self.assertFalse(search.robots_allowed("https://ex.com", "/private/x", opener=op)["allowed"])
        self.assertTrue(search.robots_allowed("https://ex.com", "/private/public/doc", opener=op)["allowed"])
        self.assertTrue(search.robots_allowed("https://ex.com", "/docs/page", opener=op)["allowed"])

    def test_robots_unavailable_fails_closed(self):
        def bad(u): raise RuntimeError("no net")
        r = search.robots_allowed("https://ex.com", "/x", opener=bad)
        self.assertFalse(r["checked"]); self.assertFalse(r["allowed"])
