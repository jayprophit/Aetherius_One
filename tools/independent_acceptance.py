"""Clean-runner acceptance checks for requirements with cited tests (BLK-001 groundwork).

Stage 41. For every requirement in registry/REQUIREMENT_CROSSWALK.json that already
carries cited test evidence, this runner executes the *cited test nodes* in the current
process environment (intended: a clean GitHub-hosted runner at a pinned commit) and
records per-requirement automated verdicts for the first two acceptance criteria:

  AC-1  the cited test(s) exist and exercise the requirement's behaviour
  AC-2  every cited test executes in the recorded runtime and passes
  AC-3  known limitations accepted as scope exclusions — ALWAYS left pending (owner judgement)

Scope of what this is, and is not:
* It is automated re-execution in an environment separate from the implementing device.
* It is NOT a human or second-agent review verdict; `independent_reviewer_signoff` is
  always false and `accepted` is never claimed here.
* Requirements without cited tests (587 of 620) are not assessed and remain pending.

Usage:
    python3 tools/independent_acceptance.py --commit <sha> --out report.json
Exit code 0 iff every cited test passed.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "aetherius.independent-acceptance-report/v1"


def module_name(path: str) -> str:
    p = Path(path)
    parts = list(p.with_suffix("").parts)
    if parts and parts[0] == "harness":
        return ".".join(parts)
    return ".".join(parts)


def resolve_citation(path: str, node: str):
    """Crosswalk citations are either Class.method or a bare method name.

    Returns (resolved_node, resolution). A bare method name is uniquely qualified by AST
    inspection of the cited test file; ambiguity or absence stays unresolved and is reported.
    """
    if "." in node:
        return node, "class_qualified_in_crosswalk"
    try:
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    except Exception:
        return node, "unresolved_unreadable_file"
    classes = []
    for cls in ast.walk(tree):
        if isinstance(cls, ast.ClassDef):
            for fn in cls.body:
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name == node:
                    classes.append(cls.name)
    if len(classes) == 1:
        return f"{classes[0]}.{node}", "resolved_by_ast_class_lookup"
    if not classes:
        return node, "unresolved_no_such_test_method"
    return node, "unresolved_ambiguous_class"


def run_node(module: str, node: str, timeout: float):
    started = time.time()
    try:
        proc = subprocess.run([sys.executable, "-m", "unittest", f"{module}.{node}"],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
        rc = proc.returncode
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-6:]
    except subprocess.TimeoutExpired:
        rc = 124
        tail = ["TIMEOUT after %.0fs" % timeout]
    return {"module": module, "node": node, "returncode": rc, "passed": rc == 0,
            "seconds": round(time.time() - started, 2), "output_tail": tail}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--commit", default=os.environ.get("GITHUB_SHA", "unknown"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=float, default=180.0)
    args = ap.parse_args(argv)

    crosswalk_path = ROOT / "registry/REQUIREMENT_CROSSWALK.json"
    crosswalk = json.loads(crosswalk_path.read_text())
    reqs = crosswalk["requirements"]

    cache = {}
    results = []
    for r in reqs:
        cited = r.get("test_evidence") or []
        if not cited:
            continue
        per_req = []
        for t in cited:
            key = (t["path"], t["test"])
            if key not in cache:
                mod = module_name(t["path"])
                resolved, resolution = resolve_citation(t["path"], t["test"])
                if not (ROOT / t["path"]).is_file():
                    cache[key] = {"module": mod, "node": t["test"], "cited_as": t["test"],
                                  "resolved_node": resolved, "citation_resolution": "unresolved_missing_file",
                                  "returncode": 127, "passed": False, "seconds": 0.0,
                                  "output_tail": ["cited test file missing at this commit"]}
                elif resolution.startswith("unresolved"):
                    cache[key] = {"module": mod, "node": t["test"], "cited_as": t["test"],
                                  "resolved_node": resolved, "citation_resolution": resolution,
                                  "returncode": 126, "passed": False, "seconds": 0.0,
                                  "output_tail": ["citation could not be resolved to an executable test node"]}
                else:
                    res = run_node(mod, resolved, args.timeout)
                    res.update({"cited_as": t["test"], "resolved_node": resolved, "citation_resolution": resolution})
                    cache[key] = res
            per_req.append(dict(cache[key], path=t["path"]))
        passed = sum(1 for x in per_req if x["passed"])
        failed = len(per_req) - passed
        results.append({
            "requirement_id": r["requirement_id"],
            "name": r.get("name"),
            "cited_tests": len(per_req),
            "tests_passed": passed,
            "tests_failed": failed,
            "tests": per_req,
            "criteria": {
                "AC-1_cited_tests_exist_and_execute": failed == 0,
                "AC-2_cited_tests_pass_in_recorded_runtime": failed == 0,
                "AC-3_known_limitations_accepted_by_owner": "pending_owner_acceptance",
            },
            "automated_checks": "pass" if failed == 0 else "fail",
            "independent_reviewer_signoff": False,
            "accepted": False,
            "evidence_status_in_registry": r.get("evidence_status"),
            "known_limitations": r.get("known_limitations") or [],
            "next_action": r.get("next_action"),
        })

    distinct = list(cache.values())
    report = {
        "schema": SCHEMA,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": args.commit,
        "crosswalk_sha256": __import__("hashlib").sha256(crosswalk_path.read_bytes()).hexdigest(),
        "runtime": {"python": sys.version.split()[0], "platform": platform.platform(),
                    "github_actions": bool(os.environ.get("GITHUB_ACTIONS")),
                    "runner": "github-actions-clean-runner" if os.environ.get("GITHUB_ACTIONS") else "local-runtime"},
        "independence": {
            "environment_separate_from_implementing_device": bool(os.environ.get("GITHUB_ACTIONS")),
            "reviewer": "automated acceptance checks (no human or second-agent sign-off)",
            "independent_reviewer_signoff": False,
            "not_claimed": ["independent human review", "functional acceptance beyond cited tests", "requirements without cited tests"],
        },
        "citation_findings": {
            "distinct_citations": len(distinct),
            "class_qualified_in_crosswalk": sum(1 for x in distinct if x.get("citation_resolution") == "class_qualified_in_crosswalk"),
            "resolved_by_ast_class_lookup": sum(1 for x in distinct if x.get("citation_resolution") == "resolved_by_ast_class_lookup"),
            "unresolved": sum(1 for x in distinct if str(x.get("citation_resolution", "")).startswith("unresolved")),
            "unqualified_entries": [
                {"path": k[0], "cited_as": k[1], "resolved_node": v.get("resolved_node"),
                 "resolution": v.get("citation_resolution")}
                for k, v in cache.items() if v.get("citation_resolution") != "class_qualified_in_crosswalk"
            ],
            "note": "The crosswalk was NOT rewritten (its digest is pinned by Stage 39 tests). Bare-method citations are resolved by AST and reported as a register defect to fix without renumbering.",
        },
        "population": {"requirements_total": len(reqs),
                       "requirements_with_cited_tests": len(results),
                       "requirements_without_cited_tests": len(reqs) - len(results)},
        "summary": {
            "distinct_tests_run": len(distinct),
            "distinct_tests_passed": sum(1 for x in distinct if x["passed"]),
            "distinct_tests_failed": sum(1 for x in distinct if not x["passed"]),
            "requirements_automated_checks_passed": sum(1 for x in results if x["automated_checks"] == "pass"),
            "requirements_automated_checks_failed": sum(1 for x in results if x["automated_checks"] == "fail"),
            "requirements_accepted": 0,
        },
        "requirements": results,
    }
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(report, indent=1) + "\n")
    s = report["summary"]
    print("INDEPENDENT ACCEPTANCE CHECKS — commit %s runner=%s" % (args.commit, report["runtime"]["runner"]))
    print("requirements with cited tests: %d/%d | distinct tests: %d | passed: %d | failed: %d" % (
        len(results), len(reqs), s["distinct_tests_run"], s["distinct_tests_passed"], s["distinct_tests_failed"]))
    print("automated checks passed (AC-1,AC-2): %d | failed: %d | accepted: 0 | independent_reviewer_signoff: false" % (
        s["requirements_automated_checks_passed"], s["requirements_automated_checks_failed"]))
    for x in results:
        if x["automated_checks"] != "pass":
            print("FAIL", x["requirement_id"], [t["node"] for t in x["tests"] if not t["passed"]])
    return 0 if s["distinct_tests_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
