"""Regression evidence for independent Hive Mind findings HM-F001..HM-F025."""
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import hive_mind_orchestrator as O
from harness.budgets import BudgetService


class Base(unittest.TestCase):
    budget_limit = 1000

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.h = O.UniversalHiveMind(self.root, max_depth=3, max_attempts=2,
                                     budget_limit=self.budget_limit)
        self.lead = self.h.register_agent(
            "lead", "genesis", ["plan", "delegate", "orchestrator.handover"],
            permissions=["plan", "code", "review", "delegate", "orchestrator.handover",
                         "hive.message", "knowledge.share", "provider.register",
                         "orchestrator.control"], budget_limit=100)
        self.dev1 = self.h.register_agent("dev1", "claude", ["code"], permissions=["code"], budget_limit=50)
        self.dev2 = self.h.register_agent("dev2", "local", ["code"], permissions=["code"], budget_limit=50)
        self.critic = self.h.register_agent("critic", "local", ["review"], permissions=["review"],
                                            budget_limit=20)

    def tearDown(self):
        self.tmp.cleanup()

    def delegate(self, tid="t1", cap="code", delegator="lead", agent="dev1", cost=10, **kw):
        actor_token = kw.pop("actor_token", None)
        if actor_token is None:
            actor_token = {"lead": self.lead.token, "dev1": self.dev1.token,
                           "dev2": self.dev2.token, "critic": self.critic.token}[delegator]
        return self.h.delegate(tid, cap, delegator, agent, cost=cost, actor_token=actor_token, **kw)


class TestSelectionAndRegistry(unittest.TestCase):
    def test_genesis_default_when_active_and_explicit_selection(self):
        self.assertEqual(O.select_orchestrator({"genesis", "aetherius_one", "claude"}, genesis_active=True), "genesis")
        self.assertEqual(O.select_orchestrator({"genesis", "aetherius_one"}, requested="aetherius_one", genesis_active=True), "aetherius_one")
        self.assertEqual(O.select_orchestrator({"aetherius_one"}, genesis_active=False), "aetherius_one")

    def test_unknown_unavailable_and_extensible_registry(self):
        with self.assertRaises(O.OrchestrationError):
            O.select_orchestrator({"genesis"}, requested="not-real")
        O.register_orchestrator("custom-hive", capabilities=["custom"])
        self.assertEqual(O.select_orchestrator({"custom-hive"}, requested="custom-hive"), "custom-hive")
        O.register_orchestrator("custom-hive", available=False)
        with self.assertRaises(O.OrchestrationError):
            O.select_orchestrator({"custom-hive"}, requested="custom-hive")
        O.ORCHESTRATOR_REGISTRY._items.pop("custom-hive", None)


class TestHardening(Base):
    # HM-F001 / HM-F023
    def test_budget_settlement_cannot_overspend_and_stays_unchanged_on_reject(self):
        self.delegate(cost=20)
        st = self.h.budget_status("dev1")
        self.assertEqual((st["used"], st["reserved"], st["available"]), (0, 20, 30))
        with self.assertRaises(O.BudgetExceeded):
            self.h.complete("t1", "dev1", self.dev1.token, spent=21)
        st = self.h.budget_status("dev1")
        self.assertEqual((st["used"], st["reserved"]), (0, 20))
        done = self.h.complete("t1", "dev1", self.dev1.token, spent=12)
        self.assertEqual(done["cost_actual"], 12)
        st = self.h.budget_status("dev1")
        self.assertEqual((st["used"], st["reserved"]), (12, 0))
        with open(os.path.join(self.root, "state", "execution.json"), encoding="utf-8") as f:
            doc = json.load(f)
        self.assertIn("budgets", doc)
        self.assertIn("hive_mind", doc)
        self.assertIsInstance(self.h.budget, BudgetService)

    # HM-F002
    def test_failed_settlement_does_not_mutate_reservation_before_raise(self):
        self.delegate(cost=10)
        before = self.h.budget_status("dev1")
        with self.assertRaises(O.BudgetExceeded):
            self.h.fail("t1", "dev1", self.dev1.token, "boom", actual_cost=11)
        self.assertEqual(self.h.budget_status("dev1"), before)
        self.assertEqual(self.h.get_task("t1")["status"], "running")

    # HM-F003 / HM-F015
    def test_nonfinite_and_wrong_numeric_types_rejected(self):
        for bad in (-1, 1.5, float("nan"), float("inf"), True, "5", None):
            with self.assertRaises(O.OrchestrationError):
                self.delegate(tid="bad-" + str(bad), cost=bad)
        self.delegate(tid="ok", cost=1)
        for bad in (-1, 0, 1.5, float("nan"), float("inf"), True):
            ballots = {"dev1": {"token": self.dev1.token, "choice": "a", "weight": bad,
                                "evidence": "test"}}
            with self.assertRaises(O.OrchestrationError):
                self.h.consensus(ballots)

    # HM-F004
    def test_zero_spend_defaults_and_zero_agent_budget(self):
        with tempfile.TemporaryDirectory() as root:
            h = O.UniversalHiveMind(root)
            s = h.register_agent("worker", "local", ["code"], permissions=["code"])
            self.assertEqual(s.budget_limit, 0)
            boss = h.register_agent("boss", "genesis", ["delegate", "code"],
                                    permissions=["delegate", "code"], budget_limit=100)
            with self.assertRaises(O.BudgetExceeded):
                h.delegate("t1", "code", "boss", "worker", cost=1, actor_token=boss.token)
            self.assertEqual(h.budget_status()["limit"], 0)

    # HM-F005 / HM-F008
    def test_empty_capabilities_cannot_bypass_permission_and_parent_ceiling(self):
        empty = self.h.register_agent("empty", "local", ["code"], permissions=[])
        with self.assertRaises(O.PermissionDenied):
            self.h.delegate("e1", "code", "empty", "dev1", cost=0, actor_token=empty.token)
        no_perm = self.h.register_agent("noperm", "local", ["code"], permissions=["delegate"],
                                        budget_limit=50)
        parent = self.delegate(tid="parent", cap="code", cost=0)
        # parent is owned by dev1 whose permission ceiling is only 'code'
        with self.assertRaises(O.PermissionDenied):
            self.h.delegate("child", "review", "lead", "critic", cost=0,
                            parent_id=parent["task_id"], actor_token=self.lead.token)

    # HM-F006
    def test_duplicate_task_requires_authentication_and_equivalent_request(self):
        first = self.delegate(tid="dup", cost=5)
        same = self.delegate(tid="dup", cost=5)
        self.assertEqual(first["task_id"], same["task_id"])
        with self.assertRaises(O.PermissionDenied):
            self.h.delegate("dup", "code", "lead", "dev1", cost=5, actor_token="wrong")
        with self.assertRaises(O.OrchestrationError):
            self.delegate(tid="dup", cost=6)

    # HM-F007
    def test_parent_task_authority_required(self):
        peer = self.h.register_agent("peer", "local", ["code", "delegate"],
                                     permissions=["code", "delegate"], budget_limit=50)
        parent = self.delegate(tid="p", cost=1)
        with self.assertRaises(O.PermissionDenied):
            self.h.delegate("c", "code", "peer", "dev2", cost=0, parent_id=parent["task_id"],
                            actor_token=peer.token)

    # HM-F009
    def test_root_self_delegation_rejected(self):
        with self.assertRaises(O.OrchestrationError):
            self.delegate(tid="self", delegator="lead", agent="lead", cost=0)

    # HM-F010
    def test_complete_and_fail_authenticate_actor(self):
        self.delegate(tid="t1", cost=1)
        with self.assertRaises(O.PermissionDenied):
            self.h.complete("t1", "dev1", "wrong")
        with self.assertRaises(O.PermissionDenied):
            self.h.complete("t1", "dev2", self.dev2.token)
        with self.assertRaises(O.PermissionDenied):
            self.h.fail("t1", "dev1", "wrong", "boom")

    # HM-F011
    def test_terminal_tasks_cannot_be_settled_or_recovered_again(self):
        self.delegate(tid="t1", cost=1)
        self.h.complete("t1", "dev1", self.dev1.token, spent=1)
        with self.assertRaises(O.OrchestrationError):
            self.h.complete("t1", "dev1", self.dev1.token, spent=1)
        with self.assertRaises(O.OrchestrationError):
            self.h.fail("t1", "dev1", self.dev1.token, "late", actual_cost=0)
        self.delegate(tid="t2", cost=1)
        self.h.fail("t2", "dev1", self.dev1.token, "x", actual_cost=0)
        with self.assertRaises(O.OrchestrationError):
            self.h.complete("t2", "dev1", self.dev1.token, spent=1)

    # HM-F012 / HM-F013
    def test_failure_is_conservative_and_recovery_revalidates_policy(self):
        self.h.register_agent("code_noperm", "local", ["code"], permissions=[], budget_limit=50)
        self.delegate(tid="t1", cost=10)
        failed = self.h.fail("t1", "dev1", self.dev1.token, "crash")
        # Unknown cost keeps full estimate; replacement is reserved only within budget.
        self.assertEqual(failed["status"], "recovered_running")
        self.assertEqual(failed["agent_id"], "dev2")
        self.assertEqual(self.h.budget_status("dev1")["used"], 10)
        self.assertEqual(self.h.budget_status("dev2")["reserved"], 10)
        # Deactivate the remaining eligible worker; recovery must fail closed.
        self.h.set_agent_active("lead", self.lead.token, "dev2", False)
        self.delegate(tid="t2", cost=5)
        out = self.h.fail("t2", "dev1", self.dev1.token, "crash", actual_cost=0)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(self.h.budget_status("dev1")["used"], 10)  # actual_cost=0 refunded t2

    # HM-F014
    def test_consensus_requires_authenticated_voters_quorum_and_evidence(self):
        ballots = {
            "dev1": {"token": self.dev1.token, "choice": "a", "weight": 3, "evidence": "bench"},
            "dev2": {"token": self.dev2.token, "choice": "b", "weight": 1, "evidence": "probe"},
        }
        result = self.h.consensus(ballots, quorum=2)
        self.assertEqual(result["decision"], "a")
        self.assertEqual(result["minority"][0]["choice"], "b")
        with self.assertRaises(O.PermissionDenied):
            self.h.consensus({"dev1": {"token": "bad", "choice": "a", "evidence": "x"}})
        with self.assertRaises(O.OrchestrationError):
            self.h.consensus(ballots, quorum=3)
        bad = {"dev1": {"token": self.dev1.token, "choice": "a", "weight": 1, "evidence": ""}}
        with self.assertRaises(O.OrchestrationError):
            self.h.consensus(bad)

    # HM-F016 / HM-F017
    def test_handover_changes_authoritative_state_and_checks_preconditions(self):
        self.delegate(tid="t1", cost=1)
        with self.assertRaises(O.PermissionDenied):
            self.h.handover("t1", "genesis", "aetherius_one", "lead", self.lead.token)
        with self.assertRaises(O.PermissionDenied):
            self.h.handover("t1", "genesis", "aetherius_one", "dev1", self.dev1.token, user_selected=True)
        with self.assertRaises(O.OrchestrationError):
            self.h.handover("t1", "aetherius_one", "claude", "lead", self.lead.token, user_selected=True)
        O.register_orchestrator("claude", available=False)
        try:
            with self.assertRaises(O.OrchestrationError):
                self.h.handover("t1", "genesis", "claude", "lead", self.lead.token, user_selected=True)
        finally:
            O.register_orchestrator("claude", available=True)
        cp = self.h.handover("t1", "genesis", "aetherius_one", "lead", self.lead.token, user_selected=True)
        self.assertEqual(cp["current_orchestrator"], "aetherius_one")
        self.assertEqual(self.h.current_orchestrator(), "aetherius_one")
        h2 = O.UniversalHiveMind(self.root, max_depth=3, max_attempts=2, budget_limit=1000)
        self.assertEqual(h2.current_orchestrator(), "aetherius_one")
        self.assertEqual(h2.state_snapshot()["handover_generation"], 1)

    # HM-F018 / HM-F019
    def test_cross_hive_authenticates_sender_and_persists_replay_registry(self):
        payload = {"message_id": "m1", "body": "hello"}
        with self.assertRaises(O.PermissionDenied):
            self.h.cross_hive_message(payload, "hive.message", "lead", "wrong")
        with self.assertRaises(O.PermissionDenied):
            self.h.cross_hive_message(payload, "hive.message", "dev1", self.dev1.token)
        rec = self.h.cross_hive_message(payload, "hive.message", "lead", self.lead.token)
        self.assertEqual(rec["sender"], "lead")
        with self.assertRaises(O.OrchestrationError):
            self.h.cross_hive_message(payload, "hive.message", "lead", self.lead.token, seen=set())
        with self.assertRaises(O.OrchestrationError):
            self.h.cross_hive_message({"message_id": "m2"}, "hive.message", "lead", self.lead.token, depth=9)
        h2 = O.UniversalHiveMind(self.root, max_depth=3, max_attempts=2, budget_limit=1000)
        with self.assertRaises(O.OrchestrationError):
            h2.cross_hive_message(payload, "hive.message", "lead", self.lead.token)

    # HM-F020
    def test_state_and_tokens_survive_restart_without_leaking_hashes(self):
        self.delegate(tid="t1", cost=2)
        self.h.blackboard_write("dev1", self.dev1.token, "temperature", 21, source="sensor-a")
        self.h.remember("dev1", self.dev1.token, "pref", {"mode": "local"})
        h2 = O.UniversalHiveMind(self.root, max_depth=3, max_attempts=2, budget_limit=1000)
        self.assertEqual(h2.get_task("t1")["status"], "running")
        self.assertEqual(h2.blackboard_read("temperature")[0]["value"], 21)
        self.assertEqual(h2.recall("pref")["value"], {"mode": "local"})
        self.assertEqual(h2.budget_status("dev1")["reserved"], 2)
        snap = h2.state_snapshot()
        self.assertNotIn("token_hash", snap["agents"]["dev1"])
        # Old credentials remain valid against the reloaded token hashes.
        self.assertEqual(h2.complete("t1", "dev1", self.dev1.token, spent=2)["status"], "completed")

    # HM-F021
    def test_concurrent_reservations_are_serialized_without_overspend(self):
        errors = []

        def worker(i):
            try:
                self.h.delegate("c%d" % i, "code", "lead", "dev1", cost=1,
                                actor_token=self.lead.token)
            except Exception as e:  # pragma: no cover
                errors.append(e)
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        st = self.h.budget_status("dev1")
        self.assertEqual(st["reserved"], 8)
        self.assertLessEqual(st["used"] + st["reserved"], st["limit"])

    # HM-F024
    def test_owner_original_lineage_preserved(self):
        self.assertIn("hive-mind-rea-template", O.__doc__)
        self.assertIn("151e7ef36bcfd7e68533ca43019669e829b4805e", O.__doc__)
        self.assertIn("hive_mind_rea.py", O.__doc__)

    # HM-F025
    def test_team_blackboard_memory_and_local_provider_execution(self):
        team = self.h.assemble_team(["code", "review"], "lead", self.lead.token)
        self.assertIn("code", team["roles"])
        self.assertEqual(team["independent_critic"], "critic")
        self.h.blackboard_write("dev1", self.dev1.token, "k", 1, source="s1")
        w = self.h.blackboard_write("dev2", self.dev2.token, "k", 2, source="s2")
        self.assertEqual(len(w["contradictions"]), 1)
        self.h.remember("dev1", self.dev1.token, "note", "persisted")
        self.assertEqual(self.h.recall("note")["value"], "persisted")
        self.delegate(tid="exec", cost=3)
        seen = {}

        def adapter(req):
            seen["task_id"] = req["task_id"]
            seen["prompt"] = req["prompt"]
            return {"summary": "local deterministic result", "prompt": req["prompt"]}
        self.h.register_provider_adapter("claude", adapter, "lead", self.lead.token)
        out = self.h.execute_task("exec", "dev1", self.dev1.token, "do work")
        self.assertEqual(seen["task_id"], "exec")
        self.assertEqual(out["execution_count"], 1)
        self.assertEqual(out["result"]["summary"], "local deterministic result")
        self.assertEqual(self.h.complete("exec", "dev1", self.dev1.token, spent=3)["status"], "completed")


if __name__ == "__main__":
    unittest.main()
