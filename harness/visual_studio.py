"""Universal visual development foundation for Aetherius ONE (VS-F001..VS-F021/024 remediation).

Executable vertical slice integrated with the migrated authoritative services:
* ToolBoundary atomic tool execution (per-node request records, output limits, audit);
* BudgetService reservations/settlement for non-zero block cost (default budget zero);
* Policy fail-closed decisions and owner Approvals with exact graph/node/parameter bindings;
* boundary identity verification callback (production must supply IdentityStore-backed verifier);
* race-resistant workspace file operations via directory file descriptors and atomic replace;
* durable visual execution receipts/checkpoints via JsonExecutionStore.

Unsupported source is preserved as non-executable custom code; untrusted executable plugins are
refused unless explicitly owner-reviewed with a matching provenance digest. Independent
qualification remains outstanding; tests are implementer self-tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
import copy
import hashlib
import json
import math
import os
import re
import secrets
import time

try:
    from . import tool_boundary as tb
    from .approvals import Approvals, ApprovalError
    from .budgets import BudgetService, BudgetError
    from .policy import Policy
    from .storage import JsonExecutionStore
    from .store import JsonStore
except ImportError:  # direct test import
    import tool_boundary as tb
    from approvals import Approvals, ApprovalError
    from budgets import BudgetService, BudgetError
    from policy import Policy
    from storage import JsonExecutionStore
    from store import JsonStore

GRAPH_SCHEMA = "aetherius-visual-graph/v1"
REGISTRY_SCHEMA = "aetherius-block-registry/v1"
PROJECT_STORE_SCHEMA = "aetherius-visual-projects/v1"
EXECUTION_LEDGER_SCHEMA = "aetherius-visual-executions/v1"

DEV_MODES = frozenset({
    "no_code", "low_code", "full_code", "touch_first", "gesture", "voice",
    "ai_assisted", "autonomous_ai", "hybrid", "spatial",
})
CONNECTION_TYPES = frozenset({
    "data", "execution", "condition", "feedback", "ai_delegation", "security", "physical",
})
DATA_TYPES = frozenset({
    "any", "number", "integer", "boolean", "text", "json", "list", "execution",
    "path", "binary", "ternary", "quantum", "permission", "approval", "event",
    "physical", "energy", "material", "error",
})
BLOCK_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
NODE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PERMISSION_RE = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")
APPROVAL_ID_RE = re.compile(r"^APR-[A-Za-z0-9-]{1,48}$")
MAX_FILE_BYTES = 1_000_000
_MAX_FEEDBACK_LIMIT = 100


class VisualStudioError(ValueError):
    pass


class BlockRegistryError(VisualStudioError):
    pass


class GraphValidationError(VisualStudioError):
    pass


class VisualExecutionError(VisualStudioError):
    pass


class VisualPermissionDenied(VisualStudioError):
    pass


class VisualBudgetExceeded(VisualStudioError):
    pass


class NotExecutableError(VisualExecutionError):
    pass


_MISSING = object()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _nonempty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VisualStudioError("%s must be a non-empty string" % name)
    return value


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VisualExecutionError("%s must be a finite number" % name)
    if not math.isfinite(float(value)):
        raise VisualExecutionError("%s must be finite" % name)
    return float(value)


def _finite_json(value: Any, depth: int = 0) -> bool:
    if depth > 32:
        return False
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return len(value) <= 10000 and all(_finite_json(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return len(value) <= 10000 and all(isinstance(k, str) and _finite_json(v, depth + 1) for k, v in value.items())
    return False


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sha256_obj(obj: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


def value_matches_type(value: Any, type_name: str) -> bool:
    if type_name == "any":
        return _finite_json(value)
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
    if type_name == "text":
        return isinstance(value, str)
    if type_name == "json":
        return _finite_json(value)
    if type_name == "list":
        return isinstance(value, list) and _finite_json(value)
    if type_name == "binary":
        return isinstance(value, (bytes, bytearray))
    if type_name == "path":
        return isinstance(value, str) and bool(value) and "\x00" not in value
    if type_name == "permission":
        return (isinstance(value, str) and PERMISSION_RE.fullmatch(value) is not None) or (
            isinstance(value, dict) and isinstance(value.get("permission"), str) and PERMISSION_RE.fullmatch(value["permission"]) is not None)
    if type_name == "approval":
        return (isinstance(value, str) and APPROVAL_ID_RE.fullmatch(value) is not None) or (
            isinstance(value, dict) and isinstance(value.get("id"), str) and APPROVAL_ID_RE.fullmatch(value["id"]) is not None
            and value.get("state") in ("approved", "pending", "denied", "revoked", "consumed"))
    if type_name == "event":
        return isinstance(value, dict) and isinstance(value.get("type"), str) and bool(value["type"]) and _finite_json(value)
    if type_name == "ternary":
        if isinstance(value, int) and not isinstance(value, bool):
            return value in (-1, 0, 1)
        return isinstance(value, list) and 0 < len(value) <= 10000 and all(
            isinstance(x, int) and not isinstance(x, bool) and x in (-1, 0, 1) for x in value)
    if type_name == "quantum":
        return (isinstance(value, dict) and isinstance(value.get("qubits"), int) and not isinstance(value.get("qubits"), bool)
                and 1 <= value["qubits"] <= 1024 and isinstance(value.get("gates", []), list) and _finite_json(value))
    if type_name in ("physical", "energy"):
        return (isinstance(value, dict) and _finite_json(value)
                and isinstance(value.get("value"), (int, float)) and not isinstance(value.get("value"), bool)
                and math.isfinite(float(value["value"])) and isinstance(value.get("unit"), str) and bool(value["unit"]))
    if type_name == "material":
        return isinstance(value, dict) and isinstance(value.get("id"), str) and bool(value["id"]) and _finite_json(value)
    if type_name == "error":
        return isinstance(value, dict) and isinstance(value.get("code"), str) and isinstance(value.get("message"), str)
    if type_name == "execution":
        return value is None or value is True
    return False


def types_compatible(port_type: str, value_type: str) -> bool:
    if port_type not in DATA_TYPES or value_type not in DATA_TYPES:
        return False
    if port_type == "any" or value_type == "any":
        return True
    if port_type == value_type:
        return True
    if port_type == "number" and value_type == "integer":
        return True
    if port_type == "json" and value_type == "list":
        return True
    return False


@dataclass(frozen=True)
class Port:
    name: str
    type: str
    direction: str
    required: bool = True
    default: Any = _MISSING

    def __post_init__(self):
        if self.direction not in ("input", "output"):
            raise BlockRegistryError("port direction must be input or output")
        if self.type not in DATA_TYPES:
            raise BlockRegistryError("unknown port type: %s" % self.type)
        if not NODE_ID_RE.match(self.name or ""):
            raise BlockRegistryError("invalid port name: %r" % (self.name,))
        if self.default is not _MISSING and self.default is not None and not value_matches_type(self.default, self.type):
            raise BlockRegistryError("port default has wrong type: %s" % self.name)


@dataclass(frozen=True)
class BlockDefinition:
    block_id: str
    name: str
    description: str
    category: str
    version: str
    inputs: tuple[Port, ...]
    outputs: tuple[Port, ...]
    implementation: Callable[[dict, "ExecutionContext"], dict] | None
    parameters: dict[str, dict] = field(default_factory=dict)
    action: str = "read_file"
    status: str = "implemented"
    pure: bool = True
    cost_tokens: int = 0
    licence: str = "AGPL-3.0-or-later"
    provenance: str = "owner-original"
    provenance_digest: str = ""
    trust: str = "builtin"  # builtin | reviewed_plugin | untrusted_plugin
    side_effect: str = "read_only"
    documentation: str = ""
    tests: tuple[str, ...] = ()

    def __post_init__(self):
        if not BLOCK_ID_RE.match(self.block_id or ""):
            raise BlockRegistryError("invalid block id: %r" % (self.block_id,))
        if not VERSION_RE.match(self.version or ""):
            raise BlockRegistryError("invalid block version: %r" % (self.version,))
        if self.status not in ("implemented", "experimental", "specified_not_implemented", "preserved_custom_code"):
            raise BlockRegistryError("invalid block status: %r" % self.status)
        if self.trust not in ("builtin", "reviewed_plugin", "untrusted_plugin"):
            raise BlockRegistryError("invalid trust classification")
        if self.status in ("implemented", "experimental") and not callable(self.implementation):
            raise BlockRegistryError("executable block %s requires a real implementation" % self.block_id)
        if callable(self.implementation) and self.trust == "untrusted_plugin":
            raise BlockRegistryError("untrusted plugin code cannot be registered as executable")
        if self.side_effect not in tb.SIDE_EFFECTS:
            raise BlockRegistryError("invalid side_effect: %s" % self.side_effect)
        if not isinstance(self.cost_tokens, int) or isinstance(self.cost_tokens, bool) or self.cost_tokens < 0:
            raise BlockRegistryError("cost_tokens must be a non-negative integer")
        for p in self.inputs:
            if p.direction != "input":
                raise BlockRegistryError("input list contains non-input port")
        for p in self.outputs:
            if p.direction != "output":
                raise BlockRegistryError("output list contains non-output port")
        for pname, spec in self.parameters.items():
            if not NODE_ID_RE.match(pname or ""):
                raise BlockRegistryError("invalid parameter name: %r" % (pname,))
            if not isinstance(spec, dict) or "type" not in spec or spec["type"] not in DATA_TYPES:
                raise BlockRegistryError("parameter %s requires a valid type" % pname)

    @property
    def executable(self) -> bool:
        return self.status in ("implemented", "experimental") and callable(self.implementation)

    def manifest(self) -> dict:
        return {
            "block_id": self.block_id, "name": self.name, "description": self.description,
            "category": self.category, "version": self.version, "executable": self.executable,
            "status": self.status, "pure": self.pure, "action": self.action,
            "side_effect": self.side_effect, "trust": self.trust,
            "provenance_digest": self.provenance_digest or _sha256_obj(
                {"block_id": self.block_id, "version": self.version, "provenance": self.provenance}),
            "cost_tokens": self.cost_tokens, "licence": self.licence, "provenance": self.provenance,
            "inputs": [{"name": p.name, "type": p.type, "required": p.required,
                        "has_default": p.default is not _MISSING} for p in self.inputs],
            "outputs": [{"name": p.name, "type": p.type} for p in self.outputs],
            "parameters": copy.deepcopy(self.parameters), "documentation": self.documentation,
            "tests": list(self.tests),
        }


class BlockRegistry:
    def __init__(self):
        self._blocks: dict[str, dict[str, BlockDefinition]] = {}

    def register(self, block: BlockDefinition, *, actor: str = "builtin",
                 approved_digest: str | None = None) -> BlockDefinition:
        if not isinstance(block, BlockDefinition):
            raise BlockRegistryError("register requires BlockDefinition")
        if block.executable:
            if block.trust == "builtin":
                if actor != "builtin":
                    raise BlockRegistryError("builtin trust is reserved for the reviewed default registry")
            elif block.trust == "reviewed_plugin":
                digest = block.provenance_digest or _sha256_obj(
                    {"block_id": block.block_id, "version": block.version, "provenance": block.provenance})
                if actor != "owner" or not approved_digest or approved_digest != digest:
                    raise BlockRegistryError("reviewed plugin requires owner approval bound to its provenance digest")
                if not block.licence or not block.provenance:
                    raise BlockRegistryError("reviewed plugin requires licence and provenance")
            else:
                raise BlockRegistryError("untrusted executable plugin refused")
        versions = self._blocks.setdefault(block.block_id, {})
        if block.version in versions:
            raise BlockRegistryError("duplicate block version: %s@%s" % (block.block_id, block.version))
        versions[block.version] = block
        return block

    def get(self, block_id: str, version: str | None = None) -> BlockDefinition:
        versions = self._blocks.get(block_id)
        if not versions:
            raise BlockRegistryError("unknown block: %s" % block_id)
        if version is None:
            raise BlockRegistryError("explicit block version is required: %s" % block_id)
        if version not in versions:
            raise BlockRegistryError("unknown block version: %s@%s" % (block_id, version))
        return versions[version]

    def list_blocks(self, category: str | None = None, executable_only: bool = False) -> list[dict]:
        out = []
        for bid in sorted(self._blocks):
            for ver in sorted(self._blocks[bid], key=lambda v: tuple(int(x) for x in v.split("."))):
                block = self._blocks[bid][ver]
                if category is not None and block.category != category:
                    continue
                if executable_only and not block.executable:
                    continue
                out.append(block.manifest())
        return out

    def manifest(self) -> dict:
        return {"schema": REGISTRY_SCHEMA, "blocks": self.list_blocks()}


# --------------------------------------------------------------------------- safe workspace IO
def _open_dir_nofollow(name: str, dir_fd: int | None = None, create: bool = False) -> int:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    if create:
        try:
            os.mkdir(name, 0o700, dir_fd=dir_fd)
        except FileExistsError:
            pass
    return os.open(name, flags, dir_fd=dir_fd)


def _walk_parent(root_fd: int, components: list[str], create: bool) -> tuple[int, str, list[int]]:
    """Return (parent_fd, final_name, owned_intermediate_fds). Caller closes all."""
    fd = root_fd
    owned: list[int] = []
    try:
        for comp in components[:-1]:
            nxt = _open_dir_nofollow(comp, dir_fd=fd, create=create)
            if fd != root_fd:
                owned.append(fd)
            fd = nxt
    except Exception:
        if fd != root_fd:
            try: os.close(fd)
            except OSError: pass
        for x in owned:
            try: os.close(x)
            except OSError: pass
        raise
    return fd, components[-1], owned


def _split_safe_relative(relative: Any) -> list[str]:
    rel = _nonempty_str(relative, "path")
    if "\x00" in rel or os.path.isabs(rel):
        raise VisualExecutionError("workspace path must be relative")
    parts = rel.replace("\\", "/").split("/")
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise VisualExecutionError("workspace path contains invalid component")
    return parts


class ExecutionContext:
    def __init__(self, *, workspace: str | None, variables: dict, adapters: dict,
                 project_id: str, node_id: str, max_file_bytes: int = MAX_FILE_BYTES):
        self.workspace = os.path.realpath(workspace) if workspace else None
        self.variables = variables
        self.adapters = adapters
        self.project_id = project_id
        self.node_id = node_id
        self.max_file_bytes = max_file_bytes

    def read_workspace_text(self, relative: str) -> str:
        if not self.workspace:
            raise VisualExecutionError("file block requires an authorised workspace")
        parts = _split_safe_relative(relative)
        root_fd = _open_dir_nofollow(self.workspace)
        parent_fd = None
        to_close: list[int] = []
        try:
            parent_fd, final, to_close = _walk_parent(root_fd, parts, create=False)
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
            fd = os.open(final, flags, dir_fd=parent_fd)
            try:
                st = os.fstat(fd)
                if st.st_size > self.max_file_bytes:
                    raise VisualExecutionError("file exceeds 1MB text block limit")
                chunks = []
                remaining = self.max_file_bytes + 1
                while True:
                    data = os.read(fd, min(65536, remaining))
                    if not data:
                        break
                    chunks.append(data)
                    remaining -= len(data)
                    if remaining <= 0:
                        raise VisualExecutionError("file exceeds 1MB text block limit")
            finally:
                os.close(fd)
            return b"".join(chunks).decode("utf-8")
        except FileNotFoundError as e:
            raise VisualExecutionError("file not found") from e
        except OSError as e:
            raise VisualExecutionError("workspace file read refused: %s" % e) from e
        finally:
            for fd in set(x for x in ([parent_fd] + to_close) if x is not None and x >= 0):
                if fd != root_fd:
                    try: os.close(fd)
                    except OSError: pass
            try: os.close(root_fd)
            except OSError: pass

    def _atomic_write_in_dir(self, dir_fd: int, name: str, data: bytes, mode: int = 0o600) -> None:
        tmp = ".visual-tmp-" + secrets.token_hex(8)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(tmp, flags, mode, dir_fd=dir_fd)
        try:
            view = memoryview(data)
            while view:
                n = os.write(fd, view)
                view = view[n:]
            os.fsync(fd)
        except Exception:
            os.close(fd)
            try: os.unlink(tmp, dir_fd=dir_fd)
            except OSError: pass
            raise
        os.close(fd)
        os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        try:
            os.fsync(dir_fd)
        except OSError:
            pass

    def write_workspace_text(self, relative: str, text: str) -> str:
        if not self.workspace:
            raise VisualExecutionError("file block requires an authorised workspace")
        if not isinstance(text, str):
            raise VisualExecutionError("text must be a string")
        payload = text.encode("utf-8")
        if len(payload) > self.max_file_bytes:
            raise VisualExecutionError("text exceeds 1MB block limit")
        parts = _split_safe_relative(relative)
        root_fd = _open_dir_nofollow(self.workspace)
        parent_fd = None
        to_close: list[int] = []
        try:
            parent_fd, final, to_close = _walk_parent(root_fd, parts, create=True)
            # Keep a recoverable copy of any existing file before atomic replacement.
            try:
                rfd = os.open(final, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), dir_fd=parent_fd)
                try:
                    st = os.fstat(rfd)
                    if st.st_size > self.max_file_bytes:
                        raise VisualExecutionError("existing file exceeds 1MB backup limit")
                    old = b""
                    while True:
                        chunk = os.read(rfd, 65536)
                        if not chunk: break
                        old += chunk
                finally:
                    os.close(rfd)
                self._atomic_write_in_dir(parent_fd, final + ".bak", old)
            except FileNotFoundError:
                pass
            self._atomic_write_in_dir(parent_fd, final, payload)
            return "/".join(parts)
        except OSError as e:
            raise VisualExecutionError("workspace file write refused: %s" % e) from e
        finally:
            for fd in set(x for x in ([parent_fd] + to_close) if x is not None and x >= 0):
                if fd != root_fd:
                    try: os.close(fd)
                    except OSError: pass
            try: os.close(root_fd)
            except OSError: pass


# --------------------------------------------------------------------------- block implementations
def _impl_constant(params, inputs, ctx):
    return {"value": params.get("value")}


def _impl_if(params, inputs, ctx):
    return {"value": inputs["true_value"] if inputs["condition"] else inputs["false_value"]}


def _impl_gate(params, inputs, ctx):
    return {"value": inputs["value"] if inputs["allow"] else None}


def _impl_and(params, inputs, ctx):
    a, b = inputs["a"], inputs["b"]
    if not isinstance(a, bool) or not isinstance(b, bool):
        raise VisualExecutionError("and requires booleans")
    return {"value": a and b}


def _impl_or(params, inputs, ctx):
    a, b = inputs["a"], inputs["b"]
    if not isinstance(a, bool) or not isinstance(b, bool):
        raise VisualExecutionError("or requires booleans")
    return {"value": a or b}


def _impl_not(params, inputs, ctx):
    if not isinstance(inputs["a"], bool):
        raise VisualExecutionError("not requires boolean")
    return {"value": not inputs["a"]}


def _impl_equals(params, inputs, ctx):
    return {"value": inputs["a"] == inputs["b"]}


def _impl_add(params, inputs, ctx):
    return {"value": _number(inputs["a"], "a") + _number(inputs["b"], "b")}


def _impl_subtract(params, inputs, ctx):
    return {"value": _number(inputs["a"], "a") - _number(inputs["b"], "b")}


def _impl_multiply(params, inputs, ctx):
    return {"value": _number(inputs["a"], "a") * _number(inputs["b"], "b")}


def _impl_divide(params, inputs, ctx):
    b = _number(inputs["b"], "b")
    if b == 0:
        raise VisualExecutionError("division by zero")
    return {"value": _number(inputs["a"], "a") / b}


def _impl_sum(params, inputs, ctx):
    items = inputs["items"]
    if not isinstance(items, list):
        raise VisualExecutionError("sum requires a list")
    total = 0.0
    for x in items:
        total += _number(x, "item")
    return {"value": total}


def _impl_compare(params, inputs, ctx):
    op = params.get("operator", ">")
    a, b = _number(inputs["a"], "a"), _number(inputs["b"], "b")
    if op == ">": out = a > b
    elif op == ">=": out = a >= b
    elif op == "<": out = a < b
    elif op == "<=": out = a <= b
    elif op == "==": out = a == b
    else: raise VisualExecutionError("unknown comparison operator")
    return {"value": out}


def _impl_var_set(params, inputs, ctx):
    name = _nonempty_str(params.get("name"), "variable name")
    ctx.variables[name] = copy.deepcopy(inputs["value"])
    return {"value": copy.deepcopy(inputs["value"])}


def _impl_var_get(params, inputs, ctx):
    name = _nonempty_str(params.get("name"), "variable name")
    if name not in ctx.variables:
        raise VisualExecutionError("unknown variable: " + name)
    return {"value": copy.deepcopy(ctx.variables[name])}


def _impl_var_delete(params, inputs, ctx):
    name = _nonempty_str(params.get("name"), "variable name")
    existed = name in ctx.variables
    ctx.variables.pop(name, None)
    return {"value": existed}


def _impl_read_text(params, inputs, ctx):
    return {"text": ctx.read_workspace_text(params.get("path"))}


def _impl_write_text(params, inputs, ctx):
    return {"path": ctx.write_workspace_text(params.get("path"), inputs["text"])}


def _impl_ai_invoke(params, inputs, ctx):
    adapter_name = _nonempty_str(params.get("adapter"), "adapter")
    adapter = ctx.adapters.get(adapter_name)
    if adapter is None:
        raise VisualExecutionError("AI adapter not registered: " + adapter_name)
    prompt = inputs["prompt"]
    if not isinstance(prompt, str):
        raise VisualExecutionError("prompt must be text")
    result = adapter({"prompt": prompt, "project_id": ctx.project_id, "node_id": ctx.node_id})
    if not _finite_json(result):
        raise VisualExecutionError("AI adapter returned non-finite/non-serialisable result")
    return {"response": result}


def _impl_assert_true(params, inputs, ctx):
    if inputs["condition"] is not True:
        raise VisualExecutionError("assert_true failed")
    return {"value": True}


def _impl_assert_equal(params, inputs, ctx):
    if inputs["actual"] != inputs["expected"]:
        raise VisualExecutionError("assert_equal failed")
    return {"value": True}


def _impl_ui_text(params, inputs, ctx):
    return {"component": {"type": "text", "text": params.get("text", "")}}


def _impl_ui_button(params, inputs, ctx):
    return {"component": {"type": "button", "label": params.get("label", "Button"),
                          "action": params.get("action", "")}}


def _impl_ui_panel(params, inputs, ctx):
    children = inputs.get("children")
    if not isinstance(children, list):
        children = [children] if children is not None else []
    return {"component": {"type": "panel", "title": params.get("title", ""), "children": children}}


def _impl_start(params, inputs, ctx):
    return {"trigger": True}


def _impl_end(params, inputs, ctx):
    return {"done": True}


def default_registry() -> BlockRegistry:
    r = BlockRegistry()

    def add(block_id, name, category, desc, inputs, outputs, impl, *, params=None,
            action="read_file", pure=True, side_effect="read_only", status="implemented", version="1.0.0"):
        r.register(BlockDefinition(
            block_id=block_id, name=name, description=desc, category=category, version=version,
            inputs=tuple(inputs), outputs=tuple(outputs), implementation=impl,
            parameters=params or {}, action=action, status=status, pure=pure,
            side_effect=side_effect, trust="builtin",
        ), actor="builtin")

    p = Port
    add("core.data.constant", "Constant", "data", "Emit a configured constant value.",
        [], [p("value", "any", "output")], _impl_constant,
        params={"value": {"type": "any", "default": None}})
    add("core.logic.if", "If", "logic", "Select true_value or false_value from a condition.",
        [p("condition", "boolean", "input"), p("true_value", "any", "input", required=False, default=None),
         p("false_value", "any", "input", required=False, default=None)],
        [p("value", "any", "output")], _impl_if)
    add("core.logic.and", "AND", "logic", "Boolean conjunction.",
        [p("a", "boolean", "input"), p("b", "boolean", "input")], [p("value", "boolean", "output")], _impl_and)
    add("core.logic.or", "OR", "logic", "Boolean disjunction.",
        [p("a", "boolean", "input"), p("b", "boolean", "input")], [p("value", "boolean", "output")], _impl_or)
    add("core.logic.not", "NOT", "logic", "Boolean negation.",
        [p("a", "boolean", "input")], [p("value", "boolean", "output")], _impl_not)
    add("core.logic.equals", "Equals", "logic", "Compare two values for equality.",
        [p("a", "any", "input"), p("b", "any", "input")], [p("value", "boolean", "output")], _impl_equals)
    add("core.control.gate", "Gate", "control", "Pass value only when allow is true.",
        [p("allow", "boolean", "input"), p("value", "any", "input")],
        [p("value", "any", "output")], _impl_gate)
    add("core.control.start", "Start", "control", "Emit an execution trigger.",
        [], [p("trigger", "execution", "output")], _impl_start, pure=True)
    add("core.control.end", "End", "control", "Consume an execution trigger.",
        [p("trigger", "execution", "input", required=False, default=None)],
        [p("done", "boolean", "output")], _impl_end)
    add("core.math.add", "Add", "mathematics", "Add two finite numbers.",
        [p("a", "number", "input"), p("b", "number", "input")], [p("value", "number", "output")], _impl_add)
    add("core.math.subtract", "Subtract", "mathematics", "Subtract b from a.",
        [p("a", "number", "input"), p("b", "number", "input")], [p("value", "number", "output")], _impl_subtract)
    add("core.math.multiply", "Multiply", "mathematics", "Multiply two finite numbers.",
        [p("a", "number", "input"), p("b", "number", "input")], [p("value", "number", "output")], _impl_multiply)
    add("core.math.divide", "Divide", "mathematics", "Divide a by non-zero b.",
        [p("a", "number", "input"), p("b", "number", "input")], [p("value", "number", "output")], _impl_divide)
    add("core.math.sum", "Sum", "mathematics", "Sum a list of finite numbers.",
        [p("items", "list", "input")], [p("value", "number", "output")], _impl_sum)
    add("core.math.compare", "Compare", "mathematics", "Compare two numbers.",
        [p("a", "number", "input"), p("b", "number", "input")], [p("value", "boolean", "output")], _impl_compare,
        params={"operator": {"type": "text", "default": ">"}})
    add("core.variables.set", "Set variable", "variables", "Persist a value in runtime variables.",
        [p("value", "any", "input")], [p("value", "any", "output")], _impl_var_set,
        params={"name": {"type": "text", "required": True}})
    add("core.variables.get", "Get variable", "variables", "Read a runtime variable.",
        [], [p("value", "any", "output")], _impl_var_get,
        params={"name": {"type": "text", "required": True}})
    add("core.variables.delete", "Delete variable", "variables", "Delete a runtime variable.",
        [], [p("value", "boolean", "output")], _impl_var_delete,
        params={"name": {"type": "text", "required": True}})
    add("core.files.read_text", "Read text file", "files", "Read a UTF-8 text file inside the authorised workspace.",
        [], [p("text", "text", "output")], _impl_read_text,
        params={"path": {"type": "path", "required": True}}, action="read_file", side_effect="read_only")
    add("core.files.write_text", "Write text file", "files", "Write a UTF-8 text file atomically inside the authorised workspace.",
        [p("text", "text", "input")], [p("path", "path", "output")], _impl_write_text,
        params={"path": {"type": "path", "required": True}}, action="write_file", pure=False, side_effect="local_write")
    add("core.ai.invoke", "Invoke AI adapter", "ai", "Call a registered optional local/authorised AI adapter.",
        [p("prompt", "text", "input")], [p("response", "json", "output")], _impl_ai_invoke,
        params={"adapter": {"type": "text", "required": True}}, action="propose_plan", pure=False)
    add("core.test.assert_true", "Assert true", "testing", "Fail execution unless condition is true.",
        [p("condition", "boolean", "input")], [p("value", "boolean", "output")], _impl_assert_true)
    add("core.test.assert_equal", "Assert equal", "testing", "Fail execution unless actual equals expected.",
        [p("actual", "any", "input"), p("expected", "any", "input")],
        [p("value", "boolean", "output")], _impl_assert_equal)
    add("core.ui.text", "Text", "interfaces", "Emit a declarative text component.",
        [], [p("component", "json", "output")], _impl_ui_text,
        params={"text": {"type": "text", "default": ""}})
    add("core.ui.button", "Button", "interfaces", "Emit a declarative button component.",
        [], [p("component", "json", "output")], _impl_ui_button,
        params={"label": {"type": "text", "default": "Button"}, "action": {"type": "text", "default": ""}})
    add("core.ui.panel", "Panel", "interfaces", "Emit a declarative panel containing child components.",
        [p("children", "list", "input", required=False, default=None)],
        [p("component", "json", "output")], _impl_ui_panel,
        params={"title": {"type": "text", "default": ""}})
    r.register(BlockDefinition(
        block_id="core.code.custom", name="Custom code (preserved)", description=(
            "Preserves unsupported source code verbatim. Not executed by the visual engine; "
            "execution must go through an authorised code execution harness."),
        category="programming", version="1.0.0", inputs=(), outputs=(), implementation=None,
        parameters={"language": {"type": "text", "default": "unknown"},
                    "source": {"type": "text", "required": True}},
        action="write_file", status="preserved_custom_code", pure=False, trust="builtin"), actor="builtin")
    r.register(BlockDefinition(
        block_id="core.quantum.circuit", name="Quantum circuit (specified, not implemented)",
        description="Planned quantum circuit block; no executable backend is attached.",
        category="quantum", version="0.1.0", inputs=(), outputs=(), implementation=None,
        parameters={}, action="read_file", status="specified_not_implemented", pure=False,
        trust="builtin"), actor="builtin")
    return r


# --------------------------------------------------------------------------- graph validation
def switch_mode(graph: dict, new_mode: str) -> dict:
    if new_mode not in DEV_MODES:
        raise GraphValidationError("unknown development mode: " + str(new_mode))
    if not isinstance(graph, dict):
        raise GraphValidationError("graph must be an object")
    out = copy.deepcopy(graph)
    out["mode"] = new_mode
    history = out.setdefault("mode_history", [])
    if not isinstance(history, list):
        raise GraphValidationError("mode_history must be a list")
    history.append({"at": _now(), "mode": new_mode})
    return out


def validate_graph(graph: dict, registry: BlockRegistry | None = None,
                   *, max_feedback_iterations: int = 10, max_nodes: int = 250,
                   max_edges: int = 1000, max_graph_bytes: int = 500_000) -> dict:
    registry = registry or default_registry()
    if not isinstance(graph, dict) or graph.get("schema") != GRAPH_SCHEMA:
        raise GraphValidationError("invalid graph schema")
    try:
        raw = json.dumps(graph, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as e:
        raise GraphValidationError("graph contains non-finite or non-serialisable values") from e
    if len(raw) > max_graph_bytes:
        raise GraphValidationError("graph exceeds maximum serialized size")
    project = graph.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("id"), str) or not project["id"]:
        raise GraphValidationError("project.id required")
    if graph.get("mode", "no_code") not in DEV_MODES:
        raise GraphValidationError("unknown development mode")
    nodes = graph.get("nodes")
    edges = graph.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise GraphValidationError("nodes and edges must be lists")
    if not nodes:
        raise GraphValidationError("graph must contain at least one node")
    if len(nodes) > max_nodes:
        raise GraphValidationError("graph exceeds maximum node count")
    if len(edges) > max_edges:
        raise GraphValidationError("graph exceeds maximum edge count")
    node_map = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise GraphValidationError("node must be an object")
        nid = node.get("id")
        if not isinstance(nid, str) or not NODE_ID_RE.match(nid):
            raise GraphValidationError("invalid node id")
        if nid in node_map:
            raise GraphValidationError("duplicate node id: " + nid)
        bid = node.get("block_id")
        ver = node.get("version")
        if not isinstance(bid, str) or not isinstance(ver, str) or not VERSION_RE.match(ver):
            raise GraphValidationError("node requires block_id and explicit version")
        block = registry.get(bid, ver)
        params = node.get("params", {})
        if not isinstance(params, dict):
            raise GraphValidationError("node params must be an object")
        for pname, value in params.items():
            if pname not in block.parameters:
                raise GraphValidationError("unknown parameter %s on %s" % (pname, nid))
            if not value_matches_type(value, block.parameters[pname]["type"]):
                raise GraphValidationError("parameter %s on %s has wrong type" % (pname, nid))
        for pname, spec in block.parameters.items():
            if spec.get("required") and pname not in params:
                raise GraphValidationError("missing required parameter %s on %s" % (pname, nid))
        node_map[nid] = (node, block)
    edge_ids = set()
    adjacency = {nid: [] for nid in node_map}
    incoming_count = {}
    edge_pairs = set()
    feedback_edges = []
    for edge in edges:
        if not isinstance(edge, dict):
            raise GraphValidationError("edge must be an object")
        eid = edge.get("id")
        if not isinstance(eid, str) or not eid:
            raise GraphValidationError("edge id required")
        if eid in edge_ids:
            raise GraphValidationError("duplicate edge id: " + eid)
        edge_ids.add(eid)
        src, dst = edge.get("from"), edge.get("to")
        if src not in node_map or dst not in node_map:
            raise GraphValidationError("edge references unknown node")
        if src == dst:
            raise GraphValidationError("self-loop edge is not allowed")
        kind = edge.get("connection_type", "data")
        if kind not in CONNECTION_TYPES:
            raise GraphValidationError("unknown connection type: " + str(kind))
        sp, dp = edge.get("from_port"), edge.get("to_port")
        snode, sblock = node_map[src]
        dnode, dblock = node_map[dst]
        sport = next((p for p in sblock.outputs if p.name == sp), None)
        dport = next((p for p in dblock.inputs if p.name == dp), None)
        if sport is None:
            raise GraphValidationError("unknown output port: %s.%s" % (src, sp))
        if dport is None:
            raise GraphValidationError("unknown input port: %s.%s" % (dst, dp))
        pair = (dst, dp)
        if pair in edge_pairs:
            raise GraphValidationError("multiple connections to input %s.%s" % pair)
        edge_pairs.add(pair)
        if kind == "execution":
            if sport.type != "execution" or dport.type != "execution":
                raise GraphValidationError("execution connection requires execution ports")
        else:
            if sport.type == "execution" or dport.type == "execution":
                raise GraphValidationError("execution ports require execution connection")
            if not types_compatible(dport.type, sport.type):
                raise GraphValidationError("incompatible connection types: %s -> %s" % (sport.type, dport.type))
            if kind == "condition":
                if sport.type not in ("boolean", "any") or dport.type not in ("boolean", "any"):
                    raise GraphValidationError("condition connection requires boolean/any ports")
            elif kind == "security":
                if sport.type not in ("permission", "approval", "any") or dport.type not in ("permission", "approval", "any"):
                    raise GraphValidationError("security connection requires permission/approval/any ports")
            elif kind == "physical":
                if sport.type not in ("physical", "energy", "material") or dport.type not in ("physical", "energy", "material"):
                    raise GraphValidationError("physical connection requires physical/energy/material ports")
            elif kind == "ai_delegation":
                if dblock.category not in ("ai", "hive"):
                    raise GraphValidationError("ai_delegation target must be an AI/Hive Mind block")
        if kind == "feedback":
            mi = edge.get("max_iterations")
            if isinstance(mi, bool) or not isinstance(mi, int) or mi <= 0 or mi > _MAX_FEEDBACK_LIMIT:
                raise GraphValidationError("feedback edge requires bounded max_iterations 1..%d" % _MAX_FEEDBACK_LIMIT)
            if mi > max_feedback_iterations:
                raise GraphValidationError("feedback max_iterations exceeds engine limit")
            if "initial" in edge and not value_matches_type(edge["initial"], dport.type):
                raise GraphValidationError("feedback initial value has wrong type")
            feedback_edges.append(edge)
        else:
            adjacency[src].append(dst)
        incoming_count[(dst, dp)] = incoming_count.get((dst, dp), 0) + 1
    # Required input connections must be satisfied before any execution begins.
    for nid, (node, block) in node_map.items():
        for port in block.inputs:
            if port.required and port.default is _MISSING and incoming_count.get((nid, port.name), 0) == 0:
                raise GraphValidationError("required input %s.%s is not connected" % (nid, port.name))
    state = {}
    def dfs(n):
        state[n] = 1
        for nxt in adjacency[n]:
            if state.get(nxt) == 1:
                raise GraphValidationError("cycle detected without feedback connection")
            if state.get(nxt, 0) == 0:
                dfs(nxt)
        state[n] = 2
    for n in node_map:
        if state.get(n, 0) == 0:
            dfs(n)
    if feedback_edges:
        # Only nodes participating in a feedback cycle may repeat; all must be pure.
        scope = set()
        def paths(start, target, seen, trail):
            if start == target:
                scope.update(trail + [target]); return
            if start in seen: return
            seen.add(start)
            for nxt in adjacency[start]:
                paths(nxt, target, set(seen), trail + [start])
        for e in feedback_edges:
            paths(e["to"], e["from"], set(), [])
        for nid in scope:
            if not node_map[nid][1].pure:
                raise GraphValidationError("feedback scope contains impure block %s" % nid)
    else:
        scope = set()
    indeg = {n: 0 for n in node_map}
    for s, outs in adjacency.items():
        for d in outs:
            indeg[d] += 1
    queue = sorted([n for n, d in indeg.items() if d == 0])
    order = []
    while queue:
        n = queue.pop(0)
        order.append(n)
        for d in sorted(adjacency[n]):
            indeg[d] -= 1
            if indeg[d] == 0:
                queue.append(d); queue.sort()
    if len(order) != len(node_map):
        raise GraphValidationError("cycle detected")
    return {"order": order, "nodes": node_map, "edges": edges,
            "feedback_edges": feedback_edges, "feedback_scope": scope}


# --------------------------------------------------------------------------- execution ledger
class VisualExecutionLedger:
    DOC = "visual_executions"

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.exec_store = JsonExecutionStore(self.root)

    def _tx(self, fn):
        def wrapped(doc):
            sec = doc.get(self.DOC)
            if sec is None:
                sec = {"schema": EXECUTION_LEDGER_SCHEMA, "runs": {}}
            if not isinstance(sec, dict) or sec.get("schema") != EXECUTION_LEDGER_SCHEMA or not isinstance(sec.get("runs"), dict):
                raise VisualExecutionError("malformed visual execution ledger")
            result = fn(sec)
            doc[self.DOC] = sec
            return result
        return self.exec_store.transact(wrapped, internal=True)

    def begin(self, execution_id, graph_digest, project_id, mode, actor, resume=False):
        execution_id = _nonempty_str(execution_id, "execution_id")
        def tx(sec):
            runs = sec["runs"]
            existing = runs.get(execution_id)
            if existing:
                if existing.get("graph_digest") != graph_digest or existing.get("project_id") != project_id:
                    raise VisualExecutionError("execution_id already bound to a different graph/project")
                if existing.get("status") == "completed" and not resume:
                    raise VisualExecutionError("execution_id already completed")
                if not resume:
                    raise VisualExecutionError("execution_id already exists; pass resume=True where supported")
                existing["status"] = "in_progress"
                existing.setdefault("resumed_at", _now())
                return copy.deepcopy(existing)
            rec = {"execution_id": execution_id, "graph_digest": graph_digest,
                   "project_id": project_id, "mode": mode, "actor": actor,
                   "status": "in_progress", "started_at": _now(), "updated_at": _now(),
                   "checkpoints": {}, "tool_receipts": [], "cancelled": False,
                   "outputs": None, "variables": None, "error": None}
            runs[execution_id] = rec
            return copy.deepcopy(rec)
        return self._tx(tx)

    def get(self, execution_id):
        def tx(sec):
            rec = sec["runs"].get(execution_id)
            if not rec:
                raise VisualExecutionError("unknown visual execution: " + str(execution_id))
            return copy.deepcopy(rec)
        return self._tx(tx)

    def checkpoint(self, execution_id, node_id, pass_index, outputs, receipt=None):
        def tx(sec):
            rec = sec["runs"].get(execution_id)
            if not rec:
                raise VisualExecutionError("unknown visual execution")
            key = "%s:%d" % (node_id, pass_index)
            rec["checkpoints"][key] = {"node_id": node_id, "pass": pass_index,
                                       "outputs": copy.deepcopy(outputs), "at": _now()}
            if receipt:
                rec["tool_receipts"].append(copy.deepcopy(receipt))
            rec["updated_at"] = _now()
            return True
        return self._tx(tx)

    def finish(self, execution_id, status, *, outputs=None, variables=None, error=None):
        def tx(sec):
            rec = sec["runs"].get(execution_id)
            if not rec:
                raise VisualExecutionError("unknown visual execution")
            rec["status"] = status
            rec["finished_at"] = _now(); rec["updated_at"] = _now()
            if outputs is not None: rec["outputs"] = copy.deepcopy(outputs)
            if variables is not None: rec["variables"] = copy.deepcopy(variables)
            rec["error"] = error
            return copy.deepcopy(rec)
        return self._tx(tx)

    def cancel(self, execution_id, reason=""):
        def tx(sec):
            rec = sec["runs"].get(execution_id)
            if not rec:
                raise VisualExecutionError("unknown visual execution")
            rec["cancelled"] = True
            rec["cancel_reason"] = str(reason)[:200]
            rec["updated_at"] = _now()
            return True
        return self._tx(tx)

    def is_cancelled(self, execution_id):
        def tx(sec):
            rec = sec["runs"].get(execution_id)
            if not rec:
                raise VisualExecutionError("unknown visual execution")
            return bool(rec.get("cancelled"))
        return self._tx(tx)


# --------------------------------------------------------------------------- execution engine
def export_application_html(graph: dict, registry: BlockRegistry | None = None,
                            title: str = "Aetherius Application") -> str:
    """Compile declarative interface blocks into a standalone interactive HTML artifact.

    This is an initial application-export mechanism (text/buttons/panels), not a general
    data-bound application framework or deployment system.
    """
    registry = registry or default_registry()
    plan = validate_graph(graph, registry)
    parts = []
    for nid in plan["order"]:
        node, block = plan["nodes"][nid]
        if block.category != "interfaces":
            continue
        p = node.get("params", {})
        if block.block_id == "core.ui.text":
            parts.append("<p>%s</p>" % _html_escape(str(p.get("text", ""))))
        elif block.block_id == "core.ui.button":
            label = _html_escape(str(p.get("label", "Button")))
            action = _html_escape(str(p.get("action", "")))
            parts.append('<button type="button" onclick="runAction(%s)">%s</button>' % (
                json.dumps(action), label))
        elif block.block_id == "core.ui.panel":
            parts.append("<section><h2>%s</h2></section>" % _html_escape(str(p.get("title", ""))))
    if not parts:
        raise VisualStudioError("graph has no declarative interface blocks to export")
    safe_title = _html_escape(title)
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>%s</title><style>body{font:16px system-ui;margin:24px;max-width:760px}"
            "button{padding:10px 16px;margin:6px;font:inherit}section{border:1px solid #888;"
            "border-radius:8px;padding:12px;margin:8px 0}</style></head><body>"
            "<h1>%s</h1><div id=\"app\">%s</div><pre id=\"status\"></pre>"
            "<script>function runAction(a){document.getElementById('status').textContent="
            "'Action requested: '+a;return false;}</script></body></html>") % (safe_title, safe_title, "".join(parts))


def _html_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def approval_binding(graph: dict, node_id: str, pass_index: int = 1,
                     registry: BlockRegistry | None = None) -> dict:
    """Return the exact approval bindings for a visual node operation."""
    plan = validate_graph(graph, registry or default_registry())
    if node_id not in plan["nodes"]:
        raise GraphValidationError("unknown node for approval binding: " + str(node_id))
    node, block = plan["nodes"][node_id]
    if isinstance(pass_index, bool) or not isinstance(pass_index, int) or pass_index < 1:
        raise GraphValidationError("pass_index must be a positive integer")
    graph_digest = _sha256_obj(graph)
    resource = "visual:" + graph_digest
    payload_digest = _sha256_obj({"graph_digest": graph_digest, "node_id": node["id"],
                                  "block_id": block.block_id, "version": block.version,
                                  "params": node.get("params", {}), "pass": pass_index})
    return {"resource": resource, "payload_digest": payload_digest}


def _project_id_for_tool(project_id: str) -> str:
    pid = project_id.upper()
    if not tb.PROJECT_RE.fullmatch(pid):
        raise VisualPermissionDenied("project id cannot be represented in the tool execution boundary")
    return pid


def _verify_identity(verifier, agent, proof):
    if callable(verifier):
        ok = verifier(agent, proof)
    elif hasattr(verifier, "verify"):
        ok = verifier.verify(agent, proof)
    else:
        raise VisualPermissionDenied("identity verifier unavailable")
    return ok is True


class VisualExecutionEngine:
    def __init__(self, root: str, *, agent: str, identity_verifier,
                 workspace: str | None = None, registry: BlockRegistry | None = None,
                 adapters: dict | None = None, policy: Policy | None = None,
                 approvals: Approvals | None = None, budget: BudgetService | None = None,
                 budget_limit: int = 0, owner_key: str | None = None,
                 tool_boundary=None, execution_environment: str = "simulated",
                 tool_context: dict | None = None, clock=None,
                 max_feedback_iterations: int = 10, max_nodes: int = 250,
                 max_edges: int = 1000, max_graph_bytes: int = 500_000,
                 max_execution_seconds: float = 30.0, max_node_seconds: int = 5,
                 max_output_bytes: int = 100_000):
        self.root = os.path.abspath(root)
        self.agent = _nonempty_str(agent, "agent")
        if not callable(identity_verifier) and not hasattr(identity_verifier, "verify"):
            raise VisualStudioError("identity_verifier is required and must authenticate the agent")
        self.identity_verifier = identity_verifier
        self.workspace = os.path.realpath(workspace) if workspace else None
        self.registry = registry or default_registry()
        self.adapters = dict(adapters or {})
        self.policy = policy or Policy(self.root)
        self.approvals = approvals or Approvals(self.root)
        self.budget = budget or BudgetService(self.root, owner_key=owner_key, strict_owner=bool(owner_key))
        if budget is None:
            try:
                self.budget.set_limits({"global": budget_limit, "project": budget_limit,
                                        "task": budget_limit, "agent": budget_limit},
                                       owner_key=owner_key)
            except BudgetError as e:
                raise VisualStudioError("invalid visual budget configuration: %s" % e) from e
        if isinstance(max_feedback_iterations, bool) or not isinstance(max_feedback_iterations, int) or not (1 <= max_feedback_iterations <= _MAX_FEEDBACK_LIMIT):
            raise VisualStudioError("max_feedback_iterations must be 1..%d" % _MAX_FEEDBACK_LIMIT)
        for name, value, lo in (("max_nodes", max_nodes, 1), ("max_edges", max_edges, 0),
                                ("max_graph_bytes", max_graph_bytes, 100),
                                ("max_node_seconds", max_node_seconds, 1),
                                ("max_output_bytes", max_output_bytes, 1)):
            if isinstance(value, bool) or not isinstance(value, int) or value < lo:
                raise VisualStudioError("%s must be an integer >= %d" % (name, lo))
        if isinstance(max_execution_seconds, bool) or not isinstance(max_execution_seconds, (int, float)) or not math.isfinite(float(max_execution_seconds)) or max_execution_seconds <= 0:
            raise VisualStudioError("max_execution_seconds must be a positive finite number")
        self.max_feedback_iterations = max_feedback_iterations
        self.max_nodes = max_nodes; self.max_edges = max_edges; self.max_graph_bytes = max_graph_bytes
        self.max_execution_seconds = float(max_execution_seconds)
        self.max_node_seconds = max_node_seconds
        self.max_output_bytes = max_output_bytes
        self.execution_environment = execution_environment
        if execution_environment not in tb.ALL_ENVIRONMENTS:
            raise VisualStudioError("unknown execution_environment")
        self.tool_context = dict(tool_context or {})
        self.clock = clock or time.monotonic
        if tool_boundary is None:
            tool_boundary = tb.ToolBoundary(self.root, policy=self.policy, approvals=self.approvals,
                                            allow_simulated=(execution_environment == "simulated"))
        self.tool_boundary = tool_boundary
        self.ledger = VisualExecutionLedger(self.root)

    def _authenticate(self, actor_proof):
        if not _verify_identity(self.identity_verifier, self.agent, actor_proof):
            raise VisualPermissionDenied("execution identity authentication failed")

    def _policy_decision(self, block):
        decision = self.policy.check(self.agent, block.action)
        if decision not in ("allow", "needs_approval"):
            raise VisualPermissionDenied("policy denied or returned unexpected decision %r for action %s" % (decision, block.action))
        return decision

    @staticmethod
    def _approval_key(node_id, pass_index):
        return "%s:%d" % (node_id, pass_index)

    def _approval_id(self, approval_ids, node_id, pass_index):
        if not isinstance(approval_ids, dict):
            return None
        return approval_ids.get(self._approval_key(node_id, pass_index), approval_ids.get(node_id))

    @staticmethod
    def _operation_digests(graph_digest, node, block, pass_index):
        params = node.get("params", {})
        op = _sha256_obj({"graph_digest": graph_digest, "node_id": node["id"],
                          "block_id": block.block_id, "version": block.version,
                          "params": params, "pass": pass_index})
        return "visual:" + graph_digest, op

    def _approval_record(self, aid):
        store = self.approvals.store
        lock = store.lock("approvals", timeout=10.0)
        try:
            d = store.read(self.approvals.DOC, {"items": {}})
            items = d.get("items", {}) if isinstance(d, dict) else {}
            return copy.deepcopy(items.get(aid))
        finally:
            store.unlock(lock)

    def _preflight_approval(self, aid, block, project_id, resource, payload_digest):
        if not isinstance(aid, str) or not aid:
            raise VisualPermissionDenied("owner approval required for action %s" % block.action)
        rec = self._approval_record(aid)
        if not rec:
            raise VisualPermissionDenied("unknown approval")
        if rec.get("state") != "approved" or rec.get("agent") != self.agent or rec.get("action") != block.action:
            raise VisualPermissionDenied("approval is not an active grant for this agent/action")
        if rec.get("task") != project_id:
            raise VisualPermissionDenied("approval is not bound to this project")
        if rec.get("resource") != resource or rec.get("payload_digest") != payload_digest:
            raise VisualPermissionDenied("approval is not bound to the exact graph and node operation")
        if rec.get("nonce") is not None:
            raise VisualPermissionDenied("bound approval requires its declared nonce; unsupported in this path")
        if rec.get("expires_at") is not None and time.time() > rec["expires_at"]:
            raise VisualPermissionDenied("approval expired")
        if not isinstance(rec.get("uses_left"), int) or rec["uses_left"] < 1:
            raise VisualPermissionDenied("approval has no remaining uses")
        return rec

    def _consume_approval(self, aid, block, project_id, resource, payload_digest):
        self._preflight_approval(aid, block, project_id, resource, payload_digest)
        try:
            ok = self.approvals.consume(aid, self.agent, block.action, task=project_id,
                                        resource=resource, payload_digest=payload_digest)
        except ApprovalError as e:
            raise VisualPermissionDenied("approval consumption failed: %s" % e) from e
        if not ok:
            raise VisualPermissionDenied("approval invalid, expired, revoked, reused or binding mismatch")

    def _prepare_manifest(self, block, project_id):
        pid = _project_id_for_tool(project_id)
        fs = "write" if block.side_effect == "local_write" else ("read" if block.side_effect == "read_only" else "none")
        config_seed = "%s|%s|%s|%s|%s|%s" % (
            pid, block.side_effect, self.max_node_seconds, self.max_output_bytes,
            self.execution_environment, block.manifest()["provenance_digest"])
        server = "aetherius.visual." + hashlib.sha256(config_seed.encode()).hexdigest()[:12]
        manifest = tb.make_tool_manifest(
            tool_id=block.block_id, version=block.version, server_id=server,
            provider="aetherius-one-visual", description=block.description or block.name,
            input_schema={"type": "object", "properties": {}, "additionalProperties": True},
            output_schema={"type": "object", "properties": {}, "additionalProperties": True},
            permissions=["none"], side_effect=block.side_effect,
            provenance_digest=block.manifest()["provenance_digest"],
            resource_requirements={"network": False, "filesystem": fs,
                                   "max_seconds": max(1, min(3600, self.max_node_seconds)),
                                   "max_output_bytes": max(1, min(200_000, self.max_output_bytes)),
                                   "cpu": 1, "memory_mb": 256, "pids": 32, "writable_dirs": []},
            supported_environments=[self.execution_environment],
            allowed_projects=[pid])
        reg = self.tool_boundary.registry
        try:
            rec = reg.get(tb.tool_key(manifest), require_active=True)
            if rec.get("manifest_digest") == tb.digest_obj(manifest):
                return tb.tool_key(manifest), pid
        except Exception:
            pass
        try:
            reg.register(manifest, actor="bridge")
        except Exception as e:
            # A changed definition for an existing key requires owner review; fail closed.
            raise VisualExecutionError("tool manifest registration failed: %s" % getattr(e, "message", e)) from e
        return tb.tool_key(manifest), pid

    def _tool_ctx(self, project_id, execution_id, node_id, approval_id=None, budget_ref="none"):
        ctx = {"project_id": project_id, "task_id": "VISUAL-" + hashlib.sha256(
            ("%s:%s" % (execution_id, node_id)).encode()).hexdigest()[:16].upper(),
               "workflow_id": execution_id[:64],
               "agent_id": self.agent, "delegated_permissions": [],
               "execution_environment": self.execution_environment,
               "session_id": hashlib.sha256((execution_id + ":" + self.agent).encode()).hexdigest()[:24],
               "budget_ref": budget_ref, "contract_version": GRAPH_SCHEMA}
        if self.execution_environment == "simulated":
            ctx["simulated"] = True
        for k in ("isolation_proof", "isolation_now", "isolation_expected"):
            if k in self.tool_context:
                ctx[k] = copy.deepcopy(self.tool_context[k])
        return ctx

    def _call_tool(self, node, block, params, inputs, ctx, *, project_id, execution_id,
                   node_id, pass_index, approval_id, budget_ref):
        key, pid = self._prepare_manifest(block, project_id)
        request_id = "vis-" + hashlib.sha256(
            ("%s:%s:%d:%s" % (execution_id, node_id, pass_index, secrets.token_hex(6))).encode()).hexdigest()[:24]
        call_ctx = self._tool_ctx(pid, execution_id, node_id, approval_id, budget_ref)
        arguments = {"params": copy.deepcopy(params), "inputs": copy.deepcopy(inputs),
                     "node_id": node_id, "pass": pass_index}
        if not _finite_json(arguments):
            raise VisualExecutionError("node arguments are not finite JSON")
        result_box = {}
        def executor(args, _ctx):
            res = block.implementation(copy.deepcopy(params), copy.deepcopy(inputs), ctx)
            if not isinstance(res, dict):
                raise VisualExecutionError("block %s returned malformed result" % block.block_id)
            result_box["result"] = res
            return res
        try:
            receipt = self.tool_boundary.execute(key, arguments, call_ctx, executor,
                                                 request_id=request_id, approval_id=None)
        except tb.ToolPolicyDenied as e:
            raise VisualPermissionDenied("authoritative tool policy denied node: %s" % e.message) from e
        except tb.ToolBoundaryError as e:
            raise VisualExecutionError("authoritative tool execution failed: %s: %s" % (e.code, e.message)) from e
        res = receipt.get("result")
        if not isinstance(res, dict):
            raise VisualExecutionError("tool boundary returned malformed result")
        return res, receipt["request_id"], receipt

    def _run_node(self, node, block, input_values, ctx, *, project_id, execution_id,
                  pass_index, approval_ids, graph_digest, budget_ref, start_time):
        if self.clock() - start_time > self.max_execution_seconds:
            raise VisualExecutionError("execution time limit exceeded")
        if self.ledger.is_cancelled(execution_id):
            raise VisualExecutionError("visual execution cancelled")
        decision = self._policy_decision(block)
        resource, op_digest = self._operation_digests(graph_digest, node, block, pass_index)
        aid = None
        if decision == "needs_approval":
            aid = self._approval_id(approval_ids, node["id"], pass_index)
            self._consume_approval(aid, block, project_id, resource, op_digest)
        inputs = {}
        for port in block.inputs:
            if port.name in input_values:
                val = input_values[port.name]
            elif port.default is not _MISSING:
                val = copy.deepcopy(port.default)
            elif not port.required:
                val = None
            else:
                raise VisualExecutionError("missing required input %s on %s" % (port.name, node["id"]))
            if val is None and not port.required:
                inputs[port.name] = None
                continue
            if not value_matches_type(val, port.type):
                raise VisualExecutionError("input %s on %s has wrong type %s" % (port.name, node["id"], port.type))
            inputs[port.name] = val
        params = {}
        for pname, spec in block.parameters.items():
            if pname in node.get("params", {}):
                params[pname] = copy.deepcopy(node["params"][pname])
            elif "default" in spec:
                params[pname] = copy.deepcopy(spec["default"])
            elif spec.get("required"):
                raise VisualExecutionError("missing parameter %s on %s" % (pname, node["id"]))
            else:
                params[pname] = None
        reservation_id = None
        if block.cost_tokens > 0:
            try:
                reservation_id = self.budget.reserve(
                    self.agent, "visual:" + node["id"], project="visual",
                    estimate=block.cost_tokens, request_id="%s:%s:%d" % (execution_id, node["id"], pass_index))
            except BudgetError as e:
                raise VisualBudgetExceeded("visual block budget denied: %s" % e) from e
        started = self.clock()
        try:
            outputs, receipt_id, receipt = self._call_tool(
                node, block, params, inputs, ctx, project_id=project_id,
                execution_id=execution_id, node_id=node["id"], pass_index=pass_index,
                approval_id=aid, budget_ref=reservation_id or "none")
        except Exception as e:
            if reservation_id:
                try:
                    self.budget.reconcile(reservation_id, None,
                                          request_id="%s:%s:%d" % (execution_id, node["id"], pass_index))
                except BudgetError:
                    pass
            raise
        elapsed = self.clock() - started
        if elapsed > self.max_node_seconds:
            if reservation_id:
                try:
                    self.budget.reconcile(reservation_id, None,
                                          request_id="%s:%s:%d" % (execution_id, node["id"], pass_index))
                except BudgetError:
                    pass
            raise VisualExecutionError("node time limit exceeded for %s" % node["id"])
        if reservation_id:
            try:
                self.budget.reconcile(reservation_id, block.cost_tokens,
                                      request_id="%s:%s:%d" % (execution_id, node["id"], pass_index))
            except BudgetError as e:
                raise VisualBudgetExceeded("visual block settlement failed: %s" % e) from e
        # Validate outputs and bound size.
        if not isinstance(outputs, dict):
            raise VisualExecutionError("block %s returned malformed result" % block.block_id)
        for port in block.outputs:
            if port.name not in outputs:
                raise VisualExecutionError("block %s missing output %s" % (block.block_id, port.name))
            if not value_matches_type(outputs[port.name], port.type):
                raise VisualExecutionError("block %s output %s has wrong type" % (block.block_id, port.name))
        if len(_canonical(outputs)) > self.max_output_bytes:
            raise VisualExecutionError("node output exceeds max_output_bytes")
        return outputs, receipt

    def _preflight(self, graph, plan, actor_proof, approval_ids, execution_id):
        self._authenticate(actor_proof)
        # All node/policy and approval binding checks occur before any approval consumption.
        graph_digest = _sha256_obj(graph)
        approval_nodes = []
        feedback = plan["feedback_edges"]
        max_passes = 1 if not feedback else max(e["max_iterations"] for e in feedback)
        for nid, (node, block) in plan["nodes"].items():
            if not block.executable:
                raise NotExecutableError("block %s is not executable (status=%s)" % (block.block_id, block.status))
            decision = self._policy_decision(block)
            if decision == "needs_approval":
                for p in range(1, max_passes + 1):
                    aid = self._approval_id(approval_ids, nid, p)
                    resource, op_digest = self._operation_digests(graph_digest, node, block, p)
                    self._preflight_approval(aid, block, graph["project"]["id"], resource, op_digest)
                    approval_nodes.append((aid, nid, p))
        return graph_digest, max_passes, approval_nodes

    def execute(self, graph: dict, *, actor_proof=None, variables: dict | None = None,
                approval_ids: dict | None = None, execution_id: str | None = None,
                resume: bool = False) -> dict:
        plan = validate_graph(graph, self.registry, max_feedback_iterations=self.max_feedback_iterations,
                              max_nodes=self.max_nodes, max_edges=self.max_edges,
                              max_graph_bytes=self.max_graph_bytes)
        if not isinstance(execution_id, str) or not execution_id:
            execution_id = "vis-" + secrets.token_hex(8)
        graph_digest, max_passes, _ = self._preflight(graph, plan, actor_proof, approval_ids or {}, execution_id)
        node_map = plan["nodes"]
        order = plan["order"]
        edges = plan["edges"]
        feedback = plan["feedback_edges"]
        feedback_scope = plan["feedback_scope"]
        if resume and feedback:
            raise VisualExecutionError("resume not supported for feedback graphs")
        run = self.ledger.begin(execution_id, graph_digest, graph["project"]["id"],
                                graph.get("mode", "no_code"), self.agent, resume=resume)
        resume_checkpoints = dict(run.get("checkpoints", {})) if resume else {}
        project_id = graph["project"]["id"]
        approvals = approval_ids or {}
        incoming = {nid: [e for e in edges if e["to"] == nid and e["connection_type"] != "feedback"]
                    for nid in node_map}
        feedback_in = {nid: [e for e in feedback if e["to"] == nid] for nid in node_map}
        vars_state = copy.deepcopy(run.get("variables") if resume and run.get("variables") is not None else (variables or {}))
        outputs: dict[str, dict] = {}
        # Restore completed pass-1 checkpoints on resume.
        for key, cp in resume_checkpoints.items():
            nid, p = key.rsplit(":", 1)
            if p == "1":
                outputs[nid] = copy.deepcopy(cp["outputs"])
        skipped: set[str] = set()
        executed_order = []
        start_time = self.clock()
        passes = 1 if not feedback else max_passes
        edge_prev: dict[str, Any] = {}
        last_feedback: dict[str, Any] = {}
        try:
            for pass_index in range(1, passes + 1):
                current_pass = {} if pass_index > 1 else dict(outputs)
                for nid in order:
                    if pass_index > 1 and nid not in feedback_scope:
                        # Unrelated nodes execute once and are not re-run by feedback.
                        current_pass[nid] = outputs[nid]
                        continue
                    if self.clock() - start_time > self.max_execution_seconds:
                        raise VisualExecutionError("execution time limit exceeded")
                    if pass_index == 1 and resume and nid in outputs and self._approval_id(approvals, nid, 1) is None:
                        continue
                    node, block = node_map[nid]
                    vals = {}
                    skip_node = False
                    for e in incoming[nid]:
                        src = e["from"]
                        if src in skipped:
                            skip_node = True; break
                        src_out = current_pass.get(src)
                        if src_out is None:
                            skip_node = True; break
                        if e["connection_type"] == "execution":
                            continue
                        val = src_out[e["from_port"]]
                        if e["connection_type"] == "condition" and val is not True:
                            skip_node = True; break
                        if e["connection_type"] == "security":
                            if val in (None, False, "", "denied", "revoked"):
                                raise VisualPermissionDenied("security connection denied at %s" % e["id"])
                        vals[e["to_port"]] = val
                    if skip_node:
                        skipped.add(nid)
                        continue
                    for e in feedback_in[nid]:
                        eid = e["id"]
                        if pass_index == 1:
                            val = copy.deepcopy(e.get("initial", None))
                        elif pass_index <= e["max_iterations"]:
                            val = prev_outputs[e["from"]][e["from_port"]]
                        else:
                            val = last_feedback.get(eid)
                        last_feedback[eid] = copy.deepcopy(val)
                        if val is None and e["to_port"] not in vals and e.get("to_port"):
                            # Input may still have a default or be nullable; let node validation decide.
                            pass
                        vals[e["to_port"]] = val
                    ctx = ExecutionContext(workspace=self.workspace, variables=vars_state,
                                           adapters=self.adapters, project_id=project_id, node_id=nid)
                    out, receipt = self._run_node(
                        node, block, vals, ctx, project_id=project_id, execution_id=execution_id,
                        pass_index=pass_index, approval_ids=approvals, graph_digest=graph_digest,
                        budget_ref="visual", start_time=start_time)
                    current_pass[nid] = out
                    executed_order.append({"pass": pass_index, "node": nid, "block": block.block_id,
                                           "tool_request_id": receipt["request_id"]})
                    self.ledger.checkpoint(execution_id, nid, pass_index, out,
                                           receipt={"node": nid, "pass": pass_index,
                                                    "request_id": receipt["request_id"],
                                                    "result_digest": receipt.get("result_digest")})
                outputs = current_pass
                if pass_index > 1:
                    scope_nodes = sorted(feedback_scope)
                    stable = all(json.dumps(current_pass.get(n), sort_keys=True, allow_nan=False) ==
                                 json.dumps(prev_outputs.get(n), sort_keys=True, allow_nan=False) for n in scope_nodes)
                    if stable:
                        break
                prev_outputs = current_pass
            result_outputs = {k: v for k, v in outputs.items() if k not in skipped}
            final = {"project_id": project_id, "execution_id": execution_id,
                     "graph_digest": graph_digest, "mode": graph.get("mode", "no_code"),
                     "passes": max((e["pass"] for e in executed_order), default=0),
                     "executed": executed_order, "outputs": copy.deepcopy(result_outputs),
                     "variables": copy.deepcopy(vars_state), "skipped": sorted(skipped),
                     "tool_receipts_count": len(executed_order),
                     "simulated_isolation": self.execution_environment == "simulated"}
            self.ledger.finish(execution_id, "completed", outputs=result_outputs, variables=vars_state)
            return final
        except Exception as e:
            try:
                self.ledger.finish(execution_id, "failed", outputs=outputs, variables=vars_state,
                                   error="%s: %s" % (type(e).__name__, str(e)[:300]))
            except Exception:
                pass
            raise


# --------------------------------------------------------------------------- project store with access control
class VisualProjectStore:
    DOC = "visual_projects"

    def __init__(self, root: str, *, identity_verifier):
        self.root = os.path.abspath(root)
        self.store = JsonStore(self.root)
        if not callable(identity_verifier) and not hasattr(identity_verifier, "verify"):
            raise VisualStudioError("identity_verifier is required for project access control")
        self.identity_verifier = identity_verifier

    def _auth(self, actor, actor_proof):
        actor = _nonempty_str(actor, "actor")
        if not _verify_identity(self.identity_verifier, actor, actor_proof):
            raise VisualPermissionDenied("project identity authentication failed")
        return actor

    def _read(self):
        d = self.store.read(self.DOC, None)
        if d is None:
            return {"schema": PROJECT_STORE_SCHEMA, "projects": {}}
        if not isinstance(d, dict) or d.get("schema") != PROJECT_STORE_SCHEMA or not isinstance(d.get("projects"), dict):
            raise VisualStudioError("malformed visual project store")
        return d

    def _with_lock(self, fn):
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            d = self._read()
            result = fn(d)
            self.store.write(self.DOC, d)
            return result
        finally:
            self.store.unlock(lock)

    def _owned(self, d, project_id, actor):
        rec = d["projects"].get(project_id)
        if not rec:
            raise VisualStudioError("unknown visual project: " + project_id)
        if rec.get("owner") != actor:
            raise VisualPermissionDenied("project is owned by a different actor")
        return rec

    def save(self, project_id: str, graph: dict, actor: str, actor_proof=None,
             registry: BlockRegistry | None = None) -> dict:
        project_id = _nonempty_str(project_id, "project_id")
        actor = self._auth(actor, actor_proof)
        if not isinstance(graph, dict):
            raise VisualStudioError("graph must be an object")
        validate_graph(graph, registry or default_registry())
        if graph.get("project", {}).get("id") != project_id:
            raise VisualStudioError("project_id does not match graph.project.id")

        def do(d):
            rec = d["projects"].get(project_id)
            if rec is None:
                rec = {"id": project_id, "owner": actor, "revisions": [], "current": None}
                d["projects"][project_id] = rec
            elif rec.get("owner") != actor:
                raise VisualPermissionDenied("project is owned by a different actor")
            rev_no = len(rec["revisions"]) + 1
            revision = {"revision": rev_no, "at": _now(), "graph": copy.deepcopy(graph)}
            rec["revisions"].append(revision)
            rec["current"] = rev_no
            return {"project_id": project_id, "revision": rev_no, "graph_digest": _sha256_obj(graph)}
        return self._with_lock(do)

    def get(self, project_id: str, actor: str, actor_proof=None, revision: int | None = None) -> dict:
        project_id = _nonempty_str(project_id, "project_id")
        actor = self._auth(actor, actor_proof)

        def do(d):
            rec = self._owned(d, project_id, actor)
            rev_no = rec["current"] if revision is None else revision
            if not isinstance(rev_no, int) or rev_no < 1 or rev_no > len(rec["revisions"]):
                raise VisualStudioError("unknown project revision")
            return copy.deepcopy(rec["revisions"][rev_no - 1]["graph"])
        return self._with_lock(do)

    def rollback(self, project_id: str, revision: int, actor: str, actor_proof=None) -> dict:
        project_id = _nonempty_str(project_id, "project_id")
        actor = self._auth(actor, actor_proof)
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise VisualStudioError("revision must be a positive integer")

        def do(d):
            rec = self._owned(d, project_id, actor)
            if revision > len(rec["revisions"]):
                raise VisualStudioError("unknown project revision")
            rec["current"] = revision
            return {"project_id": project_id, "current_revision": revision}
        return self._with_lock(do)

    def list_revisions(self, project_id: str, actor: str, actor_proof=None) -> list[dict]:
        project_id = _nonempty_str(project_id, "project_id")
        actor = self._auth(actor, actor_proof)

        def do(d):
            rec = self._owned(d, project_id, actor)
            return [{"revision": r["revision"], "at": r["at"]} for r in rec["revisions"]]
        return self._with_lock(do)
