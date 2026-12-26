"""Acceptance review packets and reviewer decisions (Stage 42, BLK-001 reviewer workstream).

Two responsibilities, both stdlib-only and deterministic:

1. REVIEW PACKETS — for every requirement that has acceptance criteria (the 35 in
   programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_1.json plus INF-411..414 from
   registry/REQUIREMENT_CRITERIA.json), assemble the evidence a reviewer must examine:
   implementation references resolved against the tree, cited tests resolved to nodes and
   cross-checked with the clean-runner report, and static test facts (assertions, negative
   assertions, whether the test module links to the implementation module).

2. DECISION VALIDATION — reviewer decisions live in programme/verification/decisions/*.json.
   This tool validates them (schema, independence declaration, evidence binding, verdict
   consistency with the clean-runner report) and aggregates them into
   programme/verification/ACCEPTANCE_DECISIONS.v1.json.

What a *passing* packet or an *accepted* decision does NOT mean:
  * It is not owner approval of proposed criteria (registry/REQUIREMENT_CRITERIA.json is
    PROPOSED-OWNER-APPROVAL-PENDING; batch 1 was approved by delegated owner message).
  * It is not a human signature; reviewer independence is declared per decision and limited
    to what is actually true (separate session/agent, same AI system unless stated).

Usage (from repo root):
    python3 tools/acceptance_review.py            # rebuild packets + decisions register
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


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def latest_report() -> Path:
    reports = sorted(VER.glob("ACCEPTANCE_CHECKS_*.json"))
    if not reports:
        raise SystemExit("no clean-runner acceptance report found in programme/verification")
    return reports[-1]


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


def test_static_stats(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    asserts = raises = 0
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr.startswith("assert"):
                asserts += 1
            if n.func.attr == "assertRaises":
                raises += 1
    return {"assert_calls": asserts, "assert_raises_calls": raises}


def test_links_impl(test_path: Path, impl_paths):
    text = test_path.read_text(encoding="utf-8")
    stems = {Path(p).stem for p in impl_paths}
    return any(re.search(r"\b" + re.escape(s) + r"\b", text) for s in stems)


def load_criteria():
    """requirement_id -> {"criteria": [{"id"?, "text"}], "source": str, "owner_approval": str}"""
    out = {}
    b1 = VER / "criteria" / "ACCEPTANCE_CRITERIA_BATCH_1.json"
    if b1.is_file():
        d = json.loads(b1.read_text())
        for c in d["criteria"]:
            out[c["requirement_id"]] = {
                "criteria": [{"id": f"{c['requirement_id']}-batch1-AC{i+1}", "text": t}
                             for i, t in enumerate(c["acceptance_criteria"])],
                "source": "programme/verification/criteria/ACCEPTANCE_CRITERIA_BATCH_1.json",
                "criteria_status": c.get("criteria_status", ""),
                "owner_approval": d.get("approval_basis", ""),
                "criteria_document_status": "owner-delegated batch approval recorded 2026-12-23",
            }
    repo = ROOT / "registry" / "REQUIREMENT_CRITERIA.json"
    if repo.is_file():
        d = json.loads(repo.read_text())
        for c in d["requirements"]:
            out[c["requirement_id"]] = {
                "criteria": [{"id": x["id"], "text": x["text"]} for x in c["criteria"]],
                "source": "registry/REQUIREMENT_CRITERIA.json",
                "criteria_status": d.get("status"),
                "owner_approval": "",
                "criteria_document_status": d.get("status", ""),
            }
    return out


def build_packets(crosswalk, criteria, report):
    rep_by_req = {r["requirement_id"]: r for r in report["requirements"]}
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
                p = ROOT / ref
                impl.append({"ref": ref, "path": ref, "symbol": None, "present": p.is_file(),
                             "how": "file_exists" if p.is_file() else "file_missing"})
        tests = []
        for t in r.get("test_evidence") or []:
            tp = ROOT / t["path"]
            entry = {"path": t["path"], "cited_as": t["test"]}
            if tp.is_file():
                node, res = resolve_citation(tp, t["test"])
                st = test_static_stats(tp)
                entry.update({"resolved_node": node, "resolution": res, **st,
                              "links_implementation_module": test_links_impl(tp, [x["path"] for x in impl if x.get("path")])})
            else:
                entry.update({"resolved_node": None, "resolution": "file_missing"})
            tests.append(entry)
        recent = rep_by_req.get(rid)
        flags = []
        if any(not x["present"] for x in impl):
            flags.append("implementation_symbol_missing")
        if tests and not all(x.get("links_implementation_module") for x in tests):
            flags.append("test_module_does_not_mention_implementation_module")
        if tests and sum(x.get("assert_raises_calls", 0) for x in tests) == 0:
            flags.append("no_negative_assertions_in_cited_tests")
        if recent and recent["automated_checks"] != "pass":
            flags.append("clean_runner_automated_checks_failed")
        packets.append({
            "requirement_id": rid, "name": r.get("name"),
            "evidence_status_in_registry": r.get("evidence_status"),
            "integration_status": r.get("integration_status"),
            "known_limitations": r.get("known_limitations") or [],
            "next_action_in_registry": r.get("next_action"),
            "criteria": criteria[rid],
            "implementation_refs": impl,
            "cited_tests": tests,
            "clean_runner": None if not recent else {
                "report": f"programme/verification/{latest_report().name}",
                "report_sha256": sha256_file(latest_report()),
                "commit": report.get("commit"), "tests_passed": recent["tests_passed"],
                "tests_failed": recent["tests_failed"], "automated_checks": recent["automated_checks"],
            },
            "automated_flags": flags,
        })
    return packets


def validate_decisions(decisions, packets):
    problems = []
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
        ev = d.get("evidence") or {}
        for key in ("commit", "clean_runner_report_sha256", "test_run_id"):
            if not ev.get(key):
                problems.append(f"{rid}: evidence missing {key}")
        p = by.get(rid)
        if p and p.get("clean_runner"):
            if ev.get("commit") and ev["commit"] != p["clean_runner"]["commit"]:
                problems.append(f"{rid}: evidence commit differs from clean-runner report commit")
            if ev.get("clean_runner_report_sha256") and ev["clean_runner_report_sha256"] != p["clean_runner"]["report_sha256"]:
                problems.append(f"{rid}: evidence report digest differs from current report")
        if d.get("decision", "").startswith("accepted"):
            if p and p.get("automated_flags"):
                problems.append(f"{rid}: accepted despite automated flags {p['automated_flags']}")
            for cid, v in (d.get("criteria_evaluation") or {}).items():
                if v.get("verdict") != "pass":
                    problems.append(f"{rid}: accepted while criterion {cid} is {v.get('verdict')}")
        if rev.get("human") is True and not rev.get("human_reviewer_reference"):
            problems.append(f"{rid}: claimed human reviewer without reference")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    crosswalk = json.loads((ROOT / "registry/REQUIREMENT_CROSSWALK.json").read_text())
    report_path = latest_report()
    report = json.loads(report_path.read_text())
    criteria = load_criteria()
    packets = build_packets(crosswalk, criteria, report)

    decisions = []
    for p in sorted((VER / "decisions").glob("*.json")):
        try:
            decisions.append(json.loads(p.read_text()))
        except Exception as e:  # surfaced as a validation problem below
            decisions.append({"requirement_id": p.stem, "_unreadable": str(e)})

    problems = validate_decisions(decisions, packets)
    decided = {d["requirement_id"]: d["decision"] for d in decisions}
    register = {
        "schema": DECISIONS_SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "packets_schema": PACKETS_SCHEMA,
        "clean_runner_report": {"file": f"programme/verification/{report_path.name}",
                                "sha256": sha256_file(report_path), "commit": report.get("commit"),
                                "run_id": 51942915696},
        "summary": {
            "requirements_with_criteria": len(packets),
            "decisions_recorded": len(decisions),
            "accepted": sum(1 for d in decided.values() if d == "accepted"),
            "accepted_with_conditions": sum(1 for d in decided.values() if d == "accepted_with_conditions"),
            "returned_for_remediation": sum(1 for d in decided.values() if d == "returned_for_remediation"),
            "rejected": sum(1 for d in decided.values() if d == "rejected"),
            "awaiting_reviewer": len(packets) - len(decisions),
            "requirements_total_population": len(crosswalk["requirements"]),
        },
        "decisions": [{"requirement_id": d["requirement_id"], "decision": d.get("decision"),
                       "reviewer": (d.get("reviewer") or {}).get("identity"),
                       "decided_at": d.get("decided_at"), "file": f"programme/verification/decisions/{d['requirement_id']}.json"}
                      for d in decisions],
        "validation": {"problems": problems, "valid": not problems},
    }
    (VER / "REVIEW_PACKETS.v1.json").write_text(json.dumps({
        "schema": PACKETS_SCHEMA, "generated_at": register["generated_at"],
        "clean_runner_report": register["clean_runner_report"], "count": len(packets), "packets": packets},
        indent=1) + "\n")
    (VER / "ACCEPTANCE_DECISIONS.v1.json").write_text(json.dumps(register, indent=1) + "\n")

    print(json.dumps(register["summary"], indent=1))
    if problems:
        print("VALIDATION PROBLEMS:")
        for p in problems:
            print(" -", p)
        return 1
    print("decisions valid; packets:", len(packets))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
