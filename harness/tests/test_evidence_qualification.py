import os
import sys
import tempfile
import textwrap
import unittest
import uuid
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import test_evidence as te

FIXTURE = textwrap.dedent('''
    import unittest, warnings
    class T(unittest.TestCase):
        def test_pass(self): pass
        def test_fail(self): self.assertEqual(1, 2)
        def test_error(self): raise RuntimeError("boom")
        def test_skip(self): self.skipTest("skipme")
        @unittest.expectedFailure
        def test_xfail(self): self.assertEqual(1, 2)
        @unittest.expectedFailure
        def test_xpass(self): pass
        def test_sub(self):
            with self.subTest(a=1): self.assertTrue(True)
            with self.subTest(a=2): self.assertEqual(1, 2)
        def test_warn(self):
            warnings.warn("w", UserWarning); self.assertTrue(True)
    class F(unittest.TestCase):
        @classmethod
        def setUpClass(cls): raise RuntimeError("fixture boom")
        def test_x(self): pass
''')


class Dup(unittest.TestCase):
    def test_same(self):
        pass


class TestEvidenceAdapterQualification(unittest.TestCase):
    def _run_fixture(self):
        td = tempfile.TemporaryDirectory(prefix="qual-")
        self.addCleanup(td.cleanup)
        mod = "test_fixture_" + uuid.uuid4().hex[:8]
        path = os.path.join(td.name, mod + ".py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(FIXTURE)
        before_path = list(sys.path)
        try:
            doc, native_ok = te.collect(td.name, "test_*.py")
        finally:
            sys.path[:] = before_path
            sys.modules.pop(mod, None)
            import importlib
            importlib.invalidate_caches()
        return doc, native_ok

    def _by(self, doc):
        return {r["id"].split(".")[-1]: r for r in doc["tests"]}

    def test_outcomes_are_recorded_accurately(self):
        doc, native_ok = self._run_fixture()
        self.assertFalse(native_ok)
        b = self._by(doc)
        self.assertEqual(b["test_pass"]["outcome"], "pass")
        self.assertEqual(b["test_fail"]["outcome"], "failure")
        self.assertIn("AssertionError", b["test_fail"]["detail"])
        self.assertEqual(b["test_error"]["outcome"], "error")
        self.assertIn("RuntimeError", b["test_error"]["detail"])
        self.assertEqual(b["test_skip"]["outcome"], "skip")
        self.assertEqual(b["test_xfail"]["outcome"], "expected_failure")
        self.assertIn("AssertionError", b["test_xfail"]["detail"])
        self.assertEqual(b["test_xpass"]["outcome"], "unexpected_success")
        self.assertEqual(b["test_sub"]["outcome"], "failure")
        self.assertEqual([s["outcome"] for s in b["test_sub"]["subtests"]], ["pass", "failure"])
        self.assertGreaterEqual(b["test_warn"]["warnings"], 1)

    def test_fixture_error_is_separate_from_unexecuted_test(self):
        doc, native_ok = self._run_fixture()
        self.assertFalse(native_ok)
        errs = [r for r in doc["tests"] if r.get("error_kind") == "fixture_error"]
        self.assertEqual(len(errs), 1)
        self.assertEqual(errs[0]["outcome"], "error")
        self.assertIn("setUpClass", errs[0]["id"])
        self.assertTrue(any(u.endswith(".F.test_x") for u in doc["discovery"]["unexecuted"]))
        self.assertIn("unexecuted", ";".join(te.validate(doc, native_ok)))

    def test_validation_does_not_hide_native_failure(self):
        doc, native_ok = self._run_fixture()
        errs = te.validate(doc, native_ok)
        self.assertTrue(len(errs) > 0)
        self.assertFalse(native_ok)

    def test_empty_discovery_fails_closed(self):
        td = tempfile.TemporaryDirectory(prefix="qual-empty-")
        self.addCleanup(td.cleanup)
        doc, native_ok = te.collect(td.name, "test_*.py")
        self.assertEqual(doc["discovery"]["discovered"], 0)
        self.assertIn("empty discovery", te.validate(doc, native_ok))

    def test_duplicate_identity_detected(self):
        pair = unittest.TestSuite([Dup("test_same"), Dup("test_same")])
        with mock.patch.object(te.unittest.TestLoader, "discover", return_value=pair):
            doc, native_ok = te.collect("unused", "test_*.py")
        self.assertEqual(len(doc["discovery"]["duplicate_ids"]), 1)
        errs = te.validate(doc, native_ok)
        self.assertIn("duplicate ids", ";".join(errs))
        self.assertIn("executed", ";".join(errs))


if __name__ == "__main__":
    unittest.main()
