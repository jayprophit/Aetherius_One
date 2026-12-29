"""Structured unittest evidence adapter v3 (G19-F009). Fail-closed."""
import argparse, hashlib, json, os, platform, subprocess, sys, time, traceback, unittest, warnings
if not __package__:  # Preserve direct-script CI and ordinary discovery imports.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from harness.test_evidence_validate import row_integrity_errors

VALID = {"pass", "failure", "error", "skip", "expected_failure", "unexpected_success"}
SEVERITY = {"pass": 0, "skip": 1, "expected_failure": 1, "failure": 2, "unexpected_success": 3, "error": 4}


class EvidenceValidationError(Exception):
    pass


def _git(*a):
    p = subprocess.run(["git"] + list(a), capture_output=True, text=True)
    if p.returncode != 0:
        raise EvidenceValidationError("git %s rc=%s %s" % (" ".join(a), p.returncode, p.stderr[-200:]))
    return p.stdout.strip()


def _sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _flat(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _flat(t)
        else:
            yield t


class Collector(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows, self.order, self.current, self.warn_kinds = {}, [], None, {}

    def _row(self, test):
        tid = test.id() if hasattr(test, "id") else str(test)
        if tid not in self.rows:
            self.rows[tid] = {"id": tid, "outcome": "unknown", "detail": "", "duration_s": 0.0,
                              "warnings": 0, "subtests": [], "events": []}
            self.order.append(tid)
        return self.rows[tid]

    def startTest(self, test):
        r = self._row(test)
        r["started"] = True
        r["started_at"] = time.time()
        r["module"] = type(test).__module__
        self.current = test.id()
        super().startTest(test)

    def stopTest(self, test):
        r = self._row(test)
        r["completed"] = True
        r["duration_s"] = round(time.time() - r.get("started_at", time.time()), 4)
        self.current = None
        super().stopTest(test)

    def _promote(self, r, outcome, detail=""):
        if SEVERITY.get(outcome, 4) >= SEVERITY.get(r["outcome"], 0) or r["outcome"] == "unknown":
            r["outcome"] = outcome
        if detail and not r["detail"]:
            r["detail"] = detail

    def _tb(self, err):
        return "".join(traceback.format_exception(*err))

    def addSuccess(self, test):
        super().addSuccess(test); self._promote(self._row(test), "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err); r = self._row(test); r["events"].append("failure"); self._promote(r, "failure", self._tb(err))

    def addError(self, test, err):
        super().addError(test, err); r = self._row(test)
        tid = r["id"]
        if any(k in tid for k in ("setUpClass", "tearDownClass", "setUpModule", "tearDownModule")):
            r["error_kind"] = "fixture_error"
        r["events"].append("error"); self._promote(r, "error", self._tb(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason); r = self._row(test); r["events"].append("skip"); self._promote(r, "skip", str(reason))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err); self._row(test)["events"].append("expected_failure"); self._promote(self._row(test), "expected_failure", self._tb(err))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test); self._row(test)["events"].append("unexpected_success"); self._promote(self._row(test), "unexpected_success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err); r = self._row(test)
        if err is None:
            r["subtests"].append({"subtest": str(subtest), "outcome": "pass"})
        else:
            out = "failure" if issubclass(err[0], test.failureException) else "error"
            r["subtests"].append({"subtest": str(subtest), "outcome": out, "traceback": self._tb(err)})
            self._promote(r, out, self._tb(err))

    def on_warning(self, message, category, filename, lineno, file=None, line=None):
        self.warn_kinds[category.__name__] = self.warn_kinds.get(category.__name__, 0) + 1
        r = self.rows.get(self.current) if self.current else None
        if r is not None:
            r["warnings"] += 1


def collect(start, pattern):
    pre = {"revision": _git("rev-parse", "HEAD"), "status": _git("status", "--porcelain=v1", "--untracked-files=all").splitlines()}
    adapter_hash = _sha256_file(__file__)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=start, pattern=pattern)
    discovered_ids = [t.id() for t in _flat(suite)]
    counted = suite.countTestCases()
    seen, dupes = set(), set()
    for i in discovered_ids:
        if i in seen:
            dupes.add(i)
        seen.add(i)
    col = Collector(); unraisable = []
    old_show, old_hook, old_filters = warnings.showwarning, sys.unraisablehook, warnings.filters[:]
    try:
        warnings.showwarning = col.on_warning
        warnings.simplefilter("always")
        sys.unraisablehook = lambda u: unraisable.append({"err": repr(u.exc_value)[:300], "object": repr(u.object)[:200]})
        t0 = time.perf_counter(); suite.run(col); elapsed = round(time.perf_counter() - t0, 3)
    finally:
        warnings.showwarning = old_show
        warnings.filters[:] = old_filters
        sys.unraisablehook = old_hook
    post = {"revision": _git("rev-parse", "HEAD"), "status": _git("status", "--porcelain=v1", "--untracked-files=all").splitlines()}
    rows = [col.rows[i] for i in col.order]
    unexecuted = [i for i in discovered_ids if i not in col.rows]
    counts = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    doc = {"schema": "engineering/test-evidence/v3.1", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "adapter": {"module": "harness.test_evidence", "sha256": adapter_hash},
           "revision": {"implementation": pre["revision"], "tree_before": pre["status"], "tree_after": post["status"],
                        "same_revision": pre["revision"] == post["revision"], "tree_unchanged": pre["status"] == post["status"]},
           "python": sys.version.split()[0], "platform": platform.platform(), "cwd": os.getcwd(),
           "discovery": {"start_dir": start, "pattern": pattern, "counted": counted,
                         "discovered": len(discovered_ids), "duplicate_ids": sorted(dupes),
                         "loader_errors": list(loader.errors), "unexecuted": unexecuted},
           "summary": {"tests_run": col.testsRun, "rows": len(rows), "counts": counts, "elapsed_s": elapsed,
                       "warnings_total": sum(col.warn_kinds.values()), "warning_kinds": col.warn_kinds,
                       "unraisable": unraisable},
           "tests": rows}
    return doc, col.wasSuccessful()


def validate(doc, native_ok):
    e = []; s, d, rv = doc["summary"], doc["discovery"], doc["revision"]
    if d["discovered"] == 0: e.append("empty discovery")
    if d["duplicate_ids"]: e.append("duplicate ids: %s" % d["duplicate_ids"][:5])
    if d["loader_errors"]: e.append("loader errors: %d" % len(d["loader_errors"]))
    if d["unexecuted"]: e.append("unexecuted: %d" % len(d["unexecuted"]))
    if s["rows"] != d["discovered"]: e.append("executed %d != discovered %d" % (s["rows"], d["discovered"]))
    seen, reconstructed = set(), {}
    for r in doc["tests"]:
        if not isinstance(r, dict):
            e.append("malformed result row")
            continue
        ident = r.get("id")
        if not isinstance(ident, str) or not ident.strip():
            e.append("missing/malformed result identity")
        elif ident in seen:
            e.append("duplicate result identity: %s" % ident)
        else:
            seen.add(ident)
        outcome = r.get("outcome")
        if not isinstance(outcome, str) or outcome not in VALID:
            e.append("unknown outcome: %s" % ident)
        else:
            reconstructed[outcome] = reconstructed.get(outcome, 0) + 1
        e.extend(row_integrity_errors(r))
    if s["counts"] != reconstructed:
        e.append("declared counts do not match reconstructed outcomes")
    if len(doc["tests"]) != s["rows"]:
        e.append("declared rows do not match result row count")
    if d["counted"] != d["discovered"]:
        e.append("counted tests do not match discovery")
    if sum(s["counts"].values()) != s["rows"]: e.append("counts do not sum to rows")
    if s["tests_run"] != s["rows"]: e.append("testsRun %d != rows %d" % (s["tests_run"], s["rows"]))
    failing = sum(s["counts"].get(k, 0) for k in ("failure", "error", "unexpected_success"))
    if native_ok and failing: e.append("contradiction: native success but %d failing rows" % failing)
    if (not native_ok) and failing == 0 and not d["loader_errors"]: e.append("contradiction: native failure unexplained by rows")
    if not rv["same_revision"]: e.append("revision changed during run")
    if rv["tree_before"]: e.append("dirty working tree before execution: %d paths" % len(rv["tree_before"]))
    if rv["tree_after"]: e.append("dirty working tree after execution: %d paths" % len(rv["tree_after"]))
    if s["unraisable"]: e.append("unraisable exceptions: %d" % len(s["unraisable"]))
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="harness/tests"); ap.add_argument("--pattern", default="test_*.py"); ap.add_argument("--out", default="")
    a = ap.parse_args()
    doc, native_ok = collect(a.start, a.pattern)
    errs = validate(doc, native_ok)
    doc["validation"] = {"native_was_successful": native_ok, "errors": errs, "valid_evidence": not errs,
                         "clean_tree": not doc["revision"]["tree_before"] and not doc["revision"]["tree_after"],
                         "acceptance_eligible": native_ok and not errs}
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, sort_keys=True)
    print(json.dumps({"discovered": doc["discovery"]["discovered"], "rows": doc["summary"]["rows"], "tests_run": doc["summary"]["tests_run"],
                      "counts": doc["summary"]["counts"], "native_ok": native_ok, "validation_errors": errs,
                      "same_revision": doc["revision"]["same_revision"], "tree_unchanged": doc["revision"]["tree_unchanged"]}))
    return 0 if (native_ok and not errs) else 1


if __name__ == "__main__":
    sys.exit(main())
