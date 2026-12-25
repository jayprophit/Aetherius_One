"""Generate draft packages-v3.json + per-package evidence manifests.

Run from repository root. Execution revision = actual repository HEAD
(resolved without subprocesses). Draft generation is intentionally separate from
evidence-bound qualification generation; qualification mode refuses until real
execution records/outcomes are supplied.
"""
import hashlib
import json
import os

from harness.requirement_package_validator import _git_head

ROOT = "."
MODE = os.environ.get("G19_PACKAGE_MODE", "draft")
if MODE != "draft":
    raise SystemExit("qualification generation requires validated execution records; only draft mode is implemented here")
REV = _git_head(ROOT)
if not REV:
    raise SystemExit("cannot resolve repository HEAD for execution revision binding")

CW = "registry/REQUIREMENT_CROSSWALK.json"
with open(CW, encoding="utf-8") as fh:
    crosswalk = json.load(fh)
recs = {r["requirement_id"]: r for r in crosswalk["requirements"]}

T_ORACLE = "harness/tests/test_independent_ternary_oracle.py"
L_ORACLE = "harness/tests/test_independent_logic_oracle.py"
C_ORACLE = "harness/tests/test_independent_conversion_oracle.py"
R_ORACLE = "harness/tests/test_independent_qualification_residuals.py"

TQ = lambda m: T_ORACLE + "::TestIndependentTernaryOracle." + m
LQ = lambda m: L_ORACLE + "::TestIndependentKleeneLogic." + m
CQ = lambda m: C_ORACLE + "::TestIndependentConversionOracle." + m
RQ = lambda m: R_ORACLE + "::TestResidualQualification." + m

LOG_FULL = "verification/g19-logs/checkpoint-039/diagnostic/full-after-mq-fixes.txt"
LOG_RES = "verification/g19-logs/checkpoint-039/diagnostic/mathematical-qualification-residuals-v2.txt"
LOG_ORACLES = "verification/g19-logs/independent-ternary-oracle-v3-full.txt"

COMMON_LOGS = [LOG_FULL, LOG_RES, LOG_ORACLES,
               "verification/g19-logs/independent-ternary-oracle-v3-full.txt",
               "verification/g19-logs/independent-logic-conversion-oracle-v1-fixed.txt",
               "verification/g19-logs/independent-logic-conversion-oracle-v1.txt",
               "verification/g19-logs/mathematical-qualification-residuals-v1.txt"]
SPEC = "verification/requirement-packages/NORMATIVE-PROPOSALS-INF-411-414.md"
SPEC_REC = "verification/requirement-packages/SPEC-RECOVERY-INF-411-414.md"
PKG_DOC = "verification/requirement-packages/INF-411-INF-414-v3.md"
NORM = "verification/requirement-packages/NORMATIVE-PROPOSALS-INF-411-414.md"
CRITERIA_REG = "registry/REQUIREMENT_CRITERIA.json"
SOURCES = ["harness/ternary.py", "harness/compute_reference.py"]

criteria_defs = {
 "INF-411": [
  ("INF-411-AC01", "Balanced encoding/decoding exactness", [TQ("test_balanced_encoding_matches_independent_reference"), TQ("test_balanced_decode_against_independent_positional_sum")]),
  ("INF-411-AC02", "Signed addition and multiplication exactness", [TQ("test_balanced_add_mul_negate_match_arithmetic")]),
  ("INF-411-AC03", "Negation, canonicalisation and immutability", [TQ("test_balanced_outputs_canonical_and_inputs_unchanged"), RQ("test_unsigned_and_balanced_outputs_strict_int_and_immutable")]),
  ("INF-411-AC04", "Reject invalid trits/booleans/overflow", [TQ("test_invalid_inputs_rejected_independently")]),
  ("INF-411-AC05", "Independent arithmetic oracle and bounds", [TQ("test_exhaustive_six_trit_enumeration"), TQ("test_bounds_independently_derived"), TQ("test_balanced_boundaries")]),
 ],
 "INF-412": [
  ("INF-412-AC01", "Unbalanced encoding/decoding exactness", [TQ("test_unbalanced_reference_and_arithmetic_positional"), RQ("test_unsigned_six_trit_exhaustive_domain")]),
  ("INF-412-AC02", "Unsigned addition and multiplication exactness", [TQ("test_unbalanced_reference_and_arithmetic_positional"), RQ("test_unsigned_and_balanced_outputs_strict_int_and_immutable")]),
  ("INF-412-AC03", "Canonicalisation and carry", [RQ("test_unsigned_six_trit_exhaustive_domain")]),
  ("INF-412-AC04", "Invalid/overflow rejection", [TQ("test_invalid_inputs_rejected_independently"), CQ("test_rejections"), RQ("test_conversion_bounds_and_overflow")]),
  ("INF-412-AC05", "Independent unsigned arithmetic oracle (0..728 exhaustive, strict ints, immutability)", [RQ("test_unsigned_six_trit_exhaustive_domain"), RQ("test_unsigned_and_balanced_outputs_strict_int_and_immutable")]),
 ],
 "INF-413": [
  ("INF-413-AC01", "Strong-Kleene NOT truth table (3 cases)", [LQ("test_all_21_truth_table_cases"), RQ("test_composed_logic_via_execute_and_absorption")]),
  ("INF-413-AC02", "Strong-Kleene AND truth table (9 cases)", [LQ("test_all_21_truth_table_cases"), RQ("test_composed_logic_via_execute_and_absorption")]),
  ("INF-413-AC03", "Strong-Kleene OR truth table (9 cases)", [LQ("test_all_21_truth_table_cases"), RQ("test_composed_logic_via_execute_and_absorption")]),
  ("INF-413-AC04", "Strict operand/operation/backend validation and algebraic laws", [LQ("test_algebraic_identities_from_independent_tables"), LQ("test_rejects_invalid_operands_operations_arity"), LQ("test_non_mutating_and_unsupported_backend")]),
 ],
 "INF-414": [
  ("INF-414-AC01", "Binary two's-complement encode/decode against independent reference", [CQ("test_binary_reference_matches_independent_positional"), CQ("test_signed_boundaries_and_canonical"), RQ("test_sign_extension_and_canonical_shortest")]),
  ("INF-414-AC02", "Cross-format conversion (all nine compatible directions)", [CQ("test_all_nine_format_directions_compatible"), CQ("test_ternary_reference_encoders_and_decoders")]),
  ("INF-414-AC03", "Incompatible format and overflow rejection", [CQ("test_rejections"), RQ("test_conversion_bounds_and_overflow")]),
  ("INF-414-AC04", "Deterministic receipt, independent digest, non-mutation", [CQ("test_receipt_digest_independently_recomputed_and_non_mutating"), RQ("test_repeated_receipts_identical_and_request_immutable")]),
 ],
}

IMPL = {
 "INF-411": ["harness/ternary.py:int_to_balanced", "harness/ternary.py:balanced_to_int", "harness/ternary.py:add", "harness/ternary.py:multiply", "harness/ternary.py:negate", "harness/ternary.py:canonical", "harness/ternary.py:validate_digits"],
 "INF-412": ["harness/ternary.py:int_to_unbalanced", "harness/ternary.py:from_unbalanced", "harness/ternary.py:add_unbalanced", "harness/ternary.py:multiply_unbalanced"],
 "INF-413": ["harness/compute_reference.py:ternary_logic", "harness/compute_reference.py:execute"],
 "INF-414": ["harness/compute_reference.py:encode_binary", "harness/compute_reference.py:decode_binary", "harness/compute_reference.py:encode", "harness/compute_reference.py:decode", "harness/compute_reference.py:execute", "harness/ternary.py:int_to_balanced", "harness/ternary.py:balanced_to_int", "harness/ternary.py:int_to_unbalanced", "harness/ternary.py:from_unbalanced"],
}
SUPP = {
 "INF-411": [], "INF-412": [], "INF-413": [],
 "INF-414": ["harness/tests/test_compute_reference.py::TestComputeReference.test_receipt_is_deterministic_and_not_a_mutating_operation",
             "harness/tests/test_compute_reference.py::TestComputeReference.test_mixed_format_arithmetic"],
}
ORACLES = {
 "INF-411": {T_ORACLE: 9, R_ORACLE: 6},
 "INF-412": {T_ORACLE: 9, R_ORACLE: 6, C_ORACLE: 6},
 "INF-413": {L_ORACLE: 4, R_ORACLE: 6},
 "INF-414": {C_ORACLE: 6, R_ORACLE: 6},
}


def sha(rel):
    with open(rel, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


packages = []
for rid in ("INF-411", "INF-412", "INF-413", "INF-414"):
    rec = recs[rid]
    manifest = "verification/g19-logs/packages-v3-manifest-%s.txt" % rid
    files = sorted(set([CW, SPEC, SPEC_REC, PKG_DOC, NORM, CRITERIA_REG,
                        LOG_FULL, LOG_RES, LOG_ORACLES] + SOURCES +
                       list(ORACLES[rid].keys()) + [x.split("::")[0] for x in SUPP[rid]]))
    missing = [rel for rel in files if not os.path.isfile(rel)]
    if missing:
        raise SystemExit("missing required manifest artifacts: %s" % ", ".join(missing))
    with open(manifest, "w", encoding="utf-8") as fh:
        for rel in files:
            fh.write("%s  %s\n" % (sha(rel), rel))
    packages.append({
        "requirement_id": rid,
        "name": rec["name"],
        "registry_status": rec["registry_status"],
        "capability_refs": rec.get("capability_refs", []),
        "reviewed_source_revision": rec["reviewed_source_revision"],
        "execution_revision": REV,
        "approval_status": "PROPOSED — OWNER APPROVAL PENDING",
        "approval_evidence": "verification/requirement-packages/NORMATIVE-PROPOSALS-INF-411-414.md",
        "normative_specification": {"proposal": SPEC, "recovery": SPEC_REC, "status": "PROPOSED — OWNER APPROVAL PENDING"},
        "reviewer_independence": "unresolved-F006",
        "proposed_verdict": "PARTIAL",
        "criteria_approval_note": "criteria are proposed under NORMATIVE-PROPOSALS; no owner approval inferred",
        "expected_criteria_count": 5 if rid in ("INF-411", "INF-412") else 4,
        "criteria": [{"id": c[0], "text": c[1], "assertions": c[2], "evidence_logs": [LOG_RES, LOG_ORACLES, LOG_FULL]} for c in criteria_defs[rid]],
        "implementation_symbols": IMPL[rid],
        "supplementary_observed_tests": SUPP[rid],
        "historical_supplementary_classification": {
            "original_crosswalk_tests": [t["path"] + ":" + t["test"] for t in rec.get("test_evidence", [])],
            "class": "crosswalk-listed = historical baseline; oracle/residual tests = new independent evidence; supplementary_observed_tests = observed only, not crosswalk-listed",
        },
        "oracle_method_counts": ORACLES[rid],
        "evidence_manifest": manifest,
        "unsupported_functionality": [
            "native ternary hardware execution (software emulation only)",
            "division / full instruction set (per registry known limitations)",
            "independent reviewer execution and owner normative approval",
        ],
        "known_limitations": rec.get("known_limitations", []),
        "outstanding_blockers": rec.get("outstanding_blockers", []),
    })

payload = {
    "schema": "requirement-packages/v3",
    "generated_from_revision": REV,
    "status": "DRAFT — proposed verdicts only; no requirement independently verified",
    "packages": packages,
}
with open("verification/requirement-packages/packages-v3.json", "w", encoding="utf-8") as fh:
    json.dump(payload, fh, indent=1)
print("PACKAGES_V3_WRITTEN", REV, len(packages))
