#!/usr/bin/env python3
"""Verify the immutable Pi-Agent archive, exact inventory and destination parity.

The operator CLI pins the recovered source manifest from the preserved baseline,
not a caller-replaceable manifest or archive. Evolved destination bytes must
match their ledger records; nested history is validated structurally, but this
local verifier does not establish remote snapshot authenticity, independent
acceptance, source repository retirement or protection from a compromised
verifier/trusted baseline.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile

SOURCE_MANIFEST_SHA256 = "0a6ab43d1d5b56a65cde402deda4e4072e7555407f5ec0b05eabb8929c5a7bb2"
ARCHIVE_ROOT = "jayprophit-Pi-Agent-9e64c8e"
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MAX_JSON = 4 * 1024 * 1024
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_FILE = 64 * 1024 * 1024
PREFIXES = ("harness/", "registry/", "agents/", "extensions/", "skills/", "web/",
            "departments/", "research/", "second-brain/", ".github/workflows/")
FIXED = ("pyproject.toml", "gen_packages_v3.py", "AGENTS.md", "LICENSE", "SECURITY.md",
         "GOVERNANCE_AND_COMPLIANCE.md", "DECENTRALISED_DATA_POLICY.md", "ONBOARDING_AND_NETWORK_ID.md")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def _json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON constant")))


def _path(rel):
    if (not isinstance(rel, str) or not rel or len(rel) > 1024 or
            any(p in ("", ".", "..") or ":" in p or "\\" in p or any(ord(c) < 32 for c in p)
                for p in rel.split("/"))):
        raise ValueError("noncanonical manifest path")
    return rel.split("/")


def _read_regular(path, limit):
    # Cooperating local repo only; never follow a symlink/hardlink or open a
    # special file. Pin bytes before parsing; no temporary archive extraction.
    if path.resolve() != path:
        raise ValueError("symlinked verification path")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
        raise ValueError("nonregular or oversized verification file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                 getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(f.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
            raise ValueError("verification file identity changed")
        raw = f.read(limit + 1)
        after = os.fstat(f.fileno())
        if (len(raw) > limit or len(raw) != opened.st_size or
                (after.st_size, after.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns)):
            raise ValueError("verification file changed")
    return raw


def _validated_manifest(raw, expected_manifest_digest):
    if not isinstance(expected_manifest_digest, str) or not HEX.fullmatch(expected_manifest_digest):
        raise ValueError("invalid trusted source manifest digest")
    if sha(raw) != expected_manifest_digest:
        raise ValueError("immutable source manifest sha256 mismatch")
    m = _json(raw)
    if (not isinstance(m, dict) or m.get("schema") != "repository-consolidation-source-manifest/v1"
            or not isinstance(m.get("files"), dict) or type(m.get("file_count")) is not int
            or m["file_count"] != len(m["files"]) or not 1 <= m["file_count"] <= 10000
            or not isinstance(m.get("archive_sha256"), str) or not HEX.fullmatch(m["archive_sha256"])
            or type(m.get("archive_bytes")) is not int or not 0 < m["archive_bytes"] <= MAX_ARCHIVE
            or len(_path(m.get("archive_file"))) != 1):
        raise ValueError("source manifest schema invalid")
    for rel, meta in m["files"].items():
        _path(rel)
        if (not isinstance(meta, dict) or set(meta) != {"sha256", "bytes"} or
                not isinstance(meta["sha256"], str) or not HEX.fullmatch(meta["sha256"]) or
                type(meta["bytes"]) is not int or not 0 <= meta["bytes"] <= MAX_FILE):
            raise ValueError("source member metadata invalid")
    return m


def _verify_archive(raw, manifest, archive_root):
    """Validate exact tar member inventory and bytes without extracting."""
    if len(_path(archive_root)) != 1:
        raise ValueError("archive root invalid")
    if len(raw) != manifest["archive_bytes"] or sha(raw) != manifest["archive_sha256"]:
        raise ValueError("archive size or sha256 mismatch")
    expected = manifest["files"]
    allowed_dirs = {archive_root}
    for rel in expected:
        parts = rel.split("/")
        allowed_dirs.update(archive_root + "/" + "/".join(parts[:i]) for i in range(1, len(parts)))
    seen = set()
    files = set()
    prefix = archive_root + "/"
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|gz") as stream:
        for item in stream:
            name = item.name
            _path(name)
            if name in seen:
                raise ValueError("duplicate archive member")
            seen.add(name)
            if len(seen) > len(expected) + len(allowed_dirs):
                raise ValueError("archive member count exceeds manifest inventory")
            if item.isdir():
                if name not in allowed_dirs or item.size != 0:
                    raise ValueError("unlisted archive directory")
                continue
            if not item.isfile() or not name.startswith(prefix):
                raise ValueError("nonregular or wrong-root archive member")
            rel = name[len(prefix):]
            meta = expected.get(rel)
            if meta is None or item.size != meta["bytes"]:
                raise ValueError("unlisted or incorrectly sized archive file")
            body = stream.extractfile(item)
            if body is None:
                raise ValueError("unreadable archive member")
            with body:
                data = body.read(meta["bytes"] + 1)
            if len(data) != meta["bytes"] or sha(data) != meta["sha256"]:
                raise ValueError("archive member sha256 mismatch")
            files.add(rel)
    if files != set(expected):
        raise ValueError("archive file inventory differs from source manifest")
    return len(files)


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
