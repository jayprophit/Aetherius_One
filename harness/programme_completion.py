"""Authoritative mandatory 620/620 programme completion gate.

Completion is derived only from exact canonical requirement membership, valid evidence-bound
crosswalk records and registry-authorised, hash-bound, revision-bound accepted review records.
The reviewer registry and acceptance state are trusted inputs; this is not cryptographic
authentication of reviewers. Caller booleans and unrelated evidence cannot override the gate.
"""
import collections
import hashlib
import json
import os
import re
from .evidence_paths import implementation_reference_valid, test_reference_valid

TARGET = 620
HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
SHA256 = re.compile(r"^sha256:[0-9a-fA-F]{64}$")


def canonical_ids(repo_root):
    inf = open(os.path.join(os.path.abspath(repo_root), "registry", "INFRASTRUCTURE.yaml"),
               encoding="utf-8").read()
    return re.findall(r"^\s*- id: (INF-\d{3})\s*$", inf, re.M)


def _mapped_valid(repo_root, row):
    ids = row.get("implementation_evidence")
    if not isinstance(ids, list) or not ids or not all(isinstance(x, str) and x for x in ids):
        return False
    for item in ids:
        if not implementation_reference_valid(repo_root, item):
            return False
    tests = row.get("test_evidence")
    if tests is None:
        return True
    if not isinstance(tests, list):
        return False
    for te in tests:
        if not isinstance(te, dict) or not test_reference_valid(repo_root, te.get("path"), te.get("test")):
            return False
    return True


def _trusted_reviewers(state_root):
    p = os.path.join(state_root, "trusted_reviewers.json")
    try:
        data = json.load(open(p, encoding="utf-8"))
    except Exception:
        return set()
    if isinstance(data, dict):
        vals = [k for k, v in data.items() if v is True or (isinstance(v, dict) and v.get("trusted") is True)]
        return set(vals)
    if isinstance(data, list):
        return set(x for x in data if isinstance(x, str) and x)
    return set()


def _revoked(state_root):
    p = os.path.join(state_root, "acceptance_revocations.json")

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate revocation document key")
            result[key] = value
        return result

    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f, object_pairs_hook=unique_keys)
    except FileNotFoundError:
        if not os.path.lexists(p):
            return set()  # No revocation file has been created yet.
        raise ValueError("revocation document is unavailable") from None
    vals = data.get("revoked") if isinstance(data, dict) else data
    if not isinstance(vals, list) or not all(isinstance(v, str) and v.strip() for v in vals):
        raise ValueError("invalid revocation document")
    return {_revocation_key(v) for v in vals}


def _revocation_key(value):
    # Digest hex is case-insensitive; permanent requirement and revocation IDs are not.
    return value.lower() if isinstance(value, str) and SHA256.fullmatch(value) else value


def _independent_valid(state_root, rid, rec, canonical, trusted, revoked):
    if rid not in canonical:
        return False
    if rec.get("status") != "COMPLETE":
        return False
    iv = rec.get("independent_verification")
    if not isinstance(iv, dict) or iv.get("accepted") is not True or iv.get("decision") != "ACCEPT":
        return False
    reviewer = iv.get("reviewer")
    if not isinstance(reviewer, str) or reviewer not in trusted:
        return False
    digest = iv.get("evidence_digest")
    if not isinstance(digest, str) or not SHA256.fullmatch(digest):
        return False
    provenance = rec.get("commit_provenance")
    revision = iv.get("implementation_revision")
    if (not isinstance(revision, str) or not HEX40.fullmatch(revision)
            or not isinstance(provenance, str) or not HEX40.fullmatch(provenance)
            or revision.lower() != provenance.lower()):
        return False
    rel = iv.get("evidence_path")
    if not isinstance(rel, str) or not rel:
        return False
    if rid in revoked or _revocation_key(digest) in revoked or iv.get("revoked") is True:
        return False
    fp = os.path.realpath(os.path.join(state_root, rel))
    base = os.path.realpath(state_root)
    if not fp.startswith(base + os.sep) or not os.path.isfile(fp):
        return False
    with open(fp, "rb") as _h:
        raw = _h.read()
    got = "sha256:" + hashlib.sha256(raw).hexdigest()
    if got.lower() != digest.lower():
        return False
    try:
        ev = json.loads(raw.decode("utf-8"))
    except Exception:
        return False
    expected = {"requirement_id": rid, "decision": "ACCEPT", "reviewer": reviewer,
                "implementation_revision": revision}
    for k, v in expected.items():
        if ev.get(k) != v:
            return False
    if ev.get("independent") is not True and ev.get("authority") != "independent":
        return False
    revocation_id = ev.get("revocation_id")
    if revocation_id is not None and not isinstance(revocation_id, str):
        return False
    if ev.get("revoked") is True or _revocation_key(revocation_id) in revoked:
        return False
    return True


def evaluate_programme_completion(repo_root, state_root=None, trusted_test_reviewers=None):
    root = os.path.abspath(repo_root)
    reasons = []
    try:
        canonical = canonical_ids(root)
        if len(canonical) != TARGET or len(set(canonical)) != TARGET:
            reasons.append("canonical registry must contain exactly 620 unique IDs")
        canon = set(canonical)
        cross = json.load(open(os.path.join(root, "registry", "REQUIREMENT_CROSSWALK.json"), encoding="utf-8"))
        rows = cross.get("requirements") or []
        row_ids = [r.get("requirement_id") for r in rows if isinstance(r, dict)]
        dup = [k for k, v in collections.Counter(row_ids).items() if v > 1]
        if dup:
            reasons.append("duplicate crosswalk requirement IDs: %s" % sorted(dup)[:5])
        if set(row_ids) != canon:
            reasons.append("crosswalk IDs do not exactly equal canonical 620 IDs")
        mapped = set()
        for r in rows:
            rid = r.get("requirement_id") if isinstance(r, dict) else None
            if rid in canon and _mapped_valid(root, r):
                mapped.add(rid)
        independent = set()
        if state_root:
            sr = os.path.abspath(state_root)
            trusted = _trusted_reviewers(sr)
            if trusted_test_reviewers:
                reasons.append("caller-supplied reviewer authority cannot override trusted reviewer registry")
            try:
                revoked = _revoked(sr)
            except (OSError, ValueError):
                # Preserve the factual mapping count, but accept no reviews when the
                # revocation authority cannot be read or has an ambiguous format.
                reasons.append("revocation document unreadable or invalid; independent completion blocked")
            else:
                p = os.path.join(sr, "state", "requirements_programme.json")
                if os.path.isfile(p):
                    state = json.load(open(p, encoding="utf-8"))
                    for rid, rec in (state.get("requirements") or {}).items():
                        if rid in mapped and isinstance(rec, dict) and _independent_valid(sr, rid, rec, canon, trusted, revoked):
                            independent.add(rid)
        total = len(canon)
        if len(mapped) != TARGET:
            reasons.append("evidence mapped %d/%d" % (len(mapped), TARGET))
        if len(independent) != TARGET:
            reasons.append("independently completed %d/%d" % (len(independent), TARGET))
        return {"ok": not reasons, "reasons": reasons,
                "registered": total, "evidence_mapped": len(mapped),
                "independently_completed": len(independent),
                "remaining_evidence_mappings": max(0, TARGET - len(mapped)),
                "remaining_independent_completions": max(0, TARGET - len(independent)),
                "unmapped": sorted(canon - mapped)[:10],
                "independent_incomplete": sorted(canon - independent)[:10],
                "target": TARGET,
                "rule": "exact canonical 620 IDs; evidence mappings; registry-authorised hash- and revision-bound independent acceptance; no caller override"}
    except Exception as exc:
        return {"ok": False, "reasons": ["completion evaluation failed closed: %s" % str(exc)],
                "registered": 0, "evidence_mapped": 0, "independently_completed": 0,
                "remaining_evidence_mappings": TARGET, "remaining_independent_completions": TARGET,
                "target": TARGET}
