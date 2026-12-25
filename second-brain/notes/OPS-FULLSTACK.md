# Ops & Full-stack capability catalogue (owner request 19 Dec 2026)

All items are **candidates** (registered in `registry/RESOURCES.yaml` → `platform_fullstack_catalogue`), with an honest iPad feasibility note. Rule: one owner per mechanism (`registry/COMPONENT_MAP.yaml`); nothing is installed or assumed working.

## 1. Network privacy & web access
| Capability | Decision / owner | Status | Reality check |
|---|---|---|---|
| Web access (read-only fetch) | **`harness/web.py` (built, 4 tests)** — real HTTPS via urllib, 500 KB cap, HTML→text, records HTTP/ms, flags possible prompt-injection phrases; content is untrusted **data** (AGENTS.md) | ✅ implemented + live-tested | fully live on iPad |
| Onion routing (Tor) | candidate: **Tor / Orbot (Android)**, Brave/Onion Browser (iOS app by Guardian Project), SOCKS5 route for future host | 🔵 not enabled here | iPadOS app sandbox gives no system-wide Tor proxy; Python urllib has no SOCKS support without a native lib; **onion URLs fail loudly, never faked**. Route when Android node exists: Orbot → SOCKS 127.0.0.1:9050 → harness `opener` with a SOCKS library on Termux; for web UI use Onion Browser. Never log onion targets; .onion is anonymous but not inherently trustworthy |
| Anonymous browsing UX | Onion Browser (iOS) / Tor Browser + Orbot (Android) as user-facing apps | candidate | user-installed apps, outside our automation |

## 2. Data analysis
pandas · **Polars** (faster, lighter wheel) · **DuckDB** (in-process SQL analytics — excellent on-device, single file) · NumPy/SciPy · Jupyter · **marimo** (reactive notebooks, git-friendly) · Superset / Metabase (BI dashboards, remote host) · Plotly / D3 / Apache ECharts (visuals) · dbt (transformations, remote) · Great Expectations / pandera (data quality).
**iPad reality:** pure-Python + DuckDB/SQLite work on device (DuckDB native wheel needs a matching build — verify); pandas/Polars ship native wheels → assume **remote worker / GitHub Actions** unless a wheel loads. Owner: `analysis` (new; no code yet) — reuse `harness/kbindex.py` (sqlite FTS5) for text search, not for analytics.

## 3. DevOps · CodeOps · MLOps · AIOps
| Area | Canonical tools (free/open first) | Where they run |
|---|---|---|
| DevOps / CI-CD | **GitHub Actions** (already our runner), Dagger, OpenTofu (Terraform fork), Ansible, Argo CD, Helm, Renovate/Dependabot | remote (Actions/VM); iPad edits + approves |
| CodeOps | Semgrep, Trivy, Syft/Grype, Gitleaks, pre-commit, release-please, OpenSSF Scorecard, GitHub code scanning | Actions; already in RES catalogue |
| MLOps | MLflow (tracking), DVC (data/model versioning), Ray, vLLM/SGLang (serving), Unsloth (fine-tune), Evidently (drift), Hugging Face Hub, ZenML | remote GPU/CPU workers; root cause: the iPad is a controller, not a trainer |
| AIOps | OpenTelemetry, Prometheus, Grafana, Loki, Tempo, Uptime Kuma, Netdata, alerting via ntfy — our **God's Eye** stack | remote Grafana host; dashboard JSON reused from Hive repo |
| **Containers / Docker / Kubernetes** | Podman/Docker, compose, **K3s**/Kind, Helm, Buildah, Kaniko, GitHub Container Registry | ⛔ **cannot run on iPadOS** (no kernel features); GitHub Actions runners & any future Linux host can build/run images; we keep Dockerfiles/compose/k8s manifests in repo and CI builds them. On **Android Termux**: podman is very limited (rootless user namespaces often blocked) — treat containers as remote-only |
| Secrets in ops | OpenBao/Vault, SOPS+age, GitHub OIDC to cloud | remote; on-device = Keychain secrets (already used) |

## 4. Bitcoin Ordinals & "opcodes"
| Term | Interpretation | Decision |
|---|---|---|
| **Ordinals** | Bitcoin **Ordinals** protocol (inscriptions: data inscribed in taproot witnesses via envelope, indexers like `ord`) | Research candidate only: no wallet, no keys, no transactions; if explored: read-only public indexer APIs, testnet first, never put personal/confidential data on-chain (it is permanent & public). Register as candidate; needs prior-art/legal review like any chain work |
| Ordinals (stats) | ordinal data types (ordered categories) | already covered by Python stdlib / DuckDB; no extra tool |
| **Opcodes** | (a) instruction opcodes of our own ternary VM (INF-416/417, research), (b) EVM / Bitcoin Script / WASM opcode sets used by REA & analysis | `harness/rea.py` reads code; an opcode disassembler research item stays in the computational-fabric research track (not needed for MVP). WASM tooling (wasmtime/wabt) is the practical opcode sandbox on remote |

## 5. Full-stack languages & frameworks (front end + back end + mobile)
| Layer | Recommended primary | Alternatives (why) | iPad note |
|---|---|---|---|
| Front end web | **TypeScript + React (Vite)** | SvelteKit, Vue/Nuxt, Astro (content), Tailwind CSS, shadcn/ui | build on Actions; static HTML dashboards (our `dashboard.py`) need no build |
| Back end | **Python + FastAPI** (matches our stdlib/harness skills; Pydantic; SQLModel) | Flask (tiny), Node **Fastify/NestJS**, **Go (net/http, chi)**, **Rust (Axum)**, Django, Laravel, Rails, .NET, Java Spring | any server runs on a remote worker/container, not inside Pi |
| Mobile | **Flutter** (one codebase Android+iOS) | React Native/Expo, native SwiftUI + Kotlin | builds need macOS/Linux CI; on-device prototypes: Swift Playgrounds (iPad), web PWA via dashboard |
| Databases | **SQLite** on-device · **DuckDB** analytics · **PostgreSQL** server | Valkey/Redis cache, MongoDB, Qdrant/pgvector (vectors) | SQLite/DuckDB local; Postgres remote |
| Messaging/jobs | Postgres queues, **NATS**, Redis/Valkey streams; Temporal/DBOS (durable workflows — DBOS already a RES) | Kafka (heavy) | remote; local = harness task board |
| Realtime | WebSocket, WebRTC (LiveKit), SSE | — | web UI later |
| Infra-as-code | Dockerfile + compose for local parity, **GitHub Actions** pipeline, K8s manifests (+Helm) when a cluster exists | OpenTofu, Ansible | CI builds/tests/deploys; iPad commits |
| Quality gates | ruff/black (py), eslint/prettier, pytest/unittest, vitest, Playwright e2e, Semgrep, Trivy | — | unittest runs on device (81 tests green) |

**Senior-dev decision for the near term:** keep the product core in **Python stdlib (harness) + small TypeScript extensions**; when the web UI grows beyond the static dashboard, add **FastAPI + React/Vite** in a separate `web/` project that consumes the same `harness/dashboard.py` snapshot JSON — built and tested by **GitHub Actions** (containers there, never on the iPad). Android/Termux becomes the local shell worker; a container host or VPS only when a deployment actually needs one.
