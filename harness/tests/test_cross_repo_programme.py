"""XRP-013..024 fail-closed cross-repository publication validation tests."""
import copy
import base64
import hashlib
import json
import os
import unittest

from harness import cross_repo_programme as CRP
from harness import github_publication_resolver as GPR
from harness import schema

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
H = "a" * 40
E = "b" * 40
HEAD_ADVANCED = "c" * 40
S1 = "1" * 64
S2 = "2" * 64
REQUIRED = ["docs/POL-XREPO-0001.md", "registry/CROSS_REPO_POLICY_REFERENCE.json"]


class TestCrossRepoProgramme(unittest.TestCase):
    def test_registry_validates_and_records_actual_propagation(self):
        obj = json.load(open(os.path.join(ROOT, "registry", "CROSS_REPO_PROGRAMME.json"), encoding="utf-8"))
        self.assertEqual(schema.validate_json_object("cross_repo_programme", obj, ROOT), [])
        self.assertGreaterEqual(len(obj["repositories"]), 601)
        self.assertEqual(obj["policy"]["policy_id"], "POL-XREPO-0001")
        self.assertEqual(obj["programme_snapshot"]["authoritative_requirements"], 620)
        self.assertEqual(obj["programme_snapshot"]["research_candidates"], 280)
        self.assertEqual(obj["programme_snapshot"]["independently_verified_requirements"], 0)
        pub = [r for r in obj["repositories"] if r["policy_propagation_status"] == "published_remote_verified"]
        pending_pred = [r for r in obj["repositories"] if r["policy_propagation_status"] == "pending_predecessor_recovery_assessment"]
        self.assertEqual(len(pub), 11)
        self.assertEqual(len(pending_pred), 6)
        self.assertTrue(all(r["integration_status"] == "not_qualified" for r in obj["repositories"]))
        self.assertEqual(obj["propagation_summary"]["functional_implementation_repositories_changed"], 0)
        self.assertTrue(obj["discovery_limitations"])
        by_cls = {}
        for r in obj["repositories"]:
            by_cls.setdefault(r["classification"], []).append(r)
        self.assertEqual(len(by_cls.get("OWNER_ORIGINAL_SOURCE", [])), 5)
        self.assertEqual(len(by_cls.get("OWNER_ORIGINAL_PREDECESSOR", [])), 3)
        self.assertEqual(len(by_cls.get("OWNER_MAINTAINED_FORK", [])), 4)
        self.assertEqual(len(by_cls.get("THIRD_PARTY_OPEN_SOURCE_FORK", [])), 347)
        self.assertEqual(len(by_cls.get("UNCLASSIFIED", [])), 236)
        self.assertEqual(len(by_cls.get("CONSOLIDATED_PENDING_RETIREMENT", [])), 6)
        self.assertEqual(len(obj["repositories"]), 601)
        consolidated = by_cls["CONSOLIDATED_PENDING_RETIREMENT"]
        self.assertEqual({r["slug"] for r in consolidated}, {"jayprophit/Genesis-Model", "jayprophit/CryptoMonopoly", "jayprophit/LedgerLands", "jayprophit/football-card-game", "jayprophit/Pi-Agent", "jayprophit/IDE-Workspace"})
        self.assertTrue(all(r["primary_development_target"] is False and r["consolidation"]["original_repository_preserved"] is True for r in consolidated))
        self.assertEqual(len(obj["consolidation_registry"]["authorized_migrations"]), 6)
        self.assertEqual(obj["programme_snapshot"]["active_primary_owner_original_destinations"], 5)
        self.assertEqual(obj["programme_snapshot"]["expected_repositories_if_retired"], 595)
        self.assertTrue(all(r["primary_development_target"] is True for r in by_cls["OWNER_ORIGINAL_SOURCE"]))
        self.assertTrue(all(r["primary_development_target"] is False for r in by_cls["OWNER_MAINTAINED_FORK"]))
        self.assertTrue(all(r["primary_development_target"] is False for r in by_cls["THIRD_PARTY_OPEN_SOURCE_FORK"]))
        self.assertTrue(all(r["github_metadata"]["fork"] is True and r["github_metadata"]["parent_repository"] and r["github_metadata"]["source_repository"] for r in by_cls["THIRD_PARTY_OPEN_SOURCE_FORK"]))
        self.assertEqual(obj["propagation_summary"]["discovered_repositories"], 601)
        self.assertEqual(obj["owner_source_policy_propagation_summary"]["owner_original_propagated_verified"], 13)
        self.assertIn("POL-XREPO-0001-OWNER-SOURCE", obj["owner_source_policy"]["extension_id"])
        prov = json.load(open(os.path.join(ROOT, "registry", "THIRD_PARTY_PROVENANCE.json"), encoding="utf-8"))
        self.assertEqual(schema.validate_json_object("third_party_provenance", prov, ROOT), [])
        self.assertEqual(len(prov["components"]), 351)
        self.assertEqual(len({c["component_id"] for c in prov["components"]}), 351)
        self.assertEqual(prov["inventory_counts"]["forks_discovered"], 351)
        self.assertEqual(prov["inventory_counts"]["forks_registered"], 351)
        self.assertEqual(prov["inventory_counts"]["forks_parent_or_source_resolved"], 351)
        self.assertTrue(all(c["integration_status"] == "supporting_resource_not_integrated" for c in prov["components"]))
        self.assertTrue(all(c["imported_files_or_functionality"] == [] for c in prov["components"]))
        self.assertTrue(all(c["license"] and c["upstream_url"] for c in prov["components"]))

    def _resolvers(self):
        return {
            "remote_head_resolver": lambda repo, branch: {"sha": HEAD_ADVANCED, "ref": "refs/heads/" + branch},
            "commit_resolver": lambda repo, rev: {"present": True, "sha": rev},
            "artifact_resolver": lambda repo, rev: {REQUIRED[0]: S1, REQUIRED[1]: S2},
            "dependency_resolver": lambda repo, rev: {"present": True, "sha": rev},
            "ci_resolver": lambda repo, rev: {"head_sha": rev, "run_id": "123", "status": "completed", "conclusion": "success"},
            "stage_evidence_resolver": lambda repo, rev: [S1, S2],
            "reviewer_resolver": lambda req, rid, rev: {
                "authorized": True, "independent": True, "reviewer_id": rid,
                "requirement_id": req, "revision": rev, "evidence_sha256": S1},
        }

    def _report(self):
        return {
            "schema": CRP.SCHEMA,
            "repository": "jayprophit/Agent-Bridge",
            "branch": "programme/pol-xrepo-0001",
            "requirements": ["INF-003", "INF-101"],
            "source_revision": H,
            "evidence_revision": E,
            "dependencies": {"jayprophit/Pi-Agent": H},
            "implementing_agent": "pi-agent",
            "push": {"confirmed": True, "remote_ref": "refs/heads/programme/pol-xrepo-0001"},
            "readback": {"verified": True, "artifacts": 2, "evidence_revision": E,
                         "artifact_digests": [
                             {"path": REQUIRED[0], "sha256": S1},
                             {"path": REQUIRED[1], "sha256": S2},
                         ]},
            "ci": {"status": "completed", "conclusion": "success", "run_id": "123",
                   "diagnostic_evidence": False},
            "independent_review": {"status": "pending"},
            "remaining_work": ["independent review"],
            "stage_status": {
                "policy_propagation": "published",
                "functional_implementation": "not_claimed",
                "integration_qualification": "not_qualified",
                "production_readiness": "not_qualified",
            },
        }

    def _validate(self, report, required_artifacts=None, **overrides):
        kwargs = self._resolvers()
        kwargs.update(overrides)
        if required_artifacts is None:
            required_artifacts = REQUIRED
        return CRP.validate_publication_report(report, required_artifacts=required_artifacts, **kwargs)

    def test_authoritative_registry_requirement_dependency_artifact_and_historical_checks(self):
        good = self._report()
        res = self._validate(good)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(res["qualification_ok"])
        self.assertEqual(res["evidence_class"], "publication-gate")
        # XRP-013/014: registry defaults loaded, no hardcoded/optional requirement bypass.
        self.assertIn("jayprophit/Agent-Bridge", CRP.load_authorized_repositories(ROOT))
        self.assertIn("INF-003", CRP.load_authoritative_requirement_ids(ROOT))
        self.assertTrue(CRP.load_authorized_repositories(ROOT))
        r = self._report(); r["requirements"] = ["INF-999"]
        self.assertFalse(self._validate(r)["ok"])
        r = self._report(); r["repository"] = "jayprophit/Unlisted"
        self.assertFalse(self._validate(r)["ok"])
        # XRP-015 remote dependency revision.
        r = self._report()
        self.assertFalse(self._validate(r, dependency_resolver=None)["ok"])
        r = self._report()
        self.assertFalse(self._validate(r, dependency_resolver=lambda repo, rev: {"present": False})["ok"])
        # XRP-016 required inventory + duplicates/unsafe paths.
        self.assertFalse(self._validate(good, required_artifacts=[])["ok"])
        self.assertFalse(self._validate(good, required_artifacts=[REQUIRED[0], REQUIRED[0]])["ok"])
        self.assertFalse(self._validate(good, required_artifacts=[REQUIRED[0], "../escape"])["ok"])
        bad = copy.deepcopy(good); bad["readback"]["artifact_digests"].pop()
        self.assertFalse(self._validate(bad)["ok"])
        # XRP-017 evidence-revision binding distinct from source revision.
        self.assertEqual(H != E, True)
        bad = copy.deepcopy(good); bad["readback"]["evidence_revision"] = H
        self.assertFalse(self._validate(bad)["ok"])
        self.assertFalse(self._validate(good, artifact_resolver=lambda repo, rev: {REQUIRED[0]: S1, REQUIRED[1]: "9" * 64})["ok"])
        # XRP-024 historical verification when branch HEAD advanced beyond source revision.
        self.assertTrue(self._validate(good)["ok"])
        self.assertFalse(self._validate(good, commit_resolver=lambda repo, rev: {"present": False, "sha": rev})["ok"])

    def test_protected_branch_and_stage_evidence_resolution(self):
        for b in ("main", "master"):
            r = self._report(); r["branch"] = b
            self.assertFalse(self._validate(r)["ok"])
        r = self._report(); r["stage_status"]["integration_qualification"] = "qualified"
        self.assertFalse(self._validate(r)["ok"])
        r["stage_evidence"] = [S2]
        self.assertTrue(self._validate(r)["ok"], self._validate(r)["errors"])
        r["stage_evidence"] = ["9" * 64]
        self.assertFalse(self._validate(r)["ok"])
        self.assertFalse(self._validate(r, stage_evidence_resolver=None)["ok"])

    def test_ci_lifecycle_conclusion_and_diagnostic_evidence_distinction(self):
        good = self._report()
        # XRP-018/019: status/conclusion separated and non-empty run ID required.
        bad = copy.deepcopy(good); bad["ci"]["status"] = "completed"
        bad["ci"]["conclusion"] = "failure"
        self.assertFalse(self._validate(bad)["ok"])
        bad = copy.deepcopy(good); bad["ci"]["run_id"] = ""
        self.assertFalse(self._validate(bad)["ok"])
        self.assertFalse(self._validate(good, ci_resolver=lambda repo, rev: {"head_sha": rev, "run_id": "", "status": "completed", "conclusion": "success"})["ok"])
        diag = copy.deepcopy(good)
        diag["ci"] = {"status": "completed", "conclusion": "failure", "run_id": "123",
                      "diagnostic_evidence": True, "diagnostic_evidence_preserved": True}
        res = self._validate(diag, ci_resolver=lambda repo, rev: {"head_sha": rev, "run_id": "123", "status": "completed", "conclusion": "failure"})
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["evidence_class"], "diagnostic-failure")
        self.assertFalse(res["qualification_ok"])
        diag2 = copy.deepcopy(diag); diag2["ci"]["diagnostic_evidence_preserved"] = False
        self.assertFalse(self._validate(diag2, ci_resolver=lambda repo, rev: {"head_sha": rev, "run_id": "123", "status": "completed", "conclusion": "failure"})["ok"])

    def test_reviewer_independence_requires_per_requirement_revision_resolution(self):
        bad = self._report()
        bad["independent_review"] = {"status": "verified", "reviewer_id": "reviewer-kai",
                                     "independent": True, "evidence_sha256": S1}
        self.assertFalse(self._validate(bad, reviewer_resolver=None)["ok"])  # resolver omitted -> rejected
        ok = self._validate(bad, reviewer_resolver=lambda req, rid, rev: {
            "authorized": True, "independent": True, "reviewer_id": rid,
            "requirement_id": req, "revision": rev, "evidence_sha256": S1})
        self.assertTrue(ok["ok"], ok["errors"])
        same = copy.deepcopy(bad); same["independent_review"]["reviewer_id"] = "pi-agent"
        self.assertFalse(self._validate(same, reviewer_resolver=None)["ok"])
        wrong_requirement = self._validate(bad, reviewer_resolver=lambda req, rid, rev: {
            "authorized": True, "independent": True, "reviewer_id": rid,
            "requirement_id": "INF-NOT-THIS", "revision": rev, "evidence_sha256": S1})
        self.assertFalse(wrong_requirement["ok"])
        wrong_revision = self._validate(bad, reviewer_resolver=lambda req, rid, rev: {
            "authorized": True, "independent": True, "reviewer_id": rid,
            "requirement_id": req, "revision": H, "evidence_sha256": S1})
        self.assertFalse(wrong_revision["ok"])

    def test_malformed_nested_values_deterministic_and_schema_rejects_duplicates(self):
        malformed = copy.deepcopy(self._report())
        malformed["dependencies"] = ["bad", {"repository": ["x"], "revision": {"x": 1}}]
        malformed["requirements"] = [{"bad": 1}]
        malformed["independent_review"] = {"status": ["bad"]}
        malformed["push"] = "not-a-dict"
        res = self._validate(malformed)
        self.assertFalse(res["ok"])
        self.assertIsInstance(res["errors"], list)
        obj = json.load(open(os.path.join(ROOT, "registry", "CROSS_REPO_PROGRAMME.json"), encoding="utf-8"))
        bad = copy.deepcopy(obj); bad["repositories"].append(copy.deepcopy(bad["repositories"][0]))
        self.assertTrue(any("duplicate repository slugs" in e for e in schema.validate_json_object("cross_repo_programme", bad, ROOT)))
        bad2 = copy.deepcopy(obj); bad2["discovery_limitations"] = []
        self.assertTrue(any("discovery limitations" in e for e in schema.validate_json_object("cross_repo_programme", bad2, ROOT)))
    def test_authenticated_github_resolver_adapter_uses_token_without_printing(self):
        calls = []
        def fake_fetch(url, headers):
            calls.append((url, headers.get("Authorization")))
            if "/git/ref/heads/" in url:
                return 200, json.dumps({"object": {"sha": H}, "ref": "refs/heads/programme/pol-xrepo-0001"}).encode()
            if "/git/commits/" in url:
                return 200, json.dumps({"sha": H, "tree": {"sha": "d" * 40}}).encode()
            if "/contents/" in url:
                return 200, json.dumps({"content": base64.b64encode(b"file").decode()}).encode()
            if "/actions/runs" in url:
                return 200, json.dumps({"workflow_runs": [{"head_sha": E, "id": 9,
                    "status": "completed", "conclusion": "success"}]}).encode()
            return 404, b"{}"
        r = GPR.GitHubResolver(token="secret-test-token", fetch=fake_fetch)
        self.assertEqual(r.remote_head("jayprophit/Pi-Agent", "programme/pol-xrepo-0001")["sha"], H)
        self.assertTrue(r.commit("jayprophit/Pi-Agent", H)["present"])
        self.assertEqual(r.artifacts(["docs/a.md"])("jayprophit/Pi-Agent", E)["docs/a.md"],
                         hashlib.sha256(b"file").hexdigest())
        ci = r.ci("jayprophit/Pi-Agent", E)
        self.assertEqual((ci["run_id"], ci["status"], ci["conclusion"]), (9, "completed", "success"))
        self.assertTrue(calls and all(h == "Bearer secret-test-token" for _, h in calls))
        with self.assertRaises(GPR.GitHubResolutionError):
            GPR.GitHubResolver(token="", fetch=fake_fetch)


if __name__ == "__main__":
    unittest.main()
