import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import secret_scan


class TestSecretScannerBoundaries(unittest.TestCase):
    def test_ordinary_identifier_with_sk_substring_is_not_flagged(self):
        text = '<div id="ta' + 's' + 'k-' + 'completion-trend-card" className="x"></div>'
        self.assertEqual(secret_scan.scan_text(text), [])

    def test_token_shaped_value_is_flagged(self):
        # Constructed at runtime so this test file itself does not contain a literal token.
        token = "s" + "k-" + "A" * 24
        self.assertEqual(secret_scan.scan_text("api_key = '" + token + "'"), ["rule1"])

    def test_prefixed_token_is_flagged(self):
        token = "g" + "hp_" + "B" * 24
        self.assertIn("rule2", secret_scan.scan_text(token))

    def test_private_key_marker_is_flagged(self):
        marker = "-----BEGIN " + "PRIVATE KEY-----"
        self.assertIn("rule4", secret_scan.scan_text(marker))


if __name__ == "__main__":
    unittest.main()
