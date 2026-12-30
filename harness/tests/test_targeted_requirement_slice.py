import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import engineering_tools
from harness.agent_bridge_tools import EngineeringToolBridge
from harness.standing_policy import StandingPolicy, PolicyError, DEFAULT_LIMITS
from harness.budgets import BudgetService, BudgetError
from harness.storage import JsonExecutionStore

class TestActualToolTestExecution(unittest.TestCase):
    def test_tool_bridge_runs_real_unittest_inprocess(self):
        with tempfile.TemporaryDirectory() as td:
            ws=os.path.join(td,"ws"); os.makedirs(ws); st=os.path.join(td,"state"); os.makedirs(st)
            open(os.path.join(ws,"test_sample.py"),"w").write("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertEqual(1,1)\n")
            # default: untrusted/unknown denied inside privileged process
            br0=EngineeringToolBridge(ws, st)
            with self.assertRaises(Exception):
                br0.call("run_tests", {"target": "."})
            # owner-reviewed allowlist with matching digest + host authoriser
            digest=engineering_tools._sha256_file(os.path.join(ws,"test_sample.py"))
            pol=engineering_tools.TrustedTestPolicy({"test_sample.py": digest})
            br=EngineeringToolBridge(ws, st, trust_policy=pol, authorised_by="owner-reviewed-tests", authenticator=lambda x: x=="owner-reviewed-tests")
            out=br.call("run_tests", {"target": "."})
            self.assertTrue(out["ok"]); self.assertEqual(out["total"],1); self.assertEqual(out["failed"],0)
            self.assertIn("Ran 1 test", out["output"]); self.assertIn("not-sandbox", out["execution_mode"])
            br_bad=EngineeringToolBridge(ws, st, trust_policy=pol, authorised_by="forged-string", authenticator=lambda x: x=="owner-reviewed-tests")
            with self.assertRaises(Exception):
                br_bad.call("run_tests", {"target": "."})
            with self.assertRaises(Exception):
                br.call("run_tests", {"target": "test_sample.py", "classification": engineering_tools.AI_GENERATED})
            with self.assertRaises(Exception):
                br.call("run_tests", {"target": "../outside"})
            # credential env vars hidden during in-process test
            os.environ["OPENROUTER_API_KEY"]="sentinel-not-real"
            open(os.path.join(ws,"test_env.py"),"w").write("import os, unittest\nclass T(unittest.TestCase):\n    def test_env(self): self.assertIsNone(os.environ.get('OPENROUTER_API_KEY'))\n")
            pol2=engineering_tools.TrustedTestPolicy({"test_env.py": engineering_tools._sha256_file(os.path.join(ws,"test_env.py"))})
            br2=EngineeringToolBridge(ws, st, trust_policy=pol2, authorised_by="owner-reviewed-tests", authenticator=lambda x: x=="owner-reviewed-tests")
            self.assertTrue(br2.call("run_tests", {"target": "test_env.py"})["ok"])
            self.assertEqual(os.environ.get("OPENROUTER_API_KEY"), "sentinel-not-real")
            del os.environ["OPENROUTER_API_KEY"]

class TestStandingPolicyAggregate(unittest.TestCase):
    def policy(self):
        return {"schema":"standing-programme-policy/v1","policy_id":"POL-RCE-0001","status":"approved",
                "tools":["list_dir","read_file","write_text"],"paid_fallback":False,
                "limits":dict(DEFAULT_LIMITS, max_aggregate_provider_requests=2, max_aggregate_tokens=100, max_session_minutes=1, max_cumulative_minutes=1)}
    def test_enforces_aggregate_request_token_and_session_limits(self):
        with tempfile.TemporaryDirectory() as td:
            sp=StandingPolicy(td, self.policy()); self.assertTrue(sp.validate()["ok"])
            sid=sp.start_session(); r=sp.record(sid, requests=1, tokens=40, seconds=1); self.assertEqual(r["aggregate"]["requests"],1)
            sp.record(sid, requests=1, tokens=40, seconds=1)
            with self.assertRaises(PolicyError): sp.record(sid, requests=1, tokens=1)
            sp.close_session(sid)
            with self.assertRaises(PolicyError): sp.record(sid, requests=1)
            # unapproved policy rejected
            p=self.policy(); p["status"]="proposed"; self.assertFalse(StandingPolicy(td,p).validate()["ok"])
            p=self.policy(); p["limits"]["max_additional_cost_usd"]=1.0; self.assertFalse(StandingPolicy(td,p).validate()["ok"])

    def test_standing_policy_uses_canonical_execution_store_and_authority(self):
        with tempfile.TemporaryDirectory() as td:
            from harness.requirements_authority import RequirementsAuthority
            auth=RequirementsAuthority(td)
            sp=StandingPolicy(td, self.policy(), authority=auth)
            sid=sp.start_session()
            r=sp.reserve_provider_request(sid, "PROJ-REQ", "TASK-RCE", tokens_estimate=100)
            self.assertIn("reservation_id", r)
            sp.settle_provider_request(sid, r["reservation_id"], 30)
            self.assertEqual(auth.status()["usage"]["global"], 30)
            doc=auth.budget.exec_store.read()
            self.assertIn("standing_policy", doc)
            self.assertEqual(doc["standing_policy"]["aggregate"]["requests"], 1)
            self.assertEqual(doc["standing_policy"]["aggregate"]["tokens"], 30)


class TestBudgetStorageIntegration(unittest.TestCase):
    def test_budget_service_reconciles_provider_usage_in_canonical_execution_store(self):
        with tempfile.TemporaryDirectory() as td:
            svc = BudgetService(td, limits={"global": 1000, "task": 1000, "project": 1000, "agent": 1000})
            self.assertIsInstance(svc.exec_store, JsonExecutionStore)
            res = svc.reserve("agent-a", "TASK-BUDGET", project="PROJ", estimate=100, max_output=80)
            rid = res["reservation_id"] if isinstance(res, dict) else res
            self.assertTrue(isinstance(rid, str) and rid)
            settled = svc.reconcile(rid, 64)
            self.assertEqual(settled["charged"], 64)
            status = svc.status()
            self.assertEqual(status["usage"]["global"], 64)
            self.assertEqual(status["usage"]["task"]["TASK-BUDGET"], 64)
            self.assertEqual(status["active_reservations"], 0)
            with self.assertRaises(BudgetError):
                svc.reserve("agent-a", "TASK-BUDGET", project="PROJ", estimate=5000, max_output=5000)
            doc = JsonExecutionStore(td).read()
            self.assertIn("budgets", doc)
            self.assertEqual(doc["budgets"]["usage"]["global"], 64)


if __name__=="__main__": unittest.main()
