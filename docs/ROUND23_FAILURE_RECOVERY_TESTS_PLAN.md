# Round 23 separately authorised remote failure / timeout / cancellation-recovery test plan

Status: **PREPARED; NOT AUTHORISED OR EXECUTED.** Each remote scenario requires its own explicit
owner approval and one-shot publication; no production workers, live providers, `harness_llm`,
external projects or paid infrastructure are authorised.

## Minimum necessary remote scenarios
1. **Timeout / max_seconds enforcement (`ROUNDTRIP-FAIL-0001`)**
   - Fixed synthetic command `fixed-synthetic:timeout` sleeps longer than `limits.max_seconds`.
   - Request binds `max_seconds` within hard range (e.g. 2s), source revision, workflow blob,
     runtime config digest/image, logical `workspace_id` only (no absolute device path).
   - Expected: container `timeout` terminates the task; no successful `worker-result/v1`;
     job ends failed/uncertain; reservation conservatively settled; no task evidence attached.
2. **Bounded failure result (`ROUNDTRIP-FAIL-0002`)**
   - Fixed synthetic failing fixture produces non-zero/failed test result.
   - Expected: worker-result/v1 status `failed`; job failed; conservative accounting; no verified
     task/workflow completion; duplicate dispatch/finalisation rejected.
3. **Cancellation / recovery (`ROUNDTRIP-FAIL-0003`)**
   - Trigger remote fixed synthetic task; request cancellation through Agent Bridge while
     leased/running; verify cancellation recorded, conservative settlement, explicit requeue
     requiring a new reservation (never automatic repeat), and no successful final verification.
4. **Output-limit enforcement (`ROUNDTRIP-FAIL-0004`)**
   - Fixed synthetic output exceeds a small `limits.max_output_bytes` (e.g. 256).
   - Expected: workflow rejects output over limit before artifact upload; job not completed;
     conservative accounting.

## Common controls
- One-shot push-trigger request per scenario, deleted after use through approved deletion protocol.
- Hard caps enforced by workflow: `max_seconds <= 120`, `max_output_bytes <= 200000`; fixed
  container flags/image unchanged from QUAL-0002.
- Public payloads use logical `workspace_id`; absolute local workspace paths omitted.
- Any uncertain outcome is recovered explicitly; execution is never automatically repeated.
