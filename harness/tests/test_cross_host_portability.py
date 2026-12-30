"""Local negative controls for the hosted fixture transfer protocol.

These tests do not assert a separate host. A real Windows consumer is
qualified only by the dedicated hosted workflow artifact.
"""
import json
from pathlib import Path
import platform
import tempfile
import unittest

from harness.local_json_state import canonical
from tools.qualify_cross_host_portability import produce, consume, sha


@unittest.skipUnless(platform.system() == "Linux", "Linux producer fixture")
class CrossHostPortabilityProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.transfer = Path(self.tmp.name).resolve() / "transfer"
        self.workflow = {"commit": "a"*64, "archive_sha256": "b"*64,
                         "run_id": "123", "run_attempt": "1"}
        self.prior = produce(self.transfer, self.workflow)

    def test_local_fixture_protocol_rehearsal_is_not_cross_host_claim(self):
        report = consume(self.transfer, self.prior, self.workflow, same_host_rehearsal=True)
        self.assertEqual(report["qualification_scope"], "same-host-linux-rehearsal")
        self.assertEqual(report["producer_platform"], "Linux")
        self.assertEqual(report["consumer_platform"], "Linux")
        self.assertFalse(report["independent_acceptance"])
        self.assertTrue(all(report["checks"].values()))
        self.assertTrue(report["checks"]["selective_export"])
        self.assertEqual(report["archive_member_count"], 3)
        self.assertEqual(len(report["checks"]), 10)
        self.assertEqual(report["report_digest"], sha(canonical({
            k: v for k, v in report.items() if k != "report_digest"})))

    def test_manifest_rehash_cannot_match_prior_job_output(self):
        path = self.transfer / "manifest.json"
        m = json.loads(path.read_bytes())
        m["output_digest"] = "sha256:" + "0"*64
        path.write_bytes(canonical(m))
        with self.assertRaisesRegex(ValueError, "manifest receipt mismatch"):
            consume(self.transfer, self.prior, self.workflow, same_host_rehearsal=True)

    def test_workflow_identity_and_wrong_platform_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "manifest identity differs"):
            consume(self.transfer, self.prior, {**self.workflow, "run_attempt": "2"}, same_host_rehearsal=True)
        with self.assertRaisesRegex(ValueError, "unexpected consumer platform"):
            consume(self.transfer, self.prior, self.workflow)

    def test_altered_archive_rejected_before_import(self):
        path = self.transfer / "fixture.a1bk"
        path.write_bytes(path.read_bytes() + b"altered")
        with self.assertRaisesRegex(ValueError, "archive receipt mismatch"):
            consume(self.transfer, self.prior, self.workflow, same_host_rehearsal=True)
