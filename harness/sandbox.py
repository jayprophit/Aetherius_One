"""Logical in-process tool sandbox for approved plugin/MCP tools (NOT an OS sandbox).

Provides permission checks, input schema shape validation, output size limits and execution
accounting around allowlisted Python callables. Real isolation for untrusted code still requires a
separately qualified container/VM worker.
"""
import json, time

class SandboxError(Exception): pass

class ToolSandbox:
    def __init__(self, allowed_permissions=None, max_output_bytes=100000):
        self.allowed_permissions = set(allowed_permissions or ["read_file", "run_tests"])
        self.max_output_bytes = int(max_output_bytes)
        self.tools = {}
        self.audit = []
    def register(self, name, fn, permissions, input_schema=None, description=""):
        if not name or not callable(fn): raise SandboxError("name and callable required")
        perms = list(permissions or [])
        if not perms: raise SandboxError("tool must declare permissions (use ['none'] if none)")
        for p in perms:
            if p not in self.allowed_permissions:
                raise SandboxError("permission refused by sandbox: %s" % p)
        self.tools[name] = {"name": name, "fn": fn, "permissions": perms,
                            "input_schema": input_schema or {"type": "object"}, "description": description}
        return self.tools[name]
    def call(self, name, arguments=None):
        if name not in self.tools: raise SandboxError("unknown tool: %s" % name)
        t = self.tools[name]; args = arguments or {}
        if not isinstance(args, dict): raise SandboxError("arguments must be an object")
        schema = t["input_schema"] or {}
        required = schema.get("required") or []
        for r in required:
            if r not in args: raise SandboxError("missing required argument: %s" % r)
        started = time.time()
        try:
            result = t["fn"](args)
        except Exception as e:
            self.audit.append({"tool": name, "ok": False, "error": str(e), "at": time.time()})
            raise SandboxError("tool %s failed: %s" % (name, e))
        blob = result if isinstance(result, (bytes, bytearray)) else json.dumps(result, sort_keys=True, default=str).encode()
        if len(blob) > self.max_output_bytes:
            self.audit.append({"tool": name, "ok": False, "error": "output-limit", "at": time.time()})
            raise SandboxError("tool output exceeds max_output_bytes")
        self.audit.append({"tool": name, "ok": True, "ms": int((time.time()-started)*1000), "at": time.time()})
        return result
    def capabilities(self):
        return {"logical_tool_sandbox": True, "os_sandbox": False, "container_isolation": False,
                "note": "permission/schema/output checks only; untrusted execution requires qualified isolated worker"}
