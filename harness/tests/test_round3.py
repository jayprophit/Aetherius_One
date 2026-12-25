"""Round 3 regression tests: stale verification invalidation, atomic approvals across manager
instances, lossless pagination under item/page limits and callback failures."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, pagination
from harness.tasks import TaskBoard, VerificationError, TaskError

REV = "rev-abc123"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.board = TaskBoard(self.root)
        self.ev = os.path.join(self.root, "evidence.txt")
        open(self.ev, "w").write("v1\n")

    def task_verified(self):
        t = self.board.create("x", acceptance=["c1", "c2"])
        tid = t["id"]
        self.board.start(tid)
        self.board.submit_evidence(tid, [self.ev])
        self.board.verify(tid, "reviewer", [self.ev], source_revision=REV)
        return tid


class TestStaleVerification(Base):
    def test_resubmitting_evidence_invalidates_prior_verification(self):
        tid = self.task_verified()
        self.assertEqual(self.board.get(tid)["verified_by"], "reviewer")
        ev2 = os.path.join(self.root, "extra.txt"); open(ev2, "w").write("v2\n")
        self.board.submit_evidence(tid, [self.ev, ev2])
        t = self.board.get(tid)
        self.assertIsNone(t["verified_by"])            # verification invalidated
        with self.assertRaises(VerificationError):
            self.board.complete(tid)
        # re-verified against the NEW manifest it can complete
        self.board.verify(tid, "reviewer", [self.ev, ev2], source_revision=REV)
        self.assertEqual(self.board.complete(tid)["status"], "verified")

    def test_replaced_evidence_invalidates(self):
        tid = self.task_verified()
        ev2 = os.path.join(self.root, "replacement.txt"); open(ev2, "w").write("different\n")
        self.board.submit_evidence(tid, [ev2])   # replaces manifest
        with self.assertRaises(VerificationError):
            self.board.complete(tid)

    def test_acceptance_change_invalidates_verification(self):
        tid = self.task_verified()
        self.board.set_acceptance(tid, ["c1", "c2", "c3"])
        self.assertIsNone(self.board.get(tid)["verified_by"])
        with self.assertRaises(VerificationError):
            self.board.complete(tid)

    def test_source_revision_change_invalidates_verification(self):
        tid = self.task_verified()
        self.board.set_source_revision(tid, "rev-OTHER")
        with self.assertRaises(VerificationError):
            self.board.complete(tid)

    def test_verify_requires_source_revision(self):
        t = self.board.create("x"); self.board.start(t["id"]); self.board.submit_evidence(t["id"], [self.ev])
        with self.assertRaises(VerificationError):
            self.board.verify(t["id"], "reviewer", [self.ev])   # no revision anywhere
        self.assertTrue(self.board.verify(t["id"], "reviewer", [self.ev], source_revision=REV)["verification"]["source_revision"] == REV)

    def test_verification_binds_exact_hashes_acceptance_revision_and_snapshot(self):
        tid = self.task_verified()
        v = self.board.get(tid)["verification"]
        self.assertEqual(v["acceptance_snapshot"], ["c1", "c2"])   # independently meaningful expected value
        self.assertEqual(v["source_revision"], REV)
        self.assertEqual(len(v["evidence_hashes"]), 1)
        self.assertTrue(v["rechecked"][0]["path"] == "evidence.txt")

    def test_unvalidated_state_import_rejected(self):
        bad = os.path.join(self.root, "bad.json")
        open(bad, "w").write('{"tasks": {"TASK-0001": {"id": "WRONG", "status": "verified", "evidence": []}}}')
        with self.assertRaises(TaskError):
            self.board.import_state(bad)
        bad2 = os.path.join(self.root, "bad2.json")
        open(bad2, "w").write('{"tasks": {"TASK-0001": {"id": "TASK-0001", "status": "made-up", "evidence": []}}}')
        with self.assertRaises(TaskError):
            self.board.import_state(bad2)


class TestAtomicApprovals(Base):
    def test_two_manager_instances_cannot_both_consume(self):
        a = approvals.Approvals(self.root)
        b = approvals.Approvals(self.root)   # stale second instance (loaded before decision)
        r = a.request("genesis", "git_push", task="TASK-0001")
        a.decide(r["id"], by="owner", approve=True)
        first = a.consume(r["id"], "genesis", "git_push", task="TASK-0001")
        second = b.consume(r["id"], "genesis", "git_push", task="TASK-0001")
        self.assertEqual([first, second].count(True), 1)
        self.assertEqual(sorted([first, second]), [False, True])

    def test_concurrent_threads_only_one_consumes(self):
        import threading
        r = approvals.Approvals(self.root).request("genesis", "spend_money", task="T1", uses=1)
        approvals.Approvals(self.root).decide(r["id"], by="owner", approve=True)
        wins = []
        def worker():
            m = approvals.Approvals(self.root)
            wins.append(m.consume(r["id"], "genesis", "spend_money", task="T1"))
        ts = [threading.Thread(target=worker) for _ in range(4)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(wins.count(True), 1)


class TestLosslessPagination(Base):
    def pages(self):
        return {None: {"items": [{"id": "1"}, {"id": "2"}, {"id": "3"}], "next": "p2"},
                "p2": {"items": [{"id": "4"}], "next": None}}

    def test_item_limit_then_restart_preserves_item3(self):
        sp = os.path.join(self.root, "pg.json")
        processed = []
        p = pagination.Paginator(sp)
        s1 = p.run(lambda c: self.pages()[c], max_pages=10, max_items=2, on_item=lambda it: processed.append(it["id"]))
        self.assertEqual(processed, ["1", "2"]); self.assertEqual(s1["pending"], 1)   # item 3 retained, not lost
        p2 = pagination.Paginator(sp)      # restart from disk
        s2 = p2.run(lambda c: self.pages()[c], max_pages=10, max_items=10, on_item=lambda it: processed.append(it["id"]))
        self.assertEqual(processed, ["1", "2", "3", "4"])
        self.assertEqual([i["id"] for i in p2.items], ["1", "2", "3", "4"])
        self.assertTrue(s2["done"]); self.assertEqual(s2["pending"], 0)

    def test_page_limit_is_lossless_on_resume(self):
        sp = os.path.join(self.root, "pg.json")
        p = pagination.Paginator(sp)
        s1 = p.run(lambda c: self.pages()[c], max_pages=1)
        self.assertEqual([i["id"] for i in p.items], ["1", "2", "3"]); self.assertFalse(s1["done"])
        p2 = pagination.Paginator(sp)
        s2 = p2.run(lambda c: self.pages()[c], max_pages=5)
        self.assertEqual([i["id"] for i in p2.items], ["1", "2", "3", "4"]); self.assertTrue(s2["done"])

    def test_callback_failure_does_not_mark_item_processed(self):
        sp = os.path.join(self.root, "pg.json")
        processed = []
        fail = {"on": True}
        def on_item(it):
            if fail["on"] and it["id"] == "2":
                raise RuntimeError("downstream processing failed")
            processed.append(it["id"])
        p = pagination.Paginator(sp)
        s1 = p.run(lambda c: self.pages()[c], max_pages=5, on_item=on_item, retry_failed_callbacks=True)
        self.assertEqual(processed, ["1"])                 # item 2 callback did NOT succeed
        self.assertNotIn("2", p.seen)                      # not marked seen before success
        self.assertEqual([i["id"] for i in p.items], ["1"])
        self.assertEqual(s1["pending"], 2)                 # 2 and 3 retained
        fail["on"] = False
        p2 = pagination.Paginator(sp)
        s2 = p2.run(lambda c: self.pages()[c], max_pages=5, on_item=on_item, retry_failed_callbacks=True)
        self.assertEqual(processed, ["1", "2", "3", "4"])
        self.assertEqual([i["id"] for i in p2.items], ["1", "2", "3", "4"])

    def test_duplicate_items_not_processed_twice(self):
        pages = {None: {"items": [{"id": "a"}, {"id": "a"}], "next": "p2"}, "p2": {"items": [{"id": "a"}, {"id": "b"}], "next": None}}
        processed = []
        p = pagination.Paginator()
        p.run(lambda c: pages[c], max_pages=5, on_item=lambda it: processed.append(it["id"]))
        self.assertEqual(processed, ["a", "b"]); self.assertEqual([i["id"] for i in p.items], ["a", "b"])
