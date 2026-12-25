import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import evalharness as eh
META = {"checkpoint_sha256": "a"*64, "dataset_version": "v1", "date": "2026-12-22"}
class T(unittest.TestCase):
    def test_bpb_ppl(self):
        self.assertAlmostEqual(eh.bits_per_byte(69.3147, 100), 1.0, places=3)
        self.assertAlmostEqual(eh.perplexity(1.638118), 3.1126, places=3)
        with self.assertRaises(ValueError): eh.bits_per_byte(-1, 10)
        with self.assertRaises(ValueError): eh.bits_per_byte(1, 0)
    def test_accuracy_bounds(self):
        self.assertEqual(eh.accuracy(3, 4), 0.75)
        with self.assertRaises(ValueError): eh.accuracy(5, 4)
    def test_gated_requires_provenance_and_wrong_test(self):
        ok = eh.gated_benchmark("mmlu-like", 6, 10, 1, 10, 0.5, meta=META)
        self.assertTrue(ok["publishable"])
        self.assertIn("above threshold", ok["reason"])
        noprov = eh.gated_benchmark("mmlu-like", 6, 10, 1, 10, 0.5, meta={})
        self.assertFalse(noprov["publishable"])
        bad = eh.gated_benchmark("mmlu-like", 6, 10, 9, 10, 0.5, meta=META)
        self.assertFalse(bad["publishable"])
    def test_heldout_report(self):
        r = eh.heldout_report(100.0, 100, 120, META)
        self.assertTrue(r["provenance_ok"])
        self.assertFalse(eh.heldout_report(100.0, 100, 120)["provenance_ok"])
if __name__ == "__main__": unittest.main()
