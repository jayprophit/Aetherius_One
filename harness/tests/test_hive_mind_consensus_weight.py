"""Baseline test: consensus ballot weights must be bounded (finding: unbounded weight)."""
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
