"""Generated-artifact integration tests for requirement packages v3.

These tests exercise the *generated* repository artefacts and are intentionally
kept outside ``harness/tests`` so the ordinary unit suite (which CI discovers
with ``unittest discover -s harness/tests``) never depends on generated files.

Run explicitly after generating the artefact::

    python3 gen_packages_v3.py
    python3 -m unittest harness.integration_tests.test_requirement_package_artifacts -v
"""
import json
import os
import unittest

from harness import requirement_package_validator as V

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PKG = "verification/requirement-packages/packages-v3.json"
CW = "registry/REQUIREMENT_CROSSWALK.json"
ARTIFACT = os.path.join(ROOT, PKG)
STRICT_ENV_KEYS = (
    "PI_AGENT_STRICT_INTEGRATION",
    "PI_AGENT_STRICT_GENERATED_ARTIFACTS",
    "PI_AGENT_REQUIRE_GENERATED_ARTIFACTS",
    "WPK_STRICT_INTEGRATION",
)


def strict_integration_enabled(environ=None):
    env = os.environ if environ is None else environ
    return any(str(env.get(key, "")).strip().lower() in ("1", "true", "yes", "on")
               for key in STRICT_ENV_KEYS)


class TestGeneratedRequirementPackageArtifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = [rel for rel in (PKG, CW) if not os.path.isfile(os.path.join(ROOT, rel))]
        if missing:
            message = "generated artifact(s) missing (%s); run gen_packages_v3.py first" % ", ".join(missing)
            if strict_integration_enabled():
                raise AssertionError("strict integration mode fails closed: " + message)
            raise unittest.SkipTest(message)
        with open(ARTIFACT, encoding="utf-8") as fh:
            cls.payload = json.load(fh)

    def test_generated_packages_validate(self):
        self.assertEqual(V.load_and_validate(PKG, CW, ROOT), [])

    def test_generated_artifact_remains_explicitly_draft(self):
        self.assertEqual(self.payload.get("schema"), "requirement-packages/v3")
        self.assertIn("DRAFT", str(self.payload.get("status", "")))
        packages = self.payload.get("packages") or []
        self.assertTrue(packages)
        for package in packages:
            self.assertEqual(package.get("approval_status"),
                             "PROPOSED — OWNER APPROVAL PENDING")
            self.assertNotEqual(package.get("proposed_verdict"), "VERIFIED")


if __name__ == "__main__":
    unittest.main()
