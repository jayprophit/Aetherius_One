# Round 23 handover — Agent Bridge, worker contracts and isolated execution

## Exact checkpoint
- Repository: `jayprophit/Pi-Agent`, branch `foundation-hardening`
- Round 22 completed on top of baseline `91b44f316b8051b8af995a9c2f1bc0c50263a2ed`.
- Test baseline to preserve: **267 passing tests** (232 original + 16 Round 21 + 17 Round 22).
- Live providers and `harness_llm` remain disabled; connected workers remain disabled; `main` untouched.

## What Round 22 delivered (do not rebuild)
- `harness/workspace.py`: logical path confinement, protected-file exclusions, staging isolation,
  per-project `WorkspaceRegistry` and explicit fail-closed isolated-worker capability.
- `harness/evidence.py`: bound evidence manifest verification and completion gate.
- `harness/changes.py`: read-only change proposals, completion reports, stale-baseline rejection,
  approval-bound publication authorisation; direct publication refused.
- `harness/workflow.py`: `WorkflowStore`/`WorkflowEngine`, permanent workflow IDs, durable
  checkpoints/transitions, cancellation/emergency-stop/accounting-failure handling, serialised runs.
- `harness/workers.py`: declarative `worker-job/v1` contract; dispatch fails closed.
- `harness/project_engine.py`: PCE extended with workspace confinement, evidence/proposal outputs and
  optional Round 21 budget/reservation preflight.
- `harness/dashboard.py`, `harness/iface.py`, `harness/schema.py`, `harness/validation.py` extended.

## Round 23 prerequisites (exact)
1. Preserve all 267 tests and the single `JsonExecutionStore` execution-accounting authority; no
   second budget/provider-request/approval/workflow authority.
2. Choose and document an owner-authorised isolated worker environment (for example a Crabbox/Linux
   machine, GitHub Actions ephemeral worker or container host). The iPad runtime has no OS sandbox.
3. Implement the worker adapter behind `harness/workers.py` contracts:
   - job spec validation (project/workflow/task/workspace/revision/acceptance/evidence/limits),
   - no credentials in job specs; secrets only via owner-configured worker secret injection,
   - isolated workspace materialisation from an authorised snapshot/revision digest,
   - bounded command execution with time/output limits, cancellation and emergency-stop propagation,
   - artifact collection with digests and bound evidence records,
   - no network unless explicitly owner-authorised per job,
   - fail closed when isolation cannot be proven; never fall back to in-process execution of
     untrusted code.
4. Connect the Agent Bridge to the durable `WorkflowStore`/task board without introducing a competing
   state store; workers consume jobs and return evidence only.
5. Preserve the `repo_batch` dry-run → `APPROVE <manifest_digest>` → `expected_head` protocol; no
   direct writes, force pushes, automatic merges or main changes.
6. Keep live Python/TypeScript model transport and `harness_llm` disabled; mocked transport only
   unless Round 24 owner authorisation explicitly enables bounded live smoke tests.
7. Add integration tests for worker isolation, cancellation/emergency stop, interrupted worker
   recovery, duplicate job dispatch rejection, evidence binding to worker/revision, and
   unauthorised/unsupported isolation fail-closed behaviour.
8. Run full suite, schema validation, crosswalk check and Mission Control generation; publish only
   via repo_batch owner approval; report actual commit SHA.

## Known Round 22 limitations carried into Round 23
- Logical workspace confinement is not an OS sandbox.
- Synthetic fixture revision identity is snapshot digest; external repository revision binding needs
  the worker/repository adapter.
- Connected workers, external-project execution and live providers are disabled.
