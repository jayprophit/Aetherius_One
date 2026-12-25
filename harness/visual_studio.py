"""Universal visual development foundation for Aetherius ONE.

Executable vertical slice (Phase 1-2):
* versioned canonical typed graph IR shared by visual, code, touch and AI modes;
* extensible block registry with real implementations behind every runnable block;
* typed connection validation, cycle rejection and bounded pure feedback loops;
* execution integrated with the authoritative migrated Policy and Approvals services
  (no competing permission or budget authority);
* durable project graph storage, version history and rollback using JsonStore;
* custom unsupported source is preserved as a non-executable custom-code block, never
  claimed as losslessly converted to visual blocks.

Pure standard library. Independent qualification remains outstanding; tests are
implementer self-tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable
import copy
import json
import math
import os
import re
import time

try:
    from .policy import Policy, PolicyError
    from .approvals import Approvals, ApprovalError
    from .store import JsonStore
except ImportError:  # direct test import
    from policy import Policy, PolicyError
    from approvals import Approvals, ApprovalError
    from store import JsonStore

GRAPH_SCHEMA = "aetherius-visual-graph/v1"
REGISTRY_SCHEMA = "aetherius-block-registry/v1"
PROJECT_STORE_SCHEMA = "aetherius-visual-projects/v1"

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


def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise VisualExecutionError("%s must be an integer" % name)
    return value


def _is_finite_json(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_is_finite_json(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_finite_json(v) for k, v in value.items())
    return False


def value_matches_type(value: Any, type_name: str) -> bool:
    if type_name == "any":
        return _is_finite_json(value)
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
    if type_name == "text":
        return isinstance(value, str)
    if type_name == "json":
        return _is_finite_json(value)
    if type_name == "list":
        return isinstance(value, list)
    if type_name == "binary":
        return isinstance(value, (bytes, bytearray))
    if type_name in ("execution", "event", "permission", "approval", "path", "ternary",
                     "quantum", "physical", "energy", "material", "error"):
        return isinstance(value, (str, dict, int, float, bool)) or value is None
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
    direction: str  # "input" | "output"
    required: bool = True
    default: Any = _MISSING

    def __post_init__(self):
        if self.direction not in ("input", "output"):
            raise BlockRegistryError("port direction must be input or output")
        if self.type not in DATA_TYPES:
            raise BlockRegistryError("unknown port type: %s" % self.type)
        if not NODE_ID_RE.match(self.name or ""):
            raise BlockRegistryError("invalid port name: %r" % (self.name,))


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
    status: str = "implemented"  # implemented | experimental | specified_not_implemented | preserved_custom_code
    pure: bool = True
    cost_tokens: int = 0
    licence: str = "AGPL-3.0-or-later"
    provenance: str = "owner-original"
    documentation: str = ""
    tests: tuple[str, ...] = ()

    def __post_init__(self):
        if not BLOCK_ID_RE.match(self.block_id or ""):
            raise BlockRegistryError("invalid block id: %r" % (self.block_id,))
        if not VERSION_RE.match(self.version or ""):
            raise BlockRegistryError("invalid block version: %r" % (self.version,))
        if self.status not in ("implemented", "experimental", "specified_not_implemented", "preserved_custom_code"):
            raise BlockRegistryError("invalid block status: %r" % self.status)
        if self.status in ("implemented", "experimental") and not callable(self.implementation):
            raise BlockRegistryError("executable block %s requires a real implementation" % self.block_id)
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
        return self.status == "implemented" and callable(self.implementation)

    def manifest(self) -> dict:
        return {
            "block_id": self.block_id, "name": self.name, "description": self.description,
            "category": self.category, "version": self.version, "executable": self.executable,
            "status": self.status, "pure": self.pure, "action": self.action,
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

    def register(self, block: BlockDefinition) -> BlockDefinition:
        if not isinstance(block, BlockDefinition):
            raise BlockRegistryError("register requires BlockDefinition")
        versions = self._blocks.setdefault(block.block_id, {})
        if block.version in versions:
            raise BlockRegistryError("duplicate block version: %s@%s" % (block.block_id, block.version))
        versions[block.version] = block
        return block

    def get(self, block_id: str, version: str | None = None) -> BlockDefinition:
        versions = self._blocks.get(block_id)
        if not versions:
            raise BlockRegistryError("unknown block: %s" % block_id)
        if version is not None:
            if version not in versions:
                raise BlockRegistryError("unknown block version: %s@%s" % (block_id, version))
            return versions[version]
        # deterministic highest semantic version
        def key(v):
            return tuple(int(x) for x in v.split("."))
        return versions[sorted(versions, key=key)[-1]]

    def list_blocks(self, category: str | None = None, executable_only: bool = False) -> list[dict]:
        out = []
        for bid in sorted(self._blocks):
            block = self.get(bid)
            if category is not None and block.category != category:
                continue
            if executable_only and not block.executable:
                continue
            out.append(block.manifest())
        return out

    def manifest(self) -> dict:
        return {"schema": REGISTRY_SCHEMA, "blocks": self.list_blocks()}


class ExecutionContext:
    """Runtime state supplied to block implementations."""

    def __init__(self, *, workspace: str | None, variables: dict, adapters: dict,
                 project_id: str, node_id: str):
        self.workspace = workspace
        self.variables = variables
        self.adapters = adapters
        self.project_id = project_id
        self.node_id = node_id

    def resolve_workspace_path(self, relative: str) -> str:
        if not self.workspace:
            raise VisualExecutionError("file block requires an authorised workspace")
        relative = _nonempty_str(relative, "path")
        if os.path.isabs(relative):
            raise VisualExecutionError("workspace path must be relative")
        root = os.path.realpath(self.workspace)
        target = os.path.realpath(os.path.join(root, relative))
        if not (target == root or target.startswith(root + os.sep)):
            raise VisualExecutionError("path escapes authorised workspace")
        return target


# --------------------------------------------------------------------------- blocks
def _vals(ctx: ExecutionContext, inputs: dict) -> dict:
    return inputs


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
    if op == ">":
        out = a > b
    elif op == ">=":
        out = a >= b
    elif op == "<":
        out = a < b
    elif op == "<=":
        out = a <= b
    elif op == "==":
        out = a == b
    else:
        raise VisualExecutionError("unknown comparison operator")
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
    path = ctx.resolve_workspace_path(params.get("path"))
    if not os.path.isfile(path):
        raise VisualExecutionError("file not found")
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise VisualExecutionError("file exceeds 1MB text block limit")
    with open(path, "r", encoding="utf-8") as f:
        return {"text": f.read()}


def _impl_write_text(params, inputs, ctx):
    path = ctx.resolve_workspace_path(params.get("path"))
    text = _nonempty_str(inputs["text"], "text") if not isinstance(inputs["text"], str) else inputs["text"]
    if len(text.encode("utf-8")) > MAX_FILE_BYTES:
        raise VisualExecutionError("text exceeds 1MB block limit")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return {"path": os.path.relpath(path, os.path.realpath(ctx.workspace))}


def _impl_ai_invoke(params, inputs, ctx):
    adapter_name = _nonempty_str(params.get("adapter"), "adapter")
    adapter = ctx.adapters.get(adapter_name)
    if adapter is None:
        raise VisualExecutionError("AI adapter not registered: " + adapter_name)
    prompt = inputs["prompt"]
    if not isinstance(prompt, str):
        raise VisualExecutionError("prompt must be text")
    result = adapter({"prompt": prompt, "project_id": ctx.project_id, "node_id": ctx.node_id})
    try:
        json.dumps(result, allow_nan=False)
    except (TypeError, ValueError) as e:
        raise VisualExecutionError("AI adapter returned non-finite/non-serialisable result") from e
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


def default_registry() -> BlockRegistry:
    r = BlockRegistry()

    def add(block_id, name, category, desc, inputs, outputs, impl, *, params=None,
            action="read_file", pure=True, status="implemented", version="1.0.0"):
        r.register(BlockDefinition(
            block_id=block_id, name=name, description=desc, category=category, version=version,
            inputs=tuple(inputs), outputs=tuple(outputs), implementation=impl,
            parameters=params or {}, action=action, status=status, pure=pure,
        ))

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
        params={"path": {"type": "path", "required": True}}, action="read_file")
    add("core.files.write_text", "Write text file", "files", "Write a UTF-8 text file inside the authorised workspace.",
        [p("text", "text", "input")], [p("path", "path", "output")], _impl_write_text,
        params={"path": {"type": "path", "required": True}}, action="write_file", pure=False)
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
    # Preserved custom source is explicit and non-executable by this engine.
    r.register(BlockDefinition(
        block_id="core.code.custom", name="Custom code (preserved)", description=(
            "Preserves unsupported source code verbatim. Not executed by the visual engine; "
            "execution must go through an authorised code execution harness."),
        category="programming", version="1.0.0", inputs=(), outputs=(), implementation=None,
        parameters={"language": {"type": "text", "default": "unknown"},
                    "source": {"type": "text", "required": True}},
        action="write_file", status="preserved_custom_code", pure=False))
    # Explicitly non-executable placeholders are visible but cannot be run.
    r.register(BlockDefinition(
        block_id="core.quantum.circuit", name="Quantum circuit (specified, not implemented)",
        description="Planned quantum circuit block; no executable backend is attached.",
        category="quantum", version="0.1.0", inputs=(), outputs=(), implementation=None,
        parameters={}, action="read_file", status="specified_not_implemented", pure=False))
    return r


# --------------------------------------------------------------------------- graph validation
def switch_mode(graph: dict, new_mode: str) -> dict:
    if new_mode not in DEV_MODES:
        raise GraphValidationError("unknown development mode: " + str(new_mode))
    out = copy.deepcopy(graph)
    out["mode"] = new_mode
    history = out.setdefault("mode_history", [])
    history.append({"at": _now(), "mode": new_mode})
    return out


def validate_graph(graph: dict, registry: BlockRegistry | None = None,
                   *, max_feedback_iterations: int = 10) -> dict:
    registry = registry or default_registry()
    if not isinstance(graph, dict) or graph.get("schema") != GRAPH_SCHEMA:
        raise GraphValidationError("invalid graph schema")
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
        if not isinstance(bid, str):
            raise GraphValidationError("node block_id required")
        block = registry.get(bid, node.get("version"))
        if block.status not in ("implemented", "experimental", "preserved_custom_code", "specified_not_implemented"):
            raise GraphValidationError("invalid block status")
        params = node.get("params", {})
        if not isinstance(params, dict):
            raise GraphValidationError("node params must be an object")
        for pname, value in params.items():
            if pname not in block.parameters:
                raise GraphValidationError("unknown parameter %s on %s" % (pname, nid))
            spec = block.parameters[pname]
            if not value_matches_type(value, spec["type"]):
                raise GraphValidationError("parameter %s on %s has wrong type" % (pname, nid))
        for pname, spec in block.parameters.items():
            if spec.get("required") and pname not in params:
                raise GraphValidationError("missing required parameter %s on %s" % (pname, nid))
        node_map[nid] = (node, block)
    edge_ids = set()
    adjacency = {nid: [] for nid in node_map}
    incoming = {nid: [] for nid in node_map}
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
        sp = edge.get("from_port")
        dp = edge.get("to_port")
        snode, sblock = node_map[src]
        dnode, dblock = node_map[dst]
        sport = next((p for p in sblock.outputs if p.name == sp), None)
        dport = next((p for p in dblock.inputs if p.name == dp), None)
        if sport is None:
            raise GraphValidationError("unknown output port: %s.%s" % (src, sp))
        if dport is None:
            raise GraphValidationError("unknown input port: %s.%s" % (dst, dp))
        if kind == "execution":
            if sport.type != "execution" or dport.type != "execution":
                raise GraphValidationError("execution connection requires execution ports")
        else:
            if sport.type == "execution" or dport.type == "execution":
                raise GraphValidationError("execution ports require execution connection")
            if kind == "condition" and not types_compatible(dport.type, "boolean") and dport.type != "any":
                raise GraphValidationError("condition connection requires boolean/any input")
            if kind == "security" and dport.type not in ("permission", "approval", "any"):
                raise GraphValidationError("security connection requires permission/approval/any input")
            if kind == "physical" and dport.type not in ("physical", "energy", "material", "any"):
                raise GraphValidationError("physical connection requires physical/energy/material/any input")
            if not types_compatible(dport.type, sport.type):
                raise GraphValidationError("incompatible connection types: %s -> %s" % (sport.type, dport.type))
        if kind == "feedback":
            mi = edge.get("max_iterations")
            if isinstance(mi, bool) or not isinstance(mi, int) or mi <= 0 or mi > _MAX_FEEDBACK_LIMIT:
                raise GraphValidationError("feedback edge requires bounded max_iterations 1..%d" % _MAX_FEEDBACK_LIMIT)
            if mi > max_feedback_iterations:
                raise GraphValidationError("feedback max_iterations exceeds engine limit")
            feedback_edges.append(edge)
        else:
            adjacency[src].append(dst)
            incoming[dst].append(edge)
    # Non-feedback cycles are rejected.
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
        for nid, (node, block) in node_map.items():
            if not block.pure:
                raise GraphValidationError("feedback graphs may contain only pure blocks; %s is impure" % nid)
    order = []

    def topo(n):
        state[n] = 2
        for nxt in adjacency[n]:
            if state.get(nxt) != 2:
                topo(nxt)
        order.append(n)
    # compute topo via Kahn for clear deterministic order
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
                queue.append(d)
                queue.sort()
    if len(order) != len(node_map):
        raise GraphValidationError("cycle detected")
    return {"order": order, "nodes": node_map, "edges": edges, "feedback_edges": feedback_edges}


# --------------------------------------------------------------------------- execution
class VisualExecutionEngine:
    """Executes canonical visual graphs under the authoritative Policy/Approvals services."""

    def __init__(self, root: str, *, agent: str = "genesis", workspace: str | None = None,
                 registry: BlockRegistry | None = None, adapters: dict | None = None,
                 policy: Policy | None = None, approvals: Approvals | None = None,
                 max_feedback_iterations: int = 10):
        self.root = os.path.abspath(root)
        self.agent = _nonempty_str(agent, "agent")
        self.workspace = os.path.realpath(workspace) if workspace else None
        self.registry = registry or default_registry()
        self.adapters = dict(adapters or {})
        self.policy = policy or Policy(self.root)
        self.approvals = approvals or Approvals(self.root)
        if isinstance(max_feedback_iterations, bool) or not isinstance(max_feedback_iterations, int) or not (1 <= max_feedback_iterations <= _MAX_FEEDBACK_LIMIT):
            raise VisualStudioError("max_feedback_iterations must be 1..%d" % _MAX_FEEDBACK_LIMIT)
        self.max_feedback_iterations = max_feedback_iterations

    def _authorise(self, block: BlockDefinition, project_id: str, approval_ids: dict, node_id: str):
        decision = self.policy.check(self.agent, block.action)
        if decision == "deny":
            raise VisualPermissionDenied("policy denies action %s for %s" % (block.action, self.agent))
        if decision == "needs_approval":
            aid = approval_ids.get(node_id) if isinstance(approval_ids, dict) else None
            if not isinstance(aid, str) or not aid:
                raise VisualPermissionDenied("owner approval required for action %s on node %s" % (block.action, node_id))
            try:
                ok = self.approvals.consume(aid, self.agent, block.action, task=project_id)
            except ApprovalError as e:
                raise VisualPermissionDenied("approval validation failed: %s" % e) from e
            if not ok:
                raise VisualPermissionDenied("owner approval rejected or already consumed")

    def _evaluate_node(self, node, block, input_values, ctx):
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
        try:
            result = block.implementation(params, inputs, ctx)
        except VisualExecutionError:
            raise
        except Exception as e:
            raise VisualExecutionError("block %s failed: %s" % (block.block_id, e)) from e
        if not isinstance(result, dict):
            raise VisualExecutionError("block %s returned malformed result" % block.block_id)
        outputs = {}
        for port in block.outputs:
            if port.name not in result:
                raise VisualExecutionError("block %s missing output %s" % (block.block_id, port.name))
            val = result[port.name]
            if not value_matches_type(val, port.type):
                raise VisualExecutionError("block %s output %s has wrong type" % (block.block_id, port.name))
            outputs[port.name] = val
        return outputs

    def execute(self, graph: dict, *, variables: dict | None = None,
                approval_ids: dict | None = None) -> dict:
        plan = validate_graph(graph, self.registry, max_feedback_iterations=self.max_feedback_iterations)
        node_map = plan["nodes"]
        order = plan["order"]
        edges = plan["edges"]
        feedback = plan["feedback_edges"]
        # Fail closed before side effects if any node is non-executable.
        for nid, (node, block) in node_map.items():
            if not block.executable:
                raise NotExecutableError("block %s is not executable (status=%s)" % (block.block_id, block.status))
        project_id = graph["project"]["id"]
        approvals = approval_ids or {}
        # Authorise all nodes up-front before any block runs; action checks happen once per execution pass.
        for nid, (node, block) in node_map.items():
            self._authorise(block, project_id, approvals, nid)
        if feedback:
            for edge in feedback:
                self._authorise(node_map[edge["to"]][1], project_id, approvals, edge["to"])
        vars_state = copy.deepcopy(variables or {})
        incoming_edges = {nid: [e for e in edges if e["to"] == nid and e["connection_type"] != "feedback"]
                          for nid in node_map}
        feedback_in = {nid: [e for e in feedback if e["to"] == nid] for nid in node_map}
        outputs: dict[str, dict] = {}
        executed_order = []
        passes = 1 if not feedback else max(e["max_iterations"] for e in feedback)
        prev_outputs = {}
        for pass_index in range(1, passes + 1):
            current_pass = {}
            for nid in order:
                node, block = node_map[nid]
                vals = {}
                for e in incoming_edges[nid]:
                    src = e["from"]
                    if src not in current_pass:
                        raise VisualExecutionError("internal data dependency order error")
                    vals[e["to_port"]] = current_pass[src][e["from_port"]]
                for e in feedback_in[nid]:
                    if pass_index == 1:
                        vals[e["to_port"]] = copy.deepcopy(e.get("initial", None))
                    else:
                        vals[e["to_port"]] = prev_outputs[e["from"]][e["from_port"]]
                ctx = ExecutionContext(workspace=self.workspace, variables=vars_state,
                                       adapters=self.adapters, project_id=project_id, node_id=nid)
                current_pass[nid] = self._evaluate_node(node, block, vals, ctx)
                executed_order.append({"pass": pass_index, "node": nid, "block": block.block_id})
            outputs = current_pass
            if feedback and pass_index > 1:
                try:
                    stable = json.dumps(current_pass, sort_keys=True, allow_nan=False) == json.dumps(prev_outputs, sort_keys=True, allow_nan=False)
                except (TypeError, ValueError):
                    stable = False
                if stable:
                    break
            prev_outputs = current_pass
        # Collect labelled node outputs and final variable state.
        result = {
            "project_id": project_id, "mode": graph.get("mode", "no_code"),
            "passes": max(e["pass"] for e in executed_order), "executed": executed_order,
            "outputs": copy.deepcopy(outputs), "variables": copy.deepcopy(vars_state),
        }
        return result


# --------------------------------------------------------------------------- project store
class VisualProjectStore:
    """Durable visual project graphs with immutable revision history and rollback."""

    DOC = "visual_projects"

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.store = JsonStore(self.root)

    def _read(self):
        d = self.store.read(self.DOC, None)
        if d is None:
            return {"schema": PROJECT_STORE_SCHEMA, "projects": {}}
        if not isinstance(d, dict) or d.get("schema") != PROJECT_STORE_SCHEMA:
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

    def save(self, project_id: str, graph: dict, registry: BlockRegistry | None = None) -> dict:
        project_id = _nonempty_str(project_id, "project_id")
        if not isinstance(graph, dict):
            raise VisualStudioError("graph must be an object")
        validate_graph(graph, registry or default_registry())
        if graph.get("project", {}).get("id") != project_id:
            raise VisualStudioError("project_id does not match graph.project.id")

        def do(d):
            rec = d["projects"].setdefault(project_id, {"id": project_id, "revisions": [], "current": None})
            rev_no = len(rec["revisions"]) + 1
            revision = {"revision": rev_no, "at": _now(), "graph": copy.deepcopy(graph)}
            rec["revisions"].append(revision)
            rec["current"] = rev_no
            return {"project_id": project_id, "revision": rev_no}
        return self._with_lock(do)

    def get(self, project_id: str, revision: int | None = None) -> dict:
        project_id = _nonempty_str(project_id, "project_id")

        def do(d):
            rec = d["projects"].get(project_id)
            if not rec:
                raise VisualStudioError("unknown visual project: " + project_id)
            rev_no = rec["current"] if revision is None else revision
            if not isinstance(rev_no, int) or rev_no < 1 or rev_no > len(rec["revisions"]):
                raise VisualStudioError("unknown project revision")
            return copy.deepcopy(rec["revisions"][rev_no - 1]["graph"])
        return self._with_lock(do)

    def rollback(self, project_id: str, revision: int) -> dict:
        project_id = _nonempty_str(project_id, "project_id")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise VisualStudioError("revision must be a positive integer")

        def do(d):
            rec = d["projects"].get(project_id)
            if not rec:
                raise VisualStudioError("unknown visual project: " + project_id)
            if revision > len(rec["revisions"]):
                raise VisualStudioError("unknown project revision")
            rec["current"] = revision
            return {"project_id": project_id, "current_revision": revision}
        return self._with_lock(do)

    def list_revisions(self, project_id: str) -> list[dict]:
        project_id = _nonempty_str(project_id, "project_id")

        def do(d):
            rec = d["projects"].get(project_id)
            if not rec:
                raise VisualStudioError("unknown visual project: " + project_id)
            return [{"revision": r["revision"], "at": r["at"]} for r in rec["revisions"]]
        return self._with_lock(do)
