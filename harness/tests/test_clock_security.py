import datetime, math, os, tempfile, unittest
from harness import worker_adapters
from harness.worker_adapters import GitHubActionsAdapter, validate_isolation_proof
from harness.workers import AgentBridge, WorkerDisabled
from harness.tests.test_round23_isolation import valid_proof, NOW

class TestClockSecurity(unittest.TestCase):
    def _with(self, **over):
        p = valid_proof(); p.update(over); return p

    def test_boundary_not_yet_valid_and_expired_fail_closed(self):
        self.assertTrue(validate_isolation_proof(valid_proof(), now=NOW)["ok"])
        # Exact boundaries: valid_from accepted, valid_until rejected as expired.
        vf = datetime.datetime.fromisoformat("2026-12-20T22:00:00+00:00").timestamp()
        vu = datetime.datetime.fromisoformat("2026-12-21T22:00:00+00:00").timestamp()
        self.assertTrue(validate_isolation_proof(valid_proof(), now=vf)["ok"])
        r = validate_isolation_proof(valid_proof(), now=vu)
        self.assertFalse(r["ok"]); self.assertTrue(any("expired" in x for x in r["reasons"]))
        r = validate_isolation_proof(valid_proof(), now=vf - 1)
        self.assertFalse(r["ok"]); self.assertTrue(any("not yet valid" in x for x in r["reasons"]))

    def test_invalid_time_reference_cannot_bypass_expiry(self):
        for bad in (True, False, float("nan"), float("inf"), "2099-01-01T00:00:00Z", {}, []):
            r = validate_isolation_proof(valid_proof(), now=bad)
            self.assertFalse(r["ok"], repr(bad))
            self.assertTrue(any("time reference invalid" in x for x in r["reasons"]), repr(bad))

    def test_clock_is_constructor_only_not_payload_or_qualification_dict(self):
        with self.assertRaises(WorkerDisabled):
            GitHubActionsAdapter(clock=123)
        with self.assertRaises(WorkerDisabled):
            AgentBridge(".", ".", clock="time")


    def test_shared_dispatch_time_is_used_by_adapter_preflight(self):
        from harness.worker_adapters import IsolatedWorkerAdapter
        # Adapter's own clock is far beyond expiry, but trusted dispatch coordinator passes NOW.
        a = IsolatedWorkerAdapter(clock=lambda: 4102444800.0)
        qual = {"state": "OPERATIONALLY_APPROVED", "operational_approval_id": "op-1",
                "proof": valid_proof(), "environment": "abstract"}
        self.assertFalse(a.preflight(qualification=qual)["available"])
        self.assertTrue(a.preflight(qualification=qual, now=NOW)["available"])
        self.assertFalse(a.preflight(qualification=qual, now="2099-01-01")["available"])

    def test_production_default_clock_is_real_time_and_sees_old_proof_expired(self):
        a = GitHubActionsAdapter()
        self.assertTrue(callable(a.clock))
        # Default clock is actual wall clock, so a 2026-12-21 proof is expired now in 2026-12-22.
        p = valid_proof()
        self.assertFalse(validate_isolation_proof(p)["ok"])

if __name__ == "__main__":
    unittest.main()
