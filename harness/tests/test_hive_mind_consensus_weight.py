"""Regression evidence: consensus ballot weights must be bounded and policy-controlled.

Covers the stale open PR #3 finding (unbounded per-voter weight) against current main:
- MAX_CONSENSUS_WEIGHT bounds every ballot weight.
- An agent registered with voting_weight uses that policy weight; a caller may
  restate it but cannot override it.
- Rejection happens inside the state transaction before any consensus record is
  appended (atomic, no partial record).
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import hive_mind_orchestrator as O


class ConsensusWeightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.h = O.UniversalHiveMind(self.root, max_depth=3, max_attempts=2, budget_limit=1000)
        self.lead = self.h.register_agent("lead", "genesis", ["plan", "delegate"],
                                          permissions=["plan", "code", "delegate"], budget_limit=100)
        self.dev1 = self.h.register_agent("dev1", "claude", ["code"], permissions=["code"], budget_limit=50)
        self.dev2 = self.h.register_agent("dev2", "local", ["code"], permissions=["code"], budget_limit=50)

    def tearDown(self):
        self.tmp.cleanup()

    def _ballot(self, agent, choice, weight):
        return {"token": agent.token, "choice": choice, "weight": weight, "evidence": "bench"}

    def test_oversized_weight_is_rejected(self):
        for bad in (101, 10_000, 1_000_000):
            ballots = {"dev1": self._ballot(self.dev1, "a", bad)}
            with self.assertRaises(O.OrchestrationError):
                self.h.consensus(ballots)

    def test_bounded_weight_still_tallies(self):
        ballots = {"dev1": self._ballot(self.dev1, "a", 100),
                   "dev2": self._ballot(self.dev2, "b", 1)}
        res = self.h.consensus(ballots, quorum=2)
        self.assertEqual(res["decision"], "a")
        self.assertEqual(res["share"], 100 / 101.0)
        self.assertEqual(res["minority"][0]["choice"], "b")

    def test_rejection_is_atomic_no_record(self):
        before = len(self.h.state_snapshot().get("consensus_records", []))
        with self.assertRaises(O.OrchestrationError):
            self.h.consensus({"dev1": self._ballot(self.dev1, "a", 10_000)})
        after = len(self.h.state_snapshot().get("consensus_records", []))
        self.assertEqual(before, after)


class ConsensusPolicyWeightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = O.UniversalHiveMind(self.tmp.name, max_depth=3, max_attempts=2, budget_limit=1000)
        self.v1 = self.h.register_agent("v1", "claude", ["code"], permissions=["code"],
                                        budget_limit=50, voting_weight=7)
        self.v2 = self.h.register_agent("v2", "local", ["code"], permissions=["code"],
                                        budget_limit=50, voting_weight=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_registered_policy_weight_used_when_ballot_omits_weight(self):
        res = self.h.consensus({"v1": {"token": self.v1.token, "choice": "a", "evidence": "e"},
                                "v2": {"token": self.v2.token, "choice": "b", "evidence": "e"}}, quorum=2)
        self.assertEqual(res["decision"], "a")
        self.assertEqual(res["tally"], {"a": 7, "b": 1})

    def test_caller_supplied_weight_cannot_override_policy(self):
        before = len(self.h.state_snapshot().get("consensus_records", []))
        with self.assertRaises(O.OrchestrationError):
            self.h.consensus({"v1": {"token": self.v1.token, "choice": "a", "weight": 100, "evidence": "e"}})
        after = len(self.h.state_snapshot().get("consensus_records", []))
        self.assertEqual(before, after)

    def test_matching_supplied_weight_is_accepted(self):
        res = self.h.consensus({"v1": {"token": self.v1.token, "choice": "a", "weight": 7, "evidence": "e"}})
        self.assertEqual(res["tally"], {"a": 7})

    def test_invalid_registration_policy_weight_rejected(self):
        for bad in (0, -1, 101, True, 1.5, "7"):
            with self.assertRaises(O.OrchestrationError):
                self.h.register_agent("bad-" + str(bad), "local", ["code"], permissions=["code"],
                                      budget_limit=1, voting_weight=bad)

    def test_registration_without_policy_keeps_caller_bound_weights(self):
        # Agents registered without voting_weight keep caller-supplied weights
        # (still bounded by MAX_CONSENSUS_WEIGHT); existing tests rely on this.
        legacy = self.h.register_agent("legacy", "local", ["code"],
                                       permissions=["code"], budget_limit=1)
        self.assertIsNone(legacy.voting_weight)
        self.assertIsNone(self.h.get_agent("legacy")["voting_weight"])
        res = self.h.consensus({"legacy": {"token": legacy.token, "choice": "a",
                                            "weight": 3, "evidence": "e"}})
        self.assertEqual(res["tally"], {"a": 3})
        self.assertEqual(self.v1.voting_weight, 7)
        self.assertEqual(self.h.get_agent("v2")["voting_weight"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
