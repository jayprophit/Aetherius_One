"""Regression tests for approval grant authority and fresh owner visibility."""
import tempfile
import unittest
from unittest.mock import patch
from harness.approvals import Approvals, ApprovalError

class ApprovalAuthorityBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Approvals(self.tmp.name)
        self.b = Approvals(self.tmp.name)

    def test_false_like_decisions_cannot_create_approval(self):
        for value in ("false", "0", 1, [], None, {}):
            with self.subTest(value=value):
                grant = self.a.request("agent", "local-test")
                with self.assertRaises(ApprovalError):
                    self.a.decide(grant["id"], "owner", value)
                self.assertFalse(self.a.consume(grant["id"], "agent", "local-test"))

    def test_unscoped_task_does_not_authorise_different_task(self):
        grant = self.a.request("agent", "local-test")
        self.a.decide(grant["id"], "owner", True)
        self.assertFalse(self.a.consume(grant["id"], "agent", "local-test", task="different-task"))
        self.assertTrue(self.a.consume(grant["id"], "agent", "local-test"))

    def test_invalid_numeric_grants_rejected(self):
        for uses in (True, 1.0, "1", float("inf"), float("nan")):
            with self.subTest(uses=uses), self.assertRaises(ApprovalError):
                self.a.request("agent", "local-test", uses=uses)
        with self.assertRaises(ApprovalError):
            self.a.request("agent", "local-test", ttl_seconds=True)

    def test_expired_at_boundary_cannot_consume(self):
        with patch("time.time", return_value=100.0):
            grant = self.a.request("agent", "local-test", ttl_seconds=2)
            self.a.decide(grant["id"], "owner", True)
        with patch("time.time", return_value=102.0):
            self.assertFalse(self.a.consume(grant["id"], "agent", "local-test"))

    def test_stale_owner_views_read_authoritative_state(self):
        grant = self.a.request("agent", "local-test")
        self.assertEqual([x["id"] for x in self.b.pending()], [grant["id"]])
        self.a.decide(grant["id"], "owner", True)
        self.assertEqual(self.b.pending(), [])
        self.assertEqual(self.b.all()[0]["state"], "approved")
        self.a.revoke(grant["id"], "owner")
        self.assertEqual(self.b.all()[0]["state"], "revoked")

    def test_task_and_optional_bindings_are_exact(self):
        grant = self.a.request("agent", "local-test", task="T", resource="r", payload_digest="digest", nonce="n")
        self.a.decide(grant["id"], "owner", True)
        self.assertFalse(self.a.consume(grant["id"], "agent", "local-test", task="T"))
        self.assertTrue(self.a.consume(grant["id"], "agent", "local-test", task="T", resource="r", payload_digest="digest", nonce="n"))
        self.assertFalse(self.a.consume(grant["id"], "agent", "local-test", task="T", resource="r", payload_digest="digest", nonce="n"))

if __name__ == "__main__":
    unittest.main()
