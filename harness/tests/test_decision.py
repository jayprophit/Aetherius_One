import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import decision

STATE = {"payments": {"failed_days": 3, "method": "card"}, "sales": 0, "logs": ["error: timeout", "info: ok"], "user": {"vip": True}}
RULES = [
    {"id": "urgent-rule", "when": {"path": "payments.failed_days", "op": "gte", "value": 3}, "answer": True, "confidence": 0.95},
    {"id": "no-sales-rule", "when": {"path": "sales", "op": "lte", "value": 0}, "answer": True},
    {"id": "bad-rule-missing", "when": {"path": "nope.missing", "op": "eq", "value": 1}, "answer": True},
    {"id": "type-mismatch", "when": {"path": "user.vip", "op": "truthy"}, "answer": "not-a-bool"},
    {"id": "choice-rule", "when": {"path": "payments.method", "op": "in", "value": ["card", "bank"]}, "answer": "review-card", "confidence": 0.8},
    {"id": "number-rule", "when": {"path": "payments.failed_days", "op": "gt", "value": 2}, "answer": 3, "confidence": 0.9},
    {"id": "text-rule", "when": {"path": "logs", "op": "contains", "value": "error: timeout"}, "answer": "timeout-seen"},
    {"id": "regex-rule", "when": {"path": "payments.method", "op": "matches", "value": "^ca"}, "answer": "card-like"},
    {"id": "multi-when", "when": [{"path": "payments.failed_days", "op": "gte", "value": 1}, {"path": "user.vip", "op": "truthy"}], "answer": True, "confidence": 0.7},
]

class TestDecision(unittest.TestCase):
    def test_bool_question_answered_by_first_matching_rule(self):
        r = decision.evaluate(STATE, {"id": "q1", "type": "bool"}, RULES)
        # type-mismatch rule (answer str) is skipped; urgent-rule matches first
        self.assertEqual(r["answer"], True); self.assertEqual(r["rule"], "urgent-rule"); self.assertEqual(r["confidence"], 0.95); self.assertFalse(r["unknown"])

    def test_noul_alias(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "noul"}, RULES)
        self.assertEqual(r["answer"], True)

    def test_choice_question(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "choice", "choices": ["review-card", "none"]}, RULES)
        self.assertEqual(r["answer"], "review-card"); self.assertEqual(r["rule"], "choice-rule")

    def test_choice_validation_rejects_answer_not_in_choices(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "choice", "choices": ["only-this"]}, RULES)
        # choice mismatches skipped; bool rules aren't choice valid → unknown
        self.assertTrue(r["unknown"]); self.assertIsNone(r["answer"])

    def test_number_question(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "number"}, RULES)
        self.assertEqual(r["answer"], 3); self.assertEqual(r["rule"], "number-rule")

    def test_text_question_and_regex(self):
        # ordered rules: the first rule with a *type-valid* answer wins; a string answer is valid for a text question
        r = decision.evaluate(STATE, {"id": "q", "type": "text"}, RULES)
        self.assertEqual(r["rule"], "type-mismatch"); self.assertEqual(r["answer"], "not-a-bool")  # proves order matters
        r_text = decision.evaluate(STATE, {"id": "q", "type": "text"}, [x for x in RULES if x["id"] == "text-rule"])
        self.assertEqual(r_text["answer"], "timeout-seen"); self.assertEqual(r_text["rule"], "text-rule")
        r2 = decision.evaluate(STATE, {"id": "q", "type": "text", "choices": None}, [r for r in RULES if r["id"] == "regex-rule"])
        self.assertEqual(r2["answer"], "card-like")

    def test_multi_condition_all_required(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "bool"}, [r for r in RULES if r["id"] == "multi-when"])
        self.assertEqual(r["answer"], True); self.assertEqual(r["confidence"], 0.7)
        r2 = decision.evaluate({"payments": {"failed_days": 1}, "user": {"vip": False}}, {"id": "q", "type": "bool"}, RULES)
        self.assertTrue(r2["unknown"])  # payment >=3 false, vip false, no match

    def test_unknown_state_is_not_guessed(self):
        r = decision.evaluate({}, {"id": "q", "type": "bool"}, RULES)
        self.assertTrue(r["unknown"]); self.assertIsNone(r["answer"]); self.assertEqual(r["confidence"], 0.0)

    def test_invalid_rule_op_is_ignored_not_crashing(self):
        r = decision.evaluate(STATE, {"id": "q", "type": "bool"}, [{"id": "bad", "when": {"path": "sales", "op": "wat"}, "answer": True}, {"id": "ok", "when": {"path": "sales", "op": "eq", "value": 0}, "answer": True}])
        self.assertEqual(r["rule"], "ok")

    def test_run_batch(self):
        out = decision.run(STATE, [{"id": "a", "type": "bool"}, {"id": "b", "type": "number"}], RULES)
        self.assertEqual(set(out), {"a", "b"}); self.assertTrue(out["a"]["answer"]); self.assertEqual(out["b"]["answer"], 3)

    def test_no_tokens_no_network_by_design(self):
        src = open(os.path.join(os.path.dirname(__file__), "..", "decision.py")).read()
        self.assertNotIn("fetch", src); self.assertNotIn("urllib", src); self.assertNotIn("http", src)
