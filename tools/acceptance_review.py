"""Acceptance review packets and reviewer decisions (Stage 42; extended Stage 43).

Stage 43 changes:
  * MULTI-REPORT EVIDENCE — every ACCEPTANCE_CHECKS_*.json in programme/verification/ is a
    first-class immutable evidence generation. A decision binds to one named report (file +
    sha256 + commit + run id); newer reports do not invalidate unrelated decisions.
  * CRITERIA BINDING — a decision declares which criteria document (digest) and optional
    delegated-approval record (digest + criteria_digest) it was decided against.
  * STALENESS / REGRESSION — if a bound implementation/test file digest, the criteria
    document/record, or the bound report digest no longer matches, the decision is reported
    as STALE and must be re-reviewed. Acceptance is never carried forward automatically.
  * ASSURANCE LEVEL — L0 self-review, L1 automated tests, L2 clean-environment reproduction,
    L3 separate-session automated reviewer, L4 independent agent/model, L5 human/external.
    "accepted" / "accepted_with_conditions" require assurance_level >= L3 and no outstanding
    conditions for plain "accepted".

Usage:
    python3 tools/acceptance_review.py            # rebuild packets + register
    python3 tools/acceptance_review.py --check    # validate only (CI), exit 1 on problems
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VER = ROOT / "programme" / "verification"
PACKETS_SCHEMA = "aetherius.acceptance-review-packets/v1"
DECISIONS_SCHEMA = "aetherius.acceptance-decisions/v1"
DECISION_SCHEMA = "aetherius.acceptance-decision/v1"
ALLOWED_DECISIONS = ("accepted", "accepted_with_conditions", "returned_for_remediation", "rejected")
VALID_VERDICTS = ("pass", "fail", "partial", "not_applicable", "pending")
ASSURANCE_ORDER = ("L0", "L1", "L2", "L3", "L4", "L5")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")


class DuplicateTrackingDict(dict):
    """dict produced by the JSON decoder that remembers duplicate object keys."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.duplicates = []


def _tracking_pairs(pairs):
    d = DuplicateTrackingDict()
    for k, v in pairs:
        if k in d:
            d.duplicates.append(k)
        d[k] = v
    return d


def load_decision(path: Path):
    """Load a decision JSON preserving duplicate-key evidence for criteria checks."""
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_tracking_pairs)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_reports():
    """All immutable clean-runner reports, oldest→newest by run number in filename."""
    out = []
    for p in VER.glob("ACCEPTANCE_CHECKS_*.json"):
        m = re.search(r"ACCEPTANCE_CHECKS_(\d+)\.json$", p.name)
        d = json.loads(p.read_text())
        out.append({"file": p.name, "path": f"programme/verification/{p.name}", "sha256": sha256_file(p),
                    "run_id": int(m.group(1)) if m else None, "commit": d.get("commit"),
                    "runtime": d.get("runtime"), "summary": d.get("summary")})
    out.sort(key=lambda r: (r["run_id"] or 0))
    return out


def symbol_present(path: Path, symbol: str):
    if not path.is_file():
        return False, "file_missing"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return (symbol in path.read_text(encoding="utf-8")), "text_search_only"
    parts = symbol.split(".")
    if len(parts) == 1:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
                return True, "ast_definition"
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == symbol:
                        return True, "ast_assignment"
        return False, "not_found"
    if len(parts) == 2:
        cls_name, member = parts
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name == member:
                        return True, "ast_class_method"
                    if isinstance(child, ast.Assign):
                        for t in child.targets:
                            if isinstance(t, ast.Name) and t.id == member:
                                return True, "ast_class_assignment"
        return False, "not_found"
    # Dotted attribute path beyond one class level: resolve by walking AST attribute names.
    if len(parts) >= 2 and symbol in path.read_text(encoding="utf-8"):
        return False, "unsupported_dotted_path"
    return False, "not_found"


def resolve_citation(path: Path, node: str):
    if "." in node:
        return node, "class_qualified"
    cls = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ClassDef):
            for f in n.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name == node:
                    cls.append(n.name)
    if len(cls) == 1:
        return f"{cls[0]}.{node}", "resolved_by_ast"
    return node, ("unresolved_ambiguous" if cls else "unresolved_missing")


NEGATIVE_TEST_NAME = re.compile(r"(reject|invalid|unknown|tamper|negative|den(?:y|ied)|forbidden|unauthori[sz]ed|overflow|stale|missing)", re.I)


def test_static_stats(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    asserts = raises = neg_tests = 0
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr.startswith("assert"):
                asserts += 1
            if n.func.attr == "assertRaises":
                raises += 1
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_") and NEGATIVE_TEST_NAME.search(n.name):
            neg_tests += 1
    return {"assert_calls": asserts, "assert_raises_calls": raises, "negative_named_test_methods": neg_tests}


def test_links_impl(test_path: Path, impl_paths):
    text = test_path.read_text(encoding="utf-8")
    return any(re.search(r"\b" + re.escape(Path(p).stem) + r"\b", text) for p in impl_paths)


def load_criteria():
    out = {}
    b1 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_1.json"
    if b1.is_file():
        d = json.loads(b1.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_1.json",
                "document_sha256": sha256_file(b1),
                "criteria": [{"id": f"{c['requirement_id']}-batch1-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "owner-delegated batch approval recorded 2026-12-23",
                "historical_assessment": {k: c.get(k) for k in ("criteria_met_now", "cited_tests", "all_cited_tests_pass", "evidence_status", "acceptance_result") if k in c},
            }
    b2 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_2.json"
    if b2.is_file():
        d = json.loads(b2.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_2.json",
                "document_sha256": sha256_file(b2),
                "criteria": [{"id": f"{c['requirement_id']}-batch2-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "Stage 73 delegated technical approval under standing owner authorisation",
            }
    b3 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_3.json"
    if b3.is_file():
        d = json.loads(b3.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_3.json",
                "document_sha256": sha256_file(b3),
                "criteria": [{"id": f"{c['requirement_id']}-batch3-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "Stage 76 delegated technical approval under standing owner authorisation",
            }
    b4 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_4.json"
    if b4.is_file():
        d = json.loads(b4.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_4.json",
                "document_sha256": sha256_file(b4),
                "criteria": [{"id": f"{c['requirement_id']}-batch4-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "Stage 82 delegated technical approval under standing owner authorisation",
            }
    b5 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_5.json"
    if b5.is_file():
        d = json.loads(b5.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_5.json",
                "document_sha256": sha256_file(b5),
                "criteria": [{"id": f"{c['requirement_id']}-batch5-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "Stage 88 delegated technical approval under standing owner authorisation",
            }
    b6 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_6.json"
    if b6.is_file():
        d = json.loads(b6.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_6.json",
                "document_sha256": sha256_file(b6),
                "criteria": [{"id": f"{c['requirement_id']}-batch6-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "owner-directed specification revision 2026-12-30 (WP-AONE-MIG-005)",
            }
    b7 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_7.json"
    if b7.is_file():
        d = json.loads(b7.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "document": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_7.json",
                "document_sha256": sha256_file(b7),
                "criteria": [{"id": f"{c['requirement_id']}-batch7-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "criteria_status": c.get("criteria_status", ""),
                "criteria_document_status": "Proposed acceptance-criteria elaboration under WP-AONE-REQ-002; approval pending",
            }
    repo = ROOT / "registry" / "REQUIREMENT_CRITERIA.json"
    if repo.is_file():
        d = json.loads(repo.read_text())
        for c in d["requirements"]:
            out[c["requirement_id"]] = {
                "document": "registry/REQUIREMENT_CRITERIA.json",
                "document_sha256": sha256_file(repo),
                "criteria": [{"id": x["id"], "text": x["text"]} for x in c["criteria"]],
                "criteria_status": d.get("status"),
                "criteria_document_status": d.get("status", ""),
            }
    return out


def approval_for(rid):
    p = VER / "criteria" / "approvals" / f"{rid}.approval.json"
    if not p.is_file():
        return None
    d = json.loads(p.read_text())
    return {"path": f"programme/verification/criteria/approvals/{p.name}", "sha256": sha256_file(p),
            "approval_type": d.get("approval_type"), "criteria_digest": d.get("criteria_digest"),
            "approved_at": d.get("approved_at"), "approved_by": (d.get("approved_by") or {}).get("identity")}


def build_packets(crosswalk, criteria, reports):
    latest = reports[-1] if reports else None
    rep = json.loads((VER / latest["file"]).read_text()) if latest else {"requirements": []}
    rep_by_req = {r["requirement_id"]: r for r in rep["requirements"]}
    packets = []
    for r in crosswalk["requirements"]:
        rid = r["requirement_id"]
        if rid not in criteria:
            continue
        impl = []
        for ref in r.get("implementation_evidence") or []:
            if ":" in ref:
                path, sym = ref.split(":", 1)
                ok, how = symbol_present(ROOT / path, sym)
                impl.append({"ref": ref, "path": path, "symbol": sym, "present": ok, "how": how})
            else:
                impl.append({"ref": ref, "path": ref, "symbol": None, "present": (ROOT / ref).is_file(),
                             "how": "file_exists" if (ROOT / ref).is_file() else "file_missing"})
        tests = []
        for t in r.get("test_evidence") or []:
            tp = ROOT / t["path"]
            e = {"path": t["path"], "cited_as": t["test"]}
            if tp.is_file():
                node, res = resolve_citation(tp, t["test"])
                e.update({"resolved_node": node, "resolution": res, **test_static_stats(tp),
                          "links_implementation_module": test_links_impl(tp, [x["path"] for x in impl if x.get("path")])})
            else:
                e.update({"resolved_node": None, "resolution": "file_missing"})
            tests.append(e)
        recent = rep_by_req.get(rid)
        flags = []
        if any(not x["present"] for x in impl):
            flags.append("implementation_symbol_missing")
        if tests and not all(x.get("links_implementation_module") for x in tests):
            flags.append("test_module_does_not_mention_implementation_module")
        if tests and sum(x.get("assert_raises_calls", 0) for x in tests) == 0 \
                and sum(x.get("negative_named_test_methods", 0) for x in tests) == 0:
            flags.append("no_negative_assertions_in_cited_tests")
        if recent and recent["automated_checks"] != "pass":
            flags.append("clean_runner_automated_checks_failed")
        clean = None if not (latest and recent) else {
            "report": latest["path"], "report_sha256": latest["sha256"], "run_id": latest["run_id"],
            "commit": latest["commit"], "tests_passed": recent["tests_passed"],
            "tests_failed": recent["tests_failed"], "automated_checks": recent["automated_checks"],
        }
        # Current evidence assessment is derived separately from immutable historical criteria text.
        criteria_entry = criteria[rid]
        hist_texts = [c.get("text", "") for c in (criteria_entry.get("criteria") or [])]
        impl_present = bool(impl) and all(x.get("present") for x in impl)
        cited_count = len(tests)
        tests_passed = bool(clean and clean.get("automated_checks") == "pass" and recent and recent.get("tests_failed") == 0)
        current_criteria = []
        contradictions = []
        for c in (criteria_entry.get("criteria") or []):
            text = c.get("text", "")
            low = text.lower()
            if "not met" in low or "no test cited" in low or "none cited" in low:
                historical_defect = True
            else:
                historical_defect = False
            satisfied = False; basis = "historical criterion preserved as written"
            if historical_defect:
                if "test" in low and cited_count > 0 and tests_passed:
                    satisfied = True; basis = f"superseded by current evidence: {cited_count} cited tests passed in clean-runner report"
                elif ("implementation" in low or "working implementation" in low) and impl_present:
                    satisfied = True; basis = "superseded by current evidence: implementation references present"
                else:
                    basis = "historical criterion not satisfied by current evidence"
                if satisfied:
                    contradictions.append(c.get("id"))
            current_criteria.append({
                "id": c.get("id"),
                "historical_text_preserved": text,
                "current_verdict": "satisfied_by_current_evidence" if satisfied else ("historical_not_met_still_open" if historical_defect else "historical_criterion_preserved"),
                "basis": basis,
            })
        current_assessment = {
            "derived_from": "authoritative crosswalk references + latest clean-runner packet only",
            "implementation_present": impl_present,
            "implementation_refs": len(impl),
            "cited_tests": cited_count,
            "cited_tests_passed": (recent or {}).get("tests_passed") if recent else 0,
            "automated_checks": (recent or {}).get("automated_checks", "pending") if recent else "pending",
            "clean_runner_report": clean.get("report") if clean else None,
            "criteria_reassessment": current_criteria,
            "historical_criteria_contradictions_detected": contradictions,
            "assessment_status": "historical_criteria_text_outdated_current_evidence_recorded" if contradictions else "consistent",
            "outstanding_qualification": list(r.get("known_limitations") or []),
            "final_acceptance": "not_granted_by_packet_requires_acceptance_review",
        }
        packets.append({
            "requirement_id": rid, "name": r.get("name"),
            "evidence_status_in_registry": r.get("evidence_status"),
            "integration_status": r.get("integration_status"),
            "known_limitations": r.get("known_limitations") or [],
            "criteria": criteria_entry,
            "historical_criteria_preserved": True,
            "current_assessment": current_assessment,
            "delegated_criteria_approval": approval_for(rid),
            "implementation_refs": impl,
            "cited_tests": tests,
            "clean_runner": clean,
            "reports_available": [r["file"] for r in reports],
            "automated_flags": flags,
        })
    return packets


def _expected_criteria_digest(packet):
    crit = ((packet or {}).get("criteria") or {}).get("criteria") or []
    snap = [{"id": c["id"], "text": c["text"]} for c in crit]
    return "sha256:" + hashlib.sha256(json.dumps(snap, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_decisions(decisions, packets, reports_by_file):
    """Validate decision records under Stage 62 strengthened rules (F004-F006).

    * every applicable authoritative criterion must be explicitly evaluated exactly once,
      with an allowed verdict and a recorded basis;
    * accepted/accepted_with_conditions decisions require mandatory immutable bindings:
      implementation commit, clean-runner report digest, test run identity, criteria digest,
      and at least one digest-bound implementation/cited-test path that exists and matches;
    * all mandatory criteria must pass for accepted states and no outstanding conditions may remain.
    """
    problems, stale = [], []
    by = {p["requirement_id"]: p for p in packets}
    for d in decisions:
        rid = d.get("requirement_id")
        if rid not in by:
            problems.append(f"{rid}: decision references a requirement without a review packet")
            continue
        p = by[rid]
        if d.get("schema") != DECISION_SCHEMA:
            problems.append(f"{rid}: bad schema")
        decision_value = d.get("decision")
        if decision_value not in ALLOWED_DECISIONS:
            problems.append(f"{rid}: invalid decision {decision_value}")
        if not d.get("decided_at"):
            problems.append(f"{rid}: missing decided_at")
        rev = d.get("reviewer") or {}
        for key in ("identity", "kind", "independence_statement", "human"):
            if key not in rev:
                problems.append(f"{rid}: reviewer missing {key}")
        if rev.get("human") is True and not rev.get("human_reviewer_reference"):
            problems.append(f"{rid}: claimed human reviewer without reference")

        # ---- F004: criteria completeness, uniqueness, validity
        ce = d.get("criteria_evaluation")
        if not isinstance(ce, dict) or not ce:
            problems.append(f"{rid}: missing criteria_evaluation")
            ce = {}
        else:
            if getattr(ce, "duplicates", None):
                problems.append(f"{rid}: duplicate criteria evaluations: {sorted(set(ce.duplicates))}")
            expected = p.get("criteria", {}).get("criteria")
            if expected:
                expected_ids = [c["id"] for c in expected]
                actual_ids = list(ce.keys())
                missing = sorted(set(expected_ids) - set(actual_ids))
                unknown = sorted(set(actual_ids) - set(expected_ids))
                if missing:
                    problems.append(f"{rid}: missing evaluations for criteria {missing}")
                if unknown:
                    problems.append(f"{rid}: unknown criteria evaluations {unknown}")
                if len(actual_ids) != len(expected_ids):
                    problems.append(f"{rid}: criteria evaluation count {len(actual_ids)} != authoritative {len(expected_ids)}")
            for cid, evc in ce.items():
                if not isinstance(evc, dict):
                    problems.append(f"{rid}: criterion {cid} evaluation must be an object")
                    continue
                verdict = evc.get("verdict")
                if verdict not in VALID_VERDICTS:
                    problems.append(f"{rid}: criterion {cid} has invalid verdict {verdict!r}")
                if not isinstance(evc.get("basis"), str) or not evc["basis"].strip():
                    problems.append(f"{rid}: criterion {cid} missing evaluation basis")

        # ---- evidence + F005 mandatory immutable bindings for accepted decisions
        ev = d.get("evidence") or {}
        accepted_state = decision_value in ("accepted", "accepted_with_conditions")
        level = ev.get("assurance_level")
        if level not in ASSURANCE_ORDER:
            problems.append(f"{rid}: evidence missing valid assurance_level ({level!r})")
        if not isinstance(ev, dict):
            problems.append(f"{rid}: evidence must be an object")
            ev = {}
        rfile = ev.get("clean_runner_report")
        if not rfile:
            problems.append(f"{rid}: evidence missing clean_runner_report")
        else:
            name = Path(rfile).name
            rep = reports_by_file.get(name)
            if rep is None:
                problems.append(f"{rid}: bound report {name} is not present in programme/verification")
            else:
                digest = ev.get("clean_runner_report_sha256")
                if accepted_state and not (isinstance(digest, str) and DIGEST_RE.fullmatch(digest)):
                    problems.append(f"{rid}: accepted decision missing valid clean_runner_report_sha256")
                if digest and digest != rep["sha256"]:
                    problems.append(f"{rid}: bound report {name} digest does not match the file (tampered or replaced)")
                commit = ev.get("commit")
                if accepted_state and not (isinstance(commit, str) and COMMIT_RE.fullmatch(commit)):
                    problems.append(f"{rid}: accepted decision missing valid implementation commit")
                if commit and rep.get("commit") and commit != rep["commit"]:
                    problems.append(f"{rid}: evidence commit differs from bound report commit")
                run_id = ev.get("test_run_id")
                if accepted_state and (not isinstance(run_id, int) or isinstance(run_id, bool) or run_id <= 0):
                    problems.append(f"{rid}: accepted decision missing valid test_run_id")
                if isinstance(run_id, int) and not isinstance(run_id, bool) and rep.get("run_id") and run_id != int(rep["run_id"]):
                    problems.append(f"{rid}: test_run_id differs from bound report run id")
                if accepted_state and rep.get("tests_passed") is not None and rep.get("tests_failed"):
                    problems.append(f"{rid}: bound report has failing tests")

        # ---- criteria binding + F005 mandatory criteria digest
        cb = ev.get("criteria_binding") or {}
        if not isinstance(cb, dict):
            problems.append(f"{rid}: criteria_binding must be an object")
            cb = {}
        if not cb.get("document") or not cb.get("sha256"):
            problems.append(f"{rid}: evidence missing criteria_binding (document + sha256)")
        else:
            doc = ROOT / cb["document"]
            if not doc.is_file():
                problems.append(f"{rid}: criteria document {cb['document']} missing")
            elif not (isinstance(cb["sha256"], str) and DIGEST_RE.fullmatch(cb["sha256"])) or sha256_file(doc) != cb["sha256"]:
                problems.append(f"{rid}: criteria document digest mismatch — criteria changed since decision")
            auth_doc = (p.get("criteria") or {}).get("document")
            if auth_doc and cb["document"] != auth_doc:
                problems.append(f"{rid}: criteria document {cb['document']} is not the authoritative document {auth_doc}")
            if accepted_state:
                cdig = cb.get("criteria_digest")
                if not (isinstance(cdig, str) and cdig.startswith("sha256:") and len(cdig) == 71):
                    problems.append(f"{rid}: accepted decision missing valid criteria_digest")
                elif (p.get("criteria") or {}).get("criteria") and cdig != _expected_criteria_digest(p):
                    problems.append(f"{rid}: criteria_digest does not match the authoritative criteria snapshot")
        if cb.get("approval_record"):
            ap = ROOT / cb["approval_record"]
            if not ap.is_file():
                problems.append(f"{rid}: approval record {cb['approval_record']} missing")
            else:
                if cb.get("approval_record_sha256") and sha256_file(ap) != cb["approval_record_sha256"]:
                    problems.append(f"{rid}: approval record digest mismatch — approval changed since decision")
                a = json.loads(ap.read_text())
                if a.get("requirement_id") != rid:
                    problems.append(f"{rid}: approval record belongs to {a.get('requirement_id')}")
                snap = [{"id": c["id"], "text": c["text"]} for c in a.get("criteria_snapshot", [])]
                digest = "sha256:" + hashlib.sha256(json.dumps(snap, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                if a.get("criteria_digest") != digest or cb.get("criteria_digest") != digest:
                    problems.append(f"{rid}: approval criteria_digest does not match its criteria snapshot")
                if not all(v.get("ok") for v in (a.get("policy_checks") or {}).values()):
                    problems.append(f"{rid}: delegated approval has failing policy checks")

        # ---- mandatory implementation binding + staleness of file digests
        imf = ev.get("implementation_files")
        if accepted_state and (not isinstance(imf, dict) or not imf):
            problems.append(f"{rid}: accepted decision missing implementation_files digests")
        if isinstance(imf, dict):
            packet_paths = {x.get("path") for x in (p.get("implementation_refs") or []) if x.get("path")}
            packet_paths |= {x.get("path") for x in (p.get("cited_tests") or []) if x.get("path")}
            if accepted_state and packet_paths and not (set(imf) & packet_paths):
                problems.append(f"{rid}: implementation_files do not relate to the reviewed implementation/test evidence")
            for fpath, want in imf.items():
                if not (isinstance(want, str) and DIGEST_RE.fullmatch(want)):
                    problems.append(f"{rid}: invalid implementation file digest for {fpath}")
                    continue
                cur = ROOT / fpath
                if not cur.is_file():
                    stale.append(f"{rid}: bound file {fpath} missing")
                elif sha256_file(cur) != want:
                    stale.append(f"{rid}: bound file {fpath} changed since review — re-review required")

        # ---- decision vs verdicts and outstanding conditions
        verdicts = [v.get("verdict") if isinstance(v, dict) else None for v in (ce or {}).values()]
        if accepted_state:
            if not verdicts or any(v != "pass" for v in verdicts):
                problems.append(f"{rid}: accepted with non-passing or missing criterion")
            if d.get("outstanding_conditions"):
                problems.append(f"{rid}: accepted with outstanding conditions recorded")
            if level in ASSURANCE_ORDER and ASSURANCE_ORDER.index(level) < ASSURANCE_ORDER.index("L3"):
                problems.append(f"{rid}: accepted decision below assurance level L3 ({level})")
            if p.get("automated_flags"):
                problems.append(f"{rid}: accepted despite automated flags {p['automated_flags']}")
        if decision_value == "returned_for_remediation" and not d.get("remediation"):
            problems.append(f"{rid}: returned decision missing remediation")
    return problems, stale


def classify_decisions(decisions, problems, stale):
    """Classify historical decisions (F006): current accepted, stale, superseded, returned, rejected, invalid."""
    out = {}
    for d in decisions:
        rid = d.get("requirement_id")
        if rid is None:
            continue
        if d.get("superseded") or d.get("superseded_by"):
            out[rid] = "superseded"
            continue
        decision = d.get("decision")
        if decision in ("accepted", "accepted_with_conditions"):
            if any(s.startswith(f"{rid}:") for s in stale):
                out[rid] = "stale"
            elif any(p.startswith(f"{rid}:") for p in problems):
                out[rid] = "invalid"
            else:
                out[rid] = "current"
        elif decision in ("returned_for_remediation", "rejected"):
            out[rid] = decision
        else:
            out[rid] = "invalid"
    return out


def build_register(decisions, packets, reports, states, problems, stale):
    """Build the machine-readable register; stale/superseded/invalid decisions are excluded from active totals."""
    decided = {d["requirement_id"]: d for d in decisions if "_unreadable" not in d}
    accepted_active = [rid for rid in decided if states.get(rid) == "current"]
    accepted_with_conditions = sum(1 for rid, d in decided.items()
                                   if states.get(rid) == "current" and d.get("decision") == "accepted_with_conditions")
    active_decided = [rid for rid, st in states.items() if st in ("current", "returned_for_remediation", "rejected")]
    state_counts = {}
    for st in states.values():
        state_counts[st] = state_counts.get(st, 0) + 1
    historical_accepted = sum(1 for d in decided.values() if d.get("decision") in ("accepted", "accepted_with_conditions"))
    return {
        "schema": DECISIONS_SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "packets_schema": PACKETS_SCHEMA,
        "reports_registry": reports,
        "summary": {
            "requirements_with_criteria": len(packets),
            "decisions_recorded": len(decided),
            "accepted": len(accepted_active) - accepted_with_conditions,
            "accepted_with_conditions": accepted_with_conditions,
            "returned_for_remediation": sum(1 for d in decided.values() if d.get("decision") == "returned_for_remediation"),
            "rejected": sum(1 for d in decided.values() if d.get("decision") == "rejected"),
            "awaiting_reviewer": len(packets) - len(active_decided),
            "stale_decisions": sum(1 for v in states.values() if v == "stale"),
            "superseded_decisions": sum(1 for v in states.values() if v == "superseded"),
            "invalid_decisions": sum(1 for v in states.values() if v == "invalid"),
            "active_accepted": len(accepted_active),
            "historical_accepted_decisions": historical_accepted,
            "decision_states": state_counts,
            "requirements_total_population": 620,
        },
        "decisions": [{"requirement_id": d["requirement_id"], "decision": d.get("decision"),
                       "state": states.get(d["requirement_id"]),
                       "active": states.get(d["requirement_id"]) in ("current", "returned_for_remediation", "rejected"),
                       "assurance_level": (d.get("evidence") or {}).get("assurance_level"),
                       "reviewer": (d.get("reviewer") or {}).get("identity"),
                       "report": Path(((d.get("evidence") or {}).get("clean_runner_report") or "")).name or None,
                       "decided_at": d.get("decided_at"),
                       "file": f"programme/verification/decisions/{d['requirement_id']}.json"}
                      for d in decisions if "_unreadable" not in d],
        "validation": {"problems": problems, "stale": stale, "valid": not problems},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="read-only validation; never creates or rewrites generated artifacts")
    args = ap.parse_args(argv)

    crosswalk = json.loads((ROOT / "registry/REQUIREMENT_CROSSWALK.json").read_text())
    reports = load_reports()
    if not reports:
        raise SystemExit("no clean-runner acceptance report found in programme/verification")
    reports_by_file = {r["file"]: r for r in reports}
    criteria = load_criteria()
    packets = build_packets(crosswalk, criteria, reports)

    decisions = []
    for p in sorted((VER / "decisions").glob("*.json")):
        try:
            decisions.append(load_decision(p))
        except Exception as e:
            decisions.append({"requirement_id": p.stem, "_unreadable": str(e)})

    problems, stale = validate_decisions(decisions, packets, reports_by_file)
    states = classify_decisions([d for d in decisions if "_unreadable" not in d], problems, stale)
    register = build_register([d for d in decisions if "_unreadable" not in d], packets, reports, states, problems, stale)
    for d in decisions:
        if "_unreadable" in d:
            problems.append(f"{d['requirement_id']}: unreadable decision file: {d['_unreadable']}")

    if not args.check:
        # Artifact generation is separate from validation (F007). Only non---check mode writes.
        (VER / "REVIEW_PACKETS.v1.json").write_text(json.dumps({
            "schema": PACKETS_SCHEMA, "generated_at": register["generated_at"],
            "reports_registry": reports, "count": len(packets), "packets": packets}, indent=1) + "\n")
        (VER / "ACCEPTANCE_DECISIONS.v1.json").write_text(json.dumps(register, indent=1) + "\n")
    else:
        existing = json.loads((VER / "ACCEPTANCE_DECISIONS.v1.json").read_text())
        if existing.get("summary", {}).get("active_accepted") != register["summary"]["active_accepted"]:
            problems.append("existing ACCEPTANCE_DECISIONS.v1.json is out of date; regenerate artifacts (not --check)")

    print(json.dumps(register["summary"], indent=1))
    if stale:
        print("STALE (re-review required; not counted as valid acceptance):")
        for s in stale:
            print(" -", s)
    if problems:
        print("VALIDATION PROBLEMS:")
        for p in problems:
            print(" -", p)
        return 1
    print("read-only check passed" if args.check else "artifacts regenerated")
    print("decisions valid; packets:", len(packets), "reports:", len(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
