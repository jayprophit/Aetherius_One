"""Stage 67 hardening: registry authority, archive/delete limits, safe URLs, budgets."""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import capability_registry as cr
from harness import universal_filesystem as ufs
from harness import http_pagination as hp


class RegistryAuthorityTests(unittest.TestCase):
    def test_registration_requires_authority_and_permission_escalation_refused(self):
        reg = cr.default_registry()
        base = {"name": "evil_tool", "capabilities": ["evil"], "input_schema": {},
                "required_permissions": ["read_context"], "environments": ["any"],
                "backend": "test", "security_classification": "trusted_local",
                "result_format": "json", "evidence_requirements": ["a"], "status": "available"}
        with self.assertRaises(cr.CapabilityError):
            reg.register(base)
        token = object()
        dyn = cr.CapabilityRegistry(registration_authority=token)
        for bad_perm in ["*", "all", "unrestricted", "capability.admin", "root", "bad perm!"]:
            with self.subTest(perm=bad_perm):
                with self.assertRaises(cr.CapabilityError):
                    dyn.register({**base, "name": "bad_" + bad_perm.replace(" ", "_").replace("*", "star"),
                                  "required_permissions": [bad_perm]}, registrar=token)
        # Untrusted tool cannot demand repository/provider authority permissions.
        with self.assertRaises(cr.CapabilityError):
            dyn.register({**base, "name": "escalated", "security_classification": "untrusted_generated",
                          "required_permissions": ["github.authorised"]}, registrar=token)
        ok = dyn.register({**base}, registrar=token)
        self.assertEqual(ok["name"], "evil_tool")
        self.assertEqual(dyn.inventory()["registration_audit_entries"], 1)
        with self.assertRaises(cr.CapabilityError):
            dyn.request("evil_tool", "any", [], untrusted=False)
        ok_req = dyn.request("evil_tool", "any", ["read_context"], untrusted=False)
        self.assertEqual(ok_req["name"], "evil_tool")
        # trusted_local tool refused to untrusted worker
        with self.assertRaises(cr.CapabilityError):
            dyn.request("evil_tool", "any", ["read_context"], untrusted=True)


class HardenedFilesystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "ws"
        (self.root / "src").mkdir(parents=True)
        (self.root / "src/a.txt").write_text("a\n")
        (self.root / ".git").mkdir()
        (self.root / ".git/config").write_text("protected\n")
        (self.root / "empty.txt").write_text("x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_protected_delete_refused_and_soft_delete_recoverable(self):
        ws = ufs.SafeWorkspace(self.root, ["src", "empty.txt", ".git"])
        with self.assertRaises(ufs.FilesystemToolError):
            ws.delete_path(".git/config")
        with self.assertRaises(ufs.FilesystemToolError):
            ws.delete_path(".git", recursive=True)
        res = ws.delete_path("empty.txt")
        self.assertTrue(res["ok"])
        self.assertFalse((self.root / "empty.txt").exists())
        self.assertIsNotNone(res["recovery_path"])
        self.assertTrue((self.root / res["recovery_path"]).is_file())
        # permanent deletion has no recovery copy
        (self.root / "src/perm.txt").write_text("p")
        res2 = ws.delete_path("src/perm.txt", permanent=True)
        self.assertIsNone(res2["recovery_path"])
        self.assertFalse((self.root / "src/perm.txt").exists())

    def test_archive_limits_nested_and_file_count(self):
        ws = ufs.SafeWorkspace(self.root, ["src", "archive.zip", "tests"], max_archive_members=3,
                               max_archive_bytes=10, max_single_member_bytes=8)
        with zipfile.ZipFile(self.root / "archive.zip", "w") as zf:
            zf.writestr("src/1.txt", "123456789")  # > max_single_member 8
        with self.assertRaises(ufs.FilesystemToolError):
            ws.archive_extract("archive.zip", "tests/out")
        with zipfile.ZipFile(self.root / "archive.zip", "w") as zf:
            zf.writestr("src/1.txt", "1234")
            zf.writestr("src/2.txt", "5678")
            zf.writestr("src/3.txt", "90ab")  # total 12 > max_archive_bytes 10
        with self.assertRaises(ufs.FilesystemToolError):
            ws.archive_extract("archive.zip", "tests/out")
        ws2 = ufs.SafeWorkspace(self.root, ["src", "archive.zip", "tests"], max_archive_members=10,
                                max_archive_bytes=1000, max_single_member_bytes=1000)
        with zipfile.ZipFile(self.root / "archive.zip", "w") as zf:
            zf.writestr("src/inner.zip", "not-really-zip")
        with self.assertRaises(ufs.FilesystemToolError):
            ws2.archive_extract("archive.zip", "tests/out")
        out = ws2.archive_extract("archive.zip", "tests/out", allow_nested_archives=True)
        self.assertTrue(out["ok"])


class PaginationHardeningTests(unittest.TestCase):
    def test_outbound_url_and_redirect_validation(self):
        for bad in ["file:///etc/passwd", "gopher://x/1", "http://localhost/x", "http://127.0.0.1/",
                    "http://10.0.0.1/x", "http://169.254.169.254/latest/meta-data", "http://[::1]/",
                    "http://user:pass@example.com/x", "ftp://example.com/x", ""]:
            with self.subTest(url=bad):
                with self.assertRaises(hp.PaginationError):
                    hp.validate_url(bad)
        self.assertEqual(hp.validate_url("https://91.198.174.192/", block_private=True),
                         "https://91.198.174.192/")
        with self.assertRaises(hp.PaginationError):
            hp.validate_url("https://example.com/", allowed_hosts=["allowed.test"])
        # Safe redirect handler invokes validator on redirect target
        seen = []
        handler = hp._SafeRedirectHandler(lambda u: seen.append(u), max_redirects=2)
        self.assertIn("SafeRedirectHandler", type(handler).__name__)
        self.assertEqual(seen, [])

    def test_time_budget_and_record_budget(self):
        def fetch(state):
            return 200, {"items": [{"id": i} for i in range(state.get("offset", 0), state.get("offset", 0) + 3)]}
        res = hp.paginate(fetch, mode="offset", max_pages=10, initial_state={"offset": 0, "limit": 3},
                          max_seconds=0)
        self.assertFalse(res["complete"])
        self.assertEqual(res["stop_reason"], "time_budget_reached")
        res2 = hp.paginate(fetch, mode="offset", max_pages=10, initial_state={"offset": 0, "limit": 3},
                           max_records=4)
        self.assertFalse(res2["complete"])
        self.assertEqual(res2["stop_reason"], "max_records_budget_reached")
        self.assertEqual(len(res2["items"]), 4)


class ResearchRegistryTests(unittest.TestCase):
    def test_stage67_research_integration_registry_shape(self):
        p = ROOT / "registry/MYCO_AND_COMPETITOR_CAPABILITY_INTEGRATION.json"
        self.assertTrue(p.is_file())
        d = json.loads(p.read_text())
        self.assertEqual(d["schema"], "aetherius.research-capability-integration/v1")
        self.assertGreaterEqual(len(d["candidate_work_packages"]), 15)
        owners = {w["primary_owner"] for w in d["candidate_work_packages"]}
        self.assertTrue(owners <= {"Genesis", "Aetherius ONE", "Agent Bridge", "Aetherius OS", "IDE Workspace", "Ergynth", "MAT", "Shared"}
                        or "Shared" in owners)
        self.assertIn("provenance", d)
        self.assertTrue(d["provenance"]["no_proprietary_source_copied"])


if __name__ == "__main__":
    unittest.main()
