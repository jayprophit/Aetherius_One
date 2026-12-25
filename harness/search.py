"""Brave Search API client (official, keyed) + robots.txt helper for lawful crawling.
Key comes ONLY from Keychain secret BRAVE_API_KEY (process.env / env); never logged or printed.
If the key is absent the function returns an honest error. Crawlers must respect robots.txt,
site ToS and rate limits — see second-brain/notes/BRAVE-RESEARCH-MONETISATION.md."""
import json, os, time, urllib.request, urllib.parse, urllib.error

BRAVE_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
UA = "pi-agent-search/1.0"

def _default_opener(url, key, timeout=15):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "X-Subscription-Token": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))

def brave_search(query, count=5, key=None, opener=None, timeout=15):
    key = key if key is not None else os.environ.get("BRAVE_API_KEY", "")
    if not key:
        return {"ok": False, "error": "BRAVE_API_KEY not configured (add it in Settings → Extensions and skills → Secrets or env)", "results": []}
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "empty query", "results": []}
    url = BRAVE_ENDPOINT + "?" + urllib.parse.urlencode({"q": q, "count": max(1, min(int(count), 20))})
    opener = opener or _default_opener
    t0 = time.time()
    try:
        status, data = opener(url, key, timeout=timeout) if opener.__code__.co_argcount >= 3 else opener(url)
        status = int(status)
        items = (((data or {}).get("web") or {}).get("results") or [])[:count]
        out = [{"title": it.get("title"), "url": it.get("url"), "description": it.get("description"), "age": it.get("age")} for it in items]
        return {"ok": 200 <= status < 300, "http_status": status, "query": q, "count": len(out), "results": out,
                "ms": int((time.time() - t0) * 1000), "source": "Brave Search API (official)"}
    except urllib.error.HTTPError as e:
        return {"ok": False, "http_status": e.code, "error": "HTTP %s" % e.code, "results": [], "ms": int((time.time() - t0) * 1000)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200], "results": [], "ms": int((time.time() - t0) * 1000)}

def robots_allowed(base_url, path, ua="*", opener=None, timeout=10):
    """Fetch /robots.txt and check whether `path` is allowed for `ua` (simple prefix rules).
    Returns {"checked": bool, "allowed": bool, "reason": str}. Network error → checked False, allowed False (fail closed)."""
    opener = opener or (lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=timeout))
    from urllib.parse import urlparse
    p = urlparse(base_url)
    robots_url = "%s://%s/robots.txt" % (p.scheme, p.netloc)
    try:
        r = opener(robots_url)
        raw = r.read(100_000) if hasattr(r, "read") else r
        text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    except Exception as e:
        return {"checked": False, "allowed": False, "reason": "robots.txt unavailable: %s" % str(e)[:120]}
    applies = False; allowed = True; matched = ""
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line: continue
        k, v = [x.strip() for x in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            applies = (v == "*" or v.lower() == ua.lower() or v.lower() in ua.lower())
        elif applies and k == "disallow":
            if v and path.startswith(v) and len(v) >= len(matched):
                allowed = False; matched = v
        elif applies and k == "allow":
            if v and path.startswith(v) and len(v) >= len(matched):
                allowed = True; matched = v
    return {"checked": True, "allowed": allowed, "reason": ("matched " + matched) if matched else "no disallow rule matched"}
