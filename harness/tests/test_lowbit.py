import os
import random
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import lowbit


def naive_dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class PackingTests(unittest.TestCase):
    def test_pack_roundtrip_non_word_sizes(self):
        rng = random.Random(7)
        for n in (0, 1, 5, 63, 64, 65, 130):
            bits = [rng.randint(0, 1) for _ in range(n)]
            self.assertEqual(lowbit.unpack_bits(lowbit.pack_bits(bits), n), bits)

    def test_binary_signs_roundtrip_and_rejects_zero(self):
        vals = [-1, 1, 1, -1, 1]
        self.assertEqual(lowbit.unpack_binary_signs(lowbit.pack_binary_signs(vals), len(vals)), vals)
        with self.assertRaises(ValueError):
            lowbit.pack_binary_signs([0, 1])

    def test_ternary_roundtrip(self):
        vals = [-1, 0, 1, 1, 0, -1, 0]
        pos, neg = lowbit.pack_ternary(vals)
        self.assertEqual(lowbit.unpack_ternary(pos, neg, len(vals)), vals)
        with self.assertRaises(ValueError):
            lowbit.pack_ternary([2])
        with self.assertRaises(ValueError):
            lowbit.pack_bits([2])


class KernelTests(unittest.TestCase):
    def test_binary_dot_matches_naive_all_sizes(self):
        rng = random.Random(42)
        for n in (1, 7, 64, 65, 200):
            a = [rng.choice([-1, 1]) for _ in range(n)]
            b = [rng.choice([-1, 1]) for _ in range(n)]
            got = lowbit.binary_dot(lowbit.pack_binary_signs(a), lowbit.pack_binary_signs(b), n)
            self.assertEqual(got, naive_dot(a, b), n)

    def test_ternary_dot_matches_naive_with_zeros(self):
        rng = random.Random(99)
        for n in (1, 8, 64, 129):
            w = [rng.choice([-1, 0, 1]) for _ in range(n)]
            x = [rng.choice([-1, 1]) for _ in range(n)]
            pos, neg = lowbit.pack_ternary(w)
            got = lowbit.ternary_dot(pos, neg, lowbit.pack_binary_signs(x), n)
            self.assertEqual(got, naive_dot(w, x), n)

    def test_gemv(self):
        rng = random.Random(5)
        n = 37
        x = [rng.choice([-1, 1]) for _ in range(n)]
        xb = lowbit.pack_binary_signs(x)
        rows_b = [lowbit.pack_binary_signs([rng.choice([-1, 1]) for _ in range(n)]) for _ in range(4)]
        expected = [[sum(a * b for a, b in zip(lowbit.unpack_binary_signs(r, n), x)) for r in rows_b]]
        self.assertEqual([lowbit.binary_gemv(rows_b, xb, n)], expected)
        rows_t = [lowbit.pack_ternary([rng.choice([-1, 0, 1]) for _ in range(n)]) for _ in range(3)]
        got_t = lowbit.ternary_gemv(rows_t, xb, n)
        for i, row in enumerate(rows_t):
            self.assertEqual(got_t[i], naive_dot(lowbit.unpack_ternary(row[0], row[1], n), x))

    def test_errors(self):
        with self.assertRaises(ValueError):
            lowbit.binary_dot(0, 0, -1)
        with self.assertRaises(ValueError):
            lowbit.ternary_dot(1, 1, 0, 4)  # overlapping masks
        with self.assertRaises(ValueError):
            lowbit.ternary_dot(1 << 6, 0, 0, 6)  # wider than n


class QuantizeRouterTests(unittest.TestCase):
    def test_quantize(self):
        bits, n = lowbit.quantize_binary_row([0.3, -0.2, 0.0, 1.0])
        self.assertEqual(n, 4)
        self.assertEqual(lowbit.unpack_binary_signs(bits, n), [1, -1, 1, 1])
        pos, neg, n = lowbit.quantize_ternary_row([0.9, 0.1, -0.8, 0.0], 0.5)
        self.assertEqual(lowbit.unpack_ternary(pos, neg, n), [1, 0, -1, 0])

    def test_router_is_deterministic_and_explains(self):
        r = lowbit.PrecisionRouter()
        self.assertEqual(r.route(task="chat", memory_budget_mb=256).precision, "binary")
        self.assertEqual(r.route(task="chat", memory_budget_mb=1024).precision, "ternary")
        self.assertEqual(r.route(task="chat", memory_budget_mb=4096).precision, "int8")
        self.assertEqual(r.route(task="train", needs_training=True).precision, "bf16")
        self.assertEqual(r.route(task="finance", accuracy_sensitive=True).precision, "bf16")
        d = r.route(task="chat", memory_budget_mb=4096)
        self.assertEqual(d, r.route(task="chat", memory_budget_mb=4096))
        self.assertTrue(d.reason)
        with self.assertRaises(ValueError):
            r.route(task="")
        with self.assertRaises(ValueError):
            r.route(task="chat", memory_budget_mb=0)
        with self.assertRaises(ValueError):
            lowbit.PrecisionRouter(allowed=("float128",))
        tight = lowbit.PrecisionRouter(allowed=("int8",))
        self.assertEqual(tight.route(task="chat", memory_budget_mb=128).precision, "int8")


if __name__ == "__main__":
    unittest.main()
