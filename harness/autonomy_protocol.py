"""Adaptive autonomous engineering protocol v3 runtime (deterministic)."""
from __future__ import annotations
import time

DEFAULT_POLICY = {
    "execution_depth": "adaptive", "max_transient_retries": 3, "stagnation_threshold": 5,
    "parallel_workers": True, "publish_authorised_changes": True, "additional_independent_review": True,
    "mandatory_verification_gates": "enforced", "continuous_learning": True, "additional_spend_limit_gbp": 0,
    "checkpoint_and_recovery": "enforced", "protect_user_changes": True, "acceptance_evidence_required": True,
    "emergency_stop": "enforced", "bypass_governance": "prohibited",
}
LOOPS = ["strategic", "knowledge_ingestion", "project", "creation", "engineering", "correction", "tool_execution", "continuous_improvement"]
MODES = ["fast", "standard", "deep", "critical", "experimental", "recovery", "maintenance", "release"]
MANDATORY_GATES = ["security", "testing", "independent_verification", "acceptance", "authorisation"]

def choose_mode(complexity="normal", risk="low", reversibility="reversible", security_sensitive=False, recovering=False):
    if recovering: return "recovery"
    if security_sensitive or risk in ("high", "critical"): return "critical"
    if complexity in ("architecture", "complex", "deep"): return "deep"
    if risk == "low" and reversibility == "reversible" and complexity in ("small", "normal"): return "fast"
    return "standard"

class AutonomyRuntime:
    def __init__(self, policy=None, clock=None):
        p = dict(DEFAULT_POLICY)
        if policy: p.update(policy)
        if p.get("bypass_governance") not in (None, False, "prohibited"):
            raise ValueError("governance bypass is prohibited")
        if p.get("additional_spend_limit_gbp", 0) != 0:
            raise ValueError("Stage 79 autonomy runtime permits only additional_spend_limit_gbp=0 until separately authorised")
        if p.get("mandatory_verification_gates") != "enforced":
            raise ValueError("mandatory verification gates must remain enforced")
        self.policy = p; self.clock = clock or time.time; self.tasks = {}; self.events = []
    def register_task(self, task_id, *, mode="standard", risk="low", checkpoint=None):
        if mode not in MODES and mode != "adaptive": raise ValueError("unknown mode")
        self.tasks[task_id] = {"task_id": task_id, "mode": mode, "risk": risk, "attempts": 0,
                               "signatures": [], "status": "created", "checkpoint": checkpoint,
                               "retry_blocked": False, "strategy_change_required": False}
        return dict(self.tasks[task_id])
    def record_attempt(self, task_id, success, error_signature=None, checkpoint=None):
        t = self.tasks[task_id]; t["attempts"] += 1
        if checkpoint is not None: t["checkpoint"] = checkpoint
        if success:
            t["status"] = "succeeded"; t["strategy_change_required"] = False
        else:
            t["status"] = "failed"; sig = str(error_signature or "unknown"); t["signatures"].append(sig)
            if len(t["signatures"]) >= self.policy["stagnation_threshold"] and len(set(t["signatures"][-self.policy["stagnation_threshold"]:])) == 1:
                t["strategy_change_required"] = True
            t["retry_blocked"] = t["attempts"] >= self.policy["max_transient_retries"]
        return dict(t)
    def may_retry(self, task_id):
        t = self.tasks[task_id]
        return bool(not t["retry_blocked"] and not t["strategy_change_required"] and t["status"] == "failed")
    def requires_strategy_change(self, task_id):
        return bool(self.tasks[task_id]["strategy_change_required"])
    def can_advance_gate(self, task_id, gates):
        """Mandatory gates cannot be skipped by any mode."""
        passed = set(gates or [])
        missing = [g for g in MANDATORY_GATES if g not in passed]
        return {"allowed": not missing, "missing": missing, "mode": self.tasks[task_id]["mode"]}
    def loops(self): return list(LOOPS)
