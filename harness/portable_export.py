"""Explicit, minimal encrypted export of one completed execution evidence record.

Never collect an entire programme directory for one task. Validate the selected
three original files against a prior trusted output receipt, revalidate a private
snapshot, encrypt only that snapshot and verify the actual archive round trip.
This is local data minimisation, not semantic redaction, secure erasure, hostile
filesystem isolation, or independent acceptance.
"""
from __future__ import annotations

import hashlib
import hmac
from pathlib import Path
import tempfile

from . import vault
from .implementation_executor import _read_local, replay_completed_execution
from .local_json_state import canonical
from .portable_evidence import _write_private, _sync_directory
from .recovery_rehearsal import DIGEST, verified_archive_restore
from .worker_results import SAFE_ID_RE

SCHEMA = "aetherius.portable-execution-evidence-export/v1"


class ExportError(ValueError):
    pass


def _sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def export_execution_evidence(evidence_store, archive, task_id, trusted_output_digest, passphrase):
    """Write one encrypted selected-task archive to an explicitly fresh path."""
    if (not isinstance(task_id, str) or not SAFE_ID_RE.fullmatch(task_id)
            or not isinstance(trusted_output_digest, str) or not DIGEST.fullmatch(trusted_output_digest)):
        raise ExportError("task and prior trusted output receipt required")
    created = []
    try:
        source = vault._local_path(evidence_store)
        target = vault._local_path(archive)
        if not source.is_dir() or target.exists() or source == target or source in target.parents:
            raise ExportError("fresh archive outside source evidence store required")
        relative = {"journal": "checkpoints/" + task_id + ".jsonl",
                    "raw_response": "raw/" + task_id + ".json",
                    "record": "records/" + task_id + ".json"}
        before = replay_completed_execution(source, task_id)
        if (not hmac.compare_digest(before["output_digest"], trusted_output_digest)
                or before["task_id"] != task_id or before["read_only"] is not True
                or before["independent_acceptance"] is not False):
            raise ExportError("source evidence differs from prior trusted receipt")
        data = {role: _read_local(source, path) for role, path in relative.items()}
        with tempfile.TemporaryDirectory(prefix="a1-selective-evidence-export-") as tmp:
            root = Path(tmp).resolve()
            selected = root / "selected"
            snapshot = selected / "evidence"
            # No recursive copy of source; only write the exact allowlist.
            for role, rel in relative.items():
                path = snapshot / rel
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                _write_private(path, data[role], [])
            if (replay_completed_execution(snapshot, task_id) != before
                    or replay_completed_execution(source, task_id) != before
                    or any(_read_local(source, rel) != data[role] for role, rel in relative.items())):
                raise ExportError("source evidence changed during selection")
            staged = root / "selected.a1bk"
            result = vault.create_backup(selected, staged, passphrase)
            raw = vault._read_regular(staged, vault.MAX_CONTAINER + 1024)
            archive_digest = _sha(raw)
            if result["files"] != 3 or "sha256:" + result["sha256_of_archive"] != archive_digest:
                raise ExportError("selected archive count or digest mismatch")
            # Verify the actual encrypted archive and every restored byte;
            # the archive is not published until both temp stores are cleaned.
            with verified_archive_restore(staged, task_id, archive_digest,
                                          trusted_output_digest, passphrase) as (restored, replay, size, count):
                if (count != 3 or size != len(raw) or replay != before
                        or {p.relative_to(restored).as_posix() for p in restored.rglob("*") if p.is_file()}
                        != set(relative.values())
                        or any(_read_local(restored, rel) != data[role] for role, rel in relative.items())):
                    raise ExportError("encrypted selected evidence failed exact round trip")
        # The destination receives encrypted bytes only. Exclusive create;
        # never overwrite an archive, source or unrelated filesystem data.
        _write_private(target, raw, created)
        _sync_directory(target.parent)
        if vault._read_regular(target, vault.MAX_CONTAINER + 1024) != raw:
            raise ExportError("published archive differs from verified bytes")
        report = {"schema": SCHEMA, "task_id": task_id,
                  "archive_digest": archive_digest, "archive_bytes": len(raw),
                  "output_digest": trusted_output_digest, "artifact_count": 3,
                  "artifact_sha256": {role: _sha(value) for role, value in data.items()},
                  "process_receipt_digests": [p["receipt_digest"] for p in before["process_receipts"]],
                  "scope": "local-selected-completed-execution-evidence-only",
                  "roundtrip_verified": True, "other_state_exported": False,
                  "tools_reexecuted": False, "independent_acceptance": False}
        report["export_digest"] = _sha(canonical(report))
        return report
    except (vault.VaultError, OSError, ValueError, TypeError, KeyError) as exc:
        for path in reversed(created):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        if isinstance(exc, ExportError):
            raise
        raise ExportError("portable execution evidence export unavailable or inconsistent") from None
