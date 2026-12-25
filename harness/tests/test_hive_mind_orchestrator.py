import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import hive_mind_orchestrator as O

class TestOrchestration(unittest.TestCase):
    def setUp(self):
        self.h = O.UniversalHiveMind(max_depth=3)
        self.h.register_agent("lead", "genesis", ["plan", "delegate", "orchestrator.handover"], permissions=["plan", "code", "review", "orchestrator.handover"], budget_limit=100)
        self.h.register_agent("dev1", "claude", ["code"], permissions=["code"], budget_limit=50)
        self.h.register_agent("dev2", "local", ["code"], permissions=["code"], budget_limit=50)
        self.h.register_agent("critic", "local", ["review"], permissions=["review"], budget_limit=20)
    def test_default_genesis_when_active(self):
        self.assertEqual(O.select_orchestrator({"genesis","aetherius_one","claude"}, genesis_active=True), "genesis")
    def test_explicit_other_orchestrator_honoured(self):
        self.assertEqual(O.select_orchestrator({"genesis","aetherius_one","claude"}, requested="claude", genesis_active=True), "claude")
    def test_fallback_aetherius_one_without_genesis(self):
        self.assertEqual(O.select_orchestrator({"aetherius_one","claude"}, genesis_active=False), "aetherius_one")
    def test_manual_mode_and_unknown_rejected(self):
        self.assertEqual(O.select_orchestrator({"manual"}, requested="manual"), "manual")
        with self.assertRaises(O.OrchestrationError): O.select_orchestrator({"genesis"}, requested="unknown-ai")
    def test_permission_denied_when_capability_missing(self):
        with self.assertRaises(O.PermissionDenied): self.h.delegate("t1", "code", "lead", "critic")
    def test_budget_enforced(self):
        with self.assertRaises(O.BudgetExceeded): self.h.delegate("t1", "code", "lead", "dev1", cost=60)
    def test_circular_delegation_rejected(self):
        self.h.delegate("p", "code", "lead", "dev1", cost=1)
        with self.assertRaises(O.OrchestrationError): self.h.delegate("c", "code", "dev1", "dev1", cost=1, parent_id="p")
    def test_depth_limited(self):
        self.h.delegate("t0", "code", "lead", "dev1", cost=0)
        self.h.tasks["t0"].depth = 3
        with self.assertRaises(O.OrchestrationError): self.h.delegate("t1", "code", "lead", "dev2", cost=1, parent_id="t0")
    def test_failure_recovery_reassigns_and_refunds(self):
        self.h.delegate("t1", "code", "lead", "dev1", cost=10)
        self.assertEqual(self.h.fail("t1", "simulated crash").status, "recovered_running")
        self.assertEqual(self.h.tasks["t1"].agent_id, "dev2")
        self.assertAlmostEqual(self.h.agents["dev1"].budget.spent, 0.0)
        self.assertEqual(self.h.agents["dev2"].budget.reserved, 10)
    def test_failure_exhausts_attempts(self):
        self.h.delegate("t1", "review", "lead", "critic", cost=1)
        self.assertEqual(self.h.fail("t1", "x").status, "failed")
    def test_consensus_and_disagreement(self):
        self.assertEqual(self.h.consensus({"a": 3, "b": 1})["decision"], "a")
        self.assertEqual(self.h.consensus({"a": 1, "b": 1})["status"], "unresolved")
    def test_handover_permission_and_state_preservation(self):
        self.h.delegate("t1", "code", "lead", "dev1", cost=5)
        cp = self.h.handover("t1", "genesis", "claude", "lead")
        self.assertEqual(cp["task_id"], "t1"); self.assertEqual(cp["status"], "running")
        self.assertIn("history", cp)
    def test_handover_denied_without_permission(self):
        self.h.delegate("t1", "code", "lead", "dev1", cost=5)
        with self.assertRaises(O.PermissionDenied): self.h.handover("t1", "genesis", "claude", "dev1")
    def test_cross_hive_loop_prevention(self):
        r = self.h.cross_hive_message({"message_id": "m1"}, "hive.message")
        self.assertEqual(r["message_id"], "m1")
        with self.assertRaises(O.OrchestrationError): self.h.cross_hive_message({"message_id": "m1"}, "hive.message", seen={"m1"})
        with self.assertRaises(O.OrchestrationError): self.h.cross_hive_message({"message_id": "m2"}, "hive.message", depth=4)
    def test_audit_trail_records_actions(self):
        self.h.delegate("t1", "code", "lead", "dev1", cost=1)
        self.h.complete("t1", result="ok")
        events = [e["event"] for e in self.h.audit]
        self.assertIn("delegate", events); self.assertIn("complete", events)

if __name__ == "__main__": unittest.main()
