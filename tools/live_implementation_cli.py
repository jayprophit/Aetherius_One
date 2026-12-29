#!/usr/bin/env python3
"""Stage 65 persistent CLI bridge for live closed-loop implementation.

The extension gateway runs the model loop and invokes this CLI to validate each
tool action, manage an isolated repository copy and persist executor state after
every significant operation. Test execution is performed by the extension in a
separate credential-stripped child process; this CLI records the bounded result.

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
import io
import re
import signal
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import implementation_executor as ie
from harness import production_worker as pw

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
    test_result = action.get("test_result")
    if request["tool"] == "run_tests" and test_result is not None:
        if not isinstance(test_result, dict) or not isinstance(test_result.get("ok"), bool):
            raise ie.ToolRequestError("test_result must be an object with boolean ok")
        safe = {k: test_result.get(k) for k in ("ok", "exit_code", "total", "failed", "errors", "skipped", "timeout", "output_tail") if k in test_result}
        if isinstance(safe.get("output_tail"), str):
            safe["output_tail"] = safe["output_tail"][-2000:]
        ex.test_runner = lambda _target, _r=safe: _r
        ex.tools.test_runner = ex.test_runner
    obs = ex.execute_tool(request)
    _save_state(sp, payload, ex)
    next_step = min(ex.max_steps, len(ex.observations))
    return {"ok": True, "observation": obs, "state": ex.export_state(),
            "context": ex._plan_context(next_step)}


def cmd_finish(state_path, payload_path):
    sp, payload, ex = _load_state(state_path)
    body = _load_payload(payload_path)
    if not isinstance(body, dict):
        raise ValueError("finish payload must be an object")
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
    if not wr.is_dir() or not home.is_dir():
        raise ValueError("work_root and sandbox_home must exist")
    if not isinstance(target, str) or not re.fullmatch(r"[A-Za-z0-9_.@+/-]+", target) or ".." in target.split("/"):
        raise ValueError("invalid test target")
    tf = (wr / target).resolve()
    if not str(tf).startswith(str(wr) + os.sep) or not tf.is_file() or not target.endswith(".py"):
        raise ValueError("test target outside isolated work_root or not a .py test file")
    os.environ["HOME"] = str(home)
    os.environ["TMPDIR"] = str(home)
    _strip_credentials_env()
    os.chdir(wr)
    if str(wr) not in sys.path:
        sys.path.insert(0, str(wr))
    mod = target[:-3].replace("/", ".")
    buf = io.StringIO()
    outcome = {"ok": False, "exit_code": 2, "total": 0, "failed": 0, "errors": 0, "skipped": 0, "output_tail": ""}
    def _alarm(_signum, _frame):
        raise TimeoutError("test execution exceeded 20s")
    try:
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(20)
    except Exception:
        pass
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            suite = unittest.defaultTestLoader.loadTestsFromName(mod)
            res = unittest.TextTestRunner(stream=buf, verbosity=1).run(suite)
        outcome.update({"ok": res.wasSuccessful(), "exit_code": 0 if res.wasSuccessful() else 1,
                        "total": res.testsRun, "failed": len(res.failures), "errors": len(res.errors),
                        "skipped": len(res.skipped), "output_tail": buf.getvalue()[-1500:]})
    except Exception as e:
        outcome.update({"ok": False, "exit_code": 2, "output_tail": (buf.getvalue() + f"\n{type(e).__name__}: {e}")[-1500:]})
    finally:
        try:
            signal.alarm(0)
        except Exception:
            pass
    return outcome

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
            _print(cmd_run_test(argv[1], argv[2], argv[3])); return 0
        print(__doc__, file=sys.stderr)
        return 2
    except Exception as e:
        _print({"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
