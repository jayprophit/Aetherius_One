"""Stage 42 — reviewer-side independent probes for INF-411..414 (ternary requirements).

Run from the Aetherius_One repo root:
    python3 <this file>
These probes were written by the reviewing session from the acceptance-criteria text,
NOT copied from the cited tests. Passing them is supporting evidence, not a signature.
"""
import copy
import itertools
import sys

sys.path.insert(0, ".")
from harness import compute_reference as C  # noqa: E402
from harness import ternary as T  # noqa: E402

checks = []


def chk(name, cond):
    checks.append((name, bool(cond)))


def rejects(fn, *a, **k):
    try:
        fn(*a, **k)
        return False
    except ValueError:
        return True


# ---- INF-411 balanced ternary arithmetic
a = [1, 0, -1]
before = copy.deepcopy(a)
T.add(a, [1])
chk("411-AC03 add does not mutate operand", a == before)
chk("411-AC01 balanced roundtrip -300..300", all(T.balanced_to_int(T.int_to_balanced(n)) == n for n in range(-300, 301)))
chk("411-AC02 add exact vs integers", all(
    T.balanced_to_int(T.add(T.int_to_balanced(x), T.int_to_balanced(y))) == x + y
    for x in range(-40, 41) for y in range(-12, 13)))
chk("411-AC02 multiply exact vs integers", all(
    T.balanced_to_int(T.multiply(T.int_to_balanced(x), T.int_to_balanced(y))) == x * y
    for x in range(-15, 16) for y in range(-10, 11)))
chk("411-AC03 negate canonical form", T.negate([0, 0, 1, -1, -1]) == [-1, 1, 1])
chk("411-AC04 rejects bool input", rejects(T.int_to_balanced, True))
chk("411-AC04 rejects float input", rejects(T.int_to_balanced, 1.0))
chk("411-AC04 rejects string input", rejects(T.int_to_balanced, "1"))
chk("411-AC04 rejects balanced trit 2", rejects(T.validate_digits, [2], True))
chk("411-AC04 rejects bool trit", rejects(T.validate_digits, [True], True))
chk("411-AC04 rejects empty digits", rejects(T.validate_digits, [], True))
chk("411-AC04 rejects overflow on add", rejects(T.add, T.int_to_balanced(T.MAX_ABS), T.int_to_balanced(1)))

# ---- INF-412 unbalanced ternary arithmetic
chk("412-AC01 unbalanced roundtrip 0..299", all(T.from_unbalanced(T.int_to_unbalanced(n)) == n for n in range(0, 300)))
chk("412-AC02 add_unbalanced exact", all(
    T.from_unbalanced(T.add_unbalanced(T.int_to_unbalanced(x), T.int_to_unbalanced(y))) == x + y
    for x in range(0, 30) for y in range(0, 12)))
chk("412-AC02 multiply_unbalanced exact", all(
    T.from_unbalanced(T.multiply_unbalanced(T.int_to_unbalanced(x), T.int_to_unbalanced(y))) == x * y
    for x in range(0, 12) for y in range(0, 12)))
chk("412-AC03 canonical output no leading zeros", all(
    T.int_to_unbalanced(n)[0] != 0 for n in range(1, 200)))
chk("412-AC04 rejects negative", rejects(T.int_to_unbalanced, -1))
chk("412-AC04 rejects bool", rejects(T.int_to_unbalanced, True))
chk("412-AC04 rejects unbalanced digit -1", rejects(T.validate_digits, [-1], False))
chk("412-AC04 rejects overflow add", rejects(T.add_unbalanced, [2] * T.MAX_DIGITS, [1]))

# ---- INF-413 ternary logic engine
chk("413-AC01 NOT truth table", all(C.ternary_logic("logic_not", [v]) == -v for v in (-1, 0, 1)))
chk("413-AC02 AND truth table 9 cases", all(
    C.ternary_logic("logic_and", list(p)) == min(p) for p in itertools.product((-1, 0, 1), repeat=2)))
chk("413-AC03 OR truth table 9 cases", all(
    C.ternary_logic("logic_or", list(p)) == max(p) for p in itertools.product((-1, 0, 1), repeat=2)))
chk("413-AC04 rejects unknown op", rejects(C.ternary_logic, "and", [1, 1]))
chk("413-AC04 rejects wrong arity", rejects(C.ternary_logic, "logic_not", [1, 1]))
chk("413-AC04 rejects non-trit operand", rejects(C.ternary_logic, "logic_not", [2]))
chk("413-AC04 rejects bool operand", rejects(C.ternary_logic, "logic_not", [True]))

# ---- INF-414 binary-ternary conversion
for n in (-700, -259, -1, 0, 1, 259, 700):
    chk(f"414-AC01 binary roundtrip {n}", C.decode(C.encode(n, C.BINARY)) == n)
for fmt in (C.BALANCED, C.UNBALANCED):
    for n in (0, 1, 99, 728):
        chk(f"414-AC02 convert {fmt} {n}", C.decode(C.encode(n, fmt)) == n)


def req(op, ops, out=C.BALANCED):
    return {"version": C.VERSION, "backend": C.BACKEND, "operation": op,
            "operands": ops, "output_format": out}


B = lambda d: {"format": C.BALANCED, "digits": d}  # noqa: E731
r1 = C.execute(req("add", [B([1]), B([1])]))
r2 = C.execute(req("add", [B([1]), B([1])]))
chk("414-AC04 receipt deterministic + digest", r1 == r2 and r1["receipt_digest"].startswith("sha256:"))
chk("414-AC04 no mutation of operands", r1["operands"][0] == B([1]))
chk("414-AC03 rejects unknown backend", rejects(C.execute, dict(req("add", [B([1]), B([1])]), backend="native")))
chk("414-AC03 rejects wrong version", rejects(C.execute, dict(req("add", [B([1]), B([1])]), version=C.VERSION + 1)))
chk("414-AC03 rejects incompatible logic format",
    rejects(C.execute, req("logic_and", [{"format": C.BINARY, "digits": [1]}, {"format": C.BINARY, "digits": [1]}])))
chk("414-AC03 rejects negative unbalanced encode", rejects(C.encode, -1, C.UNBALANCED))

fails = [n for n, c in checks if not c]
print("VERSION", C.VERSION, "BACKEND", C.BACKEND)
print("probes:", len(checks), "passed:", len(checks) - len(fails), "failed:", len(fails))
for f in fails:
    print("FAIL", f)
sys.exit(1 if fails else 0)
