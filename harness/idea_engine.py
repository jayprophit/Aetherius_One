"""Deterministic idea-to-reality planning core (provider-independent, stdlib only).

Interprets an idea into an editable, traceable plan with modes, requirements,
risks, missing information, capability references and work packages. It does
not fabricate feasibility evidence or execute external actions.
"""
from __future__ import annotations
import hashlib, json, os, re, time
from pathlib import Path

SCHEMA = "aetherius.idea-plan/v1"
MODES = ["ask", "chat", "research", "learn", "brainstorm", "invent", "plan", "design", "build", "code", "debug", "test", "review", "analyse", "simulate", "experiment", "automate", "documents", "presentations", "applications", "websites", "games", "workflows", "businesses", "scientific-models", "physical-products", "deploy", "maintain", "improve"]
MODE_KEYWORDS = {
    "websites": ["website", "landing page", "portfolio"], "applications": ["app", "application", "dashboard", "platform"],
    "businesses": ["business", "startup", "company", "sell", "revenue"], "research": ["research", "study", "literature", "hypothesis"],
    "scientific-models": ["simulation", "scientific model", "physics", "chemistry"], "physical-products": ["invention", "device", "hardware", "robot", "machine", "prototype", "physical product"],
    "games": ["game"], "automate": ["automate", "workflow", "integration", "pipeline"], "documents": ["document", "report", "spreadsheet"],
    "presentations": ["presentation", "slides"], "design": ["design", "mockup", "wireframe", "ux"], "deploy": ["deploy", "hosting", "production"],
}
CAPABILITY_MAP = [
    ("UCR-001", "intelligence.reasoning", ["reason", "analyse", "plan", "decide"]),
    ("UCR-005", "creation.idea-intake", ["idea", "build", "create", "make"]),
    ("UCR-010", "software.application-build", ["app", "application", "website", "dashboard", "api"]),
    ("UCR-011", "software.backend-data", ["database", "backend", "api", "login", "auth", "users"]),
    ("UCR-012", "software.testing-quality", ["test", "quality", "debug"]),
    ("UCR-014", "design.ui-ux", ["design", "ui", "ux", "interface", "wireframe"]),
    ("UCR-016", "automation.workflow", ["workflow", "automate", "trigger", "integration"]),
    ("UCR-018", "science.research", ["research", "study", "literature", "hypothesis"]),
    ("UCR-020", "physical.product", ["invention", "hardware", "robot", "device", "prototype", "machine"]),
    ("UCR-024", "creative.production", ["music", "audio", "video", "image", "art", "asset"]),
    ("UCR-026", "business.commercialisation", ["business", "market", "revenue", "customer", "company"]),
    ("UCR-028", "operations.deployment", ["deploy", "host", "production", "monitor"]),
]

def _normalize(text): return " ".join(str(text).strip().split())

def classify_mode(text, requested="auto"):
    low = text.lower()
    if requested and requested != "auto":
        if requested not in MODES: raise ValueError("unknown creation mode: " + str(requested))
        return requested, "explicit"
    for mode, kws in MODE_KEYWORDS.items():
        if any(k in low for k in kws): return mode, "inferred_from_keywords"
    return "ask", "insufficient_signal"

def link_capabilities(text):
    low = text.lower(); out = []
    for cid, name, kws in CAPABILITY_MAP:
        if any(k in low for k in kws): out.append({"id": cid, "capability": name, "status": "candidate_mapping_requires_validation"})
    return out

def _requirements(text):
    clauses = [c.strip(" ,.;") for c in re.split(r"[.;\n]| and (?=(?:must|should|need|support|include|with|without)\b)", text, flags=re.I) if c.strip()]
    functional, constraints, nonfunctional = [], [], []
    for c in clauses:
        low = c.lower()
        if re.search(r"\b(must|should|need|needs|include|includes|support|supports|create|generate|build)\b", low): functional.append(c[:300])
        if re.search(r"\b(without|no |offline|self-hosted|budget|deadline|must not|cannot|local-only)\b", low): constraints.append(c[:300])
        if re.search(r"\b(secure|privacy|accessib|fast|scalable|reliable|mobile|tablet|international|observable|encrypt)\b", low): nonfunctional.append(c[:300])
    return functional, nonfunctional, constraints

def _deliverables(mode, text):
    low = text.lower(); out = []
    if mode in ("applications", "websites") or any(k in low for k in ("app", "website", "dashboard")):
        out = ["working frontend", "backend API", "persistent data model", "build/test evidence", "deployment configuration"]
        if any(k in low for k in ("login", "auth", "user", "account")): out.append("authentication and authorisation")
        if any(k in low for k in ("database", "data", "record", "store", "crud")): out.append("database schema and migrations")
    elif mode == "physical-products" or any(k in low for k in ("invention", "robot", "hardware", "prototype")):
        out = ["requirements specification", "engineering concept and CAD package (if applicable)", "material and component selection with sources", "simulation/analysis plan", "prototype build and safety verification plan"]
    elif mode == "businesses" or any(k in low for k in ("business", "startup")):
        out = ["market and customer analysis", "business plan", "product/service definition", "operations and AI department plan", "controlled financial model"]
    elif mode in ("research", "scientific-models") or "research" in low:
        out = ["research question and scope", "source/citation log", "method and analysis plan", "reproducible calculation/simulation evidence", "uncertainty and limitations report"]
    elif mode in ("documents", "presentations"):
        out = ["editable document/presentation", "structured outline", "evidence/reference log", "export artifacts"]
    elif mode in ("games", "creative.production") or any(k in low for k in ("music", "audio", "video", "game")):
        out = ["creative concept and constraints", "original editable assets", "project file", "export artifacts", "provenance/licence log"]
    else:
        out = ["clarified requirements", "editable plan", "verified work packages"]
    return out

def _work_packages(mode, deliverables):
    tasks = []
    def add(pid, title, criterion): tasks.append({"id": "WP-" + str(len(tasks)+1).zfill(2), "phase": pid, "title": title, "acceptance_criterion": criterion, "status": "proposed"})
    add("requirements", "Clarify intent, audience, constraints and measurable acceptance criteria", "requirements are explicit, traceable and free of unverified assumptions")
    if any("research" in d or "market" in d or "source" in d for d in deliverables): add("research", "Collect authorised sources and record provenance/uncertainty", "every external claim has a source or is labelled hypothesis")
    add("design", "Design architecture, data flow, safety/security boundaries and interfaces", "design maps each requirement to components and risks")
    if any("frontend" in d or "application" in d for d in deliverables): add("build", "Implement frontend and user workflows", "user journeys pass executable UI/API tests")
    if any("backend" in d or "database" in d or "API" in d for d in deliverables): add("build", "Implement backend, persistence, auth and validation", "API/database tests pass and secrets are not embedded")
    if any("material" in d or "CAD" in d or "prototype" in d or "simulation" in d for d in deliverables): add("engineering", "Create engineering design, material evidence and simulation plan", "design calculations and simulations have inputs, assumptions and safety review")
    if any("creative" in d or "assets" in d for d in deliverables): add("creative", "Create original assets and exact export formats", "assets are editable, original and licence-logged")
    if any("business" in d or "financial" in d for d in deliverables): add("business", "Build market, operating and controlled financial plans", "assumptions and financial simulation are separated from real commitments")
    add("testing", "Execute automated, security, accessibility and recovery tests", "tests pass with failures and limitations recorded; no fabricated evidence")
    add("release", "Package exports, deployment/safety review and traceable release evidence", "reviewed artifacts are publishable and portable without vendor lock-in")
    return tasks

def interpret_idea(text, mode="auto", audience="general", constraints=None, project_root=None, store_path=None):
    clean = _normalize(text)
    if len(clean) < 8: raise ValueError("idea description is too short")
    if len(clean) > 8000: raise ValueError("idea description is too long")
    selected, mode_basis = classify_mode(clean, mode)
    func, nonfunc, derived_constraints = _requirements(clean)
    if constraints:
        derived_constraints.extend([_normalize(c)[:300] for c in constraints if str(c).strip()])
    deliverables = _deliverables(selected, clean)
    caps = link_capabilities(clean)
    missing = []
    if len(func) < 2: missing.append("more specific functional requirements")
    if "audience" not in clean.lower() and audience == "general": missing.append("target audience/users")
    if selected in ("applications", "websites", "businesses", "physical-products") and not any(k in clean.lower() for k in ("must", "should", "need", "include", "with")): missing.append("explicit scope and success criteria")
    risks = ["requirements may be ambiguous until clarified", "external claims and feasibility require evidence, not model assertion"]
    if selected in ("physical-products", "scientific-models"): risks.append("physical/safety-critical outputs require qualified human review and experimental evidence")
    if selected in ("applications", "websites"): risks += ["security/privacy controls require testing", "deployment provider may require authorisation or credentials"]
    digest = hashlib.sha256((clean + "\n" + selected + "\n" + str(audience)).encode()).hexdigest()[:12]
    plan = {
        "schema": SCHEMA, "plan_id": "IDEA-" + digest.upper(), "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "original_idea": clean, "mode": selected, "mode_basis": mode_basis, "audience": audience,
        "status": "draft_editable_plan", "feasibility": {"verdict": "not_yet_assessed", "requires_evidence": True},
        "intent": clean[:300], "deliverables": deliverables,
        "functional_requirements": func, "nonfunctional_requirements": nonfunc, "constraints": derived_constraints,
        "missing_information": missing, "risks": risks,
        "assumptions": ["interpretation is a draft until the user confirms scope; no external action has been executed"],
        "capability_mapping": caps, "work_packages": _work_packages(selected, deliverables),
        "acceptance_criteria": ["Every deliverable is executable/editable and traceable to the original idea", "Tests/evidence are recorded; unverified feasibility or physical claims remain unverified"],
        "provider_independent": True, "external_actions_executed": False,
    }
    if project_root: plan["project_root"] = str(project_root)
    if store_path:
        p = Path(store_path); p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try: os.write(fd, (json.dumps(plan, indent=1, sort_keys=True) + "\n").encode()); os.fsync(fd)
        finally: os.close(fd)
        os.replace(tmp, p)
    return plan
