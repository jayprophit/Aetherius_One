"""Regression tests for independent-review findings (round 2). Each test asserts that the
previously permitted invalid behaviour is now rejected."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, llm, pagination, policy, providers, research, tasks
from harness.tasks import TaskBoard


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.board = TaskBoard(self.root)
        self.ev = os.path.join(self.root, "evidence.txt")
        open(self.ev, "w").write("ok\n")

    def verified_task(self):
        t = self.board.create("x", acceptance=["evidence exists"])
        self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        return t["id"]


class TestPhaseD(Base):
    def test_missing_evidence_after_deletion_blocks_completion(self):
        tid = self.verified_task()
        os.remove(self.ev)
        with self.assertRaises(tasks.EvidenceError):
            self.board.complete(tid)
        self.assertNotEqual(self.board.get(tid)["status"], "verified")

    def test_unregistered_reviewer_rejected(self):
        t = self.board.create("x", acceptance=["c1"])
        self.board.start(t["id"]); self.board.submit_evidence(t["id"], [self.ev])
        with self.assertRaises(tasks.VerificationError):
            self.board.verify(t["id"], "engineer", [self.ev])
        with self.assertRaises(tasks.VerificationError):
            self.board.verify(t["id"], "some-stranger", [self.ev])
        ok = self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        self.assertEqual(ok["verification"]["acceptance_snapshot"], ["c1"])

    def test_unrelated_evidence_rejected_by_verifier(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        other = os.path.join(self.root, "other.txt"); open(other, "w").write("different\n")
        with self.assertRaises(tasks.VerificationError):
            self.board.verify(t["id"], "reviewer", [other])
        with self.assertRaises(tasks.VerificationError):
            self.board.verify(t["id"], "reviewer", [self.ev, other])

    def test_acceptance_snapshot_recorded(self):
        t = self.board.create("x", acceptance=["a1", "a2"]); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        v = self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        self.assertEqual(v["verification"]["acceptance_snapshot"], ["a1", "a2"])

    def test_task_scoped_approval_requires_matching_task(self):
        aps = approvals.Approvals(self.root)
        r = aps.request("genesis", "git_push", task="TASK-0001")
        aps.decide(r["id"], by="owner", approve=True)
        self.assertFalse(aps.consume(r["id"], "genesis", "git_push"))                     # no task id → refused
        self.assertFalse(aps.consume(r["id"], "genesis", "git_push", task="TASK-9999"))   # wrong task → refused
        self.assertTrue(aps.consume(r["id"], "genesis", "git_push", task="TASK-0001"))    # exact task → consumed
        self.assertFalse(aps.consume(r["id"], "genesis", "git_push", task="TASK-0001"))   # single use

    def test_approval_expiry(self):
        import time
        aps = approvals.Approvals(self.root)
        r = aps.request("genesis", "send_message", ttl_seconds=0.01)
        aps.decide(r["id"], by="owner", approve=True)
        time.sleep(0.03)
        self.assertFalse(aps.consume(r["id"], "genesis", "send_message"))

    def test_symlink_into_policy_directory_rejected(self):
        p = policy.Policy(self.root)
        link = os.path.join(self.root, "sneaky")
        try:
            os.symlink(os.path.join(self.root, "policy"), link)
        except OSError:
            self.skipTest("symlink unsupported")
        with self.assertRaises(policy.PolicyPathError):
            p.guard_write(os.path.join(link, "policy.json"))
        t = self.board.create("x"); self.board.start(t["id"])
        with self.assertRaises(policy.PolicyPathError):
            self.board.submit_evidence(t["id"], [os.path.join(link, "policy.json")])

    def test_research_requires_established_robots_permission(self):
        def blocks_resolution(b, p): return {"checked": False, "allowed": False, "reason": "dns fail"}
        s = lambda q: {"ok": True, "count": 1, "results": [{"title": "T", "url": "https://ex.org/a", "description": "d"}]}
        def must_not_fetch(u): raise AssertionError("fetch must not run without established robots permission")
        n = research.run_research("robots-unknown", os.path.join(self.root, "notes"), search_fn=s, robots_fn=blocks_resolution, fetch_fn=must_not_fetch)
        self.assertIn("robots permission not established", open(n["note_path"]).read())

    def test_pagination_midpage_interrupt_resume_no_loss_no_duplicate(self):
        pages = {
            None: {"items": [{"id": "a"}, {"id": "b"}, {"id": "c"}], "next": "p2"},
            "p2": {"items": [{"id": "d"}, {"id": "e"}], "next": None},
        }
        sp = os.path.join(self.root, "pg.json")
        processed = []
        def on_item(it):
            if len(processed) == 1:  # interrupt after first item of page 1
                raise KeyboardInterrupt("stopped")
            processed.append(it["id"])
        p = pagination.Paginator(sp)
        s1 = p.run(lambda cur: pages[cur], max_pages=5, on_item=on_item, retry_failed_callbacks=True)
        self.assertIn(s1["stopped_on"], ("pending", "error")); self.assertEqual(s1["pending"], 2)  # b, c remain (a done, b failed)
        p2 = pagination.Paginator(sp)  # resume from disk
        self.assertEqual(p2.pending and len(p2.pending), 2)
        s2 = p2.run(lambda cur: pages[cur], max_pages=5, on_item=processed.append)
        ids = [i["id"] for i in p2.items]
        self.assertEqual(ids, ["a", "b", "c", "d", "e"])   # no loss, no duplicate
        self.assertTrue(s2["done"]); self.assertEqual(s2["pending"], 0)


class TestPhaseC(unittest.TestCase):
    def test_go_model_authorisation_enforced(self):
        def op(*a): raise AssertionError("network must not be called for unauthorised model")
        with self.assertRaises(llm.LLMError):
            llm.chat("opencode-go", "some-other-model", "k", "s", "u", opener=op)
        self.assertTrue(providers.is_zero_cost("openrouter/free"))
        self.assertFalse(providers.is_zero_cost("openrouter/auto"))

    def test_free_tier_never_returns_subscription_provider(self):
        c = providers.ProviderRegistry().candidates(tier="free")
        self.assertTrue(c); self.assertTrue(all(x["provider"] != "opencode-go" for x in c))

    def test_unknown_cost_advanced_model_filtered(self):
        reg = providers.ProviderRegistry(providers=[{"id": "openrouter-free", "tier": "free", "paid": False, "in_subscription": False, "models": {"primary": "openrouter/free", "advanced": "vendor/paid-model"}, "caps": ["text"]}])
        self.assertEqual(reg.candidates(tier="advanced", now=0), [])  # selected advanced model is unknown-cost → filtered
        self.assertTrue(reg.candidates(tier="free", now=0))          # free tier still uses the zero-cost primary
