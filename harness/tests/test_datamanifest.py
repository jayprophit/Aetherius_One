import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import datamanifest as dm
GOOD = {"id": "src-1", "url": "https://example.org/x", "licence": "CC0-1.0",
        "sha256": "a" * 64, "consent": "public domain"}
class T(unittest.TestCase):
    def test_valid(self): self.assertTrue(dm.validate_manifest(GOOD))
    def test_missing_and_bad(self):
        for bad in ({**GOOD, "licence": ""}, {**GOOD, "sha256": "xyz"}, {**GOOD, "url": "ftp://x"},
                    {**GOOD, "licence": "unknown"}, {**GOOD, "url": ""}):
            with self.assertRaises(ValueError): dm.validate_manifest(bad)
    def test_all_and_duplicate(self):
        self.assertEqual(dm.validate_all([GOOD, {**GOOD, "id": "src-2"}]), 2)
        with self.assertRaises(ValueError): dm.validate_all([GOOD, GOOD])
    def test_gate(self):
        self.assertEqual(dm.score_gate(0.12, 0.5, 0.2)[0], True)
        ok, why = dm.score_gate(0.9, 0.5, 0.2); self.assertFalse(ok); self.assertIn("wrong", why)
        ok, why = dm.score_gate(0.15, 0.5, 0.2); self.assertTrue(ok); self.assertIn("below threshold", why)
        with self.assertRaises(ValueError): dm.score_gate(0.5, 0.5, 1.0)
if __name__ == "__main__": unittest.main()
