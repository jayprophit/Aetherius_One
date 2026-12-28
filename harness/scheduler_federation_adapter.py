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

import json
import os
import tempfile

from harness.capability_result_contracts import validate_capability_result
from harness.engineering_scheduler import EngineeringScheduler
from harness.federation_orchestration import FederationOrchestrator


# Outcomes where the remote side may have executed the operation even though we saw an
# error: the logical operation identity must be kept (never rotated) so the retry
# reconciles with the recorded outcome instead of repeating a modification (F013).
UNCERTAIN_OUTCOMES = {"timeout", "peer_unavailable", "peer_unreachable", "malformed_response",
                      "store_error", "lease_conflict", "lease_expired", "service_unreachable"}


def _notes_path(orchestrator):
    return os.path.join(orchestrator.state_dir, "scheduler-op-identity.json")


def _load_rotation(orchestrator):
    path = _notes_path(orchestrator)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_rotation(orchestrator, data):
    os.makedirs(orchestrator.state_dir, exist_ok=True)
    directory = orchestrator.state_dir
    fd, tmp = tempfile.mkstemp(prefix=".opid-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True)
        os.replace(tmp, _notes_path(orchestrator))
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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
        # F013: the logical operation identity is stable across retries; it is rotated ONLY
        # after a validated, side-effect-free failure (e.g. isolation_unavailable). An
        # uncertain outcome (timeout/lost acknowledgement) keeps the same identity so the
        # retry reconciles against the recorded remote outcome instead of re-executing.
        rotation = int(_load_rotation(orchestrator).get(body["task_id"], {}).get("rotation", 0))
        op_idem = "%s#op%d" % (body["task_id"], rotation)
        outcome = orchestrator.dispatch_task(
            body["task_id"], capability=capability, payload=payload, verify=verify,
            timeout=timeout, manage_lease=False, expected_lease_id=ctx["lease_id"], now=ctx["now"],
            idempotency_key=op_idem)
        if outcome.get("ok"):
            # S109D-F011/F012/F014: transport + invocation success is NOT functional success.
            envelope = outcome.get("result")
            valid, classification, why = validate_capability_result(capability, envelope, payload)
            if not valid:
                notes = _load_rotation(orchestrator)
                entry = dict(notes.get(body["task_id"], {}))
                if classification in UNCERTAIN_OUTCOMES:
                    pass  # keep logical identity; reconcile on the next attempt
                else:
                    entry["rotation"] = rotation + 1
                notes[body["task_id"]] = entry
                _save_rotation(orchestrator, notes)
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
        classification = str(outcome.get("classification") or "federation_failure")
        err = outcome.get("error")
        detail = ""
        if isinstance(err, dict):
            detail = str(err.get("code", "")) + ": " + str(err.get("detail", ""))[:160]
        if classification not in UNCERTAIN_OUTCOMES:
            # validated failure without side effects -> a later attempt may use a fresh identity
            notes = _load_rotation(orchestrator)
            entry = dict(notes.get(body["task_id"], {}))
            entry["rotation"] = rotation + 1
            notes[body["task_id"]] = entry
            _save_rotation(orchestrator, notes)
        return {"ok": False, "classification": classification, "detail": detail[:240]}
    return executor


def make_federated_scheduler(store, orchestrator, session="scheduler-federated", **kwargs):
    """Scheduler whose executor drives the qualified federation route for every task."""
    executor = make_federation_executor(orchestrator, timeout=kwargs.pop("dispatch_timeout", None))
    return EngineeringScheduler(store, session, executor, **kwargs)
