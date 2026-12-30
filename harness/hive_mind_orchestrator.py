"""Hardened Aetherius ONE Hive Mind orchestration foundation (HM-F001..HM-F025).

This module is the provider-independent orchestration layer for Aetherius ONE.  It is
distinct from, and complementary to, the owner-original Hive Mind REA baseline
(``jayprophit/hive-mind-rea-template`` main ``151e7ef36bcfd7e68533ca43019669e829b4805e``,
see ``hive_mind_rea.py`` and ``docs/HIVE_MIND_OWNER_CROSSWALK.md``).

Security and durability properties:
* Budgets are *not* re-implemented here.  Reservation and settlement are executed inside
  the migrated authoritative ``BudgetService`` / ``JsonExecutionStore`` transaction using
  integer token units only.  Default global budget is zero (zero additional paid spend).
* All orchestration state (agents, tasks, audit, blackboard, handover, replay registry)
  lives in the same durable ``state/execution.json`` document as the authoritative budget.
* Every mutating operation authenticates the acting agent with a per-registration random
  token (only a SHA-256 token hash is persisted) and runs in one exclusive file-lock
  transaction.
* Delegation permission checks are fail-closed; parent authority and permission ceilings
  are enforced; duplicate task IDs require an equivalent request; terminal tasks cannot
  be re-settled; recovery re-validates policy and reconciles real cost conservatively.
* Handover actually changes the persisted current orchestrator after verifying current
  holder, target availability and explicit user selection.
* Consensus consumes authenticated per-voter ballots with evidence and quorum; cross-Hive
  messages use a persistent replay registry rather than caller-supplied state.

Pure standard library; Linux/WSL qualification is performed in GitHub Actions because
the iPad shell cannot create subprocesses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
import copy
import hashlib
import hmac
import json
import math
import os
import secrets
import time

try:
    from .budgets import BudgetError, BudgetService
    from .storage import JsonExecutionStore
except ImportError:  # direct module execution in tests
    from budgets import BudgetError, BudgetService
    from storage import JsonExecutionStore


class OrchestrationError(ValueError):
    pass


class PermissionDenied(OrchestrationError):
    pass


class BudgetExceeded(OrchestrationError):
    pass


CROSS_HIVE_PERMISSIONS = frozenset({"hive.message", "knowledge.share"})
TERMINAL_TASK_STATUSES = frozenset({"completed", "failed"})
RECOVERABLE_TASK_STATUSES = frozenset({"running", "recovered_running"})
HM_SCHEMA = "hive-mind-orchestration/v2"
MAX_CONSENSUS_WEIGHT = 100  # upper bound on a single voter's consensus weight
MAX_ACTIVE_STATUSES = frozenset({"running", "recovered_running", "executing"})


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _nonneg_int(value: Any, name: str, *, positive: bool = False) -> int:
    """Reject bool, float (including NaN/inf), strings and negative values."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise OrchestrationError("%s must be an integer token amount" % name)
    if value < 0 or (positive and value == 0):
        raise OrchestrationError("%s must be %s" % (name, "positive" if positive else "non-negative"))
    return value


def _nonempty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OrchestrationError("%s must be a non-empty string" % name)
    return value


def _string_set(values: Any, name: str) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple, set, frozenset)):
        raise OrchestrationError("%s must be a collection of strings" % name)
    out: set[str] = set()
    for v in values:
        out.add(_nonempty_str(v, name))
    return out


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class OrchestratorRegistry:
    """Extensible orchestrator discovery registry (HM-F022)."""

    def __init__(self) -> None:
        self._items: dict[str, dict[str, Any]] = {}

    def register(self, name: str, *, available: bool = True,
                 capabilities: list[str] | None = None) -> dict[str, Any]:
        name = _nonempty_str(name, "orchestrator name")
        if not isinstance(available, bool):
            raise OrchestrationError("available must be boolean")
        caps = sorted(_string_set(capabilities, "capabilities"))
        rec = {"name": name, "available": available, "capabilities": caps}
        self._items[name] = rec
        return dict(rec)

    def get(self, name: str) -> dict[str, Any] | None:
        item = self._items.get(name)
        return dict(item) if item else None

    def names(self) -> list[str]:
        return sorted(self._items)

    def available(self) -> list[str]:
        return sorted(k for k, v in self._items.items() if v["available"])


ORCHESTRATOR_REGISTRY = OrchestratorRegistry()
for _name, _caps in (
    ("genesis", ["native_hive_mind", "local_first", "orchestration"]),
    ("aetherius_one", ["provider_neutral", "orchestration", "engineering"]),
    ("claude", ["external_model"]),
    ("codex", ["external_model", "engineering"]),
    ("hermes", ["supervisor"]),
    ("opencode", ["engineering", "coding"]),
    ("manual", ["human"]),
):
    ORCHESTRATOR_REGISTRY.register(_name, capabilities=_caps)

# Compatibility export; discovery uses ORCHESTRATOR_REGISTRY, not this snapshot.
ORCHESTRATORS = set(ORCHESTRATOR_REGISTRY.names())


def register_orchestrator(name: str, *, available: bool = True,
                          capabilities: list[str] | None = None) -> dict[str, Any]:
    rec = ORCHESTRATOR_REGISTRY.register(name, available=available, capabilities=capabilities)
    ORCHESTRATORS.add(name)
    return rec


def select_orchestrator(available: set[str], requested: str | None = None,
                        genesis_active: bool = False) -> str:
    """Default to Genesis when active unless the user explicitly selects another."""
    if not isinstance(available, (set, frozenset, list, tuple)):
        raise OrchestrationError("available must be a collection")
    avail = set()
    for a in available:
        avail.add(_nonempty_str(a, "available orchestrator"))
    if requested is not None:
        if not isinstance(requested, str) or ORCHESTRATOR_REGISTRY.get(requested) is None:
            raise OrchestrationError("unknown orchestrator: " + str(requested))
        if requested not in avail or not ORCHESTRATOR_REGISTRY.get(requested)["available"]:
            raise OrchestrationError("requested orchestrator unavailable: " + requested)
        return requested
    if genesis_active and "genesis" in avail and ORCHESTRATOR_REGISTRY.get("genesis")["available"]:
        return "genesis"
    if "aetherius_one" in avail and ORCHESTRATOR_REGISTRY.get("aetherius_one")["available"]:
        return "aetherius_one"
    if "manual" in avail and ORCHESTRATOR_REGISTRY.get("manual")["available"]:
        return "manual"
    raise OrchestrationError("no orchestrator available")


@dataclass(frozen=True)
class AgentSession:
    agent_id: str
    provider: str
    token: str = field(repr=False)
    capabilities: frozenset[str]
    permissions: frozenset[str]
    budget_limit: int
    voting_weight: int | None = None


def _empty_state() -> dict[str, Any]:
    current = "genesis" if ORCHESTRATOR_REGISTRY.get("genesis")["available"] else "aetherius_one"
    return {
        "schema": HM_SCHEMA,
        "agents": {},
        "tasks": {},
        "audit": [],
        "memory": {},
        "blackboard": {"facts": [], "contradictions": []},
        "replay_registry": {},
        "cross_hive_messages": [],
        "consensus_records": [],
        "teams": {},
        "handover_checkpoints": [],
        "handover_generation": 0,
        "current_orchestrator": current,
        "updated_at": _now(),
    }


class UniversalHiveMind:
    """Durable, authenticated, budget-enforced orchestration for Aetherius ONE."""

    def __init__(self, root: str | None = None, *, max_depth: int = 5,
                 max_attempts: int = 3, budget_limit: int = 0,
                 owner_key: str | None = None,
                 adapters: dict[str, Callable[[dict[str, Any]], Any]] | None = None) -> None:
        self.max_depth = _nonneg_int(max_depth, "max_depth")
        self.max_attempts = _nonneg_int(max_attempts, "max_attempts", positive=True)
        self.budget_limit = _nonneg_int(budget_limit, "budget_limit")
        if root is None:
            root = os.environ.get("AETHERIUS_STATE_DIR") or os.path.join(os.getcwd(), "state", "hive-mind")
        self.root = _nonempty_str(str(root), "root")
        self.owner_key = owner_key
        # One authoritative execution document shared with BudgetService.
        self.budget = BudgetService(self.root, owner_key=owner_key, strict_owner=bool(owner_key))
        self.exec_store: JsonExecutionStore = self.budget.exec_store
        self.budget.set_limits({
            "global": self.budget_limit,
            "project": self.budget_limit,
            "task": self.budget_limit,
            "agent": self.budget_limit,
            "max_concurrent": None,
            "max_retries": self.max_attempts,
            "cooldown_seconds": 0,
        }, owner_key=owner_key)
        self.adapters: dict[str, Callable[[dict[str, Any]], Any]] = dict(adapters or {})
        self._transaction(lambda d, b, hm: None)

    # ------------------------------------------------------------------ state
    def _validate_state(self, hm: Any) -> dict[str, Any]:
        if not isinstance(hm, dict) or hm.get("schema") != HM_SCHEMA:
            raise OrchestrationError("invalid persisted hive-mind state schema")
        for key in ("agents", "tasks", "memory", "replay_registry", "teams"):
            if not isinstance(hm.get(key), dict):
                raise OrchestrationError("malformed hive-mind state: %s" % key)
        for key in ("audit", "cross_hive_messages", "consensus_records", "handover_checkpoints"):
            if not isinstance(hm.get(key), list):
                raise OrchestrationError("malformed hive-mind state: %s" % key)
        bb = hm.get("blackboard")
        if not isinstance(bb, dict) or not isinstance(bb.get("facts"), list) or not isinstance(bb.get("contradictions"), list):
            raise OrchestrationError("malformed hive-mind state: blackboard")
        if not isinstance(hm.get("handover_generation"), int) or isinstance(hm.get("handover_generation"), bool) or hm["handover_generation"] < 0:
            raise OrchestrationError("malformed hive-mind state: handover_generation")
        if not isinstance(hm.get("current_orchestrator"), str) or not hm["current_orchestrator"]:
            raise OrchestrationError("malformed hive-mind state: current_orchestrator")
        for aid, a in hm["agents"].items():
            if not isinstance(aid, str) or not isinstance(a, dict):
                raise OrchestrationError("malformed agent record")
            for f in ("provider", "token_hash"):
                if not isinstance(a.get(f), str) or not a[f]:
                    raise OrchestrationError("malformed agent field %s" % f)
            for f in ("capabilities", "permissions"):
                if not isinstance(a.get(f), list) or not all(isinstance(x, str) for x in a[f]):
                    raise OrchestrationError("malformed agent field %s" % f)
            if not isinstance(a.get("active"), bool):
                raise OrchestrationError("malformed agent active flag")
            _nonneg_int(a.get("budget_limit"), "agent budget_limit")
            a_weight = a.get("voting_weight")
            if a_weight is not None:
                _nonneg_int(a_weight, "agent voting_weight", positive=True)
                if a_weight > MAX_CONSENSUS_WEIGHT:
                    raise OrchestrationError("agent voting_weight exceeds maximum %d" % MAX_CONSENSUS_WEIGHT)
            if not isinstance(a.get("failed_tasks", []), list):
                raise OrchestrationError("malformed agent failed_tasks")
        for tid, t in hm["tasks"].items():
            if not isinstance(tid, str) or not isinstance(t, dict):
                raise OrchestrationError("malformed task record")
            for f in ("capability", "agent_id", "delegated_by", "status"):
                if not isinstance(t.get(f), str) or not t[f]:
                    raise OrchestrationError("malformed task field %s" % f)
            _nonneg_int(t.get("cost_estimate"), "task cost_estimate")
            _nonneg_int(t.get("attempts"), "task attempts")
            _nonneg_int(t.get("depth"), "task depth")
            if not isinstance(t.get("history"), list):
                raise OrchestrationError("malformed task history")
            if t.get("cost_actual") is not None:
                _nonneg_int(t.get("cost_actual"), "task cost_actual")
        return hm

    def _transaction(self, fn: Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], Any]) -> Any:
        def wrapped(d: dict[str, Any]) -> Any:
            b = d.get("budgets")
            if b is None:
                raise OrchestrationError("authoritative budget state missing")
            self.budget._validate_budget(b)
            hm = d.get("hive_mind")
            if hm is None:
                hm = _empty_state()
                d["hive_mind"] = hm
            self._validate_state(hm)
            result = fn(d, b, hm)
            self._validate_state(hm)
            self.budget._validate_budget(b)
            hm["updated_at"] = _now()
            b["updated_at"] = _now()
            return result

        return self.exec_store.transact(wrapped, internal=True)

    @staticmethod
    def _audit(hm: dict[str, Any], event: str, actor: str | None = None, **details: Any) -> None:
        hm["audit"].append({"at": _now(), "event": event, "actor": actor, "details": details})

    def _authenticate(self, hm: dict[str, Any], actor: str, token: str) -> dict[str, Any]:
        actor = _nonempty_str(actor, "actor")
        token = _nonempty_str(token, "actor_token")
        rec = hm["agents"].get(actor)
        if not isinstance(rec, dict) or not rec.get("active"):
            raise PermissionDenied("unknown or inactive actor")
        if not hmac.compare_digest(rec["token_hash"], _sha256_text(token)):
            raise PermissionDenied("actor authentication failed")
        return rec

    @staticmethod
    def _agent_view(rec: dict[str, Any]) -> dict[str, Any]:
        return {
            "agent_id": rec["agent_id"], "provider": rec["provider"],
            "capabilities": sorted(rec["capabilities"]),
            "permissions": sorted(rec["permissions"]),
            "budget_limit": rec["budget_limit"], "active": rec["active"],
            "voting_weight": rec.get("voting_weight"),
        }

    def _get_task(self, hm: dict[str, Any], task_id: str) -> dict[str, Any]:
        task_id = _nonempty_str(task_id, "task_id")
        task = hm["tasks"].get(task_id)
        if task is None:
            raise OrchestrationError("unknown task: " + task_id)
        return task

    def _assert_task_actor(self, hm: dict[str, Any], task: dict[str, Any], actor: str,
                           rec: dict[str, Any]) -> None:
        if actor != task["agent_id"] and "orchestrator.control" not in rec["permissions"]:
            raise PermissionDenied("actor does not own task and lacks orchestrator.control")

    def _ancestors(self, hm: dict[str, Any], task: dict[str, Any]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        cur = task
        while cur.get("parent_id"):
            pid = cur["parent_id"]
            if pid in seen:
                break
            seen.add(pid)
            parent = hm["tasks"].get(pid)
            if not parent:
                break
            if parent.get("agent_id"):
                out.append(parent["agent_id"])
            cur = parent
        return out

    def _agent_can_use_capability(self, rec: dict[str, Any], capability: str) -> bool:
        return capability in rec["capabilities"] and capability in rec["permissions"]

    def _agent_budget_available(self, b: dict[str, Any], rec: dict[str, Any]) -> int:
        aid = rec["agent_id"]
        used = b["usage"]["agent"].get(aid, 0)
        reserved = sum(r["estimate"] for r in b["reservations"].values()
                       if r.get("status") == "reserved" and r.get("agent") == aid)
        return max(0, rec["budget_limit"] - used - reserved)

    def _reserve(self, b: dict[str, Any], rec: dict[str, Any], task_id: str, cost: int) -> str | None:
        if cost == 0:
            return None
        if self._agent_budget_available(b, rec) < cost:
            raise BudgetExceeded("agent budget exceeded for %s" % rec["agent_id"])
        try:
            rid = self.budget._reserve_in(
                b, rec["agent_id"], task_id, project="hive_mind",
                estimate=cost, request_id=task_id, check_registry=False,
            )
        except BudgetError as e:
            raise BudgetExceeded(str(e)) from e
        return rid

    def _settle(self, b: dict[str, Any], task: dict[str, Any], actual: int | None) -> tuple[int, bool]:
        """Settle inside the caller's transaction. actual=None means conservative unknown cost."""
        rid = task.get("reservation_id")
        if rid is None:
            if actual not in (None, 0):
                raise BudgetExceeded("task has no reservation; non-zero spend cannot be settled")
            return 0, actual is None
        try:
            result = self.budget._reconcile_in(
                b, rid, actual_tokens=actual, request_id=task["task_id"],
            )
        except BudgetError as e:
            raise BudgetExceeded(str(e)) from e
        return int(result["charged"]), bool(result.get("conservative"))

    # ------------------------------------------------------------- registration
    def register_agent(self, agent_id: str, provider: str, capabilities: list[str],
                       permissions: list[str] | None = None,
                       budget_limit: int = 0,
                       voting_weight: int | None = None) -> AgentSession:
        agent_id = _nonempty_str(agent_id, "agent_id")
        provider = _nonempty_str(provider, "provider")
        caps = _string_set(capabilities, "capabilities")
        perms = _string_set(permissions, "permissions")
        limit = _nonneg_int(budget_limit, "budget_limit")
        if voting_weight is not None:
            voting_weight = _nonneg_int(voting_weight, "voting_weight", positive=True)
            if voting_weight > MAX_CONSENSUS_WEIGHT:
                raise OrchestrationError("voting_weight exceeds maximum %d" % MAX_CONSENSUS_WEIGHT)
        token = secrets.token_hex(24)

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> AgentSession:
            if agent_id in hm["agents"]:
                raise OrchestrationError("duplicate agent id: " + agent_id)
            rec = {
                "agent_id": agent_id, "provider": provider,
                "capabilities": sorted(caps), "permissions": sorted(perms),
                "budget_limit": limit, "active": True,
                "voting_weight": voting_weight,
                "token_hash": _sha256_text(token), "failed_tasks": [],
                "registered_at": _now(),
            }
            hm["agents"][agent_id] = rec
            self._lookup_agent(hm, agent_id)  # internal integrity check
            self._audit(hm, "register_agent", agent_id, provider=provider,
                        capabilities=sorted(caps), permissions=sorted(perms), budget_limit=limit,
                        voting_weight=voting_weight)
            return AgentSession(agent_id, provider, token, frozenset(caps), frozenset(perms), limit,
                                voting_weight=voting_weight)

        return self._transaction(do)

    def _lookup_agent(self, hm: dict[str, Any], agent_id: str) -> dict[str, Any]:
        rec = hm["agents"].get(agent_id)
        if rec is None:
            raise OrchestrationError("unknown agent: " + str(agent_id))
        rec.setdefault("agent_id", agent_id)
        return rec

    def get_agent(self, agent_id: str) -> dict[str, Any]:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            return self._agent_view(self._lookup_agent(hm, agent_id))
        return self._transaction(do)

    def set_agent_active(self, actor: str, actor_token: str, target_agent: str, active: bool) -> dict[str, Any]:
        if not isinstance(active, bool):
            raise OrchestrationError("active must be boolean")
        target_agent = _nonempty_str(target_agent, "target_agent")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            if actor != target_agent and "orchestrator.control" not in rec["permissions"]:
                raise PermissionDenied("only self or orchestrator.control may change active state")
            t = self._lookup_agent(hm, target_agent)
            t["active"] = active
            self._audit(hm, "set_agent_active", actor, target_agent=target_agent, active=active)
            return self._agent_view(t)
        return self._transaction(do)

    # --------------------------------------------------------------- delegation
    def delegate(self, task_id: str, capability: str, delegator: str, agent_id: str,
                 cost: int = 0, parent_id: str | None = None,
                 actor_token: str | None = None) -> dict[str, Any]:
        task_id = _nonempty_str(task_id, "task_id")
        capability = _nonempty_str(capability, "capability")
        delegator = _nonempty_str(delegator, "delegator")
        agent_id = _nonempty_str(agent_id, "agent_id")
        cost = _nonneg_int(cost, "cost")
        if parent_id is not None:
            parent_id = _nonempty_str(parent_id, "parent_id")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            drec = self._authenticate(hm, delegator, actor_token or "")
            if delegator == agent_id:
                raise OrchestrationError("self-delegation is prohibited")
            target = self._lookup_agent(hm, agent_id)
            if not target.get("active"):
                raise OrchestrationError("agent inactive: " + agent_id)
            if not self._agent_can_use_capability(target, capability):
                raise PermissionDenied("target agent lacks capability/permission: " + capability)
            if capability not in drec["permissions"]:
                raise PermissionDenied("delegator lacks permission for capability: " + capability)
            if "delegate" not in drec["permissions"] and "delegate" not in drec["capabilities"]:
                raise PermissionDenied("delegator lacks delegation authority")
            depth = 0
            parent = None
            if parent_id is not None:
                parent = self._get_task(hm, parent_id)
                if parent["status"] not in RECOVERABLE_TASK_STATUSES:
                    raise OrchestrationError("parent task is not active")
                if parent["agent_id"] != delegator and "orchestrator.control" not in drec["permissions"]:
                    raise PermissionDenied("delegator does not own parent task")
                prec = self._lookup_agent(hm, parent["agent_id"])
                if capability not in prec["permissions"]:
                    raise PermissionDenied("capability exceeds parent permission ceiling")
                depth = parent["depth"] + 1
                if depth > self.max_depth:
                    raise OrchestrationError("delegation depth exceeded")
                if agent_id in self._ancestors(hm, parent) or agent_id == parent["agent_id"]:
                    raise OrchestrationError("circular delegation detected")
            # Duplicate task IDs are only idempotent for an authenticated equivalent request.
            if task_id in hm["tasks"]:
                existing = hm["tasks"][task_id]
                equivalence = (
                    existing["capability"] == capability,
                    existing.get("parent_id") == parent_id,
                    existing["agent_id"] == agent_id,
                    existing["cost_estimate"] == cost,
                    existing["delegated_by"] == delegator,
                )
                if all(equivalence):
                    return copy.deepcopy(existing)
                raise OrchestrationError("duplicate task id with non-equivalent request: " + task_id)
            rid = self._reserve(b, target, task_id, cost)
            task = {
                "task_id": task_id, "capability": capability,
                "parent_id": parent_id, "agent_id": agent_id,
                "delegated_by": delegator, "status": "running",
                "cost_estimate": cost, "cost_actual": None,
                "reservation_id": rid, "attempts": 1, "depth": depth,
                "history": [{"at": _now(), "event": "delegated", "agent": agent_id,
                             "delegator": delegator, "cost": cost}],
                "result": None, "failed_agents": [], "execution_count": 0,
            }
            hm["tasks"][task_id] = task
            self._audit(hm, "delegate", delegator, task_id=task_id, agent_id=agent_id,
                        capability=capability, cost=cost, parent_id=parent_id, depth=depth)
            return copy.deepcopy(task)

        return self._transaction(do)

    # --------------------------------------------------------- completion/failure
    def complete(self, task_id: str, actor: str, actor_token: str,
                 *, spent: int | None = None, result: Any = None) -> dict[str, Any]:
        task_id = _nonempty_str(task_id, "task_id")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            task = self._get_task(hm, task_id)
            self._assert_task_actor(hm, task, actor, rec)
            if task["status"] not in RECOVERABLE_TASK_STATUSES:
                raise OrchestrationError("task is not in a completable state: " + task["status"])
            actual = task["cost_estimate"] if spent is None else _nonneg_int(spent, "spent")
            if actual > task["cost_estimate"]:
                raise BudgetExceeded("settlement exceeds reserved estimate (no budget overspend)")
            try:
                json.dumps(result, allow_nan=False)
            except (TypeError, ValueError) as e:
                raise OrchestrationError("result must be finite JSON-serialisable data") from e
            charged, conservative = self._settle(b, task, actual)
            task["status"] = "completed"
            task["cost_actual"] = charged
            task["result"] = copy.deepcopy(result)
            task["history"].append({"at": _now(), "event": "completed", "agent": actor,
                                    "spent": charged, "conservative": conservative})
            self._audit(hm, "complete", actor, task_id=task_id, spent=charged,
                        conservative=conservative)
            return copy.deepcopy(task)

        return self._transaction(do)

    def fail(self, task_id: str, actor: str, actor_token: str, reason: str,
             *, actual_cost: int | None = None) -> dict[str, Any]:
        """Record failure and optionally recover. actual_cost=None keeps full reservation charged."""
        task_id = _nonempty_str(task_id, "task_id")
        reason = _nonempty_str(reason, "reason")
        if actual_cost is not None:
            actual_cost = _nonneg_int(actual_cost, "actual_cost")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            task = self._get_task(hm, task_id)
            self._assert_task_actor(hm, task, actor, rec)
            if task["status"] not in RECOVERABLE_TASK_STATUSES:
                raise OrchestrationError("task is terminal or not running: " + task["status"])
            if actual_cost is not None and actual_cost > task["cost_estimate"]:
                raise BudgetExceeded("actual_cost exceeds reserved estimate")
            charged, conservative = self._settle(b, task, actual_cost)
            original_agent = task["agent_id"]
            task["failed_agents"].append(original_agent)
            task["cost_actual"] = charged
            task["attempts"] += 1
            task["history"].append({"at": _now(), "event": "failed", "agent": original_agent,
                                    "reason": reason, "charged": charged,
                                    "conservative": conservative})
            self._audit(hm, "fail", actor, task_id=task_id, reason=reason,
                        charged=charged, conservative=conservative)
            replacement = None
            if task["attempts"] <= self.max_attempts:
                delegator = self._lookup_agent(hm, task["delegated_by"])
                delegator_active = bool(delegator.get("active")) and (
                    task["capability"] in delegator["permissions"]
                    or "orchestrator.control" in delegator["permissions"])
                if delegator_active:
                    for aid in sorted(hm["agents"]):
                        cand = hm["agents"][aid]
                        if not cand.get("active") or aid in task["failed_agents"]:
                            continue
                        if aid in self._ancestors(hm, task):
                            continue
                        if not self._agent_can_use_capability(cand, task["capability"]):
                            continue
                        if self._agent_budget_available(b, cand) < task["cost_estimate"]:
                            continue
                        try:
                            rid = self._reserve(b, cand, task_id, task["cost_estimate"])
                        except BudgetExceeded:
                            continue
                        replacement = (aid, rid)
                        break
            if replacement:
                aid, rid = replacement
                task["agent_id"] = aid
                task["reservation_id"] = rid
                task["status"] = "recovered_running"
                task["history"].append({"at": _now(), "event": "reassigned", "agent": aid,
                                        "cost_reserved": task["cost_estimate"]})
                self._audit(hm, "recover", actor, task_id=task_id, to_agent=aid,
                            reason=reason, cost_reserved=task["cost_estimate"])
            else:
                task["status"] = "failed"
                task["reservation_id"] = None
                task["history"].append({"at": _now(), "event": "terminal_failed",
                                        "reason": reason})
            return copy.deepcopy(task)

        return self._transaction(do)

    # ------------------------------------------------------------------ consensus
    def consensus(self, ballots: dict[str, dict[str, Any]], *, quorum: int = 1) -> dict[str, Any]:
        """Authenticated per-voter ballots: {agent_id: {token, choice, weight?, evidence}}."""
        quorum = _nonneg_int(quorum, "quorum", positive=True)
        if not isinstance(ballots, dict) or not ballots:
            raise OrchestrationError("ballots must be a non-empty mapping of agent_id -> ballot")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            if len(ballots) < quorum:
                raise OrchestrationError("quorum not met")
            tallies: dict[str, int] = {}
            evidence_by_choice: dict[str, list[dict[str, Any]]] = {}
            voters: list[str] = []
            for aid in sorted(ballots):
                ballot = ballots[aid]
                if not isinstance(ballot, dict):
                    raise OrchestrationError("ballot must be an object")
                rec = self._authenticate(hm, aid, ballot.get("token", ""))
                choice = _nonempty_str(ballot.get("choice"), "ballot choice")
                supplied = ballot.get("weight", None)
                policy_weight = rec.get("voting_weight")
                if policy_weight is not None:
                    # registered policy weight controls the ballot; a caller may
                    # restate it but never override it
                    if supplied is not None:
                        supplied = _nonneg_int(supplied, "ballot weight", positive=True)
                        if supplied != policy_weight:
                            raise OrchestrationError(
                                "ballot weight %d does not match registered voting_weight %d for %s"
                                % (supplied, policy_weight, aid))
                    weight = _nonneg_int(policy_weight, "voting_weight", positive=True)
                else:
                    weight = _nonneg_int(supplied if supplied is not None else 1,
                                         "ballot weight", positive=True)
                if weight > MAX_CONSENSUS_WEIGHT:
                    raise OrchestrationError(
                        "ballot weight exceeds maximum %d" % MAX_CONSENSUS_WEIGHT)
                evidence = _nonempty_str(ballot.get("evidence"), "ballot evidence")
                voters.append(aid)
                tallies[choice] = tallies.get(choice, 0) + weight
                evidence_by_choice.setdefault(choice, []).append(
                    {"agent": aid, "weight": weight, "evidence": evidence})
            total = sum(tallies.values())
            best = sorted(tallies.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            share = tallies[best] / float(total)
            status = "consensus" if share > 0.5 else "unresolved"
            minority = [
                {"choice": c, "weight": w, "evidence": evidence_by_choice[c]}
                for c, w in sorted(tallies.items()) if c != best
            ]
            record = {
                "decision": best if status == "consensus" else None,
                "status": status, "tally": dict(sorted(tallies.items())),
                "share": share, "quorum": quorum, "voters": voters,
                "minority": copy.deepcopy(minority),
            }
            hm["consensus_records"].append({"at": _now(), **copy.deepcopy(record)})
            self._audit(hm, "consensus", None, status=status, voters=voters,
                        tally=record["tally"], quorum=quorum)
            return record

        return self._transaction(do)

    # ------------------------------------------------------------------ handover
    def handover(self, task_id: str, from_orchestrator: str, to_orchestrator: str,
                 actor: str, actor_token: str, *, user_selected: bool = False) -> dict[str, Any]:
        from_orchestrator = _nonempty_str(from_orchestrator, "from_orchestrator")
        to_orchestrator = _nonempty_str(to_orchestrator, "to_orchestrator")
        task_id = _nonempty_str(task_id, "task_id")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            if "orchestrator.handover" not in rec["permissions"]:
                raise PermissionDenied("actor lacks orchestrator.handover permission")
            if user_selected is not True:
                raise PermissionDenied("explicit user selection is required for orchestration handover")
            task = self._get_task(hm, task_id)
            if hm["current_orchestrator"] != from_orchestrator:
                raise OrchestrationError("from_orchestrator is not the current authoritative orchestrator")
            target = ORCHESTRATOR_REGISTRY.get(to_orchestrator)
            if target is None:
                raise OrchestrationError("unknown target orchestrator: " + to_orchestrator)
            if not target["available"]:
                raise OrchestrationError("target orchestrator unavailable: " + to_orchestrator)
            if task["status"] not in RECOVERABLE_TASK_STATUSES:
                raise OrchestrationError("task is not active for handover")
            hm["handover_generation"] += 1
            hm["current_orchestrator"] = to_orchestrator
            checkpoint = {
                "checkpoint_id": "hcp-%d" % hm["handover_generation"],
                "task_id": task_id, "task": copy.deepcopy(task),
                "from": from_orchestrator, "to": to_orchestrator,
                "generation": hm["handover_generation"],
                "current_orchestrator": to_orchestrator,
                "user_selected": True, "at": _now(),
            }
            hm["handover_checkpoints"].append(copy.deepcopy(checkpoint))
            task["history"].append({"at": _now(), "event": "handover",
                                    "from": from_orchestrator, "to": to_orchestrator,
                                    "generation": hm["handover_generation"]})
            self._audit(hm, "handover", actor, task_id=task_id,
                        from_orchestrator=from_orchestrator,
                        to_orchestrator=to_orchestrator,
                        generation=hm["handover_generation"])
            return checkpoint

        return self._transaction(do)

    # ------------------------------------------------------------ cross-Hive bus
    def cross_hive_message(self, payload: dict[str, Any], permission: str, actor: str,
                           actor_token: str, *, depth: int = 0,
                           seen: set[str] | None = None) -> dict[str, Any]:
        """Authenticated cross-Hive message with persistent replay protection."""
        _ = seen  # caller-supplied replay state is intentionally ignored
        if not isinstance(payload, dict):
            raise OrchestrationError("payload must be an object")
        message_id = _nonempty_str(payload.get("message_id"), "message_id")
        if not isinstance(permission, str) or permission not in CROSS_HIVE_PERMISSIONS:
            raise PermissionDenied("unknown cross-hive permission")
        depth = _nonneg_int(depth, "depth")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            if permission not in rec["permissions"]:
                raise PermissionDenied("sender lacks cross-hive permission: " + permission)
            if depth > self.max_depth:
                raise OrchestrationError("cross-hive loop/depth exceeded")
            if message_id in hm["replay_registry"]:
                raise OrchestrationError("duplicate/replayed cross-hive message")
            record = {
                "message_id": message_id, "sender": actor, "permission": permission,
                "depth": depth, "payload_digest": hashlib.sha256(
                    json.dumps(payload, sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode("utf-8")).hexdigest(),
                "at": _now(),
            }
            hm["replay_registry"][message_id] = record
            hm["cross_hive_messages"].append(copy.deepcopy(record))
            self._audit(hm, "cross_hive_message", actor, message_id=message_id,
                        permission=permission, depth=depth)
            return copy.deepcopy(record)

        return self._transaction(do)

    # -------------------------------------------------- shared memory/blackboard
    def blackboard_write(self, actor: str, actor_token: str, key: str, value: Any,
                         *, source: str, confidence: float = 0.5,
                         task_id: str | None = None) -> dict[str, Any]:
        key = _nonempty_str(key, "key")
        source = _nonempty_str(source, "source")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise OrchestrationError("confidence must be a finite number in [0,1]")
        if not math.isfinite(float(confidence)) or not (0.0 <= float(confidence) <= 1.0):
            raise OrchestrationError("confidence must be a finite number in [0,1]")
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise OrchestrationError("blackboard value must be finite JSON-serialisable data") from e

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            self._authenticate(hm, actor, actor_token)
            if task_id is not None:
                task_id_s = _nonempty_str(task_id, "task_id")
                self._get_task(hm, task_id_s)
            fact = {"key": key, "value": copy.deepcopy(value), "source": source,
                    "agent": actor, "task_id": task_id, "confidence": float(confidence),
                    "at": _now()}
            contradictions = []
            for prior in hm["blackboard"]["facts"]:
                if prior["key"] == key and prior["value"] != value:
                    c = {"key": key, "existing": copy.deepcopy(prior["value"]),
                         "existing_source": prior["source"], "incoming": copy.deepcopy(value),
                         "incoming_source": source, "at": _now()}
                    hm["blackboard"]["contradictions"].append(c)
                    contradictions.append(copy.deepcopy(c))
            hm["blackboard"]["facts"].append(fact)
            self._audit(hm, "blackboard_write", actor, key=key, source=source,
                        contradictions=len(contradictions))
            return {"fact": copy.deepcopy(fact), "contradictions": contradictions}

        return self._transaction(do)

    def blackboard_read(self, key: str | None = None) -> list[dict[str, Any]]:
        if key is not None:
            key = _nonempty_str(key, "key")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> list[dict[str, Any]]:
            return [copy.deepcopy(f) for f in hm["blackboard"]["facts"]
                    if key is None or f["key"] == key]
        return self._transaction(do)

    def remember(self, actor: str, actor_token: str, key: str, value: Any) -> dict[str, Any]:
        key = _nonempty_str(key, "key")
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise OrchestrationError("memory value must be finite JSON-serialisable data") from e

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            self._authenticate(hm, actor, actor_token)
            rec = {"key": key, "value": copy.deepcopy(value), "agent": actor, "at": _now()}
            hm["memory"][key] = rec
            self._audit(hm, "remember", actor, key=key)
            return copy.deepcopy(rec)
        return self._transaction(do)

    def recall(self, key: str | None = None) -> Any:
        if key is not None:
            key = _nonempty_str(key, "key")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> Any:
            if key is None:
                return copy.deepcopy(hm["memory"])
            rec = hm["memory"].get(key)
            return copy.deepcopy(rec) if rec else None
        return self._transaction(do)

    # --------------------------------------------------------------- team/provider
    def assemble_team(self, required_capabilities: list[str], actor: str,
                      actor_token: str) -> dict[str, Any]:
        caps = sorted(_string_set(required_capabilities, "required_capabilities"))
        if not caps:
            raise OrchestrationError("required_capabilities must not be empty")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            if not ({"plan", "delegate", "orchestrator.plan"} & set(rec["permissions"])):
                raise PermissionDenied("actor cannot assemble teams")
            chosen: dict[str, str] = {}
            used: set[str] = set()
            for cap in caps:
                candidates = [aid for aid in sorted(hm["agents"])
                              if hm["agents"][aid].get("active")
                              and self._agent_can_use_capability(hm["agents"][aid], cap)]
                if not candidates:
                    raise OrchestrationError("missing capability for team: " + cap)
                pick = next((a for a in candidates if a not in used), candidates[0])
                chosen[cap] = pick
                used.add(pick)
            implementers = {aid for cap, aid in chosen.items()
                            if cap not in ("review", "critique", "critic")}
            critics = [aid for aid in sorted(hm["agents"])
                       if hm["agents"][aid].get("active")
                       and self._agent_can_use_capability(hm["agents"][aid], "review")
                       and aid not in implementers]
            team_id = "team-%d" % (len(hm["teams"]) + 1)
            team = {"team_id": team_id, "requested_by": actor, "roles": chosen,
                    "independent_critic": critics[0] if critics else None,
                    "collaborative": len(set(chosen.values())) > 1 or bool(critics),
                    "at": _now()}
            hm["teams"][team_id] = team
            self._audit(hm, "assemble_team", actor, team_id=team_id, roles=chosen,
                        independent_critic=team["independent_critic"])
            return copy.deepcopy(team)
        return self._transaction(do)

    def register_provider_adapter(self, provider: str, adapter: Callable[[dict[str, Any]], Any],
                                  actor: str, actor_token: str) -> None:
        provider = _nonempty_str(provider, "provider")
        if not callable(adapter):
            raise OrchestrationError("provider adapter must be callable")

        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> None:
            rec = self._authenticate(hm, actor, actor_token)
            if "provider.register" not in rec["permissions"] and "orchestrator.control" not in rec["permissions"]:
                raise PermissionDenied("actor cannot register provider adapters")
            self.adapters[provider] = adapter
            self._audit(hm, "register_provider_adapter", actor, provider=provider)
        self._transaction(do)

    def execute_task(self, task_id: str, actor: str, actor_token: str, prompt: str) -> dict[str, Any]:
        """Invoke the assigned provider adapter outside the store lock, then persist result."""
        task_id = _nonempty_str(task_id, "task_id")
        prompt = _nonempty_str(prompt, "prompt")

        def prepare(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            rec = self._authenticate(hm, actor, actor_token)
            task = self._get_task(hm, task_id)
            self._assert_task_actor(hm, task, actor, rec)
            if task["status"] not in RECOVERABLE_TASK_STATUSES:
                raise OrchestrationError("task not executable in status: " + task["status"])
            agent = self._lookup_agent(hm, task["agent_id"])
            adapter = self.adapters.get(agent["provider"])
            if adapter is None:
                raise OrchestrationError("no provider adapter registered for " + agent["provider"])
            task["status"] = "executing"
            task["history"].append({"at": _now(), "event": "execution_started",
                                    "agent": task["agent_id"]})
            self._audit(hm, "execution_started", actor, task_id=task_id,
                        provider=agent["provider"])
            return {"task": copy.deepcopy(task), "provider": agent["provider"]}

        prepared = self._transaction(prepare)
        try:
            result = self.adapters[prepared["provider"]]({
                "task_id": task_id, "prompt": prompt,
                "task": prepared["task"],
            })
        except Exception as e:
            def undo(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> None:
                task = hm["tasks"].get(task_id)
                if task and task.get("status") == "executing":
                    task["status"] = "running"
                    task["history"].append({"at": _now(), "event": "execution_error",
                                            "error": type(e).__name__})
                    self._audit(hm, "execution_error", actor, task_id=task_id,
                                provider=prepared["provider"], error=type(e).__name__)
            try:
                self._transaction(undo)
            finally:
                raise OrchestrationError("provider adapter failed: " + type(e).__name__) from e

        def finish(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            task = hm["tasks"].get(task_id)
            if task is None or task.get("status") != "executing":
                raise OrchestrationError("task state changed while adapter executed")
            try:
                json.dumps(result, allow_nan=False)
            except (TypeError, ValueError) as e:
                task["status"] = "running"
                raise OrchestrationError("adapter result not finite JSON data") from e
            task["status"] = "running"
            task["result"] = copy.deepcopy(result)
            task["execution_count"] += 1
            task["history"].append({"at": _now(), "event": "execution_completed",
                                    "provider": prepared["provider"]})
            self._audit(hm, "execution_completed", task["agent_id"], task_id=task_id,
                        provider=prepared["provider"])
            return copy.deepcopy(task)

        return self._transaction(finish)

    # -------------------------------------------------------------------- read API
    def current_orchestrator(self) -> str:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> str:
            return hm["current_orchestrator"]
        return self._transaction(do)

    def get_task(self, task_id: str) -> dict[str, Any]:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            return copy.deepcopy(self._get_task(hm, task_id))
        return self._transaction(do)

    def state_snapshot(self) -> dict[str, Any]:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            # Never expose token hashes or plaintext tokens.
            out = copy.deepcopy(hm)
            for a in out["agents"].values():
                a.pop("token_hash", None)
            return out
        return self._transaction(do)

    def audit_log(self) -> list[dict[str, Any]]:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> list[dict[str, Any]]:
            return copy.deepcopy(hm["audit"])
        return self._transaction(do)

    def budget_status(self, agent_id: str | None = None) -> dict[str, Any]:
        def do(d: dict[str, Any], b: dict[str, Any], hm: dict[str, Any]) -> dict[str, Any]:
            if agent_id is not None:
                rec = self._lookup_agent(hm, agent_id)
                used = b["usage"]["agent"].get(agent_id, 0)
                reserved = sum(r["estimate"] for r in b["reservations"].values()
                               if r.get("status") == "reserved" and r.get("agent") == agent_id)
                return {"agent_id": agent_id, "limit": rec["budget_limit"], "used": used,
                        "reserved": reserved,
                        "available": max(0, rec["budget_limit"] - used - reserved)}
            used = b["usage"]["global"]
            reserved = sum(r["estimate"] for r in b["reservations"].values()
                           if r.get("status") == "reserved")
            limit = b["limits"]["global"]
            return {"scope": "global", "limit": limit, "used": used, "reserved": reserved,
                    "available": None if limit is None else max(0, limit - used - reserved)}
        return self._transaction(do)
