# Stage 90 durable handoff

## Completed

- **S90-F001 fixed**: provider-call-level bucket accounting across generated pipeline.
  - `OperationMeter` + durable SQLite `budget_child_calls` reserve/settle each stage; provider `max_tokens` clamped to remaining authorised capacity.
  - Successful architecture call (300) is retained when backend stage fails; parent settlement charges 300, releases 700, remaining 700; no candidate created.
  - Frontend failure after two successful stages charges 500, remaining 500.
  - Unknown usage conservatively charged; failed calls record 0; idempotent child settlement; restart recovery `recover_operations`; concurrent parent reservations enforced.
  - 4 new regression tests reproduce Kai's scenario and variants; total adapter tests 10/10 locally passed.
- Implementation commit: `c0d8829a91c630ea7b20c3ed4068add51280417dff1719b22a192b18b55ee79e`
- Validate run `52129807972` — success.
- Report: `reports/stage90-master-report.json`
- Acceptance unchanged **46/620 (7.42%)**; awaiting review INF-027.

## Not completed (explicit)

1. Live Ergynth Batch 6 qualification using actual DB schema v20, tenant, provider manager and authorised credential through secure interface; no live inference performed.
2. Multi-model AI teams/development graph integration and remaining adapter operations (modify/execute/repair/providers/models/workers).
3. Genuine AI feature modifications (equipment locations, project dependencies) with real inference and browser qualification.
4. Batch-6 acceptance (INF-060, INF-050, INF-085, INF-151, INF-169 and others); 16 acceptances needed for 62/620.
5. Phase-two AST discovery, IDE-Workspace/Poietek/Universal-Bridge absorption/retirement, Hive Mind adapters, native companions, kernel/AUDF, Genesis, MAT, Agent-Bridge.

No new acceptance was manufactured; no repository deleted; no additional expenditure; credentials never printed.
