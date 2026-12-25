# Laya — alternative to JEV (decision engine)

Owner clarification 19 Dec 2026: **Laya is an alternative to JEV** (another way of answering typed questions about a state).

Senior-dev decision: implement Laya as a **second engine inside `harness/decision.py`** rather than a separate dependency.
- **JEV-style `evaluate()`** — hard, ordered rules: first matching rule wins; confidence copied from the rule.
- **Laya-style `evaluate_laya()`** — soft evidence: *every* matching rule adds `weight × confidence` to its answer's score (weights may be negative to veto); the top-scoring option wins only if its score is positive and exceeds the runner-up by more than `margin` (default 0 → a tie is `unknown`). Confidence = top score / sum of positive scores. Returns `scores` per option for explainability. Unknown/empty evidence → `unknown: true`, never a guess.
- Tests: `harness/tests/test_laya.py` (6 tests: weighted winner + confidence, tie→unknown, margin, negative veto, choice candidates/unknown, number-type filter).
- Optional hosted adapters (OpenCode Go System One / whatever Laya service exists) would sit behind the same interface later; never required.
