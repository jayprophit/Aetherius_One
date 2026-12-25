import copy
import hashlib
import json
import unittest
from itertools import product

from harness import compute_reference as c, ternary as t


def request(op, operands, output=c.BALANCED, **overrides):
    return dict({"version": 1, "backend": c.BACKEND, "operation": op,
                 "operands": operands, "output_format": output}, **overrides)


class TestComputeReference(unittest.TestCase):
    def test_binary_known_vectors_and_range(self):
        vectors = {0: [0], -1: [1], 1: [0, 1], -2: [1, 0],
                   2: [0, 1, 0], -3: [1, 0, 1], 127: [0] + [1] * 7,
                   -128: [1] + [0] * 7}
        for n, bits in vectors.items():
            self.assertEqual(c.encode_binary(n), bits)
            self.assertEqual(c.decode_binary(bits), n)
            self.assertEqual(c.decode_binary([bits[0]] * 3 + bits), n)
        for n in range(-1024, 1025):
            self.assertEqual(c.decode_binary(c.encode_binary(n)), n)
        for n in (-t.MAX_UNBALANCED, t.MAX_UNBALANCED):
            self.assertEqual(c.decode_binary(c.encode_binary(n)), n)
        with self.assertRaises(ValueError):
            c.encode_binary(t.MAX_UNBALANCED + 1)
        with self.assertRaises(ValueError):
            c.decode_binary([1] + [0] * (c.MAX_BINARY_DIGITS - 1))

    def test_explicit_cross_format_conversion(self):
        for n in range(-50, 51):
            formats = c.FORMATS if n >= 0 else (c.BINARY, c.BALANCED)
            for a, b in product(formats, repeat=2):
                out = c.execute(request("convert", [c.encode(n, a)], b))
                self.assertEqual(out["result"], c.encode(n, b))
        self.assertEqual(c.execute(request("convert", [
            {"format": c.BINARY, "digits": [0, 1, 0, 1]}]))["result"],
            {"format": c.BALANCED, "digits": [1, -1, -1]})
        with self.assertRaises(ValueError):
            c.execute(request("convert", [c.encode(-1, c.BINARY)], c.UNBALANCED))
        with self.assertRaises(ValueError):
            c.execute(request("convert", [c.encode(t.MAX_UNBALANCED, c.UNBALANCED)]))

    def test_mixed_format_arithmetic(self):
        for a, b in product(range(-8, 9), repeat=2):
            aa, bb = c.encode(a, c.BINARY), c.encode(b, c.BALANCED)
            for fmt in (c.BINARY, c.BALANCED):
                for op, value in (("add", a + b), ("multiply", a * b)):
                    self.assertEqual(c.decode(c.execute(request(op, [aa, bb], fmt))["result"]), value)
            self.assertEqual(c.decode(c.execute(request("negate", [bb], c.BINARY))["result"]), -b)
        self.assertEqual(c.execute(request("add", [c.encode(2,c.UNBALANCED),
                         c.encode(2,c.BINARY)], c.UNBALANCED))["result"]["digits"], [1,1])
        with self.assertRaises(ValueError):
            c.execute(request("add", [c.encode(t.MAX_UNBALANCED, c.BINARY), c.encode(1, c.BALANCED)], c.BINARY))
        with self.assertRaises(ValueError):
            c.execute(request("multiply", [c.encode(t.MAX_ABS, c.BALANCED)] * 2))

    def test_complete_kleene_truth_tables(self):
        # Explicit tables independently specified (rows/columns false, unknown, true).
        and_table = [[-1,-1,-1],[-1,0,0],[-1,0,1]]
        or_table = [[-1,0,1],[0,0,1],[1,1,1]]
        for i, a in enumerate((-1,0,1)):
            aa = c.encode(a, c.BALANCED)
            self.assertEqual(c.execute(request("logic_not", [aa]))["result"]["digits"], [1-i])
            for j, b in enumerate((-1,0,1)):
                bb = c.encode(b, c.BALANCED)
                for op, table in (("logic_and", and_table), ("logic_or", or_table)):
                    self.assertEqual(c.execute(request(op, [aa, bb]))["result"]["digits"], [table[i][j]])
        for operand in (c.encode(1,c.BINARY), c.encode(2,c.BALANCED),
                        {"format":c.BALANCED,"digits":[0,1]}):
            with self.assertRaises(ValueError):
                c.execute(request("logic_not", [operand]))
        with self.assertRaises(ValueError):
            c.ternary_logic("logic_and", [True,0])
        with self.assertRaises(ValueError):
            c.execute(request("logic_not", [c.encode(1,c.BALANCED)], c.BINARY))

    def test_strict_shape_and_unsupported_backends(self):
        valid = request("convert", [c.encode(1,c.BINARY)])
        for updates in ({"version": True}, {"version": 2}, {"backend": "native-ternary"},
                        {"backend": "quantum"}, {"backend": []}, {"operation": "eval"},
                        {"operation": []}, {"output_format": []}, {"output_format": "float"},
                        {"operands": []}, {"operands": "1"}, {"operands": [1]},
                        {"extra": "not allowed"}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                c.execute(dict(valid, **updates))
        for record in ({"format": c.BINARY,"digits":[True]},
                       {"format": c.BINARY,"digits":[2]},
                       {"format": c.BINARY,"digits":[0] * (c.MAX_BINARY_DIGITS+1)},
                       {"format": c.BALANCED,"digits":[1]* (t.MAX_DIGITS+1)},
                       {"format": c.BALANCED,"digits":[]},
                       {"format": c.UNBALANCED,"digits":[-1]},
                       {"format": c.BINARY,"digits":(0,)},
                       {"format": [],"digits":[0]},
                       {"format": c.BINARY,"digits":[0],"extra":True}):
            with self.subTest(fmt=record["format"]), self.assertRaises(ValueError):
                c.execute(request("convert",[record]))
        for value in (None, [], {"version":1}):
            with self.assertRaises(ValueError):
                c.execute(value)

    def test_receipt_is_deterministic_and_not_a_mutating_operation(self):
        r = request("convert", [{"format":c.BINARY,"digits":[0,0,1]}])
        original = copy.deepcopy(r)
        a = c.execute(r)
        self.assertEqual(r, original)
        b = c.execute(request("convert",[c.encode(1,c.BINARY)]))
        self.assertEqual(a, b)
        self.assertEqual(a["execution_mode"], "classical-software-emulation")
        digest = b.pop("receipt_digest")
        self.assertEqual(digest, "sha256:" + hashlib.sha256(json.dumps(
            b, sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest())
        changed = c.execute(request("convert",[c.encode(2,c.BINARY)]))
        self.assertNotEqual(a["receipt_digest"], changed["receipt_digest"])


if __name__ == "__main__":
    unittest.main()
