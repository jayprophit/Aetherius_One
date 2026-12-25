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
    def __init__(self, msg, status=None, quota=False): super().__init__(msg); self.status = status; self.quota = quota

def _opener(url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
        return r.status, json.loads(raw) if raw.strip().startswith("{") else {"_raw": raw}

def chat(provider, model, key, system, user, opener=None, timeout=45, session_id=None, max_tokens=700,
         gate=None, authorisation=None, project=None, task=None, agent=None):
    if gate is None or authorisation is None:
        raise LLMError("authoritative provider budget gate and one-use authorisation required before transport")
    if opener is None:
        raise LLMError("live Python provider transport is disabled until the authorised live-testing milestone (no network request made)")
    opener = opener or _opener
    base = BASES.get(provider)
    if not base: raise LLMError("unknown provider %s" % provider)
    if provider == "openrouter-free" and not is_zero_cost(model):
        raise LLMError("unknown-cost OpenRouter model rejected: %s (use openrouter/free or an id ending ':free')" % model)
    if provider == "opencode-go" and model not in authorised_go_models():
        raise LLMError("model %s is not in the authorised OpenCode Go configuration (Flash / V4 Pro)" % model)
    if not key: raise LLMError("missing key for %s" % provider)
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if provider == "opencode-go":
        headers["x-opencode-session"] = session_id or ("harness-" + str(int(time.time() * 1000)))
        headers["User-Agent"] = "pi-agent-harness/1.0"
    else:
        headers["User-Agent"] = "pi-agent-harness/1.0"
    body = json.dumps({"model": model, "max_tokens": max_tokens, "temperature": 0.2,
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    # Consume the exact bound authorisation before transport. Fabricated/mismatched/replayed auth never reaches opener.
    try:
        req = gate.consume(authorisation, project, task, agent, provider, model, system, user, max_tokens)
    except Exception as e:
        raise LLMError("provider gate refused request: %s" % e)
    try:
        try: gate.dispatch(req["id"])
        except Exception as e: raise LLMError("provider gate refused dispatch: %s" % e)
        status, j = opener(base + "/chat/completions", headers, body, timeout)
    except urllib.error.HTTPError as e:
        try: gate.settle(req["id"], uncertain=True)
        except Exception: pass
        txt = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
        raise LLMError("%s HTTP %s: %s" % (provider, e.code, txt), status=e.code, quota=e.code in (429, 402))
    except Exception as e:
        try: gate.settle(req["id"], uncertain=True)
        except Exception: pass
        raise LLMError("%s error: %s" % (provider, str(e)[:200]))
    ch = (j.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    content = msg.get("content")
    text = content if isinstance(content, str) else "".join(p.get("text", "") for p in (content or []))
    rec = gate.settle(req["id"], usage=j.get("usage") or {})
    return {"provider": provider, "model": j.get("model") or model, "text": (text or "").strip(), "usage": j.get("usage") or {}, "http_status": int(status), "request_id": req["id"], "reconciliation": rec}

def route_and_call(tier, system, user, keys, opener=None, timeout=45, max_tokens=700,
                   gate=None, project=None, task=None, agent=None):
    """Budget-gated free-only routing. Ordinary Pi conversation traffic is outside this Aetherius ledger."""
    if gate is None or not all((project, task, agent)):
        raise LLMError("authoritative gate plus registered project/task/agent required before routing")
    reg = ProviderRegistry()
    cands = reg.candidates(tier=tier, now=0)
    errors = []
    for c in cands:
        p = c["provider"]
        if p == "openrouter-free" and not is_zero_cost(c["model"]):
            errors.append("%s/%s: rejected unknown-cost model" % (p, c["model"])); continue
        if p == "opencode-go" and c["model"] not in authorised_go_models():
            errors.append("%s/%s: rejected unauthorised Go model" % (p, c["model"])); continue
        key = keys.get(p, "")
        if not key: errors.append("%s: no key" % p); continue
        try:
            auth = gate.authorise(project, task, agent, p, c["model"], system, user, max_tokens)
            r = chat(p, c["model"], key, system, user, opener=opener, timeout=timeout, max_tokens=max_tokens,
                     gate=gate, authorisation=auth, project=project, task=task, agent=agent)
            r["tier"] = tier; r["errors"] = errors
            return r
        except LLMError as e:
            errors.append("%s/%s: %s" % (p, c["model"], str(e)[:120]))
            if getattr(e, "quota", False):
                continue  # next candidate in ordered free-only list
    raise LLMError("all permitted providers failed: " + "; ".join(errors))
