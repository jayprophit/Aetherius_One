"""Regression controls for local metadata and logical tool authorization."""
import unittest

from harness import capability_registry as cr, sandbox


def descriptor(name="fixture", status="available", **overrides):
    d = {"name": name, "capabilities": ["fixture.cap"],
         "input_schema": {"type": "object"}, "required_permissions": ["fixture.read"],
         "environments": ["fixture.local"], "backend": "fixture",
         "security_classification": "trusted_local", "result_format": "json",
         "evidence_requirements": ["fixture_receipt"], "status": status}
    d.update(overrides)
    return d


class CapabilityPermissionTests(unittest.TestCase):
    def setUp(self):
        self.owner = object()
        self.reg = cr.CapabilityRegistry(registration_authority=self.owner)

    def test_registration_receipt_cannot_change_stored_authority(self):
        original = descriptor()
        result = self.reg.register(original, registrar=self.owner)
        original["required_permissions"].clear()
        result["required_permissions"].clear()
        result["security_classification"] = "read_only_external"
        with self.assertRaises(cr.CapabilityError):
            self.reg.request("fixture", "fixture.local", [])
        with self.assertRaises(cr.CapabilityError):
            self.reg.request("fixture", "fixture.local", ["fixture.read"], untrusted=True)
        self.assertEqual(self.reg.get("fixture")["required_permissions"], ["fixture.read"])

    def test_unregister_requires_registration_authority(self):
        self.reg.register(descriptor(), registrar=self.owner)
        with self.assertRaises(cr.CapabilityError):
            self.reg.unregister("fixture")
        self.assertEqual(self.reg.get("fixture")["name"], "fixture")
        self.reg.unregister("fixture", registrar=self.owner)
        with self.assertRaises(cr.CapabilityError):
            self.reg.get("fixture")

    def test_pending_and_unconfigured_remote_are_not_available(self):
        for status in ("pending", "requires_remote"):
            self.reg.register(descriptor(status, status=status), registrar=self.owner)
            with self.assertRaises(cr.CapabilityError):
                self.reg.request(status, "fixture.local", ["fixture.read"])
        self.assertEqual(self.reg.discover(environment="fixture.local"), [])
        self.assertEqual(len(self.reg.discover(environment="fixture.local", include_unavailable=True)), 2)

    def test_malformed_grants_or_descriptors_fail_closed(self):
        self.reg.register(descriptor(), registrar=self.owner)
        for granted in ("fixture.read", None, [True], [["fixture.read"]]):
            with self.subTest(granted=granted):
                with self.assertRaises(cr.CapabilityError):
                    self.reg.request("fixture", "fixture.local", granted)
        with self.assertRaises(cr.CapabilityError):
            self.reg.request("fixture", "fixture.local", ["fixture.read"], untrusted="yes")
        for change in ({"capabilities": [False]}, {"environments": [None]}, {"status": []},
                       {"security_classification": {}}, {"evidence_requirements": [False]}):
            with self.subTest(change=change):
                with self.assertRaises(cr.CapabilityError):
                    self.reg.register(descriptor("bad", **change), registrar=self.owner)

    def test_valid_request_returns_detached_metadata(self):
        self.reg.register(descriptor(), registrar=self.owner)
        request = self.reg.request("fixture", "fixture.local", ["fixture.read"])
        request["required_permissions"].clear()
        self.assertEqual(self.reg.get("fixture")["required_permissions"], ["fixture.read"])


class LogicalSandboxPermissionTests(unittest.TestCase):
    def test_explicit_empty_permissions_never_default_to_read(self):
        sb = sandbox.ToolSandbox(allowed_permissions=[])
        with self.assertRaises(sandbox.SandboxError):
            sb.register("read", lambda a: 1, ["read_file"])

    def test_revocation_before_dispatch_refuses_callable(self):
        called = []
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        sb.register("read", lambda a: called.append(a), ["read_file"])
        sb.allowed_permissions.clear()
        with self.assertRaises(sandbox.SandboxError):
            sb.call("read")
        self.assertEqual(called, [])

    def test_mutated_registration_or_schema_does_not_change_authority(self):
        called = []
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        schema = {"type": "object", "required": ["path"]}
        d = sb.register("read", lambda a: called.append(a), ["read_file"], schema)
        schema["required"].clear()
        d["input_schema"]["required"].clear()
        with self.assertRaises(sandbox.SandboxError):
            sb.call("read", {})
        self.assertEqual(called, [])
        with self.assertRaises(sandbox.SandboxError):
            sb.register("read", lambda a: "replacement", ["read_file"])

    def test_falsey_invalid_arguments_and_schema_refused(self):
        called = []
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        sb.register("read", lambda a: called.append(a), ["read_file"],
                    {"type": "object", "properties": {"count": {"type": "integer"}},
                     "required": ["count"], "additionalProperties": False})
        for value in ([], False, 0, "", {"count": True}, {"count": "2"}, {"count": 1, "extra": True}):
            with self.subTest(value=value):
                with self.assertRaises(sandbox.SandboxError):
                    sb.call("read", value)
        self.assertFalse(called)
        sb.call("read", {"count": 2})
        self.assertEqual(called, [{"count": 2}])

    def test_bad_schema_and_nonfinite_result_refused(self):
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        for schema in ({"type": "array"}, {"required": "x"}, {"additionalProperties": "no"},
                       {"properties": {"n": {"type": "integer", "minimum": 3}}}):
            with self.subTest(schema=schema):
                with self.assertRaises(sandbox.SandboxError):
                    sb.register("invalid", lambda a: 1, ["read_file"], schema)
        sb.register("nan", lambda a: float("nan"), ["read_file"])
        with self.assertRaises(sandbox.SandboxError):
            sb.call("nan")

    def test_callable_exception_not_exposed_in_audit(self):
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        def bad(_):
            raise RuntimeError("private_fixture_marker")
        sb.register("bad", bad, ["read_file"])
        with self.assertRaises(sandbox.SandboxError) as cm:
            sb.call("bad")
        self.assertNotIn("private_fixture_marker", str(cm.exception))
        self.assertNotIn("private_fixture_marker", str(sb.audit))

    def test_capabilities_remain_explicitly_logical(self):
        sb = sandbox.ToolSandbox()
        self.assertTrue(sb.capabilities()["logical_tool_sandbox"])
        self.assertFalse(sb.capabilities()["os_sandbox"])


if __name__ == "__main__":
    unittest.main()
