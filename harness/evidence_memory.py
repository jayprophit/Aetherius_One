"""Evidence-bound local execution memory, separate from arbitrary free-text memory.

The caller must supply a prior trusted output receipt. Every recall reconstructs
the exact bounded replay from its source artifacts and compares the entire
stored memory with that reconstruction. Local storage does not establish
independent acceptance or protect a compromised trusted receipt channel.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
import stat
from pathlib import Path

from .implementation_executor import replay_completed_execution, ExecutorError, REPLAY_SCHEMA
from .local_json_state import canonical

SCHEMA = "aetherius.evidence-bound-execution-memory/v1"
TABLE = "evidence_execution_memory"
TABLE_SQL = ("CREATE TABLE evidence_execution_memory("
             "memory_id TEXT PRIMARY KEY NOT NULL, task_id TEXT NOT NULL, "
             "output_digest TEXT NOT NULL, record_json TEXT NOT NULL, UNIQUE(task_id,output_digest))")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MAX_MEMORY_CHARS = 256 * 1024


class EvidenceMemoryError(ValueError):
    pass


def _hash(obj):
    return "sha256:" + hashlib.sha256(canonical(obj)).hexdigest()


def derive_execution_memory(evidence_store, task_id, trusted_output_digest):
    """Build memory only from an exact currently valid local evidence replay."""
    if not isinstance(trusted_output_digest, str) or not DIGEST.fullmatch(trusted_output_digest):
        raise EvidenceMemoryError("trusted output receipt required")
    try:
        replay = replay_completed_execution(evidence_store, task_id)
        if (replay["schema"] != REPLAY_SCHEMA or replay["task_id"] != task_id
                or not hmac.compare_digest(replay["output_digest"], trusted_output_digest)
                or replay["read_only"] is not True or replay["independent_acceptance"] is not False):
            raise EvidenceMemoryError("execution evidence does not match trusted receipt")
        # Explicit allowlist: no generic memory text, source paths, raw results
        # or arbitrary fields supplied by the caller are trusted as memory.
        steps = [{key: step[key] for key in (
            "intent_seq", "result_seq", "tool", "ok", "observation_digest",
            "process_receipt_digest") if key in step} for step in replay["steps"]]
        processes = [{key: process[key] for key in (
            "receipt_digest", "scope_snapshot_sha256", "process_returncode", "passed")}
            for process in replay["process_receipts"]]
        memory = {"schema": SCHEMA,
                  "memory_id": _hash({"schema": SCHEMA, "task_id": task_id,
                                      "output_digest": trusted_output_digest}),
                  "task_id": replay["task_id"], "worker_id": replay["worker_id"],
                  "input_digest": replay["input_digest"], "output_digest": replay["output_digest"],
                  "journal_sha256": replay["journal_sha256"], "steps": steps,
                  "process_receipts": processes, "independent_acceptance": False}
        memory["memory_digest"] = _hash(memory)
        if len(canonical(memory)) > MAX_MEMORY_CHARS:
            raise EvidenceMemoryError("execution memory exceeds local bound")
        return memory
    except (ExecutorError, ValueError, KeyError, TypeError, UnicodeError, OSError) as exc:
        if isinstance(exc, EvidenceMemoryError):
            raise
        raise EvidenceMemoryError("execution evidence unavailable or invalid") from None


class EvidenceMemoryStore:
    def __init__(self, path):
        self.path = Path(os.path.abspath(path))

    def _connect(self, read_only=False):
        # Never create the database during recall. Reject ambiguous/symlinked
        # paths; this is a cooperating local file store, not hostile isolation.
        if self.path.resolve() != self.path:
            raise EvidenceMemoryError("symlinked memory database refused")
        if self.path.exists():
            info = self.path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise EvidenceMemoryError("nonregular memory database refused")
        elif read_only:
            raise EvidenceMemoryError("no verified execution memory")
        db = sqlite3.connect(self.path.as_uri() + ("?mode=ro" if read_only else "?mode=rwc"),
                             uri=True, timeout=5)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            if read_only:
                db.execute("PRAGMA query_only=ON")
            return db
        except sqlite3.Error:
            db.close()
            raise

    @staticmethod
    def _table(db, *, create=False):
        entry = db.execute("SELECT type,sql FROM sqlite_master WHERE name=?", (TABLE,)).fetchone()
        if entry is None and create:
            db.execute(TABLE_SQL)
            entry = db.execute("SELECT type,sql FROM sqlite_master WHERE name=?", (TABLE,)).fetchone()
        if entry != ("table", TABLE_SQL):
            raise EvidenceMemoryError("verified memory namespace missing or invalid")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name=?", (TABLE,)).fetchone():
            raise EvidenceMemoryError("unexpected verified memory trigger")

    @staticmethod
    def _matching_row(db, memory):
        expected = canonical(memory).decode("utf-8")
        rows = db.execute("SELECT memory_id,task_id,output_digest,length(record_json),substr(record_json,1,?) "
                          "FROM evidence_execution_memory WHERE memory_id=? OR (task_id=? AND output_digest=?) LIMIT 2",
                          (MAX_MEMORY_CHARS + 1, memory["memory_id"], memory["task_id"], memory["output_digest"])).fetchall()
        if not rows:
            return False
        # Compare exact canonical reconstruction and logical receipt key, not
        # a caller-controlled checksum or renamed ID. Never expose stored bytes.
        if rows != [(memory["memory_id"], memory["task_id"], memory["output_digest"], len(expected), expected)]:
            raise EvidenceMemoryError("stored evidence memory disagrees with verified reconstruction")
        return True

    def remember_execution(self, evidence_store, task_id, trusted_output_digest):
        memory = derive_execution_memory(evidence_store, task_id, trusted_output_digest)
        db = None
        try:
            db = self._connect()
            db.execute("BEGIN IMMEDIATE")
            self._table(db, create=True)
            # Recheck source after acquiring the local writer transaction.
            if derive_execution_memory(evidence_store, task_id, trusted_output_digest) != memory:
                raise EvidenceMemoryError("execution evidence changed before memory publication")
            if not self._matching_row(db, memory):
                db.execute("INSERT INTO evidence_execution_memory(memory_id,task_id,output_digest,record_json) VALUES(?,?,?,?)",
                           (memory["memory_id"], task_id, trusted_output_digest,
                            canonical(memory).decode("utf-8")))
            db.commit()
            return memory
        except (sqlite3.Error, OSError, ValueError) as exc:
            if db is not None:
                db.rollback()
            if isinstance(exc, EvidenceMemoryError):
                raise
            raise EvidenceMemoryError("verified memory write failed closed") from None
        finally:
            if db is not None:
                db.close()

    def recall_execution(self, evidence_store, task_id, trusted_output_digest):
        memory = derive_execution_memory(evidence_store, task_id, trusted_output_digest)
        db = None
        try:
            db = self._connect(read_only=True)
            self._table(db)
            if not self._matching_row(db, memory):
                raise EvidenceMemoryError("no verified execution memory for trusted receipt")
            if derive_execution_memory(evidence_store, task_id, trusted_output_digest) != memory:
                raise EvidenceMemoryError("execution evidence changed during recall")
            return memory
        except (sqlite3.Error, OSError, ValueError) as exc:
            if isinstance(exc, EvidenceMemoryError):
                raise
            raise EvidenceMemoryError("verified memory recall failed closed") from None
        finally:
            if db is not None:
                db.close()
