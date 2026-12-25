"""Requirements specification completeness assessment and proposed elaborations."""
import json, re

SCHEMA = "requirement-specification-assessment/v1"

def parse_registry(yaml_text):
    """Parse simple requirement blocks (id/name/status plus any extra keys) without YAML dep."""
    items = {}; cur = None
    for line in yaml_text.splitlines():
        m = re.match(r"\s*-\s+id:\s*(\S+)\s*$", line)
        if m:
            cur = m.group(1); items[cur] = {"requirement_id": cur}; continue
        if cur is not None:
            kv = re.match(r"\s+([A-Za-z0-9_-]+):\s*(.*)$", line)
            if kv:
                k, v = kv.group(1), kv.group(2).strip()
                if k == "id": continue
                items[cur][k] = v
    return items

def assess_completeness(infra_text, crosswalk):
    reg = parse_registry(infra_text)
    mapped = {r.get("requirement_id"): r for r in crosswalk.get("requirements", [])}
    rows = []; counts = {"title_only": 0, "partial_spec": 0, "complete_spec": 0, "explicit_acceptance_criteria": 0}
    for rid in sorted(reg):
        fields = reg[rid]; keys = set(fields)
        extra = keys - {"requirement_id", "name", "status"}
        has_criteria = bool(fields.get("acceptance_criteria") or fields.get("acceptance"))
        has_func = bool(fields.get("description") or fields.get("functional_requirements") or fields.get("requirements"))
        if has_criteria and has_func: cat = "complete_spec"
        elif extra or has_func: cat = "partial_spec"
        else: cat = "title_only"
        counts[cat] += 1
        if has_criteria: counts["explicit_acceptance_criteria"] += 1
        m = mapped.get(rid, {})
        rows.append({"requirement_id": rid, "name": fields.get("name"), "original_fields": sorted(keys),
                     "specification_category": cat, "has_explicit_acceptance_criteria": has_criteria,
                     "evidence_mapped": bool(m.get("implementation_evidence")),
                     "existing_evidence": m.get("implementation_evidence") or [],
                     "requires_specification_elaboration": cat != "complete_spec"})
    return {"schema": SCHEMA, "total_requirements": len(reg), "counts": counts,
            "evidence_mapped": sum(1 for r in rows if r["evidence_mapped"]),
            "unmapped_or_unverified": sum(1 for r in rows if not r["evidence_mapped"]),
            "rows": rows,
            "note": "Original registry wording preserved; title_only means no functional/acceptance fields exist in registry, not that capability is absent."}

def propose_elaboration(requirement_id, original_title, source_provenance, intended_capability,
                        functional_requirements, nonfunctional_requirements, mandatory_dependencies,
                        security_constraints, proposed_work_packages, proposed_acceptance_criteria,
                        verification_methods, completion_conditions, unresolved_decisions=None):
    return {"schema": "requirement-elaboration/v1", "requirement_id": requirement_id,
            "original_title": original_title, "original_wording_preserved": original_title,
            "source_provenance": source_provenance, "status": "proposed-not-owner-approved",
            "distinction": "original registry contains only id/name/status; fields below are newly proposed elaboration, not owner-approved criteria",
            "intended_capability": intended_capability,
            "functional_requirements": list(functional_requirements),
            "nonfunctional_requirements": list(nonfunctional_requirements),
            "mandatory_dependencies": list(mandatory_dependencies),
            "security_constraints": list(security_constraints),
            "implementation_work_packages": list(proposed_work_packages),
            "proposed_acceptance_criteria": list(proposed_acceptance_criteria),
            "verification_methods": list(verification_methods),
            "completion_conditions": list(completion_conditions),
            "unresolved_design_decisions": list(unresolved_decisions or [])}
