import hashlib
import json
import unittest

from harness import compute_reference as C

BIN, BAL, UNB = C.BINARY, C.BALANCED, C.UNBALANCED
V, BACKEND = C.VERSION, C.BACKEND


def ref_balanced(n):
    if n == 0:
        return [0]
    sign = 1 if n > 0 else -1
    m = abs(n)
    out = []
    while m:
        r = m % 3
        if r in (0, 1):
            out.append(r); m //= 3
        else:
            out.append(-1); m = m // 3 + 1
    out.reverse()
    return [sign * d for d in out]


def ref_unbalanced(n):
    if n == 0:
        return [0]
    out = []
    while n:
        out.append(n % 3); n //= 3
    return out[::-1]


def ref_bin(n):
    if n == 0:
        return [0]
    if n > 0:
        bits = bin(n)[2:]
        return [0] + [int(b) for b in bits]
    width = (~n).bit_length() + 1
    u = (1 << width) + n
    return [(u >> s) & 1 for s in range(width - 1, -1, -1)]


def ref_bin_decode(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    if bits[0]:
        v -= 1 << len(bits)
    return v


def ref_encode(n, fmt):
    if fmt == BIN:
        return {"format": BIN, "digits": ref_bin(n)}
    if fmt == BAL:
        return {"format": BAL, "digits": ref_balanced(n)}
    return {"format": UNB, "digits": ref_unbalanced(n)}


def request(op, operands, out_fmt="balanced-ternary"):
    return {"version": V, "backend": BACKEND, "operation": op, "operands": operands, "output_format": out_fmt}


class TestIndependentConversionOracle(unittest.TestCase):
    def test_binary_reference_matches_independent_positional(self):
        for n in range(-65, 66):
            bits = C.encode_binary(n)
            self.assertEqual(bits, ref_bin(n), n)
            self.assertEqual(ref_bin_decode(bits), n)
            self.assertEqual(C.decode_binary(bits), n)
            self.assertEqual(bits[0], 1 if n < 0 else 0)

    def test_ternary_reference_encoders_and_decoders(self):
        for n in range(-80, 81):
            self.assertEqual(C.encode(n, BAL)["digits"], ref_balanced(n))
            self.assertEqual(C.decode({"format": BAL, "digits": ref_balanced(n)}), n)
            if n >= 0:
                self.assertEqual(C.encode(n, UNB)["digits"], ref_unbalanced(n))
                self.assertEqual(C.decode({"format": UNB, "digits": ref_unbalanced(n)}), n)

    def test_all_nine_format_directions_compatible(self):
        for n in (-12, -1, 0, 1, 7, 40):
            for src in (BIN, BAL, UNB):
                if src == UNB and n < 0:
                    continue
                for dst in (BIN, BAL, UNB):
                    if dst == UNB and n < 0:
                        continue
                    r = C.execute(request("convert", [ref_encode(n, src)], dst))
                    self.assertEqual(r["result"], ref_encode(n, dst), (n, src, dst))

    def test_rejections(self):
        neg = ref_encode(-1, BAL)
        with self.assertRaises(ValueError):
            C.execute(request("convert", [neg], UNB))
        with self.assertRaises(ValueError):
            C.execute(request("convert", [neg], "native-ternary-x"))
        with self.assertRaises(ValueError):
            C.execute({"version": V, "backend": "native-ternary", "operation": "convert",
                       "operands": [neg], "output_format": BAL})

    def test_signed_boundaries_and_canonical(self):
        for n in (-100, -99, -32, -1, 0, 1, 31, 32):
            enc = C.execute(request("convert", [ref_encode(n, BIN)], BAL))["result"]["digits"]
            self.assertEqual(enc, ref_balanced(n))
            if n != 0:
                self.assertNotEqual(enc[0], 0)
        self.assertEqual(C.encode_binary(-1), [1])
        self.assertEqual(C.encode_binary(0), [0])
        self.assertEqual(C.encode_binary(1), [0, 1])
        self.assertEqual(C.encode_binary(-2), [1, 0])

    def test_receipt_digest_independently_recomputed_and_non_mutating(self):
        operands = [ref_encode(-3, BAL), ref_encode(5, BAL)]
        snap = json.dumps(operands, sort_keys=True)
        r = C.execute(request("add", operands))
        self.assertEqual(r["execution_mode"], "classical-software-emulation")
        self.assertEqual(r["result"]["digits"], ref_balanced(2))
        body = {k: r[k] for k in ("version", "backend", "execution_mode", "operation", "operands", "result")}
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.assertEqual(r["receipt_digest"], "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest())
        self.assertEqual(json.dumps(operands, sort_keys=True), snap)
        self.assertNotIn("signature", r)


if __name__ == "__main__":
    unittest.main()
