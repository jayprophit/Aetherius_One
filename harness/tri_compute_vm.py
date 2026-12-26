"""Tri-Compute executable pathway over software-emulated virtual ternary hardware.

Stage 45 base; Stage 46 modular expansion (backward compatible ISA v1 programs still run).

Layers (kept explicit; no overclaim):
  1. ACCEPTED LIBRARY LAYER   harness.ternary + harness.compute_reference (INF-411..414, L3 accepted).
  2. VIRTUAL-HARDWARE LAYER   this module: virtual ternary registers (format + digits), virtual memory
                              (addressed integer slots), a program counter, a tiny instruction set with
                              control flow (jmp/jz/jnz/jlt), comparison (cmp), call/ret with a bounded call
                              stack, a deterministic per-instruction trace whose digests come from the
                              accepted compute_reference receipts, step-limit exceptions, and an assembler /
                              disassembler for the ISA text form.
  3. KERNEL-FACING INTERFACE  ``kernel_request()`` — the adapter contract (versioned request -> result).

NOT claimed: kernel-native execution, physical ternary hardware, ISA conformance, Tri-Compute
qualification (0/25). All execution is classical software emulation of virtual ternary hardware;
trit arithmetic and logic are computed by the accepted reference library, never re-implemented here.
"""
from __future__ import annotations

import hashlib
import json
import re

from harness import compute_reference as C
from harness import ternary as T

REQUEST_SCHEMA = "tri-compute.request/v1"
RESULT_SCHEMA = "tri-compute.result/v1"
TRACE_SCHEMA = "tri-compute.trace/v1"
ISA_VERSION = "tri-compute-isa/v2"
LAYER = "software-emulated virtual ternary hardware over the accepted software-reference library"
NOT_CLAIMED = ["kernel-native execution", "physical ternary hardware", "ISA conformance", "Tri-Compute qualification"]

REG_RE = re.compile(r"^r[0-9]{1,2}$")
MAX_REG = 16
MAX_STEPS = 256
MAX_CALL_DEPTH = 32
LOGIC_OPS = {"not": "logic_not", "and": "logic_and", "or": "logic_or"}
# operand kinds per opcode: r=register, i=int, f=format, t=target index/label
ARITY = {"li": 3, "ld": 2, "st": 2, "conv": 2, "halt": 0,
         "add": 3, "mul": 3, "neg": 2, "not": 2, "and": 3, "or": 3,
         "cmp": 3, "jmp": 1, "jz": 2, "jnz": 2, "jlt": 2, "call": 1, "ret": 0}
OPERAND_KINDS = {
    "li": ["r", "f", "i"], "ld": ["r", "i"], "st": ["r", "i"], "conv": ["r", "f"], "halt": [],
    "add": ["r", "r", "r"], "mul": ["r", "r", "r"], "neg": ["r", "r"], "not": ["r", "r"],
    "and": ["r", "r", "r"], "or": ["r", "r", "r"], "cmp": ["r", "r", "r"],
    "jmp": ["t"], "jz": ["r", "t"], "jnz": ["r", "t"], "jlt": ["r", "t"], "call": ["t"], "ret": [],
}


FORMAT_ALIASES = {"bin": C.BINARY, "bal": C.BALANCED, "unb": C.UNBALANCED}

class TriComputeError(ValueError):
    """Invalid program or runtime constraint violation; .step is the failing instruction index."""

    def __init__(self, message, step=None):
        super().__init__(message if step is None else f"step {step}: {message}")
        self.step = step


class VirtualMachine:
    """Deterministic software emulator of virtual ternary registers/memory/instructions."""

    def __init__(self, memory=None):
        self.registers = {}
        self.memory = {int(k): int(v) for k, v in (memory or {}).items()}
        for addr, val in self.memory.items():
            if not (0 <= addr <= 15):
                raise TriComputeError(f"memory address out of range: {addr}")
        self.call_stack = []
        self.halted = False

    @staticmethod
    def _check_reg(name, step):
        if not isinstance(name, str) or not REG_RE.match(name) or int(name[1:]) >= MAX_REG:
            raise TriComputeError(f"invalid register name: {name!r}", step)
        return name

    def _reg_value(self, name, step):
        self._check_reg(name, step)
        if name not in self.registers:
            raise TriComputeError(f"register {name} read before write", step)
        return self.registers[name]["value"]

    def _set(self, name, value, fmt, step):
        self._check_reg(name, step)
        enc = C.encode(value, fmt)
        self.registers[name] = {"value": int(value), "format": enc["format"], "digits": enc["digits"],
                                "receipt_digest": "sha256:" + hashlib.sha256(
                                    json.dumps(enc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}

    def step(self, index, instr, program_len=None, *, next_pc=None):
        """Execute one instruction at program counter ``index``; return a trace entry.

        Control-flow ops set the entry's ``next_pc``; the runner follows it.
        """
        if not isinstance(instr, (list, tuple)) or not instr or not isinstance(instr[0], str):
            raise TriComputeError("instruction must be a non-empty list starting with an op", index)
        op, args = instr[0], list(instr[1:])
        if op not in ARITY:
            raise TriComputeError(f"unknown instruction: {op}", index)
        if len(args) != ARITY[op]:
            raise TriComputeError(f"{op} expects {ARITY[op]} operands, got {len(args)}", index)
        nxt = (index + 1) if next_pc is None else next_pc

        if op == "halt":
            self.halted = True
            return {"step": index, "op": op, "halted": True}

        if op == "li":
            reg, fmt, value = args
            if type(fmt) is not str or fmt not in C.FORMATS:
                raise TriComputeError(f"unsupported format: {fmt!r}", index)
            if type(value) is not int:
                raise TriComputeError("immediate must be a strict integer", index)
            self._set(reg, value, fmt, index)
            return {"step": index, "op": op, "reg": reg, "value": value, "format": fmt}

        if op == "ld":
            reg, addr = args
            if type(addr) is not int or addr not in self.memory:
                raise TriComputeError(f"unmapped memory address: {addr!r}", index)
            self._set(reg, self.memory[addr], C.BALANCED, index)
            return {"step": index, "op": op, "reg": reg, "addr": addr, "value": self.memory[addr]}

        if op == "st":
            reg, addr = args
            if type(addr) is not int or not (0 <= addr <= 15):
                raise TriComputeError(f"memory address out of range: {addr!r}", index)
            self.memory[addr] = self._reg_value(reg, index)
            return {"step": index, "op": op, "reg": reg, "addr": addr, "value": self.memory[addr]}

        if op == "conv":
            reg, fmt = args
            if type(fmt) is not str or fmt not in C.FORMATS:
                raise TriComputeError(f"unsupported format: {fmt!r}", index)
            v = self._reg_value(reg, index)
            self._set(reg, v, fmt, index)
            return {"step": index, "op": op, "reg": reg, "format": fmt, "value": v}

        if op in ("add", "mul", "neg"):
            c_op = {"add": "add", "mul": "multiply", "neg": "negate"}[op]
            if op == "neg":
                rd, ra = args
                operands = [self._reg_value(ra, index)]
            else:
                rd, ra, rb = args
                operands = [self._reg_value(ra, index), self._reg_value(rb, index)]
            req = {"version": C.VERSION, "backend": C.BACKEND, "operation": c_op,
                   "operands": [C.encode(v, C.BALANCED) for v in operands], "output_format": C.BALANCED}
            receipt = C.execute(req)
            result_value = C.decode(receipt["result"])
            self._check_reg(rd, index)
            self.registers[rd] = {"value": result_value, "format": C.BALANCED, "digits": receipt["result"]["digits"],
                                  "receipt_digest": receipt["receipt_digest"]}
            return {"step": index, "op": op, "rd": rd, "inputs": operands, "result": result_value,
                    "receipt_digest": receipt["receipt_digest"]}

        if op in LOGIC_OPS:
            c_op = LOGIC_OPS[op]
            if op == "not":
                rd, ra = args
                vals = [self._reg_value(ra, index)]
            else:
                rd, ra, rb = args
                vals = [self._reg_value(ra, index), self._reg_value(rb, index)]
            for v in vals:
                if v not in (-1, 0, 1):
                    raise TriComputeError("logic operands must be single trits (-1, 0, 1)", index)
            req = {"version": C.VERSION, "backend": C.BACKEND, "operation": c_op,
                   "operands": [C.encode(v, C.BALANCED) for v in vals], "output_format": C.BALANCED}
            receipt = C.execute(req)
            result_value = C.decode(receipt["result"])
            self._check_reg(rd, index)
            self.registers[rd] = {"value": result_value, "format": C.BALANCED, "digits": receipt["result"]["digits"],
                                  "receipt_digest": receipt["receipt_digest"]}
            return {"step": index, "op": op, "rd": rd, "inputs": vals, "result": result_value,
                    "receipt_digest": receipt["receipt_digest"]}

        # ---- Stage 46: comparison and control flow (ternary compare returns -1/0/1)
        if op == "cmp":
            rd, ra, rb = args
            va, vb = self._reg_value(ra, index), self._reg_value(rb, index)
            res = -1 if va < vb else (1 if va > vb else 0)
            self._set(rd, res, C.BALANCED, index)
            return {"step": index, "op": op, "rd": rd, "inputs": [va, vb], "result": res}

        def _target(value):
            if value is None or type(value) is not int:
                raise TriComputeError("jump target must be an integer instruction index", index)
            if program_len is not None and not (0 <= value < program_len):
                raise TriComputeError(f"jump target out of range: {value}", index)
            return value

        if op == "jmp":
            return {"step": index, "op": op, "next_pc": _target(args[0])}
        if op in ("jz", "jnz", "jlt"):
            reg, tgt = args
            v = self._reg_value(reg, index)
            take = (v == 0) if op == "jz" else ((v != 0) if op == "jnz" else (v == -1))
            return {"step": index, "op": op, "reg": reg, "value": v, "taken": take,
                    "next_pc": _target(tgt) if take else nxt}
        if op == "call":
            tgt = _target(args[0])
            if len(self.call_stack) >= MAX_CALL_DEPTH:
                raise TriComputeError(f"call stack overflow (depth {MAX_CALL_DEPTH})", index)
            self.call_stack.append(nxt)
            return {"step": index, "op": op, "next_pc": tgt, "depth": len(self.call_stack)}
        if op == "ret":
            if not self.call_stack:
                raise TriComputeError("call stack underflow", index)
            return {"step": index, "op": op, "next_pc": self.call_stack.pop(), "depth": len(self.call_stack)}

        raise TriComputeError(f"unhandled op: {op}", index)  # pragma: no cover

    def run(self, program, max_steps=MAX_STEPS):
        """Program-counter execution loop; raises TriComputeError on step-limit/faults."""
        if not isinstance(program, (list, tuple)) or not program:
            raise TriComputeError("program must be a non-empty list of instructions")
        if not (isinstance(max_steps, int) and 0 < max_steps <= 10000):
            raise TriComputeError("max_steps must be an integer in 1..10000")
        trace, pc, steps = [], 0, 0
        n = len(program)
        while 0 <= pc < n:
            if steps >= max_steps:
                raise TriComputeError(f"execution step limit exceeded ({max_steps})", pc)
            entry = self.step(pc, program[pc], n)
            trace.append(entry)
            steps += 1
            if entry.get("halted"):
                break
            pc = entry.get("next_pc", pc + 1) if entry.get("next_pc") is not None else pc + 1
        return trace


def _chain_digest(trace):
    h = hashlib.sha256()
    for e in trace:
        h.update(json.dumps({k: v for k, v in e.items() if k != "trace_digest"},
                            sort_keys=True, separators=(",", ":")).encode())
        h.update(b"\n")
    return "sha256:" + h.hexdigest()


def kernel_request(request):
    """Kernel-facing adapter contract.

    request = {"schema": "tri-compute.request/v1", "program": [...], "memory": {addr: int}?,
               "max_steps": int?}
    """
    if not isinstance(request, dict) or request.get("schema") != REQUEST_SCHEMA:
        raise TriComputeError("invalid kernel request schema")
    if set(request) - {"schema", "program", "memory", "max_steps"}:
        raise TriComputeError("unknown kernel request fields")
    vm = VirtualMachine(memory=request.get("memory") or {})
    trace = vm.run(request.get("program"), max_steps=request.get("max_steps", MAX_STEPS))
    return {
        "schema": RESULT_SCHEMA,
        "isa_version": ISA_VERSION,
        "interface": "kernel-facing adapter contract (no in-tree kernel is modified or executed)",
        "layer": LAYER,
        "not_claimed": NOT_CLAIMED,
        "ok": True,
        "registers": {k: {"value": v["value"], "format": v["format"], "digits": v["digits"]}
                      for k, v in sorted(vm.registers.items())},
        "memory": {str(k): v for k, v in sorted(vm.memory.items())},
        "call_stack_depth": len(vm.call_stack),
        "trace": trace,
        "trace_digest": _chain_digest(trace),
        "steps": len(trace),
    }


def verify_trace(result):
    trace = result.get("trace") or []
    for e in trace:
        rd = e.get("receipt_digest")
        if rd is not None and not re.fullmatch(r"sha256:[0-9a-f]{64}", rd):
            return False
    return result.get("trace_digest") == _chain_digest(trace)


def program_for_add(a_value, b_value, immediate=None):
    prog = [["li", "r1", C.BALANCED, a_value], ["li", "r2", C.BALANCED, b_value],
            ["add", "r3", "r1", "r2"]]
    if immediate is not None:
        prog += [["li", "r4", C.BALANCED, immediate], ["mul", "r5", "r3", "r4"]]
    prog.append(["halt"])
    return prog


# ---------------------------------------------------------------- assembler / disassembler (Stage 46)
def assemble(text):
    """Assemble ISA text into (program, symbols). Labels resolve to 0-based instruction indexes.

    Syntax per line: ``op arg ...``; labels are ``name:`` on their own line; comments start # or ;.
    Integers are decimal; formats are bal|bin|unb. Backward compatible with v1 list programs
    (v1 programs are passed to kernel_request directly and are not text).
    """
    lines = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].split(";", 1)[0].strip()
        if line:
            lines.append(line)
    symbols, program = {}, []
    for line in lines:
        if line.endswith(":"):
            name = line[:-1].strip()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise TriComputeError(f"invalid label: {name!r}")
            if name in symbols:
                raise TriComputeError(f"duplicate label: {name}")
            symbols[name] = len(program)
            continue
        parts = line.replace(",", " ").split()
        op = parts[0]
        if op not in ARITY:
            raise TriComputeError(f"unknown instruction in assembly: {op}")
        if len(parts) - 1 != ARITY[op]:
            raise TriComputeError(f"{op} expects {ARITY[op]} operands")
        kinds = OPERAND_KINDS[op]
        args = []
        for kind, tok in zip(kinds, parts[1:]):
            if kind == "i":
                try:
                    args.append(int(tok))
                except ValueError:
                    raise TriComputeError(f"expected integer operand for {op}, got {tok!r}")
            elif kind == "f":
                args.append(FORMAT_ALIASES.get(tok, tok))
            elif kind == "t":
                if re.fullmatch(r"-?\d+", tok):
                    args.append(int(tok))  # explicit numeric target (range checked in second pass)
                else:
                    args.append(tok)  # label, resolved in a second pass so forward labels work
            else:
                args.append(tok)
        program.append([op] + args)
    for instr in program:
        op = instr[0]
        for idx, kind in enumerate(OPERAND_KINDS[op]):
            if kind == "t":
                tok = instr[idx + 1]
                if isinstance(tok, str):
                    if tok not in symbols:
                        raise TriComputeError(f"undefined label: {tok}")
                    instr[idx + 1] = symbols[tok]
    _validate_assembled(program)
    return program, symbols


def _validate_assembled(program):
    for i, instr in enumerate(program):
        op, kinds = instr[0], OPERAND_KINDS[instr[0]]
        for kind, arg in zip(kinds, instr[1:]):
            if kind == "r" and (not isinstance(arg, str) or not REG_RE.match(arg)):
                raise TriComputeError(f"invalid register in assembly at {i}: {arg!r}", i)
            if kind == "f" and arg not in C.FORMATS:
                raise TriComputeError(f"invalid format in assembly at {i}: {arg!r}", i)
            if kind == "t" and (type(arg) is not int or not (0 <= arg < len(program))):
                raise TriComputeError(f"jump target out of range in assembly at {i}: {arg!r}", i)


def disassemble(program, symbols=None):
    """Render a program back to ISA text (labels emitted when symbols are supplied)."""
    rev = {}
    for name, idx in (symbols or {}).items():
        rev.setdefault(idx, []).append(name)
    out = []
    for i, instr in enumerate(program):
        for name in rev.get(i, []):
            out.append(f"{name}:")
        out.append(" ".join([instr[0]] + [str(a) for a in instr[1:]]))
    return "\n".join(out)
