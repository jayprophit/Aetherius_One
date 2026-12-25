"""Provider streaming event contracts under budget governance (no live transport).

Parses SSE/JSONL chunks, enforces max output/token budget and settles usage through an injected
settler callback. Live provider calls remain disabled by owner policy.
"""
import json

class StreamError(Exception): pass

def parse_sse(lines):
    """Yield data payload strings from SSE lines (supports multi-line data, ignores comments)."""
    buf = []
    for raw in lines:
        line = raw.rstrip("\r\n")
        if line == "":
            if buf: yield "\n".join(buf); buf = []
            continue
        if line.startswith(":"): continue
        if line.startswith("data:"):
            buf.append(line[5:].lstrip(" "))
    if buf: yield "\n".join(buf)

def parse_jsonl(lines):
    for raw in lines:
        s = raw.strip()
        if not s: continue
        try: yield json.loads(s)
        except Exception as e: raise StreamError("invalid JSONL chunk: %s" % e)

class BudgetedStream:
    def __init__(self, max_output_chars=20000, max_tokens=2000, on_settle=None):
        self.max_output_chars = int(max_output_chars); self.max_tokens = int(max_tokens)
        self.on_settle = on_settle; self.chars = 0; self.tokens = 0; self.events = []; self.settled = False
    def consume(self, chunk):
        if self.settled: raise StreamError("stream already settled")
        if isinstance(chunk, str):
            try: obj = json.loads(chunk)
            except Exception: obj = {"text": chunk}
        elif isinstance(chunk, dict): obj = chunk
        else: raise StreamError("chunk must be str or dict")
        text = obj.get("text") or (obj.get("choices", [{}])[0].get("delta", {}) or {}).get("content") or ""
        self.chars += len(text)
        if self.chars > self.max_output_chars: raise StreamError("stream exceeds max_output_chars")
        usage = obj.get("usage") or {}
        if isinstance(usage.get("total_tokens"), int):
            self.tokens = max(self.tokens, int(usage["total_tokens"]))
            if self.tokens > self.max_tokens: raise StreamError("stream exceeds max_tokens")
        ev = {"text": text, "done": bool(obj.get("done")), "usage": usage}
        self.events.append(ev)
        if ev["done"]:
            return self.finish(usage)
        return ev
    def finish(self, usage=None):
        if self.settled: return {"settled": True, "already": True}
        if usage is not None: self.tokens = max(self.tokens, int(usage.get("total_tokens", self.tokens) or 0))
        settlement = self.on_settle({"total_tokens": self.tokens, "chars": self.chars}) if callable(self.on_settle) else {"total_tokens": self.tokens}
        self.settled = True
        return {"settled": True, "usage": {"total_tokens": self.tokens, "chars": self.chars}, "settlement": settlement}
