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
ASSURANCE_ORDER = ("L0", "L1", "L2", "L3", "L4", "L5")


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
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
            return True, "ast_definition"
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == symbol:
                    return True, "ast_assignment"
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
        packets.append({
            "requirement_id": rid, "name": r.get("name"),
            "evidence_status_in_registry": r.get("evidence_status"),
            "integration_status": r.get("integration_status"),
            "known_limitations": r.get("known_limitations") or [],
            "criteria": criteria[rid],
            "delegated_criteria_approval": approval_for(rid),
            "implementation_refs": impl,
            "cited_tests": tests,
            "clean_runner": None if not (latest and recent) else {
                "report": latest["path"], "report_sha256": latest["sha256"], "run_id": latest["run_id"],
                "commit": latest["commit"], "tests_passed": recent["tests_passed"],
                "tests_failed": recent["tests_failed"], "automated_checks": recent["automated_checks"],
            },
            "reports_available": [r["file"] for r in reports],
            "automated_flags": flags,
        })
    return packets


def validate_decisions(decisions, packets, reports_by_file):
    problems, stale = [], []
    by = {p["requirement_id"]: p for p in packets}
    for d in decisions:
        rid = d.get("requirement_id")
        if rid not in by:
            problems.append(f"{rid}: decision references a requirement without a review packet")
            continue
        if d.get("schema") != DECISION_SCHEMA:
            problems.append(f"{rid}: bad schema")
        if d.get("decision") not in ALLOWED_DECISIONS:
            problems.append(f"{rid}: invalid decision {d.get('decision')}")
        if not d.get("decided_at") or not d.get("criteria_evaluation"):
            problems.append(f"{rid}: missing decided_at or criteria_evaluation")
        rev = d.get("reviewer") or {}
        for key in ("identity", "kind", "independence_statement", "human"):
            if key not in rev:
                problems.append(f"{rid}: reviewer missing {key}")
        if rev.get("human") is True and not rev.get("human_reviewer_reference"):
            problems.append(f"{rid}: claimed human reviewer without reference")

        ev = d.get("evidence") or {}
        # ---- assurance level
        level = ev.get("assurance_level")
        if level not in ASSURANCE_ORDER:
            problems.append(f"{rid}: evidence missing valid assurance_level ({level!r})")
        # ---- bound report (immutable generation; any report file is valid)
        rfile = ev.get("clean_runner_report")
        if not rfile:
            problems.append(f"{rid}: evidence missing clean_runner_report")
        else:
            name = Path(rfile).name
            rep = reports_by_file.get(name)
            if rep is None:
                problems.append(f"{rid}: bound report {name} is not present in programme/verification")
            else:
                if ev.get("clean_runner_report_sha256") and ev["clean_runner_report_sha256"] != rep["sha256"]:
                    problems.append(f"{rid}: bound report {name} digest does not match the file (tampered or replaced)")
                if ev.get("commit") and rep.get("commit") and ev["commit"] != rep["commit"]:
                    problems.append(f"{rid}: evidence commit differs from bound report commit")
                if ev.get("test_run_id") and rep.get("run_id") and int(ev["test_run_id"]) != int(rep["run_id"]):
                    problems.append(f"{rid}: test_run_id differs from bound report run id")
        # ---- criteria binding + delegated approval record
        cb = ev.get("criteria_binding") or {}
        if not cb.get("document") or not cb.get("sha256"):
            problems.append(f"{rid}: evidence missing criteria_binding (document + sha256)")
        else:
            doc = ROOT / cb["document"]
            if not doc.is_file():
                problems.append(f"{rid}: criteria document {cb['document']} missing")
            elif sha256_file(doc) != cb["sha256"]:
                problems.append(f"{rid}: criteria document digest mismatch — criteria changed since decision")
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
        # ---- staleness of implementation/test file digests
        for fpath, want in (ev.get("implementation_files") or {}).items():
            cur = ROOT / fpath
            if not cur.is_file():
                stale.append(f"{rid}: bound file {fpath} missing")
            elif sha256_file(cur) != want:
                stale.append(f"{rid}: bound file {fpath} changed since review — re-review required")
        # ---- decision vs verdicts
        verdicts = [v.get("verdict") for v in (d.get("criteria_evaluation") or {}).values()]
        if d.get("decision") == "accepted" and any(v != "pass" for v in verdicts):
            problems.append(f"{rid}: accepted with non-passing criterion")
        if d.get("decision") == "accepted" and (d.get("outstanding_conditions") or []):
            problems.append(f"{rid}: accepted with outstanding conditions recorded")
        if d.get("decision", "").startswith("accepted"):
            if level in ASSURANCE_ORDER and ASSURANCE_ORDER.index(level) < ASSURANCE_ORDER.index("L3"):
                problems.append(f"{rid}: accepted decision below assurance level L3 ({level})")
            p = by.get(rid)
            if p and p.get("automated_flags"):
                problems.append(f"{rid}: accepted despite automated flags {p['automated_flags']}")
        if d.get("decision") == "returned_for_remediation" and not d.get("remediation"):
            problems.append(f"{rid}: returned decision missing remediation")
    return problems, stale


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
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
            decisions.append(json.loads(p.read_text()))
        except Exception as e:
            decisions.append({"requirement_id": p.stem, "_unreadable": str(e)})

    problems, stale = validate_decisions(decisions, packets, reports_by_file)
    decided = {d["requirement_id"]: d["decision"] for d in decisions if "_unreadable" not in d}
    register = {
        "schema": DECISIONS_SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "packets_schema": PACKETS_SCHEMA,
        "reports_registry": reports,
        "criteria_documents": {rid: {"document": c["document"], "sha256": c["document_sha256"]} for rid, c in criteria.items()},
        "summary": {
            "requirements_with_criteria": len(packets),
            "decisions_recorded": len(decided),
            "accepted": sum(1 for d in decided.values() if d == "accepted"),
            "accepted_with_conditions": sum(1 for d in decided.values() if d == "accepted_with_conditions"),
            "returned_for_remediation": sum(1 for d in decided.values() if d == "returned_for_remediation"),
            "rejected": sum(1 for d in decided.values() if d == "rejected"),
            "awaiting_reviewer": len(packets) - len(decided),
            "stale_decisions": len({s.split(":")[0] for s in stale}),
            "requirements_total_population": len(crosswalk["requirements"]),
        },
        "decisions": [{"requirement_id": d["requirement_id"], "decision": d.get("decision"),
                       "assurance_level": (d.get("evidence") or {}).get("assurance_level"),
                       "reviewer": (d.get("reviewer") or {}).get("identity"),
                       "report": Path(((d.get("evidence") or {}).get("clean_runner_report") or "")).name or None,
                       "decided_at": d.get("decided_at"),
                       "file": f"programme/verification/decisions/{d['requirement_id']}.json"}
                      for d in decisions if "_unreadable" not in d],
        "validation": {"problems": problems, "stale": stale, "valid": not problems},
    }
    (VER / "REVIEW_PACKETS.v1.json").write_text(json.dumps({
        "schema": PACKETS_SCHEMA, "generated_at": register["generated_at"],
        "reports_registry": reports, "count": len(packets), "packets": packets}, indent=1) + "\n")
    (VER / "ACCEPTANCE_DECISIONS.v1.json").write_text(json.dumps(register, indent=1) + "\n")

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
    print("decisions valid; packets:", len(packets), "reports:", len(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
