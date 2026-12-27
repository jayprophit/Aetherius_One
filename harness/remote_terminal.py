"""Stage 69 remote terminal client helpers for the isolated GitHub Actions runner.

Commands are encoded as base64 and passed through workflow_dispatch inputs; the
workflow validates size/timeout, runs the command inside a Docker container with
``--network none``, CPU/memory/PID limits, read-only root and only a writable
``/work`` mount, and uploads a result artifact. No provider/repository
credentials are passed into the container.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

MAX_COMMAND_BYTES = 10_000
MAX_TIMEOUT = 120
WORKFLOW = ".github/workflows/remote-terminal.yml"


class RemoteTerminalError(ValueError):
    pass


def encode_command(command: str, timeout_seconds: int = 30) -> dict:
    if not isinstance(command, str) or not command.strip():
        raise RemoteTerminalError("command must be a non-empty string")
    raw = command.encode("utf-8")
    if len(raw) > MAX_COMMAND_BYTES:
        raise RemoteTerminalError(f"command exceeds {MAX_COMMAND_BYTES} bytes")
    if not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool) or not (1 <= timeout_seconds <= MAX_TIMEOUT):
        raise RemoteTerminalError("timeout_seconds must be 1..120")
    return {"command_b64": base64.b64encode(raw).decode("ascii"), "timeout_seconds": str(timeout_seconds)}


def dispatch_payload(ref: str, command: str, timeout_seconds: int = 30) -> dict:
    if not isinstance(ref, str) or not ref:
        raise RemoteTerminalError("ref required")
    return {"ref": ref, "inputs": encode_command(command, timeout_seconds)}


def parse_result(result: dict) -> dict:
    if not isinstance(result, dict) or result.get("schema") != "aetherius.remote-terminal-result/v1":
        raise RemoteTerminalError("invalid remote terminal result schema")
    if not isinstance(result.get("exit_code"), int):
        raise RemoteTerminalError("exit_code must be int")
    iso = result.get("isolation") or {}
    required = {"container": True, "network": "none", "read_only_root": True, "credentials_passed": False}
    for k, v in required.items():
        if iso.get(k) != v:
            raise RemoteTerminalError(f"remote terminal isolation property not verified: {k}")
    return result


def load_result(file_path: str | Path) -> dict:
    return parse_result(json.loads(Path(file_path).read_text(encoding="utf-8")))
