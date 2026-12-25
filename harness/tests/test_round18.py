"""Round 18 regressions: recovery key separation untouched code, request-bound settlement, dispatch boundary,
expired release, retry limit, live transport disabled, idempotent settlement."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import identity, iface, llm
from harness.provider_gate import ProviderGate, ProviderGateError
from harness.tasks import TaskBoard
from harness.tests.test_round15 import _pub

class TestRound18(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")
        self._old = os.environ.get("AETHERIUS_OWNER_KEY"); os.environ["AETHERIUS_OWNER_KEY"] = "k"
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)
        iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jon", "public_key": _pub(1), "owner_key": "k"}}, workspace=self.ws)
        iface.dispatch({"op": "identity.enroll", "args": {"role": "reviewer", "actor": "kai", "public_key": _pub(2), "owner_key": "k"}}, workspace=self.ws)
        self.tid = TaskBoard(self.st).create("t")["id"]

    def tearDown(self):
        if self._old is None: os.environ.pop("AETHERIUS_OWNER_KEY", None)
        else: os.environ["AETHERIUS_OWNER_KEY"] = self._old

    def test_recovery_rejects_reviewer_key_without_consuming_code(self):
        codes = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 1, "owner_key": "k"}}, workspace=self.ws)["result"]["codes"]
        r = iface.dispatch({"op": "identity.recovery.redeem", "args": {"actor": "jon", "new_public_key": _pub(2), "recovery_code": codes[0]}}, workspace=self.ws)
        self.assertFalse(r["ok"]); self.assertEqual(identity.IdentityStore(self.st, owner_key="k").recovery_status()["remaining_codes"], 1)

    def test_request_bound_settlement_and_idempotent_recovery(self):
        gate = ProviderGate(self.st, owner_key="k")
        rid = gate.budget.reserve("a", self.tid, "PROJ-PI-AGENT", 50)
        with self.assertRaises(Exception): gate.budget.reconcile(rid, 10, authority=gate, request_id="req-nonexistent")
        rid2 = gate.budget.reserve("a", self.tid, "PROJ-PI-AGENT", 20, request_id="req-fabricated")
        with self.assertRaises(Exception): gate.budget.reconcile(rid2, 5, authority=gate, request_id="req-fabricated")
        self.assertEqual(gate.budget.status()["usage"]["global"], 0)
        auth = gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        rec = gate.settle(auth["request_id"], {"total_tokens": 5})
        again = gate.settle(auth["request_id"], {"total_tokens": 5})
        self.assertEqual(rec["charged"], 5); self.assertTrue(again.get("already_settled"))
        self.assertEqual(gate.budget.status()["usage"]["global"], 5)

    def test_dispatch_boundary_stop_and_expired_release_and_retry_and_live_disabled(self):
        gate = ProviderGate(self.st, owner_key="k"); calls = []
        op = lambda *a: (calls.append(1) or (200, {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 2}}))
        auth = gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s", "u", 10)
        gate.budget.emergency_stop("stop")
        with self.assertRaises(llm.LLMError): llm.chat("opencode-go", "deepseek-v4.1-flash", "k", "s", "u", opener=op, gate=gate, authorisation=auth, project="PROJ-PI-AGENT", task=self.tid, agent="researcher", max_tokens=10)
        self.assertEqual(calls, [])
        cleared = gate.budget.clear_emergency_stop(owner_key="k")
        st = gate.budget.status(); self.assertEqual(st["active_reservations"], 0)  # cancelled pre-dispatch released
        # retry limit zero: second authorisation refused until success resets
        gate.budget.set_limits({"max_retries": 0}, owner_key="k")
        gate.budget.reset_attempts("researcher:%s" % self.tid)
        a2 = gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s2", "u2", 10)
        with self.assertRaises(Exception): gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "opencode-go", "deepseek-v4.1-flash", "s3", "u3", 10)
        # live default opener disabled
        with self.assertRaises(llm.LLMError): llm.chat("opencode-go", "deepseek-v4.1-flash", "k", "s", "u", gate=gate, authorisation=a2, project="PROJ-PI-AGENT", task=self.tid, agent="researcher", max_tokens=10)
        # expiry releases unused reservation
        gate.budget.reset_attempts("researcher:%s" % self.tid)
        a3 = gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "openrouter-free", "openrouter/free", "s4", "u4", 10, ttl=-1)
        with self.assertRaises(ProviderGateError): gate.consume(a3, "PROJ-PI-AGENT", self.tid, "researcher", "openrouter-free", "openrouter/free", "s4", "u4", 10)
        resv = gate.budget.store.read(gate.budget.DOC, {})["reservations"][a3["reservation_id"]]
        self.assertEqual(resv["status"], "released")
        self.assertTrue(True)

if __name__ == "__main__": unittest.main()
