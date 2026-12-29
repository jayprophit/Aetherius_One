"""Test evidence integrity cannot be inferred from aggregate pass counters."""
import copy
import unittest
from harness import test_evidence as collector
from harness import test_evidence_validate as reader
from harness.tests.test_evidence_validator_regression import make, ROW


class EvidenceRecordIntegrity(unittest.TestCase):
    def assert_rejected_both(self, doc):
        self.assertTrue(collector.validate(doc, True))
        self.assertFalse(reader.validate_doc(doc)["acceptance_eligible"])

    def test_failure_event_cannot_hide_in_pass_row(self):
        doc = make()
        doc["tests"][0]["events"] = ["failure"]
        self.assert_rejected_both(doc)

    def test_subtest_failure_cannot_hide_in_pass_row(self):
        doc = make()
        doc["tests"][0]["subtests"] = [{"subtest": "case", "outcome": "failure"}]
        self.assert_rejected_both(doc)

    def test_incomplete_or_invalid_rows_refused(self):
        for field in ("started", "completed"):
            doc = make()
            doc["tests"][0][field] = False
            self.assert_rejected_both(doc)
        for field in ("events", "subtests"):
            doc = make()
            doc["tests"][0][field] = "not a list"
            self.assert_rejected_both(doc)

    def test_aggregate_summary_must_reconstruct_from_rows(self):
        doc = make([dict(ROW, outcome="failure")])
        doc["summary"]["counts"] = {"pass": 1}
        self.assert_rejected_both(doc)

    def test_duplicate_row_id_cannot_disguise_missing_identity(self):
        doc = make([copy.deepcopy(ROW), copy.deepcopy(ROW)])
        self.assert_rejected_both(doc)

    def test_success_cannot_override_higher_severity_event(self):
        test = unittest.FunctionTestCase(lambda: None)
        c = collector.Collector()
        c.startTest(test)
        try:
            raise AssertionError("failure")
        except AssertionError:
            import sys
            c.addFailure(test, sys.exc_info())
        c.addSuccess(test)
        c.stopTest(test)
        self.assertEqual(c.rows[test.id()]["outcome"], "failure")

    def test_normal_pass_remains_valid(self):
        doc = make()
        self.assertEqual(collector.validate(doc, True), [])
        self.assertTrue(reader.validate_doc(doc)["acceptance_eligible"])
