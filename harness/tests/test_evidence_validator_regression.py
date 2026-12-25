import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import test_evidence_validate as tev

ROW = {"id": "m.T.test_a", "outcome": "pass", "started": True, "completed": True,
       "warnings": 0, "subtests": [], "events": [], "detail": "", "duration_s": 0.0}


def make(rows=None, native=True):
    rows = copy.deepcopy([ROW] if rows is None else rows)
    counts = {}
    for r in rows:
        o = r.get("outcome")
        if isinstance(o, str):
            counts[o] = counts.get(o, 0) + 1
    n = len(rows)
    return {"schema": "engineering/test-evidence/v3.1",
            "revision": {"implementation": "a" * 40, "tree_before": [], "tree_after": [],
                         "same_revision": True, "tree_unchanged": True},
            "discovery": {"discovered": n, "counted": n, "duplicate_ids": [], "loader_errors": [], "unexecuted": []},
            "validation": {"native_was_successful": native, "errors": []},
            "summary": {"rows": n, "tests_run": n, "counts": counts, "unraisable": []},
            "tests": rows}


class TestEvidenceValidatorRegression(unittest.TestCase):
    def acc(self, doc):
        return tev.validate_doc(doc)

    def test_valid_document_is_accepted(self):
        v = self.acc(make())
        self.assertTrue(v["acceptance_eligible"], v["errors"])

    def test_correct_failed_execution_is_diagnostic_but_not_accepted(self):
        row = dict(ROW, outcome="failure")
        doc = make([row], native=False)
        v = self.acc(doc)
        self.assertTrue(v["diagnostic_evidence_valid"], v["errors"])
        self.assertFalse(v["acceptance_eligible"])
        self.assertFalse(v["native_success"])

    def test_empty_execution_rejected(self):
        doc = make([])
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_missing_identity_rejected(self):
        row = dict(ROW, id="")
        self.assertFalse(self.acc(make([row]))["integrity_valid"])

    def test_duplicate_identity_rejected(self):
        doc = make([dict(ROW), dict(ROW)])
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_string_boolean_rejected(self):
        doc = make()
        doc["validation"]["native_was_successful"] = "false"
        v = self.acc(doc)
        self.assertFalse(v["provenance_valid"])
        self.assertFalse(v["acceptance_eligible"])

    def test_float_counter_rejected(self):
        doc = make()
        doc["summary"]["tests_run"] = 1.0
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_discovery_count_mismatch_rejected(self):
        doc = make()
        doc["discovery"]["counted"] = 2
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_summary_rows_mismatch_rejected(self):
        doc = make()
        doc["summary"]["rows"] = 5
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_malformed_outcome_type_rejected_without_exception(self):
        doc = make()
        doc["tests"][0]["outcome"] = ["pass"]
        v = self.acc(doc)
        self.assertFalse(v["integrity_valid"])
        self.assertFalse(v["acceptance_eligible"])
        self.assertTrue(any("unknown outcome" in e for e in v["errors"]), v["errors"])

    def test_missing_provenance_fields_rejected(self):
        for field in ("implementation", "tree_before", "tree_after", "same_revision"):
            doc = make()
            del doc["revision"][field]
            v = self.acc(doc)
            self.assertFalse(v["provenance_valid"], field)
            self.assertFalse(v["acceptance_eligible"], field)

    def test_non_integer_count_values_rejected(self):
        for bad in (True, 1.0):
            doc = make()
            doc["summary"]["counts"] = {"pass": bad}
            self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_missing_summary_rows_rejected(self):
        doc = make()
        del doc["summary"]["rows"]
        v = self.acc(doc)
        self.assertFalse(v["integrity_valid"])

    def test_collector_acceptance_flags_reconciled(self):
        doc = make()
        doc["validation"]["acceptance_eligible"] = False
        v = self.acc(doc)
        self.assertFalse(v["provenance_valid"])

    def test_malformed_unexecuted_rejected_without_exception(self):
        doc = make()
        doc["discovery"]["unexecuted"] = 3
        self.assertFalse(self.acc(doc)["integrity_valid"])

    def test_collector_rejection_reconciled(self):
        doc = make()
        doc["validation"]["errors"] = ["something"]
        self.assertFalse(self.acc(doc)["provenance_valid"])

    def test_dirty_tree_rejected(self):
        doc = make()
        doc["revision"]["tree_before"] = [" M x.py"]
        self.assertFalse(self.acc(doc)["provenance_valid"])

    def test_unknown_and_missing_schema_rejected(self):
        doc = make()
        doc["schema"] = "engineering/test-evidence/v9"
        self.assertFalse(self.acc(doc)["acceptance_eligible"])
        doc2 = make()
        del doc2["schema"]
        self.assertFalse(self.acc(doc2)["acceptance_eligible"])

    def test_no_input_cli_returns_two(self):
        self.assertEqual(tev.main([]), 2)

    def test_malformed_json_file_handled(self):
        td = tempfile.TemporaryDirectory(prefix="val-")
        self.addCleanup(td.cleanup)
        p = os.path.join(td.name, "bad.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("not json")
        self.assertEqual(tev.main([p]), 1)


if __name__ == "__main__":
    unittest.main()
