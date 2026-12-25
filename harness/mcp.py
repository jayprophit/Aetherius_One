"""Minimal Model Context Protocol (MCP) / tool interoperability contracts (no execution).

Clean-room validation of JSON-RPC 2.0 MCP messages and conversion of MCP `tools/list`
descriptors into the safe Aetherius plugin manifest format. Inspired by public MCP SDK/server
and inspector forks; this module never starts a transport, executes a tool or calls the network.
"""
import json, re

MCP_PROTOCOL_VERSION = "2025-03-26"
ALLOWED_METHODS = {"initialize", "notifications/initialized", "tools/list", "tools/call", "ping"}

class MCPError(Exception):
    pass

def validate_message(msg):
    """Validate one JSON-RPC 2.0 request/notification/response envelope."""
    reasons = []
    if not isinstance(msg, dict):
        return {"ok": False, "reasons": ["message must be an object"]}
    if msg.get("jsonrpc") != "2.0":
        reasons.append("jsonrpc must be '2.0'")
    has_method = "method" in msg
    has_result = "result" in msg or "error" in msg
    if has_method and has_result:
        reasons.append("message cannot contain both method and result/error")
    if not has_method and not has_result:
        reasons.append("message requires method or result/error")
    if "id" in msg and not isinstance(msg["id"], (str, int)) and msg["id"] is not None:
        reasons.append("id must be string, integer or null")
    if has_method:
        if not isinstance(msg.get("method"), str) or not msg["method"]:
            reasons.append("method must be a non-empty string")
        elif msg["method"] not in ALLOWED_METHODS:
            reasons.append("method not allowlisted: %s" % msg["method"])
        if "params" in msg and not isinstance(msg["params"], (dict, list)):
            reasons.append("params must be object or list")
    if "error" in msg:
        err = msg["error"]
        if not isinstance(err, dict) or not isinstance(err.get("code"), int) or not isinstance(err.get("message"), str):
            reasons.append("malformed JSON-RPC error object")
    return {"ok": not reasons, "reasons": reasons}

def tool_descriptors_from_mcp(tools):
    """Convert MCP tools/list entries ({name, description, inputSchema}) to safe tool dicts."""
    if not isinstance(tools, list) or not tools:
        raise MCPError("tools must be a non-empty list")
    out = []
    seen = set()
    for t in tools:
        if not isinstance(t, dict):
            raise MCPError("tool descriptor must be an object")
        name = t.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,63}", name):
            raise MCPError("invalid MCP tool name: %r" % (name,))
        if name in seen:
            raise MCPError("duplicate MCP tool: %s" % name)
        seen.add(name)
        desc = t.get("description")
        if not isinstance(desc, str) or not desc.strip():
            raise MCPError("MCP tool %s requires description" % name)
        schema = t.get("inputSchema")
        if not isinstance(schema, dict):
            raise MCPError("MCP tool %s inputSchema must be an object" % name)
        out.append({"name": name, "description": desc.strip()[:1024], "input_schema": schema})
    return out

def build_plugin_manifest(server_name, version, transport, tools, permissions=None,
                          entrypoint=None, sandbox_required=True, description=None):
    """Build a plugin-manifest/v1 compatible manifest from MCP tool descriptors."""
    from .plugins import validate_manifest, PLUGIN_SCHEMA
    manifest = {"schema": PLUGIN_SCHEMA, "name": server_name, "version": version,
                "description": description or ("MCP tools exposed by %s" % server_name),
                "transport": transport, "permissions": list(permissions or ["none"]),
                "sandbox_required": bool(sandbox_required),
                "tools": tool_descriptors_from_mcp(tools)}
    if entrypoint is not None:
        manifest["entrypoint"] = entrypoint
    v = validate_manifest(manifest)
    if not v["ok"]:
        raise MCPError("invalid MCP plugin manifest: " + "; ".join(v["reasons"]))
    return manifest

def validate_tool_call(msg):
    """Validate a tools/call request shape without executing it."""
    v = validate_message(msg)
    if not v["ok"]:
        return v
    if msg.get("method") != "tools/call":
        return {"ok": False, "reasons": ["method must be tools/call"]}
    params = msg.get("params") or {}
    if not isinstance(params, dict) or not isinstance(params.get("name"), str) or not isinstance(params.get("arguments", {}), dict):
        return {"ok": False, "reasons": ["tools/call params require name string and arguments object"]}
    return {"ok": True, "reasons": []}

def capabilities():
    return {"mcp_contract_validation": True, "mcp_transport_execution": False,
            "mcp_client": False, "mcp_server": False,
            "note": "message/manifest contracts only; transport execution requires sandbox + owner approval"}
