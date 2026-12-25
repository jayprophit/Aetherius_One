# Bounded classical compute reference — 22 December 2026

Status: L2 implemented / L3 locally tested against the candidate tree; CI and exact published revision must be checked separately. This is not L4 independently verified, L5 integrated, or native execution. The arithmetic recovery base is GitHub commit `16eda013ecd15e98b287e38998e3e4ff181cc78a`, whose CI run 51017936857 succeeded.

## Reuse and scope

The existing `harness/ternary.py` from Pi's previous feature work remains the single arithmetic representation reference for balanced and unbalanced ternary. The new `harness/compute_reference.py` introduces only a version-1 tagged compute request/receipt. No automated tool capability, permissions, external providers, remote workers, OS hardware abstractions, dependency installations or quantum backends are enabled. The binary representation is shortest signed two's complement, including a sign bit, most significant bit first. Ternary logic uses a separate scalar strong Kleene semantics (false = -1, unknown = 0, true = 1); it is not an AGI truth-confidence model. Reference: [Many-Valued Logic, Stanford Encyclopedia of Philosophy](https://plato.stanford.edu/entries/logic-manyvalued/), section 2.2. Mapping remains partial and self-tested, independently verified count unchanged.

## Local API

```python
from harness.compute_reference import execute
receipt = execute({
    "version": 1,
    "backend": "software-reference",
    "operation": "add",
    "operands": [
        {"format": "binary-twos-complement", "digits": [0, 1, 0, 1]},
        {"format": "balanced-ternary", "digits": [1, -1]}
    ],
    "output_format": "balanced-ternary"
})
assert receipt["result"]["digits"] == [1, -1, 1]  # 5 + 2 = 7
```

Operation vocabulary: convert, add, multiply, negate, logic_not, logic_and, logic_or. Logic is scalar (one balanced trit per input); arithmetic and logic are intentionally not interchangeable. Supported formats are binary-twos-complement, balanced-ternary and unbalanced-ternary. Inputs are bounded at 10,000 ternary digits and the derived binary bit limit; output must fit its declared representation. No overflow wrapping or silent native/quantum fallback. A canonical SHA-256 receipt enables deterministic comparison; it is not a signature, worker proof, independent acceptance or source attestation.

## Validation

- `python3 -m unittest harness.tests.test_compute_reference harness.tests.test_ternary`: 10 test methods passed, including exhaustive small signed conversion, mixed arithmetic, all truth table cells, invalid request/backend/overflow cases, deterministic receipt and upper-bound vectors.
- Full local suite: 435 test methods passed; registry schema and crosswalk integrity checks passed (34 mapped of 620, 586 unmapped).
- Existing arithmetic evidence maps INF-411, INF-412, INF-414 to the prior CI-passing revision. New binary/logic evidence is to be mapped after the new revision exists and its tests pass.
- Native/hardware verification, independent vectors/reviews, cross-device timing, actual compute routing, virtual machines and quantum execution remain pending. The module must not be used to imply those features exist.

## Published candidate evidence

Revision `325ed1f57fc3bb675419c4e40e4804a018c515b4` (exact source tree `30ec60e4bc090e2e6ebaf65c560e4be66679f22c`): GitHub Actions run [51067263799](https://github.com/jayprophit/Pi-Agent/actions/runs/51067263799) completed successfully. The follow-up crosswalk binds INF-413 and INF-414 to that now-tested revision; INF-411 and INF-412 retain their original reviewed revision. Evidence mapping totals 35 of 620, leaving 585 unmapped; no independent completions are asserted. This is a tested reference slice, not an operational architecture or permission grant.
