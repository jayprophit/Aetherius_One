# Deep-dive benchmark and gap analysis (Aetherius ONE / Pi-Agent)

Date: 2026-12-21. Scope: current staged foundation (Round 23 plus pending hardening batch). This is a self-assessed engineering benchmark, not independent certification.

## Executive verdict

- Local evidence-based benchmark weighted average: **3.42 / 5.00**.
- **Not 5 stars across the board yet.** The project is unusually strong in governance, evidence integrity, conservative accounting, and bounded synthetic worker qualification; it is early in multi-agent tool loops, live provider execution, plugin/MCP execution, memory/graph, observability, scalability, UI and real-project product completeness.
- Making every dimension 5-star requires external integrations, live/remote execution approvals, independent certification and substantial product work. Claiming 5 stars without those would be false. This report defines the 5-star rubric, compares public open-source systems, and records the safe improvements applied now.

## Open-source benchmark set (public GitHub metadata captured 2026-12-21)

| Project | Category | Stars | License | Lang | Reference strengths to learn from |
|---|---|---:|---|---|---|
| [Aider-AI/aider](https://github.com/Aider-AI/aider) | AI pair programmer | 50,561 | Apache-2.0 | Python | AI pair programming CLI, repo map, git integration, benchmark-driven development (SWE-bench). |
| [All-Hands-AI/OpenHands](https://github.com/All-Hands-AI/OpenHands) | software dev agent sandbox | 95,990 | MIT | TypeScript | Production software-dev agent with sandboxed Docker runtime, browser/terminal tools, state/event stream. |
| [BerriAI/litellm](https://github.com/BerriAI/litellm) | LLM gateway | 65,436 | NOASSERTION | Python | Unified LLM gateway: 100+ providers, routing/fallbacks, retries/timeouts, budgets/keys, observability/streaming. |
| [PrefectHQ/prefect](https://github.com/PrefectHQ/prefect) | workflow orchestration | 24,365 | Apache-2.0 | Python | Python workflow orchestration, retries/caching, observability, deployments, MCP/plugin ecosystem. |
| [SWE-agent/SWE-agent](https://github.com/SWE-agent/SWE-agent) | agent-computer interface | 21,011 | MIT | Python | Agent-computer interface, reproducible SWE-bench evaluation harness, tool/state loop. |
| [apache/airflow](https://github.com/apache/airflow) | workflow scheduler | 48,003 | Apache-2.0 | Python | Mature DAG scheduler, operators/plugins, retries/SLAs, rich UI/observability and ecosystem. |
| [argoproj/argo-workflows](https://github.com/argoproj/argo-workflows) | k8s workflow engine | 17,170 | Apache-2.0 | Go | Kubernetes-native workflow engine, containers, retries/timeouts, cancellation, artifacts, plugins. |
| [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI) | multi-agent crews | 62,096 | MIT | Python | Role-based multi-agent crews, task delegation, memory, tools/MCP, human-in-the-loop and observability. |
| [dagger/dagger](https://github.com/dagger/dagger) | container pipelines | 16,726 | Apache-2.0 | Go | Container-native pipelines, sandboxed execution, caching, tracing/telemetry, portable CI/CD. |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | durable agent graphs | 46,593 | MIT | Python | Stateful agent graphs, checkpointers/persistence, human-in-the-loop interrupts, streaming, LangSmith observability. |
| [microsoft/autogen](https://github.com/microsoft/autogen) | multi-agent framework | 62,013 | CC-BY-4.0 | Python | Multi-agent conversation/runtime, distributed agent runtime, MCP/tool support, evaluation/benchmark patterns. |
| [modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers) | MCP tool servers | 93,061 | NOASSERTION | TypeScript | Reference MCP servers/tool interoperability ecosystem (filesystem, fetch, memory, git, etc.). |
| [openai/openai-agents-python](https://github.com/openai/openai-agents-python) | agent SDK | 31,448 | MIT | Python | Agent SDK with handoffs, guardrails, human-in-the-loop, tracing, sessions/memory, MCP tools. |
| [temporalio/temporal](https://github.com/temporalio/temporal) | durable workflow/sagas | 25,196 | MIT | Go | Durable execution, event-sourced workflows, retries/timeouts, sagas/compensation, multi-language SDKs. |

These are feature/architecture references, not apples-to-apples performance benchmarks; no external code was copied and no live provider or paid service was used.

## Local benchmark scorecard (evidence-based, honest ceilings)

| Dimension | Weight | Score | Ceiling | Evidence found | 5-star blocker / ceiling reason |
|---|---:|---:|---:|---|---|
| Durable workflows, checkpoints, recovery | 1.2 | 4.00 | 4.0 | checkpoint, resume, reconcile, cancelled | No distributed saga/compensating-transaction layer; single durable state root. |
| Worker contracts, isolation and remote execution | 1.2 | 4.00 | 4.0 | worker-result/v1, OPERATIONALLY_APPROVED, --network none, timeout | Bounded synthetic container execution only; remote failure/timeout/cancel tests pending; no VM isolation or arbitrary untrusted code. |
| Policy, approvals, budget and audit | 1.2 | 4.00 | 4.0 | needs_owner_approval, consume, reconcile, emergency_stop | Owner/reviewer identity remains caller/owner-key based; no Secure Enclave challenge-response for budget recovery; TS→Python reservation protocol disabled. |
| Evidence, provenance and independent verification | 1.1 | 4.50 | 4.5 | verify_record, verify_manifest, verified_by, change-proposal/v1 | Strong hash-bound evidence and review gates; not every event carries an independent cryptographic receipt. |
| Multi-agent / subagent orchestration | 1.0 | 2.00 | 2.0 | subagent_parallel | Subagents are text-only; no tool loop, shared handoff/message bus, or agent-to-agent protocol. |
| Provider/model routing and cost governance | 1.0 | 2.50 | 2.5 | ProviderGate, free, fallback | Live provider transport is disabled under Aetherius governance; no streaming or production model loop. |
| Plugins, skills and MCP/tool interoperability | 0.9 | 2.50 | 2.5 | mcp-stdio, mcp-http, permissions, manifest | Skills loader + safe manifest registry only; no MCP client/server execution, plugin sandbox or marketplace. |
| Memory, knowledge index and research | 0.8 | 3.00 | 3.0 | fts5, robots | SQLite FTS5 + research notes; no embeddings/vector store, graph memory or citation graph. |
| Observability, control plane and UI | 0.8 | 2.50 | 2.5 | mission, audit | Static Mission Control + audit logs; no distributed traces, metrics, streaming UI or alerting. |
| Security, identity, secrets and confinement | 1.1 | 4.00 | 4.0 | ChaCha20, SSRF, symlink, credential | Policy/vault/SSRF/credential checks strong; no Secure Enclave identity, multi-user RBAC or plugin execution sandbox. |
| Scalability, concurrency and distributed execution | 0.7 | 1.50 | 1.5 | lock, queue | Single-device JSON state/locks; no queue, sharding or horizontal worker pool. |
| Developer experience, API, CLI, tests and CI | 0.8 | 3.50 | 3.5 | unittest, schema, crosswalk, cli | 305+ tests, CI, CLI and JSON interface; no installable package, typed SDK or production UI. |
| Real-world product completeness | 1.0 | 1.50 | 1.5 | production-ready, real project, v0.1 | Foundation prototype; no real supervised project, live providers or production workers; Android deferred and phases 2–12 not started. |

**Weighted average: 3.42 / 5.00**

## What is complete / strong

- Durable task/workflow lifecycle with checkpoints, idempotent resume, reservation-before-execution and conservative reconciliation.
- Deterministic policy, owner approvals (single-use binding/expiry), unified JSON execution store, emergency stop and budget ledger.
- Hash-bound evidence, independent verification gates, change proposals, validation gate and tamper detection.
- QUAL-0002 genuine GitHub Actions qualification and ROUNDTRIP-0001/JOB-0001 genuine remote `worker-result/v1` execution with independent review.
- Confirmed settlement failure fixed: accounting settles before completion; failure marks job uncertain/accounting-failed and preserves conservative reservation.
- Bounded operational workflow limits (`max_seconds`, `max_output_bytes`), logical `workspace_id` payload minimisation, and historical trigger retirement preparation.

## What is missing / not yet 5-star

| Gap | Current state | Reference leaders |
|---|---|---|
| Multi-agent orchestration | Text-only subagents; no tool-calling loop, shared handoff/message bus, agent graph, distributed runtime or A2A-style protocol. | LangGraph/CrewAI/AutoGen/OpenAI Agents SDK |
| Providers & streaming | Live provider transport is disabled under Aetherius governance; no streaming, retries/circuit breakers under live budget, provider eval harness or cost telemetry beyond historical gateway. | LiteLLM/OpenAI Agents SDK |
| Tools/plugins/MCP | Added safe plugin manifest registry, but no MCP client/server runtime, plugin execution sandbox, marketplace or signed plugin supply chain. | MCP servers/OpenHands/CrewAI |
| Memory/knowledge | SQLite FTS5 + notes/research; no embeddings/vector index, graph memory, citation graph, semantic retrieval or memory lifecycle. | LangGraph/CrewAI/AutoGen |
| Observability/control plane | Static Mission Control + audit logs; no distributed traces, metrics, streaming event UI, alerting or installable production dashboard. | LangSmith/LangGraph, Prefect, Airflow, Dagger tracing |
| Scalability/distributed | Single-device JSON state and locks; no queue, horizontal workers, sharding, multi-tenant isolation or remote state backend. | Temporal/Prefect/Argo/Kubernetes |
| Identity/security | Strong policy/vault/SSRF/credential checks; owner/reviewer identity still caller/owner-key based; no Secure Enclave challenge-response, multi-user RBAC or plugin execution sandbox. | Temporal/LiteLLM/OpenHands |
| Product completeness | No live supervised real project, production worker, Android node, installable package/SDK or mature web UI; phases 2–12 not started. | OpenHands/SWE-agent/Aider |
| Remote failure acceptance | Failure/timeout/cancellation-recovery tests are prepared but not yet executed remotely; remote limits verification pending separate approval. | Temporal/Argo/Dagger |

## 5-star target rubric (what “5 across the board” would require)

| Dimension | 5-star acceptance criteria |
|---|---|
| Durable workflows | Distributed durable execution with saga/compensation, retries/timeouts, event history, replay, idempotency across restarts and multi-worker concurrency. |
| Worker isolation | Production VM/container isolation for untrusted code, verified remote failure/timeout/cancel/recovery, quotas, attestation and full audit trail. |
| Governance | Hardware-backed owner/reviewer identity, scoped approvals, unified budget with live settlement, emergency stop and independent audit. |
| Evidence | Every artifact/action hash-bound, signed provenance, reproducible verification, independent reviewer workflow and tamper-evident log. |
| Agents | Tool-calling subagents with shared state/handoff, message bus, guardrails, evaluation and bounded autonomy. |
| Providers | Unified provider gateway with streaming, routing/fallback, retries, cost/budget enforcement and offline/live eval suites. |
| Extensibility | Sandboxed MCP/tool/plugin runtime, capability manifests, permission enforcement, supply-chain signing and marketplace. |
| Memory | Hybrid FTS + embeddings/vector + graph memory, citations, retention/privacy controls and retrieval evaluation. |
| Observability | Distributed traces, metrics, logs, alerting, live UI and reproducible run inspection. |
| Security | Hardware identity, least-privilege RBAC, secrets vault, SSRF/path confinement, sandboxed plugins and continuous security tests. |
| Scalability | Queue/sharding, horizontal worker pool, multi-tenant isolation and load/soak benchmarks. |
| DX | Installable package/SDK, typed API, CLI, docs, fast CI, coverage/mutation/fuzz testing and developer onboarding. |
| Product | Real supervised project milestone, live provider path with budget, production worker, usable UI/mobile control plane and measured user outcomes. |

## Applied now (safe, local, no publication/remote execution)

- Added `harness/plugins.py`: validated `plugin-manifest/v1` registry with strict permission allowlist (reject `all`/`*`/`unrestricted`), safe entrypoint, MCP transport declarations (`mcp-stdio`, `mcp-http`), secret/credential rejection, idempotent registration and disable state; execution remains disabled.
- Added `harness/benchmark.py`: deterministic evidence-based benchmark runner with honest ceilings, weighted score and markdown renderer.
- Added `harness/tests/test_benchmark_plugins.py` regressions (3 tests).
- Recorded open-source metadata/keyword evidence in `reports/deep-dive-open-sources.json` and benchmark results in `reports/deep-dive-benchmark.json`.
- Preserved no-live-provider/no-production-worker/no-extra-spend constraints; publication remains pending explicit owner approval.

## Prioritised roadmap to raise scores (do not start Round 24 until Round 23 closure approvals)

1. **P0 — Close Round 23**: publish approved hardening/retirement batch; execute separately authorised remote failure/timeout/cancellation-recovery tests; independent review; close Round 23.
2. **P1 — Agent runtime**: implement tool-calling loop, handoff/message bus, guardrails and evaluation (compare OpenAI Agents SDK/LangGraph/CrewAI); keep providers disabled until owner authorises live budgeted path.
3. **P1 — MCP/tool sandbox**: add MCP client/server adapter behind sandbox + permission manifest, signed manifests, capability discovery and allowlisted tools.
4. **P1 — Identity/observability**: Secure Enclave challenge-response for owner/reviewer and budget recovery; structured traces/metrics and live Mission Control.
5. **P2 — Memory & scale**: embeddings/vector + graph index, citation-aware research; queue/horizontal workers and state backend abstraction.
6. **P2 — Product**: installable package/SDK, real UI, Android companion, first supervised real project milestone (Round 25) after Round 24.


## User repositories and forks audit (2026-12-21)

Audited **351 forks** and owned repos via public GitHub metadata (`reports/deep-dive-open-sources.json` / workspace `jayprophit_forks.json`). Most forks are upstream mirrors with no custom commits; they are useful as reference implementations and future optional dependencies, not as code to copy blindly. Licence compatibility must be checked before copying code; Pi-Agent itself has no declared licence yet (licence decision is a P0 adoption blocker).

### Implemented clean-room reuse from forks now
| Source fork / repo | Upstream capability | What was applied in Aetherius |
|---|---|---|
| `jayprophit/SkillSpector` | Security scanner for AI agent skills (prompt injection, exfiltration, destructive patterns) | Added static read-only skill security scanning in `harness/skills.py`; malicious/high-severity skills are rejected; regression tests added. |
| `jayprophit/python-sdk`, `jayprophit/servers`, `jayprophit/inspector` | MCP client/server/tool interoperability | Added `harness/mcp.py`: JSON-RPC 2.0 message validation, allowlisted MCP methods, `tools/list` → safe plugin manifest conversion, `tools/call` shape validation; no transport execution. |
| `jayprophit/plugins.py` + `harness/plugins.py` (own new safe registry) | Plugin manifests | Added validated `plugin-manifest/v1` registry with strict permissions, no secrets, MCP transport declarations, idempotent registration/disable. |
| `jayprophit/hive-mind-rea-template` (owned repo, already referenced) | FTS5 knowledge index, vault/grafana patterns | Existing FTS5/vault reuse retained; no new code copied. |

### High-value fork candidates for next phases (not copied)
| Fork(s) | Use for | Constraint |
|---|---|---|
| `jayprophit/langgraph`, `crewAI`, `autogen`, `agent-framework`, `pydantic-ai`, `smolagents`, `OpenHands`, `browser-use` | Agent runtime, handoffs, tool loop, browser/agent sandbox | Requires owner authorisation for live providers/tool execution; many are heavy Python/TS frameworks not installable natively on iPad. |
| `jayprophit/litellm` | Provider gateway, routing/fallbacks, cost tracking, streaming | Live provider path currently disabled by owner policy; integrate behind `ProviderGate` later. |
| `jayprophit/temporal`, `dagster`, `n8n` | Durable workflow/saga/compensation patterns, event history | Concepts can inform workflow; no Go/Node runtime on iPad; remote workers/Actions only. |
| `jayprophit/mem0`, `graphiti`, `qdrant`, `llama_index`, `neo4j` | Vector/graph memory and retrieval | No native vector DB on iPad; design adapter behind state backend abstraction. |
| `jayprophit/opentelemetry-collector`, `prometheus`, `grafana` | Traces/metrics/dashboards/alerts | Needs host/remote service; prepare OTLP-compatible event schema locally. |
| `jayprophit/opa`, `keycloak`, `openbao`, `cosign`, `in-toto`, `c2pa-rs` | Policy-as-code, identity/RBAC, secrets, signing/provenance | Strong conceptual fit; hardware/identity integration requires owner decisions. |
| `jayprophit/firecracker`, `gvisor`, `runc`, `containerd`, `k3s` | VM/container isolation, Kubernetes workers | iPad cannot run them locally; relevant to remote worker/VM qualification. |
| `jayprophit/A2A` | Agent-to-agent interoperability | Contract can be added later after agent runtime exists. |
| `jayprophit/fastapi`, `playwright`, `monaco-editor` | Production web UI, browser tests, editor | Build in remote Actions only; no Node on iPad. |
| `jayprophit/Aetherius-OS` (owned, AGPL-3.0) | Existing TypeScript AI OS UI/architecture | **Do not copy code into unlicensed Pi-Agent** until licence compatibility is decided; reference only. |
| `jayprophit/Aetherius_One` (owned, empty) | Reserved repo | No content to reuse. |
| `jayprophit/craft-anything` (fork, Apache-2.0) | Craft methodology | Reference only; existing `harness/craft.py` MVP already implemented. |

### Newly applied in this pass
- `harness/mcp.py` + tests (`test_skillscan_mcp.py`)
- `harness/skills.py` static security scan + tests
- `harness/plugins.py`, `harness/benchmark.py`, docs/reports from previous pass

### Benchmark vs mass-adopted competitors (summary)
Mass-adopted systems win on ecosystem breadth and production hardening: Temporal (durable distributed sagas), LangGraph/CrewAI/AutoGen/OpenAI Agents SDK (agent graphs/handoffs/tool loops/tracing), OpenHands/SWE-agent (sandboxed dev agents + benchmarks), LiteLLM (100+ providers/streaming/cost), MCP servers/SDKs (tool interoperability), Grafana/Prometheus/OTel (observability), Qdrant/Graphiti/Mem0 (memory), Keycloak/OPA/OpenBao/cosign/in-toto (identity/policy/secrets/supply chain). Aetherius currently matches or exceeds them in **governance/evidence/conservative accounting** for bounded synthetic workflows, but is early on ecosystem breadth, live execution, UI, scale and product completeness. The weighted local score remains **3.42/5** (honest ceilings), not 5 stars.


## Roadmap implementation pass (post-approval batch `0e02acec…`)
Implemented safe, locally tested slices without live providers/OS sandbox:
- **Agent runtime** (`harness/agent_runtime.py`): tool-calling loop, message bus/handoffs, guardrails, evaluation runner.
- **Tool sandbox** (`harness/sandbox.py`): logical permission/schema/output-limit sandbox for allowlisted callables (explicitly not OS isolation).
- **Streaming contracts** (`harness/streaming.py`): SSE/JSONL parsing, max-output/token enforcement, settlement callback.
- **Memory** (`harness/memory.py`): deterministic hash embeddings, SQLite vector search, graph edges and citations.
- **Observability** (`harness/observability.py`): spans, metrics, alert rules and JSON export.
- **Durable local queue** (`harness/queue.py`): leases, retries, idempotent enqueue, ack/nack.
- **SDK/package surface** (`harness/sdk.py`, `pyproject.toml`): AetheriusSDK facade and package metadata.
- **Identity**: existing `harness/identity.py` already provides Secure Enclave-compatible P-256 challenge-response and owner recovery codes (verified by existing tests); native iPad signing still requires Pi extension receipt_sign.
- **Benchmark updated**: weighted local score **3.42/5.00** with honest ceilings; 319 tests pass.
- **Still blocked/not done**: remote failure/timeout/cancellation acceptance requires separate owner approval; live providers disabled; MCP transport/OS sandbox not implemented; Android companion/real supervised project/licence decision require owner action.


## Final post-approval continuation (base `2b131b7e…`)
- Added `harness/mcp_client.py`: HTTPS-only MCP JSON-RPC client contract with SSRF host guard, injected transport (no live network by default), response-size limit and ToolSandbox-enforced tool calls.
- Enhanced `web/app.py`: interactive `/app` control-plane HTML plus read-only `/api/tasks`, `/api/projects`, `/api/workflows`, `/api/workers` endpoints; existing Mission Control routes preserved.
- Tests: **321 passing, 0 failures, 0 skipped**.
- Remaining hard blockers requiring owner/device/remote approval: remote failure/timeout/cancellation acceptance runs, live provider transport, native Pi Secure Enclave receipt signing, OS/container MCP/plugin sandbox, Android companion, real supervised project, and licence choice.

- Added `harness/provider_stream.py` + tests: ProviderGate consume/dispatch → streamed chunks → settlement wrapper with conservative uncertain settlement on stream failure; live provider transport still disabled.
- Tests now **323 passing, 0 failures, 0 skipped**.
