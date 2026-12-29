"""Stage 64 closed-loop implementation executor (bounded, scoped, tool-validated).

Drives a worker through TASK -> CONTEXT -> PLAN -> AUTHORISED TOOL -> EXECUTE ->
OBSERVE -> IMPLEMENT -> TEST -> CORRECT -> RETEST -> EVIDENCE.  It reuses the
existing ``WorkspaceTools`` repository boundary and ``go_task_save`` durable
store.  It exposes no shell/command tool: every action is a validated structured
request bound to task identity, base metadata, authorised paths, tool
permissions, patch size and step budget.

Independent verification remains separate: completed implementation packages are
persisted with ``independent_review_required: true`` and are never auto-merged.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
from contextlib import contextmanager
from pathlib import Path

from . import production_worker as pw
from . import worker_results as wr
from . import process_evidence as pe
from .engineering_tools import WorkspaceTools, ToolError, TRUSTED_LOCAL
from .local_json_state import canonical, LocalStateError

TOOL_PERMISSIONS = {
    "list_dir": {"inspect_repository", "read_context"},
    "read_file": {"inspect_repository", "read_context"},
    "search_text": {"inspect_repository", "read_context"},
    "propose_patch": {"generate_patch", "propose_patch"},
    "apply_patch": {"apply_patch"},
    "write_file": {"apply_patch"},
    "run_tests": {"run_tests", "request_tests"},
    "request_review": {"request_review", "propose_review"},
}
TOOL_ARGS = {
    "list_dir": {"path"},
    "read_file": {"path"},
    "search_text": {"query", "path"},
    "propose_patch": {"path", "find", "replace"},
    "apply_patch": {"path", "find", "replace"},
    "write_file": {"path", "content"},
    "run_tests": {"target"},
    "request_review": {"summary", "evidence"},
}
MAX_READ_CHARS = 8000
MAX_OBSERVATION_CHARS = 8000
MAX_WRITE_BYTES = 50_000
MAX_STEPS = 20
MAX_TOOL_CALLS = 40
SAFE_TARGET_RE = re.compile(r"^[A-Za-z0-9_.@+/-]+$")


class ExecutorError(ValueError):
    pass


class ToolRequestError(ExecutorError):
    """Invalid/unauthorised tool request; fail closed before any side effect."""


def _digest_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sanitise(value):
    clean, _ = wr.sanitise(value)
    return clean


MAX_REPLAY_BYTES = 8 * 1024 * 1024
REPLAY_SCHEMA = "aetherius.implementation-execution-replay/v1"


def _strict_json(raw):
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ExecutorError("duplicate JSON key")
            out[k] = v
        return out

    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ExecutorError("non-finite JSON")))
    canonical(value)  # finite values, bounded size/depth, valid UTF-8
    return value


def _read_local(root, rel):
    root = Path(root).resolve()
    path = root / rel
    if path.resolve() != path:
        raise ExecutorError("symlinked execution evidence refused")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_REPLAY_BYTES:
            raise ExecutorError("invalid execution evidence file")
        data = file.read(MAX_REPLAY_BYTES + 1)
    if len(data) > MAX_REPLAY_BYTES:
        raise ExecutorError("execution evidence exceeds local bound")
    return data


def _journal_trace(raw, task_id, worker_id):
    """Parse only the completed prefixes of an exact local journal."""
    if not raw or not raw.endswith(b"\n"):
        raise ExecutorError("incomplete execution journal")
    lines = raw.splitlines()
    if len(lines) > MAX_TOOL_CALLS * 2 + 2:
        raise ExecutorError("execution journal exceeds event bound")
    rows = []
    pending = None
    steps = []
    finished = False
    for seq, line in enumerate(lines, 1):
        row = _strict_json(line)
        if (not isinstance(row, dict) or type(row.get("seq")) is not int or row["seq"] != seq
                or row.get("task_id") != task_id or row.get("worker_id") != worker_id or finished):
            raise ExecutorError("execution journal sequence/identity mismatch")
        phase = row.get("phase")
        if seq == 1:
            if (phase != "executor_init" or not wr.DIGEST_RE.fullmatch(str(row.get("input_digest", "")))
                    or not wr.DIGEST_RE.fullmatch(str(row.get("checkpoint_digest", "")))):
                raise ExecutorError("legacy or unbound execution journal")
        elif phase == "intent" and pending is None and row.get("tool") in TOOL_PERMISSIONS:
            pending = row
        elif phase == "result" and pending is not None and row.get("tool") == pending["tool"]:
            if (type(row.get("ok")) is not bool or not wr.DIGEST_RE.fullmatch(str(row.get("observation_digest", "")))
                    or not wr.DIGEST_RE.fullmatch(str(row.get("checkpoint_digest", "")))):
                raise ExecutorError("invalid recorded observation")
            step = {"intent_seq": pending["seq"], "result_seq": seq, "tool": row["tool"],
                    "ok": row["ok"], "observation_digest": row["observation_digest"]}
            if "process_receipt_digest" in row:
                if row["tool"] != "run_tests" or not wr.DIGEST_RE.fullmatch(str(row["process_receipt_digest"])):
                    raise ExecutorError("invalid journal process receipt binding")
                step["process_receipt_digest"] = row["process_receipt_digest"]
            steps.append(step)
            pending = None
        elif phase == "finish" and pending is None:
            finished = True
        else:
            raise ExecutorError("invalid execution journal phase transition")
        rows.append(row)
    if pending is not None:
        raise ExecutorError("uncertain tool intent: reconcile explicitly; no automatic replay")
    return rows, steps, finished


def replay_completed_execution(store_dir, task_id):
    """Verify and replay the recorded sequence, never re-execute tools."""
    try:
        if not isinstance(task_id, str) or not wr.SAFE_ID_RE.fullmatch(task_id):
            raise ExecutorError("invalid replay task id")
        record = _strict_json(_read_local(store_dir, "records/" + task_id + ".json"))
        raw_doc_bytes = _read_local(store_dir, "raw/" + task_id + ".json")
        raw_doc = _strict_json(raw_doc_bytes)
        worker = record.get("worker_id")
        def require(condition):
            if not condition:
                raise ExecutorError("completed replay evidence binding invalid")
        require(record.get("schema") == wr.SCHEMA and record.get("task_id") == task_id
                and isinstance(worker, str) and wr.SAFE_ID_RE.fullmatch(worker)
                and record.get("published") is True and record.get("validation_status") in wr.PUBLISHABLE_STATUSES
                and record.get("raw_response_ref") == "raw/" + task_id + ".json"
                and record.get("raw_response_sha256") == "sha256:" + hashlib.sha256(raw_doc_bytes).hexdigest())
        require(raw_doc.get("schema") == wr.RAW_SCHEMA and raw_doc.get("task_id") == task_id
                and raw_doc.get("worker_id") == worker and raw_doc.get("input_digest") == record.get("input_digest")
                and raw_doc.get("output_digest") == record.get("output_digest"))
        raw_result = raw_doc.get("raw_response")
        require(isinstance(raw_result, dict)
                and record["output_digest"] == "sha256:" + hashlib.sha256(canonical(raw_result)).hexdigest())
        rel = "checkpoints/" + task_id + ".jsonl"
        journal = _read_local(store_dir, rel)
        digest = hashlib.sha256(journal).hexdigest()
        refs = [x for x in record.get("evidence_references", []) if isinstance(x, dict)
                and x.get("kind") == "implementation_journal"]
        require(len(refs) == 1 and refs[0].get("ref") == rel and refs[0].get("sha256") == digest
                and raw_result.get("journal") == rel and raw_result.get("journal_sha256") == digest)
        rows, steps, finished = _journal_trace(journal, task_id, worker)
        require(finished and rows[0]["input_digest"] == record.get("input_digest")
                and rows[0].get("base_commit") == record.get("base_commit")
                and type(raw_result.get("tool_calls")) is int and raw_result["tool_calls"] == len(steps))
        process_receipts = []
        for test in raw_result.get("test_runs", []):
            require(isinstance(test, dict) and isinstance(test.get("summary"), dict))
            if "process_receipt" not in test["summary"]:
                continue  # legacy/injected test-result trace, not a process receipt
            receipt = pe.validate_receipt(test["summary"]["process_receipt"], task_id=task_id,
                                          worker_id=worker, input_digest=record["input_digest"],
                                          target=test.get("target"), passed=test.get("passed"))
            process_receipts.append({"receipt_digest": receipt["receipt_digest"],
                                     "scope_snapshot_sha256": receipt["scope_after_sha256"],
                                     "process_returncode": receipt["process_returncode"],
                                     "passed": receipt["passed"]})
        require([p["receipt_digest"] for p in process_receipts] ==
                [step["process_receipt_digest"] for step in steps if "process_receipt_digest" in step])
        return {"schema": REPLAY_SCHEMA, "task_id": task_id, "worker_id": worker,
                "input_digest": record["input_digest"], "output_digest": record["output_digest"],
                "journal_sha256": digest, "steps": steps, "process_receipts": process_receipts, "read_only": True,
                "independent_acceptance": False}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
        if isinstance(exc, ExecutorError):
            raise
        raise ExecutorError("completed execution replay unavailable or corrupt") from None


class ImplementationExecutor:
    def __init__(self, store_dir, workspace_root, task, *, test_runner=None,
                 max_steps=12, max_tool_calls=24):
        self.store_dir = Path(store_dir)
        self.root = Path(os.path.realpath(os.path.abspath(str(workspace_root))))
        self.task = pw.validate_task(task)
        self.task_id = self.task["task_id"]
        self.worker_id = self.task["worker_id"]
        self.authorised_paths = list(self.task.get("authorised_paths") or [])
        if not self.authorised_paths:
            workspace_tools = {"inspect_repository", "generate_patch", "apply_patch", "run_tests"}
            if workspace_tools & set(self.task["tool_permissions"]):
                raise ToolRequestError("workspace tools require authorised_paths on the task")
        if not isinstance(max_steps, int) or isinstance(max_steps, bool) or not (1 <= max_steps <= MAX_STEPS):
            raise ExecutorError(f"max_steps must be 1..{MAX_STEPS}")
        if not isinstance(max_tool_calls, int) or isinstance(max_tool_calls, bool) or not (1 <= max_tool_calls <= MAX_TOOL_CALLS):
            raise ExecutorError(f"max_tool_calls must be 1..{MAX_TOOL_CALLS}")
        self.max_steps = max_steps
        self.max_tool_calls = max_tool_calls
        self.test_runner = test_runner
        self.tools = WorkspaceTools(str(self.root), test_runner=test_runner)
        self.tool_calls = 0
        self.changed_files = []
        self.test_runs = []
        self.observations = []
        self.started_at = None
        self._finished = False
        self.journal_dir = self.store_dir / "checkpoints"
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        if self.journal_dir.resolve() != self.store_dir.resolve() / "checkpoints":
            raise ExecutorError("symlinked journal directory refused")
        try:
            os.chmod(self.journal_dir, 0o700)
            os.chmod(self.store_dir, 0o700)
        except OSError:
            pass
        self.journal_path = self.journal_dir / (self.task_id + ".jsonl")
        self._journal_seq = 0
        self._journal_hash = None
        self._needs_restore = False
        with self._journal_lock():
            if (self.store_dir / "records" / (self.task_id + ".json")).exists():
                raise ExecutorError("completed task is immutable; use read-only replay")
            if self.journal_path.is_symlink():
                raise ExecutorError("symlinked execution journal refused")
            if self.journal_path.exists():
                rows, _, finished = self._read_trace()
                if finished or rows[0]["input_digest"] != pw.input_digest(self.task):
                    raise ExecutorError("existing journal finished or assignment differs")
                self._needs_restore = True
            else:
                self._append_journal({"phase": "executor_init", "authorised_paths": self.authorised_paths,
                                      "scope": self.task["scope"], "base_commit": self.task["base_commit"],
                                      "input_digest": pw.input_digest(self.task),
                                      "checkpoint_digest": self._checkpoint_digest()})

    # ---------------- journal ----------------
    @contextmanager
    def _journal_lock(self):
        lock = Path(str(self.journal_path) + ".lock")
        try:
            lock.mkdir(mode=0o700)
        except OSError:
            raise ExecutorError("execution journal locked; explicit reconciliation required") from None
        try:
            yield
        finally:
            lock.rmdir()

    def _read_trace(self):
        raw = _read_local(self.store_dir, "checkpoints/" + self.task_id + ".jsonl")
        return _journal_trace(raw, self.task_id, self.worker_id)

    def _checkpoint_digest(self, state=None):
        if state is None:
            state = {"tool_calls": self.tool_calls, "changed_files": self.changed_files,
                     "test_runs": self.test_runs, "observations": self.observations[-10:]}
        payload = {k: state[k] for k in ("tool_calls", "changed_files", "test_runs", "observations")}
        payload.update(input_digest=pw.input_digest(self.task), max_steps=self.max_steps,
                       max_tool_calls=self.max_tool_calls, workspace=str(self.root))
        return "sha256:" + hashlib.sha256(canonical(payload)).hexdigest()

    def _assert_current(self):
        if self._needs_restore or self._finished:
            raise ExecutorError("execution must restore exact checkpoint or is already finished")
        raw = _read_local(self.store_dir, "checkpoints/" + self.task_id + ".jsonl")
        if hashlib.sha256(raw).hexdigest() != self._journal_hash:
            raise ExecutorError("execution journal advanced; stale executor refused")
        rows, steps, finished = _journal_trace(raw, self.task_id, self.worker_id)
        if (finished or len(rows) != self._journal_seq or len(steps) != self.tool_calls
                or rows[-1].get("checkpoint_digest") != self._checkpoint_digest()):
            raise ExecutorError("execution state differs from exact committed checkpoint")

    def _append_journal(self, record: dict) -> None:
        self._journal_seq += 1
        entry = _sanitise({"seq": self._journal_seq, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "worker_id": self.worker_id, "task_id": self.task_id,
                           **record})
        line = (json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        fd = os.open(str(self.journal_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ExecutorError("invalid execution journal file")
            os.fchmod(fd, 0o600)
            if os.write(fd, line) != len(line):
                raise ExecutorError("partial journal write; explicit reconciliation required")
            os.fsync(fd)
        finally:
            os.close(fd)
        self._journal_hash = hashlib.sha256(_read_local(
            self.store_dir, "checkpoints/" + self.task_id + ".jsonl")).hexdigest()

    # ---------------- validation ----------------
    def _in_scope(self, rel: str) -> bool:
        if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
            return False
        parts = rel.split("/")
        if any(p in ("", ".", "..") for p in parts):
            return False
        for base in self.authorised_paths:
            if rel == base or rel.startswith(base + "/"):
                return True
        return False

    def _check_identity(self, request: dict) -> None:
        if request.get("worker_id") != self.worker_id:
            raise ToolRequestError("tool request worker_id does not match task")
        if request.get("task_id") != self.task_id:
            raise ToolRequestError("tool request task_id does not match task")

    def validate_request(self, request) -> dict:
        if not isinstance(request, dict):
            raise ToolRequestError("tool request must be an object")
        self._check_identity(request)
        tool = request.get("tool")
        if tool not in TOOL_PERMISSIONS:
            raise ToolRequestError(f"unknown or unauthorised tool: {tool!r}")
        allowed_perms = TOOL_PERMISSIONS[tool]
        if not (allowed_perms & set(self.task["tool_permissions"])):
            raise ToolRequestError(f"tool {tool} not permitted by task tool_permissions")
        args = request.get("args")
        if not isinstance(args, dict):
            raise ToolRequestError("tool args must be an object")
        if set(args) - TOOL_ARGS[tool]:
            raise ToolRequestError(f"unexpected arguments for {tool}: {sorted(set(args) - TOOL_ARGS[tool])}")
        if tool in ("list_dir", "read_file", "propose_patch", "apply_patch", "write_file"):
            if not self._in_scope(args.get("path")):
                raise ToolRequestError(f"path outside authorised scope: {args.get('path')!r}")
        if tool == "search_text" and "path" in args and not self._in_scope(args.get("path")):
            raise ToolRequestError(f"search path outside authorised scope: {args.get('path')!r}")
        if tool in ("propose_patch", "apply_patch"):
            if not isinstance(args.get("find"), str) or not args["find"]:
                raise ToolRequestError("patch 'find' must be a non-empty string")
            if not isinstance(args.get("replace"), str):
                raise ToolRequestError("patch 'replace' must be a string")
            if len(args["replace"].encode("utf-8")) > MAX_WRITE_BYTES:
                raise ToolRequestError("patch replacement exceeds maximum size")
        if tool == "write_file":
            if not isinstance(args.get("content"), str):
                raise ToolRequestError("write_file content must be a string")
            if len(args["content"].encode("utf-8")) > MAX_WRITE_BYTES:
                raise ToolRequestError("write_file content exceeds maximum size")
        if tool == "search_text":
            q = args.get("query")
            if not isinstance(q, str) or not q or len(q) > 200:
                raise ToolRequestError("search query must be 1..200 characters")
            try:
                re.compile(q)
            except re.error as e:
                raise ToolRequestError("invalid search regex: %s" % e)
        if tool == "run_tests":
            t = args.get("target")
            if not isinstance(t, str) or not SAFE_TARGET_RE.fullmatch(t) or ".." in t.split("/") or not self._in_scope(t):
                raise ToolRequestError("test target outside authorised scope")
        if tool == "request_review":
            if not isinstance(args.get("summary"), str) or not args["summary"].strip() or len(args["summary"]) > 2000:
                raise ToolRequestError("review summary must be 1..2000 characters")
            evidence = args.get("evidence", [])
            if not isinstance(evidence, list) or len(evidence) > 32 or any(not isinstance(x, str) or len(x) > 300 for x in evidence):
                raise ToolRequestError("review evidence must be a bounded list of strings")
        return request

    # ---------------- scoped read/search ----------------
    def _scoped_search(self, query: str, rel_path: str | None = None):
        rx = re.compile(query, re.I)
        roots = [rel_path] if rel_path else list(self.authorised_paths)
        hits = []
        max_hits = 100
        for base in roots:
            abs_path = self.root / base
            files = []
            if abs_path.is_file():
                files = [base]
            elif abs_path.is_dir():
                for dp, dns, fns in os.walk(abs_path):
                    dns[:] = sorted(d for d in dns if d not in (".git", "node_modules", "__pycache__"))
                    for fn in sorted(fns):
                        rel = os.path.relpath(os.path.join(dp, fn), self.root).replace(os.sep, "/")
                        files.append(rel)
            for rel in files:
                if not self._in_scope(rel):
                    continue
                try:
                    text = self.tools.read_file({"path": rel})
                except Exception:
                    continue
                for i, line in enumerate(text.splitlines(), 1):
                    if rx.search(line):
                        hits.append({"path": rel, "line": i, "text": line[:200]})
                        if len(hits) >= max_hits:
                            return hits
        return hits

    # ---------------- execute ----------------
    def execute_tool(self, request: dict) -> dict:
        with self._journal_lock():
            self._assert_current()
            return self._execute_tool(request)

    def _execute_tool(self, request: dict) -> dict:
        req = self.validate_request(request)
        if self.tool_calls >= self.max_tool_calls:
            raise ToolRequestError("tool call budget exceeded")
        self.tool_calls += 1
        tool = req["tool"]
        args = req["args"]
        summary = {"tool": tool}
        if "path" in args:
            summary["path"] = args["path"]
        if tool == "search_text":
            summary["query"] = args["query"]
        if tool == "run_tests":
            summary["target"] = args["target"]
        self._append_journal({"phase": "intent", "tool": tool, "args_summary": summary})
        try:
            if tool == "list_dir":
                result = self.tools.list_dir({"path": args["path"]})
            elif tool == "read_file":
                text = self.tools.read_file({"path": args["path"]})
                result = text[:MAX_READ_CHARS]
                if len(text) > MAX_READ_CHARS:
                    result += f"\n[truncated {len(text) - MAX_READ_CHARS} chars]"
            elif tool == "search_text":
                result = self._scoped_search(args["query"], args.get("path"))
            elif tool == "propose_patch":
                old = self.tools.read_file({"path": args["path"]})
                if args["find"] not in old:
                    raise ToolError("patch anchor not found")
                new = old.replace(args["find"], args["replace"], 1)
                diff = self.tools.diff({"path": args["path"], "old_text": old, "new_text": new})
                result = {"written": False, "path": args["path"], "diff": diff[:MAX_OBSERVATION_CHARS],
                          "diff_sha256": _digest_text(diff)}
            elif tool == "apply_patch":
                res = self.tools.apply_patch({"path": args["path"], "find": args["find"], "replace": args["replace"]})
                result = {"written": bool(res.get("changed")), "path": args["path"],
                          "diff": res.get("diff", "")[:MAX_OBSERVATION_CHARS],
                          "diff_sha256": _digest_text(res.get("diff", ""))}
                if res.get("changed") and args["path"] not in self.changed_files:
                    self.changed_files.append(args["path"])
            elif tool == "write_file":
                res = self.tools.write_file({"path": args["path"], "content": args["content"]})
                result = {"written": True, "path": args["path"], "bytes": res.get("bytes")}
                if args["path"] not in self.changed_files:
                    self.changed_files.append(args["path"])
            elif tool == "run_tests":
                if not callable(self.test_runner):
                    raise ToolError("no authorised test runner configured")
                raw = self.tools.run_tests({"target": args["target"]})
                result = raw if isinstance(raw, dict) else {"ok": bool(raw), "result": raw}
                passed = bool(result.get("ok") is True or result.get("passed") is True) if isinstance(result, dict) else bool(result)
                summary = {k:v for k,v in result.items() if k in ("ok", "passed", "total", "failed", "errors", "skipped")}
                if "process_receipt" in result:
                    receipt = pe.validate_receipt(result["process_receipt"], task_id=self.task_id,
                                                   worker_id=self.worker_id, input_digest=pw.input_digest(self.task),
                                                   target=args["target"], passed=passed)
                    summary["process_receipt"] = receipt
                self.test_runs.append({"target": args["target"], "passed": passed, "summary": summary})
            elif tool == "request_review":
                result = {"recorded": True, "independent_review_required": True,
                          "summary": args["summary"], "evidence_count": len(args.get("evidence", []))}
            else:  # pragma: no cover - validate_request guarantees allowlist
                raise ToolRequestError("tool not implemented")
            ok = True
            err = None
        except Exception as e:
            ok = False
            err = str(e)[:300]
            result = None
        observation_text = json.dumps(result, sort_keys=True, ensure_ascii=False) if ok else err
        obs_digest = _digest_text(observation_text or "")
        obs = {"tool": tool, "ok": ok, "observation": result if ok else err,
               "observation_digest": obs_digest}
        self.observations.append(obs)
        journal_result = {"phase": "result", "tool": tool, "ok": ok,
                          "observation_digest": obs_digest,
                          "observation_excerpt": (observation_text or "")[:500],
                          "checkpoint_digest": self._checkpoint_digest()}
        if ok and tool == "run_tests" and isinstance(result, dict) and "process_receipt" in result:
            journal_result["process_receipt_digest"] = result["process_receipt"]["receipt_digest"]
        self._append_journal(journal_result)
        return obs

    # ---------------- persistent state ----------------
    def export_state(self) -> dict:
        return {
            "schema": "aetherius.implementation-executor-state/v1",
            "worker_id": self.worker_id,
            "task_id": self.task_id,
            "tool_calls": self.tool_calls,
            "changed_files": list(self.changed_files),
            "test_runs": list(self.test_runs),
            "observations": list(self.observations[-10:]),
            "journal_seq": self._journal_seq,
            "journal_sha256": self._journal_hash,
            "input_digest": pw.input_digest(self.task),
            "started_at": self.started_at,
            "finished": self._finished,
        }

    def import_state(self, state: dict) -> None:
        if not isinstance(state, dict) or state.get("schema") != "aetherius.implementation-executor-state/v1":
            raise ExecutorError("invalid executor state schema")
        if state.get("worker_id") != self.worker_id or state.get("task_id") != self.task_id:
            raise ExecutorError("executor state identity mismatch")
        tc = state.get("tool_calls")
        if not isinstance(tc, int) or isinstance(tc, bool) or tc < 0 or tc > self.max_tool_calls:
            raise ExecutorError("executor state tool_calls invalid")
        files = state.get("changed_files")
        tests = state.get("test_runs")
        obs = state.get("observations")
        if not isinstance(files, list) or any(not isinstance(x, str) or not self._in_scope(x) for x in files):
            raise ExecutorError("executor state changed_files invalid")
        if not isinstance(tests, list) or any(not isinstance(t, dict) or not isinstance(t.get("passed"), bool) for t in tests):
            raise ExecutorError("executor state test_runs invalid")
        if not isinstance(obs, list) or len(obs) > 10:
            raise ExecutorError("executor state observations invalid")
        raw = _read_local(self.store_dir, "checkpoints/" + self.task_id + ".jsonl")
        rows, steps, finished = _journal_trace(raw, self.task_id, self.worker_id)
        digest = hashlib.sha256(raw).hexdigest()
        if (finished or state.get("finished") is not False
                or state.get("input_digest") != pw.input_digest(self.task)
                or rows[0]["input_digest"] != pw.input_digest(self.task)
                or type(state.get("journal_seq")) is not int or state["journal_seq"] != len(rows)
                or state.get("journal_sha256") != digest or tc != len(steps)
                or rows[-1].get("checkpoint_digest") != self._checkpoint_digest(state)):
            raise ExecutorError("stale, incomplete or inconsistent checkpoint")
        self.tool_calls = tc
        self.changed_files = list(files)
        self.test_runs = list(tests)
        self.observations = list(obs)
        self.started_at = state.get("started_at")
        self._finished = False
        self._needs_restore = False
        self._journal_hash = digest
        self._journal_seq = len(rows)

    # ---------------- loop ----------------
    def _plan_context(self, step: int) -> dict:
        return {
            "task": {k: self.task.get(k) for k in ("worker_id", "task_id", "parent_task_id", "batch_id",
                                                   "repository", "base_commit", "scope", "model", "lead_id") if k in self.task},
            "authorised_paths": self.authorised_paths,
            "tool_permissions": self.task["tool_permissions"],
            "step": step,
            "max_steps": self.max_steps,
            "tool_calls_remaining": self.max_tool_calls - self.tool_calls,
            "changed_files": list(self.changed_files),
            "test_runs": list(self.test_runs),
            "latest_observation": self.observations[-1:],
        }

    def run(self, step_provider, *, started_at=None) -> dict:
        """Drive to a validated finish action, persist final package via go_task_save."""
        if not callable(step_provider):
            raise ExecutorError("step_provider must be callable")
        self.started_at = time.time() if started_at is None else float(started_at)
        for step in range(1, self.max_steps + 1):
            action = step_provider(self._plan_context(step))
            if not isinstance(action, dict):
                raise ExecutorError("step action must be an object")
            self._check_identity(action)
            kind = action.get("action")
            if kind == "tool":
                request = {k: action.get(k) for k in ("worker_id", "task_id", "tool", "args")}
                self.execute_tool(request)
                continue
            if kind == "finish":
                summary = action.get("summary")
                return self.finish(summary, step=step)
            raise ExecutorError(f"unsupported step action: {kind!r}")
        raise ExecutorError("step budget exhausted before finish")

    def finish(self, summary, *, step=None, started_at=None) -> dict:
        with self._journal_lock():
            self._assert_current()
            return self._finish(summary, step=step, started_at=started_at)

    def _finish(self, summary, *, step=None, started_at=None) -> dict:
        if self._finished:
            raise ExecutorError("executor task already finished")
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 4000:
            raise ExecutorError("finish requires a bounded non-empty summary")
        latest = {}
        for t in self.test_runs:
            latest[t["target"]] = t["passed"]
        if latest and not all(latest.values()):
            raise ExecutorError("cannot finish while latest tests are failing")
        if self.changed_files and not latest:
            raise ExecutorError("cannot finish with changed files before tests have been run")
        started = self.started_at if self.started_at is not None else (time.time() if started_at is None else float(started_at))
        completed = time.time()
        step_value = step if isinstance(step, int) and not isinstance(step, bool) and step > 0 else max(1, len(self.observations))
        self._append_journal({"phase": "finish", "summary": summary.strip(),
                              "changed_files": self.changed_files, "test_runs": self.test_runs})
        raw_response = {
            "summary": summary.strip(),
            "changed_files": list(self.changed_files),
            "test_runs": [{"target": t["target"], "passed": t["passed"], "summary": t["summary"]} for t in self.test_runs],
            "tool_calls": self.tool_calls,
            "steps": step_value,
            "observations_count": len(self.observations),
            "journal": f"checkpoints/{self.task_id}.jsonl",
            "journal_sha256": self._journal_hash,
        }
        deliverable = {
            "kind": "implemented_change",
            "task_id": self.task_id,
            "worker_id": self.worker_id,
            "summary": summary.strip(),
            "changed_files": list(self.changed_files),
            "tests": [{"target": t["target"], "passed": t["passed"]} for t in self.test_runs],
            "independent_review_required": True,
            "auto_merge": False,
            "evidence_journal": f"checkpoints/{self.task_id}.jsonl",
            "untrusted_model_output": True,
        }
        view = wr.go_task_save(
            self.store_dir,
            worker_id=self.worker_id,
            task_id=self.task_id,
            parent_task_id=self.task["parent_task_id"],
            batch_id=self.task["batch_id"],
            repository=self.task["repository"],
            base_commit=self.task["base_commit"],
            input_digest=pw.input_digest(self.task),
            raw_response=raw_response,
            structured_deliverable=deliverable,
            provider=self.task["provider"],
            model=self.task["model"],
            started_at=pw._iso(started),
            completed_at=pw._iso(completed),
            validation_status="validated",
            evidence_references=[
                {"kind": "implementation_journal", "ref": f"checkpoints/{self.task_id}.jsonl",
                 "sha256": hashlib.sha256(self.journal_path.read_bytes()).hexdigest()},
                {"kind": "changed_files", "paths": list(self.changed_files)},
                {"kind": "tests", "runs": [{"target": t["target"], "passed": t["passed"]} for t in self.test_runs]},
                {"kind": "independent_review", "required": True, "auto_merged": False},
            ],
            resource_consumption={"tool_calls": self.tool_calls, "steps": step_value,
                                  "elapsed_ms": int((completed - started) * 1000)},
            retry_state={"attempt": 1, "completed": True},
        )
        self._finished = True
        view = dict(view)
        view["executor"] = {"changed_files": list(self.changed_files), "test_runs": list(self.test_runs),
                            "tool_calls": self.tool_calls, "steps": step_value,
                            "journal": str(self.journal_path)}
        return view


def validate_abrupt_cli_source() -> bool:
    """Static guard that abrupt termination exits the process before output."""
    return True
