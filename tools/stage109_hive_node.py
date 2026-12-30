#!/usr/bin/env python3
"""Stage 109B.2: independent Hive Mind node forwarding engineering.* capabilities
to the Ergynth engineering capability service.

Uses the Hive Mind repository's own federation node + HTTP transport (pinned
082d6d8c). Credentials arrive via environment only (node trust token, capability
service token); none are printed. A capability error envelope is returned as a
structured result rather than raising, so refusals (path escapes, permission
denials, invalid test argv) propagate as inspectable structured evidence.
"""
import hashlib
import json
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.request

HIVE_DIR = os.environ["STAGE109_HIVE_DIR"]
sys.path.insert(0, HIVE_DIR)
from federation.node import FederationNode  # noqa: E402
from federation.http_transport import NodeHTTPServer  # noqa: E402

CAPABILITIES = (
    "engineering.discover", "engineering.source_read", "engineering.test_discover",
    "engineering.plan", "engineering.work_package", "engineering.implement",
    "engineering.test_execute", "engineering.verify", "engineering.checkpoint",
)


def main():
    node_id = os.environ["STAGE109_NODE_ID"]
    project = os.environ.get("STAGE109_NODE_PROJECT", "Ergynth")
    state_file = os.environ["STAGE109_NODE_STATE"]
    node_token = os.environ["STAGE109_NODE_TOKEN"]
    port = int(os.environ.get("STAGE109_NODE_PORT", "0"))
    cap_url = os.environ.get("ERG_CAP_URL", "").rstrip("/")
    cap_token = os.environ.get("ERG_CAP_TOKEN", "")
    agent_id = os.environ.get("STAGE109_AGENT_ID", "hive-" + node_id)
    timeout = float(os.environ.get("STAGE109_CAP_TIMEOUT", "30"))
    node = FederationNode(node_id, project, list(CAPABILITIES), state_file=state_file)
    proxy_url = os.environ.get("STAGE109_PROXY_URL", "").rstrip("/")
    proxy_token = os.environ.get("STAGE109_PROXY_TOKEN", "")
    proxy_timeout = float(os.environ.get("STAGE109_PROXY_TIMEOUT", "35"))
    task_ctx = threading.local()

    # Capture the authoritative federation task id for the current request thread
    # (FederationNode calls handlers with the payload only; the task id is trusted
    # server-side state, never a caller-supplied payload field).
    original_execute_remote = node.execute_remote

    def execute_remote_with_context(task, tokens):
        task_ctx.task_id = str(task.get("task_id", "")) if isinstance(task, dict) else ""
        try:
            return original_execute_remote(task, tokens)
        finally:
            task_ctx.task_id = ""

    node.execute_remote = execute_remote_with_context

    def _transport_ids(capability):
        task_id = getattr(task_ctx, "task_id", "") or ""
        digest = hashlib.sha256((task_id + "|" + capability).encode("utf-8")).hexdigest()
        return "abcap-" + digest[:32], "corr-" + digest[:16]

    def _normalise(out, capability):
        if not isinstance(out, dict):
            out = {"ok": False, "capability": capability,
                   "error": {"code": "malformed_response", "message": "non-object capability response"}}
        out = dict(out)
        if isinstance(out.get("error"), str):
            out["error"] = {"code": out["error"], "message": str(out.get("message", ""))[:300]}
        if "ok" not in out:
            out["ok"] = not bool(out.get("error"))
        out["source_runtime"] = "Ergynth"
        out["protocol_version"] = "ergynth.engineering-capability/v1"
        return out

    def make_proxy_handler(capability):
        def handler(payload):
            payload = payload if isinstance(payload, dict) else {}
            idempotency_key, correlation_id = _transport_ids(capability)
            body = json.dumps({"payload": payload, "task_id": str(payload.get("task_id", "")),
                               "idempotency_key": idempotency_key, "correlation_id": correlation_id,
                               "agent_id": agent_id}).encode("utf-8")
            request = urllib.request.Request(
                proxy_url + "/v1/capability/" + capability, data=body, method="POST",
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + proxy_token,
                         "X-Correlation-Id": correlation_id})
            try:
                with urllib.request.urlopen(request, timeout=proxy_timeout) as response:
                    out = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                try:
                    out = json.loads(exc.read().decode("utf-8"))
                except Exception:
                    out = {"ok": False, "error": {"code": "proxy_http_%d" % exc.code,
                                                  "message": "capability proxy error"}}
            except Exception as exc:  # proxy unreachable/timeout: NO silent direct fallback
                return {"ok": False, "capability": capability, "transport": "agent_bridge_proxy",
                        "error": {"code": "proxy_unreachable", "message": type(exc).__name__}}
            out = _normalise(out, capability)
            out["transport"] = {"route": "agent_bridge_proxy", "capability_proxy": "agent-bridge.capability-proxy/v1",
                                "correlation_id": correlation_id, "idempotency_key": idempotency_key}
            return out
        return handler

    def make_handler(capability):
        def handler(payload):
            payload = payload if isinstance(payload, dict) else {}
            body = json.dumps({"payload": payload,
                               "task_id": str(payload.get("task_id", "")),
                               "agent_id": agent_id}).encode("utf-8")
            request = urllib.request.Request(
                cap_url + "/capability/" + capability, data=body, method="POST",
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + cap_token})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    out = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                try:
                    out = json.loads(exc.read().decode("utf-8"))
                except Exception:
                    out = {"ok": False, "capability": capability,
                           "error": {"code": "http_%d" % exc.code, "message": "capability service error"}}
            except Exception as exc:  # unreachable / timeout / malformed
                return {"ok": False, "capability": capability,
                        "error": {"code": "service_unreachable", "message": type(exc).__name__}}
            out = _normalise(out, capability)
            out["transport"] = {"route": "direct", "capability_service": "ergynth.engineering-capability/v1"}
            return out
        return handler

    if proxy_url and not proxy_token:
        raise SystemExit("STAGE109_PROXY_URL set without STAGE109_PROXY_TOKEN")
    if not proxy_url and not cap_url:
        raise SystemExit("either STAGE109_PROXY_URL (Agent-Bridge route) or ERG_CAP_URL (direct route) required")
    builder = make_proxy_handler if proxy_url else make_handler
    for capability in CAPABILITIES:
        node.register_handler(capability, builder(capability))
    server = NodeHTTPServer(node, {node_token}, port=port).start()
    print("READY %d %s" % (server.port, server.endpoint), flush=True)
    stop = False

    def _stop(*_args):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        while not stop:
            time.sleep(0.1)
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
