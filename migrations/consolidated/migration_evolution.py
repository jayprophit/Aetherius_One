"""Reusable migration destination-evolution framework.

Three independently verifiable layers are kept apart:

1. The immutable source archive and its digest-pinned source manifest.
2. The verified migration baseline recorded in that manifest.
3. The evolving destination, which may only differ from the baseline through
   explicit, authorized, qualified evolution records.

The validator below never edits historical evidence. It checks that every
active destination file either still matches its baseline digest or is covered
by a complete, ordered lineage of authorized records rooted in that baseline.
Nothing here claims independent acceptance or remote snapshot authenticity.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

SCHEMA = "aetherius.migration-destination-evolution/v2"
LEGACY_PI_AGENT_SCHEMA = "aetherius.pi-agent-destination-evolution/v1"
MAX_LEDGER_BYTES = 8 * 1024 * 1024

SHA_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
EVOLUTION_ID_RE = re.compile(r"EVO-[A-Z0-9]+(?:-[A-Z0-9]+)*-[0-9]{6}")
REQUIREMENT_ID_RE = re.compile(r"[A-Z]{2,6}-[0-9]{3,6}")
OPERATIONS = frozenset({"add", "modify", "remove", "rename", "move"})
CATEGORIES = frozenset({
    "dependency_update", "security_patch", "refactor", "integration",
    "generated_artifact", "configuration", "documentation",
})
REVIEW_STATUSES = frozenset({"pending_independent_review", "owner_reviewed", "independent_accepted"})
AUTHORIZATION_PREFIXES = (
    "owner:", "owner-delegated:", "owner-authority:", "standing-owner-authority:",
)
HEADER_KEYS = frozenset({"schema", "migration_id", "baseline_manifest_sha256", "records"})
RECORD_KEYS = frozenset({
    "sequence", "evolution_id", "operation", "category", "source_paths",
    "destination_path", "previous_sha256", "resulting_sha256", "parent_evolution",
    "candidate_commit", "justification", "requirement_ids", "authorization",
    "qualification_evidence", "review_status",
})
LEGACY_ROW_KEYS = {"destination_sha256", "destination_snapshot", "disposition", "previous_destination"}


class EvolutionError(ValueError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvolutionError("duplicate JSON key")
        result[key] = value
    return result


def parse_ledger_bytes(data: bytes):
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_LEDGER_BYTES:
        raise EvolutionError("invalid evolution ledger size")
    try:
        return json.loads(bytes(data), object_pairs_hook=_json_pairs)
    except EvolutionError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvolutionError("malformed evolution ledger JSON") from exc


def load_ledger(path) -> dict:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise EvolutionError("evolution ledger missing, symlinked or invalid")
    try:
        return parse_ledger_bytes(path.read_bytes())
    except OSError as exc:
        raise EvolutionError("evolution ledger unreadable") from exc


def _valid_path(value) -> bool:
    if not isinstance(value, str) or not value or len(value) > 1024:
        return False
    if value.startswith("/") or "\\" in value or ":" in value or "\0" in value:
        return False
    return all(part not in ("", ".", "..") for part in value.split("/"))


def _nonempty_text(value, limit: int) -> bool:
    return isinstance(value, str) and 1 <= len(value.strip()) <= limit


def validate_legacy_pi_agent_entry(entry, source_digest: str, actual_digest: str) -> bool:
    """Validate the existing Pi-Agent nested previous_destination chain.

    This is the original v1 mechanism factored out without changing its rules:
    an evolved destination still has to descend from the pinned source digest
    and every nested history row is structurally checked.
    """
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
                or not SHA_RE.fullmatch(row["destination_sha256"])
                or not isinstance(row.get("destination_snapshot"), str)
                or not COMMIT_RE.fullmatch(row["destination_snapshot"])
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


def _validate_record_shape(rec: dict, index: int) -> None:
    where = "record %d" % (index + 1)
    if not isinstance(rec, dict) or set(rec) != RECORD_KEYS:
        raise EvolutionError(where + ": invalid or unapproved fields")
    seq = rec["sequence"]
    if isinstance(seq, bool) or not isinstance(seq, int) or seq != index + 1:
        raise EvolutionError(where + ": reordered, duplicated or missing sequence")
    if not isinstance(rec["evolution_id"], str) or not EVOLUTION_ID_RE.fullmatch(rec["evolution_id"]):
        raise EvolutionError(where + ": invalid permanent evolution id")
    if rec["operation"] not in OPERATIONS:
        raise EvolutionError(where + ": unknown operation")
    if rec["category"] not in CATEGORIES:
        raise EvolutionError(where + ": unknown category")
    src = rec["source_paths"]
    if not isinstance(src, list) or any(not _valid_path(p) for p in src) or len(set(src)) != len(src):
        raise EvolutionError(where + ": invalid source_paths")
    if not _valid_path(rec["destination_path"]):
        raise EvolutionError(where + ": invalid destination_path")
    for key in ("previous_sha256", "resulting_sha256"):
        value = rec[key]
        if value is not None and (not isinstance(value, str) or not SHA_RE.fullmatch(value)):
            raise EvolutionError(where + ": invalid " + key)
    parent = rec["parent_evolution"]
    if parent is not None and (not isinstance(parent, str) or not EVOLUTION_ID_RE.fullmatch(parent)):
        raise EvolutionError(where + ": invalid parent_evolution")
    if not isinstance(rec["candidate_commit"], str) or not COMMIT_RE.fullmatch(rec["candidate_commit"]):
        raise EvolutionError(where + ": invalid candidate_commit")
    if not _nonempty_text(rec["justification"], 2048):
        raise EvolutionError(where + ": justification required")
    reqs = rec["requirement_ids"]
    if (not isinstance(reqs, list) or not reqs
            or any(not isinstance(r, str) or not REQUIREMENT_ID_RE.fullmatch(r) for r in reqs)
            or len(set(reqs)) != len(reqs)):
        raise EvolutionError(where + ": requirement_ids required")
    auth = rec["authorization"]
    if (not _nonempty_text(auth, 1024)
            or not any(auth.startswith(prefix) and auth[len(prefix):].strip()
                       for prefix in AUTHORIZATION_PREFIXES)):
        raise EvolutionError(where + ": owner authorization required")
    qual = rec["qualification_evidence"]
    if (not isinstance(qual, list) or not qual
            or any(not _nonempty_text(q, 1024) for q in qual)):
        raise EvolutionError(where + ": qualification evidence required")
    if rec["review_status"] not in REVIEW_STATUSES:
        raise EvolutionError(where + ": invalid review status")

    op, src, dest = rec["operation"], rec["source_paths"], rec["destination_path"]
    if op == "add":
        if src or rec["previous_sha256"] is not None or rec["resulting_sha256"] is None:
            raise EvolutionError(where + ": invalid add digest fields")
    elif op == "modify":
        if len(src) != 1 or src[0] != dest:
            raise EvolutionError(where + ": modify must keep the same single path")
        if rec["previous_sha256"] is None or rec["resulting_sha256"] is None:
            raise EvolutionError(where + ": modify requires previous and resulting digests")
    elif op == "remove":
        if len(src) != 1 or src[0] != dest:
            raise EvolutionError(where + ": remove must name its single active path")
        if rec["previous_sha256"] is None or rec["resulting_sha256"] is not None:
            raise EvolutionError(where + ": remove requires previous digest and no resulting digest")
    else:  # rename / move
        if len(src) != 1 or src[0] == dest:
            raise EvolutionError(where + ": rename/move requires one distinct source path")
        if rec["previous_sha256"] is None or rec["resulting_sha256"] is None:
            raise EvolutionError(where + ": rename/move requires previous and resulting digests")


def verify_evolution_ledger(ledger, *, baseline_files: dict[str, str], baseline_manifest_sha256: str,
                            migration_id: str, file_reader) -> dict:
    """Verify a v2 destination evolution ledger against baseline and files.

    ``file_reader(rel)`` returns bytes for an existing destination file or
    ``None`` when the file is absent. ``observed_paths`` is optional; when the
    caller passes it (list/set of destination paths in scope), unregistered
    extra files are refused.
    """
    if not isinstance(ledger, dict) or set(ledger) != HEADER_KEYS:
        raise EvolutionError("invalid evolution ledger header")
    if ledger["schema"] != SCHEMA:
        raise EvolutionError("invalid evolution ledger schema")
    if ledger["migration_id"] != migration_id:
        raise EvolutionError("evolution ledger migration id mismatch")
    if ledger["baseline_manifest_sha256"] != baseline_manifest_sha256:
        raise EvolutionError("evolution ledger baseline manifest digest mismatch")
    if not isinstance(baseline_manifest_sha256, str) or not SHA_RE.fullmatch(baseline_manifest_sha256):
        raise EvolutionError("invalid trusted baseline manifest digest")
    records = ledger["records"]
    if not isinstance(records, list) or len(records) > 10000:
        raise EvolutionError("invalid evolution records")
    if not isinstance(baseline_files, dict) or not baseline_files:
        raise EvolutionError("invalid baseline file inventory")

    state: dict[str, dict] = {}
    last_by_path: dict[str, str | None] = {}
    for rel, digest in baseline_files.items():
        if not _valid_path(rel) or not isinstance(digest, str) or not SHA_RE.fullmatch(digest):
            raise EvolutionError("invalid baseline file inventory")
        state[rel] = {"sha": digest, "last_evo": None, "origin": "baseline"}
        last_by_path[rel] = None

    errors: list[str] = []
    missing: list[str] = []
    mismatched: list[str] = []

    def read(rel):
        value = file_reader(rel)
        if value is None:
            return None
        if not isinstance(value, (bytes, bytearray)):
            raise EvolutionError("file reader returned non-bytes")
        return bytes(value)

    seen_ids: set[str] = set()
    removed_count = 0
    renamed_count = 0
    for index, rec in enumerate(records):
        _validate_record_shape(rec, index)
        evo = rec["evolution_id"]
        if evo in seen_ids:
            raise EvolutionError("duplicate evolution id")
        seen_ids.add(evo)
        op, src, dest = rec["operation"], rec["source_paths"], rec["destination_path"]
        parent, prev, resulting = rec["parent_evolution"], rec["previous_sha256"], rec["resulting_sha256"]

        if op == "add":
            expected_parent = last_by_path.get(dest)
            if parent != expected_parent:
                raise EvolutionError("record %d: broken parent evolution for add" % (index + 1))
            if dest in state:
                raise EvolutionError("record %d: add destination already active" % (index + 1))
            state[dest] = {"sha": resulting, "last_evo": evo, "origin": "added"}
            last_by_path[dest] = evo
            continue

        old = src[0]
        if old not in state:
            raise EvolutionError("record %d: source path not active: %s" % (index + 1, old))
        current = state[old]
        if prev != current["sha"]:
            raise EvolutionError("record %d: previous digest mismatch for %s" % (index + 1, old))
        if parent != current["last_evo"]:
            raise EvolutionError("record %d: broken parent evolution for %s" % (index + 1, old))

        if op == "modify":
            state[dest] = {"sha": resulting, "last_evo": evo, "origin": current["origin"]}
            last_by_path[dest] = evo
        elif op == "remove":
            del state[old]
            last_by_path[old] = evo
            removed_count += 1
        else:  # rename / move
            if dest in state:
                raise EvolutionError("record %d: rename destination already active" % (index + 1))
            del state[old]
            state[dest] = {"sha": resulting, "last_evo": evo, "origin": current["origin"]}
            last_by_path[old] = evo
            last_by_path[dest] = evo
            renamed_count += 1

    active_paths = set(state)
    for rel in sorted(set(last_by_path) - active_paths):
        if read(rel) is not None:
            errors.append("removed or retired path still present: " + rel)
            mismatched.append(rel)

    unchanged = 0
    evolved = 0
    added = 0
    for rel, row in sorted(state.items()):
        data = read(rel)
        if data is None:
            errors.append("missing active destination: " + rel)
            missing.append(rel)
        elif sha256_bytes(data) != row["sha"]:
            errors.append("destination digest mismatch: " + rel)
            mismatched.append(rel)
        elif row["origin"] == "added":
            added += 1
        elif row["last_evo"] is None:
            unchanged += 1
        else:
            evolved += 1

    return {
        "ok": not errors,
        "errors": errors[:20],
        "missing": missing,
        "mismatched": mismatched,
        "verified_unchanged_files": unchanged,
        "verified_evolved_files": evolved,
        "verified_added_files": added,
        "verified_removed_files": removed_count,
        "verified_renamed_files": renamed_count,
        "verified_integrated_files": unchanged + evolved,
        "records_verified": len(records),
    }


def verify_evolution_ledger_with_observed(ledger, *, baseline_files, baseline_manifest_sha256,
                                          migration_id, file_reader, observed_paths):
    """Same as verify_evolution_ledger, plus reject unregistered extra files in scope.

    ``observed_paths`` must contain every destination path in the verified
    scope. Paths that are neither baseline files nor registered active
    destinations are refused as unauthorized additions.
    """
    result = verify_evolution_ledger(
        ledger, baseline_files=baseline_files, baseline_manifest_sha256=baseline_manifest_sha256,
        migration_id=migration_id, file_reader=file_reader,
    )
    active = set()
    # Reconstruct active paths from state is internal; instead determine which
    # observed paths the ledger/baseline explains by replaying minimal rules:
    # every observed path must be read and accepted through the result; we
    # derive allowed paths from baseline plus destinations named by records.
    allowed = set(baseline_files)
    for rec in ledger["records"]:
        allowed.add(rec["destination_path"])
    extras = sorted(set(observed_paths) - allowed)
    if extras:
        result["errors"] = (result["errors"] + ["unregistered destination file: " + p for p in extras])[:20]
        result["ok"] = False
    return result
