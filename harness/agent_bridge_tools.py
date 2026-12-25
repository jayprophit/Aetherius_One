"""Engineering tool boundary adapter: WorkspaceTools + ToolSandbox + canonical authority audit.

Routes tool calls through ToolSandbox permission/schema checks and checks canonical emergency stop
via RequirementsAuthority when provided. This is the local tool boundary; full AgentBridge worker
job dispatch remains separate and approval-controlled.
"""
import os, time, uuid
from .engineering_tools import WorkspaceTools
from .store import JsonStore

class ToolBridgeError(Exception): pass

class EngineeringToolBridge:
    def __init__(self, workspace_root, state_root=None, authority=None, test_runner=None,
                 trust_policy=None, authorised_by=None, authenticator=None):
        self.workspace_root = os.path.abspath(workspace_root)
        self.state_root = os.path.abspath(state_root) if state_root else None
        self.authority = authority
        self.tools = WorkspaceTools(self.workspace_root, test_runner=test_runner,
                                    trust_policy=trust_policy, authorised_by=authorised_by,
                                    authenticator=authenticator)
        self.sandbox = self.tools.sandbox()
        self.store = JsonStore(self.state_root) if self.state_root else None
        self.audit = []
    def _save_audit(self, event):
        self.audit = (self.audit + [event])[-200:]
        if self.store is not None:
            d = self.store.read("engineering_tool_audit", {"schema": "engineering-tool-audit/v1", "events": []})
            d["events"] = (d.get("events") or [])[-500:] + [event]
            self.store.write("engineering_tool_audit", d)
    def call(self, tool, arguments=None):
        if self.authority is not None:
            self.authority.check_emergency_stop()
        started = time.time(); eid = "tool-" + uuid.uuid4().hex[:10]
        try:
            result = self.sandbox.call(tool, arguments or {})
            self._save_audit({"id": eid, "tool": tool, "ok": True, "ms": int((time.time()-started)*1000), "at": time.time()})
            return result
        except Exception as e:
            self._save_audit({"id": eid, "tool": tool, "ok": False, "error": str(e)[:200], "at": time.time()})
            raise
