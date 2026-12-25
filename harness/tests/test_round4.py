"""Round 4 regression tests — the failure cases independently reproduced by Kai after Round 3."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, pagination, web
from harness.tasks import TaskBoard, TaskError, VerificationError, EvidenceError

REV = "git:deadbeef"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.board = TaskBoard(self.root)
        self.ev = os.path.join(self.root, "evidence.txt")
        open(self.ev, "w").write("same-bytes\n")

    def verified(self, acceptance=("c1",)):
        t = self.board.create("x", acceptance=list(acceptance))
        tid = t["id"]
        self.board.start(tid); self.board.submit_evidence(tid, [self.ev])
        self.board.verify(tid, "reviewer", [self.ev], source_revision=REV)
        return tid


class TestA1Verification(Base):
    def test_A1_1_acceptance_change_after_completion_reopens_task(self):
        tid = self.verified()
        self.assertEqual(self.board.complete(tid)["status"], "verified")
        self.board.set_acceptance(tid, ["c1", "c2"])
        t = self.board.get(tid)
        self.assertEqual(t["status"], "awaiting_evidence")          # not silently left verified
        self.assertIsNone(t["verified_by"])
        self.assertTrue(t.get("review_history"))                      # prior findings preserved
        with self.assertRaises(VerificationError):
            self.board.complete(tid)

    def test_A1_2_same_bytes_at_different_path_is_not_the_reviewed_evidence(self):
        tid = self.verified()
        same = os.path.join(self.root, "copy.txt")
        open(same, "w").write("same-bytes\n")
        t = self.board.create("y", acceptance=["c"])
        self.board.start(t["id"]); self.board.submit_evidence(t["id"], [self.ev])
        with self.assertRaises(VerificationError):
            self.board.verify(t["id"], "reviewer", [same], source_revision=REV)  # identical bytes, wrong path
        self.board.verify(t["id"], "reviewer", [self.ev], source_revision=REV)
        self.assertEqual(self.board.complete(t["id"])["status"], "verified")

    def test_A1_3_import_cannot_establish_trusted_completion(self):
        tid = self.verified()
        self.board.complete(tid)
        export = os.path.join(self.root, "state.json")
        self.board.export_state(export)
        other_root = os.path.join(self.root, "other")
        other = TaskBoard(other_root)
        other.import_state(export)
        t = other.get(tid)
        self.assertNotEqual(t["status"], "verified")                  # fabricated completion demoted
        self.assertIsNone(t["verified_by"])
        self.assertNotIn("verification", t)
        self.assertTrue(t.get("review_history"))

    def test_A1_4_stale_verify_cannot_overwrite_newer_acceptance(self):
        t = self.board.create("z", acceptance=["old"]); tid = t["id"]
        self.board.start(tid); self.board.submit_evidence(tid, [self.ev])
        # interleave: acceptance changes BEFORE verify runs (stale view in a second board instance)
        stale_board = TaskBoard(self.root)
        self.board.set_acceptance(tid, ["new-criteria"])
        stale_board.verify(tid, "reviewer", [self.ev], source_revision=REV)   # reloads under lock -> sees NEW criteria
        fresh = TaskBoard(self.root)
        v = fresh.get(tid)["verification"]
        self.assertEqual(v["acceptance_snapshot"], ["new-criteria"])
        self.assertEqual(fresh.get(tid)["acceptance"], ["new-criteria"])

    def test_stale_verified_task_rejected_on_access(self):
        tid = self.verified()
        self.board.complete(tid)
        os.remove(self.ev)                                            # tamper after completion
        with self.assertRaises(EvidenceError):
            self.board.get(tid)


class TestA2Approvals(Base):
    def test_stale_request_cannot_restore_consumed_grant(self):
        a = approvals.Approvals(self.root)
        b = approvals.Approvals(self.root)          # stale manager B
        r = a.request("genesis", "git_push", task="T1")
        a.decide(r["id"], by="owner", approve=True)
        self.assertTrue(a.consume(r["id"], "genesis", "git_push", task="T1"))
        # stale manager B issues a NEW request (was the restore vector) and must see consumed state
        r2 = b.request("genesis", "git_push", task="T2")
        self.assertNotEqual(r2["id"], r["id"])
        self.assertFalse(b.consume(r["id"], "genesis", "git_push", task="T1"))   # B reloaded -> still consumed
        fresh = approvals.Approvals(self.root)
        self.assertEqual(fresh._d["items"][r["id"]]["state"], "consumed")

    def test_request_rejects_bad_ttl_and_uses_and_revoke_blocks_consume(self):
        a = approvals.Approvals(self.root)
        with self.assertRaises(approvals.ApprovalError): a.request("g", "x", ttl_seconds=float("nan"))
        with self.assertRaises(approvals.ApprovalError): a.request("g", "x", ttl_seconds=-1)
        with self.assertRaises(approvals.ApprovalError): a.request("g", "x", uses=0)
        r = a.request("g", "git_push", task="T1", nonce="n1")
        a.decide(r["id"], "owner", True)
        a.revoke(r["id"], "owner", "changed mind")
        self.assertFalse(a.consume(r["id"], "g", "git_push", task="T1"))


class TestA3Pagination(Base):
    def test_resume_after_final_page_interruption_does_not_refetch_first_page(self):
        sp = os.path.join(self.root, "pg.json")
        fetched = []
        def pages(cur):
            fetched.append(cur)
            if cur is None: return {"items": [{"id": "1"}, {"id": "2"}], "next": "FINAL"}
            return {"items": [{"id": "F"}] if False else [{"id": "end"}], "next": None}
        calls = {"n": 0}
        def on_item(it):
            calls["n"] += 1
            if it["id"] == "end": raise KeyboardInterrupt("stop during final page")
        p = pagination.Paginator(sp)
        s1 = p.run(pages, max_pages=5, on_item=on_item, retry_failed_callbacks=True)
        self.assertEqual([i["id"] for i in p.items], ["1", "2"])
        self.assertEqual(s1["pending"], 1)
        p2 = pagination.Paginator(sp)
        fetched.clear()
        processed = []
        s2 = p2.run(pages, max_pages=5, on_item=lambda it: processed.append(it["id"]))
        self.assertEqual(fetched, [])                                   # FINAL page NOT refetched; no cursor None restart
        self.assertEqual(processed, ["end"])
        self.assertTrue(s2["done"])

    def test_crash_after_successful_callback_is_uncertain_not_auto_replayed(self):
        sp = os.path.join(self.root, "pg.json")
        pages = {None: {"items": [{"id": "1"}, {"id": "2"}], "next": None}}
        processed = []
        class Crash(BaseException): pass
        def on_item(it):
            processed.append(it["id"])
            if it["id"] == "2":
                # simulate process death right AFTER the callback succeeded, before the state commit
                raise SystemExit(9)
        p = pagination.Paginator(sp)
        try:
            p.run(lambda c: pages[c], on_item=on_item)
        except SystemExit:
            pass
        p2 = pagination.Paginator(sp)      # restart: in_flight contains "2" -> uncertain, NOT replayed
        processed.clear()
        s = p2.run(lambda c: pages[c], on_item=lambda it: processed.append(it["id"]))
        self.assertEqual(processed, [])                                # no duplicate callback replay
        self.assertEqual(s["uncertain_count"], 1); self.assertEqual(s["stopped_on"], "uncertain")
        self.assertEqual(p2.resolve_uncertain("2", succeeded=True), "processed")

    def test_cursor_cycle_detected(self):
        sp = os.path.join(self.root, "pg.json")
        pages = {None: {"items": [{"id": "1"}], "next": "A"}, "A": {"items": [{"id": "2"}], "next": "A"}}
        p = pagination.Paginator(sp)
        s = p.run(lambda c: pages[c], max_pages=10)
        self.assertIsNotNone(s["error"]); self.assertIn("cursor cycle", s["error"]["message"])
        self.assertEqual([i["id"] for i in p.items], ["1", "2"])     # stopped safely, no infinite loop


class TestD1DNSFailClosed(unittest.TestCase):
    def test_dns_resolution_failure_is_blocked(self):
        why = web.host_blocked("https://does-not-resolve.invalid/x", resolve=True)
        self.assertEqual(why, "dns resolution failed (fail closed)")
