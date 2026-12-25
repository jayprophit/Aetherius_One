import os, tempfile, unittest

from harness import projects, provider_gate
from harness.provider_gate import ProviderGateError, payload_digest, reservation_estimate
from harness.tasks import TaskBoard


class TestProviderReservationBound(unittest.TestCase):
    def test_historical_2244_reservation_would_now_cover_3283_tokens(self):
        # Frozen historical overrun fixture: request reserved ~2,244 tokens, provider reported 3,283.
        max_output = 512
        user = "x" * 3329  # old char/2 heuristic produced 2,244 total
        old_input = ((len("system") + len(user) + 1) // 2) + 64
        self.assertEqual(old_input + max_output, 2244)
        bound = reservation_estimate("system", user, max_output)
        self.assertGreater(bound["estimate"], 3283)
        self.assertGreater(bound["input_bound"], len(user))
        self.assertEqual(bound["output_allowance"], max_output)

    def test_unicode_uses_utf8_bytes_not_character_count(self):
        # One character can require four UTF-8 bytes; old len()/2 under-reserved badly.
        payload = "\U0001f600" * 30
        bound = reservation_estimate("s", payload, 64)
        self.assertGreaterEqual(bound["serialized_bytes"], len(payload.encode("utf-8")))
        self.assertGreater(bound["input_bound"], 120)

    def test_tools_schemas_are_included_and_invalid_requests_fail_closed(self):
        tools = [{"type": "function", "function": {"name": "tool_%d" % i,
                  "parameters": {"type": "object", "properties": {"x": {"type": "string"}}}}}
                 for i in range(20)]
        without = reservation_estimate("s", "u", 64)
        with_tools = reservation_estimate("s", "u", 64, tools=tools)
        self.assertGreater(with_tools["estimate"], without["estimate"])
        self.assertEqual(with_tools["tool_count"], 20)
        for bad in ((None, "u", 64), ("s", 3, 64), ("s", "u", 0), ("s", "u", True), ("s", "u", 64, {})):
            with self.assertRaises(ProviderGateError):
                reservation_estimate(*bad)

    def test_reserved_bound_is_recorded_bound_to_request_and_mutation_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            st = os.path.join(td, "state"); os.makedirs(st)
            projects.ProjectRegistry(st).register({"id": "PROJ-ACC", "name": "acc",
                "access_mode": "local-synthetic", "pending_verification": False})
            task = TaskBoard(st).create("accounting task")
            gate = provider_gate.ProviderGate(st, owner_key="k")
            tools = [{"type": "function", "function": {"name": "get", "parameters": {}}}]
            auth = gate.authorise("PROJ-ACC", task["id"], "agent", "opencode-go",
                                  "deepseek-v4.1-flash", "sys", "u", max_output=100,
                                  ttl=60, tools=tools)
            bound = reservation_estimate("sys", "u", 100, tools=tools)
            d = gate.budget.exec_store.read()
            rec = d["provider_requests"]["requests"][auth["request_id"]]
            rr = d["budgets"]["reservations"][auth["reservation_id"]]
            self.assertEqual(rec["reservation_bound"], bound)
            self.assertEqual(rr["estimate"], bound["estimate"])
            self.assertEqual(rec["payload_digest"], payload_digest("sys", "u", 100, tools=tools))
            # Mutation of content, output bound, or tool schema after reservation is rejected.
            with self.assertRaises(ProviderGateError):
                gate.consume(auth, "PROJ-ACC", task["id"], "agent", "opencode-go",
                             "deepseek-v4.1-flash", "sys", "changed", 100, tools=tools)
            with self.assertRaises(ProviderGateError):
                gate.consume(auth, "PROJ-ACC", task["id"], "agent", "opencode-go",
                             "deepseek-v4.1-flash", "sys", "u", 101, tools=tools)
            with self.assertRaises(ProviderGateError):
                gate.consume(auth, "PROJ-ACC", task["id"], "agent", "opencode-go",
                             "deepseek-v4.1-flash", "sys", "u", 100, tools=[])
            ok = gate.consume(auth, "PROJ-ACC", task["id"], "agent", "opencode-go",
                              "deepseek-v4.1-flash", "sys", "u", 100, tools=tools)
            self.assertEqual(ok["id"], auth["request_id"])


if __name__ == "__main__":
    unittest.main()

class TestStrictProviderRequestSerialization(unittest.TestCase):
    def test_nonfinite_nested_values_and_unknown_fields_fail_closed(self):
        bad_tools = [{"type": "function", "function": {"name": "x", "parameters": {"v": float("nan")}}}]
        with self.assertRaises(ProviderGateError):
            reservation_estimate("s", "u", 64, tools=bad_tools)
        with self.assertRaises(ProviderGateError):
            reservation_estimate("s", "u", 64, request_options={"mystery": {"x": float("inf")}})
        with self.assertRaises(ProviderGateError):
            reservation_estimate("s", "u", 64, tools=[{"type": "not_function", "name": "x"}])
        with self.assertRaises(ProviderGateError):
            reservation_estimate("s", "u", 64, tools="not-a-list")

    def test_supported_provider_options_are_bound_and_mutation_rejected(self):
        opts = {"reasoning": {"effort": "low"}, "response_format": {"type": "json_object"}}
        b = reservation_estimate("s", "u", 64, request_options=opts)
        self.assertGreater(b["estimate"], reservation_estimate("s", "u", 64)["estimate"])
        d = payload_digest("s", "u", 64, request_options=opts)
        self.assertNotEqual(d, payload_digest("s", "u", 64, request_options={"reasoning": {"effort": "high"}}))
