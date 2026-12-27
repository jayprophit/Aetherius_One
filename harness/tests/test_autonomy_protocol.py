import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.autonomy_protocol import DEFAULT_POLICY, AutonomyRuntime, choose_mode, MANDATORY_GATES

class AutonomyProtocolTests(unittest.TestCase):
    def test_default_policy_matches_supplied_config(self):
        self.assertEqual(DEFAULT_POLICY["max_transient_retries"], 3)
        self.assertEqual(DEFAULT_POLICY["stagnation_threshold"], 5)
        self.assertEqual(DEFAULT_POLICY["additional_spend_limit_gbp"], 0)
        self.assertEqual(DEFAULT_POLICY["bypass_governance"], "prohibited")
        rt = AutonomyRuntime(); self.assertEqual(rt.policy, DEFAULT_POLICY)
        with self.assertRaises(ValueError): AutonomyRuntime({"bypass_governance": True})
        with self.assertRaises(ValueError): AutonomyRuntime({"additional_spend_limit_gbp": 5})
        with self.assertRaises(ValueError): AutonomyRuntime({"mandatory_verification_gates": "off"})
    def test_mode_selection_is_risk_adaptive(self):
        self.assertEqual(choose_mode("small", "low", "reversible"), "fast")
        self.assertEqual(choose_mode("complex", "medium"), "deep")
        self.assertEqual(choose_mode("small", "offline", "irreversible", security_sensitive=True), "critical")
        self.assertEqual(choose_mode(recovering=True), "recovery")
    def test_retry_bound_stagnation_and_mandatory_gates(self):
        rt = AutonomyRuntime(); rt.register_task("T1", mode="standard")
        for i in range(3):
            t = rt.record_attempt("T1", False, "same-error", checkpoint="cp-%d" % i)
            self.assertEqual(t["attempts"], i + 1)
        self.assertTrue(t["retry_blocked"]); self.assertFalse(rt.may_retry("T1"))
        rt2 = AutonomyRuntime(); rt2.register_task("T2")
        for _ in range(5): rt2.record_attempt("T2", False, "database locked")
        self.assertTrue(rt2.requires_strategy_change("T2"))
        gate = rt2.can_advance_gate("T2", ["testing"])
        self.assertFalse(gate["allowed"]); self.assertIn("security", gate["missing"])
        self.assertTrue(rt2.can_advance_gate("T2", MANDATORY_GATES)["allowed"])
        self.assertIn("correction", rt2.loops())
if __name__ == "__main__": unittest.main()
