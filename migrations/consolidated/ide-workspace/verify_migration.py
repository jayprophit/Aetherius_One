#!/usr/bin/env python3
"""Verify the pinned IDE-Workspace chunk archive and retained IDE source parity.

The production CLI cannot replace its source-manifest trust anchor. Chunks are
read once, checked individually and together, and the exact member inventory
is verified without filesystem extraction. Visual references are explicitly
archive-only; successful verification is not source retirement, semantic
migration equivalence, remote provenance authentication or independent review.
"""
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_archive_verify import (sha, _path, _read_regular, _verify_archive,
                                   _validated_manifest, HEX, MAX_JSON, MAX_FILE)
from migration_evolution import load_ledger, verify_evolution_ledger

SOURCE_MANIFEST_SHA256 = "c9aa1d19a2199c854acb30b621f130404586c7c66082487d270317d4b32a2494"
ARCHIVE_ROOT = "jayprophit-IDE-Workspace-f6ae572"
MAX_ARCHIVE = 64 * 1024 * 1024
MAX_CHUNK = 8 * 1024 * 1024
ARCHIVE_ONLY = "references/visuals/"


def _read_chunks(base, manifest):
    """Pin exact validated chunk bytes in declared order; no second read."""
    chunks = manifest.get("archive_chunks")
    if not isinstance(chunks, list) or not 1 <= len(chunks) <= 128:
        raise ValueError("invalid archive chunk inventory")
    seen = set()
    parts = []
    total = 0
    for row in chunks:
        if not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}:
            raise ValueError("invalid archive chunk metadata")
        rel = row["path"]
        path = _path(rel)
        if (len(path) != 2 or path[0] != "archive" or rel in seen or
                type(row["bytes"]) is not int or not 0 < row["bytes"] <= MAX_CHUNK or
                not isinstance(row["sha256"], str) or not HEX.fullmatch(row["sha256"])):
            raise ValueError("invalid or duplicate archive chunk")
        seen.add(rel)
        data = _read_regular(base.joinpath(*path), MAX_CHUNK)
        if len(data) != row["bytes"] or sha(data) != row["sha256"]:
            raise ValueError("archive chunk size or sha256 mismatch")
        total += len(data)
        if total > manifest["archive_bytes"] or total > MAX_ARCHIVE:
            raise ValueError("archive chunk total exceeds manifest")
        parts.append(data)
    raw = b"".join(parts)
    if len(raw) != manifest["archive_bytes"] or sha(raw) != manifest["archive_sha256"]:
        raise ValueError("reconstructed archive size or sha256 mismatch")
    return raw


def verify_snapshot(root, *, expected_manifest_digest, archive_root):
    """Internal explicit trust anchor; production CLI uses preserved baseline."""
    errors = []
    archive_digest_ok = False
    verified_archive = 0
    verified_integrated = 0
    verified_unchanged = 0
    verified_evolved = 0
    verified_added = 0
    verified_removed = 0
    verified_renamed = 0
    archive_only = 0
    missing = []
    mismatch = []
    try:
        root = Path(root).resolve()
        base = root / "migrations" / "consolidated" / "ide-workspace"
        manifest = _validated_manifest(_read_regular(base / "SOURCE_MANIFEST.json", MAX_JSON),
                                       expected_manifest_digest, MAX_ARCHIVE)
        raw = _read_chunks(base, manifest)
        archive_digest_ok = True
        verified_archive = _verify_archive(raw, manifest, archive_root)
        ledger_path = base / "DESTINATION_EVOLUTION.json"
        if ledger_path.exists() or ledger_path.is_symlink():
            ledger = load_ledger(ledger_path)
            baseline_files = {}
            for rel, meta in manifest["files"].items():
                if rel.startswith(ARCHIVE_ONLY):
                    archive_only += 1
                else:
                    baseline_files[rel] = meta["sha256"]

            def reader(rel):
                path = root.joinpath("ide", *_path(rel))
                try:
                    return _read_regular(path, MAX_FILE)
                except FileNotFoundError:
                    return None
                except (OSError, ValueError):
                    # Unsafe/unreadable entries are a mismatch, not a crash.
                    return b""

            result = verify_evolution_ledger(
                ledger, baseline_files=baseline_files,
                baseline_manifest_sha256=expected_manifest_digest,
                migration_id="ide-workspace", file_reader=reader)
            errors.extend(result["errors"])
            missing.extend(result["missing"])
            mismatch.extend(result["mismatched"])
            verified_integrated = result["verified_integrated_files"]
            verified_unchanged = result["verified_unchanged_files"]
            verified_evolved = result["verified_evolved_files"]
            verified_added = result["verified_added_files"]
            verified_removed = result["verified_removed_files"]
            verified_renamed = result["verified_renamed_files"]
        else:
            for rel, meta in manifest["files"].items():
                if rel.startswith(ARCHIVE_ONLY):
                    archive_only += 1
                    continue
                path = root.joinpath("ide", *_path(rel))
                try:
                    data = _read_regular(path, MAX_FILE)
                except FileNotFoundError:
                    missing.append(rel)
                    continue
                except (OSError, ValueError):
                    mismatch.append(rel)
                    continue
                if len(data) != meta["bytes"] or sha(data) != meta["sha256"]:
                    mismatch.append(rel)
                else:
                    verified_integrated += 1
                    verified_unchanged += 1
    except (OSError, ValueError, TypeError, KeyError, tarfile.TarError, EOFError, RuntimeError) as exc:
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        errors.append("IDE migration verification failed: " + reason[:256])
    errors += ["missing integrated " + rel for rel in missing[:20]]
    errors += ["integrated hash or file identity mismatch " + rel for rel in mismatch[:20]]
    return {"ok": not errors, "verified_archive_files": verified_archive,
            "verified_integrated_files": verified_integrated,
            "verified_unchanged_files": verified_unchanged,
            "verified_evolved_files": verified_evolved,
            "verified_added_files": verified_added,
            "verified_removed_files": verified_removed,
            "verified_renamed_files": verified_renamed,
            "archive_only_reference_files": archive_only,
            "archive_digest_ok": archive_digest_ok, "missing_integrated": len(missing),
            "mismatch_integrated": len(mismatch), "errors": errors[:20],
            "source_manifest_sha256": expected_manifest_digest,
            "scope": "pinned-chunked-source-inventory-and-ide-byte-parity-not-retirement-or-independent-acceptance"}


def main(root):
    result = verify_snapshot(root, expected_manifest_digest=SOURCE_MANIFEST_SHA256, archive_root=ARCHIVE_ROOT)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
