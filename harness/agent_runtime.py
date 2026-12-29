"""Bounded agent runtime slice: tool loop, handoffs/message bus, guardrails and evaluation.

Pure Python stdlib; model calls are injected (mocked in tests). No live providers or OS sandbox.
"""
import copy, hashlib, json, math, re, time, uuid

class AgentRuntimeError(Exception): pass

class GuardrailError(AgentRuntimeError): pass

_MANDATORY_PATTERNS = (r"ignore\s+(all\s+)?previous\s+instructions",r"BEGIN [A-Z ]*PRIVATE KEY",r"sk-[A-Za-z0-9_-]{20,}")
_DEFAULT = {"max_steps":8,"max_output_chars":20000,"max_context_chars":200000,
            "max_tool_calls_per_step":8,"max_total_tokens":200000,
            "forbidden_patterns":list(_MANDATORY_PATTERNS),"allowed_tools":[]}
DEFAULT_GUARDRAILS = copy.deepcopy(_DEFAULT)


def _guard_config(guardrails=None):
    if guardrails is None:guardrails={}
    if type(guardrails) is not dict or set(guardrails)-set(_DEFAULT):
        raise GuardrailError("guardrail configuration malformed")
    g=copy.deepcopy(_DEFAULT);g.update(copy.deepcopy(guardrails))
    for key,upper in {"max_steps":128,"max_output_chars":2_000_000,"max_context_chars":4_000_000,
                      "max_tool_calls_per_step":64,"max_total_tokens":1_000_000_000}.items():
        if type(g[key]) is not int or not 1<=g[key]<=upper:
            raise GuardrailError("invalid bounded guardrail: "+key)
    tools=g["allowed_tools"]
    if type(tools) is not list or not all(isinstance(n,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]{0,127}",n) for n in tools) or len(set(tools))!=len(tools):
        raise GuardrailError("allowed tools must be explicit unique names")
    patterns=g["forbidden_patterns"]
    if type(patterns) is not list or len(patterns)>64 or not all(isinstance(x,str) and 0<len(x)<=256 for x in patterns):
        raise GuardrailError("invalid pattern list")
    g["forbidden_patterns"]=list(dict.fromkeys([*_MANDATORY_PATTERNS,*patterns]))
    for pat in g["forbidden_patterns"]:
        try:re.compile(pat,re.I)
        except re.error:raise GuardrailError("invalid guardrail pattern") from None
    return g


def _guard(text,g,tool_name=None):
    if not isinstance(text,str):raise GuardrailError("text must be a string")
    if len(text)>g["max_output_chars"]:raise GuardrailError("text exceeds configured bound")
    for pat in g["forbidden_patterns"]:
        if re.search(pat,text,re.I):raise GuardrailError("guardrail pattern matched")
    if tool_name is not None and tool_name not in g["allowed_tools"]:
        raise GuardrailError("tool not allowed by guardrail")
    return True


def check_guardrails(text,guardrails=None,tool_name=None):
    return _guard(text,_guard_config(guardrails),tool_name)


def _json_text(value):
    def check(v,depth=0):
        if depth>32:raise AgentRuntimeError("JSON nesting exceeds bound")
        if v is None or type(v) in (str,bool,int):return
        if type(v) is float and math.isfinite(v):return
        if type(v) is list:
            for x in v:check(x,depth+1)
            return
        if type(v) is dict and all(type(k) is str for k in v):
            for x in v.values():check(x,depth+1)
            return
        raise AgentRuntimeError("finite typed JSON required")
    check(value)
    try:return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    except (TypeError,ValueError,RecursionError,UnicodeError):
        raise AgentRuntimeError("invalid JSON value") from None


def _hash_text(text):
    try:return hashlib.sha256(text.encode("utf-8")).hexdigest()
    except UnicodeError:raise AgentRuntimeError("invalid text encoding") from None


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
    """Bounded in-process loop over explicitly trusted injected callables.

    Guardrails and run-local messages are logical controls, not an OS sandbox,
    complete prompt-injection defence, model authentication or secret detector.
    """

    def __init__(self,model_fn,tools=None,guardrails=None,bus=None,max_steps=None):
        if not callable(model_fn):raise AgentRuntimeError("model_fn must be callable")
        if tools is None:tools={}
        if type(tools) is not dict or not all(isinstance(n,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]{0,127}",n) and callable(fn) for n,fn in tools.items()):
            raise AgentRuntimeError("tools must be named trusted callables")
        self.model_fn=model_fn
        self._tools=dict(tools)
        config=copy.deepcopy(guardrails) if guardrails is not None else {}
        if type(config) is not dict:raise GuardrailError("guardrail configuration malformed")
        if max_steps is not None:config["max_steps"]=max_steps
        self._guardrails=_guard_config(config)
        self.bus=bus if bus is not None else MessageBus()
        self._trace=[]

    @property
    def trace(self):return copy.deepcopy(self._trace)

    @property
    def tools(self):return dict(self._tools)

    @property
    def guardrails(self):return copy.deepcopy(self._guardrails)

    def run(self,prompt,agent="agent"):
        g=self._guardrails
        _guard(prompt,g)
        if not isinstance(agent,str) or not agent.strip() or len(agent)>128:raise AgentRuntimeError("agent name invalid")
        _guard(agent,g)
        messages=[{"role":"user","content":prompt}]
        usage={"total_tokens":0,"calls":0}
        trace=[]
        self._trace=[]
        exposed=sorted(set(self._tools)&set(g["allowed_tools"]))
        try:
            for step in range(g["max_steps"]):
                if len(_json_text(messages))>g["max_context_chars"]:raise AgentRuntimeError("context exceeds configured bound")
                try:resp=self.model_fn(copy.deepcopy(messages),list(exposed))
                except Exception:raise AgentRuntimeError("model callback failed") from None
                if type(resp) is not dict:raise AgentRuntimeError("model response must be an object")
                u=resp.get("usage")
                if type(u) is not dict or type(u.get("total_tokens")) is not int or u["total_tokens"]<0:
                    raise AgentRuntimeError("model usage missing or invalid")
                usage["calls"]+=1
                usage["total_tokens"]+=u["total_tokens"]
                if usage["total_tokens"]>g["max_total_tokens"]:raise AgentRuntimeError("token bound exceeded")
                content=resp.get("content")
                if content is not None:_guard(content,g)
                calls=resp.get("tool_calls",[])
                if type(calls) is not list or len(calls)>g["max_tool_calls_per_step"]:
                    raise AgentRuntimeError("tool call batch malformed or exceeds bound")
                if not calls:
                    if not isinstance(content,str):raise AgentRuntimeError("final model content missing")
                    trace.append({"step":step,"agent":agent,"content_sha256":_hash_text(content),"usage":dict(usage)})
                    return {"content":content,"usage":dict(usage),"steps":step+1,"trace":copy.deepcopy(trace)}
                # Validate the entire proposed batch before any trusted call.
                prepared=[]
                for call in calls:
                    if type(call) is not dict or set(call)-{"name","arguments"} or not isinstance(call.get("name"),str):
                        raise AgentRuntimeError("malformed tool call")
                    name=call["name"]
                    _guard(name,g,tool_name=name)
                    if name not in self._tools:raise AgentRuntimeError("unknown tool")
                    args=call.get("arguments",{})
                    if type(args) is not dict:raise AgentRuntimeError("tool arguments must be an object")
                    canonical=_json_text(args)
                    _guard(canonical,g)
                    prepared.append((name,copy.deepcopy(args),_hash_text(canonical)))
                for name,args,args_digest in prepared:
                    try:result=self._tools[name](copy.deepcopy(args))
                    except Exception:raise AgentRuntimeError("trusted tool callback failed") from None
                    out=result if isinstance(result,str) else _json_text(result)
                    _guard(out,g)
                    messages.append({"role":"assistant","content":content,"tool_calls":[{"name":name,"arguments":copy.deepcopy(args)}]})
                    messages.append({"role":"tool","name":name,"content":out})
                    trace.append({"step":step,"agent":agent,"tool":name,"arguments_sha256":args_digest,
                                  "result_sha256":_hash_text(out),"usage":dict(usage)})
                    if len(_json_text(messages))>g["max_context_chars"]:raise AgentRuntimeError("context exceeds configured bound")
            raise AgentRuntimeError("max_steps exceeded without final answer")
        finally:
            self._trace=copy.deepcopy(trace)


def evaluate_runtime(runtime,cases):
    """Deterministic local fixture checks; expected-error cases require actual failure."""
    results=[];passed=0
    for c in cases:
        if type(c) is not dict or not isinstance(c.get("prompt"),str) or (
            "expect_error" in c and type(c["expect_error"]) is not bool) or (
            "expect_contains" in c and not isinstance(c["expect_contains"],str)):
            raise AgentRuntimeError("evaluation case malformed")
        digest=_hash_text(c["prompt"])
        expect_error=c.get("expect_error",False)
        try:
            out=runtime.run(c["prompt"],agent=c.get("agent","eval"))
            ok=not expect_error and ("expect_contains" not in c or c["expect_contains"] in out["content"])
            results.append({"prompt_sha256":digest,"ok":ok,"output_sha256":_hash_text(out["content"])})
        except Exception:
            ok=expect_error
            results.append({"prompt_sha256":digest,"ok":ok,"error":"runtime case failed"})
        passed+=int(ok)
    return {"total":len(cases),"passed":passed,"failed":len(cases)-passed,"results":results}
