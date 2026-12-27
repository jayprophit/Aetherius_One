"""Stage 68: fresh clean-runner decision binding, DNS rebinding guard, research handoff."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import http_pagination as hp


class BindingFreshnessTests(unittest.TestCase):
    def test_all_accepted_decisions_bind_latest_fresh_clean_runner_report(self):
        report_path = ROOT / "programme/verification/ACCEPTANCE_CHECKS_52029397537.json"
        self.assertTrue(report_path.is_file())
        report = json.loads(report_path.read_text())
        self.assertEqual(report["commit"], "0fe9c0912c88a3ed5b337dcdf68937a554fa5c6af67b5702dca9a91ff7f0f87f")
        self.assertEqual(report["summary"]["distinct_tests_failed"], 0)
        self.assertEqual(report["summary"]["requirements_automated_checks_failed"], 0)
        rep_ids = {r["requirement_id"] for r in report["requirements"]}
        import hashlib
        sha = hashlib.sha256(report_path.read_bytes()).hexdigest()
        decisions = [json.loads(p.read_text()) for p in sorted((ROOT / "programme/verification/decisions").glob("*.json"))]
        accepted = [d for d in decisions if d.get("decision") in ("accepted", "accepted_with_conditions")]
        self.assertGreaterEqual(len(accepted), 25)
        for d in accepted:
            rid = d["requirement_id"]
            self.assertIn(rid, rep_ids)
            ev = d["evidence"]
            self.assertEqual(ev["clean_runner_report"], "programme/verification/ACCEPTANCE_CHECKS_52029397537.json", rid)
            self.assertEqual(ev["clean_runner_report_sha256"], sha, rid)
            self.assertEqual(ev["test_run_id"], 52029397537, rid)
            self.assertEqual(ev["commit"], report["commit"], rid)
            self.assertTrue(ev["implementation_files"], rid)
            self.assertTrue(ev["criteria_binding"]["criteria_digest"].startswith("sha256:"), rid)


class DnsRebindingTests(unittest.TestCase):
    def test_dns_answer_change_from_public_to_private_is_refused(self):
        answers = iter([["93.184.216.34"], ["127.0.0.1"]])
        resolver = lambda host, port: next(answers)
        ok = hp.validate_url("https://example.test/page", resolver=resolver)
        self.assertEqual(ok, "https://example.test/page")
        with self.assertRaises(hp.PaginationError):
            hp.validate_url("https://example.test/page", resolver=resolver)
        # Re-resolution on another hop/call with a private answer is refused.
        answers2 = iter([["93.184.216.34"], ["10.0.0.8"]])
        r2 = lambda host, port: next(answers2)
        self.assertEqual(hp.validate_url("https://example.test/a", resolver=r2), "https://example.test/a")
        with self.assertRaises(hp.PaginationError):
            hp.resolve_public_addresses("https://example.test/b", resolver=r2)
        # A loopback-only answer is refused immediately.
        with self.assertRaises(hp.PaginationError):
            hp.validate_url("http://example.test/", resolver=lambda h, p: ["::1"])


class ResearchHandoffTests(unittest.TestCase):
    def test_supplementary_handoff_registered_without_original_attachment_claim(self):
        d = json.loads((ROOT / "registry/MYCO_AND_COMPETITOR_CAPABILITY_INTEGRATION.json").read_text())
        self.assertIn("supplementary_handoff", d)
        h = d["supplementary_handoff"]
        self.assertIn("WhatsApp", h["communication_channels"])
        self.assertIn("Salesforce Agentforce", h["competitor_references"])
        self.assertIn("CRM", h["ergynth_business_engine_scope"])
        self.assertIn("Google", h["connector_research_categories"]["email_calendar"])
        self.assertIn("original attachment still not ingested", d["provenance"]["supplementary_handoff"])


if __name__ == "__main__":
    unittest.main()
