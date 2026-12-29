"""Evolve the live 620-requirement crosswalk without rewriting its recovery proof.

An explicit overlay adds *partial* evidence to previously unmapped original
IDs only. The immutable recovered snapshot remains exactly Stage 39's pinned
bytes. The current registry must equal a deterministic reconstruction; no
acceptance, owner signoff, or requirement renumbering is inferred here.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

if __package__:
    from .evidence_paths import implementation_reference_valid, test_reference_valid
else:
    from evidence_paths import implementation_reference_valid, test_reference_valid

BASELINE_PATH = "programme/recovered/REQUIREMENT_CROSSWALK.recovered-fd11f78.json"
LIVE_PATH = "registry/REQUIREMENT_CROSSWALK.json"
OVERLAY_PATH = "registry/REQUIREMENT_EVIDENCE_OVERLAY.v1.json"
BASELINE_SHA = "471e208983de7f4e6df5276a027ef24159b32e2ec6e0140b956304a7b5139393"
SCHEMA = "aetherius.requirement-evidence-overlay/v1"
SHA_RE = re.compile(r"[0-9a-f]{64}")
REV_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
ENTRY_KEYS = {"requirement_id", "baseline_row_sha256", "reviewed_source_revision", "source_files_sha256",
              "implementation_evidence", "test_evidence", "known_limitations", "outstanding_blockers",
              "next_action", "attribution", "capability_refs"}


class EvolutionError(ValueError):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def row_sha(row):
    return _sha(json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                           allow_nan=False).encode("utf-8"))


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise EvolutionError("duplicate JSON key")
        result[k] = v
    return result


def _read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_pairs)


def load_baseline(root):
    root = Path(root)
    path = root / BASELINE_PATH
    if _sha(path.read_bytes()) != BASELINE_SHA:
        raise EvolutionError("immutable recovered crosswalk digest changed")
    doc = _read(path)
    ids = [r["requirement_id"] for r in doc["requirements"]]
    if ids != ["INF-%03d" % i for i in range(1, 621)]:
        raise EvolutionError("original requirement IDs changed")
    return doc


def _nonempty_strings(values):
    return isinstance(values, list) and bool(values) and all(isinstance(v, str) and v.strip() for v in values)


def _source_file(root, rel):
    if (not isinstance(rel, str) or not rel or any(p in ("", ".", "..") for p in rel.split("/"))
            or "\\" in rel or ":" in rel or "\0" in rel):
        raise EvolutionError("noncanonical evidence path")
    path = root / rel
    if path.resolve() != path or not path.is_file():
        raise EvolutionError("missing, symlinked or invalid evidence path")
    return path


def reconstruct(root, overlay=None):
    root = Path(root).resolve()
    baseline = load_baseline(root)
    overlay = _read(root / OVERLAY_PATH) if overlay is None else overlay
    if (not isinstance(overlay, dict) or set(overlay) != {"schema", "baseline_sha256", "entries"}
            or overlay.get("schema") != SCHEMA or overlay.get("baseline_sha256") != BASELINE_SHA
            or not isinstance(overlay.get("entries"), list)):
        raise EvolutionError("invalid evidence overlay header")
    rows = baseline["requirements"]
    by_id = {r["requirement_id"]: r for r in rows}
    seen = set()
    cap_ids = set(re.findall(r"capability_id:\\s*(CAP-[A-Z]+-\\d+)",
                             (root / "registry/CAPABILITIES.yaml").read_text(encoding="utf-8")))
    for entry in overlay["entries"]:
        if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
            raise EvolutionError("invalid or unapproved evidence entry fields")
        rid = entry["requirement_id"]
        if not isinstance(rid, str) or rid not in by_id or rid in seen:
            raise EvolutionError("unknown or duplicate evidence requirement")
        seen.add(rid)
        row = by_id[rid]
        if row.get("implementation_evidence") or row.get("independent_verification") or row["integration_status"] != "unmapped":
            raise EvolutionError("overlay must not overwrite existing evidence or acceptance")
        if entry["baseline_row_sha256"] != row_sha(row):
            raise EvolutionError("overlay baseline row digest mismatch")
        if not isinstance(entry["reviewed_source_revision"], str) or not REV_RE.fullmatch(entry["reviewed_source_revision"]):
            raise EvolutionError("exact reviewed source revision required")
        if not all(_nonempty_strings(entry[k]) for k in ("implementation_evidence", "known_limitations", "outstanding_blockers")):
            raise EvolutionError("explicit implementation, limits and blockers required")
        if not all(isinstance(entry[k], str) and entry[k].strip() for k in ("next_action", "attribution")):
            raise EvolutionError("next action and attribution required")
        caps = entry["capability_refs"]
        if not isinstance(caps, list) or not all(isinstance(c, str) and c in cap_ids for c in caps):
            raise EvolutionError("unknown capability reference")
        tests = entry["test_evidence"]
        if not isinstance(tests, list) or not tests:
            raise EvolutionError("at least one executable test citation required")
        refs = set()
        for ref in entry["implementation_evidence"]:
            if not implementation_reference_valid(str(root), ref):
                raise EvolutionError("invalid implementation reference: " + ref)
            refs.add(ref.partition(":")[0])
        for test in tests:
            if (not isinstance(test, dict) or set(test) != {"path", "test"}
                    or not isinstance(test["test"], str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*[.]test_[A-Za-z0-9_]+", test["test"])
                    or not test_reference_valid(str(root), test["path"], test["test"])):
                raise EvolutionError("invalid exact test reference")
            refs.add(test["path"])
        digests = entry["source_files_sha256"]
        if not isinstance(digests, dict) or set(digests) != refs:
            raise EvolutionError("source digests must exactly cover cited files")
        for rel, claimed in digests.items():
            if not isinstance(claimed, str) or not SHA_RE.fullmatch(claimed) or _sha(_source_file(root, rel).read_bytes()) != claimed:
                raise EvolutionError("evidence source digest changed: " + rel)
        updated = dict(row)
        updated.update({k: entry[k] for k in ("reviewed_source_revision", "implementation_evidence",
                     "test_evidence", "known_limitations", "outstanding_blockers", "next_action", "attribution",
                     "capability_refs")})
        updated.update(evidence_status="partial", integration_status="self-tested",
                       independent_verification=False, blocker="; ".join(entry["outstanding_blockers"]))
        by_id[rid] = updated
    baseline["requirements"] = [by_id[r["requirement_id"]] for r in rows]
    mapped = sum(bool(r.get("implementation_evidence")) for r in baseline["requirements"])
    baseline["counts"]["evidence_mapped"] = mapped
    baseline["counts"]["unmapped_or_unverified"] = len(rows) - mapped
    baseline["mapping_round"] = "Recovered baseline plus explicit evidence overlay (partial; unmapped preserved)"
    baseline["evidence_note"] = ("Partial evidence mapping only. Original recovered snapshot preserved; "
                                 "overlay does not confer independent acceptance or operational status.")
    return baseline


def encoded(doc):
    return (json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")


def verify(root):
    root = Path(root)
    baseline = load_baseline(root)
    live = root / LIVE_PATH
    if not (root / OVERLAY_PATH).exists():
        if _sha(live.read_bytes()) != BASELINE_SHA:
            raise EvolutionError("live crosswalk diverged without an evidence overlay")
        return baseline
    doc = reconstruct(root)
    if live.read_bytes() != encoded(doc):
        raise EvolutionError("live crosswalk differs from deterministic overlay reconstruction")
    return doc


def materialize(root):
    root = Path(root)
    doc = reconstruct(root)
    (root / LIVE_PATH).write_bytes(encoded(doc))
    counts = doc["counts"]
    summary = ("# Requirement crosswalk summary\n\n"
               f"- Total original requirement IDs: **{counts['requirements']}**\n"
               f"- Evidence mapped (partial): **{counts['evidence_mapped']}**\n"
               f"- Remaining unmapped/unverified: **{counts['unmapped_or_unverified']}**\n"
               "- Immutable baseline retained under programme/recovered; exact additions under "
               "registry/REQUIREMENT_EVIDENCE_OVERLAY.v1.json.\n\n"
               "A mapping does not establish independent acceptance, full implementation or operational capability.\n")
    (root / "docs/REQUIREMENT_CROSSWALK.md").write_text(summary, encoding="utf-8")
    return {"mapped": counts["evidence_mapped"], "total": counts["requirements"],
            "unmapped": counts["unmapped_or_unverified"]}
