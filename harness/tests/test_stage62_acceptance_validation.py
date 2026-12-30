"""Stage 62 (S60-F004..F007): strengthened acceptance decision validation and read-only check."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import acceptance_review as ar

VER = ROOT / "programme" / "verification"
DEC = VER / "decisions" / "INF-032.json"


class AcceptanceStrengtheningTests(unittest.TestCase):
    def setUp(self):
        self.decision = ar.load_decision(DEC)
        self.packets = json.loads((VER / "REVIEW_PACKETS.v1.json").read_text())["packets"]
        self.reports = {}
        for p in VER.glob("ACCEPTANCE_CHECKS_*.json"):
            m = ar.re.search(r"ACCEPTANCE_CHECKS_(\d+)\.json$", p.name)
            self.reports[p.name] = {
                "file": p.name, "path": f"programme/verification/{p.name}",
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "run_id": int(m.group(1)) if m else None,
                "commit": json.loads(p.read_text()).get("commit"),
            }
        problems, stale = ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertEqual(problems, [])
        # A historical accepted record may legitimately become stale as its
        # implementation or cited tests evolve. Validate exact stale entries
        # independently from the stored digests; never refresh those digests
        # or promote the record merely to keep this unit-test fixture green.
        expected_stale = []
        rid = self.decision["requirement_id"]
        for relative, digest in self.decision["evidence"]["implementation_files"].items():
            path = ROOT / relative
            if not path.is_file():
                expected_stale.append(f"{rid}: bound file {relative} missing")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                expected_stale.append(
                    f"{rid}: bound file {relative} changed since review — re-review required")
        self.assertCountEqual(stale, expected_stale)
        states = ar.classify_decisions([self.decision], problems, stale)
        self.assertEqual(states[rid], "stale" if expected_stale else "current")

    def _problems(self, d):
        return ar.validate_decisions([d], self.packets, self.reports)[0]

    def test_baseline_decision_valid(self):
        self.assertEqual(self._problems(copy.deepcopy(self.decision)), [])

    def test_f004_missing_unknown_invalid_and_duplicate_criteria_rejected(self):
        d = copy.deepcopy(self.decision)
        rid = d["requirement_id"]
        missing_key = next(iter(d["criteria_evaluation"]))
        del d["criteria_evaluation"][missing_key]
        self.assertTrue(any("missing evaluations" in p for p in self._problems(d)))

        d = copy.deepcopy(self.decision)
        d["criteria_evaluation"]["INF-032-UNKNOWN-AC99"] = {"verdict": "pass", "basis": "invented"}
        self.assertTrue(any("unknown criteria evaluations" in p for p in self._problems(d)))

        d = copy.deepcopy(self.decision)
        key = next(iter(d["criteria_evaluation"]))
        d["criteria_evaluation"][key] = {"verdict": "probably", "basis": ""}
        probs = self._problems(d)
        self.assertTrue(any("invalid verdict" in p for p in probs))
        self.assertTrue(any("missing evaluation basis" in p for p in probs))

        d = copy.deepcopy(self.decision)
        ce = ar.DuplicateTrackingDict(d["criteria_evaluation"])
        ce.duplicates = [key]
        d["criteria_evaluation"] = ce
        self.assertTrue(any("duplicate criteria evaluations" in p for p in self._problems(d)))

    def test_f004_acceptance_requires_all_pass_and_resolved_conditions(self):
        d = copy.deepcopy(self.decision)
        key = next(iter(d["criteria_evaluation"]))
        d["criteria_evaluation"][key] = {"verdict": "fail", "basis": "failed"}
        self.assertTrue(any("non-passing" in p for p in self._problems(d)))
        d = copy.deepcopy(self.decision)
        d["outstanding_conditions"] = ["pending owner sign-off"]
        self.assertTrue(any("outstanding conditions" in p for p in self._problems(d)))

    def test_f005_mandatory_immutable_bindings(self):
        # Missing commit
        d = copy.deepcopy(self.decision)
        del d["evidence"]["commit"]
        self.assertTrue(any("implementation commit" in p for p in self._problems(d)))
        # Missing report digest
        d = copy.deepcopy(self.decision)
        del d["evidence"]["clean_runner_report_sha256"]
        self.assertTrue(any("clean_runner_report_sha256" in p for p in self._problems(d)))
        # Missing test run identity
        d = copy.deepcopy(self.decision)
        del d["evidence"]["test_run_id"]
        self.assertTrue(any("test_run_id" in p for p in self._problems(d)))
        # Missing criteria digest
        d = copy.deepcopy(self.decision)
        del d["evidence"]["criteria_binding"]["criteria_digest"]
        self.assertTrue(any("criteria_digest" in p for p in self._problems(d)))
        # Bad commit format
        d = copy.deepcopy(self.decision)
        d["evidence"]["commit"] = "not-a-commit"
        self.assertTrue(any("implementation commit" in p for p in self._problems(d)))
        # Commit inconsistent with bound report
        d = copy.deepcopy(self.decision)
        d["evidence"]["commit"] = "f" * 64
        self.assertTrue(any("differs from bound report commit" in p for p in self._problems(d)))
        # Run identity inconsistent with bound report
        d = copy.deepcopy(self.decision)
        d["evidence"]["test_run_id"] = 1
        self.assertTrue(any("test_run_id differs" in p for p in self._problems(d)))
        # Missing implementation_files
        d = copy.deepcopy(self.decision)
        del d["evidence"]["implementation_files"]
        self.assertTrue(any("implementation_files" in p for p in self._problems(d)))

    def test_f005_implementation_binding_must_relate_and_match(self):
        d = copy.deepcopy(self.decision)
        d["evidence"]["implementation_files"] = {"README.md": hashlib.sha256((ROOT / "README.md").read_bytes()).hexdigest()}
        self.assertTrue(any("do not relate" in p for p in self._problems(d)))
        d = copy.deepcopy(self.decision)
        key = next(iter(d["evidence"]["implementation_files"]))
        d["evidence"]["implementation_files"][key] = "0" * 64
        _, stale = ar.validate_decisions([d], self.packets, self.reports)
        self.assertTrue(any("changed since review" in s for s in stale))

    def test_f006_stale_excluded_from_active_acceptance_totals(self):
        stale_list = ["INF-032: bound file harness/observability.py changed since review — re-review required"]
        states = ar.classify_decisions([self.decision], [], stale_list)
        self.assertEqual(states["INF-032"], "stale")
        reg = ar.build_register([self.decision], self.packets, [r for r in self.reports.values()],
                                states, [], stale_list)
        s = reg["summary"]
        self.assertEqual(s["accepted"], 0)
        self.assertEqual(s["active_accepted"], 0)
        self.assertEqual(s["stale_decisions"], 1)
        self.assertEqual(s["historical_accepted_decisions"], 1)
        self.assertEqual(reg["decisions"][0]["state"], "stale")
        self.assertFalse(reg["decisions"][0]["active"])

    def test_f006_superseded_and_returned_preserved_but_not_active_accepted(self):
        d = copy.deepcopy(self.decision)
        d["superseded"] = True
        states = ar.classify_decisions([d], [], [])
        self.assertEqual(states["INF-032"], "superseded")
        reg = ar.build_register([d], self.packets, [r for r in self.reports.values()], states, [], [])
        self.assertEqual(reg["summary"]["accepted"], 0)
        self.assertEqual(reg["summary"]["superseded_decisions"], 1)
        self.assertEqual(reg["summary"]["historical_accepted_decisions"], 1)

    def test_f007_check_mode_is_read_only(self):
        before = {}
        for p in sorted(VER.rglob("*")):
            if p.is_file():
                before[str(p.relative_to(ROOT))] = (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
        rc = ar.main(["--check"])
        self.assertEqual(rc, 0)
        after = {}
        for p in sorted(VER.rglob("*")):
            if p.is_file():
                after[str(p.relative_to(ROOT))] = (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(before, after, "--check must not create, rewrite or repair artifacts")

    def test_duplicate_json_keys_are_recorded_not_silently_merged(self):
        text = '{"criteria_evaluation": {"A": {"verdict": "pass"}, "A": {"verdict": "fail"}}}'
        obj = json.loads(text, object_pairs_hook=ar._tracking_pairs)
        self.assertEqual(obj["criteria_evaluation"].duplicates, ["A"])
        self.assertEqual(obj["criteria_evaluation"]["A"]["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
