"""Craft Anything MVP — turn a REA spec (or owner requirement) into a harness task tree with
acceptance criteria. Clean-room rules: reconstruction is original work from the spec; no source copied."""
import json

CLEAN_ROOM_RULES = [
    "Original implementation only; do not copy source, branding or assets from the analysed target",
    "Licence check before adopting any third-party engine, asset or dataset",
    "Every artefact gets a manifest, a functional test and a reviewer verdict before completion",
]

def _criteria(spec):
    inv = spec.get("inventory", {}) if isinstance(spec, dict) else {}
    langs = spec.get("languages") or inv.get("languages") or {}
    prim = next(iter(langs), None) or "target"
    return {
        "scope": "original clean-room implementation of the REA spec for %s" % (spec.get("target", "target") if isinstance(spec, dict) else "target"),
        "must": [
            "Deliver a module covering the primary documented behaviours (%s)" % prim,
            "Provide automated tests (stdlib unittest) that run on the iPad without subprocesses",
            "Evidence files recorded in the harness before any completion claim",
            "Independent reviewer verdict PASS recorded via harness verify()",
            "License/asset check recorded (or explicitly 'none used')",
        ],
        "must_not": ["execute or import code from the analysed target", "copy target source/branding/assets"],
    }

def plan_from_spec(board, spec, parent_agent="genesis", client_key_prefix="craft"):
    """Create a parent task + child tasks (implementation, tests, evidence/review) in a TaskBoard.
    Idempotent via client keys (re-planning returns the same task ids)."""
    name = spec.get("target", "target") if isinstance(spec, dict) else str(spec)[:40]
    crit = _criteria(spec if isinstance(spec, dict) else {})
    parent = board.create("Craft Anything: rebuild %s (clean-room)" % name, agent=parent_agent,
                          acceptance=[crit["scope"]] + crit["must"], client_key="%s:%s:parent" % (client_key_prefix, name))
    children = []
    for i, title in enumerate([
        "Design review of REA spec + implementation plan",
        "Implement clean-room modules",
        "Write automated tests and run them on device",
        "Security/licence review and evidence packaging",
        "Independent reviewer verification",
    ]):
        t = board.create("Craft Anything [%s] %s" % (name, title), agent=parent_agent,
                         acceptance=[crit["scope"]] + CLEAN_ROOM_RULES[:2], client_key="%s:%s:step%d" % (client_key_prefix, name, i + 1))
        children.append(t["id"])
    return {"parent": parent["id"], "steps": children, "clean_room_rules": CLEAN_ROOM_RULES, "criteria": crit}
