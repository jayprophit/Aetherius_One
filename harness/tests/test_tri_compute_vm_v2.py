"""Stage 46 tests: control flow, call stack, compare, exceptions, assembler for the virtual ternary processor."""
import unittest

from harness import compute_reference as C
from harness import tri_compute_vm as VM


def run_text(text, **kw):
    prog, _ = VM.assemble(text)
    req = {"schema": VM.REQUEST_SCHEMA, "program": prog}
    req.update(kw)
    return VM.kernel_request(req)


class ControlFlowTests(unittest.TestCase):
    def test_v1_linear_program_still_works(self):
        res = VM.kernel_request({"schema": VM.REQUEST_SCHEMA, "program": VM.program_for_add(5, 7, 3)})
        self.assertEqual(res["registers"]["r5"]["value"], 36)
        self.assertEqual(res["isa_version"], VM.ISA_VERSION)

    def test_loop_sum_one_to_five(self):
        res = run_text("""
            li r1 bal 5
            li r2 bal 0
            li r3 bal 1
        loop:
            add r2 r2 r1
            neg r4 r3
            add r1 r1 r4
            jnz r1 loop
            halt
        """)
        self.assertEqual(res["registers"]["r2"]["value"], 15)
        self.assertEqual(res["registers"]["r1"]["value"], 0)
        taken = [e for e in res["trace"] if e["op"] == "jnz"]
        self.assertEqual(sum(1 for e in taken if e["taken"]), 4)
        self.assertTrue(VM.verify_trace(res))
        self.assertEqual(res["steps"], 3 + 5 * 4 + 1)  # init(3) + 5 iterations x 4 + final halt

    def test_call_and_return(self):
        res = run_text("""
            li r1 bal 4
            call inc
            halt
        inc:
            li r2 bal 1
            add r1 r1 r2
            ret
        """)
        self.assertEqual(res["registers"]["r1"]["value"], 5)
        self.assertEqual(res["call_stack_depth"], 0)
        self.assertEqual([e["op"] for e in res["trace"]], ["li", "call", "li", "add", "ret", "halt"])

    def test_compare_and_conditional_branch(self):
        res = run_text("""
            li r1 bal 2
            li r2 bal 3
            cmp r3 r1 r2
            jlt r3 less
            li r4 bal 5
            halt
        less:
            li r4 bal 9
            halt
        """)
        self.assertEqual(res["registers"]["r3"]["value"], -1)
        self.assertEqual(res["registers"]["r4"]["value"], 9)
        res2 = run_text("li r1 bal 5\nli r2 bal 3\ncmp r3 r1 r2\nli r4 bal 1\ncmp r5 r1 r1\nhalt")
        self.assertEqual(res2["registers"]["r3"]["value"], 1)
        self.assertEqual(res2["registers"]["r5"]["value"], 0)

    def test_jz_branch(self):
        res = run_text("""
            li r1 bal 0
            jz r1 target
            li r2 bal 7
            halt
        target:
            li r2 bal 3
            halt
        """)
        self.assertEqual(res["registers"]["r2"]["value"], 3)


class ExceptionModelTests(unittest.TestCase):
    def test_step_limit_on_infinite_loop(self):
        with self.assertRaises(VM.TriComputeError) as ctx:
            run_text("loop:\njmp loop\n", max_steps=25)
        self.assertIn("step limit", str(ctx.exception))
        self.assertIsNotNone(ctx.exception.step)

    def test_call_stack_underflow(self):
        with self.assertRaises(VM.TriComputeError) as ctx:
            run_text("ret\nhalt\n")
        self.assertIn("call stack underflow", str(ctx.exception))

    def test_call_stack_overflow_on_recursion(self):
        with self.assertRaises(VM.TriComputeError) as ctx:
            run_text("call f\nhalt\nf:\ncall f\nret\n")
        self.assertIn("call stack overflow", str(ctx.exception))

    def test_jump_out_of_range(self):
        with self.assertRaises(VM.TriComputeError) as ctx:
            run_text("jmp 99\n")
        self.assertIn("jump target out of range", str(ctx.exception))

    def test_invalid_max_steps_rejected(self):
        for bad in (0, -1, "10", 10001):
            with self.assertRaises(VM.TriComputeError):
                VM.kernel_request({"schema": VM.REQUEST_SCHEMA, "program": [["halt"]], "max_steps": bad})


class AssemblerTests(unittest.TestCase):
    def test_assemble_disassemble_roundtrip(self):
        text = "start:\n  li r1 bal 2\n  call sub\n  halt\nsub:\n  add r1 r1 r2\n  ret\n"
        prog, syms = VM.assemble(text)
        self.assertEqual(syms, {"start": 0, "sub": 3})
        again, _ = VM.assemble(VM.disassemble(prog, syms))
        self.assertEqual(prog, again)

    def test_comments_and_comma_separators(self):
        prog, _ = VM.assemble("li r1, bal, 3  # load\n; full comment\njnz r1 done\ndone:\nhalt\n")
        self.assertEqual(prog[0], ["li", "r1", "balanced-ternary", 3])
        self.assertEqual(prog[2][0], "halt")

    def test_assembler_errors(self):
        for text, msg in (
            ("li r1 bal 2\njmp nowhere\n", "undefined label"),
            ("a:\nhalt\na:\nhalt\n", "duplicate label"),
            ("li r1 bal x\n", "expected integer"),
            ("li r1 oct 2\n", "invalid format"),
            ("li q1 bal 2\n", "invalid register"),
            ("add r1 r2\n", "expects 3 operands"),
            ("nop\n", "unknown instruction"),
        ):
            with self.assertRaises(VM.TriComputeError) as ctx:
                VM.assemble(text)
            self.assertIn(msg, str(ctx.exception))

    def test_loop_program_is_deterministic(self):
        text = "li r1 bal 3\nloop:\nli r2 bal 1\nneg r3 r2\nadd r1 r1 r3\njnz r1 loop\nhalt\n"
        a = run_text(text)
        b = run_text(text)
        self.assertEqual(a["trace_digest"], b["trace_digest"])
        self.assertEqual(a["registers"]["r1"]["value"], 0)
        self.assertTrue(VM.verify_trace(a))

if __name__ == "__main__":
    unittest.main()
