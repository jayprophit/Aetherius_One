# Round 8 — unified integration milestone

Baseline: `6ee44d78…`, 182 tests and gateway mock 10/10. Round 8 local result: **197/197 Python tests passed, 0 skipped; gateway mock 10/10 passed**.

## Connected workflow
`harness/workflow.py`, callable as interface operation `workflow.run`, performs register → authorised fixture import → read-only assessment → requirement association → topological plan → shared task creation → reservation/reconciliation → synthetic execution/tests/evidence/review → project update → general task retrieval → validation-gated patch/handover → Mission Control → idempotent resume. Evidence: `reports/round8-workflow.json` (`PROJ-PI-AGENT`, `TASK-0001`, gate ready, 13 recorded stages, 180 mock tokens charged once).

PCE accepts an injected authoritative `TaskBoard`, so `run.synthetic`, `task.get`, `task.list`, Mission Control and evidence use the same state. Resume does not duplicate tasks, charges or evidence.

## Planning
`harness/planner.py`: DFS topological ordering, cycle and missing-dependency reporting, cross-project refs (`PROJ-X:task`), priorities and status-aware readiness. Dependent tasks are not ready until prerequisites are done.

## Budget/provider boundary
`harness/budgets.py`: registered project/task/agent references, input+maximum-output reservation, cooldown/retry checks before transport, cooperative timeout/cancellation, durable reservations, actual reconciliation, conservative missing usage, explicit overruns and automatic emergency suspension, complete pending project/task/agent breakdown. Limit increase and emergency-stop recovery through the interface require an owner key. Provider-reported usage may exceed a reservation where the provider cannot enforce a hard maximum; that overrun is charged, reported and suspends new requests.

`extensions/subagents.ts` now refuses real transport before `activeFetch` unless an authoritative Python-harness reservation marker is available; offline mocked selftest is still allowed and passes 10/10. **Live calls remain disabled.** This is a refusal boundary, not yet a cross-runtime reservation protocol.

## Assessment boundaries/crosswalk
Canonical authorised root; symlink-root rejection; one safe inventory for scan and hash; excluded/symlink files never hashed; report name/root confinement; redacted requirement/TODO excerpts; file/report limits; before/after source digest; INF/CAP/PAT recognition; static test counts labelled NOT executed results; status distinctions recorded. Pi-Agent crosswalk begins from its permanent CAP IDs rather than requiring a conventional REQUIREMENTS filename.

## Trust and validation
Approved fixture trust is bound to the exact digest of a fresh canonical fixture generated outside caller input, not its label. `harness/validation.py` is the common gate for patch and handover and checks review PASS, current staging digest, acceptance-test manifest, executed/no-skip results, task evidence files/hashes, task source revision/status and patch hash. Changed/missing artefacts invalidate readiness. Imported external code remains blocked.

## Runtime consistency
`runtime.receipt` reports committed/installed extension digests, reload requirement, interface version, execution capabilities, provider permissions and budget-gate status. Python cannot introspect an already-loaded TypeScript closure, so it states that loaded-instance verification is unavailable rather than claiming activation from a written file.

## Remaining blockers
- Cross-runtime TypeScript→Python reservation protocol not implemented; TS live provider transport is refused.
- Owner authority is a configured secret comparison, not Secure Enclave challenge/response identity.
- No isolated execution worker for external repositories.
- Runtime receipt cannot independently inspect the currently loaded extension closure.
- Assessment crosswalk remains heuristic/static, not semantic proof.
- Automated publishing remains restricted; no merge/main/visibility change/live call.
