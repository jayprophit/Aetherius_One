"""Logical in-process sandbox for trusted, explicitly registered tool callables.

Permissions are checked at registration and immediately before dispatch.
Schema validation is a small supported JSON shape subset; other schemas fail
closed. It is NOT OS isolation, process/CPU/memory limits or a malicious-code
sandbox. Untrusted code requires the existing qualified isolated worker.
"""
import copy
import json
import math
import re
import time


class SandboxError(Exception):
    pass


PERMISSION_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
FORBIDDEN = {"all", "unrestricted", "root", "admin", "superuser", "sudo", "capability.admin"}
SCHEMA_KEYS = {"type", "required", "properties", "additionalProperties", "title", "description"}
TYPES = {"string", "integer", "number", "boolean", "object", "array", "null"}


def _permission_list(values):
    return (isinstance(values, (list, tuple, set, frozenset))
            and all(isinstance(x, str) and PERMISSION_RE.fullmatch(x) and x not in FORBIDDEN for x in values))


def _shape(schema):
    if schema is None:
        schema = {"type": "object"}
    if not isinstance(schema, dict) or set(schema) - SCHEMA_KEYS or schema.get("type", "object") != "object":
        raise SandboxError("unsupported input schema (object shapes only)")
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    if (not isinstance(required, list) or not all(isinstance(x, str) and x for x in required)
            or len(set(required)) != len(required) or not isinstance(properties, dict)
            or type(schema.get("additionalProperties", True)) is not bool):
        raise SandboxError("invalid required/properties/additionalProperties schema")
    for name, prop in properties.items():
        if (not isinstance(name, str) or not name or not isinstance(prop, dict)
                or set(prop) - {"type", "description", "title"}
                or not isinstance(prop.get("type"), str) or prop["type"] not in TYPES):
            raise SandboxError("unsupported property schema")
    if schema.get("additionalProperties") is False and not set(required) <= set(properties):
        raise SandboxError("closed schema requires properties for each required field")
    if any(not isinstance(schema[k], str) for k in ("title", "description") if k in schema):
        raise SandboxError("invalid schema annotation")
    return copy.deepcopy(schema)


def _matches(value, kind):
    if kind == "integer": return type(value) is int
    if kind == "number": return type(value) is int or (type(value) is float and math.isfinite(value))
    if kind == "boolean": return type(value) is bool
    if kind == "string": return isinstance(value, str)
    if kind == "array": return isinstance(value, list)
    if kind == "object": return isinstance(value, dict)
    return value is None


class ToolSandbox:
    def __init__(self, allowed_permissions=None, max_output_bytes=100000):
        permissions = ["read_file", "run_tests"] if allowed_permissions is None else allowed_permissions
        if not _permission_list(permissions):
            raise SandboxError("invalid allowed permissions")
        if type(max_output_bytes) is not int or max_output_bytes <= 0:
            raise SandboxError("positive integer max_output_bytes required")
        self.allowed_permissions = set(permissions)
        self.max_output_bytes = max_output_bytes
        self._tools = {}
        self.audit = []

    @property
    def tools(self):
        """Detached catalogue metadata, not access to registered callables."""
        return {name: self._metadata(t) for name, t in self._tools.items()}

    @staticmethod
    def _metadata(tool):
        return copy.deepcopy({k: v for k, v in tool.items() if k != "fn"})

    def register(self, name, fn, permissions, input_schema=None, description=""):
        if not isinstance(name, str) or not name or not callable(fn) or name in self._tools:
            raise SandboxError("unique name and callable required")
        if not _permission_list(permissions) or not permissions:
            raise SandboxError("tool must explicitly declare valid permissions")
        perms = tuple(permissions)
        if len(set(perms)) != len(perms) or ("none" in perms and len(perms) != 1):
            raise SandboxError("ambiguous tool permissions")
        if not _permission_list(self.allowed_permissions) or not set(perms) <= set(self.allowed_permissions):
            raise SandboxError("permission refused by sandbox")
        if not isinstance(description, str):
            raise SandboxError("description must be a string")
        t = {"name": name, "fn": fn, "permissions": perms,
             "input_schema": _shape(input_schema), "description": description}
        self._tools[name] = t
        return self._metadata(t)

    def call(self, name, arguments=None):
        if not isinstance(name, str) or name not in self._tools:
            raise SandboxError("unknown tool")
        t = self._tools[name]
        if not _permission_list(self.allowed_permissions) or not set(t["permissions"]) <= set(self.allowed_permissions):
            self.audit.append({"tool": name, "ok": False, "error": "permission-revoked", "at": time.time()})
            raise SandboxError("permission refused at dispatch")
        args = {} if arguments is None else arguments
        if not isinstance(args, dict) or not all(isinstance(k, str) for k in args):
            raise SandboxError("arguments must be an object")
        try:
            args = json.loads(json.dumps(args, sort_keys=True, allow_nan=False))
        except (ValueError, TypeError, UnicodeError) as exc:
            raise SandboxError("arguments must be finite JSON") from exc
        schema = t["input_schema"]
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        if any(r not in args for r in required):
            raise SandboxError("missing required argument")
        if schema.get("additionalProperties") is False and set(args) - set(properties):
            raise SandboxError("unexpected argument")
        if any(k in properties and not _matches(v, properties[k]["type"]) for k, v in args.items()):
            raise SandboxError("argument type mismatch")
        started = time.monotonic()
        try:
            result = t["fn"](args)
        except Exception:
            self.audit.append({"tool": name, "ok": False, "error": "callable-error", "at": time.time()})
            raise SandboxError("registered callable failed") from None
        try:
            blob = result if isinstance(result, (bytes, bytearray)) else json.dumps(result, sort_keys=True, allow_nan=False).encode()
        except (TypeError, ValueError, UnicodeError):
            self.audit.append({"tool": name, "ok": False, "error": "invalid-output", "at": time.time()})
            raise SandboxError("tool output must be finite JSON or bytes") from None
        if len(blob) > self.max_output_bytes:
            self.audit.append({"tool": name, "ok": False, "error": "output-limit", "at": time.time()})
            raise SandboxError("tool output exceeds max_output_bytes")
        self.audit.append({"tool": name, "ok": True, "ms": int((time.monotonic()-started)*1000), "at": time.time()})
        return result

    def capabilities(self):
        return {"logical_tool_sandbox": True, "os_sandbox": False, "container_isolation": False,
                "note": "permission/schema/output checks only; untrusted execution requires qualified isolated worker"}
