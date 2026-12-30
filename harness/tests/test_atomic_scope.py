"""Tests for Stage 40 TASK-SCOPE-ATOMIC artifacts and extraction rules.

These tests validate the committed atomic-scope register (provenance, internal consistency and
non-claim discipline). They are NOT independent verification and they do NOT assert
implementation or acceptance of any requirement.
"""
import json
import unittest
from pathlib import Path

from harness import atomic_scope

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "programme/reconciliation/atomic-scope"


def load(name):
    return json.loads((OUT / name).read_text())


class ExtractionRuleTests(unittest.TestCase):
    def test_candidate_id_is_deterministic_and_prefixed(self):
        a = atomic_scope.candidate_id("master", 4, 90, "Some text")
        b = atomic_scope.candidate_id("master", 4, 90, "  some   TEXT ")
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("ATOMIC-CAND-"))
        self.assertEqual(len(a), len("ATOMIC-CAND-") + 12)
        self.assertNotEqual(a, atomic_scope.candidate_id("master", 4, 91, "Some text"))

    def test_classify_kinds(self):
        self.assertEqual(atomic_scope.classify("Add regression tests for the scheduler"), "test_criterion")
        self.assertEqual(atomic_scope.classify("UEFI bootloader must verify signatures"), "driver")
        self.assertEqual(atomic_scope.classify("Expose a REST API endpoint for sources"), "api")
        self.assertEqual(atomic_scope.classify("A theme setting toggle for accessibility"), "ui")
        self.assertEqual(atomic_scope.classify("Plain statement with no keyword"), "scope_statement")

    def test_tokens_drop_stopwords_and_short_words(self):
        t = atomic_scope.tokens("The system must support the kernel and memory management")
        self.assertIn("kernel", t)
        self.assertIn("memory", t)
        self.assertIn("management", t)
        self.assertNotIn("the", t)
        self.assertNotIn("must", t)

    def test_extract_section_atoms_rules(self):
        lines = [
            "## **1. Demo section**\n",
            "\n",
            "- The kernel must expose memory management syscalls.\n",
            "  - Nested item about scheduler leases.\n",
            "- Short\n",
            "\n",
            "| Component | Treatment |\n",
            "| --- | --- |\n",
            "| Genesis | Primary repository |\n",
            "\n",
            "The runtime must persist checkpoints after each cycle and must expose evidence digests.\n",
            "\n",
            "Neutral prose without obligations is ignored.\n",
            "\n",
            "```\n",
            "- This bullet is inside a fence and must not be extracted.\n",
            "```\n",
        ]
        section = {"section": 1, "title": "Demo section", "start_line": 1, "end_line": len(lines),
                   "sha256": "0" * 64, "proposed_owner": "Aetherius_One", "candidate_requirement_ids": ["INF-001"]}
        atoms = atomic_scope.extract_section_atoms("master", section, lines)
        texts = [a["text"] for a in atoms]
        self.assertTrue(any("memory management syscalls" in t for t in texts))
        self.assertTrue(any("scheduler leases" in t for t in texts))
        self.assertTrue(any("Component: Genesis" in t for t in texts))
        self.assertTrue(any("persist checkpoints" in t for t in texts))
        self.assertFalse(any("inside a fence" in t for t in texts))
        self.assertFalse(any("Neutral prose" in t for t in texts))
        for a in atoms:
            self.assertFalse(a["permanent_id_assigned"])
            self.assertFalse(a["independent_verified"])
            self.assertEqual(a["status"], "candidate_scope_unassessed")
            self.assertEqual(a["span"]["source_id"], "master")
            self.assertEqual(a["span"]["section"], 1)

    def test_register_index_matches_by_token_overlap(self):
        idx = atomic_scope.RegisterIndex([
            {"id": "INF-001", "name": "Pi orchestration"},
            {"id": "INF-002", "name": "Multi-agent teams"},
            {"id": "INF-010", "name": "Scheduler"},
        ])
        m = idx.match("The orchestrator must manage multi-agent teams and scheduler leases", top=3)
        ids = [x["id"] for x in m]
        self.assertIn("INF-002", ids)
        self.assertEqual(m[0]["id"], "INF-002")
        self.assertEqual(idx.match("zzzz qqqq"), [])

    def test_fenced_line_counting(self):
        lines = ["a\n", "```\n", "x\n", "y\n", "```\n", "b\n"]
        self.assertEqual(atomic_scope.count_fenced_lines(lines, 1, 6), 2)


class ArtifactIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = load("ATOMIC_SCOPE_CANDIDATES.v1.json")
        cls.unmatched = load("ATOMIC_SCOPE_UNMATCHED.v1.json")
        cls.gaps = load("ATOMIC_SCOPE_GAP_CANDIDATES.v1.json")

    def test_source_pins_match_recovered_genesis_handoffs(self):
        src = self.ledger["source"]
        self.assertEqual(src["commit"], "9ff0b2316be513303b1a02f58269b8c18c03c9a4")
        files = {f["source_id"]: f for f in src["files"]}
        self.assertEqual(files["master"]["sha256"],
                         "a1ac243c60587d50099ec14b4b936e1f7f3bb397545f639bf36f31d1cbccc6e4")
        self.assertEqual(files["master"]["bytes"], 107480)
        self.assertEqual(files["low-bit"]["sha256"],
                         "b80c4d7baf688afd6c317ef2d194ea9ddb1976c3dea0fdcefb4d902f22497a3b")
        self.assertEqual(files["low-bit"]["bytes"], 42964)
        self.assertEqual(src["section_index"]["sha256"],
                         "f60848b8bd5ff268bf689a2f926d7b9105d65326b408c2d0d18fb5c378146dbc")

    def test_all_145_sections_indexed_exactly_once(self):
        cov = self.ledger["section_coverage"]
        self.assertEqual(len(cov), 145)
        keys = {(c["source_id"], c["section"]) for c in cov}
        expected = {("master", i) for i in range(1, 103)} | {("low-bit", i) for i in range(1, 44)}
        self.assertEqual(keys, expected)

    def test_counts_are_consistent_with_atoms(self):
        atoms = self.ledger["atoms"]
        c = self.ledger["counts"]
        self.assertEqual(c["atoms"], len(atoms))
        self.assertEqual(c["sections"], 145)
        self.assertEqual(sum(c["by_disposition"].values()), len(atoms))
        self.assertEqual(sum(c["by_kind"].values()), len(atoms))
        self.assertEqual(sum(x["atoms"] for x in self.ledger["section_coverage"]), len(atoms))
        self.assertEqual(c["atoms"], 1860)
        self.assertEqual(c["by_disposition"]["unmatched_scope_candidate"], 1368)
        self.assertEqual(c["by_disposition"]["existing_requirement_candidate"], 177)
        self.assertEqual(c["duplicate_text_groups"], 11)

    def test_candidate_ids_unique_and_local_only(self):
        atoms = self.ledger["atoms"]
        ids = [a["candidate_id"] for a in atoms]
        self.assertEqual(len(ids), len(set(ids)))
        for a in atoms:
            self.assertTrue(a["candidate_id"].startswith("ATOMIC-CAND-"))
            self.assertFalse(a["permanent_id_assigned"])
            self.assertFalse(a["independent_verified"])
            self.assertEqual(a["status"], "candidate_scope_unassessed")
            self.assertFalse(a["candidate_id"].startswith(("INF-", "GAP-", "GMR-")))

    def test_matches_reference_existing_typed_registers_only(self):
        atoms = self.ledger["atoms"]
        inf_ids = {f"INF-{i:03}" for i in range(1, 621)}
        for a in atoms:
            m = a["matches"]
            for hit in m["inf"]:
                self.assertIn(hit["id"], inf_ids)
            for hit in m["gmr"]:
                self.assertTrue(hit["id"].startswith("GMR-"))
            for hit in m["aos"]:
                self.assertTrue(hit["id"].startswith("CAP-"))
            if a["disposition"] == "existing_requirement_candidate":
                self.assertTrue(m["inf"])
            if a["disposition"] == "unmatched_scope_candidate":
                self.assertEqual(m["inf"], [])
                self.assertEqual(m["gmr"], [])
                self.assertEqual(m["aos"], [])
            for hit in m["inf"]:
                self.assertIsInstance(hit["jaccard"], float)
                self.assertGreaterEqual(hit["jaccard"], 0.0)

    def test_spans_resolve_to_section_coverage(self):
        cov = {(c["source_id"], c["section"]): c for c in self.ledger["section_coverage"]}
        for a in self.ledger["atoms"]:
            sp = a["span"]
            c = cov[(sp["source_id"], sp["section"])]
            self.assertGreaterEqual(sp["line"], c["start_line"])
            self.assertLessEqual(sp["end_line"], c["end_line"])
            self.assertGreaterEqual(sp["line"], sp["end_line"] - 3)  # line < end_line allowed for single lines
            self.assertEqual(len(sp["excerpt_sha256"]), 64)

    def test_duplicate_groups_are_relationships_not_merges(self):
        atoms = self.ledger["atoms"]
        grouped = [a for a in atoms if a.get("duplicate_group")]
        self.assertEqual(self.ledger["counts"]["atoms_in_duplicate_groups"], len(grouped))
        by_group = {}
        for a in grouped:
            by_group.setdefault(a["duplicate_group"], []).append(a)
        for gid, group in by_group.items():
            self.assertGreaterEqual(len(group), 2)
            for a in group:
                self.assertEqual(len(a["related_candidate_ids"]), len(group) - 1)
                self.assertNotIn(a["candidate_id"], a["related_candidate_ids"])

    def test_unmatched_register_matches_ledger(self):
        ids = {a["candidate_id"] for a in self.ledger["atoms"] if a["disposition"] == "unmatched_scope_candidate"}
        got = {a["candidate_id"] for a in self.unmatched["atoms"]}
        self.assertEqual(ids, got)
        self.assertEqual(self.unmatched["count"], len(got))

    def test_gap_candidates_cover_every_unmatched_atom_once(self):
        seen = []
        for g in self.gaps["gap_candidates"]:
            self.assertTrue(g["gap_candidate_id"].startswith("GAPCAND-ATOMIC-"))
            self.assertFalse(g["permanent_id_assigned"])
            self.assertEqual(g["status"], "candidate_gap_awaiting_owner_triage")
            seen.extend(g["candidate_ids"])
        unmatched = {a["candidate_id"] for a in self.unmatched["atoms"]}
        self.assertEqual(set(seen), unmatched)
        self.assertEqual(len(seen), len(set(seen)))

    def test_no_acceptance_or_implementation_claims(self):
        text = (OUT / "ATOMIC_SCOPE_CANDIDATES.v1.json").read_text()
        self.assertNotIn('"independent_verified": true', text)
        self.assertNotIn('"permanent_id_assigned": true', text)
        self.assertNotIn('"implemented": true', text)
        for a in self.ledger["atoms"]:
            self.assertIn(a["disposition"], (
                "existing_requirement_candidate", "existing_architecture_candidate", "unmatched_scope_candidate"))


if __name__ == "__main__":
    unittest.main()
