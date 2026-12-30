#!/usr/bin/env python3
"""Verify the immutable Pi-Agent archive, exact inventory and destination parity.

The operator CLI pins the recovered source manifest from the preserved baseline,
not a caller-replaceable manifest or archive. Evolved destination bytes must
match their ledger records; nested history is validated structurally, but this
local verifier does not establish remote snapshot authenticity, independent
acceptance, source repository retirement or protection from a compromised
verifier/trusted baseline.
"""
import json
from pathlib import Path
import re
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_archive_verify import (sha, _json, _path, _read_regular, _verify_archive,
                                   _validated_manifest as _validate_common_manifest,
                                   HEX, MAX_JSON, MAX_FILE)

SOURCE_MANIFEST_SHA256 = "0a6ab43d1d5b56a65cde402deda4e4072e7555407f5ec0b05eabb8929c5a7bb2"
ARCHIVE_ROOT = "jayprophit-Pi-Agent-9e64c8e"
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MAX_ARCHIVE = 32 * 1024 * 1024
PREFIXES = ("harness/", "registry/", "agents/", "extensions/", "skills/", "web/",
            "departments/", "research/", "second-brain/", ".github/workflows/")
FIXED = ("pyproject.toml", "gen_packages_v3.py", "AGENTS.md", "LICENSE", "SECURITY.md",
         "GOVERNANCE_AND_COMPLIANCE.md", "DECENTRALISED_DATA_POLICY.md", "ONBOARDING_AND_NETWORK_ID.md")


def _validated_manifest(raw, expected_manifest_digest):
    m = _validate_common_manifest(raw, expected_manifest_digest, MAX_ARCHIVE)
    if len(_path(m.get("archive_file"))) != 1:
        raise ValueError("single-file archive layout invalid")
    return m


def _validate_evolution(entry, source_digest, actual_digest):
    """Validate current and nested prior ledger entries without rewriting."""
    if not isinstance(entry, dict) or entry.get("source_sha256") != source_digest:
        return False
    row = entry
    depth = 0
    while isinstance(row, dict):
        allowed = {"destination_sha256", "destination_snapshot", "disposition"}
        if depth == 0:
            allowed.add("source_sha256")
        if "previous_destination" in row:
            allowed.add("previous_destination")
        if (set(row) != allowed or not isinstance(row.get("destination_sha256"), str)
                or not HEX.fullmatch(row["destination_sha256"])
                or not isinstance(row.get("destination_snapshot"), str)
                or not COMMIT.fullmatch(row["destination_snapshot"])
                or not isinstance(row.get("disposition"), str)
                or not 1 <= len(row["disposition"].strip()) <= 4096):
            return False
        if depth == 0 and row["destination_sha256"] != actual_digest:
            return False
        depth += 1
        if depth > 128:
            return False
        if "previous_destination" not in row:
            return True
        row = row["previous_destination"]
    return False


def verify_snapshot(root, *, expected_manifest_digest, archive_root):
    """Internal verifier with explicit trust anchor (test fixtures may pin their own)."""
    errors = []
    verified_archive = 0
    verified_integrated = 0
    verified_evolved = []
    missing = []
    mismatched = []
    try:
        root = Path(root).resolve()
        base = root / "migrations" / "consolidated" / "pi-agent"
        manifest = _validated_manifest(_read_regular(base / "SOURCE_MANIFEST.json", MAX_JSON),
                                       expected_manifest_digest)
        raw = _read_regular(base / manifest["archive_file"], MAX_ARCHIVE)
        verified_archive = _verify_archive(raw, manifest, archive_root)
        evolution = _json(_read_regular(base / "DESTINATION_EVOLUTION.json", MAX_JSON))
        if (not isinstance(evolution, dict) or evolution.get("schema") != "aetherius.pi-agent-destination-evolution/v1"
                or not isinstance(evolution.get("entries"), dict)):
            raise ValueError("destination evolution ledger invalid")
        declared = evolution["entries"]
        integrated = {rel: meta for rel, meta in manifest["files"].items()
                      if rel.startswith(PREFIXES) or rel in FIXED}
        for rel, meta in integrated.items():
            path = root.joinpath(*_path(rel))
            try:
                data = _read_regular(path, MAX_FILE)
            except FileNotFoundError:
                missing.append(rel)
                continue
            except (OSError, ValueError):
                mismatched.append(rel)
                continue
            actual = sha(data)
            if actual == meta["sha256"]:
                if len(data) != meta["bytes"]:
                    mismatched.append(rel)
                    continue
                verified_integrated += 1
                if rel in declared:
                    errors.append("stale evolution entry " + rel)
            elif _validate_evolution(declared.get(rel), meta["sha256"], actual):
                verified_evolved.append(rel)
            else:
                mismatched.append(rel)
        for rel in set(declared) - set(integrated):
            errors.append("unknown evolution entry " + rel)
    except (OSError, ValueError, TypeError, KeyError, tarfile.TarError, EOFError, RuntimeError) as exc:
        # Report a bounded reason without traceback or untrusted raw content.
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        errors.append("migration verification failed: " + reason[:256])
    errors += ["missing integrated file " + rel for rel in missing[:20]]
    errors += ["integrated hash or lineage mismatch " + rel for rel in mismatched[:20]]
    return {"ok": not errors, "verified_archive_files": verified_archive,
            "verified_integrated_files": verified_integrated, "verified_evolved_files": len(verified_evolved),
            "evolved_paths": verified_evolved, "missing_integrated": len(missing),
            "mismatch_integrated": len(mismatched), "errors": errors[:20],
            "source_manifest_sha256": expected_manifest_digest,
            "scope": "pinned-local-source-inventory-and-structural-evolution-not-independent-acceptance"}


def main(root):
    result = verify_snapshot(root, expected_manifest_digest=SOURCE_MANIFEST_SHA256, archive_root=ARCHIVE_ROOT)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
