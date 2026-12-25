"""Capability-aware execution routing and dispatch boundary (WPK-C / EXE-001).

Capabilities are probed, not assumed.  Route selection is deliberately distinct from
actual dispatch: a remote route is blocked unless an authorised worker proof and a
callable dispatch adapter are supplied, and dispatch must return revision-bound
evidence.  Unsupported capability is never converted into a pass.
"""
import os
import platform
import socket
import subprocess
import sys
import tempfile

CAPABILITY_SCHEMA = "platform-capabilities/v1"
ROUTE_SCHEMA = "execution-route/v1"
DISPATCH_SCHEMA = "execution-dispatch/v1"
WORKER_PROOF_SCHEMA = "authorized-worker/v1"


def _probe_filesystem():
    try:
        with tempfile.TemporaryDirectory(prefix="pi-cap-probe-") as td:
            p = os.path.join(td, "probe.txt")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("ok")
            with open(p, encoding="utf-8") as fh:
                return fh.read() == "ok"
    except OSError:
        return False


def _probe_socket():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM):
            return True
    except OSError:
        return False


def _probe_subprocess():
    try:
        p = subprocess.run([sys.executable, "-c", "pass"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5)
        return p.returncode == 0
    except (OSError, ValueError, Exception):
        return False


def _default_probes():
    return {"filesystem": _probe_filesystem(), "network_socket": _probe_socket(),
            "subprocess": _probe_subprocess(), "native_execution": False}


def validate_worker_proof(record):
    if not isinstance(record, dict):
        return {"ok": False, "reasons": ["worker proof must be an object"]}
    reasons = []
    if record.get("schema") != WORKER_PROOF_SCHEMA:
        reasons.append("worker proof schema must be %s" % WORKER_PROOF_SCHEMA)
    for key in ("worker_id", "provider", "authorization_id"):
        if not isinstance(record.get(key), str) or not record.get(key).strip():
            reasons.append("worker proof missing %s" % key)
    if record.get("authorized") is not True:
        reasons.append("worker authorization is not true")
    if record.get("simulated") is True or record.get("mocked") is True:
        reasons.append("simulated/mocked worker is not authorised")
    ev = record.get("authorization_evidence")
    if not isinstance(ev, str) or len(ev) != 71 or not ev.startswith("sha256:") or any(
            c not in "0123456789abcdef" for c in ev[7:]):
        reasons.append("worker proof requires sha256 authorization_evidence")
    if not isinstance(record.get("available"), bool):
        reasons.append("worker proof requires probed availability boolean")
    return {"ok": not reasons, "reasons": reasons}


def discover_capabilities(system=None, sys_platform=None, machine=None, environ=None,
                          probes=None, worker_proofs=None):
    env = os.environ if environ is None else environ
    system = platform.system() if system is None else system
    sys_platform = sys.platform if sys_platform is None else sys_platform
    machine = platform.machine() if machine is None else machine
    probe = _default_probes() if probes is None else dict(probes)
    fs_probe = probe.get("filesystem") is True
    socket_probe = probe.get("network_socket") is True
    subprocess_probe = probe.get("subprocess") is True
    native_probe = probe.get("native_execution") is True
    ios_restricted = sys_platform == "ios" or system in ("iOS", "iPadOS")
    configured = sorted(set(x for x in [
        (env.get("PI_AGENT_LINUX_WORKER") or "").strip() or None,
        "github-actions" if env.get("GITHUB_ACTIONS", "").lower() == "true" else None,
        "github-codespaces" if env.get("CODESPACES", "").lower() == "true" else None,
    ] if x))
    validated = []
    for rec in worker_proofs or []:
        check = validate_worker_proof(rec)
        if check["ok"] and rec.get("available") is True:
            validated.append({"worker_id": rec["worker_id"], "provider": rec["provider"],
                              "authorization_id": rec["authorization_id"]})
    validated_ids = {w["worker_id"] for w in validated}
    return {
        "schema": CAPABILITY_SCHEMA,
        "system": system,
        "sys_platform": sys_platform,
        "machine": machine,
        "in_process_python": True,
        "filesystem_access": fs_probe,
        "network_socket": socket_probe,
        "network_access": bool(socket_probe),  # socket probe only; remote connectivity still requires dispatch
        "subprocess": bool(subprocess_probe and not ios_restricted),
        "native_execution": bool(native_probe and not ios_restricted),
        "ios_restricted": bool(ios_restricted),
        "configured_workers": configured,
        "authorized_workers": validated,
        "unverified_configured_workers": sorted(set(configured) - validated_ids),
        "probe_source": "runtime-probes",
    }


def route_execution(requirement, capabilities=None, environ=None):
    caps = discover_capabilities(environ=environ) if capabilities is None else capabilities
    if not isinstance(requirement, str) or not requirement:
        return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
                "reason": "invalid execution requirement"}
    if requirement in ("in_process", "python-in-process", "unit-in-process"):
        if caps.get("in_process_python") is True:
            return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "routed",
                    "route": "local-in-process", "supported": True, "requires_dispatch": True}
        return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
                "supported": False, "reason": "in-process Python unavailable"}
    if requirement in ("subprocess", "subprocess-tests", "platform-qualification"):
        if caps.get("subprocess") is True:
            return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "routed",
                    "route": "local-subprocess", "supported": True, "requires_dispatch": True}
        workers = [w for w in caps.get("authorized_workers", []) if w.get("worker_id")]
        if workers:
            return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "routed",
                    "route": "remote-linux-worker", "worker": workers[0]["worker_id"],
                    "worker_proof": workers[0], "supported": True, "local_supported": False,
                    "requires_dispatch": True,
                    "reason": "subprocess probe unavailable locally; validated remote worker selected"}
        return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
                "supported": False,
                "reason": "subprocess probe failed and no validated available remote worker proof"}
    if requirement in ("native-execution", "native-graphical", "kernel", "hardware"):
        if requirement == "native-execution" and caps.get("native_execution") is True:
            return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "routed",
                    "route": "local-native", "supported": True, "requires_dispatch": True}
        return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
                "supported": False, "reason": "authorised native target probe unavailable"}
    if requirement in ("network", "remote-worker", "linux-worker"):
        workers = [w for w in caps.get("authorized_workers", []) if w.get("worker_id")]
        if caps.get("network_socket") is True and workers:
            return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "routed",
                    "route": "remote-linux-worker", "worker": workers[0]["worker_id"],
                    "worker_proof": workers[0], "supported": True, "requires_dispatch": True}
        return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
                "supported": False, "reason": "socket probe or validated worker proof unavailable"}
    return {"schema": ROUTE_SCHEMA, "requirement": requirement, "status": "blocked",
            "supported": False, "reason": "unknown execution requirement"}


def dispatch_route(route, adapter=None, context=None):
    """Dispatch a routed requirement, requiring adapter and revision-bound evidence."""
    if not isinstance(route, dict) or route.get("schema") != ROUTE_SCHEMA:
        return {"schema": DISPATCH_SCHEMA, "status": "blocked", "reason": "invalid route record"}
    if route.get("status") != "routed":
        return {"schema": DISPATCH_SCHEMA, "status": "blocked", "reason": route.get("reason", "route blocked")}
    if not callable(adapter):
        return {"schema": DISPATCH_SCHEMA, "status": "blocked",
                "reason": "route selected but no dispatch adapter is configured",
                "route": route.get("route")}
    try:
        out = adapter(dict(route), dict(context or {}))
    except Exception as exc:
        return {"schema": DISPATCH_SCHEMA, "status": "failed",
                "reason": "dispatch adapter raised %s" % exc.__class__.__name__}
    if not isinstance(out, dict):
        return {"schema": DISPATCH_SCHEMA, "status": "failed", "reason": "dispatch adapter returned malformed result"}
    if out.get("cancelled") is True:
        return {"schema": DISPATCH_SCHEMA, "status": "cancelled", "route": route.get("route"),
                "evidence": out.get("evidence")}
    rev = out.get("execution_revision")
    if not isinstance(rev, str) or len(rev) != 40 or any(c not in "0123456789abcdef" for c in rev):
        return {"schema": DISPATCH_SCHEMA, "status": "failed", "reason": "dispatch evidence missing execution_revision"}
    evidence = out.get("evidence")
    if not isinstance(evidence, dict) or not evidence.get("log_sha256"):
        return {"schema": DISPATCH_SCHEMA, "status": "failed", "reason": "dispatch evidence missing log digest"}
    if out.get("ok") is True:
        return {"schema": DISPATCH_SCHEMA, "status": "completed", "route": route.get("route"),
                "worker": route.get("worker"), "execution_revision": rev, "evidence": evidence}
    return {"schema": DISPATCH_SCHEMA, "status": "failed", "route": route.get("route"),
            "execution_revision": rev, "evidence": evidence, "reason": out.get("error", "adapter reported failure")}
