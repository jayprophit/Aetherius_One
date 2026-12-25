# Provider runtime decision (Phase 1 interim — single-runtime restriction)

Status: **interim policy, self-tested only; no live provider calls enabled.** Owner approval for any change to this policy is required.

## Decision
1. The **Python harness** (`harness/provider_gate.py` + `harness/budgets.py`) is the only authorised Aetherius-managed model-request path. It requires a registered project/task/agent, an atomic reservation, and a one-use, action-bound `ProviderGate` authorisation consumed before transport. All current evidence uses mocked transport.
2. The **TypeScript model transport** (`extensions/subagents.ts`) and the **`harness_llm` bridge** remain **disabled for real requests**. They refuse before key access and before network. Environment flags are not accepted as authority.
3. **Ordinary Pi conversation model access** is Pi infrastructure, separate from the Aetherius ledger; it is not claimed to be budget-controlled by this harness.
4. No provider path may fall back to an unknown-cost or paid model: OpenCode Go Flash/Pro remain the intended subscription routes; OpenRouter fallback must be verified zero-cost (`openrouter/free` or `:free`).
5. Live enablement requires, at minimum: a tested one-use TS→Python reservation channel **or** removal of TS model calls plus an explicit owner decision, Secure Enclave challenge-response for consequential actions, and independent review. Until then every live path stays refused.

## Why this is the right interim
A cross-runtime reservation protocol cannot be honestly verified on the iPad (no Node, TypeScript not executable here). Keeping TypeScript transport disabled closes the bypass without simulating controls that were not tested.

## Follow-up
- `PI-001`: design and test the one-use TS→Python reservation channel on an environment that can execute TypeScript tests, or formally delete TS model transport.
- `PI-003`/`PI-008`: app-side challenge signing, reviewer enrollment and key-loss recovery.
