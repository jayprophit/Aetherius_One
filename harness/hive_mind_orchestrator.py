#!/usr/bin/env python3
"""Dual Hive Mind / universal orchestration policy and execution primitives.

Provider-independent Aetherius ONE orchestration layer with explicit Genesis
default when Genesis is active, permission/budget enforcement, safe handover,
circular-delegation prevention, consensus and failure recovery. Pure stdlib.
"""
from dataclasses import dataclass, field
from typing import Any

ORCHESTRATORS = {"genesis", "aetherius_one", "claude", "codex", "hermes", "opencode", "manual"}

class OrchestrationError(ValueError): pass
class PermissionDenied(OrchestrationError): pass
class BudgetExceeded(OrchestrationError): pass

@dataclass
class Budget:
    limit: float
    spent: float = 0.0
    reserved: float = 0.0
    def available(self) -> float:
        return max(0.0, self.limit - self.spent - self.reserved)
    def reserve(self, amount: float) -> None:
        if amount < 0 or not isinstance(amount, (int, float)): raise BudgetExceeded("invalid amount")
        if amount > self.available() + 1e-9: raise BudgetExceeded("budget exceeded")
        self.reserved += amount
    def settle(self, reserved: float, spent: float) -> None:
        if reserved < 0 or spent < 0 or reserved > self.reserved + 1e-9: raise BudgetExceeded("invalid settlement")
        self.reserved -= reserved
        if spent > self.available() + reserved + 1e-9: raise BudgetExceeded("settlement exceeds budget")
        self.spent += spent

def select_orchestrator(available: set[str], requested: str | None = None, genesis_active: bool = False) -> str:
    """Default to Genesis when active, unless user explicitly selects another valid orchestrator."""
    if requested is not None:
        if requested not in ORCHESTRATORS:
            raise OrchestrationError("unknown orchestrator: " + str(requested))
        if requested not in available:
            raise OrchestrationError("requested orchestrator unavailable: " + requested)
        return requested
    if genesis_active and "genesis" in available:
        return "genesis"
    if "aetherius_one" in available:
        return "aetherius_one"
    if "manual" in available:
        return "manual"
    raise OrchestrationError("no orchestrator available")

@dataclass
class Agent:
    agent_id: str
    provider: str
    capabilities: set[str]
    budget: Budget = field(default_factory=lambda: Budget(100.0))
    active: bool = True
    permissions: set[str] = field(default_factory=set)

@dataclass
class Task:
    task_id: str
    capability: str
    parent_id: str | None = None
    agent_id: str | None = None
    status: str = "pending"
    cost: float = 0.0
    attempts: int = 0
    depth: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)

class UniversalHiveMind:
    def __init__(self, max_depth: int = 5, max_attempts: int = 3):
        self.agents: dict[str, Agent] = {}
        self.tasks: dict[str, Task] = {}
        self.audit: list[dict[str, Any]] = []
        self.max_depth = max_depth
        self.max_attempts = max_attempts
        self.memory: dict[str, dict[str, Any]] = {}
        self._handover_generation = 0

    def register_agent(self, agent_id: str, provider: str, capabilities: list[str], permissions: list[str] | None = None, budget_limit: float = 100.0) -> Agent:
        if not agent_id or agent_id in self.agents: raise OrchestrationError("invalid or duplicate agent")
        agent = Agent(agent_id=agent_id, provider=provider, capabilities=set(capabilities), permissions=set(permissions or []), budget=Budget(float(budget_limit)))
        self.agents[agent_id] = agent
        self.memory[agent_id] = {}
        self._log("register_agent", agent_id=agent_id, provider=provider)
        return agent

    def _log(self, event: str, **kw: Any) -> None:
        self.audit.append({"event": event, **kw})

    def delegate(self, task_id: str, capability: str, delegator: str, agent_id: str, cost: float = 0.0, parent_id: str | None = None) -> Task:
        if task_id in self.tasks:
            return self.tasks[task_id]
        if delegator not in self.agents: raise PermissionDenied("unknown delegator")
        if agent_id not in self.agents: raise OrchestrationError("unknown agent")
        agent = self.agents[agent_id]
        if not agent.active: raise OrchestrationError("agent inactive")
        if capability not in agent.capabilities: raise PermissionDenied("agent lacks capability " + capability)
        if capability not in self.agents[delegator].permissions and self.agents[delegator].capabilities:
            # delegator may delegate only capabilities it itself is permitted to delegate
            if capability not in self.agents[delegator].permissions:
                raise PermissionDenied("delegator lacks permission for " + capability)
        if parent_id:
            if parent_id not in self.tasks: raise OrchestrationError("unknown parent task")
            parent = self.tasks[parent_id]
            if parent.agent_id == agent_id: raise OrchestrationError("circular self-delegation")
            if agent_id in self._ancestors(parent): raise OrchestrationError("circular delegation detected")
            depth = parent.depth + 1
            if depth > self.max_depth: raise OrchestrationError("delegation depth exceeded")
            # propagate permission ceiling from parent
            allowed = set(parent_cap for parent_cap in self.agents[parent.agent_id].permissions) if parent.agent_id in self.agents else set()
            if allowed and capability not in allowed and capability not in self.agents[parent.agent_id].capabilities:
                raise PermissionDenied("delegation exceeds parent permission")
        else:
            depth = 0
        agent.budget.reserve(cost)
        task = Task(task_id=task_id, capability=capability, parent_id=parent_id, agent_id=agent_id, status="running", cost=cost, attempts=1, depth=depth)
        self.tasks[task_id] = task
        self._log("delegate", task_id=task_id, from_agent=delegator, to_agent=agent_id, capability=capability, cost=cost, depth=depth)
        return task

    def _ancestors(self, task: Task) -> set[str]:
        out = set(); cur = task
        while cur and cur.parent_id:
            parent = self.tasks.get(cur.parent_id)
            if not parent: break
            if parent.agent_id: out.add(parent.agent_id)
            cur = parent
        return out

    def complete(self, task_id: str, spent: float | None = None, result: Any = None) -> Task:
        task = self.tasks[task_id]
        agent = self.agents[task.agent_id]
        actual = task.cost if spent is None else spent
        agent.budget.reserve(0)
        agent.budget.settle(task.cost, actual)
        task.status = "completed"; task.cost = actual
        task.history.append({"status": "completed", "agent": task.agent_id, "spent": actual, "result": result})
        self._log("complete", task_id=task_id, agent=task.agent_id, spent=actual)
        return task

    def fail(self, task_id: str, reason: str) -> Task:
        task = self.tasks[task_id]
        original = self.agents[task.agent_id]
        original.budget.settle(task.cost, 0.0)
        task.history.append({"status": "failed", "agent": task.agent_id, "reason": reason})
        task.attempts += 1
        replacement = None
        if task.attempts <= self.max_attempts:
            for aid, a in self.agents.items():
                if aid == task.agent_id or not a.active: continue
                if task.capability in a.capabilities and a.budget.available() >= task.cost:
                    # Ensure no circular relation with previous agents
                    if aid in self._ancestors(task): continue
                    replacement = a; break
        if replacement:
            replacement.budget.reserve(task.cost)
            task.agent_id = replacement.agent_id
            task.status = "recovered_running"
            task.history.append({"status": "reassigned", "agent": replacement.agent_id})
            self._log("recover", task_id=task_id, to_agent=replacement.agent_id, reason=reason)
        else:
            task.status = "failed"
            self._log("failed", task_id=task_id, reason=reason)
        return task

    def consensus(self, votes: dict[str, float]) -> dict[str, Any]:
        if not votes: return {"decision": None, "status": "no_votes", "tally": {}}
        total = sum(max(0.0, float(v)) for v in votes.values())
        if total <= 0: return {"decision": None, "status": "no_support", "tally": {}}
        tally = {k: float(v)/total for k, v in votes.items()}
        best = max(tally, key=tally.get)
        status = "consensus" if tally[best] > 0.5 else "unresolved"
        return {"decision": best if status == "consensus" else None, "status": status, "tally": tally}

    def handover(self, task_id: str, from_orchestrator: str, to_orchestrator: str, actor: str) -> dict[str, Any]:
        if task_id not in self.tasks: raise OrchestrationError("unknown task")
        if to_orchestrator not in ORCHESTRATORS: raise OrchestrationError("unknown target orchestrator")
        task = self.tasks[task_id]
        permitted = self.agents[actor].permissions if actor in self.agents else set()
        if "orchestrator.handover" not in permitted:
            raise PermissionDenied("actor lacks orchestrator.handover permission")
        self._handover_generation += 1
        checkpoint = {"task_id": task_id, "status": task.status, "agent_id": task.agent_id, "parent_id": task.parent_id,
                      "cost": task.cost, "attempts": task.attempts, "depth": task.depth, "history": list(task.history),
                      "from": from_orchestrator, "to": to_orchestrator, "generation": self._handover_generation}
        # permissions are preserved by reference, never expanded by handover
        self._log("handover", **checkpoint)
        return checkpoint

    def cross_hive_message(self, payload: dict[str, Any], permission: str, seen: set[str] | None = None, depth: int = 0) -> dict[str, Any]:
        if permission not in ORCHESTRATORS and permission not in {"hive.message", "knowledge.share"}:
            raise PermissionDenied("unknown cross-hive permission")
        if depth > self.max_depth: raise OrchestrationError("cross-hive loop/depth exceeded")
        seen = set() if seen is None else set(seen)
        msg_id = payload.get("message_id")
        if not isinstance(msg_id, str) or not msg_id: raise OrchestrationError("message_id required")
        if msg_id in seen: raise OrchestrationError("duplicate/circular cross-hive message")
        seen.add(msg_id)
        self._log("cross_hive_message", message_id=msg_id, permission=permission, depth=depth)
        return {"message_id": msg_id, "permission": permission, "depth": depth, "seen": sorted(seen)}
