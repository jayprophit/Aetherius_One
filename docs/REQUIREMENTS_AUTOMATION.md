# Requirements Completion Engine — operator guide

Status: implemented locally; no live providers/remote execution or publication authority self-granted.

## Components reused
- Canonical 620 requirements: `registry/REQUIREMENT_CROSSWALK.json` (permanent IDs preserved).
- Durable state: existing `JsonStore` document `requirements_programme`.
- Work/evidence/verification concepts aligned with TaskBoard, WorkflowEngine, Agent Bridge, ProviderGate and budget/execution stores.
- Web control plane: `/api/requirements` exposes authoritative programme state (read-only).

## Commands (Python API)
```python
from harness.requirements_engine import RequirementsEngine
eng = RequirementsEngine("repo", "requirements-state")
eng.ingest()                         # ingest all 620 permanent requirements
eng.index_repositories()             # incremental read-only repo index
eng.build_dependency_graph()         # deterministic DAG/critical path
eng.reconcile_batch(batch_size=50)   # resumable reconciliation cursor
eng.plan_work_package("INF-003")     # generate work package (READY)
eng.set_mode("continuous")           # audit|plan|build|verify|continuous|recovery|review
eng.pause(); eng.resume(); eng.stop()
eng.recover()                        # recover expired/interrupted leases
eng.execute(executor=..., verifier=..., worker="worker-1", limit=1)
eng.dashboard_summary()
eng.prepare_publication_package()    # package only; owner approval still required
```
`execute` requires an authorised executor callback and an independent verifier callback whose identity differs from the implementation worker. No live provider or remote execution is enabled by default.

## Lifecycle
UNMAPPED → DISCOVERY → RECONCILED → PLANNED → READY → IMPLEMENTING → TESTING →
INDEPENDENT_REVIEW → INTEGRATION_VALIDATION → VERIFIED → COMPLETE.
Exceptional: BLOCKED, FAILED, RETRY_PENDING, CANCELLED, APPROVAL_REQUIRED, RESEARCH_ONLY, DEFERRED, SUPERSEDED.

## Safety
- Permanent IDs preserved; no replacement IDs.
- Repository content treated as untrusted evidence; static index only.
- No self-verification: verifier identity must differ from implementation worker.
- Retry limits + blocked state prevent infinite loops; one blocked requirement does not halt others.
- No publication/merge/remote job without explicit owner approval.
- Resource limits default to zero additional spend (`max_cost: 0`).

## Runner, executor/verifier adapters and dependency classes (latest)
- `harness/requirements_runner.py` — `ProgrammeRunner` with `run_once`, `run_batch`, `run_continuous`, `emergency_stop`, pause/resume/stop, lease recovery, no-progress detection and checkpointing.
- `harness/execution_adapters.py` — `PiHostExecutor` (durable `pi_host_inbox` work-package queue + injected host callback; explicitly blocks when Pi has no autonomous spawn API) and `IndependentVerifier` (separate verifier identity, rejects missing/failing tests/artifacts).
- `discover_dependencies()` classifies confirmed/inferred/candidate/unresolved dependencies; scheduler uses confirmed dependencies only.
- Cross-repository discovery report: `reports/canonical-repos-discovery.json` (615 public repos checked; canonical matches include Aetherius-OS, Genesis, Genesis-Model, Agent-Bridge, IDE-Workspace, Universal-Bridge, Aetherius_One, genesis-world).
