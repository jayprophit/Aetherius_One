"""Stage 109D: adapter connecting EngineeringScheduler to the qualified federation route.

Lifecycle ownership: the scheduler (through ProgrammeControlStore) is the single
authoritative owner of lease acquisition, evidence completion and release. This
adapter exposes an executor that calls FederationOrchestrator.dispatch_task with
``manage_lease=False`` and the scheduler's exact lease id, so the orchestrator:

- does NOT acquire a second lease or complete/release the task itself;
- refuses to dispatch unless the caller holds the expected active lease;
- returns the validated capability result for the scheduler to bind into its own
  evidence record and complete through the authoritative store.

Route: ProgrammeControlStore -> EngineeringScheduler -> FederationOrchestrator ->
Hive Mind node -> Agent-Bridge capability proxy -> Ergynth capability service ->
isolated sandbox -> evidence -> authoritative completion -> next eligible task.
"""
from __future__ import annotations

from harness.capability_result_contracts import validate_capability_result
from harness.engineering_scheduler import EngineeringScheduler
from harness.federation_orchestration import FederationOrchestrator


def make_federation_executor(orchestrator, *, default_capability=None, default_payload=None,
                             default_verify=None, timeout=None):
    """Build a scheduler executor that dispatches a task through the federation route."""
    def executor(body, ctx):
        capability = body.get("federation_capability") or default_capability
        payload = body.get("federation_payload")
        if payload is None:
            payload = default_payload if default_payload is not None else {}
        verify = body.get("federation_verify")
        if verify is None:
            verify = default_verify if default_verify is not None else {}
        if not isinstance(capability, str) or not capability:
            return {"ok": False, "classification": "missing_capability", "detail": "task has no federation_capability"}
        # per-attempt idempotency: duplicates inside one attempt are suppressed, while a
        # legitimate scheduler retry (new attempt) is not permanently poisoned by a cached
        # failed outcome from an earlier attempt.
        attempt_idem = "%s#attempt%d" % (body["task_id"], int(ctx.get("attempt", 1)))
        outcome = orchestrator.dispatch_task(
            body["task_id"], capability=capability, payload=payload, verify=verify,
            timeout=timeout, manage_lease=False, expected_lease_id=ctx["lease_id"], now=ctx["now"],
            idempotency_key=attempt_idem)
        if outcome.get("ok"):
            # S109D-F011/F012: transport + invocation success is NOT functional success.
            envelope = outcome.get("result")
            valid, classification, why = validate_capability_result(capability, envelope)
            if not valid:
                return {"ok": False, "classification": classification,
                        "detail": ("capability contract rejected result: " + why)[:240]}
            payload = envelope.get("result") if isinstance(envelope, dict) else {}
            return {"ok": True, "classification": "completed", "summary": "federated " + capability,
                    "result": {"capability": capability, "route": "scheduler_federation",
                               "validated": True,
                               "federation_evidence_digest": outcome.get("evidence_digest"),
                               "result_runtime": outcome.get("result_runtime"),
                               "destination_runtime": outcome.get("destination_runtime"),
                               "peer_id": outcome.get("peer_id"),
                               "correlation_id": outcome.get("correlation_id"),
                               "capability_result": payload,
                               "capability_evidence_digest": (envelope or {}).get("evidence_digest")}}
        detail = ""
        err = outcome.get("error")
        if isinstance(err, dict):
            detail = str(err.get("code", "")) + ": " + str(err.get("detail", ""))[:160]
        return {"ok": False, "classification": str(outcome.get("classification") or "federation_failure"),
                "detail": detail[:240]}
    return executor


def make_federated_scheduler(store, orchestrator, session="scheduler-federated", **kwargs):
    """Scheduler whose executor drives the qualified federation route for every task."""
    executor = make_federation_executor(orchestrator, timeout=kwargs.pop("dispatch_timeout", None))
    return EngineeringScheduler(store, session, executor, **kwargs)
