import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import decision

STATE = {"payments": {"failed_days": 4}, "risk": 0.8, "support_tickets": 2}
RULES = [
    {"id": "w1", "when": {"path": "payments.failed_days", "op": "gte", "value": 3}, "answer": True, "weight": 1.0, "confidence": 0.9},
    {"id": "w2", "when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": True, "weight": 0.5},
    {"id": "w3", "when": {"path": "support_tickets", "op": "eq", "value": 0}, "answer": False, "weight": 1.0},  # does not match
    {"id": "w4", "when": {"path": "support_tickets", "op": "gte", "value": 2}, "answer": False, "weight": 1.0, "confidence": 0.4},
]
class TestLaya(unittest.TestCase):
    def test_weighted_winner_and_confidence(self):
        r = decision.evaluate_laya(STATE, {"id": "q", "type": "bool"}, RULES)
        self.assertEqual(r["answer"], True); self.assertFalse(r["unknown"]); self.assertEqual(r["engine"], "laya")
        # True score 0.9+0.5=1.4, False 0.4 -> conf 1.4/1.8
        self.assertAlmostEqual(r["confidence"], round(1.4 / 1.8, 4), places=4)

    def test_tie_is_unknown(self):
        rules = [{"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": True, "weight": 1.0},
                 {"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": False, "weight": 1.0}]
        r = decision.evaluate_laya(STATE, {"id": "q", "type": "bool"}, rules)
        self.assertTrue(r["unknown"]); self.assertIsNone(r["answer"])

    def test_margin_respected(self):
        rules = [{"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": True, "weight": 1.0},
                 {"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": False, "weight": 0.9}]
        self.assertFalse(decision.evaluate_laya(STATE, {"id": "q", "type": "bool"}, rules)["unknown"])
        self.assertTrue(decision.evaluate_laya(STATE, {"id": "q", "type": "bool"}, rules, margin=0.5)["unknown"])

    def test_negative_weights_can_veto(self):
        rules = [{"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": True, "weight": 1.0},
                 {"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": True, "weight": -3.0},
                 {"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": False, "weight": 0.5}]
        r = decision.evaluate_laya(STATE, {"id": "q", "type": "bool"}, rules)
        self.assertEqual(r["answer"], False)

    def test_choice_with_candidates_and_unknown(self):
        rules = [{"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": "escalate", "weight": 0.8},
                 {"when": {"path": "support_tickets", "op": "gte", "value": 5}, "answer": "ignore", "weight": 5.0}]
        r = decision.evaluate_laya(STATE, {"id": "q", "type": "choice", "choices": ["escalate", "ignore"]}, rules)
        self.assertEqual(r["answer"], "escalate")
        self.assertTrue(decision.evaluate_laya(STATE, {"id": "q", "type": "choice", "choices": ["escalate", "ignore"]}, [])["unknown"])

    def test_number_type_ignores_non_numeric_answer(self):
        rules = [{"when": {"path": "risk", "op": "gt", "value": 0.5}, "answer": "texty", "weight": 1.0}]
        self.assertTrue(decision.evaluate_laya(STATE, {"id": "q", "type": "number"}, rules)["unknown"])
