"""OpenRouter free-model transport behind ProviderGate (live calls disabled by default).

Verified 2026-12-21 from https://openrouter.ai/api/v1/models: google/gemma-4-26b-a4b-it:free
has prompt/completion pricing "0". Live HTTP requires an injected http_post callback; tests use
a mocked transport. No API key is ever logged or returned.
"""
import json, urllib.request
from .provider_gate import ProviderGateError
from . import provider_stream

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "google/gemma-4-26b-a4b-it:free"
PROVIDER = "openrouter-free"

class OpenRouterError(Exception): pass

def build_request(model, system, user, max_tokens=64):
    if model != MODEL: raise OpenRouterError("model not allowlisted for zero-cost acceptance: %s" % model)
    if not isinstance(max_tokens, int) or max_tokens <= 0 or max_tokens > 256: raise OpenRouterError("max_tokens must be 1..256")
    return {"model": model, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False}

def urllib_post(url, headers, body, timeout=30):
    """Live HTTPS POST; only used when explicitly called by an approved live acceptance run."""
    if url != ENDPOINT: raise OpenRouterError("endpoint not allowlisted")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(500_000)
    except Exception as e:
        status = getattr(e, "code", None)
        if status is not None:
            try: raw = e.read(500_000)
            except Exception: raw = b""
            return status, raw
        raise

def parse_response(raw):
    if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
    try: d = json.loads(raw)
    except Exception as e: raise OpenRouterError("invalid JSON response: %s" % e)
    if not isinstance(d, dict): raise OpenRouterError("response must be object")
    choices = d.get("choices") or []
    text = ""
    if choices:
        msg = (choices[0] or {}).get("message") or {}
        text = msg.get("content") or ""
    usage = d.get("usage") or {}
    tokens = usage.get("total_tokens")
    if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0: tokens = 0
    return {"text": text, "usage": {"total_tokens": tokens, "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")},
            "tool_calls": ((choices[0] or {}).get("message") or {}).get("tool_calls") or [] if choices else []}

def call_with_gate(gate, auth, *, project, task, agent, system, user, max_tokens=64, api_key="",
                   http_post=None, timeout=30, max_tokens_budget=256):
    if not callable(http_post): raise OpenRouterError("http_post callback required; live transport not enabled")
    if not api_key: raise OpenRouterError("credential reference unavailable")
    req = build_request(MODEL, system, user, max_tokens=max_tokens)
    def transport(reqid):
        headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json", "Accept": "application/json",
                   "HTTP-Referer": "https://github.com/jayprophit/Aetherius_One", "X-Title": "Aetherius ONE"}
        status, raw = http_post(ENDPOINT, headers, json.dumps(req, sort_keys=True).encode("utf-8"), timeout)
        if not (200 <= int(status) < 300):
            raise OpenRouterError("OpenRouter HTTP %s" % status)
        parsed = parse_response(raw)
        yield {"text": parsed["text"], "done": True, "usage": parsed["usage"], "tool_calls": parsed["tool_calls"]}
    out = provider_stream.run_gated_stream(gate, auth, project=project, task=task, agent=agent,
                                           provider=PROVIDER, model=MODEL, system=system, user=user,
                                           max_output=max_tokens, transport=transport,
                                           max_output_chars=20000, max_tokens=max_tokens_budget)
    return out
