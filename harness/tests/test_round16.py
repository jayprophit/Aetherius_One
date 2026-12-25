"""Round 16 continuation regressions: all identity mutations transactional; role/action binding;
stale/concurrent instances cannot replay challenge or recovery code or restore revoked identity."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import identity, iface
from harness.tests.test_round15 import _pub, _sign

class TestRound16(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")
        self._old = os.environ.get("AETHERIUS_OWNER_KEY"); os.environ["AETHERIUS_OWNER_KEY"] = "k"
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)
        iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jon", "public_key": _pub(1), "owner_key": "k"}}, workspace=self.ws)
        iface.dispatch({"op": "identity.enroll", "args": {"role": "reviewer", "actor": "kai", "public_key": _pub(2), "owner_key": "k"}}, workspace=self.ws)

    def tearDown(self):
        if self._old is None: os.environ.pop("AETHERIUS_OWNER_KEY", None)
        else: os.environ["AETHERIUS_OWNER_KEY"] = self._old

    def test_reviewer_role_cannot_authorise_budget_and_wrong_action_receipt_refused(self):
        b = identity.action_digest("budget.set_limits", {"limits": {"global": 10}})
        ch = iface.dispatch({"op": "identity.challenge", "args": {"role": "reviewer", "actor": "kai", "action": "budget.set_limits", "binding_digest": b, "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        sig = _sign(2, identity.canonical(ch))
        r = iface.dispatch({"op": "budget.set_limits", "args": {"limits": {"global": 10}, "owner_receipt": {"signed_payload": ch, "signature": sig}}}, workspace=self.ws)
        self.assertFalse(r["ok"])
        ch2 = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jon", "action": "unrelated.action", "binding_digest": b, "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        sig2 = _sign(1, identity.canonical(ch2))
        r2 = iface.dispatch({"op": "budget.set_limits", "args": {"limits": {"global": 10}, "owner_receipt": {"signed_payload": ch2, "signature": sig2}}}, workspace=self.ws)
        self.assertFalse(r2["ok"])

    def test_two_instances_consume_challenge_once(self):
        st1 = identity.IdentityStore(self.st, owner_key="k"); st2 = identity.IdentityStore(self.st, owner_key="k")
        ch = st1.request_challenge("owner", "jon", "a", "b", ttl=60)["payload"]; sig = _sign(1, identity.canonical(ch))
        self.assertTrue(st1.verify(ch, sig, action="a", binding_digest="b")["verified"])
        with self.assertRaises(identity.IdentityError): st2.verify(ch, sig, action="a", binding_digest="b")
        st3 = identity.IdentityStore(self.st, owner_key="k")
        with self.assertRaises(identity.IdentityError): st3.verify(ch, sig, action="a", binding_digest="b")

    def test_two_instances_redeem_recovery_once_and_stale_revoked_identity_refused(self):
        codes = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 1, "owner_key": "k"}}, workspace=self.ws)["result"]["codes"]
        a = identity.IdentityStore(self.st, owner_key="k"); b = identity.IdentityStore(self.st, owner_key="k")
        self.assertTrue(a.redeem_recovery_code("jon", _pub(3), codes[0])["recovered"])
        with self.assertRaises(identity.IdentityError): b.redeem_recovery_code("jon", _pub(4), codes[0])
        # revoked identity: stale instance must not accept a new challenge for it
        stale = identity.IdentityStore(self.st, owner_key="k")
        iface.dispatch({"op": "identity.revoke", "args": {"role": "owner", "actor": "jon", "owner_key": "k"}}, workspace=self.ws)
        with self.assertRaises(identity.IdentityError): stale.request_challenge("owner", "jon", "a", "b")

if __name__ == "__main__":
    unittest.main()
