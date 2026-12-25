# Pi-Agent — Master Engineering Specification (v0.1, proposed)

**Owner:** Jonathan Powell (`jayprophit`) · **Date:** 19 Dec 2026 · **Status:** proposed architecture; only where marked *verified* has anything been tested.

Scope: a mobile-first, multi-agent AI development and research environment running on **iPad Pro + Android only** (desktop and laptop excluded for now, connect later), with Pi as the initial orchestrator, GitHub as the persistent foundation, free AI providers first (long-term hybrid), and Pi eventually replaceable by an own harness, Genesis and Agent Bridge.

This document consolidates the whole conversation into one specification of record. Companion files: `AGENTS.md`, `SECURITY.md`, `departments/departments.yaml`, `docs/SETUP_GUIDE.md`, `docs/GENESIS_RECOVERED_IDEAS.md`, `registry/*.yaml` (INF-001..620, PAT-001..090, CAP-…, RES-…), `research/HERMES_PI_GAP_ANALYSIS.md`.

---

## 1. Verified baseline (evidence, not aspiration)

Audited 19 Dec 2026 inside Pi on iPad Pro (`iPad13,10`, iPadOS 27.2):

| Capability | Result |
|---|---|
| Shell (dash), Python 3.14.7 stdlib, threads, asyncio | works |
| Outbound HTTPS; authenticated GitHub API **reads** | works |
| GitHub API **writes** (POST/PATCH/PUT with JSON body) | **broken** in-app: body arrives as a JSON string → 400 "Body should be a JSON object" (reproduced on 4 endpoints incl. PUT contents). Workarounds: GitHub web UI in the Pi browser (signed-in) — repo `jayprophit/Pi-Agent` created this way 19 Dec 2026; `extensions/repo_sync.ts` using a Keychain `GITHUB_TOKEN` secret; Working Copy. |
| Subprocesses | **unsupported** — `OSError [Errno 45] ios does not support processes` |
| node/npm CLI, compilers, ffmpeg, native wheels | absent; pure-Python pip only |
| `ssh` binary | fails to load in this runtime |
| Pi extensions (.ts/.js compiled by app), skills, /commands, HTML apps, widgets, background checks, Keychain secrets, Enclave keys, MCP client | available |
| Sub-agents | implemented as an **extension** making independent model calls (`subagent_run`, `subagent_parallel`, `/agents`); separate Pi sessions = independent context windows. Verified: extension loads, agent discovery + error path work. Live model call not yet run (needs key). |

Consequences: any Linux/Node/compiler/background-worker capability belongs on GitHub Actions or a remote worker; on-device work is in-process async Python/JS.

---

## 2. Principles

- Local-first; centralised, decentralised and hybrid modes all supported; no mandatory always-on server.
- Model-, agent-, platform-, protocol- and blockchain-independent. Interchangeable providers.
- The **harness is owned**; libraries and standards are reused, not reinvented.
- Pi is Stage-1 only: build with Pi → own harness → hybrid adapters → Aetherius ONE UI → Pi optional.
- Maximum useful capability with **configurable authorisation** — not blanket restriction, not blanket access.
- Evidence-bound: nothing is complete without test evidence and independent verification (L0–L7).
- Free first; paid only under an owner mandate; long-term hybrid with caps (starting target £0).
- Untrusted text is data. Agents never raise their own permissions, approve their own work, or edit security policy.

---

## 3. System architecture (logical)

```
Jonathan — owner · authority · budgets
└─ AETHERIUS ONE — own application + UI/UX (later)
   ├─ JARVIS — conversational command layer (voice, modes, memory, delegation)
   ├─ Own harness — agent loop, sessions, checkpoints, task queue, scheduler,
   │                model router, tool engine, context engine, evaluation, recovery
   ├─ Genesis — own intelligence (models, reasoning)            [existing project]
   ├─ Agent Bridge — interoperability (A2A/MCP/Nostr adapters)  [existing project]
   ├─ God's Eye — observability + situational awareness + SOC
   ├─ REA — Reverse Engineer Anything (investigate mechanisms)
   ├─ Craft Anything — reconstruction / creation
   ├─ Polsia-inspired organisation — departments, business ops (departments.yaml)
   ├─ Universal Capability Engine — skills/plugins/adapters/marketplace
   ├─ Open Resource Engine — discovery, assessment, acquisition lifecycle
   ├─ Second Brain — memory, registries, knowledge graphs
   ├─ Universal Chat — messaging/VoIP/video/mesh;  Computer Use;  Multimodal
   ├─ Permission Engine + Financial Engine + Credential vault
   ├─ Universal Cybersecurity Engine + Artificial Immune System
   └─ Universal Computational Architecture Engine (binary/ternary/quantum/temporal)
Infrastructure: GitHub · OpenRouter + free providers · Nostr · blockchain (optional)
                · IPFS/Blossom · GitHub Actions · local SQLite/files
Devices now: iPad Pro (control, dev, supervision) · Android/Termux (execution, automation)
Devices later: desktop, laptop, NAS, edge, QPU/ternary hardware, robotics
```

Each subsystem is a module with a versioned contract; nothing is a hard dependency of anything else.

---

## 4. Departments — configurable specialist agents

Defined machine-readably in `departments/departments.yaml`. Summary:

| Department | Purpose | Example agents |
|---|---|---|
| Management | plan, coordinate, continuity, requirements audit, integration | supervisor, planner, coordinator, continuity, requirements auditor |
| Research | investigate, verify, prior art, repo archaeology | researcher, fact-checker, patent researcher, evidence auditor |
| Engineering | architecture, design, modelling | systems architect, engineer, simulation specialist, performance engineer |
| Development | build software | frontend/backend/mobile/full-stack, release engineer, migration |
| Artificial intelligence | models, data, evaluation | ML engineer, model researcher, evaluator, cost optimiser |
| Security | protect everything | CISO, blue/red/purple team, AI-security, privacy, compliance, forensics, independent auditor, AIS controller |
| Quality assurance | independent verification | tester, independent reviewer, regression, completion auditor, critic, accessibility |
| Creative | design and content | UI/UX, graphic designer, content creator |
| Business | Polsia-style operations | business analyst, market researcher, product strategist, IP analyst, commercialisation |
| Operations | run and maintain | DevOps, deployment, monitoring, recovery, cost watchdog |
| Knowledge | second brain | memory manager, librarian, documentation, provenance |
| Governance | policy and approvals | risk assessor, compliance, approval manager (owner-only), emergency controller |

**Activation policy:** no agent runs continuously; instantiate on demand, expire after task; ≤5 concurrent globally, ≤2 per department; free-first; self-approval forbidden; dynamic creation allowed only with scope, permissions, budget and expiry recorded and logged.

---

## 5. Mechanisms (beyond Polsia)

Dynamic agent creation · agent recruitment by demonstrated capability · performance evaluation (accuracy, reliability, cost) · independent verification · model routing · skills marketplace · agent marketplace · Nostr job distribution · blockchain escrow (optional) · DAO governance (optional) · business simulation · digital twins · knowledge graphs · automated documentation · self-diagnosis · self-repair (tested, approved) · rollback · continuous improvement from verified outcomes · human approval.

**Self-improvement rule:** changes go through proposal → test in isolation → independent verification → version control → owner approval. No agent edits its own security policy or permissions.

### Reference platforms REA investigates
Polsia, Hermes Agent, OpenClaw, OpenCode, Claude Code, OpenAI Codex, CrewAI, AutoGen, LangGraph, n8n, Dify, Flowise, OpenHands, Browser Use, Obsidian, Telegram, WhatsApp, Bitchat, Nostr, Matrix, LiveKit, Home Assistant, Hugging Face, GitHub.

### REA ↔ God's Eye loop
God's Eye discovers → REA understands → Craft Anything reconstructs → Pi coordinates → specialist agents implement → QA verifies → Second Brain retains → God's Eye monitors.

**REA scope rule:** public, owned or explicitly authorised systems only; respect licences, privacy, IP. Never bypass access controls.

---

## 6. God's Eye — intelligence, observability, SOC

Areas: AI (agents, models, decisions, performance) · devices · network (owned) · projects/repos/dependencies · business · financial (authorised) · blockchain (public) · Nostr (subscribed) · geospatial · environmental · scientific · market · security · visual (authorised cameras) · audio (authorised) · system (CPU/RAM/storage/battery) · knowledge · predictive · operational · resource/energy/API spend.

Functions: early warning · opportunity detection · event correlation · anomaly detection · digital twins · predictive maintenance · dependency monitoring · agent watchdog · budget watchdog · data-quality monitoring · automated recovery · incident management · knowledge discovery · historical analysis · scenario modelling · explainability · evidence tracking · privacy enforcement.

Free-first stack (candidate, needs Linux host → GitHub Actions/remote): Grafana, Prometheus, OpenTelemetry, Loki, Tempo, OpenSearch, Wazuh, Suricata, Wireshark, Uptime Kuma, Netdata, Home Assistant, OpenCV, MediaPipe, QGIS, CesiumJS/MapLibre, NetworkX/Neo4j, ntfy alerts.

Public intelligence sources (permitted/public only): arXiv, PubMed, Crossref, OpenAlex, Semantic Scholar, WIPO/Espacenet/Google Patents, GitHub, package registries, Hugging Face, CISA KEV/CVE/NVD/OSV, GDELT, NASA/ESA, Copernicus, OpenStreetMap, public blockchain explorers, Companies House, government open data, public energy statistics, CVE/NVD advisories.

**Boundary:** public or owned data only. Never private cameras, satellites, phones, other people's communications.

Dashboard concept (simulated; not connected): devices, active agents, projects, daily spend, security alerts, pending tasks, infrastructure status, event feed. Distinguish observed fact · verified evidence · inferred · predicted · unverified claim.

---

## 7. JARVIS — personal command layer

Capabilities: natural conversation (text/voice/video) · optional wake word · persistent memory · contextual and screen awareness · proactive assistance · executive planning · delegation · computer control · personal assistant · AI receptionist (supported VoIP) · research/engineering/business/dev/creative assistants · smart home · emergency alerts · multilingual · offline mode · cross-device continuity · optional digital-human avatar.

Operating modes: personal, professional, developer, scientist, engineer, inventor, executive, business, creative, research, security, communication, offline, autonomous, supervised, energy-saving, emergency.

Candidate technologies: Whisper / whisper.cpp · Kokoro / Piper · ElevenLabs (optional) · openWakeWord · Silero VAD · Pipecat · LiveKit · WebRTC · OpenCV / MediaPipe · Home Assistant · Apple Shortcuts · Termux · Three.js + VRM · SQLite · Obsidian.

Limits: the fictional Iron Man system is not achievable. No guaranteed continuous listening, cellular call interception, unrestricted app access, unlimited autonomous processing.

---

## 8. Universal Capability Engine (UCE)

Supports: skills, plugins, extensions, tools, functions, actions, commands, agents, sub-agents, teams, workflows, automations, triggers, hooks, connectors, adapters, drivers, protocols, APIs, models, prompts, templates, resources, knowledge packs, memory modules, widgets, themes, personas, simulations, policies, guardrails, evaluators, test suites, microservices, packages, SDKs, firmware modules, digital twins, data pipelines, schedulers.

**Universal Skill Format** (proposed `skill.yaml`): schema_version, id (SKL-…), name, version, status, category, description, compatibility (pi/genesis/jarvis/agent-bridge), platforms, execution modes + offline_supported, permissions (camera/microphone/files/browser/communications/finance with access modes + limits), resources (free_first, paid_fallback: approval-required), verification (tests_required, independent_review, last_verified), distribution (github, nostr discovery, optional blockchain provenance).

**Universal Plugin Format**: plugin.yaml + permissions.yaml + entrypoints/runtime/tools/api/events/hooks/adapters/ui/config/migrations/sandbox/tests/docs, with declared platforms, deps, permissions, resource needs, versions, update policy.

**Compatibility adapters**: Claude SKILL.md, Hermes skills, Pi skills/extensions, OpenClaw, OpenCode, Codex, MCP, A2A, OpenAPI, Python/JS/TS, shell (platform-dependent), WASM, n8n nodes, GitHub Actions, Shortcuts, Android Intents, Nostr events, smart contracts. Not every capability runs everywhere — the engine reports where execution is possible.

**Discovery/loading**: load only capabilities relevant to the current task (reduce context, cost, battery). **Skill/plugin security**: permission manifests, sandboxing, signatures, hash verification, dependency scanning, SBOM, static analysis, runtime monitoring, network/FS restrictions, secret management, quotas, approvals, version pinning, rollback, revocation, quarantine, audit logs, independent testing, prompt-injection protection. Generated skills are untrusted until validated.

**Marketplace**: free/paid/open/proprietary, bundles, licensing, ratings, independent audits, verified publishers. Distribution: GitHub, optional Aetherius Store, Nostr announcements, IPFS/Blossom, blockchain provenance, Lightning (optional) — usable without any central account.

**Initial skill libraries**: science, engineering, computing, research, business, finance, creative, manufacturing, robotics, energy, communications, security, education, healthcare research, emerging technology, personal assistance.

---

## 9. Permissions, privacy, financial engine

### 9.1 Universal Access & Permission Engine
Resources addressable (each L0–L7, per agent/skill/plugin/workflow/device): camera (capture, video, live visual analysis, scanning) · microphone (voice commands, transcription, sound analysis) · speakers · screen · touch · keyboard · mouse · files · applications · browser · contacts · telephone (supported) · messages · email · calendar · location · Bluetooth · NFC · sensors · biometrics · financial accounts · digital wallets · payment systems · trading platforms · smart contracts · credentials (vault) · cloud services · smart devices · external hardware.

Levels: **L0 disabled · L1 read-only · L2 assisted (prepare, ask) · L3 session-authorised · L4 task-authorised · L5 standing authorisation (recurring approved ops) · L6 bounded autonomy (within policy/limits) · L7 owner administration**. Agents cannot promote themselves; approval/emergency control is owner-only.

Interactive rule: granting permission never overrides OS restrictions. Visible indicators for camera/mic, retention policies, recording controls, instant revocation.

### 9.2 Camera/microphone intelligence
Live visual reasoning · object recognition · document scanning/OCR · barcode/QR · engineering inspection · gesture · AR · visual measurement (calibrated) · voice commands/wake word/speaker recognition · sound classification · live transcription/translation · AI telephone receptionist (VoIP) · meeting intelligence · digital-human conversations · acoustic diagnostics · accessibility.

### 9.3 Universal Financial Engine
Open Banking (e.g. TrueLayer, Yapily, Plaid — verify eligibility) · account monitoring · accounting (Xero/QuickBooks) · budgets · cash flow · invoicing · payments (Stripe, PayPal, GoCardless) · subscriptions · procurement · payroll (supported) · tax estimates · trading (CCXT, Interactive Brokers, Alpaca, MetaTrader — authorised only) · portfolio · crypto wallets (WalletConnect, Safe, Web3.py, ethers.js) · Lightning/NWC · DeFi (authorised) · escrow · smart contracts · fraud monitoring · reporting/forecasting · agent budgets · API spend monitoring.

**Agent financial mandate** (policy example): daily £10 / monthly £100 / per-transaction £5; categories (API credits, cloud, software, business purchases, advertising, supplier, crypto, trading, marketplace); outside mandate → blocked + owner approval; merchant/recipient allowlists; transaction simulation; multi-sig; withdrawals approval-required; anomaly detection; financial emergency stop. **No unrestricted fund access. Agents never see recovery phrases or bank credentials.** Read-only / paper-trading / testnet first.

### 9.4 Credential vault
KeePassXC/DX, Strongbox, Bitwarden/Vaultwarden, HashiCorp Vault/OpenBao, Apple Keychain, Android Keystore, Secure Enclave, passkeys, OAuth 2.0, temporary delegated tokens, hardware wallets. Agents receive capability (use) not secret (know).

---

## 10. Own harness (Aetherius ONE) — the independence plan

Stages: 1 Pi-dependent dev → 2 own core harness (agent loop, tools, memory, permissions) → 3 hybrid adapters (ours + Pi) → 4 own app + UI/UX (Aetherius ONE) → 5 Pi optional.

Engines: agent runtime/lifecycle · reasoning · context (compression, isolation) · memory (short/long/episodic) · model router (capability negotiation, failover, rate limits, spend) · inference (local/remote) · tools · skills · plugins · workflow · scheduler · events · tasks (leases, idempotency, dead-letter queue) · sub-agents · teams · sessions · state/checkpoints · computer-use · browser (pagination, recovery) · multimodal · communications · finance · permissions · security · evaluation · verification · recovery · learning · resource (energy/cost) · sync · distributed · observability (God's Eye) · interface.

Durable loop: plan → act → observe → verify; if verification fails, loop within retry/time/budget limits; support parallel/sequential/async/persistent workers, cancellation, rollback, recovery, human intervention, independent verification.

Often-overlooked requirements: context compression/isolation · provider failover · streaming · task idempotency · concurrency control · file locking · task leases · heartbeats · DLQ · deterministic replay · execution tracing · structured outputs + schema validation · migrations + API versioning · plugin isolation · prompt-injection defence · data classification · secret redaction · cost forecasting · energy-aware scheduling · offline sync · conflict resolution · accessibility · i18n · regression testing · benchmarking · graceful degradation.

**UI/UX workspaces**: Home, JARVIS, God's Eye, Agent Centre, Organisation Centre, Developer Studio, Research Lab, Engineering Studio, Creative Studio, Game Studio, Universal Chat, Digital Human Studio, Second Brain, Financial Centre, Blockchain Centre, Automation Centre, Device Centre, Skills Centre, Marketplace, Security Centre, Infrastructure Centre, Learning Centre, Administration. Interface modes: conversational, JARVIS voice, developer, workflow (visual builder), command centre, digital human.

Candidate stack: Python prototype harness (stdlib-first here), Rust later for performance-critical parts; SQLite local; Flutter/React Native for apps heuristics; TypeScript/React web; Swift/SwiftUI iPad; Kotlin Android; Three.js/WebGPU 3D; Godot; NetworkX; WebRTC/LiveKit; OpenTelemetry; GitHub Actions.

---

## 11. Cybersecurity (UCSE) + Artificial Immune System

Disciplines: network, endpoint, application, mobile, cloud, API, AI, agent, plugin, database, financial, blockchain, IoT, robotics, identity, communications, supply-chain, cryptographic, operational, physical, forensics, threat intel, vulnerability management, incident response, authorised pentest, privacy engineering, disaster recovery, post-quantum readiness.

Security org: CISO (reports to owner, cannot self-grant) · Blue/Red/Purple · threat intel · forensics · security engineering · AI security · cryptography · financial security · privacy · compliance · independent auditor. Isolated scopes.

AI-specific threats to defend: direct/indirect prompt injection · malicious skills/plugins/MCP servers · tool manipulation · memory poisoning · training-data poisoning · model tampering/backdoors · agent impersonation · collusion · unauthorised delegation · excessive autonomy · data leakage · model extraction · denial-of-wallet · recursive agent creation · malicious Nostr events · cross-agent contamination. Tools: Garak, PyRIT, Promptfoo, Inspect AI, ModelScan, Safetensors, Guardrails AI, NeMo Guardrails.

SOC: unified dashboard — threats, devices, agents, finances, vulnerabilities, network, approvals, recovery. **Artificial Immune System loop**: detect → classify → contain → investigate → neutralise → repair → verify → remember (evidence-bound; destructive remediation requires approval). Unconventional: digital antibodies, immune memory, vaccination, moving-target defence, security digital twin, behaviour fingerprints, deception environments, cybernetic reflexes (deterministic emergency actions without AI inference), capability passports, adaptive trust, memory-integrity firewall, agent circuit breakers, digital quarantine, financial immune system.

Threat intel (validate before acting): MITRE ATT&CK/ATLAS, CVE/NVD/OSV, CISA KEV, NCSC, ENISA, OWASP, MISP, OpenCTI, abuse.ch, URLhaus, MalwareBazaar, FIRST EPSS, GitHub advisories.

Cryptography: AES-GCM, ChaCha20-Poly1305, Argon2id, Ed25519, secp256k1, TLS 1.3, WireGuard, FIDO2/WebAuthn, ML-KEM/ML-DSA/SLH-DSA (PQC), ZK, threshold crypto, crypto agility. Use established libraries (libsodium, OpenSSL, RustCrypto, OQS); never roll own ciphers. Nostr/blockchains are not quantum-resistant by default.

Frameworks (inform requirements, not a compliance claim): NIST CSF 2.0/RMF, ISO 27001/42001, CIS, OWASP ASVS/MASVS/SAMM, SLSA, Cyber Essentials, UK GDPR, PCI DSS, IEC 62443, ETSI EN 303 645, FIPS 203/204/205.

Training labs (isolated, synthetic, no real accounts): Juice Shop, WebGoat, DVWA, PortSwigger Academy, picoCTF, OverTheWire, TryHackMe/HTB (free/paid), CALDERA, Atomic Red Team.

Mobile: iPad — dashboard, vault, reviews, remote labs, VPN, limited local command tools. Android/Termux — more CLI, conditional scanning. No rooting/jailbreaking required; enterprise security tooling → remote Linux.

---

## 12. Computational architectures research: ternary, quantum, temporal

**UCAE** routes workloads to binary/ternary/quantum (and experimental: neuromorphic, photonic, analog, reversible, stochastic, probabilistic, memristive, in-memory, molecular, spintronic, magnonic, reservoir, hyperdimensional, approximate). Native vs emulated vs simulated; local/cloud/distributed. Router considers accuracy, latency, memory, energy, cost, availability, privacy, verified advantage.

Ternary: balanced (−1,0,+1) and unbalanced (0,1,2); arithmetic, logic, conversion, VM, ISA, assembler, compiler, memory abstraction, ternary neural nets (BitNet b1.58 as reference), tensor engine, compression/FPGA/processor research. Genesis research direction: ternary-weight LM. Storage: trit ≈ 1.585 bits theoretically; packed 2-bit ternary ~250 MB per 1B weights (theoretical min 198 MB) — full model RAM is much more (activations, KV cache). Classical software (temporal logic, scheduling, signal processing) can be built now and benchmarked against conventional algorithms.
Quantum: circuits, simulators (state vector memory = 16·2ⁿ bytes for complex128 — 24 qubits ≈ 256 MiB), optimisation, QML, chemistry, annealing, error correction/mitigation, compilation, resource estimation, provider adapters (IBM, Braket, Azure, D-Wave, IonQ, Quantinuum, Rigetti, Pasqal, QuEra, IQM, Xanadu, Quandela — verify access), qutrits/qudits, networking, sensing, post-quantum security. Quantum is not automatically faster.
Temporal/time crystals: discrete, continuous, prethermal, topological, dissipative, magnon, coupled; Floquet engineering; many-body localisation; time quasicrystals; space-time crystals; photonic time crystals/time metamaterials. **Facts:** time crystals are experimentally demonstrated physical phenomena (e.g. trapped-ion 2017; quantum processors 2022; 57-qubit 2022; prethermal U(1) 2023; topological 2024). They are **not** perpetual motion, free energy, or time travel. Research lab: periodically driven interacting spin chain, response frequency, correlations, perturbation resistance, coherence, finite-size effects; experiment register TC-EXP-001..012 (all proposed). Priority: architecture-independent interfaces, ternary-weight Genesis inference, balanced ternary arithmetic, simulators and temporal registry first.
Patent candidates PAT-036..065 are research leads only (registry/PATENTS.yaml).

---

## 13. Open resources — discovery, assessment, acquisition

Platforms: GitHub, Hugging Face, GitLab, Codeberg, SourceForge, Software Heritage, Libraries.io, F-Droid, OSI, Linux Foundation, Apache/Eclipse, CNCF Landscape, OpenSSF (see registry/RESOURCES.yaml for the full catalogue incl. scientific, engineering, robotics, cybersecurity, standards, datasets, training labs, free compute, package registries).

Discipline: **discovered ≠ approved**. Every resource gets a RES- id and a provenance record; licence, security, compatibility, commercial-use verified; weighted assessment (functional 20, licence 15, security 15, mobile 10, maintenance 10, tests 10, efficiency 10, integration 5, portability 5 /100) with hard blocks; then adapt → verify → owner approval → integrate → monitor → maintain. Free-compute candidates (Colab, Kaggle, Actions, Codespaces, Spaces, Cloudflare, Supabase…) subject to current allowances, never assumed unlimited.

Unconventional meta-tools proposed: technology radar, repository DNA analyser, technology genealogy, abandoned-tech recovery, expired-patent opportunity scan, cross-disciplinary mechanism discovery, automated capability acquisition, open-source digital twin, negative-result discovery, technology forecasting, licence intelligence, auto-alternative discovery, reproducibility engine, open-resource preservation.

---

## 14. Roadmap

**Phases:** 1 foundation (Pi, Android/Termux, GitHub, secure device link) → 2 free providers & model routing → 3 agents/memory/verification → 4 God's Eye core → 5 REA + Craft Anything → 6 Polsia mechanisms → 7 Nostr → 8 blockchain read-only/contracts/testnets → 9 Universal Chat → 10 computer use → 11 multimodal → 12 God's Eye advanced → 13 digital humans → 14 security/recovery → 15 project completion.

**Milestones:** M0 audit & consolidate (existing repos, duplicate work, registries) → M1 own minimum harness (agent loop, router, tools, memory, permissions, task execution; must run a full dev task without Pi) → M2 mobile environment (own UI/UX, voice, cross-device) → M3 extensible (UCE, REA, God's Eye core) → M4 autonomous organisation (business ops, comms, authorised finance, commercialisation) → M5 advanced invention/research. Security, verification, evidence, IP protection run from M0 throughout.

**Project order (proposed):** 1 Pi+Android environment → 2 Agent Bridge → 3 IDE workspace → 4 Genesis → 5 Genesis Model → 6 Genesis World → 7 Aetherius OS. Do not wait for full infrastructure to resume projects.

**£0 → hybrid budgets (illustrative planning figures, not quotes):** £0 free tier (free models, local, Open-source, free GitHub); hybrid default £10–35/month caps (premium fallback, on-demand GPU, media APIs, telephony) mostly unspent; paid profile ~£100–300/month. Never pay for visual avatars before verified agent execution works.

---

## 15. Known limitations and open questions

- iPadOS: no subprocesses (verified), restricted background execution, sandboxed files, no system-level automation of other apps, no cellular call control, no guaranteed continuous listening.
- Android: Termux adds Unix tools (pip/npm/git possible) but unrooted restrictions and battery limits remain; compatibility untested here.
- GitHub API writes broken in-app (verified) → browser/Working Copy workaround.
- Node/Playwright/compilers run only on Actions or remote.
- All provider quotas/prices/licences unverified. All INF-001..620 status proposed. No harness code beyond `extensions/subagents.ts`; no experiments run; no patents searched or filed; nothing installed.
- Next actions: (1) revoke/purge two leaked credentials noted in prior review; (2) audit Genesis/Agent Bridge/IDE for reuse; (3) fix GitHub write path (app update or web UI); (4) build harness M1 owner-loop prototype; (5) rationalise INF IDs into parent-child relationships in future versions without renumbering.


---

# Part II — Second consolidation (v0.2 additions)

These sections add the second batch of proposed material: deeper intelligence, conversational behaviour, scientific discovery, biomimetic and unconventional research, an engineering laboratory, physical-world connectivity, scenario simulation, future-proofing, 90 more requirement IDs (INF-531…620), 25 more patent candidates (PAT-066…090), and the ideas recovered from the earlier Genesis research folder. **All of it is proposed. Nothing below is implemented or verified.**

## 16. Advanced intelligence for Genesis
Neuro-symbolic AI · causal reasoning (cause ≠ correlation) · counterfactual reasoning · world models · spatial intelligence · temporal intelligence · embodied intelligence · metacognitive monitoring (estimate confidence, recognise knowledge gaps) · collective intelligence · swarm intelligence · evolutionary computation · active learning (choose informative experiments) · continual learning without unnecessary retraining · few-shot and transfer learning · federated learning (collaborate without centralising raw data) · hierarchical reasoning · probabilistic reasoning · formal theorem proving · abductive reasoning · analogical reasoning · adversarial collaboration (agents challenge each other) · computational creativity · self-models (accurate picture of own capabilities) · epistemic intelligence (track known / inferred / disputed / unknown).
"Self-awareness" here means computational self-monitoring only — no claim of consciousness.

## 17. JARVIS — advanced conversational additions
Full-duplex conversation · turn prediction · barge-in · backchanneling · contextual voice modulation · persistent continuity across devices · multi-person conversations (enrolled/consenting participants) · multi-agent meetings · real-time and voice-to-voice translation · screen-aware and camera-aware conversation · collaborative whiteboards · live document collaboration · pronunciation adaptation · user-controlled personality (tone, humour, formality) · emotional-cue interpretation stated with uncertainty · respectful disagreement · proactive suggestions · silent assistance mode · conversation bookmarks and branching · automatic authorised meeting records and action items · conversational programming · offline conversation with local models · personal vocabulary · conversation privacy modes (recording/retention/processing) · conversational uncertainty (confidence + missing evidence).
**Conversation-to-execution pipeline:** move from discussion → research → design → simulation → programming → testing → delivery without re-explaining the project. The conversation layer passes structured intent, never raw audio, into the harness.

## 18. Universal Scientific Discovery Engine (USDE)
Loop: observe → investigate → hypothesise → design → simulate → experiment (authorised, digital or physical) → verify/reproduce → invent → preserve (including failures and IP) → improve. Domains: physics, chemistry, biology, mathematics, electronics, medical research, materials, aerospace, robotics, energy, manufacturing, agriculture, architecture, emerging technologies. Investigates unconventional hypotheses while labelling speculation separately from evidence. Every experiment records method, baseline, hardware/env, measurements, failed approaches, and reproducibility evidence; provenance hashed (INF-568). Integrates with God's Eye (discovery), REA (prior work), patent engine, Craft Anything, Second Brain. Link: optional research to date.

## 19. Unconventional research programmes and biomimetic architecture
Research programmes (optional, never prerequisites): artificial life · digital evolution · morphogenetic computing · slime-mould-inspired algorithms · mycelium-inspired networks · DNA data storage · biological computing · organoid intelligence (early) · synthetic biology · programmable matter · self-assembling systems · smart materials · metamaterials · acoustic computing · mechanical computing · spin-wave computing · topological computing · quantum biology · quantum sensing · time-crystal computing · thermodynamic computing · reversible computing · evolutionary hardware · soft robotics · modular self-reconfiguring and swarm robotics · artificial ecosystems · artificial developmental systems · active inference · hyperdimensional intelligence.

Biomimetic mapping (engineering analogies, not biological claims): brain→Genesis · nervous system→Agent Bridge/events · eyes/ears→God's Eye/authorised sensors · memory→Second Brain · immune system→UCSE + AIS · metabolism→computational metabolism · reflexes→deterministic emergency responses (no model inference in the loop) · hands→computer use/tools/robotics · voice→JARVIS · DNA→versioned specs · evolution→verified learning · homeostasis→stable operating conditions. Also: digital circadian rhythms, idle-time memory consolidation, adaptive resource allocation, automatic agent specialisation.

## 20. Autonomous engineering laboratory · resources · physical world · simulation · mechanisms · future-proofing

**Engineering lifecycle:** requirements engineering · generative design · topology optimisation · CAD/parametric modelling · FEA · CFD · electromagnetic simulation · thermal · molecular · circuit simulation · PCB · semiconductor research · manufacturing simulation · robotics simulation · digital twins · hardware/software-in-the-loop · lifecycle assessment · automated BOM · DFM · design for repair · design for recycling.

**Additional open resources (candidates, unverified):** SymPy, Z3, Lean 4, PyWhy DoWhy, PyMC, DEAP, pymoo, FreeCAD, OpenSCAD, CadQuery, KiCad, OpenFOAM, CalculiX, FEniCS, LAMMPS, RDKit, OpenMM, ROS 2, MuJoCo, Gazebo, Webots, Brightway, OpenModelica, Flower, Ray, Hugging Face, OpenAlex, Zenodo, Open Science Framework. Heavy simulators run on remote compute during mobile-only deployment.

**Physical-world connectivity (future):** BLE · Wi-Fi · Matter · Thread · MQTT · Zigbee · LoRaWAN · NFC · UWB · CAN bus · Modbus · OPC UA · ROS 2 · USB · SDR (authorised RF research only) · LiDAR · GNSS (authorised) · IMU. **Physical control requires independent hard-wired safety interlocks, manual overrides and emergency shutdown; AI reasoning must never be the safety layer for safety-critical machinery. Simulation gating (PAT-079) precedes actuation.**

**Universal simulation / parallel-scenario engine:** before consequential decisions, generate multiple scenarios (lowest cost, highest performance, lowest energy, longest life, unconventional mechanism, max repairability), evaluate against evidence/cost/risk/performance/sustainability, recommend a design plus alternatives. Computational scenario exploration only — not literal parallel universes. Uses: engineering, business planning, finance simulations, research, disaster recovery, logistics, product development.

**Additional intelligent mechanisms:** universal curiosity engine · contradiction detector · assumption registry · unknown-unknown discovery · failure intelligence · serendipity engine · opportunity radar · idea recombination · scientific scepticism engine · consensus and dissent engine (preserve minority views) · intellectual diversity engine · knowledge decay engine · evidence weighting · cognitive load manager · attention allocation · automatic task simplification · capability retirement · technology substitution with regression verification · digital legacy · controlled self-reconstruction from trusted specs. (Many of these already have INF IDs — e.g. watch for deliberate, documented overlaps instead of duplicate implementation.)

**Future-proofing requirements:** model, harness, OS, hardware, protocol, database, identity, cloud, blockchain and payment independence; cryptographic agility; UI separate from execution; language interoperability; backward compatibility; open data formats; reproducible infrastructure; graceful degradation; offline-first; long-term archival; automated migration testing.

## 21. Patent research additions PAT-066…090
See `registry/PATENTS.yaml`. Summary of areas: cross-harness execution continuity · permission-bound multimodal conversational execution · evidence-driven scientific discovery · cross-disciplinary mechanism recombination · biomimetic computational homeostasis · digital circadian scheduling · verified capability evolution · cross-device cognitive state migration · agent dissent/verification architecture · privacy-preserving federated agent memory · uncertainty-aware execution · conversation-to-engineering pipeline · multimodal meeting orchestration · simulation-gated physical device control · energy-aware heterogeneous intelligence allocation · automated hypothesis validation · failure-derived mechanisms · cross-domain invention discovery · technology substitution with regression verification · verifiable experiment provenance · dynamic agent specialisation · self-reconstructing portable execution environment · temporal-state homeostasis · multi-objective sustainable engineering optimisation · independent safety reflex architecture.
Process per candidate: documented technical problem → proposed mechanism → prior-art search (Google Patents, Espacenet, WIPO PATENTSCOPE, UKIPO, literature) → distinguishing technical characteristics → experimental evidence → human inventive contribution → disclosure history. Broad concepts (AI orchestration, autonomous learning, scheduling) have heavy prior art — focus on specific mechanisms with measurable technical effects. Keep confidential until a filing strategy exists.

## 22. Recovered Genesis research — legacy ideas to preserve
Full detail in `docs/GENESIS_RECOVERED_IDEAS.md`. Headline concepts: one persistent Genesis identity; digital organism; instinct + learned behaviour; variable thinking speed (elastic cognition); sleep/wake maintenance cycles; predictive preloading; associative memory; sovereign AI; **independent AI wallet with limited authorised budgets**; personal data broker (temporary scoped access to sensitive data); one permanent avatar across devices; multi-agent workforce (12-member roster, shared inference, separate contexts); first-party harness; controlled self-improvement; Universal Bridge; failure memory; scientific research engine.
Recovered external references to study (mechanisms, not dependencies): Felix/OpenClaw, Paperclip, OpenAI Dots, Agent Skills, REA, MCP, UTCP (direct tool invocation through existing interfaces), Playwright, DBOS (durable DB-backed workflows), GraphRAG, Docling, Tavus Griffin, NVIDIA ACE, Darwin Gödel Machine (experimental), BitNet, Mamba.
Historic low-bit toy experiment (recorded, **not independently reproduced, toy model only**): uncompressed 96.89% · ordinary 2-bit 86.44% · nonlinear 2-bit transform 96.00%. Treated as a research lead (PAT-level territory), not a capability claim.
Prior UI work: OE/NEXUS concepts and an Aetherius IDE ZIP with React/TS components (avatar hologram, browser surface, terminal, code editor, interactive preview, team meeting, voice/video calls, command palette) — **mock-data prototypes, unverified**; audit IDE-Workspace before designing new UI.

## 23. Cumulative totals and deployment posture
| Item | Count |
|---|---|
| Proposed infrastructure requirement IDs | **620** (INF-001…620; not necessarily unique components — overlap should be linked to a canonical implementation, original IDs never renumbered) |
| Patent research candidates | **90** (PAT-001…090; research leads only; none searched/filed/assessed) |
| Verified capabilities | **0 harness capabilities yet**; 1 extension tested (discovery/error path) and 1 runtime audit completed |

Deployment posture: iPad Pro primary; Android secondary; desktop/laptop excluded for now (connect later); free-first (target £0); long-term hybrid with caps; Pi = temporary orchestrator; long-term own harness + Aetherius ONE + Genesis identity.
Planning budgets (illustrative, overlapping — do not sum): free £0 · hybrid £0–30/month research allocation · paid £50–500+/month for compute/simulations. Physical labs, hardware fabrication, professional audits and patent filings are separate funding.
**OpenCode Go note:** the owner's chosen hybrid arrangement is the $10/month OpenCode Go plan providing DeepSeek models (V4.1 Flash primary for day-to-day implementation; V4 Pro for complex architecture/reasoning/security/debugging) as a fallback when ChatGPT/OpenRouter credits are capped; see `docs/SETUP_GUIDE.md` §8.

## 24. Master implementation order (phases 0–6)
- **Phase 0 — audit & consolidation:** audit Genesis, Agent Bridge, IDE, Aetherius; consolidate requirements preserving IDs; identify existing implementations and missing deps; architecture decisions and evidence registers.
- **Phase 1 — mobile foundation:** configure iPad Pro + Android; GitHub and authorised file access; free providers; secure credentials and connectivity; test Pi as temporary interface.
- **Phase 2 — independent harness:** universal execution kernel; model and tool adapters; scheduler + persistent state; permission and financial authorisation broker; independent verification and emergency controls; initial Aetherius ONE UI.
- **Phase 3 — intelligence & capabilities:** Genesis integration; multi-agent orchestration; skills/plugins; Second Brain + knowledge graph; REA + Craft Anything; Polsia-inspired organisation.
- **Phase 4 — interaction & connectivity:** JARVIS text and voice; authorised camera/screen awareness; universal chat + VoIP; Nostr + cross-device; browser/computer automation; God's Eye monitoring.
- **Phase 5 — production capabilities:** multimodal; scientific discovery engine; engineering/simulation; authorised financial integrations; security + recovery verification; complete existing projects.
- **Phase 6 — advanced research:** ternary Genesis; quantum and time-crystal simulation; neuromorphic/photonic; biomimetic intelligence; robotics/experimental hardware; patent research/prototyping.

**Ten highest-value additions:** (1) independent universal harness, (2) deterministic permission and verification engine, (3) Universal Capability Engine, (4) unified knowledge/evidence system, (5) Universal Scientific Discovery Engine, (6) JARVIS conversational intelligence, (7) biomimetic computational homeostasis, (8) universal simulation engine, (9) cross-disciplinary invention engine, (10) verified self-improvement.
**Overarching principle:** build a system capable of *acquiring* new capabilities rather than hard-coding every capability it might ever need.
