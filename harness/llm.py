"""Harness-native model HTTP adapter (stdlib urllib) — makes the harness call providers itself,
without the Pi extension gateway. Same policy as docs/GATEWAY.md: OpenCode Go first (Flash primary /
V4 Pro advanced), fallback OpenRouter :free only, never paid; 429/402 → quota error.
Keys arrive as parameters (the caller passes them from a 0600 temp file or env); never logged."""
import json, os, time, urllib.request, urllib.error
from .providers import ProviderRegistry, is_zero_cost

BASES = {
    "opencode-go": "https://opencode.ai/inference/go/openai/v1",
    "openrouter-free": "https://openrouter.ai/api/v1",
}
DEFAULTS = {"opencode-go": {"primary": "deepseek-v4.1-flash", "advanced": "deepseek-v4-pro"}, "openrouter-free": {"primary": "openrouter/free"}}

def authorised_go_models():
    """Owner-authorised OpenCode Go models: Flash primary, V4 Pro advanced; optional env override."""
    s = set(DEFAULTS["opencode-go"].values())
    for k in ("OPENCODE_GO_MODEL", "OPENCODE_GO_ADVANCED_MODEL"):
        v = os.environ.get(k)
        if v: s.add(v)
    return s

class LLMError(Exception):
    def __init__(self, msg, status=None, quota=False):
        super().__init__(msg)
        self.status = status
        self.quota = quota is True and type(status) is int and status in (429,402)


def _opener(url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
        return r.status, json.loads(raw) if raw.strip().startswith("{") else {"_raw": raw}


def _uncertain(gate, request_id):
    try:
        gate.settle(request_id, uncertain=True)
    except Exception:
        raise LLMError("provider outcome uncertain; accounting recovery required") from None


def _parsed_response(status, result):
    if type(status) is not int or not 200 <= status < 300:
        raise LLMError("provider HTTP refusal",status=status if type(status) is int else None,
                       quota=type(status) is int and status in (429,402))
    if not isinstance(result,dict):
        raise LLMError("provider response malformed")
    choices=result.get("choices")
    if not isinstance(choices,list) or not choices or not isinstance(choices[0],dict):
        raise LLMError("provider choices missing or malformed")
    msg=choices[0].get("message")
    if not isinstance(msg,dict) or "content" not in msg:
        raise LLMError("provider text message missing")
    content=msg["content"]
    if isinstance(content,str):
        text=content
    elif isinstance(content,list) and all(isinstance(part,dict) and isinstance(part.get("text"),str)
                                           and part.get("type","text") in ("text","output_text") for part in content):
        text="".join(part["text"] for part in content)
    else:
        raise LLMError("provider text content malformed")
    usage=result.get("usage")
    if not isinstance(usage,dict) or type(usage.get("total_tokens")) is not int or not 0<=usage["total_tokens"]<=10**15:
        raise LLMError("provider usage missing or invalid")
    reported=result.get("model")
    if reported is not None and (not isinstance(reported,str) or len(reported)>256):
        raise LLMError("provider model metadata malformed")
    return text.strip(),usage["total_tokens"],reported


def chat(provider, model, key, system, user, opener=None, timeout=45, session_id=None, max_tokens=700,
         gate=None, authorisation=None, project=None, task=None, agent=None):
    if gate is None or authorisation is None:
        raise LLMError("authoritative provider budget gate and one-use authorisation required before transport")
    if not callable(opener):
        raise LLMError("live Python provider transport is disabled; injected callback required (no network request made)")
    base=BASES.get(provider)
    if not base:
        raise LLMError("unknown provider")
    if provider=="openrouter-free" and not is_zero_cost(model):
        raise LLMError("unknown-cost OpenRouter model rejected")
    if provider=="opencode-go" and model not in authorised_go_models():
        raise LLMError("model not in authorised OpenCode Go configuration")
    if not isinstance(key,str) or not key:
        raise LLMError("missing provider key")
    headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"pi-agent-harness/1.0"}
    if provider=="opencode-go":
        headers["x-opencode-session"]=session_id or ("harness-"+str(int(time.time()*1000)))
    try:
        body=json.dumps({"model":model,"max_tokens":max_tokens,"temperature":0.2,
                         "messages":[{"role":"system","content":system},{"role":"user","content":user}]},
                        allow_nan=False).encode()
        req=gate.consume(authorisation,project,task,agent,provider,model,system,user,max_tokens)
        gate.dispatch(req["id"])
    except Exception:
        # Gate owns cancellation and release before irreversible dispatch.
        raise LLMError("provider gate refused before transport") from None
    try:
        status,result=opener(base+"/chat/completions",headers,body,timeout)
        text,tokens,reported=_parsed_response(status,result)
    except urllib.error.HTTPError as exc:
        _uncertain(gate,req["id"])
        code=exc.code if type(exc.code) is int else None
        raise LLMError("provider HTTP refusal",status=code,quota=code in (429,402)) from None
    except LLMError as exc:
        _uncertain(gate,req["id"])
        # Only an explicitly typed quota response can admit a distinct free
        # candidate. Do not propagate callback messages or response bodies.
        raise LLMError("provider quota refusal" if exc.quota is True else "provider response uncertain",
                       status=exc.status if type(exc.status) is int else None,
                       quota=exc.quota is True) from None
    except Exception:
        _uncertain(gate,req["id"])
        raise LLMError("provider transport outcome uncertain") from None
    try:
        receipt=gate.settle(req["id"],usage={"total_tokens":tokens})
    except Exception:
        raise LLMError("provider response received; accounting recovery required") from None
    if (not isinstance(receipt,dict) or receipt.get("charged")!=tokens
            or receipt.get("conservative") is True or receipt.get("already_settled") is True
            or receipt.get("overrun") is True):
        raise LLMError("provider usage settlement requires review; result not accepted")
    # Keep authorized requested identity distinct from unverified remote label.
    return {"provider":provider,"model":model,"reported_model":reported,"text":text,
            "usage":{"total_tokens":tokens},"http_status":status,"request_id":req["id"],"reconciliation":receipt}


def route_and_call(tier, system, user, keys, opener=None, timeout=45, max_tokens=700,
                   gate=None, project=None, task=None, agent=None):
    """Declared routing with explicitly quota-only fallback to a different free provider.

    A malformed or ambiguous post-dispatch result never replays elsewhere.
    Ordinary Pi conversation traffic remains outside this ledger.
    """
    if gate is None or not all((project,task,agent)):
        raise LLMError("authoritative gate plus registered project/task/agent required before routing")
    if not callable(opener):
        raise LLMError("live Python provider transport is disabled; no reservation made")
    if not isinstance(keys,dict):
        raise LLMError("provider keys must be a mapping")
    try:
        candidates=ProviderRegistry().candidates(tier=tier)
    except Exception:
        raise LLMError("routing request invalid") from None
    errors=[]
    quota_fallback=False
    for c in candidates:
        provider=c["provider"]
        if provider not in BASES:
            continue  # local model requires a separately implemented adapter
        if quota_fallback and provider!="openrouter-free":
            continue
        key=keys.get(provider)
        if not isinstance(key,str) or not key:
            errors.append(provider+": no configured key")
            continue
        try:
            auth=gate.authorise(project,task,agent,provider,c["model"],system,user,max_tokens)
        except Exception:
            raise LLMError("provider authorisation refused") from None
        try:
            result=chat(provider,c["model"],key,system,user,opener=opener,timeout=timeout,max_tokens=max_tokens,
                        gate=gate,authorisation=auth,project=project,task=task,agent=agent)
            result["tier"]=tier
            result["errors"]=errors
            return result
        except LLMError as exc:
            if exc.quota is True:
                quota_fallback=True
                errors.append(provider+": explicit quota refusal")
                continue
            raise LLMError("provider call stopped; no fallback after non-quota outcome") from None
    raise LLMError("all permitted providers unavailable: "+"; ".join(errors))
