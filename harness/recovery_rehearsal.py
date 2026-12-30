"""Rehearse a single completed engineering task's recovery from a local A1 backup.

Authenticating an archive and restoring its members does not establish that a
particular task is recoverable. This separate operation binds the exact
encrypted archive bytes and a prior trusted task-output receipt, restores into
a private temporary directory, and replays the recovered evidence. It never
modifies an original store or executes recorded tools.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
from pathlib import Path
import re
import tempfile

from . import vault
from .implementation_executor import replay_completed_execution, ExecutorError
from .local_json_state import canonical
from .worker_results import SAFE_ID_RE

SCHEMA = "aetherius.execution-recovery-rehearsal/v1"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


class RecoveryError(ValueError):
    pass


def _sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


@contextmanager
def verified_archive_restore(archive, task_id, trusted_archive_digest,
                             trusted_output_digest, passphrase):
    """Private temporary restore of an exactly pinned archive and task replay.

    Callers must not publish a success result until this context has exited
    and the temporary plaintext has been removed.
    """
    if (not isinstance(task_id, str) or not SAFE_ID_RE.fullmatch(task_id)
            or any(not isinstance(d, str) or not DIGEST.fullmatch(d)
                   for d in (trusted_archive_digest, trusted_output_digest))):
        raise RecoveryError("valid task identity and both prior trusted receipts required")
    try:
        raw = vault._read_regular(vault._local_path(archive), vault.MAX_CONTAINER + 1024)
        if not hmac.compare_digest(_sha(raw), trusted_archive_digest):
            raise RecoveryError("archive differs from prior trusted receipt")
        with tempfile.TemporaryDirectory(prefix="a1-recovery-rehearsal-") as directory:
            root = Path(directory).resolve()
            snapshot = root / "snapshot.a1bk"
            snapshot.write_bytes(raw)  # parent is a private temp directory
            restored = root / "restored"
            receipt = vault.restore_backup(snapshot, restored, passphrase)
            store = restored / "evidence"
            replay = replay_completed_execution(store, task_id)
            if (not hmac.compare_digest(replay["output_digest"], trusted_output_digest)
                    or replay["task_id"] != task_id or replay["read_only"] is not True
                    or replay["independent_acceptance"] is not False):
                raise RecoveryError("restored execution differs from prior trusted receipt")
            yield store, replay, len(raw), receipt["restored_files"]
    except (vault.VaultError, ExecutorError, OSError, ValueError, TypeError,
            KeyError, UnicodeError) as exc:
        if isinstance(exc, RecoveryError):
            raise
        raise RecoveryError("execution recovery rehearsal unavailable or inconsistent") from None


def rehearse_execution_recovery(archive, task_id, trusted_archive_digest,
                                trusted_output_digest, passphrase):
    """Return digest-only evidence of an actual isolated restore and replay.

    Both prior receipts must come from a channel trusted by the caller. This
    is a local functional rehearsal, not an independent acceptance decision,
    whole-system restoration, secure erase, or protection on a hostile host.
    """
    with verified_archive_restore(archive, task_id, trusted_archive_digest,
                                  trusted_output_digest, passphrase) as (store, replay, size, count):
        report = {
            "schema": SCHEMA, "task_id": task_id,
            "archive_digest": trusted_archive_digest,
            "archive_bytes": size,
            "restored_files": count,
            "output_digest": replay["output_digest"],
            "journal_sha256": replay["journal_sha256"],
            "replayed_tool_steps": len(replay["steps"]),
            "process_receipt_digests": [p["receipt_digest"] for p in replay["process_receipts"]],
            "scope": "local-completed-execution-evidence-only",
            "restore_verified": True, "tools_reexecuted": False,
            "independent_acceptance": False,
        }
        report["rehearsal_digest"] = _sha(canonical(report))
    return report
