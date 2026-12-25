# Development handover (update every session)

**Where we are (19 Dec 2026, later):** v0.2 harness with decision engines (JEV + Laya), FTS5 knowledge index, pagination contract, skills loader; 56/56 tests OK; 51+ files pushed.

**Where we were (earlier 19 Dec 2026):** Phase 0 done; GitHub repo `Pi-Agent` live (36+ files, `main`); gateway live-verified (Flash, V4 Pro, parallel, usage meters; OpenRouter free = 429 daily cap exhausted); harness v0.1 with 30 passing tests, live end-to-end loop proven (`harness_loop`: TASK-0001 → author Flash → reviewer PASS → verified, evidence sha256 61d316…; repeat call with same client_key reused task, no duplicate completion); encrypted backup + tested restore proven on real state (5 files, wrong-passphrase/tamper rejected, hashes match).

**Exact next steps (senior-dev order):**
1. `docs/TODO.md` P1 items: wire `harness` → own network adapter so the independence test no longer depends on the Pi extension; `python3 -m` runpy crash investigation; Android/Termux node (B5 in PHASE0).
2. Reviewer-agent independent review of `harness/` (live reviewer call returned empty at 700-token cap — rerun with ≥1500 tokens).
3. Open questions for owner: what exactly are **Graphite** and **Demobase** (URLs/vendor)? They are registered as unverified candidates.
4. Credential hygiene: delete old mis-scoped token `Aetherius-Pi-Agent` when convenient; confirm SEC-01…SEC-10 closure for the two historical repos.
5. Enable secret scanning on Agent-Bridge and IDE-Workspace; decide licences.

**How to resume:** read `second-brain/INDEX.md` → `docs/TODO.md` → `registry/CAPABILITIES.yaml` (last 10 entries). Follow `AGENTS.md`. Never duplicate: check `registry/COMPONENT_MAP.yaml` first.

## Round 9 handover
Head candidate adds CAP-GOV-0010 operational readiness. Python tests 205/205, gateway mock 10/10, no live calls. Synthetic workflow uses PROJ-SYNTHETIC-DEMO and reserves before execution. Python provider transport requires ProviderGate; TypeScript gateway and harness bridge are disabled for real transport. Crosswalk: 620 INF / 59 CAP after Round 9 / 90 PAT candidates. Review docs/ROUND9_REPORT.md, docs/OPERATIONAL_READINESS.md, reports/round9-workflow.json. Do not enable live calls or external project execution. Next owner decision: TASK-PROPOSAL-R9-001.

## Round 10 handover
Attribution is explicit: Rounds 1–10 are Pi-assisted in the ordinary Pi session, not autonomous Aetherius execution. New `/aetherius` app (extensions/aetherius_app.ts) exposes project.select/project.list and task.create/start/list/cancel over harness.iface. Crosswalk maps 13 INF with paths/tests/limitations at reviewed revision 7e3ef727…; 607 remain unmapped. See docs/ATTRIBUTION_AND_STATUS.md, docs/IPAD_USAGE.md, docs/CAPABILITY_RECONCILIATION.md, docs/PORTFOLIO_BACKLOG.md, docs/ROUND10_REPORT.md.
