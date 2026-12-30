# Stage 84 durable handoff

## Verified remediation

- Implementation commit: `c0486819846957b91b13c9be9311df26b8e9169bb0158043908f457d6f99ce70`
- Cross-device clean-runner **run `52115290726` — success, 7/7 tests**.
- **S84-F001** fixed: offline queue contains no token; credential boundary (`InMemoryCredentialStore`, `PlatformCredentialStore` keyring adapter); save refuses credentials; legacy queue migration strips embedded credentials.
- **S84-F002** fixed: durable offline intentions use 7-day expiry and separate fresh delivery proof (<=300s timestamp + nonce); delays 301s/1h/24h tested; sensitive `approval.decide` requires fresh reauthorisation; >7-day expiry refused.
- **S84-F003** fixed: global `change_journal` monotonic seq; per-record revisions for conflicts; regression A seq1/seq2 + B seq3 pulled from cursor 2 returns B; paging, deletion tombstones, backfill and Stage83 DB migration tested.
- Stage 82 acceptance remains **43/620 (6.94%)**; no new acceptance or decision register changes in Stage 84.
- Report: `reports/stage84-master-report.json`.

## Not completed / next tasks

1. Native iPadOS/Android companions + real Keychain/Keystore; production transport. INF-027 remains unaccepted.
2. Ergynth Wave 8 Batch 2 inspection and reuse; genuine AI feature-level change engine (equipment location first candidate).
3. Batch-3/Batch-5 acceptance recovery from 577 outstanding requirements.
4. Four Hive Mind runtime adapters; Agent-Bridge real cross-runtime.
5. Functional IDE-Workspace/Poietek/Universal-Bridge absorption into Aetherius-OS and retirement gates.
6. Kernel/AUDF, Genesis, MAT, Ergynth continued development.
7. Publish before/after independent evidence for S84 findings in next handoff/run summary.

No credentials exposed; zero additional spend; no source repositories deleted.
