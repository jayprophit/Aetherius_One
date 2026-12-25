"""Bounded integer/three-valued-logic reference backend (pure Python, version 1).

This is classical software, not a native ternary processor, quantum simulator,
worker dispatcher or authorisation/acceptance boundary. The intentionally small
request vocabulary is safe to evaluate without eval, files, subprocesses or I/O.
"""
import hashlib
import json

from . import ternary

VERSION = 1
BACKEND = "software-reference"
BINARY = "binary-twos-complement"
BALANCED = "balanced-ternary"
UNBALANCED = "unbalanced-ternary"
FORMATS = (BINARY, BALANCED, UNBALANCED)
MAX_BINARY_DIGITS = ternary.MAX_UNBALANCED.bit_length() + 1
ARITIES = {"convert": 1, "add": 2, "multiply": 2, "negate": 1,
           "logic_not": 1, "logic_and": 2, "logic_or": 2}


def decode_binary(bits):
    """Decode an MSB-first two's-complement digit array (sign bit included)."""
    if type(bits) is not list or not 1 <= len(bits) <= MAX_BINARY_DIGITS:
        raise ValueError("non-empty bounded binary digit array required")
    value = 0
    for bit in bits:
        if type(bit) is not int or bit not in (0, 1):
            raise ValueError("binary digit must be integer 0 or 1")
        value = (value << 1) | bit
    if bits[0]:
        value -= 1 << len(bits)
    if abs(value) > ternary.MAX_UNBALANCED:
        raise ValueError("binary value exceeds reference magnitude limit")
    return value


def encode_binary(value):
    """Canonical shortest two's-complement array, including the sign bit."""
    if type(value) is not int or abs(value) > ternary.MAX_UNBALANCED:
        raise ValueError("bounded integer required")
    width = (value.bit_length() if value >= 0 else (~value).bit_length()) + 1
    unsigned = value & ((1 << width) - 1)
    return [(unsigned >> shift) & 1 for shift in range(width - 1, -1, -1)]


def decode(encoded):
    """Validate an exact tagged digit record before doing any arithmetic."""
    if type(encoded) is not dict or set(encoded) != {"format", "digits"}:
        raise ValueError("operand must contain exactly format and digits")
    fmt, digits = encoded["format"], encoded["digits"]
    if type(fmt) is not str or fmt not in FORMATS:
        raise ValueError("unsupported digit format")
    if type(digits) is not list:
        raise ValueError("digits must be a JSON array")
    if fmt == BINARY:
        return decode_binary(digits)
    if fmt == BALANCED:
        return ternary.balanced_to_int(digits)
    return ternary.from_unbalanced(digits)


def encode(value, fmt):
    """Return canonical digits, rejecting negative unsigned values/overflow."""
    if type(fmt) is not str or fmt not in FORMATS:
        raise ValueError("unsupported output format")
    if type(value) is not int:
        raise ValueError("integer required")
    if fmt == BINARY:
        digits = encode_binary(value)
    elif fmt == BALANCED:
        digits = ternary.int_to_balanced(value)
    else:
        digits = ternary.int_to_unbalanced(value)
    return {"format": fmt, "digits": digits}


def ternary_logic(operation, operands):
    """Strong Kleene truth values: -1 false, 0 unknown, 1 true."""
    if (type(operation) is not str or operation not in
            ("logic_not", "logic_and", "logic_or")):
        raise ValueError("unsupported logic operation")
    if type(operands) is not list or len(operands) != ARITIES[operation]:
        raise ValueError("wrong logic arity")
    if any(type(v) is not int or v not in (-1, 0, 1) for v in operands):
        raise ValueError("logic operands must be scalar truth values")
    if operation == "logic_not":
        return -operands[0]
    return min(operands) if operation == "logic_and" else max(operands)


def execute(request):
    """Evaluate a strictly versioned request and return a deterministic receipt.

    The receipt digest binds canonical request/result bytes for replay comparison;
    it is neither a signature nor independent verification. Invalid or unsupported
    requests raise ValueError; the backend never silently falls back.
    """
    required = {"version", "backend", "operation", "operands", "output_format"}
    if type(request) is not dict or set(request) != required:
        raise ValueError("invalid compute request fields")
    if type(request["version"]) is not int or request["version"] != VERSION:
        raise ValueError("unsupported compute request version")
    if type(request["backend"]) is not str or request["backend"] != BACKEND:
        raise ValueError("unsupported backend; only classical software reference is available")
    op, operands, output_format = (request["operation"], request["operands"],
                                   request["output_format"])
    if type(op) is not str or op not in ARITIES:
        raise ValueError("unsupported operation")
    if type(operands) is not list or len(operands) != ARITIES[op]:
        raise ValueError("wrong operation arity")
    if type(output_format) is not str or output_format not in FORMATS:
        raise ValueError("unsupported output format")
    values = [decode(operand) for operand in operands]
    if op.startswith("logic_"):
        if output_format != BALANCED or any(
                o["format"] != BALANCED or len(o["digits"]) != 1 for o in operands):
            raise ValueError("logic requires single balanced trits and balanced output")
        result = ternary_logic(op, values)
    elif op == "convert":
        result = values[0]
    elif op == "negate":
        result = -values[0]
    elif op == "add":
        result = values[0] + values[1]
    else:
        result = values[0] * values[1]
    receipt = {
        "version": VERSION, "backend": BACKEND,
        "execution_mode": "classical-software-emulation",
        "operation": op,
        "operands": [encode(v, o["format"]) for v, o in zip(values, operands)],
        "result": encode(result, output_format),
    }
    raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"), allow_nan=False)
    receipt["receipt_digest"] = "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return receipt
