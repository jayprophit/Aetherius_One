# JEV — hosted decision model vs our own free version

**Hosted JEV (reference only):** OpenCode Go lists "decision models" (Jev 1.14/1.16, Gemini Decision 1, GPT 6 Luna Decision) that "answer typed questions about a state" instead of generating text, via a System One endpoint `https://opencode.ai/inference/go/systemone/v1/systemone` with a request like `{model, state, questions: {id: {type, instructions}}}`. It is an optional convenience; we do not depend on it.

**Our own free JEV-equivalent — implemented:** `harness/decision.py` (pure stdlib, offline, zero tokens/cost). Interface: `evaluate(state, question, rules)` / `run(state, questions, rules)`.
- Question types: `bool`/`noul`, `choice` (validated against `choices`), `number`, `text`.
- Rules are ordered JSON: `{"id", "when": {path, op, value} or [..], "answer", "confidence"}`; ops `eq ne gt gte lt lte in not_in contains exists truthy falsy matches`; list `when` = all must hold.
- Unknown state or no matching rule → `{"answer": null, "unknown": true, "confidence": 0.0}` — never a guess. Type-mismatched answers are skipped (not coerced). Regex via `matches`.
- Tests: `harness/tests/test_decision.py` — 11 tests (first-match precedence, types, choice validation, multi-condition, unknown, invalid op ignored, batch run, static check that the module contains no fetch/urllib/http calls). Full suite: **41 tests OK**.
- Optional later: adapter to the hosted System One endpoint behind the same interface (never required; no paid dependency).
- Known nuance: ordered rules mean a string answer is valid for a `text` question if it matches first — order rules intentionally (shown in tests).
