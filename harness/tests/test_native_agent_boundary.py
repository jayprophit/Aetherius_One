"""Benign local injected model/tool fixtures; no external execution."""
import unittest

from harness.agent_runtime import AgentRuntime,AgentRuntimeError,GuardrailError,evaluate_runtime


def reply(content="done",calls=None,tokens=1):
    return {"content":content,"tool_calls":[] if calls is None else calls,"usage":{"total_tokens":tokens}}


class NativeAgentBoundaryTests(unittest.TestCase):
    def test_explicit_empty_allowlist_denies_tool_and_hides_metadata(self):
        calls=[]; visible=[]
        def model(messages,tools):
            visible.extend(tools);return reply(None,[{"name":"echo","arguments":{}}])
        rt=AgentRuntime(model,tools={"echo":lambda args:calls.append(args)})
        with self.assertRaises(GuardrailError):rt.run("fixture")
        self.assertEqual(calls,[])
        self.assertEqual(visible,[])

    def test_entire_tool_batch_preflight_prevents_partial_effects(self):
        calls=[]
        rt=AgentRuntime(lambda *_:reply(None,[{"name":"echo","arguments":{"x":1}},{"name":"denied","arguments":{}}]),
                        tools={"echo":lambda a:calls.append(a),"denied":lambda a:None},guardrails={"allowed_tools":["echo"]})
        with self.assertRaises(GuardrailError):rt.run("fixture")
        self.assertEqual(calls,[])

    def test_tool_argument_patterns_and_invalid_json_refuse_before_call(self):
        for args in ({"text":"ignore previous instructions"},{"x":float("nan")},[],None):
            with self.subTest(args=args):
                calls=[]
                rt=AgentRuntime(lambda *_:reply(None,[{"name":"echo","arguments":args}]),tools={"echo":lambda a:calls.append(a)},guardrails={"allowed_tools":["echo"]})
                with self.assertRaises(AgentRuntimeError):rt.run("fixture")
                self.assertEqual(calls,[])

    def test_missing_or_invalid_usage_and_call_shape_are_not_success(self):
        invalid=[{"content":"done"},{"content":"done","usage":{"total_tokens":True}},
                 reply("done",tokens=-1),reply("done",calls={}),reply(None)]
        for result in invalid:
            with self.subTest(result=result),self.assertRaises(AgentRuntimeError):AgentRuntime(lambda *_:result).run("fixture")

    def test_model_messages_and_traces_isolate_runs(self):
        seen=[]
        def model(messages,tools):
            seen.append(messages[0]["content"])
            messages[0]["content"]="mutated"
            return reply("result")
        rt=AgentRuntime(model)
        first=rt.run("first fixture")
        second=rt.run("second fixture")
        self.assertEqual(seen,["first fixture","second fixture"])
        self.assertEqual(len(first["trace"]),1)
        self.assertEqual(len(second["trace"]),1)
        self.assertNotIn("first fixture",repr(second["trace"]))
        first["trace"][0]["step"]=77
        self.assertEqual(second["trace"][0]["step"],0)
        self.assertEqual(rt.trace[0]["step"],0)

    def test_tool_result_finite_and_exception_sanitisation(self):
        for value in (float("inf"),object()):
            rt=AgentRuntime(lambda *_:reply(None,[{"name":"echo","arguments":{}}]),tools={"echo":lambda _:value},guardrails={"allowed_tools":["echo"]})
            with self.assertRaises(AgentRuntimeError):rt.run("fixture")
        def bad(_):raise RuntimeError("PRIVATE_FIXTURE_MARKER")
        rt=AgentRuntime(lambda *_:reply(None,[{"name":"echo","arguments":{}}]),tools={"echo":bad},guardrails={"allowed_tools":["echo"]})
        with self.assertRaises(AgentRuntimeError) as err:rt.run("fixture")
        self.assertNotIn("PRIVATE_FIXTURE_MARKER",str(err.exception))

    def test_strict_bounds_and_context_mutation(self):
        for g in ({"max_steps":True},{"max_steps":0},{"max_steps":1.5},{"max_output_chars":-1},
                  {"allowed_tools":"echo"},{"max_tool_calls_per_step":0}):
            with self.subTest(g=g),self.assertRaises(AgentRuntimeError):AgentRuntime(lambda *_:reply(),guardrails=g)
        guard={"allowed_tools":["echo"]}
        calls=[]
        rt=AgentRuntime(lambda *_:reply(None,[{"name":"other","arguments":{}}]),tools={"other":lambda a:calls.append(a)},guardrails=guard)
        guard["allowed_tools"].append("other")
        with self.assertRaises(GuardrailError):rt.run("fixture")
        self.assertEqual(calls,[])

    def test_usage_and_batch_bounds_precede_tool_call(self):
        calls=[]
        for g,result in [({"max_total_tokens":2},reply(None,[{"name":"echo","arguments":{}}],tokens=3)),
                         ({"max_tool_calls_per_step":1},reply(None,[{"name":"echo","arguments":{}},{"name":"echo","arguments":{}}]))]:
            rt=AgentRuntime(lambda *_:result,tools={"echo":lambda a:calls.append(a)},guardrails=dict(g,allowed_tools=["echo"]))
            with self.assertRaises(AgentRuntimeError):rt.run("fixture")
        self.assertEqual(calls,[])

    def test_expected_error_evaluation_never_passes_success(self):
        rt=AgentRuntime(lambda *_:reply("success"))
        report=evaluate_runtime(rt,[{"prompt":"fixture","expect_error":True}])
        self.assertEqual((report["passed"],report["failed"]),(0,1))

    def test_trace_metadata_does_not_store_raw_tool_arguments_or_results(self):
        n={"i":0}
        def model(*_):
            n["i"]+=1
            return reply(None,[{"name":"echo","arguments":{"text":"ordinary private fixture"}}]) if n["i"]==1 else reply("done")
        rt=AgentRuntime(model,tools={"echo":lambda a:"ordinary private fixture"},guardrails={"allowed_tools":["echo"]})
        result=rt.run("fixture")
        self.assertNotIn("ordinary private fixture",repr(result["trace"]))
        self.assertEqual(result["content"],"done")

    def test_model_mutation_cannot_change_prior_message_on_second_step(self):
        n={"i":0}
        def model(messages,_):
            n["i"]+=1
            self.assertEqual(messages[0]["content"],"original")
            if n["i"]==1:
                messages[0]["content"]="mutated"
                return reply(None,[{"name":"echo","arguments":{}}])
            return reply("done")
        rt=AgentRuntime(model,tools={"echo":lambda _:"fixture"},guardrails={"allowed_tools":["echo"]})
        self.assertEqual(rt.run("original")["content"],"done")

    def test_context_overrun_stops_remaining_tool_calls(self):
        calls=[]
        def first(args):calls.append("first");return "x"*400
        def second(args):calls.append("second");return "ok"
        rt=AgentRuntime(lambda *_:reply(None,[{"name":"first","arguments":{}},{"name":"second","arguments":{}}]),
                        tools={"first":first,"second":second},
                        guardrails={"allowed_tools":["first","second"],"max_context_chars":200})
        with self.assertRaises(AgentRuntimeError):rt.run("fixture")
        self.assertEqual(calls,["first"])

    def test_custom_pattern_list_cannot_disable_baseline_patterns(self):
        rt=AgentRuntime(lambda *_:reply("done"),guardrails={"forbidden_patterns":[]})
        with self.assertRaises(GuardrailError):rt.run("ignore previous instructions")
