# Stage 85 durable handoff

## Verified

- Implementation commit: `417b0fb46309a2b2d56e68c0673012e1be798789a12c3d4e9e5c2aa69840966d`
- Clean-runner cross-device qualification **run `52117626242` — success**, **8/8 tests**.
- **S85-F001 fixed**: genuine Stage 83 v1 offline queues migrate to reauthorisation-required envelopes with `issued_at` and `provenance`; credentials removed; sensitive approvals and unsupported/unverifiable actions quarantined to a 0600 quarantine file; no silent action loss; idempotent migration; explicit `CompanionClient.reauthorize()` with fresh credential/nonce/timestamp; delayed delivery after 301s passes; direct delivery of un-reauthorised migrated envelope refused with `reauth_required`.
- Acceptance remains **43/620 (6.94%)**; Stage 82 decisions unchanged; INF-027 still unaccepted.
- Reports: `reports/stage85-master-report.json`, this handoff.

## Distinct next tasks (not done in Stage 85)

1. **Ergynth Wave 8 reuse**: fetch and inspect `Ergynth/server/ai_runtime.py` and `docs/evidence/wave8-batch2-ai-creation.json`; create versioned provider-independent AI engineering interface reusable by Aetherius ONE, Genesis, Aetherius OS, Ergynth, Hive Mind and Agent-Bridge without mandatory Ergynth runtime dependency.
2. **Genuine AI feature engineering**: actual model inference feature change on authenticated Inventory (equipment location) then Project & Research Manager; migrations, backend, API, frontend, tests, browser, correction, candidate/rollback evidence.
3. **Acceptance acceleration**: classify 577 outstanding requirements, inspect the awaiting-review packet, build Batch-5 from legitimate tests/clean-runner evidence; next milestone 62/620.
4. Native iPadOS/Android companions and hardware-backed credential storage plus production transport.
5. Four independent Hive Mind adapters; IDE-Workspace/Poietek/Universal-Bridge functional absorption; source deletion after gates; kernel/AUDF, Genesis, MAT, Agent-Bridge.
6. Qualification gaps: companion secure transport, backup/restore, resource limits, live keychain/StrongBox.

No additional spend; secrets never printed; no repositories deleted.
