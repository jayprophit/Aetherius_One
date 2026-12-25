"""Packed low-bit reference kernels — BitNet-style ternary and true-binary (1-bit).

Pure Python stdlib reference implementation for the Genesis low-bit runtime
(see Genesis-Model/docs/GENESIS_BITNET_VIRTUAL_ARCHITECTURE_HANDOFF.md, P2/P3).
It is intentionally a *reference*: semantics and packing are fixed here so the
AVX2 / NEON / WASM-SIMD / GPU kernels must match this bit-for-bit.

Conventions
- Binary weight/input: bits 1 => +1, 0 => -1.
- Ternary weight: two masks (pos, neg): pos bit 1 => +1, neg bit 1 => -1, neither => 0.
  pos and neg are disjoint; both 1 is rejected.
- Packing is LSB-first: element i lives at bit (i % word_bits) of word i // word_bits.
- Dot products use XNOR + POPCOUNT over packed words; no floating point.
"""
from __future__ import annotations

from dataclasses import dataclass

WORD_BITS = 64
PRECISIONS = ("binary", "ternary", "int4", "int8", "fp16", "bf16")


def _mask(n: int) -> int:
    if n < 0:
        raise ValueError("n must be >= 0")
    return (1 << n) - 1


def popcount(x: int) -> int:
    if x < 0:
        raise ValueError("popcount expects a non-negative integer")
    return x.bit_count()


def pack_bits(bits) -> int:
    """Pack an iterable of 0/1 ints (LSB-first) into one Python int."""
    out = 0
    for i, b in enumerate(bits):
        if b not in (0, 1):
            raise ValueError(f"bit {i} is {b!r}; expected 0 or 1")
        out |= int(b) << i
    return out


def unpack_bits(value: int, n: int) -> list[int]:
    if value < 0:
        raise ValueError("value must be >= 0")
    return [(value >> i) & 1 for i in range(n)]


def pack_binary_signs(signs) -> int:
    """Pack -1/+1 values into bits (1 => +1, 0 => -1)."""
    return pack_bits(1 if s > 0 else 0 if s < 0 else _bad_sign(s) for s in signs)


def _bad_sign(s):
    raise ValueError(f"binary sign must be -1 or +1, got {s!r}")


def unpack_binary_signs(value: int, n: int) -> list[int]:
    return [1 if b else -1 for b in unpack_bits(value, n)]


def pack_ternary(weights) -> tuple[int, int]:
    """Pack -1/0/+1 weights into disjoint (pos_mask, neg_mask)."""
    pos = neg = 0
    for i, w in enumerate(weights):
        if w == 1:
            pos |= 1 << i
        elif w == -1:
            neg |= 1 << i
        elif w != 0:
            raise ValueError(f"ternary weight {i} is {w!r}; expected -1, 0 or +1")
    if pos & neg:
        raise ValueError("pos and neg masks overlap")
    return pos, neg


def unpack_ternary(pos: int, neg: int, n: int) -> list[int]:
    if pos < 0 or neg < 0 or (pos & neg):
        raise ValueError("invalid ternary masks")
    return [(1 if (pos >> i) & 1 else -1 if (neg >> i) & 1 else 0) for i in range(n)]


def binary_dot(a_bits: int, b_bits: int, n: int) -> int:
    """Dot product of two packed {-1,+1} vectors: matches = popcount(~(A XOR B))."""
    m = _mask(n)
    matches = popcount((~(a_bits ^ b_bits) & m))
    return 2 * matches - n


def binary_gemv(rows: list[int], x_bits: int, n: int) -> list[int]:
    return [binary_dot(row, x_bits, n) for row in rows]


def ternary_dot(pos: int, neg: int, x_bits: int, n: int) -> int:
    """w in {-1,0,+1}, x in {-1,+1} (bits: 1 => +1). Returns exact integer dot."""
    if n < 0:
        raise ValueError("n must be >= 0")
    if pos < 0 or neg < 0 or (pos & neg):
        raise ValueError("invalid ternary masks")
    if pos >> n or neg >> n or x_bits >> n:
        raise ValueError("inputs wider than n")
    x_on = x_bits
    # +1 weights contribute +1 when x=+1, -1 when x=-1
    # -1 weights contribute -1 when x=+1, +1 when x=-1
    return 2 * (popcount(pos & x_on) - popcount(neg & x_on)) - popcount(pos) + popcount(neg)


def ternary_gemv(rows: list[tuple[int, int]], x_bits: int, n: int) -> list[int]:
    return [ternary_dot(p, q, x_bits, n) for p, q in rows]


def quantize_binary_row(values) -> tuple[int, int]:
    """Sign quantisation of a row -> (packed_bits, n). 0 counts as +1."""
    vals = list(values)
    return pack_binary_signs(1 if v >= 0 else -1 for v in vals), len(vals)


def quantize_ternary_row(values, threshold_ratio: float = 0.5) -> tuple[int, int, int]:
    """Ternary quantisation: |v| < threshold_ratio*max|v| -> 0, else sign. Returns (pos, neg, n)."""
    if threshold_ratio < 0:
        raise ValueError("threshold_ratio must be >= 0")
    vals = [float(v) for v in values]
    peak = max((abs(v) for v in vals), default=0.0)
    cut = peak * threshold_ratio
    weights = [0 if abs(v) < cut else (1 if v > 0 else -1) for v in vals]
    pos, neg = pack_ternary(weights)
    return pos, neg, len(vals)


@dataclass(frozen=True)
class RouteDecision:
    precision: str
    reason: str


class PrecisionRouter:
    """Deterministic precision selection (roadmap: Genesis Precision Router).

    Inputs are task hints; the router never guesses silently: every decision
    carries a reason. Unknown hints raise instead of picking a precision.
    """

    def __init__(self, allowed=PRECISIONS):
        bad = [p for p in allowed if p not in PRECISIONS]
        if bad:
            raise ValueError(f"unknown precision(s): {bad}")
        self.allowed = tuple(allowed)

    def _pick(self, order, reason):
        for p in order:
            if p in self.allowed:
                return RouteDecision(p, reason)
        # No preferred precision is allowed: fall back to the highest-fidelity
        # allowed one and say so in the reason (never guess silently).
        for p in reversed(PRECISIONS):
            if p in self.allowed:
                return RouteDecision(p, f"{reason}; preferred {order[0]} not allowed -> {p}")
        raise ValueError(f"none of {order} allowed")

    def route(self, *, task: str, accuracy_sensitive: bool = False,
              memory_budget_mb: int | None = None, needs_training: bool = False) -> RouteDecision:
        if not isinstance(task, str) or not task.strip():
            raise ValueError("task must be a non-empty string")
        if accuracy_sensitive or needs_training:
            return self._pick(("bf16", "fp16", "int8"), "accuracy-sensitive/training path")
        if memory_budget_mb is not None:
            if not isinstance(memory_budget_mb, (int, float)) or memory_budget_mb <= 0:
                raise ValueError("memory_budget_mb must be > 0")
            if memory_budget_mb <= 512:
                return self._pick(("binary", "ternary", "int4"), "very tight memory budget (<=512 MB)")
            if memory_budget_mb <= 2048:
                return self._pick(("ternary", "int4", "int8"), "tight memory budget (<=2 GB)")
            if memory_budget_mb <= 8192:
                return self._pick(("int8", "int4", "ternary"), "moderate memory budget (<=8 GB)")
        return self._pick(("int8", "int4", "ternary", "binary"), "default inference path")
