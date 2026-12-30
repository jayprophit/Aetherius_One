"""Stage 66: capability registry, universal filesystem, pagination and command backend."""
import json
import os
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
from harness import command_executor as ce


class CapabilityRegistryTests(unittest.TestCase):
    def test_default_inventory_and_dynamic_registration(self):
        reg = cr.default_registry()
        inv = reg.inventory()
        self.assertGreaterEqual(inv["tool_count"], 20)
        self.assertIn("filesystem.read", inv["capabilities"])
        self.assertIn("terminal.exec", inv["capabilities"])
        self.assertIn("browser.automation", inv["capabilities"])
        self.assertIn("pending", inv["status_counts"])
        self.assertTrue(any(t["name"] == "run_terminal_command" for t in inv["tools"]))
        with self.assertRaises(cr.CapabilityError):
            reg.register({"name": "unauthorised_tool", "capabilities": ["x"], "input_schema": {},
                          "required_permissions": ["x.use"], "environments": ["any"], "backend": "t",
                          "security_classification": "trusted_local", "result_format": "json",
                          "evidence_requirements": ["a"], "status": "available"})
        token = object()
        dyn = cr.CapabilityRegistry(registration_authority=token)
        dyn.register({
            "name": "custom_tool", "capabilities": ["custom.capability"],
            "input_schema": {"type": "object"}, "required_permissions": ["custom.use"],
            "environments": ["any"], "backend": "test", "security_classification": "trusted_local",
            "result_format": "json", "evidence_requirements": ["audit"], "status": "experimental",
        }, registrar=token)
        found = dyn.discover(capability="custom.capability", environment="any")
        self.assertEqual([t["name"] for t in found], ["custom_tool"])
        self.assertEqual(dyn.discover(permission="custom.use")[0]["name"], "custom_tool")
        with self.assertRaises(cr.CapabilityError):
            dyn.register({"name": "custom_tool"})
        with self.assertRaises(cr.CapabilityError):
            dyn.register({**dyn.get("custom_tool"), "name": "badstatus", "status": "bogus"}, registrar=token)

    def test_request_enforces_environment_permissions_and_untrusted_boundary(self):
        reg = cr.default_registry()
        d = reg.request("read_file", "isolated_worktree", ["inspect_repository"], untrusted=True)
        self.assertEqual(d["name"], "read_file")
        with self.assertRaises(cr.CapabilityError):
            reg.request("read_file", "any", ["inspect_repository"])  # env unsupported
        with self.assertRaises(cr.CapabilityError):
            reg.request("read_file", "isolated_worktree", ["wrong.permission"])
        with self.assertRaises(cr.CapabilityError):
            reg.request("provider_inference", "any", ["ai.provider.authorised"], untrusted=True)
        d2 = reg.request("run_terminal_command", "isolated_remote_or_posix_host", ["terminal.execute"], untrusted=True)
        self.assertEqual(d2["security_classification"], "remote_isolated")


class UniversalFilesystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "ws"
        (self.root / "src").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "src/a.txt").write_text("alpha\n")
        (self.root / "src/b.txt").write_text("beta\n")
        self.ws = ufs.SafeWorkspace(self.root, ["src", "tests", "archive.zip"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_move_hash_glob_delete_scope_and_symlink(self):
        r = self.ws.copy_path("src/a.txt", "src/a_copy.txt")
        self.assertTrue(r["ok"])
        self.assertEqual(self.ws.hash_file("src/a.txt")["sha256"], self.ws.hash_file("src/a_copy.txt")["sha256"])
        with self.assertRaises(ufs.FilesystemToolError):
            self.ws.copy_path("src/a.txt", "src/a_copy.txt")
        self.ws.move_path("src/a_copy.txt", "tests/moved.txt", overwrite=True)
        self.assertTrue((self.root / "tests/moved.txt").is_file())
        globs = self.ws.glob_search("*.txt")["matches"]
        self.assertIn("src/a.txt", globs)
        self.assertIn("tests/moved.txt", globs)
        self.ws.delete_path("tests/moved.txt")
        self.assertFalse((self.root / "tests/moved.txt").exists())
        with self.assertRaises(ufs.FilesystemToolError):
            self.ws.delete_path("src")
        with self.assertRaises(ufs.FilesystemToolError):
            self.ws.copy_path("src/a.txt", "outside.txt")
        os.symlink(str(self.root / "src/a.txt"), str(self.root / "src/link.txt"))
        with self.assertRaises(ufs.FilesystemToolError):
            self.ws.hash_file("src/link.txt")

    def test_archive_create_extract_and_zip_slip_rejected(self):
        r = self.ws.archive_create(["src"], "archive.zip")
        self.assertTrue(r["ok"])
        self.assertTrue((self.root / "archive.zip").is_file())
        dest = self.root / "tests/extracted"
        # destination path 'tests/extracted' is in scope
        r2 = self.ws.archive_extract("archive.zip", "tests/extracted")
        self.assertTrue(r2["ok"])
        self.assertTrue((dest / "src/a.txt").is_file())
        evil = self.root / "archive.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        with self.assertRaises(ufs.FilesystemToolError):
            self.ws.archive_extract("archive.zip", "tests/out")


class PaginationTests(unittest.TestCase):
    def test_offset_pagination_complete_dedup_and_budget(self):
        all_items = [{"id": i, "v": i} for i in range(1, 8)]
        def fetch(state):
            off, lim = state.get("offset", 0), state.get("limit", 3)
            page = all_items[off:off + lim]
            if off == 3:
                page = [{"id": 4, "v": 4}] + [{"id": 5, "v": 5}] + [{"id": 6, "v": 6}]
            return 200, {"items": page}
        res = hp.paginate(fetch, mode="offset", max_pages=10, initial_state={"offset": 0, "limit": 3})
        self.assertTrue(res["complete"])
        self.assertEqual([x["id"] for x in res["items"]], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(res["pages"], 3)
        res_budget = hp.paginate(fetch, mode="offset", max_pages=2, initial_state={"offset": 0, "limit": 3})
        self.assertFalse(res_budget["complete"])
        self.assertEqual(res_budget["stop_reason"], "max_pages_budget_reached")

    def test_cursor_next_link_and_html(self):
        pages = {
            None: {"items": [{"id": "a"}], "next_cursor": "c1"},
            "c1": {"items": [{"id": "b"}], "next_cursor": "c2"},
            "c2": {"items": [{"id": "c"}], "next_cursor": None},
        }
        def fetch(state):
            return 200, pages[state.get("cursor")]
        res = hp.paginate(fetch, mode="cursor", initial_state={"cursor": None})
        self.assertTrue(res["complete"])
        self.assertEqual(res["record_ids"], ["id:a", "id:b", "id:c"])
        # repeated cursor loop detection
        loop_pages = {None: {"items": [{"id": "a"}], "next_cursor": "c1"},
                      "c1": {"items": [{"id": "b"}], "next_cursor": "c1"}}
        res2 = hp.paginate(lambda s: (200, loop_pages[s.get("cursor")]), mode="cursor", initial_state={"cursor": None})
        self.assertTrue(res2["complete"])
        self.assertEqual([x["id"] for x in res2["items"]], ["a", "b"])
        html = '<html><a rel="next" href="/p2?x=1">Next</a></html>'
        self.assertEqual(hp.html_next_link(html, "https://example.test/p1"), "https://example.test/p2?x=1")
        next_pages = {"https://api.test/p1": (200, {"items": [{"id": 1}], "next_url": "https://api.test/p2"}),
                      "https://api.test/p2": (200, {"items": [{"id": 2}], "next_url": None})}
        res3 = hp.paginate(lambda s: next_pages[s["url"]], mode="next_link",
                           initial_state={"url": "https://api.test/p1"})
        self.assertTrue(res3["complete"])
        self.assertEqual([x["id"] for x in res3["items"]], [1, 2])


class CommandExecutorTests(unittest.TestCase):
    def test_environment_credentials_stripped_and_limits(self):
        env = ce.sanitized_env(sandbox_home=None, extra={"SAFE_VAR": "ok"})
        self.assertEqual(env["SAFE_VAR"], "ok")
        for k in env:
            self.assertNotIn("OPENCODE_GO_API_KEY", k)
            self.assertNotIn("GITHUB_TOKEN", k)
        with self.assertRaises(ValueError):
            ce.sanitized_env(extra={"OPENCODE_GO_API_KEY": "x"})

    def test_run_command_or_explicit_ios_unsupported(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td); cwd = ws / "work"; cwd.mkdir()
            r = ce.run_command([sys.executable, "-c", "print('hello-stage66')"], cwd=cwd, workspace_root=ws,
                               timeout=10, shell=False, sandbox_home=str(ws / "home"))
            if r.get("status") == "environment_unsupported":
                self.assertFalse(r["ok"]); self.assertIn("remote", r["error"].lower())
            else:
                self.assertTrue(r["ok"], r)
                self.assertIn("hello-stage66", r["stdout"])
                self.assertFalse(r["environment_credentials_present"])
            with self.assertRaises(ValueError):
                ce.run_command(["echo", "x"], cwd=ws, workspace_root=cwd, timeout=5)
            # background process on supported platforms, explicit unsupported on iOS
            bg = ce.start_background([sys.executable, "-c", "import time; time.sleep(0.2); print('bg')"],
                                     cwd=cwd, workspace_root=ws, sandbox_home=str(ws / "home"))
            if bg.get("status") == "environment_unsupported":
                self.assertFalse(bg["ok"])
            else:
                self.assertTrue(bg["ok"]); self.assertEqual(bg["process"].poll() in (None, 0), True)
                bg["process"].terminate()


if __name__ == "__main__":
    unittest.main()
