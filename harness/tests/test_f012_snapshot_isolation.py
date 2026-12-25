import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness.workers import WorkerRegistry, WorkerStateError


class TestF012SnapshotIsolation(unittest.TestCase):
    """Deterministic regression for G19-F012 (hardened per TQ-001..008)."""

    def _registry(self):
        td = tempfile.TemporaryDirectory(prefix="f012-")
        self.addCleanup(td.cleanup)
        r = WorkerRegistry(td.name)
        r._d["jobs"]["JOB-0001"] = {"id": "JOB-0001", "status": "queued", "attempts": 0}
        r._save()
        return r

    def _read_persisted(self, r):
        with open(r.store._path(r.DOC), encoding="utf-8") as fh:
            return json.load(fh)["jobs"]["JOB-0001"]

    def _run(self, reader):
        r = self._registry()
        started = threading.Event()
        go = threading.Event()
        state = {"timeout": False}
        orig = WorkerRegistry._transition_locked

        def paused(self, job, to, actor, reason=None, **kw):
            if to == "leased":
                started.set()
                if not go.wait(10):
                    state["timeout"] = True
            return orig(self, job, to, actor, reason=reason, **kw)

        first = {}
        second = {}

        def claim():
            try:
                first["job"] = r.lease("JOB-0001", "w1")
            except Exception as e:  # recorded, the test asserts on it below
                first["error"] = e

        th = threading.Thread(target=claim)
        with mock.patch.object(WorkerRegistry, "_transition_locked", paused):
            th.start()
            try:
                self.assertTrue(started.wait(10), "writer never reached the paused point")
                if reader == "get":
                    r.get("JOB-0001")
                else:
                    r.list()
                self.assertFalse(state["timeout"], "writer timed out waiting for release")
            finally:
                go.set()
                th.join(10)
                self.assertFalse(th.is_alive(), "writer thread did not terminate")
        self.assertNotIn("error", first)
        after_first = self._read_persisted(r)
        self.assertEqual(after_first["status"], "leased")
        self.assertEqual(after_first["attempts"], 1)
        try:
            second["job"] = r.lease("JOB-0001", "w2")
        except Exception as e:
            second["error"] = e
        self.assertIsInstance(second.get("error"), WorkerStateError, "second claimant must get WorkerStateError")
        self.assertNotIn("job", second)
        after_second = self._read_persisted(r)
        self.assertEqual(after_second, after_first, "rejected claim must not alter persisted state")
        self.assertEqual(after_second["lease"]["id"], first["job"]["lease"]["id"])
        self.assertEqual(after_second["worker_id"], "w1")

    def test_get_reader_does_not_break_locked_transaction(self):
        self._run("get")

    def test_list_reader_does_not_break_locked_transaction(self):
        self._run("list")


if __name__ == "__main__":
    unittest.main()
