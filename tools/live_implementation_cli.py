#!/usr/bin/env python3
"""Stage 65 persistent CLI bridge for live closed-loop implementation.

The extension gateway runs the model loop and invokes this CLI to validate each
tool action, manage an isolated repository copy and persist executor state after
every significant operation. This CLI is the trusted local parent of approved
credential-stripped unittest children; it records the observed process result.

Commands:
  prepare <payload.json>
  validate-tool <state.json> <action.json>
  apply-tool <state.json> <action.json>
  finish <state.json> <payload.json>
  context <state.json>
  replay <store_dir> <task_id> <trusted_output_digest>
  run-test <work_root> <target> <sandbox_home>
"""
from __future__ import annotations

import json
import hmac
import os
import shutil
import sys
import tempfile
from pathlib import Path
import contextlib
import re
import signal
import subprocess
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import implementation_executor as ie
from harness import production_worker as pw
from harness import process_evidence as pe

STATE_SCHEMA = "aetherius.live-implementation-state/v1"
IGNORE = (".git", "node_modules", "__pycache__", ".harness-state")


def _print(obj):
    print(json.dumps(obj, sort_keys=True, ensure_ascii=False))


def _inside(path: Path, root: Path) -> bool:
    try:
        rel = path.resolve().relative_to(root.resolve())
        return str(rel) != ".." and not str(rel).startswith(".." + os.sep)
    except Exception:
        return False


def _atomic_write(path: Path, text: str, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _load_payload(path):
    p = Path(path)
    if not p.is_file() or p.stat().st_size > 2_000_000:
        raise ValueError("payload missing or too large")
    return json.loads(p.read_text(encoding="utf-8"))


def _save_state(state_path: Path, payload: dict, executor: "ie.ImplementationExecutor"):
    payload = dict(payload)
    payload["executor_state"] = executor.export_state()
    _atomic_write(state_path, json.dumps(payload, sort_keys=True, ensure_ascii=False))


def _load_state(state_path: str):
    sp = Path(state_path)
    if not sp.is_file() or sp.stat().st_size > 4_000_000:
        raise ValueError("state file missing or too large")
    payload = json.loads(sp.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != STATE_SCHEMA:
        raise ValueError("invalid live implementation state schema")
    workspace = Path(payload["workspace_root"])
    for key in ("work_root", "store_dir", "state_path"):
        p = Path(payload[key])
        if not _inside(p, workspace):
            raise ValueError(f"{key} escapes workspace root")
    ex = ie.ImplementationExecutor(
        payload["store_dir"], payload["work_root"], payload["task"],
        test_runner=None, max_steps=payload.get("max_steps", 12),
        max_tool_calls=payload.get("max_tool_calls", 24),
    )
    ex.import_state(payload["executor_state"])
    return sp, payload, ex


def _check_no_symlinks(root: Path):
    for dp, dns, fns in os.walk(root, followlinks=False):
        for name in list(dns) + list(fns):
            p = os.path.join(dp, name)
            if os.path.islink(p):
                raise ValueError(f"source repository contains symlink (refused): {os.path.relpath(p, root)}")


def cmd_prepare(path):
    payload = _load_payload(path)
    workspace = Path(payload["workspace_root"]).resolve()
    repo_dir = Path(payload["repo_dir"]).resolve()
    work_root = Path(payload["work_root"]).resolve()
    store_dir = Path(payload["store_dir"]).resolve()
    state_path = Path(payload["state_path"]).resolve()
    if not workspace.is_dir() or not repo_dir.is_dir():
        raise ValueError("workspace_root and repo_dir must be existing directories")
    for name, p in (("repo_dir", repo_dir), ("work_root", work_root), ("store_dir", store_dir), ("state_path", state_path)):
        if not _inside(p, workspace):
            raise ValueError(f"{name} must stay inside workspace_root")
    if work_root.exists():
        raise ValueError("isolated work_root already exists; refusing non-isolated reuse")
    _check_no_symlinks(repo_dir)
    work_root.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repo_dir, work_root, symlinks=False,
                    ignore=shutil.ignore_patterns(*IGNORE))
    task = payload["task"]
    ex = ie.ImplementationExecutor(store_dir, work_root, task, test_runner=None,
                                   max_steps=payload.get("max_steps", 12),
                                   max_tool_calls=payload.get("max_tool_calls", 24))
    ex.started_at = __import__("time").time()
    saved = {
        "schema": STATE_SCHEMA, "workspace_root": str(workspace), "repo_dir": str(repo_dir),
        "work_root": str(work_root), "store_dir": str(store_dir), "state_path": str(state_path),
        "task": ex.task, "max_steps": ex.max_steps, "max_tool_calls": ex.max_tool_calls,
    }
    _save_state(state_path, saved, ex)
    return {"ok": True, "state_path": str(state_path), "work_root": str(work_root),
            "context": ex._plan_context(1)}


def _action_from_file(path):
    action = _load_payload(path)
    if not isinstance(action, dict) or action.get("action") != "tool":
        raise ie.ToolRequestError("action must be a tool action object")
    if set(action) != {"worker_id", "task_id", "action", "tool", "args"}:
        raise ie.ToolRequestError("unexpected tool action fields; caller-supplied test results refused")
    request = {k: action.get(k) for k in ("worker_id", "task_id", "tool", "args")}
    return action, request


def cmd_validate_tool(state_path, action_path):
    sp, payload, ex = _load_state(state_path)
    action, request = _action_from_file(action_path)
    if ex._finished:
        raise ie.ExecutorError("executor state already finished")
    ex.validate_request(request)
    needs_test = request["tool"] == "run_tests"
    return {"ok": True, "needs_test": needs_test, "target": request["args"].get("target") if needs_test else None,
            "tool": request["tool"]}


def cmd_apply_tool(state_path, action_path):
    sp, payload, ex = _load_state(state_path)
    action, request = _action_from_file(action_path)
    if ex._finished:
        raise ie.ExecutorError("executor state already finished")
    if request["tool"] == "run_tests":
        ex.test_runner = lambda target: _run_approved_test(ex, target)
        ex.tools.test_runner = ex.test_runner
    obs = ex.execute_tool(request)
    _save_state(sp, payload, ex)
    next_step = min(ex.max_steps, len(ex.observations))
    return {"ok": True, "observation": obs, "state": ex.export_state(),
            "context": ex._plan_context(next_step)}



def _run_approved_test(ex, target):
    """Trusted local parent observes the subprocess, not a caller's result JSON."""
    if not pe.safe_target(target) or not ex._in_scope(target):
        raise ie.ToolRequestError("approved Python unittest target required")
    path = ex.root / target
    if path.resolve() != path or not path.is_file():
        raise ie.ToolRequestError("approved test file unavailable")
    before = pe.scope_snapshot(ex.root, ex.authorised_paths)
    metrics, rc, error = None, None, None
    try:
        with tempfile.TemporaryDirectory(prefix="aetherius-test-home-") as home:
            # No inherited credentials, Python user packages, or caller-controlled
            # import path. A same-host subprocess is not an OS sandbox.
            env = {"PATH": os.defpath, "HOME": home, "TMPDIR": home,
                   "LC_ALL": "C", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
            for key in ("SYSTEMROOT", "WINDIR"):
                if key in os.environ:
                    env[key] = os.environ[key]
            # Use a new cache prefix as -B alone still reads existing bytecode.
            # Spool child stdout instead of keeping arbitrary output in memory.
            with tempfile.TemporaryFile(dir=home) as child_stdout:
                proc = subprocess.run([sys.executable, "-I", "-B", "-X", "pycache_prefix=" + str(Path(home) / "cache"),
                                       str(Path(__file__).resolve()), "run-test", str(ex.root), target, home],
                                      cwd=home, env=env, stdout=child_stdout, stderr=subprocess.DEVNULL,
                                      timeout=25)
                rc = proc.returncode
                child_stdout.seek(0)
                response = child_stdout.read(65537)
            try:
                if len(response) > 65536:
                    raise pe.ProcessEvidenceError("child receipt too large")
                result = ie._strict_json(response)
                metrics = pe.child_metrics(result, target)
            except (ValueError, TypeError, UnicodeError, RecursionError, KeyError):
                error = "malformed_child"
    except subprocess.TimeoutExpired:
        error = "timeout"
    except OSError:
        error = "launch_failed"
    try:
        after = pe.scope_snapshot(ex.root, ex.authorised_paths)
    except (OSError, ValueError):
        after = None
        error = "scope_unavailable"
    receipt = pe.build_receipt(task_id=ex.task_id, worker_id=ex.worker_id,
                               input_digest=pw.input_digest(ex.task), target=target,
                               before=before, after=after, returncode=rc, metrics=metrics, error=error)
    return {"ok": receipt["passed"], "process_receipt": receipt,
            **{k: metrics[k] for k in pe.COUNTERS if metrics is not None}}


def _require_current_process_tests(ex):
    latest = {}
    for test in ex.test_runs:
        latest[test["target"]] = test
    if ex.changed_files and not latest:
        raise ie.ExecutorError("changed files require actual current process receipts")
    if not latest:
        return
    current = pe.scope_snapshot(ex.root, ex.authorised_paths)
    for target, test in latest.items():
        receipt = pe.validate_receipt(test.get("summary", {}).get("process_receipt"),
                                      task_id=ex.task_id, worker_id=ex.worker_id,
                                      input_digest=pw.input_digest(ex.task),
                                      target=target, passed=test["passed"])
        if not receipt["passed"] or receipt["scope_after_sha256"] != current:
            raise ie.ExecutorError("test process failed or source changed since verification; rerun required")


def cmd_finish(state_path, payload_path):
    sp, payload, ex = _load_state(state_path)
    body = _load_payload(payload_path)
    if not isinstance(body, dict):
        raise ValueError("finish payload must be an object")
    _require_current_process_tests(ex)
    view = ex.finish(body.get("summary"), step=body.get("step"))
    _save_state(sp, payload, ex)
    return {"ok": True, "summary": view}



def _strip_credentials_env():
    """Remove credential-bearing environment variables before loading untrusted tests."""
    sensitive = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH", "COOKIE", "OPENCODE", "OPENROUTER")
    for k in list(os.environ):
        if any(marker in k.upper() for marker in sensitive):
            os.environ.pop(k, None)
    os.environ.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "LC_ALL": "C"})


def cmd_run_test(work_root, target, sandbox_home):
    wr = Path(work_root).resolve()
    home = Path(sandbox_home).resolve()
    if not wr.is_dir() or not home.is_dir() or not pe.safe_target(target):
        raise ValueError("invalid local unittest target")
    tf = wr / target
    if tf.resolve() != tf or not tf.is_file():
        raise ValueError("test target outside isolated work_root")
    os.environ["HOME"] = str(home)
    os.environ["TMPDIR"] = str(home)
    _strip_credentials_env()
    os.chdir(wr)
    if str(wr) not in sys.path:
        sys.path.insert(0, str(wr))
    mod = target[:-3].replace("/", ".")

    class Captured(unittest.TestResult):
        def __init__(self):
            super().__init__()
            self.started_ids = []
            self.successful_ids = []
        def startTest(self, test):
            super().startTest(test)
            self.started_ids.append(test.id())
        def addSuccess(self, test):
            super().addSuccess(test)
            self.successful_ids.append(test.id())

    def _alarm(_signum, _frame):
        raise TimeoutError("test execution exceeded 20s")
    try:
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(20)
    except Exception:
        pass
    try:
        # Test stdout/stderr never becomes a receipt or model-supplied success;
        # the parent parses one strict JSON document and sees real process exit.
        with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            suite = unittest.defaultTestLoader.loadTestsFromName(mod)
            loaded = sys.modules.get(mod)
            if loaded is None or Path(getattr(loaded, "__file__", "")).resolve() != tf:
                raise ValueError("test module identity differs from approved file")
            result = Captured()
            suite.run(result)
        doc = {"schema":"aetherius.local-unittest-child/v1", "target":target,
               "started_ids":result.started_ids, "successful_ids":result.successful_ids,
               "total":result.testsRun, "successful":len(result.successful_ids),
               "failed":len(result.failures), "errors":len(result.errors), "skipped":len(result.skipped),
               "expected_failures":len(result.expectedFailures), "unexpected_successes":len(result.unexpectedSuccesses)}
        metrics = pe.child_metrics(doc, target)
        successful = (metrics["identity_valid"] and metrics["total"] > 0
                      and metrics["total"] == metrics["successful"]
                      and metrics["started_ids_sha256"] == metrics["successful_ids_sha256"]
                      and not any(metrics[k] for k in pe.COUNTERS if k not in ("total", "successful")))
        return doc, successful
    finally:
        try:
            signal.alarm(0)
        except Exception:
            pass

def cmd_context(state_path):
    sp, payload, ex = _load_state(state_path)
    return {"ok": True, "state": ex.export_state(),
            "context": ex._plan_context(len(ex.observations) + 1)}



def cmd_replay(store_dir, task_id, trusted_output_digest):
    """Expose the verified local recorded trace only for a prior trusted receipt."""
    if not isinstance(trusted_output_digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", trusted_output_digest):
        raise ie.ExecutorError("replay requires an exact trusted output digest")
    replay = ie.replay_completed_execution(store_dir, task_id)
    if not hmac.compare_digest(replay["output_digest"], trusted_output_digest):
        raise ie.ExecutorError("completed execution output does not match trusted receipt")
    return {"ok": True, "replay": replay}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv and argv[0] == "replay":
            if len(argv) != 4:
                raise ie.ExecutorError("replay requires store, task and trusted output digest")
            _print(cmd_replay(argv[1], argv[2], argv[3])); return 0
        if len(argv) == 2 and argv[0] == "prepare":
            _print(cmd_prepare(argv[1])); return 0
        if len(argv) == 3 and argv[0] == "validate-tool":
            _print(cmd_validate_tool(argv[1], argv[2])); return 0
        if len(argv) == 3 and argv[0] == "apply-tool":
            _print(cmd_apply_tool(argv[1], argv[2])); return 0
        if len(argv) == 3 and argv[0] == "finish":
            _print(cmd_finish(argv[1], argv[2])); return 0
        if len(argv) == 2 and argv[0] == "context":
            _print(cmd_context(argv[1])); return 0
        if len(argv) == 4 and argv[0] == "run-test":
            doc, passed = cmd_run_test(argv[1], argv[2], argv[3])
            _print(doc); return 0 if passed else 1
        print(__doc__, file=sys.stderr)
        return 2
    except Exception as e:
        _print({"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
