"""Clean-runner acceptance checks for requirements with cited tests (BLK-001 groundwork).

Stage 41. For every requirement in registry/REQUIREMENT_CROSSWALK.json that already
carries cited test evidence, this runner executes the *cited test nodes* in the current
process environment (intended: a clean GitHub-hosted runner at a pinned commit) and
records per-requirement automated verdicts for the first two acceptance criteria:

  AC-1  the cited test(s) exist and execute as the exact named nodes
  AC-2  every cited test runs once in the recorded runtime and truly passes
  AC-3  known limitations accepted as scope exclusions — ALWAYS left pending (owner judgement)

Scope of what this is, and is not:
* It is automated re-execution in an environment separate from the implementing device.
* It is NOT a human or second-agent review verdict; `independent_reviewer_signoff` is
  always false and `accepted` is never claimed here.
* Requirements without cited tests are not assessed and remain pending.
* Test identity/actual execution do not prove the adequacy of cited behaviour.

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
import re
import tempfile
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "aetherius.independent-acceptance-report/v1"


_PATH_RE = re.compile(r"harness/tests/(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*[.]py")
_MODULE_RE = re.compile(r"harness[.]tests[.](?:[A-Za-z_][A-Za-z0-9_]*[.])*[A-Za-z_][A-Za-z0-9_]*")
_NODE_RE = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]*[.])?test_[A-Za-z0-9_]+")


def _safe_citation_path(path):
    if not isinstance(path, str) or not _PATH_RE.fullmatch(path):
        return False
    candidate = ROOT / path
    # Do not chase a symlink out of the checked-out source snapshot.
    return candidate.resolve() == candidate and candidate.is_file()


def module_name(path: str) -> str:
    return ".".join(Path(path).with_suffix("").parts)


def resolve_citation(path: str, node: str):
    """Resolve only a direct, exact named test method from the cited source."""
    if not _safe_citation_path(path):
        return node, "unresolved_invalid_or_missing_path"
    if not isinstance(node, str) or not _NODE_RE.fullmatch(node):
        return node, "unresolved_invalid_test_node"
    try:
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeError):
        return node, "unresolved_unreadable_file"
    qualified = "." in node
    cls_name, method = node.split(".") if qualified else (None, node)
    classes = []
    for cls in tree.body:
        if isinstance(cls, ast.ClassDef) and (cls_name is None or cls.name == cls_name):
            for fn in cls.body:
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name == method:
                    classes.append(cls.name)
    if len(classes) == 1:
        return f"{classes[0]}.{method}", ("class_qualified_in_crosswalk" if qualified
                    else "resolved_by_ast_class_lookup")
    if not classes:
        return node, "unresolved_no_such_test_method"
    return node, "unresolved_ambiguous_class"


# Run one cited node in a fresh process. The structured receipt is written
# independently of the test's stdout/stderr, so a skipped test or a fake
# printed "OK" cannot become a passing test just because the exit code is zero.
# This is trusted repository test execution, not isolation of malicious code.
_CHILD = r"""
import importlib, json, pathlib, sys, unittest
module, node, receipt = sys.argv[1:]
expected = module + "." + node
mod = importlib.import_module(module)
expected_path = pathlib.Path.cwd().joinpath(*module.split(".")).with_suffix(".py")
if pathlib.Path(mod.__file__).resolve() != expected_path:
    raise RuntimeError("loaded module differs from cited source")

class ExactResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started_ids = []
        self.success_ids = []
    def startTest(self, test):
        self.started_ids.append(test.id())
        super().startTest(test)
    def addSuccess(self, test):
        self.success_ids.append(test.id())
        super().addSuccess(test)

suite = unittest.defaultTestLoader.loadTestsFromName(expected)
result = unittest.TextTestRunner(resultclass=ExactResult, verbosity=1).run(suite)
data = {"tests_run": result.testsRun, "executed_test_ids": result.started_ids,
        "successful_test_ids": result.success_ids, "skipped": len(result.skipped),
        "expected_failures": len(result.expectedFailures),
        "unexpected_successes": len(result.unexpectedSuccesses),
        "failures": len(result.failures), "errors": len(result.errors)}
pathlib.Path(receipt).write_text(json.dumps(data), encoding="utf-8")
sys.exit(0 if (result.wasSuccessful() and data["tests_run"] == 1
              and data["executed_test_ids"] == [expected]
              and data["successful_test_ids"] == [expected]
              and not any(data[k] for k in ("skipped", "expected_failures",
                          "unexpected_successes", "failures", "errors"))) else 1)
"""


def run_node(module: str, node: str, timeout: float):
    started = time.time()
    metrics = {"tests_run": 0, "executed_test_ids": [], "successful_test_ids": [],
               "skipped": 0, "expected_failures": 0, "unexpected_successes": 0,
               "failures": 0, "errors": 0}
    rc, tail, receipt_valid = 126, ["invalid or unresolved exact test citation"], False
    if (isinstance(module, str) and _MODULE_RE.fullmatch(module)
            and isinstance(node, str) and "." in node
            and resolve_citation(module.replace(".", "/") + ".py", node)[1] == "class_qualified_in_crosswalk"):
        try:
            with tempfile.TemporaryDirectory(prefix="aetherius-cited-test-") as tmp:
                receipt = Path(tmp) / "result.json"
                proc = subprocess.run([sys.executable, "-c", _CHILD, module, node, str(receipt)],
                                      cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
                rc = proc.returncode
                tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-6:]
                if receipt.is_file() and receipt.stat().st_size <= 65536:
                    data = json.loads(receipt.read_text(encoding="utf-8"))
                    if (isinstance(data, dict) and set(data) == set(metrics)
                            and all(type(data[k]) is int and data[k] >= 0 for k in metrics
                                    if type(metrics[k]) is int)
                            and all(isinstance(data[k], list) and all(isinstance(x, str) for x in data[k])
                                    for k in ("executed_test_ids", "successful_test_ids"))):
                        metrics = data
                        receipt_valid = True
        except subprocess.TimeoutExpired:
            rc = 124
            tail = ["TIMEOUT after %.0fs" % timeout]
        except (OSError, UnicodeError, ValueError):
            rc = 125
            tail = ["could not read exact test execution receipt"]
    expected = module + "." + node
    passed = (rc == 0 and receipt_valid and metrics["tests_run"] == 1
              and metrics["executed_test_ids"] == metrics["successful_test_ids"] == [expected]
              and not any(metrics[k] for k in ("skipped", "expected_failures", "unexpected_successes",
                                               "failures", "errors")))
    return {"module": module, "node": node, "returncode": rc, "passed": passed,
            "seconds": round(time.time() - started, 2), "output_tail": tail,
            "execution_receipt_valid": receipt_valid, **metrics}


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
                if resolution.startswith("unresolved"):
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
        "source_archive_sha256": os.environ.get("ARCHIVE_SHA"),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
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
            "note": "The crosswalk was NOT rewritten. Bare-method citations are resolved by AST. distinct_tests_run is the legacy count of attempted distinct citations; distinct_tests_with_exact_started_node counts a single matching started node, including skips; only distinct_tests_passed counts successful executions.",
        },
        "population": {"requirements_total": len(reqs),
                       "requirements_with_cited_tests": len(results),
                       "requirements_without_cited_tests": len(reqs) - len(results)},
        "summary": {
            "distinct_tests_run": len(distinct),
            "distinct_resolved_test_identities": len({(x["module"], x["resolved_node"]) for x in distinct
                                                    if not x["citation_resolution"].startswith("unresolved")}),
            "distinct_successful_test_identities": len({(x["module"], x["resolved_node"]) for x in distinct
                                                       if x["passed"]}),
            "distinct_tests_with_exact_started_node": sum(1 for x in distinct if x.get("execution_receipt_valid")
                and x.get("tests_run") == 1 and x.get("executed_test_ids") == [x["module"] + "." + x["resolved_node"]]),
            "distinct_tests_skipped": sum(1 for x in distinct if x.get("skipped", 0)),
            "distinct_tests_expected_failure": sum(1 for x in distinct if x.get("expected_failures", 0)),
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
    print("requirements with cited tests: %d/%d | distinct citations: %d | passed: %d | failed: %d" % (
        len(results), len(reqs), s["distinct_tests_run"], s["distinct_tests_passed"], s["distinct_tests_failed"]))
    print("distinct resolved identities: %d | distinct successful identities: %d" %
          (s["distinct_resolved_test_identities"], s["distinct_successful_test_identities"]))
    print("automated checks passed (AC-1,AC-2): %d | failed: %d | accepted: 0 | independent_reviewer_signoff: false" % (
        s["requirements_automated_checks_passed"], s["requirements_automated_checks_failed"]))
    for x in results:
        if x["automated_checks"] != "pass":
            print("FAIL", x["requirement_id"], [t["node"] for t in x["tests"] if not t["passed"]])
    return 0 if s["distinct_tests_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
