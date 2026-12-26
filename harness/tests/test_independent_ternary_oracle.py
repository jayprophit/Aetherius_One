import itertools
import unittest

from harness import ternary as T


# --- independent reference implementation (never calls harness.ternary) ---
def ref_decode(digits):
    v = 0
    for d in digits:
        v = v * 3 + d
    return v


def ref_positional(digits):
    return sum(d * (3 ** i) for i, d in enumerate(reversed(digits)))


def ref_balanced(n):
    if n == 0:
        return [0]
    sign = 1 if n > 0 else -1
    m = abs(n)
    out = []
    while m > 0:
        r = m % 3
        if r in (0, 1):
            out.append(r)
            m //= 3
        else:
            out.append(-1)
            m = m // 3 + 1
    out.reverse()
    return [sign * d for d in out]


def ref_unbalanced(n):
    assert n >= 0
    if n == 0:
        return [0]
    out = []
    while n:
        out.append(n % 3)
        n //= 3
    return out[::-1]


class TestIndependentTernaryOracle(unittest.TestCase):
    """Independent mathematical oracle tests for INF-411 / INF-412 (software level)."""

    def test_balanced_encoding_matches_independent_reference(self):
        for n in range(-150, 151):
            got = T.int_to_balanced(n)
            self.assertEqual(got, ref_balanced(n), "encode mismatch for %d" % n)
            self.assertEqual(ref_decode(got), n)
            self.assertEqual(T.balanced_to_int(got), n)
            if n != 0:
                self.assertNotEqual(got[0], 0, "leading zero produced for %d" % n)

    def test_balanced_decode_against_independent_positional_sum(self):
        for n in range(-150, 151):
            code = ref_balanced(n)
            self.assertEqual(T.balanced_to_int(code), ref_positional(code))
            self.assertEqual(ref_positional(code), n)

    def test_exhaustive_six_trit_enumeration(self):
        values = set()
        for digits in itertools.product((-1, 0, 1), repeat=6):
            self.assertEqual(T.balanced_to_int(list(digits)), ref_positional(digits))
            values.add(ref_positional(digits))
        self.assertEqual(len(values), 3 ** 6)
        self.assertEqual(min(values), -364)
        self.assertEqual(max(values), 364)
        for n in (-364, 364):
            self.assertEqual(T.int_to_balanced(n), ref_balanced(n))

    def test_balanced_add_mul_negate_match_arithmetic(self):
        for a in range(-12, 13):
            da = ref_balanced(a)
            self.assertEqual(ref_positional(T.negate(da)), -a)
            for b in range(-12, 13):
                db = ref_balanced(b)
                self.assertEqual(ref_positional(T.add(da, db)), a + b, (a, b))
                self.assertEqual(ref_positional(T.multiply(da, db)), a * b, (a, b))

    def test_balanced_outputs_canonical_and_inputs_unchanged(self):
        for a in range(-20, 21):
            da = ref_balanced(a)
            for b in range(-20, 21):
                db = ref_balanced(b)
                snap_a, snap_b = list(da), list(db)
                for out in (T.add(da, db), T.multiply(da, db)):
                    self.assertTrue(all(d in (-1, 0, 1) for d in out))
                    if out != [0]:
                        self.assertNotEqual(out[0], 0)
                    self.assertEqual(out, ref_balanced(ref_positional(out)))
                self.assertEqual(da, snap_a)
                self.assertEqual(db, snap_b)

    def test_bounds_independently_derived(self):
        self.assertEqual(T.MAX_DIGITS, 10000)
        self.assertEqual(T.MAX_ABS, (3 ** 10000 - 1) // 2)
        self.assertEqual(T.MAX_UNBALANCED, 3 ** 10000 - 1)

    def test_unbalanced_reference_and_arithmetic_positional(self):
        for n in range(0, 121):
            got = T.int_to_unbalanced(n)
            self.assertEqual(got, ref_unbalanced(n))
            self.assertEqual(T.from_unbalanced(got), n)
        for a in range(0, 25):
            da = ref_unbalanced(a)
            for b in range(0, 25):
                db = ref_unbalanced(b)
                s = T.add_unbalanced(da, db)
                p = T.multiply_unbalanced(da, db)
                self.assertEqual(ref_positional(s), a + b)          # ORC-001 independent decode
                self.assertEqual(s, ref_unbalanced(a + b))          # independent canonical encoding
                self.assertEqual(ref_positional(p), a * b)
                self.assertEqual(p, ref_unbalanced(a * b))

    def test_invalid_inputs_rejected_independently(self):
        for bad in ([2], [-2], [True], [], [1, "0"], None):
            with self.assertRaises(ValueError):
                T.validate_digits(bad, True)
        for bad in ([-1], [3], [], [True]):
            with self.assertRaises(ValueError):
                T.validate_digits(bad, False)
        with self.assertRaises(ValueError):
            T.int_to_unbalanced(-1)
        with self.assertRaises(ValueError):
            T.int_to_balanced(True)

    def test_unbalanced_exhaustive_0_728_canonical_and_immutable(self):
        """INF-412-AC05: exhaustive 0..728 against the independent encoder, canonical output,
        strict-integer inputs and input immutability for both unbalanced arithmetic ops."""
        # exhaustive encode/decode over six-trit range (3**6 - 1 == 728)
        for n in range(0, 729):
            got = T.int_to_unbalanced(n)
            self.assertEqual(got, ref_unbalanced(n), "unbalanced encode mismatch for %d" % n)
            self.assertEqual(ref_positional(got), n, "independent positional decode mismatch for %d" % n)
            self.assertEqual(T.from_unbalanced(got), n)
            self.assertTrue(all(d in (0, 1, 2) and type(d) is int for d in got))
            if n:
                self.assertNotEqual(got[0], 0, "leading zero produced for %d" % n)
        # 728 == 3**6 - 1 -> six trits all 2
        self.assertEqual(T.int_to_unbalanced(728), ref_unbalanced(728))
        self.assertEqual(ref_unbalanced(728), [2, 2, 2, 2, 2, 2])
        # arithmetic correctness, canonical output and input immutability (0..24 pairs)
        for a in range(0, 25):
            da = ref_unbalanced(a)
            for b in range(0, 25):
                db = ref_unbalanced(b)
                a_before, b_before = list(da), list(db)
                s = T.add_unbalanced(da, db)
                p = T.multiply_unbalanced(da, db)
                self.assertEqual((da, db), (a_before, b_before), "inputs mutated for %d,%d" % (a, b))
                self.assertEqual(s, ref_unbalanced(a + b))
                self.assertEqual(p, ref_unbalanced(a * b))
                self.assertNotEqual(s[0], 0) if a + b else None
                self.assertNotEqual(p[0], 0) if a * b else None
        # boundary: sum landing exactly on 728 stays canonical
        self.assertEqual(T.add_unbalanced(ref_unbalanced(727), ref_unbalanced(1)), ref_unbalanced(728))
        # overflow past the registered size bound (MAX_UNBALANCED) is rejected
        max_digits = [2] * T.MAX_DIGITS
        with self.assertRaises(ValueError):
            T.add_unbalanced(max_digits, [1])
        with self.assertRaises(ValueError):
            T.multiply_unbalanced(max_digits, [2])
        # strict-integer / invalid inputs
        for bad in (-1, True, 1.0, "3", None):
            with self.assertRaises(ValueError):
                T.int_to_unbalanced(bad)
        for bad_digits in ([-1], [3], [True], [], [1, "0"], "01"):
            with self.assertRaises(ValueError):
                T.validate_digits(bad_digits, False)
        with self.assertRaises(ValueError):
            T.from_unbalanced([2] * (T.MAX_DIGITS + 1))

    def test_balanced_boundaries(self):
        m = T.MAX_ABS
        for n in (m, -m):
            code = T.int_to_balanced(n)
            self.assertEqual(T.balanced_to_int(code), n)
            self.assertEqual(code, ref_balanced(n))
        for n in (m + 1, -m - 1):
            with self.assertRaises(ValueError):
                T.int_to_balanced(n)


if __name__ == "__main__":
    unittest.main()
