"""JARVIS text command router (MVP) — maps short natural-language commands to harness actions.
Deterministic intent matching via harness/decision.py rules; no model call needed.
Routes: status | tasks | task <id> | route [tier] | help | unknown."""
import json, os, re
from . import dashboard, decision, providers

INTENT_RULES = [
    {"id": "status", "when": {"path": "text", "op": "matches", "value": r"(?i)^\s*(status|mission control|how are things|overview)\b"}, "answer": "status"},
    {"id": "tasks", "when": {"path": "text", "op": "matches", "value": r"(?i)^\s*(tasks|list tasks|show tasks)\b"}, "answer": "tasks"},
    {"id": "task", "when": {"path": "text", "op": "matches", "value": r"(?i)^\s*(task|show task|task status)\s+TASK-\d+"}, "answer": "task"},
    {"id": "route", "when": {"path": "text", "op": "matches", "value": r"(?i)^\s*route(\s+(primary|advanced|free))?\b"}, "answer": "route"},
    {"id": "help", "when": {"path": "text", "op": "matches", "value": r"(?i)^\s*(help|what can you do|commands)\b"}, "answer": "help"},
]

def parse(text):
    r = decision.evaluate_laya({"text": text or ""}, {"id": "intent", "type": "text", "choices": ["status", "tasks", "task", "route", "help"]}, INTENT_RULES)
    return r["answer"] if not r["unknown"] else "unknown"

def handle(text, repo_root, state_root):
    intent = parse(text)
    if intent == "status":
        snap = dashboard.snapshot(repo_root, state_root)
        r, h = snap["registries"], snap["harness"]
        return {"intent": intent, "reply": "%d requirement IDs, %d patent candidates, %d capability records; %d harness task(s) (%s); %d audit events." % (r["inf_total"], r["pat_total"], r["cap_total"], h["tasks"], ", ".join("%s:%d" % kv for kv in h["status"].items()) or "none", h["audit_events"])}
    if intent == "tasks":
        p = os.path.join(state_root, "state", "tasks.json")
        try: ts = json.load(open(p, encoding="utf-8")).get("tasks", {})
        except Exception: ts = {}
        return {"intent": intent, "reply": "\n".join("%s [%s] %s" % (t["id"], t["status"], t.get("title", "")[:60]) for t in ts.values()) or "No tasks yet.", "tasks": list(ts.values())}
    if intent == "task":
        m = re.search(r"TASK-\d+", text, flags=re.I)
        tid = m.group(0).upper() if m else None
        p = os.path.join(state_root, "state", "tasks.json")
        try: t = json.load(open(p, encoding="utf-8")).get("tasks", {}).get(tid)
        except Exception: t = None
        return {"intent": intent, "reply": json.dumps(t, indent=2) if t else "No such task %s" % tid, "task": t}
    if intent == "route":
        m = re.search(r"\b(primary|advanced|free)\b", text, flags=re.I)
        tier = m.group(1).lower() if m else "primary"
        c = providers.ProviderRegistry().candidates(tier=tier)
        return {"intent": intent, "reply": " -> ".join("%s/%s" % (x["provider"], x["model"]) for x in c) or "no permitted provider", "candidates": c, "tier": tier}
    if intent == "help":
        return {"intent": intent, "reply": "Commands: status · tasks · task TASK-0001 · route [primary|advanced|free] · help"}
    return {"intent": "unknown", "reply": "I did not recognise that command. Try: status, tasks, task TASK-0001, route, help."}

def cli(text, repo_root, state_root):
    return handle(text, repo_root, state_root)
