"""Positive/negative regression evidence for the reusable migration-evolution framework."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migrations" / "consolidated"))
import migration_evolution as EV

MANIFEST_SHA = "a" * 64
COMMIT = "b" * 64
BASELINE_BYTES = {
    "workspace/app/package.json": b'{"version": 1}',
    "workspace/app/package-lock.json": b'{"lockfileVersion": 1}',
    "src/keep.txt": b"keep",
    "src/rename.txt": b"rename",
    "src/move.txt": b"move",
    "src/remove.txt": b"remove",
}
BASELINE = {p: EV.sha256_bytes(b) for p, b in BASELINE_BYTES.items()}
BASE_FILES = dict(BASELINE_BYTES)


def rec(seq, eid, op, src, dest, prev, resulting, parent=None, **kw):
    row = {
        "sequence": seq,
        "evolution_id": eid,
        "operation": op,
        "category": kw.get("category", "dependency_update"),
        "source_paths": list(src),
        "destination_path": dest,
        "previous_sha256": prev,
        "resulting_sha256": resulting,
        "parent_evolution": parent,
        "candidate_commit": kw.get("candidate_commit", COMMIT),
        "justification": kw.get("justification", "Authorized qualified destination evolution."),
        "requirement_ids": kw.get("requirement_ids", ["INF-616"]),
        "authorization": kw.get("authorization", "standing-owner-authority:WP-AONE-MIG-005"),
        "qualification_evidence": kw.get("qualification_evidence", ["workflow-run:1; tests passed"]),
        "review_status": kw.get("review_status", "owner_reviewed"),
    }
    return row


def ledger(records, *, sha=MANIFEST_SHA, migration_id="ide-workspace", schema=EV.SCHEMA):
    return {
        "schema": schema,
        "migration_id": migration_id,
        "baseline_manifest_sha256": sha,
        "records": records,
    }


def verify(records, files=None, **kw):
    return EV.verify_evolution_ledger(
        ledger(records), baseline_files=BASELINE, baseline_manifest_sha256=MANIFEST_SHA,
        migration_id="ide-workspace",
        file_reader=lambda rel: (files if files is not None else BASE_FILES).get(rel),
        **kw,
    )


class PositiveEvolutionTests(unittest.TestCase):
    def test_unmodified_baseline_verifies(self):
        result = verify([])
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verified_integrated_files"], len(BASELINE))
        self.assertEqual(result["verified_unchanged_files"], len(BASELINE))
        self.assertEqual(result["verified_evolved_files"], 0)
        self.assertEqual(result["records_verified"], 0)

    def test_authorized_dependency_modifications_verify(self):
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = b'{"version": 2}'
        files["workspace/app/package-lock.json"] = b'{"lockfileVersion": 2}'
        records = [
            rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                EV.sha256_bytes(files["workspace/app/package.json"]),
                category="dependency_update"),
            rec(2, "EVO-IDE-000002", "modify", ["workspace/app/package-lock.json"],
                "workspace/app/package-lock.json", BASELINE["workspace/app/package-lock.json"],
                EV.sha256_bytes(files["workspace/app/package-lock.json"]),
                category="dependency_update"),
        ]
        result = verify(records, files=files)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verified_evolved_files"], 2)
        self.assertEqual(result["verified_integrated_files"], len(BASELINE))
        self.assertEqual(result["records_verified"], 2)

    def test_chained_modification_requires_parent_and_previous_digest(self):
        v2 = b'{"version": 2}'
        v3 = b'{"version": 3}'
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = v3
        records = [
            rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                EV.sha256_bytes(v2), category="dependency_update"),
            rec(2, "EVO-IDE-000002", "modify", ["workspace/app/package.json"],
                "workspace/app/package.json", EV.sha256_bytes(v2), EV.sha256_bytes(v3),
                parent="EVO-IDE-000001", category="security_patch"),
        ]
        result = verify(records, files=files)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verified_evolved_files"], 1)
        self.assertEqual(result["records_verified"], 2)

    def test_add_modify_remove_rename_and_move(self):
        files = dict(BASE_FILES)
        extra1, extra2 = b"generated-1", b"generated-2"
        files["generated/new.txt"] = extra2
        files.pop("src/remove.txt")
        files.pop("src/rename.txt")
        files["src/renamed.txt"] = BASE_FILES["src/rename.txt"]
        files.pop("src/move.txt")
        files["src/moved/moved.txt"] = BASE_FILES["src/move.txt"]
        records = [
            rec(1, "EVO-IDE-000001", "add", [], "generated/new.txt", None, EV.sha256_bytes(extra1),
                category="generated_artifact"),
            rec(2, "EVO-IDE-000002", "modify", ["generated/new.txt"], "generated/new.txt",
                EV.sha256_bytes(extra1), EV.sha256_bytes(extra2), parent="EVO-IDE-000001",
                category="generated_artifact"),
            rec(3, "EVO-IDE-000003", "remove", ["src/remove.txt"], "src/remove.txt",
                BASELINE["src/remove.txt"], None, category="refactor"),
            rec(4, "EVO-IDE-000004", "rename", ["src/rename.txt"], "src/renamed.txt",
                BASELINE["src/rename.txt"], BASELINE["src/rename.txt"], category="refactor"),
            rec(5, "EVO-IDE-000005", "move", ["src/move.txt"], "src/moved/moved.txt",
                BASELINE["src/move.txt"], BASELINE["src/move.txt"], category="integration"),
        ]
        result = verify(records, files=files)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verified_added_files"], 1)
        self.assertEqual(result["verified_removed_files"], 1)
        self.assertEqual(result["verified_renamed_files"], 2)
        self.assertEqual(result["verified_unchanged_files"], 3)
        self.assertEqual(result["verified_evolved_files"], 2)
        self.assertEqual(result["records_verified"], 5)

    def test_reproducible_reload_and_repeated_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "DESTINATION_EVOLUTION.json"
            path.write_text(json.dumps(ledger([])), encoding="utf-8")
            first = EV.load_ledger(path)
            second = EV.load_ledger(path)
            self.assertEqual(first, second)
            r1 = EV.verify_evolution_ledger(first, baseline_files=BASELINE,
                                            baseline_manifest_sha256=MANIFEST_SHA,
                                            migration_id="ide-workspace",
                                            file_reader=BASE_FILES.get)
            r2 = EV.verify_evolution_ledger(second, baseline_files=BASELINE,
                                            baseline_manifest_sha256=MANIFEST_SHA,
                                            migration_id="ide-workspace",
                                            file_reader=BASE_FILES.get)
            self.assertEqual(r1, r2)
            self.assertTrue(r1["ok"])


class NegativeEvolutionTests(unittest.TestCase):
    def test_duplicate_json_key_rejected(self):
        with self.assertRaises(EV.EvolutionError):
            EV.parse_ledger_bytes(b'{"schema": 1, "schema": 2}')

    def test_header_mismatch_rejected(self):
        for bad in (
            ledger([], sha="c" * 64),
            ledger([], migration_id="other"),
            ledger([], schema="other"),
            {"schema": EV.SCHEMA},
        ):
            with self.assertRaises(EV.EvolutionError):
                EV.verify_evolution_ledger(bad, baseline_files=BASELINE,
                                           baseline_manifest_sha256=MANIFEST_SHA,
                                           migration_id="ide-workspace",
                                           file_reader=BASE_FILES.get)

    def test_unauthorized_or_incomplete_record_rejected(self):
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = b'{"version": 2}'
        base = rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                   "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                   EV.sha256_bytes(files["workspace/app/package.json"]))
        mutations = [
            lambda r: r.pop("authorization"),
            lambda r: r.update(authorization="because I said so"),
            lambda r: r.update(requirement_ids=[]),
            lambda r: r.update(requirement_ids=["not-an-id"]),
            lambda r: r.update(review_status="auto"),
            lambda r: r.update(evolution_id="bad-id"),
            lambda r: r.update(candidate_commit="abc"),
            lambda r: r.update(qualification_evidence=[]),
            lambda r: r.update(justification=""),
            lambda r: r.update(sequence=2),
        ]
        for mutate in mutations:
            row = copy.deepcopy(base)
            mutate(row)
            with self.assertRaises(EV.EvolutionError):
                verify([row], files=files)

    def test_wrong_previous_digest_rejected(self):
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = b'{"version": 2}'
        row = rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                  "workspace/app/package.json", "f" * 64,
                  EV.sha256_bytes(files["workspace/app/package.json"]))
        with self.assertRaises(EV.EvolutionError):
            verify([row], files=files)

    def test_wrong_resulting_digest_rejected(self):
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = b'{"version": 2}'
        row = rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                  "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                  "e" * 64)
        result = verify([row], files=files)
        self.assertFalse(result["ok"])
        self.assertIn("workspace/app/package.json", result["mismatched"])
        self.assertTrue(any("digest mismatch" in e for e in result["errors"]))

    def test_missing_evolution_record_for_modified_file_rejected(self):
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = b'{"version": 2}'
        result = verify([], files=files)
        self.assertFalse(result["ok"])
        self.assertIn("workspace/app/package.json", result["mismatched"])

    def test_reordered_or_duplicate_rows_rejected(self):
        v2 = b'{"version": 2}'
        v3 = b'{"version": 3}'
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = v3
        first = rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                    "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                    EV.sha256_bytes(v2))
        second = rec(2, "EVO-IDE-000002", "modify", ["workspace/app/package.json"],
                     "workspace/app/package.json", EV.sha256_bytes(v2), EV.sha256_bytes(v3),
                     parent="EVO-IDE-000001")
        with self.assertRaises(EV.EvolutionError):
            verify([second, first], files=files)
        dup = copy.deepcopy(second)
        dup["evolution_id"] = "EVO-IDE-000001"
        with self.assertRaises(EV.EvolutionError):
            verify([first, dup], files=files)

    def test_broken_parent_lineage_rejected(self):
        v2 = b'{"version": 2}'
        v3 = b'{"version": 3}'
        files = dict(BASE_FILES)
        files["workspace/app/package.json"] = v3
        first = rec(1, "EVO-IDE-000001", "modify", ["workspace/app/package.json"],
                    "workspace/app/package.json", BASELINE["workspace/app/package.json"],
                    EV.sha256_bytes(v2))
        for parent in (None, "EVO-IDE-000099"):
            second = rec(2, "EVO-IDE-000002", "modify", ["workspace/app/package.json"],
                         "workspace/app/package.json", EV.sha256_bytes(v2), EV.sha256_bytes(v3),
                         parent=parent)
            with self.assertRaises(EV.EvolutionError):
                verify([first, second], files=files)

    def test_invalid_add_remove_rename_transitions_rejected(self):
        # add over an active baseline path
        row = rec(1, "EVO-IDE-000001", "add", [], "src/keep.txt", None,
                  BASELINE["src/keep.txt"])
        with self.assertRaises(EV.EvolutionError):
            verify([row])
        # remove a path that is still present
        row = rec(1, "EVO-IDE-000001", "remove", ["src/keep.txt"], "src/keep.txt",
                  BASELINE["src/keep.txt"], None)
        result = verify([row])
        self.assertFalse(result["ok"])
        self.assertIn("src/keep.txt", result["mismatched"])
        # modify a path that was already removed
        files = dict(BASE_FILES)
        files.pop("src/remove.txt")
        first = rec(1, "EVO-IDE-000001", "remove", ["src/remove.txt"], "src/remove.txt",
                    BASELINE["src/remove.txt"], None)
        second = rec(2, "EVO-IDE-000002", "modify", ["src/remove.txt"], "src/remove.txt",
                     BASELINE["src/remove.txt"], "d" * 64, parent="EVO-IDE-000001")
        with self.assertRaises(EV.EvolutionError):
            verify([first, second], files=files)
        # rename over an active destination
        row = rec(1, "EVO-IDE-000001", "rename", ["src/rename.txt"], "src/keep.txt",
                  BASELINE["src/rename.txt"], BASELINE["src/keep.txt"])
        with self.assertRaises(EV.EvolutionError):
            verify([row])

    def test_rename_source_still_present_rejected(self):
        files = dict(BASE_FILES)
        files["src/renamed.txt"] = BASE_FILES["src/rename.txt"]  # old src/rename.txt still present
        row = rec(1, "EVO-IDE-000001", "rename", ["src/rename.txt"], "src/renamed.txt",
                  BASELINE["src/rename.txt"], BASELINE["src/rename.txt"])
        result = verify([row], files=files)
        self.assertFalse(result["ok"])
        self.assertIn("src/rename.txt", result["mismatched"])

    def test_unregistered_extra_file_rejected_when_observed(self):
        files = dict(BASE_FILES)
        files["generated/unregistered.txt"] = b"x"
        result = EV.verify_evolution_ledger_with_observed(
            ledger([]), baseline_files=BASELINE, baseline_manifest_sha256=MANIFEST_SHA,
            migration_id="ide-workspace", file_reader=files.get, observed_paths=files.keys())
        self.assertFalse(result["ok"])
        self.assertTrue(any("unregistered destination file" in e for e in result["errors"]))

    def test_legacy_pi_agent_chain_validation_preserved(self):
        src, dst = "1" * 64, "2" * 64
        row = {"source_sha256": src, "destination_sha256": dst,
               "destination_snapshot": COMMIT, "disposition": "approved evolution"}
        self.assertTrue(EV.validate_legacy_pi_agent_entry(row, src, dst))
        self.assertFalse(EV.validate_legacy_pi_agent_entry(row, src, "3" * 64))
        bad = dict(row, unexpected="x")
        self.assertFalse(EV.validate_legacy_pi_agent_entry(bad, src, dst))
        nested = dict(row, previous_destination={
            "destination_sha256": "4" * 64, "destination_snapshot": COMMIT,
            "disposition": "prior evolution"})
        self.assertTrue(EV.validate_legacy_pi_agent_entry(nested, src, dst))


if __name__ == "__main__":
    unittest.main(verbosity=2)
