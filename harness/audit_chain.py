"""Hash-chained audit integrity layer over the existing state/audit.jsonl file.

This is local tamper-evidence only: canonical JSON, monotonic sequence, previous-event digest,
event integrity verification and a local head anchor. It is NOT signed, externally anchored or
WORM-immutable storage; production audit provenance still needs authenticated signing/retention.
"""
import hashlib
import json
import time

from .store import JsonStore

SCHEMA = "audit-chain/v1"
HEAD_SCHEMA = "audit-chain-head/v1"
GENESIS = "GENESIS"


class AuditChainError(Exception):
    pass


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


class AuditChain:
    HEAD_DOC = "audit_chain_head"

    def __init__(self, root):
        self.store = JsonStore(root)

    def append(self, event, **fields):
        if not isinstance(event, str) or not event or len(event) > 128:
            raise AuditChainError("event name required")
        lock = self.store.lock("audit", timeout=10.0)
        try:
            rows = [r for r in self.store.read_jsonl("audit") if r.get("schema") == SCHEMA]
            prev = rows[-1].get("digest", GENESIS) if rows else GENESIS
            seq = int(rows[-1].get("seq", 0)) + 1 if rows else 1
            rec = {"schema": SCHEMA, "seq": seq, "event": event, "at": _now(), "prev_digest": prev}
            rec.update(fields)
            body = {k: v for k, v in rec.items() if k != "digest"}
            rec["digest"] = _digest(body)
            rec["event_id"] = "ev-" + rec["digest"].split(":", 1)[1][:24]
            self.store.append_jsonl("audit", rec)
            head = {"schema": HEAD_SCHEMA, "seq": seq, "digest": rec["digest"],
                    "event_id": rec["event_id"], "updated_at": rec["at"]}
            self.store.write(self.HEAD_DOC, head)
            return rec
        finally:
            self.store.unlock(lock)

    def verify(self):
        rows = [r for r in self.store.read_jsonl("audit") if r.get("schema") == SCHEMA]
        reasons = []
        prev = GENESIS
        seen_ids = set()
        last_seq = 0
        for i, rec in enumerate(rows, 1):
            if rec.get("seq") != i:
                reasons.append("sequence mismatch at index %d" % i)
            if rec.get("prev_digest") != prev:
                reasons.append("previous digest mismatch at seq %s" % rec.get("seq"))
            body = {k: v for k, v in rec.items() if k not in ("digest", "event_id")}
            if _digest(body) != rec.get("digest"):
                reasons.append("event digest mismatch at seq %s" % rec.get("seq"))
            eid = rec.get("event_id")
            if not isinstance(eid, str) or eid in seen_ids:
                reasons.append("duplicate or missing event id at seq %s" % rec.get("seq"))
            else:
                seen_ids.add(eid)
            prev = rec.get("digest", prev)
            if isinstance(rec.get("seq"), int):
                last_seq = rec["seq"]
        head = self.store.read(self.HEAD_DOC, None)
        if rows:
            if not isinstance(head, dict) or head.get("schema") != HEAD_SCHEMA:
                reasons.append("missing or malformed audit chain head anchor")
            else:
                if head.get("seq") != last_seq or head.get("digest") != rows[-1].get("digest"):
                    reasons.append("audit chain head does not match last event (possible truncation)")
        return {"ok": not reasons, "reasons": reasons, "events": len(rows), "head_digest": prev if rows else None,
                "integrity_level": "local-hash-chain-only-not-signed-not-externally-anchored"}
