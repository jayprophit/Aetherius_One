"""Stage 45 — Tri-Compute end-to-end executable pathway over software-emulated virtual hardware.

Layers (kept explicit; no overclaim):

  1. ACCEPTED LIBRARY LAYER   harness.ternary + harness.compute_reference — the four requirements
                              accepted at assurance L3 (INF-411 balanced ternary, INF-412 unbalanced
                              ternary, INF-413 ternary logic, INF-414 binary/ternary conversion).
  2. VIRTUAL-HARDWARE LAYER   this module: virtual ternary registers (format + digit vector),
                              a small virtual memory (addressed integer slots), a tiny instruction
                              set and a deterministic per-instruction trace whose digests come from
                              the accepted compute_reference.execute receipts.
  3. KERNEL-FACING INTERFACE  ``kernel_request()`` — the single adapter contract a kernel/runtime
                              would call (versioned request -> result + trace + trace_digest).
                              This repository contains no kernel; the adapter is the interface
                              boundary only and is labelled as such.

What this is NOT: kernel-native execution, physical ternary hardware, a real instruction-set
architecture, or Tri-Compute qualification (still 0/25). Everything here is classical software
emulation of virtual ternary hardware. Tri-state logic and arithmetic are computed by the accepted
reference library, never re-implemented here.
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
LAYER = "software-emulated virtual ternary hardware over the accepted software-reference library"
NOT_CLAIMED = ["kernel-native execution", "physical ternary hardware", "ISA conformance", "Tri-Compute qualification"]

REG_RE = re.compile(r"^r[0-9]{1,2}$")
MAX_REG = 16
MAX_STEPS = 256
LOGIC_OPS = {"not": "logic_not", "and": "logic_and", "or": "logic_or"}
ARITY = {"li": 3, "ld": 2, "st": 2, "conv": 2, "halt": 0,
         "add": 3, "mul": 3, "neg": 2, "not": 2, "and": 3, "or": 3}


class TriComputeError(ValueError):
    """Invalid program or runtime constraint violation; .step is the failing instruction index."""

    def __init__(self, message, step=None):
        super().__init__(message if step is None else f"step {step}: {message}")
        self.step = step


class VirtualMachine:
    """Deterministic software emulator of virtual ternary registers/memory/instructions."""

    def __init__(self, memory=None):
        self.registers = {}   # name -> {"value": int, "format": str, "digits": [...]}
        self.memory = {int(k): int(v) for k, v in (memory or {}).items()}
        for addr, val in self.memory.items():
            if not (0 <= addr <= 15):
                raise TriComputeError(f"memory address out of range: {addr}")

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
        enc = C.encode(value, fmt)  # raises ValueError on incompatible/overflowing values
        self.registers[name] = {"value": int(value), "format": enc["format"], "digits": enc["digits"],
                                "receipt_digest": "sha256:" + hashlib.sha256(
                                    json.dumps(enc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}

    def step(self, index, instr):
        if not isinstance(instr, (list, tuple)) or not instr or not isinstance(instr[0], str):
            raise TriComputeError("instruction must be a non-empty list starting with an op", index)
        op, args = instr[0], list(instr[1:])
        if op not in ARITY:
            raise TriComputeError(f"unknown instruction: {op}", index)
        if len(args) != ARITY[op]:
            raise TriComputeError(f"{op} expects {ARITY[op]} operands, got {len(args)}", index)
        receipt = None

        if op == "halt":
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
            self._set(reg, v, fmt, index)  # may raise for negative unbalanced conversion
            return {"step": index, "op": op, "reg": reg, "format": fmt, "value": v}

        if op in ("add", "mul", "neg"):
            c_op = {"add": "add", "mul": "multiply", "neg": "negate"}[op]
            if op == "neg":
                rd, ra = args
                operands = [(ra, self._reg_value(ra, index))]
            else:
                rd, ra, rb = args
                operands = [(ra, self._reg_value(ra, index)), (rb, self._reg_value(rb, index))]
            req = {"version": C.VERSION, "backend": C.BACKEND, "operation": c_op,
                   "operands": [C.encode(v, C.BALANCED) for _, v in operands],
                   "output_format": C.BALANCED}
            receipt = C.execute(req)
            result_value = C.decode(receipt["result"])
            self.registers[rd] = {"value": result_value, "format": C.BALANCED, "digits": receipt["result"]["digits"],
                                  "receipt_digest": receipt["receipt_digest"]}
            self._check_reg(rd, index)
            return {"step": index, "op": op, "rd": rd, "inputs": [v for _, v in operands],
                    "result": result_value, "receipt_digest": receipt["receipt_digest"]}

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
                   "operands": [C.encode(v, C.BALANCED) for v in vals],
                   "output_format": C.BALANCED}
            receipt = C.execute(req)
            result_value = C.decode(receipt["result"])
            self._check_reg(rd, index)
            self.registers[rd] = {"value": result_value, "format": C.BALANCED, "digits": receipt["result"]["digits"],
                                  "receipt_digest": receipt["receipt_digest"]}
            return {"step": index, "op": op, "rd": rd, "inputs": vals, "result": result_value,
                    "receipt_digest": receipt["receipt_digest"]}

        raise TriComputeError(f"unhandled op: {op}", index)  # pragma: no cover

    def run(self, program):
        if not isinstance(program, (list, tuple)) or not program:
            raise TriComputeError("program must be a non-empty list of instructions")
        if len(program) > MAX_STEPS:
            raise TriComputeError(f"program exceeds {MAX_STEPS} steps")
        trace = []
        for i, instr in enumerate(program):
            entry = self.step(i, instr)
            trace.append(entry)
            if entry.get("halted"):
                break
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

    request = {"schema": "tri-compute.request/v1", "program": [...], "memory": {addr: int}?}
    Returns a versioned result document. Nothing here is executed by a real kernel; this is the
    single interface boundary a kernel/runtime would use.
    """
    if not isinstance(request, dict) or request.get("schema") != REQUEST_SCHEMA:
        raise TriComputeError("invalid kernel request schema")
    if set(request) - {"schema", "program", "memory"}:
        raise TriComputeError("unknown kernel request fields")
    vm = VirtualMachine(memory=request.get("memory") or {})
    trace = vm.run(request.get("program"))
    return {
        "schema": RESULT_SCHEMA,
        "interface": "kernel-facing adapter contract (no in-tree kernel is modified or executed)",
        "layer": LAYER,
        "not_claimed": NOT_CLAIMED,
        "ok": True,
        "registers": {k: {"value": v["value"], "format": v["format"], "digits": v["digits"]}
                      for k, v in sorted(vm.registers.items())},
        "memory": {str(k): v for k, v in sorted(vm.memory.items())},
        "trace": trace,
        "trace_digest": _chain_digest(trace),
        "steps": len(trace),
    }


def verify_trace(result):
    """Recompute the chain digest and check every step receipt digest is 64-hex."""
    trace = result.get("trace") or []
    for e in trace:
        rd = e.get("receipt_digest")
        if rd is not None and not re.fullmatch(r"sha256:[0-9a-f]{64}", rd):
            return False
    return result.get("trace_digest") == _chain_digest(trace)


def program_for_add(a_value, b_value, immediate=None):
    """Convenience builder for an end-to-end arithmetic program through all layers."""
    prog = [["li", "r1", C.BALANCED, a_value], ["li", "r2", C.BALANCED, b_value],
            ["add", "r3", "r1", "r2"]]
    if immediate is not None:
        prog += [["li", "r4", C.BALANCED, immediate], ["mul", "r5", "r3", "r4"]]
    prog.append(["halt"])
    return prog
