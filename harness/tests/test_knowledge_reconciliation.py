"""Knowledge ingestion/deduplication tests (exact, near, provenance, refs)."""
import json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.knowledge_reconciliation import reconcile

class KnowledgeReconciliationTests(unittest.TestCase):
    def test_exact_and_near_duplicates_preserve_all_paths_and_extract_refs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/"docs").mkdir(); (root/"registry").mkdir()
            (root/"docs/a.md").write_text("Requirement INF-001 supports CAP-GOV-0002 in durable workflow storage.")
            (root/"docs/b.md").write_text("Requirement INF-001 supports CAP-GOV-0002 in durable workflow storage.")
            (root/"docs/c.md").write_text("Requirement INF-001 supports CAP-GOV-0002 in durable workflow storage!")
            (root/"docs/d.md").write_text("Unrelated INF-999 and CAP-AGT-0001 document content about something else entirely.")
            (root/"registry/REQUIREMENT_CROSSWALK.json").write_text(json.dumps({"requirements":[{"requirement_id":"INF-001"}]}))
            r = reconcile(root, ("docs","registry"))
            self.assertEqual(r["documents_scanned"], 5)
            self.assertEqual(r["unique_content_hashes"], 4)
            self.assertEqual(r["counts"]["exact_duplicate_groups"], 1)
            self.assertEqual(r["counts"]["near_duplicate_groups"], 1)
            self.assertEqual(r["unregistered_requirement_references"], ["INF-999"])
            rec = {x["id"]: x for x in r["reference_records"]}
            self.assertIn("docs/a.md", rec["INF-001"]["source_paths"])
            self.assertIn("docs/b.md", rec["INF-001"]["source_paths"])
            self.assertEqual(rec["INF-001"]["occurrences"], 4)
            self.assertTrue(rec["INF-001"]["registered_in_crosswalk"])
            self.assertFalse(rec["INF-999"]["registered_in_crosswalk"])
            self.assertIn("No source discarded", r["policy"])
            # CAP-INF-0007 is a capability id, not a requirement reference
            self.assertNotIn("INF-0007", r["unregistered_requirement_references"])

if __name__ == "__main__":
    unittest.main()
