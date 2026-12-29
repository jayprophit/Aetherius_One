"""Self-contained negative/positive fixtures for requirement package integrity.

These tests exercise ``harness.requirement_package_validator`` entirely against a
temporary fixture repository. They intentionally do not read generated artefacts
such as ``verification/requirement-packages/packages-v3.json`` or evidence logs,
so the ordinary unit suite stays deterministic and runnable from a clean clone.

Generated-artifact validation lives in
``harness/integration_tests/test_requirement_package_artifacts.py``.

All data built here is explicitly synthetic structural fixture data; it is not
provenance-qualified execution evidence or approval evidence.
"""
import copy
import hashlib
import json
import os
import tempfile
import unittest

from harness import requirement_package_validator as V

EXECUTION_REVISION = "b" * 40
REVIEWED_REVISIONS = {
    "INF-411": "1" * 40,
    "INF-412": "2" * 40,
    "INF-413": "3" * 40,
    "INF-414": "4" * 40,
}
NAMES = {
    "INF-411": "Balanced ternary arithmetic",
    "INF-412": "Unbalanced ternary arithmetic",
    "INF-413": "Ternary logic engine",
    "INF-414": "Binary-ternary conversion",
}
CRITERIA_COUNTS = {"INF-411": 5, "INF-412": 5, "INF-413": 4, "INF-414": 4}

T_ORACLE = "tests/test_ternary_oracle.py"
L_ORACLE = "tests/test_logic_oracle.py"
C_ORACLE = "tests/test_conversion_oracle.py"
R_ORACLE = "tests/test_residual_oracle.py"
SYNTHETIC_FIXTURE = True


def _write(root, rel, text):
    path = os.path.join(root, rel)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _sha(root, rel):
    with open(os.path.join(root, rel), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _oracle_source(class_name, count):
    lines = ["class %s:" % class_name]
    for i in range(1, count + 1):
        lines.append("    def test_fixture_%02d(self):" % i)
        lines.append("        self.assertTrue(True)")
    return "\n".join(lines) + "\n"


def _symbol_source(*symbols):
    return "".join("def %s(*args, **kwargs):\n    return None\n\n" % s for s in symbols)


class TestRequirementPackageValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)  # registered before fixture setup can fail
        cls.root = tmp.name
        cls.payload, cls.crosswalk = cls._build_fixture(cls.root)

    @classmethod
    def _build_fixture(cls, root):
        """Create a minimal repository tree satisfying every validator rule."""
        _write(root, ".git/HEAD", EXECUTION_REVISION + "\n")
        _write(root, "impl/ternary.py", _symbol_source(
            "int_to_balanced", "balanced_to_int", "add", "multiply", "negate",
            "canonical", "validate_digits", "int_to_unbalanced", "from_unbalanced",
            "add_unbalanced", "multiply_unbalanced"))
        _write(root, "impl/logic.py", _symbol_source("ternary_logic", "execute"))
        _write(root, "impl/conversion.py", _symbol_source(
            "encode_binary", "decode_binary", "encode", "decode"))
        _write(root, T_ORACLE, _oracle_source("TestTernaryOracle", 9))
        _write(root, L_ORACLE, _oracle_source("TestLogicOracle", 4))
        _write(root, C_ORACLE, _oracle_source("TestConversionOracle", 6))
        _write(root, R_ORACLE, _oracle_source("TestResidualOracle", 6))
        _write(root, "tests/test_supplementary.py",
               "class TestSupplementary:\n"
               "    def test_one(self):\n        pass\n"
               "    def test_two(self):\n        pass\n")
        _write(root, "impl/decoy.py",
               "# def decoy_symbol(): pass\n"
               "TEXT = \"def decoy_string(): pass\"\n"
               "def outer():\n"
               "    def decoy_nested():\n"
               "        pass\n")
        _write(root, "tests/test_decoy.py",
               "# def test_ghost(self): pass\n"
               "class TestDecoy:\n"
               "    TEXT = \"def test_ghost_string(self): pass\"\n"
               "    def helper(self):\n"
               "        pass\n")
        _write(root, "tests/test_extra_oracle.py",
               "class TestExtraOracle:\n"
               "    def test_extra(self):\n        pass\n")
        _write(root, "docs/proposal.md", "# Proposed specification\n")
        _write(root, "docs/recovery.md", "# Specification recovery\n")
        _write(root, "docs/package.md", "# Requirement package notes\n")
        _write(root, "docs/reviewer.md", "# Independent reviewer record\n")
        _write(root, "docs/owner-approval.md", "# OWNER-APPROVED\nDocumented fixture approval record.\n")
        _write(root, "logs/residuals.txt", "residual oracle fixture log\n")
        _write(root, "logs/oracles.txt", "oracle fixture log\n")
        _write(root, "logs/full.txt", "full fixture log\n")
        _write(root, "logs/bad-manifest.txt", "deadbeef  impl/ternary.py\n")

        criteria_registry = {
            "schema": "requirement-criteria/v1",
            "status": "PROPOSED — OWNER APPROVAL PENDING",
            "requirements": [
                {"requirement_id": rid, "count": CRITERIA_COUNTS[rid],
                 "criteria": [
                     {"id": "%s-AC%02d" % (rid, i),
                      "text": "%s fixture criterion %d" % (rid, i)}
                     for i in range(1, CRITERIA_COUNTS[rid] + 1)
                 ]}
                for rid in ("INF-411", "INF-412", "INF-413", "INF-414")
            ],
        }
        _write(root, "registry/REQUIREMENT_CRITERIA.json",
               json.dumps(criteria_registry, indent=1))
        _write(root, "docs/owner-approval-INF-411.json", json.dumps({
            "schema": "owner-approval/v1",
            "approval_id": "APR-FIXTURE-411",
            "owner": "Jonathan Powell",
            "decision": "APPROVED",
            "approved_at": "2026-12-24T00:00:00Z",
            "scope": ["INF-411"],
            "specification_revision": REVIEWED_REVISIONS["INF-411"],
            "criteria": ["INF-411-AC%02d" % i for i in range(1, 6)],
        }, indent=1))
        _write(root, "docs/owner-approval-bad.json", json.dumps({
            "schema": "owner-approval/v1",
            "approval_id": "APR-FIXTURE-BAD",
            "owner": "Unknown Person",
            "decision": "APPROVED",
            "approved_at": "2026-12-24T00:00:00Z",
            "scope": ["INF-414"],
            "specification_revision": "f" * 40,
            "criteria": ["INF-411-AC01"],
        }, indent=1))
        _write(root, "docs/reviewer.json", json.dumps({
            "schema": "reviewer-independence/v1",
            "reviewer": "Fixture Independent Reviewer",
            "implementer": "Fixture Implementer",
            "independent": True,
            "implementation_revision": EXECUTION_REVISION,
            "scope": ["INF-411"],
            "attestation": "Reviewed independently for structural fixture testing.",
            "reviewed_at": "2026-12-24T00:00:00Z",
        }, indent=1))
        _write(root, "docs/reviewer-bad.json", json.dumps({
            "schema": "reviewer-independence/v1",
            "reviewer": "Same Person",
            "implementer": "Same Person",
            "independent": False,
            "implementation_revision": EXECUTION_REVISION,
            "scope": ["INF-411"],
            "attestation": "Invalid fixture record.",
            "reviewed_at": "2026-12-24T00:00:00Z",
        }, indent=1))

        manifest_files = [
            "docs/proposal.md", "docs/recovery.md", "docs/package.md",
            "docs/reviewer.md", "docs/owner-approval.md",
            "docs/owner-approval-INF-411.json", "docs/owner-approval-bad.json",
            "docs/reviewer.json", "docs/reviewer-bad.json",
            "logs/residuals.txt", "logs/oracles.txt", "logs/full.txt",
            "impl/ternary.py", "impl/logic.py", "impl/conversion.py",
            "impl/decoy.py", "tests/test_decoy.py",
            "tests/test_supplementary.py",
            T_ORACLE, L_ORACLE, C_ORACLE, R_ORACLE,
        ]

        impl_symbols = {
            "INF-411": ["impl/ternary.py:int_to_balanced",
                        "impl/ternary.py:balanced_to_int",
                        "impl/ternary.py:add",
                        "impl/ternary.py:multiply"],
            "INF-412": ["impl/ternary.py:int_to_unbalanced",
                        "impl/ternary.py:from_unbalanced",
                        "impl/ternary.py:add_unbalanced",
                        "impl/ternary.py:multiply_unbalanced"],
            "INF-413": ["impl/logic.py:ternary_logic", "impl/logic.py:execute"],
            "INF-414": ["impl/conversion.py:encode_binary",
                        "impl/conversion.py:decode_binary",
                        "impl/conversion.py:encode",
                        "impl/conversion.py:decode"],
        }
        assertion_sets = {
            "INF-411": [
                T_ORACLE + "::TestTernaryOracle.test_fixture_01",
                R_ORACLE + "::TestResidualOracle.test_fixture_01",
            ],
            "INF-412": [
                T_ORACLE + "::TestTernaryOracle.test_fixture_01",
                R_ORACLE + "::TestResidualOracle.test_fixture_01",
            ],
            "INF-413": [
                L_ORACLE + "::TestLogicOracle.test_fixture_01",
                R_ORACLE + "::TestResidualOracle.test_fixture_01",
            ],
            "INF-414": [
                C_ORACLE + "::TestConversionOracle.test_fixture_01",
                R_ORACLE + "::TestResidualOracle.test_fixture_01",
            ],
        }
        oracle_counts = {
            "INF-411": {T_ORACLE: 9, R_ORACLE: 6},
            "INF-412": {T_ORACLE: 9, R_ORACLE: 6, C_ORACLE: 6},
            "INF-413": {L_ORACLE: 4, R_ORACLE: 6},
            "INF-414": {C_ORACLE: 6, R_ORACLE: 6},
        }
        outcome_ids = sorted(set(assertion_sets["INF-411"]))
        execution_record = {
            "schema": "engineering/test-evidence/v3.1",
            "generated_at": "2026-12-24T00:00:00Z",
            "adapter": {"module": "harness.test_evidence", "sha256": "a" * 64},
            "revision": {
                "implementation": EXECUTION_REVISION,
                "tree_before": [], "tree_after": [],
                "same_revision": True, "tree_unchanged": True,
            },
            "python": "3.14.7", "platform": "fixture", "cwd": "fixture",
            "discovery": {
                "start_dir": "tests", "pattern": "test_*.py",
                "counted": len(outcome_ids), "discovered": len(outcome_ids),
                "duplicate_ids": [], "loader_errors": [], "unexecuted": [],
            },
            "summary": {
                "tests_run": len(outcome_ids), "rows": len(outcome_ids),
                "counts": {"pass": len(outcome_ids)}, "elapsed_s": 0.0,
                "warnings_total": 0, "warning_kinds": {}, "unraisable": [],
            },
            "tests": [
                {"id": ident, "outcome": "pass", "detail": "",
                 "started": True, "completed": True, "duration_s": 0.0, "warnings": 0, "subtests": [], "events": []}
                for ident in outcome_ids
            ],
            "validation": {
                "native_was_successful": True, "errors": [],
                "valid_evidence": True, "clean_tree": True,
                "acceptance_eligible": True,
            },
        }
        _write(root, "logs/execution-record-INF-411.json",
               json.dumps(execution_record, indent=1))
        bad_record = copy.deepcopy(execution_record)
        bad_record["revision"]["implementation"] = "e" * 40
        _write(root, "logs/execution-record-bad.json",
               json.dumps(bad_record, indent=1))
        manifest_files.append("logs/execution-record-INF-411.json")
        manifest_files.append("logs/execution-record-bad.json")

        crosswalk = {"requirements": []}
        packages = []
        for rid in ("INF-411", "INF-412", "INF-413", "INF-414"):
            manifest = "logs/manifest-%s.txt" % rid
            _write(root, manifest, "".join(
                "%s  %s\n" % (_sha(root, rel), rel) for rel in manifest_files))
            crosswalk["requirements"].append({
                "requirement_id": rid,
                "name": NAMES[rid],
                "registry_status": "proposed",
                "capability_refs": [],
                "reviewed_source_revision": REVIEWED_REVISIONS[rid],
                "test_evidence": [],
            })
            criteria = []
            for i in range(1, CRITERIA_COUNTS[rid] + 1):
                criteria.append({
                    "id": "%s-AC%02d" % (rid, i),
                    "text": "%s fixture criterion %d" % (rid, i),
                    "assertions": list(assertion_sets[rid]),
                    "evidence_logs": [
                        "logs/residuals.txt", "logs/oracles.txt", "logs/full.txt"],
                })
            packages.append({
                "requirement_id": rid,
                "name": NAMES[rid],
                "registry_status": "proposed",
                "capability_refs": [],
                "reviewed_source_revision": REVIEWED_REVISIONS[rid],
                "execution_revision": EXECUTION_REVISION,
                "approval_status": "PROPOSED — OWNER APPROVAL PENDING",
                "approval_evidence": "docs/proposal.md",
                "normative_specification": {
                    "proposal": "docs/proposal.md",
                    "recovery": "docs/recovery.md",
                    "status": "PROPOSED — OWNER APPROVAL PENDING",
                },
                "reviewer_independence": "unresolved-F006",
                "proposed_verdict": "PARTIAL",
                "criteria_approval_note": "fixture criteria are proposed only",
                "expected_criteria_count": CRITERIA_COUNTS[rid],
                "criteria": criteria,
                "implementation_symbols": impl_symbols[rid],
                "supplementary_observed_tests": (
                    ["tests/test_supplementary.py::TestSupplementary.test_one",
                     "tests/test_supplementary.py::TestSupplementary.test_two"]
                    if rid == "INF-414" else []),
                "historical_supplementary_classification": {
                    "original_crosswalk_tests": [],
                    "class": "fixture classification",
                },
                "oracle_method_counts": oracle_counts[rid],
                "evidence_manifest": manifest,
                "unsupported_functionality": ["native hardware execution"],
                "known_limitations": [],
                "outstanding_blockers": [],
            })
        # Auxiliary manifests used only by negative tests.
        _write(root, "logs/manifest-missing-INF-411.txt", "".join(
            "%s  %s\n" % (_sha(root, rel), rel)
            for rel in manifest_files if rel != "logs/oracles.txt"))
        _write(root, "logs/manifest-unsafe.txt", "%s  ../outside.txt\n" % ("a" * 64))
        _write(root, "logs/manifest-dup.txt",
               ("%s  docs/proposal.md\n" % _sha(root, "docs/proposal.md")) * 2)
        payload = {
            "schema": "requirement-packages/v3",
            "generated_from_revision": EXECUTION_REVISION,
            "status": "DRAFT — proposed verdicts only; no requirement independently verified",
            "packages": packages,
        }
        return payload, crosswalk

    def _pkg(self, rid):
        return next(p for p in copy.deepcopy(self.payload)["packages"]
                    if p["requirement_id"] == rid)

    def _wrap(self, pkg):
        if not isinstance(pkg, dict):
            raise TypeError("_wrap expects a package dict")
        p = copy.deepcopy(self.payload)
        p["packages"] = [pkg]
        return p

    def test_self_contained_fixture_passes(self):
        self.assertEqual(
            V.validate_packages(self.payload, self.crosswalk, self.root), [])

    def test_rpk001_002_scope_substitution_rejected(self):
        p = self._pkg("INF-412")
        p["name"] = "Balanced ternary arithmetic"          # historical v2 defect
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("registered name mismatch" in e for e in errs), errs)

    def test_rpk004_invented_test_class_rejected(self):
        p = self._pkg("INF-411")
        p["criteria"][4]["assertions"].append(
            "harness/tests/test_independent_ternary_oracle.py::TestIndependentOracles.test_six_trit_exhaustion")
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("assertion test identity not found" in e for e in errs), errs)

    def test_rpk003_wrong_method_count_rejected(self):
        p = self._pkg("INF-412")
        p["oracle_method_counts"][R_ORACLE] = 7
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("oracle method count wrong" in e for e in errs), errs)

    def test_rpk005_missing_criterion_mapping_rejected(self):
        p = self._pkg("INF-411")
        p["criteria"] = p["criteria"][:-1]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("permanent criterion IDs incomplete" in e for e in errs), errs)

    def test_missing_assertion_mapping_rejected(self):
        p = self._pkg("INF-413")
        p["criteria"][0]["assertions"] = []
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("no assertion mapping" in e for e in errs), errs)

    def test_rpk006_missing_execution_revision_rejected(self):
        p = self._pkg("INF-414")
        p["execution_revision"] = "branch-head"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("execution_revision" in e for e in errs), errs)

    def test_missing_artifact_in_manifest_rejected(self):
        p = self._pkg("INF-411")
        p["evidence_manifest"] = "logs/no-such-manifest.txt"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("evidence manifest missing" in e for e in errs), errs)

    def test_incorrect_manifest_digest_rejected(self):
        p = self._pkg("INF-412")
        p["evidence_manifest"] = "logs/bad-manifest.txt"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("manifest digest mismatch" in e for e in errs), errs)

    def test_unauthorised_approval_rejected(self):
        p = self._pkg("INF-413")
        p["approval_status"] = "OWNER-APPROVED (documented)"
        p["approval_evidence"] = "docs/NO_APPROVAL.md"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("approval asserted without" in e for e in errs), errs)

    def test_unsupported_verified_verdict_rejected(self):
        p = self._pkg("INF-414")
        p["proposed_verdict"] = "VERIFIED"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("unsupported verdict" in e for e in errs), errs)

    def test_invented_requirement_id_rejected(self):
        p = self._pkg("INF-411")
        p["requirement_id"] = "INF-999"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("unknown requirement identifier" in e for e in errs), errs)

    def test_historical_revision_substitution_rejected(self):
        p = self._pkg("INF-411")
        p["reviewed_source_revision"] = p["execution_revision"]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("reviewed_source_revision not preserved" in e for e in errs), errs)

    def test_ast_rejects_symbol_only_in_comment_string_or_nested_scope(self):
        for spec in ("impl/decoy.py:decoy_symbol",
                     "impl/decoy.py:decoy_string",
                     "impl/decoy.py:decoy_nested"):
            p = self._pkg("INF-411")
            p["implementation_symbols"].append(spec)
            errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
            self.assertTrue(any("implementation symbol missing" in e and spec in e for e in errs), errs)

    def test_ast_rejects_test_identity_only_in_comment_or_string(self):
        p = self._pkg("INF-411")
        p["criteria"][0]["assertions"].append(
            "tests/test_decoy.py::TestDecoy.test_ghost")
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("assertion test identity not found" in e for e in errs), errs)

    def test_duplicate_package_requirement_id_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["packages"].append(copy.deepcopy(payload["packages"][0]))
        errs = V.validate_packages(payload, self.crosswalk, self.root)
        self.assertTrue(any("duplicate package requirement_id" in e for e in errs), errs)

    def test_duplicate_criterion_id_rejected(self):
        p = self._pkg("INF-411")
        p["criteria"][1]["id"] = p["criteria"][0]["id"]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("duplicate criterion id" in e for e in errs), errs)

    def test_duplicate_assertion_mapping_rejected(self):
        p = self._pkg("INF-411")
        p["criteria"][0]["assertions"].append(p["criteria"][0]["assertions"][0])
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("duplicate assertion mapping" in e for e in errs), errs)

    def test_unsafe_path_traversal_rejected(self):
        p = self._pkg("INF-411")
        p["criteria"][0]["evidence_logs"] = ["../outside.txt"]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("unsafe evidence log path" in e for e in errs), errs)

    def test_manifest_completeness_rejects_missing_referenced_log(self):
        p = self._pkg("INF-411")
        p["evidence_manifest"] = "logs/manifest-missing-INF-411.txt"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("manifest missing referenced artifact" in e for e in errs), errs)

    def test_manifest_unsafe_path_rejected(self):
        p = self._pkg("INF-411")
        p["evidence_manifest"] = "logs/manifest-unsafe.txt"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("unsafe manifest artifact path" in e for e in errs), errs)

    def test_duplicate_manifest_artifact_rejected(self):
        p = self._pkg("INF-411")
        p["evidence_manifest"] = "logs/manifest-dup.txt"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("duplicate manifest artifact" in e for e in errs), errs)

    def test_execution_revision_must_match_payload_revision(self):
        p = self._pkg("INF-411")
        p["execution_revision"] = "c" * 40
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("does not match generated_from_revision" in e for e in errs), errs)

    def test_expected_revision_binding_checked(self):
        errs = V.validate_packages(self.payload, self.crosswalk, self.root,
                                   expected_revision="d" * 40)
        self.assertTrue(any("generated_from_revision does not match expected_revision" in e for e in errs), errs)

    def test_strict_schema_rejects_unknown_fields_and_bad_shapes_without_raising(self):
        p = self._pkg("INF-411")
        p["unexpected_field"] = True
        p["criteria"] = {"not": "a list"}
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("unknown package field unexpected_field" in e for e in errs), errs)
        self.assertTrue(any("criteria must be a non-empty list" in e for e in errs), errs)
        bad = V.validate_packages({"schema": "wrong"}, {"requirements": []}, self.root)
        self.assertIsInstance(bad, list)
        self.assertTrue(bad)

    def _qualification_pkg(self):
        p = self._pkg("INF-411")
        p["package_kind"] = "qualification"
        p["execution_record"] = "logs/execution-record-INF-411.json"
        assertions = sorted({a for c in p["criteria"] for a in c["assertions"]})
        p["test_outcomes"] = {
            ident: {"status": "pass", "revision": EXECUTION_REVISION}
            for ident in assertions
        }
        return p, assertions

    def test_test_outcomes_require_bound_execution_record_and_revision(self):
        p, assertions = self._qualification_pkg()
        self.assertEqual(V.validate_packages(self._wrap(p), self.crosswalk, self.root), [])
        del p["test_outcomes"][assertions[0]]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("missing actual test outcome" in e for e in errs), errs)
        p, _ = self._qualification_pkg()
        for ident in p["test_outcomes"]:
            p["test_outcomes"][ident]["revision"] = "e" * 40
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("test outcome revision does not match" in e for e in errs), errs)
        p, _ = self._qualification_pkg()
        del p["execution_record"]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("test_outcomes requires bound execution_record" in e for e in errs), errs)
        p, _ = self._qualification_pkg()
        p["execution_record"] = "logs/execution-record-bad.json"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("execution_record revision does not match" in e for e in errs), errs)

    def test_qualification_package_requires_outcomes_and_pass_status(self):
        p, _ = self._qualification_pkg()
        del p["test_outcomes"]
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("qualification package requires test_outcomes" in e for e in errs), errs)
        p, _ = self._qualification_pkg()
        first = sorted(p["test_outcomes"])[0]
        p["test_outcomes"][first]["status"] = "failure"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("qualification assertion outcome is not pass" in e for e in errs), errs)

    def test_draft_outcomes_must_bind_execution_record(self):
        p = self._pkg("INF-411")
        assertions = sorted({a for c in p["criteria"] for a in c["assertions"]})
        p["test_outcomes"] = {
            ident: {"status": "pass", "revision": EXECUTION_REVISION}
            for ident in assertions
        }
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("test_outcomes requires bound execution_record" in e for e in errs), errs)

    def test_authoritative_criteria_registry_controls_ids_and_count(self):
        p = self._pkg("INF-411")
        p["expected_criteria_count"] = 6
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("expected_criteria_count does not match authoritative criteria registry" in e for e in errs), errs)
        p = self._pkg("INF-411")
        p["criteria"][0]["id"] = "INF-411-AC99"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("permanent criterion IDs incomplete" in e for e in errs), errs)
        errs = V.validate_packages(self.payload, self.crosswalk, self.root,
                                   authoritative_criteria={"INF-411": ["INF-411-AC01"]})
        self.assertTrue(any("authoritative criteria registry missing requirement" in e for e in errs), errs)

    def test_actual_git_head_and_missing_provenance_binding(self):
        head_path = os.path.join(self.root, ".git", "HEAD")
        original = open(head_path, encoding="utf-8").read()
        try:
            with open(head_path, "w", encoding="utf-8") as fh:
                fh.write("f" * 40 + "\n")
            errs = V.validate_packages(self.payload, self.crosswalk, self.root)
            self.assertTrue(any("does not match actual repository HEAD" in e for e in errs), errs)
        finally:
            with open(head_path, "w", encoding="utf-8") as fh:
                fh.write(original)
        with tempfile.TemporaryDirectory() as empty_root:
            errs = V.validate_packages(self.payload, self.crosswalk, empty_root)
            self.assertIsInstance(errs, list)
            self.assertTrue(any("execution revision provenance unavailable" in e for e in errs), errs)

    def test_approval_provenance_requires_structured_owner_record(self):
        p = self._pkg("INF-411")
        p["approval_status"] = "OWNER-APPROVED (documented)"
        p["normative_specification"]["status"] = "OWNER-APPROVED (documented)"
        p["approval_evidence"] = "docs/owner-approval-INF-411.json"
        self.assertEqual(V.validate_packages(self._wrap(p), self.crosswalk, self.root), [])
        p["approval_evidence"] = "docs/owner-approval.md"  # phrase-only markdown
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("must be structured owner-approval/v1 JSON" in e for e in errs), errs)
        p["approval_evidence"] = "docs/owner-approval-bad.json"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("approval owner identity not recognised" in e for e in errs), errs)
        self.assertTrue(any("approval scope does not include requirement" in e for e in errs), errs)
        self.assertTrue(any("approval specification_revision does not match" in e for e in errs), errs)
        self.assertTrue(any("approval criteria do not match authoritative criterion IDs" in e for e in errs), errs)

    def test_independent_reviewer_claim_requires_structured_evidence(self):
        p = self._pkg("INF-411")
        p["reviewer_independence"] = "independent"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("independent reviewer claim without evidence" in e for e in errs), errs)
        p["reviewer_independence_evidence"] = "docs/reviewer.json"
        self.assertEqual(V.validate_packages(self._wrap(p), self.crosswalk, self.root), [])
        p["reviewer_independence_evidence"] = "docs/reviewer-bad.json"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("reviewer identity equals implementer identity" in e for e in errs), errs)
        self.assertTrue(any("independent=true" in e for e in errs), errs)
        p["reviewer_independence_evidence"] = "docs/reviewer.md"
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("must be structured reviewer-independence/v1 JSON" in e for e in errs), errs)

    def test_malformed_nested_values_do_not_escape_validation_boundary(self):
        p = self._pkg("INF-411")
        p["implementation_symbols"].append({"bad": 1})
        p["supplementary_observed_tests"].append(["bad"])
        p["oracle_method_counts"][1] = "x"
        p["test_outcomes"] = {("tuple",): "bad"}
        p["criteria"].append({"id": ["bad"], "text": None,
                              "assertions": [{"bad": 1}], "evidence_logs": [None]})
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertIsInstance(errs, list)
        self.assertTrue(errs)

    def test_resource_bounds_reject_unbounded_counts(self):
        p = self._pkg("INF-411")
        p["expected_criteria_count"] = 100000
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("expected_criteria_count" in e and "resource bounds" in e for e in errs), errs)
        p = self._pkg("INF-411")
        p["criteria"] = p["criteria"] * 30
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("criteria must be a non-empty list within resource bounds" in e for e in errs), errs)
        errs = V.validate_packages(self.payload, self.crosswalk, self.root,
                                   authoritative_criteria={"INF-411": ["INF-411-AC%02d" % i for i in range(1, 102)]})
        self.assertTrue(any("exceeds resource bound" in e for e in errs), errs)

    def test_manifest_completeness_includes_oracle_and_outcome_files(self):
        p = self._pkg("INF-411")
        p["oracle_method_counts"]["tests/test_extra_oracle.py"] = 1
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("manifest missing referenced artifact: tests/test_extra_oracle.py" in e for e in errs), errs)
        p = self._pkg("INF-411")
        p["test_outcomes"] = {
            "tests/test_extra_oracle.py::TestExtraOracle.test_extra":
                {"status": "pass", "revision": EXECUTION_REVISION}
        }
        errs = V.validate_packages(self._wrap(p), self.crosswalk, self.root)
        self.assertTrue(any("manifest missing referenced artifact: tests/test_extra_oracle.py" in e for e in errs), errs)

    def test_validator_uses_context_managed_loads(self):
        src = open(os.path.join(os.path.dirname(V.__file__), "requirement_package_validator.py"),
                   encoding="utf-8").read()
        self.assertNotIn("json.load(open(", src)


if __name__ == "__main__":
    unittest.main()
