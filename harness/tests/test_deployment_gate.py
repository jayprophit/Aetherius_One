import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.deployment_gate import assess, assert_public_deployment_allowed, generated_app_evidence, DeploymentRefused

class DeploymentGateTests(unittest.TestCase):
    def test_generated_local_app_is_not_publicly_eligible(self):
        ev = generated_app_evidence({"authentication": {"included": False}}, True)
        r = assess(ev)
        self.assertFalse(r["public_deployment_eligible"]); self.assertEqual(r["max_status"], "functionally_qualified")
        self.assertIn("auth_implemented", r["blockers"])
        with self.assertRaises(DeploymentRefused): assert_public_deployment_allowed(ev)
    def test_all_security_and_approval_gates_required(self):
        ev = {k: True for k in ["generated","functional_tests_pass","auth_implemented","auth_tests_pass","authorisation_deny_by_default","secrets_managed","dependency_security_reviewed","https_and_network_bounds","database_permissions","backup_and_recovery_tested","resource_limits","security_review_complete","staging_qualified","explicit_deployment_approval","hosting_cost_authorised"]}
        self.assertTrue(assess(ev)["public_deployment_eligible"])
        ev["hosting_cost_authorised"] = False
        r = assess(ev); self.assertFalse(r["public_deployment_eligible"]); self.assertIn("hosting_cost_authorised", r["blockers"])
    def test_missing_approval_never_defaults_to_yes(self):
        r = assess({})
        self.assertFalse(r["public_deployment_eligible"]); self.assertEqual(r["achieved"], [])
if __name__ == "__main__": unittest.main()
