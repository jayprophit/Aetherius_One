"""Bounded residual qualification for INF-411..414 (checkpoint 037 batch).

Independent reference tables/encoders only; production is exercised, never used
to derive expected values. STRICT int digit checks reject bool (type is int).
"""
import copy
import hashlib
import json
import unittest

from harness import compute_reference as C
from harness import ternary as T

V = (-1, 0, 1)
NOT = {-1: 1, 0: 0, 1: -1}
AND = {(-1, -1): -1, (-1, 0): -1, (-1, 1): -1, (0, -1): -1, (0, 0): 0, (0, 1): 0,
       (1, -1): -1, (1, 0): 0, (1, 1): 1}
OR = {(-1, -1): -1, (-1, 0): 0, (-1, 1): 1, (0, -1): 0, (0, 0): 0, (0, 1): 1,
      (1, -1): 1, (1, 0): 1, (1, 1): 1}
MAX_BAL = (3 ** 10000 - 1) // 2
MAX_UNB = 3 ** 10000 - 1


def ref_unbalanced(n):
    if n == 0:
        return [0]
    out = []
    while n:
        out.append(n % 3); n //= 3
    return out[::-1]


class TestResidualQualification(unittest.TestCase):
    # ---- ORC-002 / ORC-004 unsigned residuals ----
    def test_unsigned_six_trit_exhaustive_domain(self):
        seen = set()
        for n in range(729):
            d = ref_unbalanced(n)
            self.assertTrue(1 <= len(d) <= 6 and all(type(x) is int and x in (0, 1, 2) for x in d))
            self.assertEqual(T.int_to_unbalanced(n), d)
            self.assertEqual(T.from_unbalanced(d), n)
            self.assertTrue(all(type(x) is int for x in T.int_to_unbalanced(n)))
            seen.add(tuple(d))
        self.assertEqual(len(seen), 729)
        self.assertEqual(min(T.from_unbalanced(ref_unbalanced(n)) for n in range(729)), 0)
        self.assertEqual(T.from_unbalanced(ref_unbalanced(728)), 728)
        # MQ-001: all 729 fixed-width six-trit tuples incl. leading zeros
        vals = set()
        for tup in __import__("itertools").product((0, 1, 2), repeat=6):
            d = list(tup)
            expect = sum(d[i] * 3 ** (5 - i) for i in range(6))
            self.assertEqual(T.from_unbalanced(d), expect)
            vals.add(T.from_unbalanced(d))
        self.assertEqual(vals, set(range(729)))

    def test_unsigned_and_balanced_outputs_strict_int_and_immutable(self):
        for a in (0, 1, 2, 10, 100):
            for b in (0, 3, 40):
                da, db = T.int_to_unbalanced(a), T.int_to_unbalanced(b)
                sa, sb = list(da), list(db)
                r = T.add_unbalanced(da, db)
                self.assertTrue(all(type(x) is int and x in (0, 1, 2) for x in r))
                self.assertEqual(T.from_unbalanced(r), a + b)
                self.assertEqual(da, sa); self.assertEqual(db, sb)
                m = T.multiply_unbalanced(da, db)
                self.assertTrue(all(type(x) is int for x in m))
                self.assertEqual(T.from_unbalanced(m), a * b)
                self.assertEqual(da, sa); self.assertEqual(db, sb)
        for a in (-20, -1, 0, 1, 25):
            ba = T.int_to_balanced(a)
            snap = list(ba)
            p = T.add(ba, [1])
            self.assertTrue(all(type(x) is int and x in (-1, 0, 1) for x in p))
            self.assertEqual(ba, snap)
            neg = T.negate(ba)
            self.assertEqual(ba, snap)
            self.assertEqual(T.balanced_to_int(neg), -a)
            self.assertTrue(all(type(x) is int for x in neg))

    # ---- INF-413 composed production operations ----
    def _prod_exec(self, op, vals, out_fmt=C.BALANCED):
        req = {"version": C.VERSION, "backend": C.BACKEND, "operation": op,
               "operands": [{"format": C.BALANCED, "digits": [v]} for v in vals],
               "output_format": out_fmt}
        snap = copy.deepcopy(req)
        r = C.execute(req)
        self.assertEqual(req, snap)
        self.assertEqual(r["result"]["format"], out_fmt)
        self.assertTrue(all(type(x) is int for x in r["result"]["digits"]))
        return r

    def test_composed_logic_via_execute_and_absorption(self):
        for a in V:
            for b in V:
                for c in V:
                    # NOT(a AND b) composed through production execute
                    inner = self._prod_exec("logic_and", [a, b])["result"]["digits"][0]
                    outer = self._prod_exec("logic_not", [inner])["result"]["digits"][0]
                    self.assertEqual(outer, NOT[AND[(a, b)]])
                    r_or = self._prod_exec("logic_or", [a, b])["result"]["digits"][0]
                    r_and = self._prod_exec("logic_and", [a, b])["result"]["digits"][0]
                    self.assertEqual(r_or, OR[(a, b)])
                    self.assertEqual(r_and, AND[(a, b)])
                    # absorption a AND (a OR b) == a ; a OR (a AND b) == a
                    self.assertEqual(AND[(a, OR[(a, b)])], a)
                    self.assertEqual(OR[(a, AND[(a, b)])], a)
                    absn = self._prod_exec("logic_and", [a, r_or])["result"]["digits"][0]
                    self.assertEqual(absn, a)
                    abso = self._prod_exec("logic_or", [a, r_and])["result"]["digits"][0]
                    self.assertEqual(abso, a)
                    # MQ-004: genuine three-operand composition using c
                    bc_or = self._prod_exec("logic_or", [b, c])["result"]["digits"][0]
                    self.assertEqual(bc_or, OR[(b, c)])
                    top = self._prod_exec("logic_and", [a, bc_or])["result"]["digits"][0]
                    self.assertEqual(top, AND[(a, OR[(b, c)])])
                    self.assertIs(type(top), int)
                    self.assertIs(type(C.ternary_logic("logic_and", [a, b])), int)
        # unknown semantics preserved: unknown AND false = false, unknown OR true = true
        self.assertEqual(C.ternary_logic("logic_and", [0, -1]), -1)
        self.assertEqual(C.ternary_logic("logic_or", [0, 1]), 1)
        self.assertEqual(C.ternary_logic("logic_not", [0]), 0)

    # ---- INF-414 boundary, sign extension, determinism ----
    def test_conversion_bounds_and_overflow(self):
        self.assertEqual(T.MAX_ABS, MAX_BAL)
        self.assertEqual(T.MAX_UNBALANCED, MAX_UNB)
        top = C.encode_binary(MAX_UNB - 1)
        self.assertTrue(all(type(x) is int and x in (0, 1) for x in top))
        self.assertEqual(C.decode_binary(top), MAX_UNB - 1)
        top_bits = C.encode_binary(MAX_UNB)
        self.assertEqual(top_bits, ref_bin_min(MAX_UNB))
        self.assertEqual(ref_bin_decode(top_bits), MAX_UNB)
        with self.assertRaises(ValueError):
            C.encode_binary(MAX_UNB + 1)
        with self.assertRaises(ValueError):
            C.execute({"version": C.VERSION, "backend": C.BACKEND, "operation": "convert",
                       "operands": [C.encode(-1, C.BALANCED)], "output_format": C.UNBALANCED})

    def test_sign_extension_and_canonical_shortest(self):
        self.assertEqual(C.decode_binary([0, 0, 1]), 1)
        self.assertEqual(C.decode_binary([1, 1, 1, 0]), -2)
        self.assertEqual(C.decode_binary([1, 1, 1]), -1)
        for n in (-33, -32, -1, 0, 1, 32, 33):
            bits = C.encode_binary(n)
            self.assertEqual(bits, ref_bin_min(n))
            self.assertEqual(C.decode_binary([0] + bits if n >= 0 else [1] + bits), n)

    def test_repeated_receipts_identical_and_request_immutable(self):
        req = {"version": C.VERSION, "backend": C.BACKEND, "operation": "multiply",
               "operands": [{"format": C.BALANCED, "digits": [1, 0]},
                            {"format": C.BALANCED, "digits": [-1, 1]}],
               "output_format": C.BINARY}
        snap = json.dumps(req, sort_keys=True)
        r1 = C.execute(req)
        r2 = C.execute(req)
        self.assertEqual(r1, r2)
        self.assertEqual(json.dumps(req, sort_keys=True), snap)
        body = {k: r1[k] for k in ("version", "backend", "execution_mode", "operation", "operands", "result")}
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.assertEqual(r1["receipt_digest"], "sha256:" + hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(ref_bin_decode(r1["result"]["digits"]), -6)  # independent positional 3 * (-2)
        self.assertTrue(all(type(x) is int for x in r1["result"]["digits"]))


def ref_bin_decode(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    if bits[0]:
        v -= 1 << len(bits)
    return v


def ref_bin_min(n):
    if n == 0:
        return [0]
    if n > 0:
        return [0] + [int(b) for b in bin(n)[2:]]
    w = (~n).bit_length() + 1
    u = (1 << w) + n
    return [(u >> s) & 1 for s in range(w - 1, -1, -1)]


if __name__ == "__main__":
    unittest.main()
