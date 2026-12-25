import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from web import app


class TestWebApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.dd = os.path.join(self.root, "dashboard")
        os.makedirs(self.dd)
        open(os.path.join(self.dd, "mission.html"), "w").write("<html>MC</html>")
        json.dump({"generated_at": "2026-12-19T00:00:00Z"}, open(os.path.join(self.dd, "mission.json"), "w"))

    def test_get_routes(self):
        st, ct, body = app.route("GET", "/", self.root)
        self.assertEqual(st, 200)
        self.assertIn("text/html", ct)
        self.assertIn("MC", body)
        st, ct, body = app.route("GET", "/api/snapshot.json", self.root)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["generated_at"], "2026-12-19T00:00:00Z")
        st, ct, body = app.route("GET", "/api/health", self.root)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_read_only_and_404(self):
        st, ct, body = app.route("POST", "/api/snapshot.json", self.root)
        self.assertEqual(st, 405)
        self.assertTrue(json.loads(body)["readOnly"])
        st, _, _ = app.route("GET", "/nope", self.root)
        self.assertEqual(st, 404)

    def test_missing_snapshot_is_honest(self):
        empty = tempfile.TemporaryDirectory().name
        st, _, body = app.route("GET", "/", empty)
        self.assertEqual(st, 503)
        self.assertIn("not been generated", body)
        st, _, body = app.route("GET", "/api/health", empty)
        self.assertEqual(json.loads(body)["status"], "no-snapshot")
