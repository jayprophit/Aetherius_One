"""God's Eye — LIVE public data collection (real network calls, no simulated values).
Collects from public unauthenticated endpoints with short timeouts; every source records HTTP
status and fetch time; failures are recorded as errors, never replaced with fake data.
Keyed data (OpenCode Go usage meters) is fetched by the extension gateway where the Keychain
secret lives — not here."""
import json
import time
import urllib.request

SOURCES = {
    "opencode_go_models": "https://opencode.ai/inference/go/v1/models",
    "openrouter_models": "https://openrouter.ai/api/v1/models",
    "github_user": "https://api.github.com/users/jayprophit",
}
UA = "pi-agent-gateway/1.0 (live data probe)"


def _default_fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))


def collect(fetcher=None, sources=None, timeout=15):
    fetcher = fetcher or (lambda url: _default_fetch(url, timeout=timeout))
    out = {"schema": "live.sources/v1", "collected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sources": {}}
    for name, url in (sources or SOURCES).items():
        t0 = time.time()
        try:
            status, data = fetcher(url)
            status = int(status)
            rec = {"url": url, "http_status": status, "ms": int((time.time() - t0) * 1000), "ok": 200 <= status < 300}
            if rec["ok"]:
                if name == "opencode_go_models":
                    ids = [m.get("id") for m in (data.get("data") or [])]
                    rec["models"] = len(ids)
                    rec["deepseek"] = [i for i in ids if i and "deepseek" in i]
                elif name == "openrouter_models":
                    ids = [m.get("id") for m in (data.get("data") or [])]
                    rec["models"] = len(ids)
                    rec["free_models"] = len([i for i in ids if i and i.endswith(":free")])
                elif name == "github_user":
                    rec["login"] = data.get("login")
                    rec["public_repos"] = data.get("public_repos")
                    rec["followers"] = data.get("followers")
            out["sources"][name] = rec
        except Exception as e:
            out["sources"][name] = {
                "url": url, "ok": False, "error": str(e)[:200],
                "http_status": getattr(e, "code", None), "ms": int((time.time() - t0) * 1000),
            }
    out["all_ok"] = bool(out["sources"]) and all(s.get("ok") for s in out["sources"].values())
    return out
