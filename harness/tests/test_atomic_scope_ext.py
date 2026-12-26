"""Tests for Stage 44 atomic scope v2: fenced extraction and triage classification."""
import json
import unittest
from pathlib import Path

from harness import atomic_scope_ext as X

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "programme/reconciliation/atomic-scope"


class FencedExtractionTests(unittest.TestCase):
    SEC = {"section": 1, "title": "demo", "start_line": 1, "end_line": 20,
           "proposed_owner": "Aetherius_One", "candidate_requirement_ids": []}

    def test_fenced_blocks_locates_content(self):
        lines = ["a\n", "```\n", "k: v\n", "```\n", "b\n"]
        blocks = X.fenced_blocks(lines, 1, 5)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0][0], 2)
        self.assertEqual([t for _, t in blocks[0][1]], ["k: v"])

    def test_yaml_kv_fenced_content_becomes_atoms(self):
        lines = ["```\n", "id: INF-001\n", "title: Requirement title\n", "```\n"]
        atoms = X.extract_fenced_atoms("master", dict(self.SEC, end_line=4), lines)
        texts = [a["text"] for a in atoms]
        self.assertIn("id: INF-001", texts)
        self.assertIn("title: Requirement title", texts)
        self.assertTrue(all(a["origin"] == "fenced_block" and a["fenced_format"] == "yaml_kv" for a in atoms))

    def test_json_fenced_content_is_flattened(self):
        lines = ["```json\n", '{"kernel": {"scheduler": "round-robin", "ticks": 100}}\n', "```\n"]
        atoms = X.extract_fenced_atoms("master", dict(self.SEC, end_line=3), lines)
        texts = [a["text"] for a in atoms]
        self.assertTrue(any("kernel.scheduler: round-robin" in t for t in texts))
        self.assertTrue(all(a["fenced_format"] == "json" for a in atoms))

    def test_plain_fenced_lines_become_text_atoms(self):
        lines = ["```\n", "docs/genesis/ARCHITECTURE.md\n", "------\n", "```\n"]
        atoms = X.extract_fenced_atoms("master", dict(self.SEC, end_line=4), lines)
        self.assertTrue(any("ARCHITECTURE.md" in a["text"] for a in atoms))
        self.assertFalse(any(a["text"].strip(" -") == "" for a in atoms))

    def test_short_line_recovery(self):
        lines = ["1\n", "Discovered\n", "2\n", "Registered\n"]
        atoms = X.extract_short_line_atoms("master", dict(self.SEC, end_line=4), lines)
        self.assertIn("Discovered", [a["text"] for a in atoms])
        self.assertTrue(all(a["origin"] == "short_line_enumeration" for a in atoms))

    def test_triage_class_rules(self):
        self.assertEqual(X.triage_class({"disposition": "existing_requirement_candidate", "text": "x"}),
                         "existing_requirement_candidate")
        self.assertEqual(X.triage_class({"disposition": "unmatched_scope_candidate", "text": "data must be encrypted at rest"}),
                         "security_requirement_candidate")
        self.assertEqual(X.triage_class({"disposition": "unmatched_scope_candidate", "text": "the kernel scheduler must preempt tasks"}),
                         "architecture_requirement_candidate")
        self.assertEqual(X.triage_class({"disposition": "unmatched_scope_candidate", "text": "explore quantum photonic research"}),
                         "research_requirement_candidate")
        self.assertEqual(X.triage_class({"disposition": "unmatched_scope_candidate", "text": "knowledge distillation",
                                         "duplicate_group": "DUP-ATOMIC-001"}),
                         "duplicate_or_overlapping_candidate")
        self.assertEqual(X.triage_class({"disposition": "unmatched_scope_candidate", "text": "knowledge distillation"}),
                         "unresolved_candidate")


class ArtifactV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v2 = json.loads((OUT / "ATOMIC_SCOPE_CANDIDATES.v2.json").read_text())
        cls.v1 = json.loads((OUT / "ATOMIC_SCOPE_CANDIDATES.v1.json").read_text())
        cls.triage = json.loads((OUT / "ATOMIC_SCOPE_TRIAGE.v1.json").read_text())

    def test_v1_preserved_and_embedded(self):
        self.assertEqual(self.v1["counts"]["atoms"], 1860)  # v1 untouched
        v1_ids = {a["candidate_id"] for a in self.v1["atoms"]}
        v2_ids = {a["candidate_id"] for a in self.v2["atoms"]}
        self.assertTrue(v1_ids <= v2_ids, "v1 candidate ids must be preserved in v2")

    def test_v2_counts_consistent(self):
        c = self.v2["counts"]
        self.assertEqual(c["atoms_total"], len(self.v2["atoms"]))
        self.assertEqual(c["v1_atoms"] + c["fenced_atoms"] + c["short_line_atoms_for_zero_sections"], c["atoms_total"])
        self.assertEqual(sum(c["by_origin"].values()), c["atoms_total"])
        self.assertEqual(sum(c["triage_classes"].values()), c["atoms_total"])
        self.assertEqual(c["atoms_total"], 2422)
        self.assertEqual(c["fenced_atoms"], 534)
        self.assertEqual(c["zero_atom_sections_recovered"], 2)

    def test_ids_unique_and_local(self):
        ids = [a["candidate_id"] for a in self.v2["atoms"]]
        self.assertEqual(len(ids), len(set(ids)))
        for a in self.v2["atoms"]:
            self.assertTrue(a["candidate_id"].startswith("ATOMIC-CAND-"))
            self.assertFalse(a["permanent_id_assigned"])
            self.assertFalse(a["independent_verified"])
            self.assertIn("triage_class", a)

    def test_fenced_atoms_carry_format_and_span(self):
        fe = [a for a in self.v2["atoms"] if a["origin"] == "fenced_block"]
        self.assertEqual(len(fe), 534)
        for a in fe:
            self.assertIn(a["fenced_format"], ("json", "yaml_kv", "text"))
            self.assertEqual(len(a["span"]["excerpt_sha256"]), 64)

    def test_triage_register_matches_atoms(self):
        self.assertEqual(self.triage["counts"], self.v2["counts"]["triage_classes"])
        self.assertEqual(self.triage["unresolved_total"], self.triage["counts"].get("unresolved_candidate", 0))

    def test_no_acceptance_claims(self):
        raw = (OUT / "ATOMIC_SCOPE_CANDIDATES.v2.json").read_text()
        self.assertNotIn('"independent_verified": true', raw)
        self.assertNotIn('"permanent_id_assigned": true', raw)


if __name__ == "__main__":
    unittest.main()
