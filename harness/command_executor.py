"""Isolated terminal/command execution backend abstraction (Stage 66).

On POSIX/Linux workers this runs bounded commands/background processes with a
sanitised environment (no provider/repo credentials), workspace-confined cwd,
output limits, timeout, process-group termination and optional resource limits.
On iOS, subprocess is unavailable by platform policy; callers receive an explicit
environment_unsupported result and should route to a qualified remote runner.
"""
from __future__ import annotations

import hashlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

CREDENTIAL_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH", "COOKIE",
                      "OPENCODE", "OPENROUTER", "GITHUB", "OPENAI", "ANTHROPIC", "AWS")


def sanitized_env(sandbox_home: str | None = None, extra: dict | None = None) -> dict:
    env = {}
    for k, v in os.environ.items():
        if any(m in k.upper() for m in CREDENTIAL_MARKERS):
            continue
        env[k] = v
    env["LC_ALL"] = "C"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if sandbox_home:
        Path(sandbox_home).mkdir(parents=True, exist_ok=True)
        os.chmod(sandbox_home, 0o700)
        env["HOME"] = sandbox_home
        env["TMPDIR"] = sandbox_home
    if extra:
        for k, v in extra.items():
            if any(m in str(k).upper() for m in CREDENTIAL_MARKERS):
                raise ValueError(f"refusing credential-like environment key: {k}")
            env[str(k)] = str(v)
    return env


def _apply_limits(max_cpu_seconds, max_memory_bytes, max_file_bytes):
    def _preexec():
        try:
            os.setsid()
        except Exception:
            pass
        try:
            import resource
            if max_cpu_seconds:
                resource.setrlimit(resource.RLIMIT_CPU, (int(max_cpu_seconds), int(max_cpu_seconds)))
            if max_memory_bytes:
                resource.setrlimit(resource.RLIMIT_AS, (int(max_memory_bytes), int(max_memory_bytes)))
            if max_file_bytes:
                resource.setrlimit(resource.RLIMIT_FSIZE, (int(max_file_bytes), int(max_file_bytes)))
        except Exception:
            pass
    return _preexec


def _platform_supported() -> tuple[bool, str]:
    if sys.platform == "ios":
        return False, "subprocess execution unavailable on iOS; route to qualified isolated remote runner"
    try:
        import subprocess as sp
        if not hasattr(sp, "Popen"):
            return False, "subprocess unsupported"
        return True, ""
    except Exception as e:
        return False, str(e)


def run_command(command, *, cwd, workspace_root, timeout=30, max_output_bytes=200_000,
                sandbox_home=None, extra_env=None, shell=False, max_cpu_seconds=None,
                max_memory_bytes=None, max_file_bytes=10_000_000) -> dict:
    root = Path(os.path.realpath(str(workspace_root)))
    workdir = Path(os.path.realpath(str(cwd)))
    try:
        workdir.relative_to(root)
    except ValueError:
        raise ValueError("cwd outside isolated workspace_root")
    if not workdir.is_dir():
        raise ValueError("cwd is not a directory")
    if not (isinstance(command, str) or isinstance(command, (list, tuple))):
        raise ValueError("command must be str or argv list")
    if timeout <= 0 or timeout > 3600:
        raise ValueError("timeout must be 1..3600 seconds")
    env = sanitized_env(sandbox_home, extra_env)
    ok_platform, reason = _platform_supported()
    if not ok_platform:
        return {"ok": False, "status": "environment_unsupported", "error": reason, "exit_code": None}
    started = time.time()
    try:
        proc = subprocess.Popen(
            command, cwd=str(workdir), env=env, shell=bool(shell and isinstance(command, str)),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            preexec_fn=_apply_limits(max_cpu_seconds, max_memory_bytes, max_file_bytes) if os.name == "posix" else None,
        )
    except Exception as e:
        return {"ok": False, "status": "spawn_failed", "error": str(e)[:300], "exit_code": None}
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        out, err = proc.communicate()
    code = proc.returncode
    def clip(b, label):
        b = b or b""
        truncated = len(b) > max_output_bytes
        data = b[:max_output_bytes]
        return data.decode("utf-8", "replace"), truncated, "sha256:" + hashlib.sha256(b).hexdigest()
    stdout, out_trunc, out_hash = clip(out, "stdout")
    stderr, err_trunc, err_hash = clip(err, "stderr")
    return {
        "ok": (not timed_out) and code == 0,
        "status": "timeout" if timed_out else ("exited" if code == 0 else "nonzero_exit"),
        "exit_code": code, "timed_out": timed_out,
        "stdout": stdout, "stderr": stderr,
        "stdout_truncated": out_trunc, "stderr_truncated": err_trunc,
        "stdout_sha256": out_hash, "stderr_sha256": err_hash,
        "duration_ms": int((time.time() - started) * 1000),
        "environment_credentials_present": False,
        "isolation": "posix-process-sanitized-env-no-namespace",
    }


class BackgroundProcess:
    def __init__(self, proc, env):
        self.proc = proc
        self.env = env

    @property
    def pid(self):
        return self.proc.pid

    def poll(self):
        return self.proc.poll()

    def send_signal(self, sig):
        if self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), sig)
            except Exception:
                self.proc.send_signal(sig)

    def terminate(self):
        self.send_signal(signal.SIGTERM)
        try:
            self.proc.wait(timeout=5)
        except Exception:
            self.send_signal(signal.SIGKILL)
            self.proc.wait(timeout=5)
        return self.proc.returncode


def start_background(command, *, cwd, workspace_root, sandbox_home=None, shell=False):
    ok_platform, reason = _platform_supported()
    if not ok_platform:
        return {"ok": False, "status": "environment_unsupported", "error": reason}
    root = Path(os.path.realpath(str(workspace_root)))
    workdir = Path(os.path.realpath(str(cwd)))
    try:
        workdir.relative_to(root)
    except ValueError:
        raise ValueError("cwd outside isolated workspace_root")
    env = sanitized_env(sandbox_home)
    proc = subprocess.Popen(command, cwd=str(workdir), env=env,
                            shell=bool(shell and isinstance(command, str)),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            preexec_fn=_apply_limits(None, None, None) if os.name == "posix" else None)
    return {"ok": True, "status": "started", "pid": proc.pid, "process": BackgroundProcess(proc, env)}
