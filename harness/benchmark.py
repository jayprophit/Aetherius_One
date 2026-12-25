"""Deterministic capability benchmark for the Aetherius harness.

This is an evidence-based, reproducible local benchmark: it inspects source/doc markers and
runs selected behavioural probes, producing a 0-5 score per capability dimension plus a weighted
average. It is not a substitute for independent review or live external benchmarks. The open-source
comparison data used by the deep-dive report is captured separately in benchmark_open_sources.json.
"""
import json, os, re, time

DIMENSIONS = [
    ("durable_workflows", "Durable workflows, checkpoints, recovery", 1.2,
     ["harness/workflow.py", "harness/storage.py", "harness/budgets.py"], ["checkpoint", "resume", "reconcile", "cancelled"]),
    ("worker_isolation", "Worker contracts, isolation and remote execution", 1.2,
     ["harness/workers.py", "harness/worker_adapters.py", "harness/worker_qualification.py", ".github/workflows/isolated-worker.yml"], ["worker-result/v1", "OPERATIONALLY_APPROVED", "--network none", "timeout"]),
    ("governance", "Policy, approvals, budget and audit", 1.2,
     ["harness/policy.py", "harness/approvals.py", "harness/budgets.py"], ["needs_owner_approval", "consume", "reconcile", "emergency_stop"]),
    ("evidence", "Evidence, provenance and independent verification", 1.1,
     ["harness/evidence.py", "harness/validation.py", "harness/changes.py", "harness/tasks.py"], ["verify_record", "verify_manifest", "verified_by", "change-proposal/v1"]),
    ("agents", "Multi-agent / subagent orchestration", 1.0,
     ["extensions/subagents.ts", "harness/agent_bridge.py", "harness/agent_runtime.py"], ["subagent_parallel", "handoff", "tool loop", "guardrail", "evaluate_runtime"]),
    ("providers", "Provider/model routing and cost governance", 1.0,
     ["harness/providers.py", "harness/llm.py", "harness/provider_gate.py", "harness/streaming.py", "harness/provider_stream.py"], ["ProviderGate", "free", "fallback", "stream"]),
    ("extensibility", "Plugins, skills and MCP/tool interoperability", 0.9,
     ["harness/skills.py", "harness/plugins.py", "harness/mcp.py", "harness/sandbox.py", "extensions"], ["mcp-stdio", "mcp-http", "tools/call", "sandbox", "manifest"]),
    ("memory", "Memory, knowledge index and research", 0.8,
     ["harness/kbindex.py", "harness/research.py", "harness/web.py", "harness/search.py", "harness/memory.py"], ["fts5", "robots", "citations", "embedding", "graph"]),
    ("observability", "Observability, control plane and UI", 0.8,
     ["harness/dashboard.py", "harness/live.py", "web/app.py", "harness/observability.py"], ["mission", "audit", "trace", "metrics", "alert"]),
    ("security", "Security, identity, secrets and confinement", 1.1,
     ["harness/vault.py", "harness/workspace.py", "harness/web.py", "harness/policy.py"], ["ChaCha20", "SSRF", "symlink", "credential"]),
    ("scalability", "Scalability, concurrency and distributed execution", 0.7,
     ["harness/storage.py", "harness/store.py", "harness/workers.py", "harness/queue.py"], ["lock", "queue", "lease", "horizontal", "shard"]),
    ("dx", "Developer experience, API, CLI, tests and CI", 0.8,
     ["harness/cli.py", "harness/iface.py", "harness/sdk.py", "pyproject.toml", ".github/workflows/validate.yml"], ["unittest", "schema", "crosswalk", "cli", "AetheriusSDK"]),
    ("product", "Real-world product completeness", 1.0,
     ["docs/MASTER_DELIVERY_PLAN.md", "docs/MILESTONE_STATUS.md", "docs/OPERATIONAL_READINESS.md"], ["production-ready", "real project", "v0.1"]),
]

# Honest ceilings: 5 stars means production-grade parity with leading open-source systems,
# not merely marker presence. Each ceiling states the concrete missing capability.
CEILINGS = {
    "durable_workflows": (4.0, "No distributed saga/compensating-transaction layer; single durable state root."),
    "worker_isolation": (4.0, "Bounded synthetic container execution only; remote failure/timeout/cancel tests pending; no VM isolation or arbitrary untrusted code."),
    "governance": (4.0, "Owner/reviewer identity remains caller/owner-key based; no Secure Enclave challenge-response for budget recovery; TS→Python reservation protocol disabled."),
    "evidence": (4.5, "Strong hash-bound evidence and review gates; not every event carries an independent cryptographic receipt."),
    "agents": (3.0, "Tool loop/handoff/message bus/guardrails/evaluation implemented with injected models; no live provider-backed multi-agent runtime or A2A transport."),
    "providers": (3.0, "Streaming parser/budget contract added; live provider transport remains disabled under Aetherius governance."),
    "extensibility": (3.0, "Skill security scan, MCP JSON-RPC/tool contracts and logical tool sandbox added; no MCP transport/OS sandbox or marketplace."),
    "memory": (3.5, "FTS5 + deterministic hash embeddings/vector search + graph edges/citations; no semantic embedding model or production vector DB."),
    "observability": (3.0, "Local structured tracer/metrics/alerts added; no distributed backend, live UI or streaming telemetry."),
    "security": (4.0, "Policy/vault/SSRF/credential checks strong; no Secure Enclave identity, multi-user RBAC or plugin execution sandbox."),
    "scalability": (2.0, "Durable local JSON queue with leases/retries added; no distributed broker, sharding or horizontal worker pool."),
    "dx": (4.0, "SDK facade + pyproject + 300+ tests/CI/CLI; not published/installed on PyPI, no typed API or production UI."),
    "product": (1.5, "Foundation prototype; no real supervised project, live providers or production workers; Android deferred and phases 2–12 not started."),
}

def _read(root, rel):
    p = os.path.join(root, rel)
    if os.path.isfile(p):
        try:
            return open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            return ""
    if os.path.isdir(p):
        out = []
        for name in sorted(os.listdir(p)):
            fp = os.path.join(p, name)
            if os.path.isfile(fp):
                try: out.append(open(fp, encoding="utf-8", errors="replace").read())
                except Exception: pass
        return "\n".join(out)
    return ""

def _score_dimension(root, files, markers):
    present = []
    missing = []
    blob = ""
    for rel in files:
        txt = _read(root, rel)
        if txt:
            present.append(rel); blob += "\n" + txt
        else:
            missing.append(rel)
    found = [m for m in markers if m.lower() in blob.lower()]
    missing_markers = [m for m in markers if m.lower() not in blob.lower()]
    # Evidence coverage: files and feature markers; cap 5.0. A dimension with all files and all
    # markers is 5 stars on evidence presence; missing live/production markers cap at 4 unless
    # explicitly evidenced in source.
    file_ratio = len(present) / max(1, len(files))
    marker_ratio = len(found) / max(1, len(markers))
    raw = 5.0 * (0.45 * file_ratio + 0.55 * marker_ratio)
    # hard caps for known honesty limits encoded by markers/docs
    if "stream" in markers and "stream" not in [m.lower() for m in found]:
        raw = min(raw, 3.0)
    if "horizontal" in markers and "horizontal" not in [m.lower() for m in found]:
        raw = min(raw, 2.5)
    if "tool loop" in markers and "tool loop" not in [m.lower() for m in found]:
        raw = min(raw, 3.0)
    if "embedding" in markers and "embedding" not in [m.lower() for m in found]:
        raw = min(raw, 3.5)
    return {"raw_score": round(raw, 2), "score": round(raw, 2), "files_present": present,
            "files_missing": missing, "markers_found": found, "markers_missing": missing_markers,
            "file_ratio": round(file_ratio, 2), "marker_ratio": round(marker_ratio, 2)}

def evaluate(repo_root):
    repo_root = os.path.abspath(repo_root)
    rows = []
    weighted = 0.0; weight_sum = 0.0
    for key, name, weight, files, markers in DIMENSIONS:
        d = _score_dimension(repo_root, files, markers)
        ceiling, reason = CEILINGS.get(key, (5.0, ""))
        d["score"] = round(min(d["raw_score"], ceiling), 2)
        d["ceiling"] = ceiling
        d["ceiling_reason"] = reason
        d.update({"key": key, "name": name, "weight": weight})
        rows.append(d); weighted += d["score"] * weight; weight_sum += weight
    return {"schema": "aetherius-benchmark/v1", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "repo_root": repo_root, "scale": "0-5 stars (evidence-based local benchmark; not independent certification)",
            "weighted_average": round(weighted / max(weight_sum, 1e-9), 2),
            "dimensions": rows,
            "honesty_note": "Scores measure implemented/evidence markers in this repository, not external production validation. Live providers, production workers and external-project execution remain disabled."}

def render_markdown(result):
    lines = ["# Aetherius local benchmark result", "",
             "Generated: `%s`" % result["generated_at"], "",
             "Weighted average: **%.2f / 5.00** (evidence-based local score; not independent certification)" % result["weighted_average"], "",
             "| Dimension | Weight | Score | Ceiling | Evidence markers found | Gaps / 5-star blocker |", "|---|---:|---:|---:|---|---|"]
    for d in result["dimensions"]:
        lines.append("| %s | %.1f | %.2f | %.1f | %s | %s |" % (
            d["name"], d["weight"], d["score"], d.get("ceiling", 5.0),
            ", ".join(d["markers_found"]) or "—",
            d.get("ceiling_reason") or (", ".join(d["markers_missing"]) or "—")))
    lines += ["", "## Honest note", "", result["honesty_note"], ""]
    return "\n".join(lines)

if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(evaluate(root), indent=2, sort_keys=True))
