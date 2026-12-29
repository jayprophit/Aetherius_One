#!/usr/bin/env python3
"""Local execution evidence memory: remember|recall DB EVIDENCE_STORE TASK TRUSTED_DIGEST."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.evidence_memory import EvidenceMemoryStore, EvidenceMemoryError


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(argv) != 5 or argv[0] not in ("remember", "recall"):
            raise EvidenceMemoryError("use remember or recall with database, evidence store, task and prior trusted receipt")
        verb, db, evidence, task, digest = argv
        store = EvidenceMemoryStore(db)
        operation = store.remember_execution if verb == "remember" else store.recall_execution
        print(json.dumps({"ok": True, "memory": operation(evidence, task, digest)}, sort_keys=True))
        return 0
    except (ValueError, OSError):
        print(json.dumps({"ok": False, "error": "verified evidence memory unavailable or inconsistent"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
