import copy, hashlib, json, os, tempfile, unittest
from harness.programme_completion import canonical_ids, evaluate_programme_completion

REV = "a" * 40

class TestProgrammeCompletionGate(unittest.TestCase):
    def _fixture(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        root = td.name; repo = os.path.join(root, "repo"); st = os.path.join(root, "state")
        os.makedirs(os.path.join(repo, "registry")); os.makedirs(os.path.join(st, "state")); os.makedirs(os.path.join(st, "evidence"))
        ids = ["INF-%03d" % i for i in range(1, 621)]
        open(os.path.join(repo, "registry", "INFRASTRUCTURE.yaml"), "w").write(
            "requirements:\n" + "".join("  - id: %s\n    name: r\n    status: proposed\n" % r for r in ids))
        open(os.path.join(repo, "impl.py"), "w").write("def impl(): return 1\n")
        open(os.path.join(repo, "test_impl.py"), "w").write("def test_ok():\n    pass\n")
        rows = [{"requirement_id": rid, "implementation_evidence": ["impl.py:impl"],
                 "test_evidence": [{"path": "test_impl.py", "test": "test_ok"}]} for rid in ids]
        json.dump({"requirements": rows}, open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        json.dump({"reviewer-independent": True}, open(os.path.join(st, "trusted_reviewers.json"), "w"))
        recs = {}
        for rid in ids:
            ev = {"requirement_id": rid, "decision": "ACCEPT", "reviewer": "reviewer-independent",
                  "implementation_revision": REV, "independent": True}
            raw = json.dumps(ev, sort_keys=True).encode(); rel = "evidence/%s.json" % rid
            with open(os.path.join(st, rel), "wb") as _h:
                _h.write(raw)
            digest = "sha256:" + hashlib.sha256(raw).hexdigest()
            recs[rid] = {"status": "COMPLETE", "commit_provenance": REV,
                         "independent_verification": {"accepted": True, "decision": "ACCEPT",
                            "reviewer": "reviewer-independent", "evidence_digest": digest,
                            "evidence_path": rel, "implementation_revision": REV}}
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        return repo, st, ids, rows, recs

    def test_real_repo_truthful_invariants_without_hardcoded_progress(self):
        repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        res = evaluate_programme_completion(repo)
        self.assertFalse(res["ok"]); self.assertEqual(res["registered"], 620)
        rows = json.load(open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json")))["requirements"]
        expected_mapped = sum(1 for r in rows if r.get("implementation_evidence") and
                              all(os.path.isfile(os.path.join(repo, x.split(":", 1)[0])) for x in r["implementation_evidence"]))
        self.assertEqual(res["evidence_mapped"], expected_mapped)
        self.assertEqual(res["independently_completed"], 0)
        self.assertEqual(res["remaining_independent_completions"], 620)

    def test_genuine_synthetic_positive_completion_path(self):
        repo, st, ids, rows, recs = self._fixture()
        res = evaluate_programme_completion(repo, st)
        self.assertTrue(res["ok"], res["reasons"])
        self.assertEqual(res["registered"], 620); self.assertEqual(res["evidence_mapped"], 620)
        self.assertEqual(res["independently_completed"], 620)

    def test_missing_duplicate_and_substituted_ids_rejected(self):
        repo, st, ids, rows, recs = self._fixture()
        rows[0]["requirement_id"] = "INF-999"
        json.dump({"requirements": rows}, open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])
        rows[0]["requirement_id"] = "INF-001"; rows.append(copy.deepcopy(rows[1]))
        json.dump({"requirements": rows}, open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        res = evaluate_programme_completion(repo, st); self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in x for x in res["reasons"]))

    def test_fabricated_reviewer_unrelated_evidence_wrong_digest_rejected(self):
        repo, st, ids, rows, recs = self._fixture()
        recs["INF-001"]["independent_verification"]["reviewer"] = "fabricated"
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])
        repo, st, ids, rows, recs = self._fixture()
        evp = os.path.join(st, "evidence/INF-001.json"); ev = json.load(open(evp)); ev["requirement_id"] = "INF-002"
        raw = json.dumps(ev, sort_keys=True).encode(); open(evp, "wb").write(raw)
        recs["INF-001"]["independent_verification"]["evidence_digest"] = "sha256:" + hashlib.sha256(raw).hexdigest()
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])
        recs["INF-001"]["independent_verification"]["evidence_digest"] = "sha256:" + "0" * 64
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])

    def test_revoked_and_stale_revision_acceptance_rejected(self):
        repo, st, ids, rows, recs = self._fixture()
        json.dump({"revoked": ["INF-001"]}, open(os.path.join(st, "acceptance_revocations.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])
        os.remove(os.path.join(st, "acceptance_revocations.json"))
        recs["INF-001"]["independent_verification"]["implementation_revision"] = "b" * 40
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertFalse(evaluate_programme_completion(repo, st)["ok"])

    def test_matching_review_and_evidence_for_old_revision_do_not_count(self):
        repo, st, ids, rows, recs = self._fixture()
        # The acceptance and its hashed evidence still agree with each other,
        # but implementation provenance has advanced since that review.
        recs["INF-001"]["commit_provenance"] = "b" * 40
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        res = evaluate_programme_completion(repo, st)
        self.assertFalse(res["ok"])
        self.assertEqual(res["independently_completed"], 619)
        recs["INF-001"].pop("commit_provenance")
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertEqual(evaluate_programme_completion(repo, st)["independently_completed"], 619)

    def test_unreadable_or_malformed_revocations_fail_closed(self):
        repo, st, ids, rows, recs = self._fixture()
        path = os.path.join(st, "acceptance_revocations.json")
        for invalid in ("{", '{}', '{"revoked": null}', '{"revoked": [42]}',
                        '{"revoked": ["INF-001"], "revoked": []}'):
            with self.subTest(invalid=invalid):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(invalid)
                res = evaluate_programme_completion(repo, st)
                self.assertFalse(res["ok"])
                self.assertEqual(res["independently_completed"], 0)
                self.assertEqual(res["evidence_mapped"], 620)
                self.assertTrue(any("revocation" in r for r in res["reasons"]))
        os.remove(path)
        os.mkdir(path)  # the authority path exists but cannot be read as JSON
        res = evaluate_programme_completion(repo, st)
        self.assertFalse(res["ok"])
        self.assertEqual(res["independently_completed"], 0)
        self.assertEqual(res["evidence_mapped"], 620)

    def test_revoked_digest_cannot_be_bypassed_by_hex_case(self):
        repo, st, ids, rows, recs = self._fixture()
        iv = recs["INF-001"]["independent_verification"]
        digest = iv["evidence_digest"]
        iv["evidence_digest"] = "sha256:" + digest.split(":", 1)[1].upper()
        json.dump({"requirements": recs}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        self.assertTrue(evaluate_programme_completion(repo, st)["ok"])
        json.dump({"revoked": [digest]}, open(os.path.join(st, "acceptance_revocations.json"), "w"))
        res = evaluate_programme_completion(repo, st)
        self.assertFalse(res["ok"])
        self.assertEqual(res["independently_completed"], 619)

    def test_unmapped_requirement_cannot_count_as_independently_completed(self):
        repo, st, ids, rows, recs = self._fixture()
        rows[0]["implementation_evidence"] = []
        json.dump({"requirements": rows}, open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        res = evaluate_programme_completion(repo, st)
        self.assertFalse(res["ok"])
        self.assertEqual(res["evidence_mapped"], 619)
        self.assertEqual(res["independently_completed"], 619)

    def test_nonexistent_implementation_and_test_declarations_do_not_count(self):
        repo, st, ids, rows, recs = self._fixture()
        rows[0]["implementation_evidence"] = ["impl.py:nonexistent"]
        rows[1]["test_evidence"][0]["test"] = "WrongClass.test_ok"
        json.dump({"requirements": rows}, open(os.path.join(repo, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        res = evaluate_programme_completion(repo, st)
        self.assertFalse(res["ok"])
        self.assertEqual(res["evidence_mapped"], 618)
        self.assertEqual(res["independently_completed"], 618)

    def test_caller_cannot_override_trusted_authority_or_boolean(self):
        repo, st, ids, rows, recs = self._fixture()
        json.dump({"requirements": {}}, open(os.path.join(st, "state", "requirements_programme.json"), "w"))
        res = evaluate_programme_completion(repo, st, trusted_test_reviewers={"reviewer-independent"})
        self.assertFalse(res["ok"])
        self.assertTrue(any("caller-supplied reviewer authority" in x for x in res["reasons"]))

    def test_runner_never_reports_programme_complete_without_gate(self):
        from harness.requirements_engine import RequirementsEngine
        from harness.requirements_runner import ProgrammeRunner
        with tempfile.TemporaryDirectory() as td:
            eng = RequirementsEngine(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")), td)
            r = ProgrammeRunner(eng, lambda *a, **k: None, lambda *a, **k: False)
            self.assertNotEqual(r.engine.termination_status(), "PROGRAMME_COMPLETE")
            self.assertNotEqual(r.status()["termination_status"], "PROGRAMME_COMPLETE")

if __name__ == "__main__": unittest.main()
