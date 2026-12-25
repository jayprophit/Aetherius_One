"""Data-manifest + benchmark-gate primitives (Genesis G1, pure stdlib).

Every training/eval source records: id, url, licence, sha256, consent basis.
No source enters training without a valid manifest. Every benchmark runner must
pass a wrong-answer self-test before its score is publishable.
"""
import re
_SHA = re.compile(r"^[0-9a-f]{64}$")
REQUIRED = ("id", "url", "licence", "sha256", "consent")

def validate_manifest(record):
    if not isinstance(record, dict):
        raise ValueError("manifest record must be a dict")
    missing = [k for k in REQUIRED if not record.get(k)]
    if missing:
        raise ValueError("missing manifest fields: " + ", ".join(missing))
    if not _SHA.match(str(record["sha256"]).lower()):
        raise ValueError("sha256 must be 64 lowercase hex chars")
    if not re.match(r"^https?://", str(record["url"])):
        raise ValueError("url must be http(s)")
    if record["licence"].lower() in ("unknown", "none", "tbd"):
        raise ValueError("licence must be known")
    return True

def validate_all(records):
    ids = set()
    for r in records:
        validate_manifest(r)
        if r["id"] in ids:
            raise ValueError("duplicate manifest id: " + str(r["id"]))
        ids.add(r["id"])
    return len(ids)

def score_gate(expected_wrong_score, threshold, self_test_score):
    """Fail-closed scoring gate.
    A benchmark runner is only trusted if it scores a known-wrong answer at or
    below `self_test_score`. Returns (publishable, reason)."""
    if not (0.0 <= self_test_score < 1.0):
        raise ValueError("self_test_score must be in [0, 1)")
    if not isinstance(expected_wrong_score, (int, float)):
        raise ValueError("score must be numeric")
    if expected_wrong_score > self_test_score:
        return (False, "runner scored a known-wrong answer too highly; benchmark untrusted")
    if expected_wrong_score < threshold:
        return (True, "below threshold (honest low score)")
    return (True, "above threshold")
