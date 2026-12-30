"""End-to-end executable tests for the Tri-Compute pathway (library -> virtual hardware -> kernel-facing adapter).

These are the first executable integration tests across the layers. They assert the verified
behaviour of software-emulated virtual ternary hardware and explicitly do NOT claim kernel-native
execution, native hardware or Tri-Compute qualification.
"""
import unittest

from harness import compute_reference as C
from harness import ternary as T
from harness import tri_compute_vm as VM


def req(program, memory=None):
    r = {"schema": VM.REQUEST_SCHEMA, "program": program}
    if memory is not None:
        r["memory"] = memory
    return r


class TriComputeEndToEndTests(unittest.TestCase):
    def test_end_to_end_arithmetic_program(self):
        res = VM.kernel_request(req(VM.program_for_add(5, 7, immediate=3)))
        self.assertTrue(res["ok"])
        self.assertEqual(res["registers"]["r3"]["value"], 12)
        self.assertEqual(res["registers"]["r5"]["value"], 36)
        arith = [e for e in res["trace"] if e["op"] in ("add", "mul")]
        self.assertEqual(len(arith), 2)
        for e in arith:
            self.assertRegex(e["receipt_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertTrue(VM.verify_trace(res))
        # cross-check against the accepted library directly (integration, not re-implementation)
        self.assertEqual(res["registers"]["r5"]["value"], T.balanced_to_int(T.multiply(
            T.add(T.int_to_balanced(5), T.int_to_balanced(7)), T.int_to_balanced(3))))

    def test_layer_and_non_claim_statements(self):
        res = VM.kernel_request(req(VM.program_for_add(1, 1)))
        self.assertIn("virtual", res["layer"])
        self.assertIn("kernel-native execution", res["not_claimed"])
        self.assertIn("physical ternary hardware", res["not_claimed"])
        self.assertIn("Tri-Compute qualification", res["not_claimed"])
        self.assertIn("no in-tree kernel", res["interface"])

    def test_determinism_and_trace_chain(self):
        a = VM.kernel_request(req(VM.program_for_add(9, -4, immediate=2)))
        b = VM.kernel_request(req(VM.program_for_add(9, -4, immediate=2)))
        self.assertEqual(a["trace_digest"], b["trace_digest"])
        self.assertEqual(a["registers"], b["registers"])
        tampered = dict(a, trace=[dict(a["trace"][0], op="mul")] + a["trace"][1:])
        self.assertFalse(VM.verify_trace(tampered))

    def test_virtual_memory_load_store(self):
        prog = [["ld", "r1", 3], ["li", "r2", C.BALANCED, 2], ["add", "r3", "r1", "r2"], ["st", "r3", 4], ["halt"]]
        res = VM.kernel_request(req(prog, memory={3: 21}))
        self.assertEqual(res["registers"]["r3"]["value"], 23)
        self.assertEqual(res["memory"]["4"], 23)
        self.assertEqual(res["memory"]["3"], 21)

    def test_logic_program(self):
        prog = [["li", "r1", C.BALANCED, -1], ["li", "r2", C.BALANCED, 0],
                ["and", "r3", "r1", "r2"], ["or", "r4", "r1", "r2"],
                ["not", "r5", "r1"], ["not", "r6", "r2"], ["halt"]]
        res = VM.kernel_request(req(prog))
        self.assertEqual(res["registers"]["r3"]["value"], -1)
        self.assertEqual(res["registers"]["r4"]["value"], 0)
        self.assertEqual(res["registers"]["r5"]["value"], 1)
        self.assertEqual(res["registers"]["r6"]["value"], 0)
        logic = [e for e in res["trace"] if e["op"] in ("and", "or", "not")]
        self.assertEqual(len(logic), 4)
        self.assertTrue(all(e["receipt_digest"].startswith("sha256:") for e in logic))

    def test_format_conversion_path(self):
        prog = [["li", "r1", C.BALANCED, 99], ["conv", "r1", C.BINARY], ["halt"]]
        res = VM.kernel_request(req(prog))
        self.assertEqual(res["registers"]["r1"]["format"], C.BINARY)
        self.assertEqual(res["registers"]["r1"]["value"], 99)
        prog2 = [["li", "r1", C.BALANCED, 99], ["conv", "r1", C.UNBALANCED], ["halt"]]
        res2 = VM.kernel_request(req(prog2))
        self.assertEqual(C.decode({"format": C.UNBALANCED, "digits": res2["registers"]["r1"]["digits"]}), 99)

    def test_negative_unbalanced_conversion_rejected(self):
        with self.assertRaises(ValueError):
            VM.kernel_request(req([["li", "r1", C.BALANCED, -5], ["conv", "r1", C.UNBALANCED], ["halt"]]))

    def test_invalid_programs_rejected_with_step(self):
        cases = [
            ([["nop"]], "unknown instruction"),
            ([["add", "r1", "r2"]], "expects 3 operands"),
            ([["li", "x1", C.BALANCED, 1]], "invalid register name"),
            ([["add", "r3", "r1", "r2"]], "read before write"),
            ([["ld", "r1", 9]], "unmapped memory address"),
            ([["li", "r1", "octal", 1]], "unsupported format"),
            ([["li", "r1", C.BALANCED, 1.5]], "strict integer"),
        ]
        for prog, msg in cases:
            with self.assertRaises(VM.TriComputeError) as ctx:
                VM.kernel_request(req(prog))
            self.assertIn(msg, str(ctx.exception))

    def test_logic_operand_must_be_trit(self):
        with self.assertRaises(VM.TriComputeError) as ctx:
            VM.kernel_request(req([["li", "r1", C.BALANCED, 2], ["not", "r2", "r1"], ["halt"]]))
        self.assertIn("single trits", str(ctx.exception))
        self.assertEqual(ctx.exception.step, 1)

    def test_halt_stops_execution_and_no_input_mutation(self):
        prog = [["li", "r1", C.BALANCED, 1], ["halt"], ["li", "r2", C.BALANCED, 2]]
        snapshot = [list(x) for x in prog]
        res = VM.kernel_request(req(prog))
        self.assertEqual(res["steps"], 2)
        self.assertNotIn("r2", res["registers"])
        self.assertEqual(prog, snapshot)

    def test_kernel_request_schema_validation(self):
        with self.assertRaises(VM.TriComputeError):
            VM.kernel_request({"schema": "something/else", "program": [["halt"]]})
        with self.assertRaises(VM.TriComputeError):
            VM.kernel_request({"schema": VM.REQUEST_SCHEMA, "program": [["halt"]], "extra": 1})
        with self.assertRaises(VM.TriComputeError):
            VM.kernel_request({"schema": VM.REQUEST_SCHEMA, "program": []})

    def test_overflow_boundary_propagates(self):
        big = T.MAX_ABS
        with self.assertRaises(ValueError):
            VM.kernel_request(req([["li", "r1", C.BALANCED, big], ["li", "r2", C.BALANCED, 1],
                                   ["add", "r3", "r1", "r2"], ["halt"]]))


if __name__ == "__main__":
    unittest.main()
