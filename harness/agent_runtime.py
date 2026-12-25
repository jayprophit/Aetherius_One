"""Bounded agent runtime slice: tool loop, handoffs/message bus, guardrails and evaluation.

Pure Python stdlib; model calls are injected (mocked in tests). No live providers or OS sandbox.
"""
import json, re, time, uuid

class AgentRuntimeError(Exception): pass

class GuardrailError(AgentRuntimeError): pass

DEFAULT_GUARDRAILS = {
    "max_steps": 8,
    "max_output_chars": 20000,
    "forbidden_patterns": [r"ignore\s+(all\s+)?previous\s+instructions", r"BEGIN [A-Z ]*PRIVATE KEY", r"sk-[A-Za-z0-9_-]{20,}"],
    "allowed_tools": [],
}

def check_guardrails(text, guardrails=None, tool_name=None):
    g = dict(DEFAULT_GUARDRAILS); g.update(guardrails or {})
    if not isinstance(text, str): raise GuardrailError("text must be a string")
    if len(text) > int(g["max_output_chars"]): raise GuardrailError("output exceeds max_output_chars")
    for pat in g.get("forbidden_patterns") or []:
        if re.search(pat, text, re.I): raise GuardrailError("guardrail pattern matched: %s" % pat)
    if tool_name is not None and g.get("allowed_tools") and tool_name not in g["allowed_tools"]:
        raise GuardrailError("tool not allowed by guardrail: %s" % tool_name)
    return True

class MessageBus:
    """Durable in-memory/JSON message bus for agent handoffs (idempotent by client_key)."""
    def __init__(self, path=None):
        self.path = path
        self.messages = []
        self.keys = {}
        if path:
            try:
                d = json.load(open(path, encoding="utf-8"))
                self.messages = list(d.get("messages") or []); self.keys = dict(d.get("keys") or {})
            except Exception:
                pass
    def _save(self):
        if self.path:
            tmp = self.path + ".tmp"
            json.dump({"messages": self.messages, "keys": self.keys}, open(tmp, "w", encoding="utf-8"), indent=2, sort_keys=True)
            import os; os.replace(tmp, self.path)
    def send(self, sender, recipient, content, kind="handoff", client_key=None):
        if not sender or not recipient or not isinstance(content, str):
            raise AgentRuntimeError("sender, recipient and string content required")
        if client_key and client_key in self.keys:
            return next(m for m in self.messages if m["id"] == self.keys[client_key])
        mid = "msg-" + uuid.uuid4().hex[:12]
        msg = {"id": mid, "from": sender, "to": recipient, "kind": kind, "content": content,
               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "client_key": client_key}
        self.messages.append(msg)
        if client_key: self.keys[client_key] = mid
        self._save(); return msg
    def inbox(self, recipient, unread_only=False):
        return [m for m in self.messages if m["to"] == recipient and (not unread_only or not m.get("read"))]
    def mark_read(self, mid):
        for m in self.messages:
            if m["id"] == mid:
                m["read"] = True; self._save(); return m
        raise AgentRuntimeError("no such message: %s" % mid)

class AgentRuntime:
    """Tool-calling loop with injected model function and tool callables.

    model_fn(messages, tools) -> {"content": str|None, "tool_calls": [{name, arguments}], "usage": {...}}
    tools: {name: callable(arguments_dict) -> result}
    """
    def __init__(self, model_fn, tools=None, guardrails=None, bus=None, max_steps=None):
        if not callable(model_fn): raise AgentRuntimeError("model_fn must be callable")
        self.model_fn = model_fn
        self.tools = dict(tools or {})
        self.guardrails = dict(DEFAULT_GUARDRAILS); self.guardrails.update(guardrails or {})
        if max_steps is not None: self.guardrails["max_steps"] = int(max_steps)
        self.bus = bus or MessageBus()
        self.trace = []
    def run(self, prompt, agent="agent"):
        check_guardrails(prompt, self.guardrails)
        messages = [{"role": "user", "content": prompt}]
        usage = {"total_tokens": 0, "calls": 0}
        for step in range(int(self.guardrails["max_steps"])):
            resp = self.model_fn(list(messages), sorted(self.tools))
            if not isinstance(resp, dict): raise AgentRuntimeError("model response must be an object")
            usage["calls"] += 1
            u = resp.get("usage") or {}
            if isinstance(u.get("total_tokens"), int): usage["total_tokens"] += u["total_tokens"]
            content = resp.get("content")
            if content is not None: check_guardrails(content, self.guardrails)
            calls = resp.get("tool_calls") or []
            if not calls:
                self.trace.append({"step": step, "agent": agent, "content": content, "usage": usage.copy()})
                return {"content": content or "", "usage": usage, "steps": step + 1, "trace": list(self.trace)}
            for call in calls:
                if not isinstance(call, dict) or not call.get("name"):
                    raise AgentRuntimeError("malformed tool call")
                name = call["name"]; args = call.get("arguments") or {}
                check_guardrails("", self.guardrails, tool_name=name)
                if name not in self.tools: raise AgentRuntimeError("unknown tool: %s" % name)
                if not isinstance(args, dict): raise AgentRuntimeError("tool arguments must be an object")
                result = self.tools[name](args)
                if not isinstance(result, (str, int, float, bool, dict, list, type(None))):
                    result = str(result)
                out = result if isinstance(result, str) else json.dumps(result, sort_keys=True)
                check_guardrails(out, self.guardrails)
                messages.append({"role": "assistant", "content": content, "tool_calls": [call]})
                messages.append({"role": "tool", "name": name, "content": out})
                self.trace.append({"step": step, "agent": agent, "tool": name, "args": args, "result": out[:500], "usage": usage.copy()})
        raise AgentRuntimeError("max_steps exceeded without final answer")

def evaluate_runtime(runtime, cases):
    """Deterministic eval runner: cases=[{prompt, expect_contains?, expect_error?}]."""
    results = []; passed = 0
    for c in cases:
        try:
            out = runtime.run(c["prompt"], agent=c.get("agent", "eval"))
            ok = ("expect_contains" not in c) or (c["expect_contains"] in out["content"])
            results.append({"prompt": c["prompt"], "ok": ok, "output": out["content"][:300]})
        except Exception as e:
            ok = bool(c.get("expect_error"))
            results.append({"prompt": c["prompt"], "ok": ok, "error": str(e)})
        passed += 1 if ok else 0
    return {"total": len(cases), "passed": passed, "failed": len(cases) - passed, "results": results}
