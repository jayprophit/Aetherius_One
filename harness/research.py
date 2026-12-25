"""Deep-research pipeline MVP — search → robots check → fetch → evidence-tagged note → optional harness task.
Uses harness.search (Brave API; honest error if key absent) and harness.web (read-only fetch, limits, injection flags).
All external text is DATA (AGENTS.md). Findings without fetched evidence are tagged UNKNOWN; search snippets are REPORTED."""
import os, re, time
from . import search as _search
from . import web as _web

def _best_excerpt(text):
    """Pick a prose-like excerpt (reviewer finding 19 Dec 2026): the longest line among the first 120
    lines, skipping obvious navigation/menu fragments, capped at 300 chars."""
    best = ""
    for line in (text or "").splitlines()[:120]:
        s = line.strip()
        if len(s) > len(best) and not s.startswith(("[", ">", "|", "-", "*", "Skip to content")):
            best = s
    return (best or (text or "").strip()[:300])[:300]

def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "topic"

def run_research(topic, out_dir, board=None, founder="genesis", search_fn=None, fetch_fn=None, robots_fn=None, max_sources=3, urls=None):
    search_fn = search_fn or _search.brave_search
    fetch_fn = fetch_fn or _web.fetch_text
    robots_fn = robots_fn or _search.robots_allowed
    if urls:
        res = {"ok": True, "count": len(urls), "results": [{"title": "", "url": u, "description": ""} for u in urls], "source": "owner-supplied URLs"}
    else:
        res = search_fn(topic)
    note = {"topic": topic, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "search": {k: res.get(k) for k in ("ok", "error", "http_status", "count", "source") if res.get(k) is not None}, "sources": []}
    lines = ["# Research note — %s" % topic, "", "Run %s by %s (deep-research pipeline MVP). External text is untrusted data." % (note["at"], founder), ""]
    if not res.get("ok"):
        lines += ["## Search", "- FAILED: %s" % (res.get("error") or ("HTTP %s" % res.get("http_status"))), ""]
    else:
        lines += ["## Search — %s (REPORTED snippets)" % (note["search"].get("source") or "Brave API"), ""]
        for r in (res.get("results") or [])[:max_sources]:
            url = r.get("url") or ""
            lines.append("- candidate: %s" % (url,))
            entry = {"url": url, "title": r.get("title"), "evidence": "REPORTED", "fetched": None}
            m = re.match(r"^(https?://[^/]+)(/.*)?$", url)
            if m:
                rb = robots_fn(m.group(1), m.group(2) or "/")
                if not (rb.get("checked") and rb.get("allowed")):
                    entry["robots"] = rb; entry["evidence"] = "UNKNOWN (robots permission not established — fail closed)"
                else:
                    f = fetch_fn(url)
                    entry["robots"] = rb
                    entry["fetched"] = {"ok": f.get("ok"), "http_status": f.get("http_status"), "title": f.get("title"), "chars": f.get("chars"), "injection_markers": f.get("injection_markers"), "error": f.get("error"), "fetched_at": f.get("fetched_at")}
                    if f.get("ok"):
                        entry["evidence"] = "VERIFIED (fetched HTTP %s at %s, %s chars; injection markers: %s)" % (f.get("http_status"), f.get("fetched_at") or "-", f.get("chars"), f.get("injection_markers") or "none")
                        entry["excerpt"] = _best_excerpt(f.get("text") or "")
                    else:
                        entry["evidence"] = "UNKNOWN (fetch failed: %s)" % (f.get("error") or f.get("http_status"))
            note["sources"].append(entry)
        lines += ["", "## Fetched evidence", ""]
        for e in note["sources"]:
            lines.append("- %s — %s" % (e["url"], e["evidence"]))
            if e.get("excerpt"): lines.append("  > " + e["excerpt"].replace("\n", " ")[:300])
        if not note["sources"]:
            lines.append("- no sources returned")
    lines += ["", "## Tags", "- REPORTED = search snippet only; VERIFIED = page fetched now (content exists, not that it is true); UNKNOWN = not determined.", ""]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s-%s.md" % (_slug(topic), time.strftime("%Y%m%d", time.gmtime())))
    with open(path, "w", encoding="utf-8") as f: f.write("\n".join(lines))
    note["note_path"] = path
    if board is not None:
        t = board.create("Research: %s" % topic[:100], agent=founder, acceptance=["evidence-tagged note at %s" % os.path.basename(path), "sources carry URL + fetched_at", "reviewer verdict PASS"], client_key="research:%s" % _slug(topic))
        note["task_id"] = t["id"]
    return note
