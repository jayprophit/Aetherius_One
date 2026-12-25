import unittest

from harness import compute_reference as C

# Independently defined strong Kleene tables: -1 false, 0 unknown, 1 true.
NOT = {-1: 1, 0: 0, 1: -1}
AND = {(-1, -1): -1, (-1, 0): -1, (-1, 1): -1,
       (0, -1): -1, (0, 0): 0, (0, 1): 0,
       (1, -1): -1, (1, 0): 0, (1, 1): 1}
OR = {(-1, -1): -1, (-1, 0): 0, (-1, 1): 1,
      (0, -1): 0, (0, 0): 0, (0, 1): 1,
      (1, -1): 1, (1, 0): 1, (1, 1): 1}
V = (-1, 0, 1)


class TestIndependentKleeneLogic(unittest.TestCase):
    def test_all_21_truth_table_cases(self):
        for a in V:
            self.assertEqual(C.ternary_logic("logic_not", [a]), NOT[a])
        for (a, b) in AND:
            self.assertEqual(C.ternary_logic("logic_and", [a, b]), AND[(a, b)])
            self.assertEqual(C.ternary_logic("logic_or", [a, b]), OR[(a, b)])

    def test_algebraic_identities_from_independent_tables(self):
        for a in V:
            self.assertEqual(NOT[NOT[a]], a)                 # involution
            self.assertEqual(AND[(a, a)], a)                 # idempotence
            self.assertEqual(OR[(a, a)], a)
            self.assertEqual(AND[(a, 1)], a)                 # identity
            self.assertEqual(OR[(a, -1)], a)
            self.assertEqual(AND[(a, -1)], -1)               # annihilator
            self.assertEqual(OR[(a, 1)], 1)
            for b in V:
                self.assertEqual(AND[(a, b)], AND[(b, a)])   # commutativity
                self.assertEqual(OR[(a, b)], OR[(b, a)])
                # De Morgan: NOT(a AND b) == NOT a OR NOT b
                self.assertEqual(NOT[AND[(a, b)]], OR[(NOT[a], NOT[b])])
                self.assertEqual(NOT[OR[(a, b)]], AND[(NOT[a], NOT[b])])
                for c in V:
                    self.assertEqual(AND[(AND[(a, b)], c)], AND[(a, AND[(b, c)])])
                    self.assertEqual(OR[(OR[(a, b)], c)], OR[(a, OR[(b, c)])])
                    self.assertEqual(AND[(a, OR[(b, c)])], OR[(AND[(a, b)], AND[(a, c)])])
                    self.assertEqual(OR[(a, AND[(b, c)])], AND[(OR[(a, b)], OR[(a, c)])])

    def test_rejects_invalid_operands_operations_arity(self):
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_and", [-1])
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_not", [1, 1])
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_and", [2, 1])
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_and", [True, 1])
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_xor", [1, 1])
        with self.assertRaises(ValueError):
            C.ternary_logic("logic_and", "11")

    def test_non_mutating_and_unsupported_backend(self):
        ops = [-1, 0]
        C.ternary_logic("logic_and", ops)
        self.assertEqual(ops, [-1, 0])
        req = {"version": 1, "backend": "native-ternary-hardware", "operation": "logic_not",
               "operands": [{"format": "balanced-ternary", "digits": [1]}], "output_format": "balanced-ternary"}
        with self.assertRaises(ValueError):
            C.execute(req)


if __name__ == "__main__":
    unittest.main()
