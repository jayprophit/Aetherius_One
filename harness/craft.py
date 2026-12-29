"""Craft Anything MVP — turn a REA spec (or owner requirement) into a harness task tree with
acceptance criteria. Clean-room rules: reconstruction is original work from the spec; no source copied."""
import hashlib
import json

class CraftError(ValueError):
    pass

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
    if not isinstance(spec, dict):
        raise CraftError("spec must be a JSON object")
    name = spec.get("target", "target")
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise CraftError("bounded target identity required")
    if not all(isinstance(v, str) and v.strip() for v in (parent_agent, client_key_prefix)):
        raise CraftError("agent and client namespace required")
    material = dict(spec)
    if material.get("schema") == "rea.spec/v1":
        material.pop("inspected_at", None)  # volatile observation time, not scope
    try:
        raw = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        material = json.loads(raw)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise CraftError("spec must be finite canonical JSON") from exc
    if material.get("target", "target") != name:
        raise CraftError("spec target changed during canonicalization")
    crit = _criteria(material)
    binding = "Bound specification digest: " + digest

    def create_bound(title, acceptance, key):
        wanted = list(acceptance) + [binding]
        row = board.create(title, agent=parent_agent, acceptance=wanted, client_key=key)
        # TaskBoard returns the existing record for a reused key. Never
        # silently reuse a different or pre-binding historical plan.
        if (row.get("acceptance") != wanted or row.get("title") != title
                or row.get("created_by") != parent_agent or row.get("client_key") != key):
            raise CraftError("existing plan conflicts or lacks a specification binding; reconcile explicitly")
        return row

    parent = create_bound("Craft Anything: rebuild %s (clean-room)" % name,
                          [crit["scope"]] + crit["must"], "%s:%s:parent" % (client_key_prefix, name))
    children = []
    for i, title in enumerate([
        "Design review of REA spec + implementation plan",
        "Implement clean-room modules",
        "Write automated tests and run them on device",
        "Security/licence review and evidence packaging",
        "Independent reviewer verification",
    ]):
        t = create_bound("Craft Anything [%s] %s" % (name, title),
                         [crit["scope"]] + CLEAN_ROOM_RULES[:2], "%s:%s:step%d" % (client_key_prefix, name, i + 1))
        children.append(t["id"])
    return {"parent": parent["id"], "steps": children, "clean_room_rules": CLEAN_ROOM_RULES, "criteria": crit, "spec_digest": digest}
