"""Local hash-chained audit integrity over the existing state/audit.jsonl.

Canonical event identity, monotonic sequence, preceding digest and a local head
anchor are verified together under the chain-writer lock. Legacy unchained rows
remain outside the guarantee. A crash between event append and head write is
detected and requires explicit recovery; no automatic re-anchoring occurs.
This is NOT authenticated signing, external anchoring, or WORM storage.
"""
import hashlib
import json
from pathlib import Path
import re
import time

from .store import JsonStore, StoreError

SCHEMA = "audit-chain/v1"
HEAD_SCHEMA = "audit-chain-head/v1"
GENESIS = "GENESIS"
RESERVED_FIELDS = frozenset(("schema", "seq", "event", "at", "prev_digest", "digest", "event_id"))
DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")


class AuditChainError(Exception):
    pass


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


def _unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _reject_constant(value):
    raise ValueError("nonfinite JSON constant")


def _decode(text):
    return json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)


def _report(reasons, rows, prev):
    return {"ok": not reasons, "reasons": reasons, "events": len(rows),
            "head_digest": prev if rows else None,
            "integrity_level": "local-hash-chain-only-not-signed-not-externally-anchored"}


class AuditChain:
    HEAD_DOC = "audit_chain_head"

    def __init__(self, root):
        self.store = JsonStore(root)

    def _verify_locked(self):
        """Must hold the audit lock; return report and validated chain rows."""
        reasons, rows = [], []
        log = Path(self.store.state) / "audit.jsonl"
        head_path = Path(self.store.state) / (self.HEAD_DOC + ".json")
        if log.is_symlink() or head_path.is_symlink():
            return _report(["symlinked audit state refused"], rows, GENESIS), rows
        try:
            if log.exists():
                with log.open(encoding="utf-8") as f:
                    for i, line in enumerate(f, 1):
                        if not line.strip():
                            continue
                        rec = _decode(line)
                        if not isinstance(rec, dict):
                            reasons.append("non-object audit row %d" % i)
                        elif rec.get("schema") == SCHEMA:
                            rows.append(rec)
                        elif "prev_digest" in rec:
                            # A chain-shaped row cannot silently become legacy
                            # just by replacing its schema.
                            reasons.append("chain-shaped row with invalid schema at index %d" % i)
            head_exists = head_path.exists()
            head = _decode(head_path.read_text(encoding="utf-8")) if head_exists else None
        except (OSError, ValueError, UnicodeError):
            return _report(["unreadable or malformed audit state"], rows, GENESIS), rows

        prev = GENESIS
        seen_ids = set()
        for i, rec in enumerate(rows, 1):
            if type(rec.get("seq")) is not int or rec["seq"] != i:
                reasons.append("sequence mismatch at index %d" % i)
            if rec.get("prev_digest") != prev:
                reasons.append("previous digest mismatch at index %d" % i)
            if (not isinstance(rec.get("event"), str) or not rec["event"] or len(rec["event"]) > 128
                    or not isinstance(rec.get("at"), str) or not rec["at"]):
                reasons.append("invalid event metadata at index %d" % i)
            body = {k: v for k, v in rec.items() if k not in ("digest", "event_id")}
            try:
                expected = _digest(body)
            except (ValueError, TypeError, UnicodeError):
                expected = None
            digest = rec.get("digest")
            if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest) or digest != expected:
                reasons.append("event digest mismatch at index %d" % i)
            eid = rec.get("event_id")
            if (expected is None or not isinstance(eid, str) or eid in seen_ids
                    or eid != "ev-" + expected[7:31]):
                reasons.append("invalid or duplicate event id at index %d" % i)
            else:
                seen_ids.add(eid)
            prev = digest if isinstance(digest, str) else GENESIS

        if rows:
            last = rows[-1]
            if not isinstance(head, dict) or head.get("schema") != HEAD_SCHEMA:
                reasons.append("missing or malformed audit chain head anchor")
            elif (type(head.get("seq")) is not int or head["seq"] != len(rows)
                    or head.get("digest") != last.get("digest")
                    or head.get("event_id") != last.get("event_id")
                    or head.get("updated_at") != last.get("at")):
                reasons.append("audit chain head does not match last event (possible truncation)")
        elif head_exists:
            reasons.append("audit chain head exists without any chain events (possible full truncation)")
        return _report(reasons, rows, prev), rows

    def append(self, event, **fields):
        if not isinstance(event, str) or not event or len(event) > 128:
            raise AuditChainError("event name required")
        if RESERVED_FIELDS.intersection(fields):
            raise AuditChainError("reserved audit metadata cannot be supplied")
        try:
            # Snapshot and normalize the JSON fields before acquiring the
            # lock; callers cannot mutate nested objects after hashing.
            fields = _decode(_canonical(fields).decode("utf-8"))
        except (TypeError, ValueError, UnicodeError) as exc:
            raise AuditChainError("fields must be finite canonical JSON") from exc
        lock = self.store.lock("audit", timeout=10.0)
        try:
            report, rows = self._verify_locked()
            if not report["ok"]:
                raise AuditChainError("existing audit state failed verification; explicit recovery required")
            prev = rows[-1]["digest"] if rows else GENESIS
            seq = len(rows) + 1
            rec = {"schema": SCHEMA, "seq": seq, "event": event, "at": _now(), "prev_digest": prev, **fields}
            rec["digest"] = _digest(rec)
            rec["event_id"] = "ev-" + rec["digest"][7:31]
            self.store.append_jsonl("audit", rec)
            head = {"schema": HEAD_SCHEMA, "seq": seq, "digest": rec["digest"],
                    "event_id": rec["event_id"], "updated_at": rec["at"]}
            self.store.write(self.HEAD_DOC, head)
            return rec
        finally:
            self.store.unlock(lock)

    def verify(self):
        try:
            lock = self.store.lock("audit", timeout=10.0)
        except (StoreError, OSError):
            return _report(["audit snapshot lock unavailable"], [], GENESIS)
        try:
            report, _ = self._verify_locked()
            return report
        finally:
            self.store.unlock(lock)
