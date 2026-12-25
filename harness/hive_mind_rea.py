#!/usr/bin/env python3
"""Aetherius ONE provider-neutral Hive Mind REA foundation.

Inherits the owner-original hive-mind-rea-template architecture: local-first,
hardware-aware model/provider fallback, preflight, idempotent activity records,
shared blackboard with provenance/contradictions, role-based collaborative team
assembly, isolated worktree leases, checkpoint/resume, consensus/minority
preservation, independent critics and recovery. Independent of Genesis runtime.
"""
from dataclasses import dataclass, field
from typing import Any
import copy

class HiveREAError(ValueError): pass

@dataclass(frozen=True)
class ProviderModel:
    model_id: str
    provider: str
    local: bool
    ram_gb: float
    tool_calling: bool = False
    priority: int = 100

def provider_fallback_chain(ram_gb: float, models: list[ProviderModel], allow_remote: bool = True) -> dict[str, Any]:
    eligible = [m for m in models if (m.local and m.ram_gb <= ram_gb) or (not m.local and allow_remote)]
    eligible.sort(key=lambda m: (not m.tool_calling, not m.local, m.priority, m.ram_gb, m.model_id))
    if not eligible: return {"ok": False, "chain": [], "reason": "no eligible provider/model"}
    return {"ok": True, "chain": [m.model_id for m in eligible], "selected": eligible[0].model_id, "provider": eligible[0].provider, "local_first": eligible[0].local}

class PreflightGate:
    def __init__(self, required: list[str], optional: list[str] | None = None):
        self.required = list(required); self.optional = list(optional or [])
    def check(self, available: dict[str, bool]) -> dict[str, Any]:
        failures = [k for k in self.required if not available.get(k, False)]
        warnings = [k for k in self.optional if not available.get(k, False)]
        return {"ok": not failures, "failures": failures, "warnings": warnings, "degraded": not failures and bool(warnings)}

class ActivityLedger:
    def __init__(self): self.records: dict[str, dict[str, Any]] = {}
    def begin(self, request_id: str, actor: str, action: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
        if not request_id: raise HiveREAError("request_id required")
        if request_id in self.records: return self.records[request_id], False
        rec = {"request_id": request_id, "actor": actor, "action": action, "payload": payload or {}, "status": "running", "result": None}
        self.records[request_id] = rec; return rec, True
    def finish(self, request_id: str, status: str, result: Any = None) -> dict[str, Any]:
        rec = self.records.get(request_id)
        if not rec: raise HiveREAError("unknown request_id")
        if rec["status"] == "completed": return rec
        rec["status"] = status; rec["result"] = result; return rec

@dataclass
class Fact:
    key: str
    value: Any
    source: str
    agent: str
    task_id: str
    revision: str
    confidence: float = 0.5

class Blackboard:
    def __init__(self): self.facts: list[Fact] = []; self.contradictions: list[dict[str, Any]] = []
    def write(self, fact: Fact) -> dict[str, Any]:
        if not (fact.source and fact.task_id and fact.revision): raise HiveREAError("provenance required")
        if not 0.0 <= fact.confidence <= 1.0: raise HiveREAError("invalid confidence")
        prior = [f for f in self.facts if f.key == fact.key and f.value != fact.value]
        self.facts.append(fact)
        cs = []
        for p in prior:
            c = {"key": fact.key, "existing": p.value, "incoming": fact.value, "existing_source": p.source, "incoming_source": fact.source}
            self.contradictions.append(c); cs.append(c)
        return {"ok": True, "contradictions": cs}

@dataclass
class Lease:
    path: str
    agent: str
    lease_id: str
    ttl: int = 300

class WorktreeLeaseRegistry:
    def __init__(self): self.active: dict[str, Lease] = {}
    def acquire(self, path: str, agent: str, lease_id: str, ttl: int = 300) -> Lease:
        if path in self.active and self.active[path].agent != agent:
            raise HiveREAError("worktree path already leased by " + self.active[path].agent)
        l = Lease(path=path, agent=agent, lease_id=lease_id, ttl=ttl); self.active[path] = l; return l
    def release(self, path: str, agent: str) -> None:
        if path in self.active:
            if self.active[path].agent != agent: raise HiveREAError("lease owner mismatch")
            del self.active[path]

@dataclass
class Role:
    role_id: str
    capabilities: set[str]
    kind: str = "specialist"

class TeamAssembler:
    def __init__(self): self.roles: dict[str, Role] = {}
    def add_role(self, role: Role) -> None:
        if role.role_id in self.roles: raise HiveREAError("duplicate role")
        self.roles[role.role_id] = role
    def assemble(self, required_capabilities: list[str]) -> dict[str, Any]:
        selected = []
        for cap in required_capabilities:
            matches = sorted([r for r in self.roles.values() if cap in r.capabilities], key=lambda r: (r.kind not in ("engineer","researcher","supervisor"), r.role_id))
            if not matches: raise HiveREAError("missing capability " + cap)
            selected.append({"capability": cap, "role_id": matches[0].role_id, "kind": matches[0].kind})
        if any(x["kind"] in ("engineer","researcher") for x in selected):
            reviewers = sorted([r for r in self.roles.values() if r.kind in ("critic","reviewer")], key=lambda r: r.role_id)
            if not reviewers: raise HiveREAError("independent critic/reviewer required")
            selected.append({"capability": "independent_review", "role_id": reviewers[0].role_id, "kind": reviewers[0].kind})
        return {"team": selected, "collaborative": len(selected) > 1}

@dataclass
class Task:
    task_id: str
    title: str
    capability: str
    dependencies: list[str] = field(default_factory=list)
    status: str = "pending"
    assigned_to: str | None = None
    attempts: int = 0
    result: Any = None

class TaskGraph:
    def __init__(self): self.tasks: dict[str, Task] = {}
    def add(self, task: Task) -> Task:
        if task.task_id in self.tasks: raise HiveREAError("duplicate task")
        for dep in task.dependencies:
            if dep not in self.tasks: raise HiveREAError("unknown dependency")
        self.tasks[task.task_id] = task; return task
    def claim(self, task_id: str, agent: str) -> Task:
        t = self.tasks[task_id]
        if t.status != "pending": raise HiveREAError("task not pending")
        if not all(self.tasks[d].status == "completed" for d in t.dependencies): raise HiveREAError("dependencies incomplete")
        t.status = "running"; t.assigned_to = agent; t.attempts += 1; return t
    def complete(self, task_id: str, result: Any = None) -> Task:
        t = self.tasks[task_id]; t.status = "completed"; t.result = result; return t
    def fail(self, task_id: str, reason: str, replacement: str | None = None) -> Task:
        t = self.tasks[task_id]
        if replacement:
            t.status = "running"; t.assigned_to = replacement; t.result = {"recovered_from": reason}
        else:
            t.status = "failed"; t.result = {"error": reason}
        return t

class UniversalHiveREA:
    def __init__(self, preflight: PreflightGate | None = None):
        self.blackboard = Blackboard(); self.activities = ActivityLedger(); self.leases = WorktreeLeaseRegistry(); self.tasks = TaskGraph(); self.team = TeamAssembler(); self.preflight = preflight or PreflightGate(["execution_harness"])
        self.checkpoints: list[dict[str, Any]] = []; self.minority: list[dict[str, Any]] = []
    def checkpoint(self, label: str, state: dict[str, Any]) -> dict[str, Any]:
        cp = {"id": "cp-%d" % (len(self.checkpoints)+1), "label": label, "state": copy.deepcopy(state), "tasks": copy.deepcopy({k: vars(v) for k,v in self.tasks.tasks.items()})}
        self.checkpoints.append(cp); return cp
    def resume(self, checkpoint_id: str) -> dict[str, Any]:
        cp = next((c for c in self.checkpoints if c["id"] == checkpoint_id), None)
        if not cp: raise HiveREAError("unknown checkpoint")
        for tid, td in cp["tasks"].items(): self.tasks.tasks[tid] = Task(**td)
        return {"resumed": True, "state": copy.deepcopy(cp["state"])}
    def consensus(self, proposals: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if not proposals: return {"decision": None, "status": "no_proposals", "minority": []}
        votes = {k: max(0.0, float(v.get("votes", 0))) for k,v in proposals.items()}
        total = sum(votes.values())
        if total <= 0: return {"decision": None, "status": "no_support", "minority": []}
        best = max(votes, key=votes.get); share = votes[best]/total
        minority = [{"proposal": k, "evidence": proposals[k].get("evidence")} for k in proposals if k != best]
        self.minority.extend(minority)
        return {"decision": best if share > 0.5 else None, "status": "consensus" if share > 0.5 else "unresolved_disagreement", "share": share, "minority": minority}
    def independent_verify(self, implementer: str, reviewer: str, artifact: Any) -> dict[str, Any]:
        if implementer == reviewer: raise HiveREAError("reviewer must be independent of implementer")
        return {"independent": True, "implementer": implementer, "reviewer": reviewer, "verified_presence": artifact is not None}
