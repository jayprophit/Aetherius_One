import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import dashboard, live


def mock_fetch(url):
    if "opencode.ai" in url:
        return 200, {"data": [{"id": "deepseek-v4.1-flash"}, {"id": "deepseek-v4-pro"}, {"id": "kimi-k3"}]}
    if "openrouter.ai" in url:
        return 200, {"data": [{"id": "a/x:free"}, {"id": "b/y"}, {"id": "c/z:free"}]}
    return 200, {"login": "jayprophit", "public_repos": 613, "followers": 4}


class TestLive(unittest.TestCase):
    def test_collect_extracts_counts_and_status(self):
        out = live.collect(fetcher=mock_fetch)
        self.assertTrue(out["all_ok"])
        s = out["sources"]
        self.assertEqual(s["opencode_go_models"]["models"], 3)
        self.assertIn("deepseek-v4.1-flash", s["opencode_go_models"]["deepseek"])
        self.assertEqual(s["openrouter_models"]["free_models"], 2)
        self.assertEqual(s["github_user"]["public_repos"], 613)
        for v in s.values():
            self.assertEqual(v["http_status"], 200)
            self.assertIn("ms", v)

    def test_failures_are_recorded_not_faked(self):
        def bad(url):
            if "github" in url:
                raise RuntimeError("boom")
            return 503, {}

        out = live.collect(fetcher=bad)
        self.assertFalse(out["all_ok"])
        self.assertIn("boom", out["sources"]["github_user"]["error"])
        self.assertIsNone(out["sources"]["github_user"]["http_status"])
        self.assertNotIn("models", out["sources"]["openrouter_models"])  # 503 must not invent counts

    def test_dashboard_renders_live_rows_and_errors(self):
        tmp = tempfile.TemporaryDirectory()
        root = tmp.name
        os.makedirs(os.path.join(root, "registry"))
        out = os.path.join(root, "m.html")
        lv = {"collected_at": "t", "sources": {
            "opencode_go_models": {"ok": True, "http_status": 200, "ms": 120, "models": 3},
            "x": {"ok": False, "error": "boom"},
        }}
        dashboard.generate(root, root, out, live=lv)
        page = open(out).read()
        self.assertIn("Live public sources", page)
        self.assertIn("opencode_go_models", page)
        self.assertIn("120 ms", page)
        self.assertIn("ERROR: boom", page)
