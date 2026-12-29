"""Import one completed execution's exact evidence from a trusted A1 archive.

A portable store contains only the task's original record, raw response and
implementation journal, no other task or live control state. The caller must
choose a fresh private destination and supply prior trusted archive/output
receipts. This is a local cooperating-filesystem operation, not a distributed
transaction, independent acceptance, or secure plaintext storage service.
"""
from __future__ import annotations

import hashlib
import os

from . import vault
from .implementation_executor import _read_local, replay_completed_execution
from .local_json_state import canonical
from .recovery_rehearsal import RecoveryError, verified_archive_restore

SCHEMA = "aetherius.portable-execution-evidence-import/v1"


class PortabilityError(ValueError):
    pass


def _sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _write_private(path, data, created):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                 getattr(os, "O_BINARY", 0), 0o600)
    created.append(path)
    with os.fdopen(fd, "wb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def _sync_directory(path):
    # POSIX directory durability when exposed by the host; on platforms
    # without O_DIRECTORY, only file fsync is promised.
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def import_execution_evidence(archive, destination, task_id, trusted_archive_digest,
                              trusted_output_digest, passphrase):
    """Restore and verify exactly one task's evidence into a fresh store."""
    dirs = []
    files = []
    try:
        destination = vault._local_path(destination)
        if destination.exists():
            raise PortabilityError("destination must be fresh")
        with verified_archive_restore(archive, task_id, trusted_archive_digest,
                                      trusted_output_digest, passphrase) as (store, replay, _, _):
            relative = {
                "journal": "checkpoints/" + task_id + ".jsonl",
                "raw_response": "raw/" + task_id + ".json",
                "record": "records/" + task_id + ".json",
            }
            payload = {name: _read_local(store, path) for name, path in relative.items()}
            if replay_completed_execution(store, task_id) != replay:
                raise PortabilityError("restored evidence changed during selection")
        # Only after verified temporary plaintext cleanup do we make durable
        # output. Destination creation is exclusive; no overwrite or merge.
        destination.mkdir(mode=0o700)
        dirs.append(destination)
        for name in ("checkpoints", "raw", "records"):
            child = destination / name
            child.mkdir(mode=0o700)
            dirs.append(child)
        for name in ("journal", "raw_response"):
            target = destination / relative[name]
            _write_private(target, payload[name], files)
            _sync_directory(target.parent)
        # The authoritative publication record is committed last, atomically.
        # An interrupted import before this point cannot replay as completed.
        record = destination / relative["record"]
        pending = record.parent / ".record.pending"
        _write_private(pending, payload["record"], files)
        os.replace(pending, record)
        files[-1] = record
        _sync_directory(record.parent)
        _sync_directory(destination)
        _sync_directory(destination.parent)
        observed = replay_completed_execution(destination, task_id)
        if observed != replay or any(_read_local(destination, rel) != payload[name]
                                     for name, rel in relative.items()):
            raise PortabilityError("fresh portable store failed readback")
        report = {
            "schema": SCHEMA, "task_id": task_id,
            "archive_digest": trusted_archive_digest, "output_digest": trusted_output_digest,
            "artifact_sha256": {name: _sha(data) for name, data in payload.items()},
            "artifact_count": len(payload), "replayed_tool_steps": len(observed["steps"]),
            "process_receipt_digests": [p["receipt_digest"] for p in observed["process_receipts"]],
            "scope": "local-portable-completed-execution-evidence-only",
            "fresh_destination_verified": True, "live_state_imported": False,
            "tools_reexecuted": False, "independent_acceptance": False,
        }
        report["import_digest"] = _sha(canonical(report))
        return report
    except (vault.VaultError, RecoveryError, OSError, ValueError, TypeError, KeyError) as exc:
        # Delete only entries created by this call, never recursively delete
        # a pre-existing destination or unknown files. Remove record first.
        for path in reversed(files):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        for path in reversed(dirs):
            try:
                path.rmdir()
            except OSError:
                pass
        if isinstance(exc, PortabilityError):
            raise
        raise PortabilityError("portable execution evidence import unavailable or inconsistent") from None
