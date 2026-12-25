"""Executor/verifier adapters for the Requirements Completion Engine.

PiHostExecutor records structured work packages in a durable inbox and supports an injected
Pi-host callback. The current Pi app does not expose an API for spawning additional model
sessions, so without a callback it returns an explicit blocked result instead of pretending to
execute autonomously.
"""
import json, os, time, uuid
from .store import JsonStore

class ExecutorBlocked(Exception): pass

class PiHostExecutor:
    def __init__(self, state_root, host_callback=None, execution_kind="pi-host-callback"):
        self.state_root = os.path.abspath(state_root); self.host_callback = host_callback
        self.execution_kind = execution_kind; self.store = JsonStore(state_root)
    def __call__(self, rec, pkg):
        rid = rec.get("requirement_id")
        job = {"id": "hostjob-" + uuid.uuid4().hex[:12], "requirement_id": rid, "name": rec.get("name"),
               "work_package": pkg, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "state": "pending-host-execution"}
        inbox = self.store.read("pi_host_inbox", {"schema": "pi-host-inbox/v1", "jobs": {}})
        inbox.setdefault("jobs", {})[job["id"]] = job; self.store.write("pi_host_inbox", inbox)
        if not callable(self.host_callback):
            raise ExecutorBlocked("Pi host has no autonomous spawn API; work package %s queued for explicit host execution" % job["id"])
        out = self.host_callback(rec, pkg)
        if not isinstance(out, dict) or not out.get("ok"):
            raise ExecutorBlocked("Pi host callback failed: %s" % (out.get("error") if isinstance(out, dict) else "invalid result"))
        out = dict(out); out.setdefault("simulated", self.execution_kind == "simulated-fixture")
        job["state"] = "completed"; inbox["jobs"][job["id"]] = job; self.store.write("pi_host_inbox", inbox)
        return out

class IndependentVerifier:
    """Requires a separate verifier callback/identity and checks minimum evidence integrity."""
    def __init__(self, verifier_id, verifier_callback=None):
        if not verifier_id: raise ExecutorBlocked("verifier identity required")
        self.verifier_id = verifier_id; self.verifier_callback = verifier_callback
    def __call__(self, rec, execution):
        if not callable(self.verifier_callback):
            return {"verdict": "FAIL", "verifier": self.verifier_id, "error": "independent verifier callback unavailable; awaiting verification"}
        tests = execution.get("tests") or []
        artifacts = execution.get("artifacts") or []
        if not tests or not all(isinstance(t, dict) and t.get("ok") is True for t in tests):
            return {"verdict": "FAIL", "verifier": self.verifier_id, "error": "test evidence missing or failing"}
        if not artifacts:
            return {"verdict": "FAIL", "verifier": self.verifier_id, "error": "artifact evidence missing"}
        vr = self.verifier_callback(rec, execution)
        if not isinstance(vr, dict): return {"verdict": "FAIL", "verifier": self.verifier_id, "error": "malformed verifier result"}
        vr = dict(vr); vr.setdefault("verifier", self.verifier_id)
        return vr
