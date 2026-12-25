# Master delivery plan — recommended options for every milestone and phase

Status: **recommendations for owner decision**, not implemented commitments. Round history is Pi-assisted work; nothing here is claimed complete without evidence and independent review. Current delivery baseline: Round 23 on `foundation-hardening` (287 self-tested Python tests, 13/620 INF evidence-mapped, M0 advanced/incomplete, M1 current/early). Round roadmap: 21 unified execution authority complete; 22 PCE/durable workflows/logical isolation complete within runtime limits; 23 Agent Bridge/worker contracts/controlled delegation implemented and self-tested, genuine isolated worker execution pending owner-authorised environment; 24 providers/subagents disabled; 25 first real supervised project not started.

## Cross-cutting choices (apply to every phase)
1. **One authoritative Python harness** remains the source of truth; Pi is a presentation/development shell until Phase 4. No second state store.
2. **Policy before action:** every consequential operation is deny-by-default, bound to project/task/actor, and recorded with evidence. Live/provider/external-code/publish paths stay refused until their gate passes review.
3. **Evidence ledger discipline:** each requirement, task, patch and claim carries revision, paths, tests, reviewer identity (self vs independently authenticated) and limitations. SSOT: `registry/REQUIREMENT_CROSSWALK.json`, `harness/validation.py`.
4. **No hidden execution:** iPad runtime has no subprocess isolation; imported code runs only in an owner-selected isolated worker (Android/Termux node, GitHub Actions, or owner Linux box). Do not fake isolation on-device.
5. **Budget first:** Python `ProviderGate` one-use authorisations; TypeScript transport stays disabled until a tested cross-runtime channel exists. Ordinary Pi access is outside Aetherius budget claims.
6. **Owner decisions only for:** credentials/publishing, live provider enablement, spending limits, repo visibility, external project access/execution, device permissions, financial actions.

## Milestone and phase options

### M0 / Phase 1 — Foundation blockers (current)
- **Recommended now:** finish Phase 1 before any new feature expansion. Close: app-side challenge signing + reviewer enrollment + key-loss recovery; decide TS transport (build & test one-use Python-issued reservation via async `pi.exec`, or delete TS model calls); owner-selected worker environment; independent re-verification of DNS/filesystem containment and backup crypto; periodic schema + crosswalk CI guards.
- **Exit:** an independently reviewed commit where every high-risk path refuses without authority, workflow recovery is crash-tested, docs match behavior.

### M1 / Phase 2 — AI engine and subagents
- **Option A (recommended):** keep the gateway in Python and make the Pi TypeScript layer a thin adapter that only renders/approves; provider routing stays `OpenCode Go Flash primary / Pro advanced`, OpenRouter zero-cost only; budgets enforce global/project/task/agent + concurrency; subagents run as harness-owned task workers with isolated contexts, not Pi chat sessions; scheduling persisted in the harness with idempotency keys.
- **Option B:** dual-runtime gateway. Not recommended until a tested cross-runtime reservation protocol exists.
- **Exit:** mocked and then owner-authorised live bounded calls pass budget/cooldown/retry/overrun tests; cancel/stop honoured end-to-end; ordinary Pi traffic explicitly separated.

### M1/M2 / Phase 3 — PCE and developer studio
- **Recommended:** isolated worker contract first (declarative job spec → sandbox → artifact digests → review), then one bounded real Pi-Agent task end-to-end; PCE consumes worker results, never executes imported code in-process; GitHub delivery remains single atomic commit via owner-approved manifest, draft PR only.
- **Exit:** one real project milestone completed with tests, evidence, independent review and rollback; then use it on Genesis/Aetherius repos.

### M2 / Phase 4 — Own harness and interface
- **Recommended:** stable JSON command API + SSE/WebSocket progress stream; local web app served only on-device or explicit local network; retain `/aetherius` iPad app as thin client; no new Pi dependency in engine. Build settings/diagnostics/recovery before code editor breadth.
- **Exit:** core workflow operable without Pi conversation UI; Pi becomes optional.

### M2 / Phase 5 — iPad + Android connectivity (no desktop/laptop)
- **Recommended:** paired-device model with Secure Enclave/Android Keystore keys, signed requests, replay protection, revocation; append-only sync with explicit conflict rejection (no LWW for approvals/budgets/evidence); Android node optionally provides Termux worker adapter; start with task submission/progress/Mission Control before file sync.
- **Exit:** real two-device tests with offline queue, conflict handling and revocation.

### M3 / Phase 6 — Skills, plugins, capability acquisition
- **Recommended:** capability manifest + signed/checksummed bundles, licence and dependency scan, per-capability permission scopes, sandboxed execution worker; compatibility adapters for Pi skills/extensions and MCP; marketplace deferred until signing/revocation and supply-chain checks exist.
- **Exit:** install/disable/rollback a capability with tests and audit.

### M3/M4 / Phase 7 — JARVIS and God's Eye
- **Recommended:** JARVIS as harness router + conversational memory in Second Brain, voice via on-device STT/TTS behind explicit permission; God's Eye limited to authorised devices + public sources with anomaly rules and user alerts; camera/mic only from user-visible foreground controls (iPad app), never silent background capture.
- **Exit:** explicit consent UX, retention controls, audit; monitoring tests over synthetic data.

### M4 / Phase 8 — Communications and decentralised infrastructure
- **Recommended:** start read-only/identity-verification adapters (Nostr signing, blockchain read-only, secure messaging export/import) before any wallet signing; Telegram/WhatsApp only via official APIs and user-configured sessions; mesh/Bitchat research prototype; never bundle real wallet keys in repo.
- **Exit:** signed provenance, encryption tests, zero-custody wallet interface; testnet only for contracts.

### M3/M4 / Phase 9 — Computer use and creative generation
- **Recommended:** text/image/audio/video via provider adapters routed through ProviderGate and local models where feasible; browser automation on an isolated worker with robots/rate policy and SSRF guards; device controls only through supported APIs with explicit per-action consent; do not promise unrestricted UI/call control on iPadOS/Android.
- **Exit:** one generation pipeline per modality with licence/provenance metadata and cost caps.

### M4 / Phase 10 — Polsia-inspired organisation
- **Recommended:** simulation/paper-trading first; business departments as task templates with independent audit; finance/payments strictly owner-approved mandates, bounded amounts, revocable, separate credentials; no live payment code until security review.
- **Exit:** dry-run business workflow with audit and kill switch.

### M5 / Phase 11 — Cybersecurity and production release
- **Recommended:** threat model and immune-system rules integrated with harness; tamper-evident audit log; supply-chain checks in CI; isolated workers per trust boundary; clean-install/upgrade tests; independent security review before any v1 claim.
- **Exit:** release checklist signed off by independent reviewer; operational docs and recovery drills.

### M5 / Phase 12 — Genesis and advanced research
- **Recommended:** keep as benchmarked research tracks (quantum/ternary/time-crystal/patents) implemented as optional modules with provider adapters and simulation notebooks; require reproducible benchmarks before any "working" label; do not block v0.1 on these.

## Release order (recommended)
1. **v0.1** = Phases 1–3: trustworthy independent development system; then use it to finish existing projects.
2. **v0.5** = add Phases 4–6: own interface, Android node, skills/plugins.
3. **v1.0** = Phases 7–11: practical platform with security release gates.
4. **v2.0+** = Phase 12 research edition.

## Immediate next 5 actions (senior recommendation)
1. Finish Phase 1 owner/reviewer signing UX + key-loss recovery, and formally decide TS transport fate (build tested channel → remove TS model calls).
2. Owner selects isolated worker environment; implement worker contract + tests.
3. Complete ONE real Pi-Agent milestone end-to-end using the harness (not synthetic fixture).
4. Independent review of accumulated commits/CI; update crosswalk evidence and milestone status honestly.
5. Only then expand M1 interfaces/streaming and Phase 2 live provider authorisation with strict caps.
