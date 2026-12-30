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

import contextlib
import json
import os
import tempfile

from harness.capability_result_contracts import validate_capability_result, test_request_digest
from harness.engineering_scheduler import EngineeringScheduler, fcntl
from harness.federation_orchestration import FederationOrchestrator


# Only these capabilities are declared read-only by the Ergynth service.
READ_ONLY = {"engineering.discover", "engineering.source_read", "engineering.test_discover",
             "engineering.plan", "engineering.work_package", "engineering.verify"}


def _notes_path(orchestrator):
    return os.path.join(orchestrator.state_dir, "scheduler-op-identity.json")


def _load_rotation(orchestrator):
    path = _notes_path(orchestrator)
    marker = path + ".initialized"
    if not os.path.exists(path):
        if os.path.exists(marker):
            raise ValueError("initialized operation identity state missing")
        data = {}
        _save_rotation(orchestrator, data)
    else:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or any(
                not isinstance(k, str) or not isinstance(v, dict)
                or type(v.get("rotation", 0)) is not int or v.get("rotation", 0) < 0
                for k, v in data.items()):
            raise ValueError("operation identity state corrupt")
    if not os.path.exists(marker):
        _atomic_json(marker, {"schema": "scheduler-op-identity-initialized/v1"})
    return data


def _atomic_json(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".opid-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        if os.name != "nt":
            dfd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _save_rotation(orchestrator, data):
    _atomic_json(_notes_path(orchestrator), data)


@contextlib.contextmanager
def _rotation_guard(orchestrator):
    if fcntl is None:
        raise ValueError("operation identity locking unavailable")
    os.makedirs(orchestrator.state_dir, exist_ok=True)
    fd = os.open(_notes_path(orchestrator) + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield _load_rotation(orchestrator)
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _safe_rotation_reason(capability, envelope, payload):
    # Transport failure, unknown contract, and malformed or rejected mutating
    # evidence never grant permission to dispatch a new operation identity.
    if not isinstance(envelope, dict) or envelope.get("ok") is not True:
        return None
    if capability in READ_ONLY:
        return "read_only_contract_recheck"
    if capability == "engineering.test_execute":
        result = envelope.get("result")
        if (isinstance(result, dict)
                and result.get("status") in ("isolation_unavailable", "execution_unavailable")
                and result.get("executed") is False and result.get("exit_code") is None
                and result.get("verified") is False
                and test_request_digest(payload) is not None
                and result.get("argv_sha256") == test_request_digest(payload)):
            return "confirmed_non_execution"
    return None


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
        try:
            with _rotation_guard(orchestrator) as notes:
                entry = notes.get(body["task_id"], {})
                rotation = entry.get("rotation", 0)
                # Old versions rotated on almost every error. Do not trust an
                # inherited nonzero mutation rotation without explicit safe basis.
                if (rotation and capability not in READ_ONLY
                        and not (capability == "engineering.test_execute"
                                 and entry.get("reason") == "confirmed_non_execution")):
                    return {"ok": False, "classification": "reconciliation_required",
                            "detail": "historical operation rotation has no safe evidence"}
        except (ValueError, OSError):
            return {"ok": False, "classification": "operation_identity_unavailable",
                    "detail": "cannot trust operation identity state; no dispatch performed"}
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
                safe_reason = _safe_rotation_reason(capability, envelope, payload)
                if safe_reason:
                    try:
                        with _rotation_guard(orchestrator) as notes:
                            entry = dict(notes.get(body["task_id"], {}))
                            if entry.get("rotation", 0) == rotation:
                                entry.update(rotation=rotation + 1, reason=safe_reason)
                                notes[body["task_id"]] = entry
                                _save_rotation(orchestrator, notes)
                    except (ValueError, OSError):
                        return {"ok": False, "classification": "operation_identity_unavailable",
                                "detail": "cannot safely persist next operation identity"}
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
        # No successful capability envelope: never infer side-effect freedom
        # from a broad error classification. Preserve the exact operation ID.
        return {"ok": False, "classification": classification, "detail": detail[:240]}
    return executor


def make_federated_scheduler(store, orchestrator, session="scheduler-federated", **kwargs):
    """Scheduler whose executor drives the qualified federation route for every task."""
    executor = make_federation_executor(orchestrator, timeout=kwargs.pop("dispatch_timeout", None))
    return EngineeringScheduler(store, session, executor, **kwargs)
