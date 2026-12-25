import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import projects, provider_gate
from harness.tasks import TaskBoard
from harness.standing_policy import StandingPolicy, DEFAULT_LIMITS
from harness.provider_policy_bridge import ProviderPolicyBridge, BridgeError

class TestProviderPolicyBridge(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.st=os.path.join(self.tmp.name,"state"); os.makedirs(self.st)
        projects.ProjectRegistry(self.st).register({"id":"PROJ-PPB","name":"ppb","access_mode":"local-synthetic","pending_verification":False})
        self.task=TaskBoard(self.st).create("ppb task")
        self.gate=provider_gate.ProviderGate(self.st, owner_key="k")
        pol={"schema":"standing-programme-policy/v1","policy_id":"POL-RCE-0001","status":"approved","tools":["read_file"],"paid_fallback":False,"limits":dict(DEFAULT_LIMITS)}
        self.policy=StandingPolicy(self.st, pol)
        self.bridge=ProviderPolicyBridge(self.policy, self.gate)
    def auth(self):
        return self.gate.authorise("PROJ-PPB", self.task["id"], "agent", "openrouter-free", "openrouter/free", "s", "u", max_output=32, ttl=60)
    def test_gate_dispatch_settlement_with_injected_transport(self):
        sid=self.policy.start_session(); a=self.auth()
        out=self.bridge.dispatch(sid, a, project="PROJ-PPB", task=self.task["id"], agent="agent",
                                 provider="openrouter-free", model="openrouter/free", system="s", user="u",
                                 max_output=32, transport=lambda req: {"usage":{"total_tokens":5}})
        self.assertEqual(out["state"],"settled"); self.assertEqual(out["tokens"],5)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],5)
        self.assertEqual(self.bridge.intents()["intents"][out["intent_id"]]["state"],"settled")
        # replay refused
        with self.assertRaises(BridgeError):
            self.bridge.dispatch(sid, a, project="PROJ-PPB", task=self.task["id"], agent="agent",
                                 provider="openrouter-free", model="openrouter/free", system="s", user="u",
                                 max_output=32, transport=lambda req: {"usage":{"total_tokens":5}})
    def test_interruption_recovery_marks_uncertain_and_no_retry(self):
        sid=self.policy.start_session(); a=self.auth()
        def fail(req): raise RuntimeError("lost acknowledgement")
        with self.assertRaises(BridgeError):
            self.bridge.dispatch(sid, a, project="PROJ-PPB", task=self.task["id"], agent="agent",
                                 provider="openrouter-free", model="openrouter/free", system="s", user="u",
                                 max_output=32, transport=fail)
        intents=self.bridge.intents()["intents"]
        self.assertEqual(next(iter(intents.values()))["state"], "uncertain_or_failed")
        self.assertGreater(self.gate.budget.status()["usage"]["global"], 0)

if __name__=="__main__": unittest.main()
