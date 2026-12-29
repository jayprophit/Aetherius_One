"""Programme-wide evidence-integrity audit of registry/REQUIREMENT_CROSSWALK.json (Stage 48).

Extends the existing acceptance-review checks (tools/acceptance_review.py) to the whole 620
requirement population. It separates STATIC evidence-binding defects (missing symbols, broken or
unresolved test citations, absent negative assertions, missing criteria) from DYNAMIC functional
verification (which only the clean runner + reviewer can establish).

Outputs (deterministic):
    programme/verification/EVIDENCE_AUDIT.v1.json
    programme/verification/EVIDENCE_AUDIT.v1.md

Usage:  python3 tools/evidence_audit.py          # write reports
        python3 tools/evidence_audit.py --check  # exit 1 if any *static* defect exists in a
                                                 # requirement that is currently cited with evidence
NOTE: a missing citation does NOT prove missing functionality, and a valid citation does not prove
the requirement is satisfied — it is a mapping quality signal only.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "programme/verification"
SCHEMA = "aetherius.evidence-audit/v1"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from harness.evidence_paths import implementation_reference_valid


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def symbols_defined(path: Path):
    """Return (set_of_top_level_names, all_defined_names, ast_ok)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:
        return set(), set(), False
    all_names = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            all_names.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    all_names.add(t.id)
    return all_names, all_names, True


class Cache:
    def __init__(self):
        self.sym = {}
        self.classes = {}
        self.stats = {}

    def symbols(self, rel):
        if rel not in self.sym:
            p = ROOT / rel
            self.sym[rel] = symbols_defined(p) if p.is_file() else (set(), set(), False)
        return self.sym[rel]

    def test_info(self, rel):
        if rel not in self.classes:
            p = ROOT / rel
            info = {"exists": p.is_file(), "classes": {}, "asserts": 0, "raises": 0, "negative_named_tests": 0}
            if p.is_file():
                try:
                    tree = ast.parse(p.read_text(encoding="utf-8"))
                    for n in ast.walk(tree):
                        if isinstance(n, ast.ClassDef):
                            for f in n.body:
                                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                    info["classes"].setdefault(f.name, []).append(n.name)
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                            if n.func.attr.startswith("assert"):
                                info["asserts"] += 1
                            if n.func.attr == "assertRaises":
                                info["raises"] += 1
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_") and re.search(
                                r"(reject|invalid|unknown|tamper|negative|den(?:y|ied)|forbidden|unauthori[sz]ed|overflow|stale|missing)", n.name, re.I):
                            info["negative_named_tests"] += 1
                except SyntaxError:
                    info["parse_error"] = True
            self.classes[rel] = info
        return self.classes[rel]


def audit(*, write_reports=False):
    cw = json.loads((ROOT / "registry/REQUIREMENT_CROSSWALK.json").read_text())
    reqs = cw["requirements"]
    crit_ids = set()
    for p in sorted((OUT / "criteria").glob("ACCEPTANCE_CRITERIA_BATCH_*.json")):
        crit_ids |= {c["requirement_id"] for c in json.loads(p.read_text()).get("criteria", [])}
    repo_crit = ROOT / "registry/REQUIREMENT_CRITERIA.json"
    if repo_crit.is_file():
        crit_ids |= {c["requirement_id"] for c in json.loads(repo_crit.read_text())["requirements"]}

    cache = Cache()
    records, defects = [], {}

    def add_defect(code, rid):
        defects.setdefault(code, {"code": code, "count": 0, "examples": []})
        defects[code]["count"] += 1
        if len(defects[code]["examples"]) < 8:
            defects[code]["examples"].append(rid)

    for r in reqs:
        rid = r["requirement_id"]
        d = []
        impl_refs = r.get("implementation_evidence") or []
        tests = r.get("test_evidence") or []
        if not impl_refs:
            d.append("no_implementation_mapping")
        for ref in impl_refs:
            if ":" in ref:
                path, sym = ref.split(":", 1)
                names, _, ok = cache.symbols(path)
                if not ok:
                    d.append("implementation_path_missing_or_unparsable")
                    add_defect("implementation_path_missing_or_unparsable", rid)
                    break
                # Exact Python declarations (including Class.method), not
                # flat names from unrelated classes, match the crosswalk gate.
                if (not implementation_reference_valid(ROOT, ref) if path.endswith(".py") else sym not in names):
                    d.append(f"implementation_symbol_missing:{ref}")
                    add_defect("implementation_symbol_missing", rid)
            elif not (ROOT / ref).is_file():
                d.append(f"implementation_file_missing:{ref}")
                add_defect("implementation_file_missing", rid)
        if not tests:
            d.append("no_test_citation")
            add_defect("no_test_citation", rid)
        for t in tests:
            info = cache.test_info(t["path"])
            if not info["exists"]:
                d.append(f"test_path_missing:{t['path']}")
                add_defect("test_path_missing", rid)
                continue
            node = t["test"]
            if "." in node:
                cls, meth = node.split(".", 1)
                ok = meth in info["classes"] and cls in info["classes"].get(meth, [])
                if not ok:
                    d.append(f"test_node_unresolved:{node}")
                    add_defect("test_node_unresolved", rid)
            else:
                if node not in info["classes"]:
                    d.append(f"test_node_unresolved:{node}")
                    add_defect("test_node_unresolved", rid)
                else:
                    add_defect("bare_method_test_citation", rid)
        if tests:
            raises = sum(cache.test_info(t["path"]).get("raises", 0) for t in tests)
            neg_named = sum(cache.test_info(t["path"]).get("negative_named_tests", 0) for t in tests)
            if raises == 0 and neg_named == 0:
                d.append("no_negative_assertions_in_cited_tests")
                add_defect("no_negative_assertions_in_cited_tests", rid)
        if rid not in crit_ids:
            d.append("no_acceptance_criteria")
        records.append({"requirement_id": rid, "name": r.get("name"), "criteria": rid in crit_ids,
                        "impl_refs": len(impl_refs), "test_citations": len(tests),
                        "static_defects": d})

    n = len(records)
    with_impl = sum(1 for x in records if x["impl_refs"])
    with_tests = sum(1 for x in records if x["test_citations"])
    with_crit = sum(1 for x in records if x["criteria"])
    clean_ev = [x["requirement_id"] for x in records if x["impl_refs"] and x["test_citations"] and not x["static_defects"]]
    report = {
        "schema": SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "population": n,
        "crosswalk_sha256": sha(ROOT / "registry/REQUIREMENT_CROSSWALK.json"),
        "note": ("Static evidence-binding audit only. A missing citation is not proof of missing "
                 "functionality; a valid citation is not proof of satisfaction. Dynamic verification "
                 "is the clean-runner report + reviewer decision."),
        "summary": {
            "requirements": n,
            "with_implementation_mapping": with_impl,
            "with_test_citations": with_tests,
            "with_acceptance_criteria": with_crit,
            "without_implementation_mapping": n - with_impl,
            "without_test_citation": n - with_tests,
            "without_acceptance_criteria": n - with_crit,
            "fully_static_clean": len(clean_ev),
            "static_defect_codes": len(defects),
            "requirements_with_any_static_defect": sum(1 for x in records if x["static_defects"]),
        },
        "defect_counts": {k: {"count": v["count"], "examples": v["examples"]} for k, v in sorted(defects.items(), key=lambda kv: -kv[1]["count"])},
        "statically_clean_requirement_ids": clean_ev,
        "records": records,
    }
    if write_reports:
        (OUT / "EVIDENCE_AUDIT.v1.json").write_text(json.dumps(report, indent=1) + "\n")
        md = ["# Evidence-integrity audit (static) — programme-wide\n",
              f"Population: {n} requirements · crosswalk sha256 `{report['crosswalk_sha256']}`\n",
              "| Measure | Count |", "|---|---:|"]
        for k, v in report["summary"].items():
            md.append(f"| {k} | {v} |")
        md.append("\n## Static defect codes\n")
        md.append("| Code | Requirements | Examples |")
        md.append("|---|---:|---|")
        for k, v in report["defect_counts"].items():
            md.append(f"| {k} | {v['count']} | {', '.join(v['examples'])} |")
        md.append("\n" + report["note"] + "\n")
        (OUT / "EVIDENCE_AUDIT.v1.md").write_text("\n".join(md) + "\n")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    rep = audit(write_reports=not args.check)
    s = rep["summary"]
    print(json.dumps(s, indent=1))
    for k, v in rep["defect_counts"].items():
        print(f"{v['count']:5d}  {k}  e.g. {v['examples'][:3]}")
    if args.check:
        # gate only on defects inside requirements that actually carry evidence citations
        evidenced = {r for r in rep["statically_clean_requirement_ids"]}
        cited = {x["requirement_id"] for x in rep["records"] if x["test_citations"] or x["impl_refs"]}
        bad = cited - evidenced
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
