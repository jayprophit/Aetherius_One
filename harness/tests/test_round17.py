"""Round 17 regressions: identity lifecycle key separation/re-enroll/authoritative recovery status,
and pre-transport emergency-stop/cooldown revalidation in ProviderGate."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import identity, iface, llm, projects
from harness.provider_gate import ProviderGate
from harness.tasks import TaskBoard
from harness.tests.test_round15 import _pub, _sign

class TestRound17(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")
        self._old = os.environ.get("AETHERIUS_OWNER_KEY"); os.environ["AETHERIUS_OWNER_KEY"] = "k"
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)
        iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jon", "public_key": _pub(1), "owner_key": "k"}}, workspace=self.ws)

    def tearDown(self):
        if self._old is None: os.environ.pop("AETHERIUS_OWNER_KEY", None)
        else: os.environ["AETHERIUS_OWNER_KEY"] = self._old

    def test_roles_need_distinct_keys_and_reenroll_invalidates_old_challenges(self):
        same = iface.dispatch({"op": "identity.enroll", "args": {"role": "reviewer", "actor": "kai", "public_key": _pub(1), "owner_key": "k"}}, workspace=self.ws)
        self.assertFalse(same["ok"])
        ch = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jon", "action": "a", "binding_digest": "b", "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        iface.dispatch({"op": "identity.revoke", "args": {"role": "owner", "actor": "jon", "owner_key": "k"}}, workspace=self.ws)
        re = iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jon", "public_key": _pub(1), "owner_key": "k"}}, workspace=self.ws)
        self.assertTrue(re["ok"])
        self.assertFalse(iface.dispatch({"op": "identity.verify", "args": {"signed_payload": ch, "signature": _sign(1, identity.canonical(ch))}}, workspace=self.ws)["ok"])
        ch2 = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jon", "action": "a", "binding_digest": "b", "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        self.assertTrue(iface.dispatch({"op": "identity.verify", "args": {"signed_payload": ch2, "signature": _sign(1, identity.canonical(ch2))}}, workspace=self.ws)["ok"])

    def test_recovery_status_authoritative_and_attempts_bounded(self):
        codes = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 2, "owner_key": "k"}}, workspace=self.ws)["result"]["codes"]
        stale = identity.IdentityStore(self.st, owner_key="k")
        self.assertEqual(stale.recovery_status()["remaining_codes"], 2)
        for _ in range(10):
            try: stale.redeem_recovery_code("jon", _pub(2), "AER-WRONG")
            except identity.IdentityError: pass
        self.assertEqual(stale.recovery_status()["failed_attempts"], 10); self.assertTrue(stale.recovery_status()["locked"])
        with self.assertRaises(identity.IdentityError): identity.IdentityStore(self.st, owner_key="k").redeem_recovery_code("jon", _pub(2), codes[0])
        codes = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 1, "owner_key": "k"}}, workspace=self.ws)["result"]["codes"]
        red = identity.IdentityStore(self.st, owner_key="k").redeem_recovery_code("jon", _pub(2), codes[0])
        self.assertEqual(red["remaining_codes"], 0); self.assertEqual(stale.recovery_status()["remaining_codes"], 0)

    def test_gate_emergency_stop_and_cooldown_revalidate_before_transport(self):
        tid = TaskBoard(self.st).create("t")["id"]; gate = ProviderGate(self.st, owner_key="k"); calls = []
        op = lambda *a: (calls.append(1) or (200, {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 2}}))
        auth = gate.authorise("PROJ-PI-AGENT", tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        gate.budget.emergency_stop("test")
        with self.assertRaises(llm.LLMError): llm.chat("opencode-go", "deepseek-v4.1-flash", "k", "s", "u", opener=op, gate=gate, authorisation=auth, project="PROJ-PI-AGENT", task=tid, agent="researcher", max_tokens=10)
        self.assertEqual(calls, [])
        gate.budget.clear_emergency_stop(owner_key="k")
        auth2 = gate.authorise("PROJ-PI-AGENT", tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        gate.budget.mark_cooldown("opencode-go", 60)
        with self.assertRaises(llm.LLMError): llm.chat("opencode-go", "deepseek-v4.1-flash", "k", "s", "u", opener=op, gate=gate, authorisation=auth2, project="PROJ-PI-AGENT", task=tid, agent="researcher", max_tokens=10)
        self.assertEqual(calls, [])

if __name__ == "__main__": unittest.main()
