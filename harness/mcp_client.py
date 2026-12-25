"""Safe MCP HTTP JSON-RPC client contract with injected transport (no live network by default).

Endpoint policy: HTTPS only, public host only (reuses web.host_blocked SSRF guard). Live transport
requires an owner-configured callback; tests use a mocked transport. Tool calls can be routed
through ToolSandbox so permissions and output limits apply.
"""
import json, urllib.parse
from . import mcp
from .web import host_blocked

class MCPClientError(Exception): pass

_SECRET_RX = [
    __import__("re").compile(r"sk-[A-Za-z0-9_-]{8,}"),
    __import__("re").compile(r"(?:gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{20,})"),
    __import__("re").compile(r"AKIA[0-9A-Z]{16}"),
    __import__("re").compile(r"(?i)Bearer\s+[A-Za-z0-9._~+/-]{8,}"),
]
def _redact(text):
    out = str(text)
    for rx in _SECRET_RX:
        out = rx.sub("[REDACTED]", out)
    return out

class MCPHttpClient:
    def __init__(self, endpoint, transport=None, max_response_bytes=200000, sandbox=None, timeout=15):
        self.endpoint = endpoint; self.transport = transport
        self.max_response_bytes = int(max_response_bytes); self.sandbox = sandbox; self.timeout = timeout
        self._next_id = 1
        u = urllib.parse.urlparse(endpoint or "")
        if u.scheme != "https" or not u.hostname:
            raise MCPClientError("MCP endpoint must be https")
        if u.username is not None or u.password is not None:
            raise MCPClientError("embedded credentials in MCP endpoint are refused")
        if host_blocked(endpoint):
            raise MCPClientError("MCP endpoint host blocked by SSRF policy: %s" % u.hostname)
    def _request(self, method, params=None):
        msg = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None: msg["params"] = params
        self._next_id += 1
        v = mcp.validate_message(msg)
        if not v["ok"]: raise MCPClientError("invalid MCP request: " + "; ".join(v["reasons"]))
        if not callable(self.transport):
            raise MCPClientError("MCP transport not configured; live MCP execution disabled")
        body = json.dumps(msg, sort_keys=True).encode("utf-8")
        try:
            res = self.transport(self.endpoint, {"Content-Type": "application/json", "Accept": "application/json"}, body, self.timeout)
        except Exception as e:
            raise MCPClientError("MCP transport failed: %s" % e)
        if not isinstance(res, tuple) or len(res) < 2:
            raise MCPClientError("MCP transport must return (status, body)")
        status, raw = res[0], res[1]
        if not (200 <= int(status) < 300): raise MCPClientError("MCP HTTP status %s" % status)
        if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
        if len(str(raw).encode("utf-8")) > self.max_response_bytes: raise MCPClientError("MCP response exceeds max_response_bytes")
        try: resp = json.loads(raw)
        except Exception as e: raise MCPClientError("invalid MCP JSON response: %s" % e)
        if not isinstance(resp, dict) or resp.get("jsonrpc") != "2.0" or ("result" not in resp and "error" not in resp):
            raise MCPClientError("malformed MCP response envelope")
        if resp.get("id") != msg["id"]:
            raise MCPClientError("MCP response id does not match request")
        if "error" in resp:
            err = resp.get("error")
            if not isinstance(err, dict) or not isinstance(err.get("message"), str):
                raise MCPClientError("malformed MCP error object")
            raise MCPClientError("MCP error: %s" % _redact(err.get("message"))[:300])
        return resp.get("result")
    def initialize(self, client_name="aetherius", version="0.2.0"):
        return self._request("initialize", {"protocolVersion": mcp.MCP_PROTOCOL_VERSION,
                                            "capabilities": {}, "clientInfo": {"name": client_name, "version": version}})
    def tools_list_raw(self):
        res = self._request("tools/list", {})
        tools = res.get("tools") if isinstance(res, dict) else None
        if not isinstance(tools, list):
            raise MCPClientError("tools/list result missing tools list")
        return tools

    def tools_list(self):
        return mcp.tool_descriptors_from_mcp(self.tools_list_raw())
    def call_tool(self, name, arguments=None):
        msg = {"jsonrpc": "2.0", "id": self._next_id, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}}
        v = mcp.validate_tool_call(msg)
        if not v["ok"]: raise MCPClientError("invalid tools/call: " + "; ".join(v["reasons"]))
        if self.sandbox is not None:
            return self.sandbox.call(name, arguments or {})
        raise MCPClientError("tool execution requires ToolSandbox policy")

    def call_tool_transport(self, name, arguments=None):
        """Transport-only MCP tools/call; intended ONLY for callers inside ToolBoundary/Agent Bridge.
        The security boundary must verify manifest, policy, approval and isolation before invoking this."""
        msg = {"jsonrpc": "2.0", "id": self._next_id, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}}
        v = mcp.validate_tool_call(msg)
        if not v["ok"]: raise MCPClientError("invalid tools/call: " + "; ".join(v["reasons"]))
        if not callable(self.transport):
            raise MCPClientError("MCP transport not configured; live MCP execution disabled")
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})
