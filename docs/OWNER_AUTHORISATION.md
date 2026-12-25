# Owner authorisation record and execution decisions (Phase 1–3)

Owner: Jonathan Powell. Recorded: owner message authorising actions 1–5 of the master delivery plan. This record grants scope only; it does **not** convert self-tested work into independently verified work, and it does not authorise live paid calls, publishing outside the existing owner-mediated exporter, merge to main, or concealed execution.

## Decisions
1. **Provider runtime:** TypeScript model transport and `harness_llm` remain disabled/refused. Preferred path: delete/keep-refused TS model calls and route all Aetherius-managed model requests through the Python ProviderGate once (a) app/owner challenge signing is complete, (b) loss-of-owner-key recovery exists, (c) independent review passes. Ordinary Pi conversation access remains outside the ledger.
2. **Isolated worker environment:** **GitHub Actions hosted runner** (Linux, ephemeral per job) is the recommended first isolated execution adapter because the owner has no separate server and the iPad cannot enforce isolation; Android/Termux worker is a later mobile-node adapter. Workflow must run only from an owner-approved commit with least-privilege token, no secret exposure and artifact digests returned to the harness. This is a decision; the adapter is **not implemented yet**.
3. **First real Pi-Agent milestone:** bounded crosswalk-backed provider/identity hardening task (PI-003/PI-008 completion) followed by one real patch through the harness under the existing atomic exporter. Not yet executed end-to-end.
4. **Independent review:** cannot be fabricated by the implementer. Remains **pending external reviewer** (Kai or separately enrolled reviewer key). Until then all new commits stay self-tested.
5. **Next expansion (interfaces/streaming, live providers):** blocked until 1–4 are complete. No live calls.

## Action status
| Action | Status | Blocker |
|---|---|---|
| 1. Phase 1 signing UX + key-loss recovery + TS transport decision | Partial: decision recorded; app signing and key-loss recovery not implemented | implementation time; signing UX |
| 2. Worker environment selection + contract | Environment selected (GitHub Actions); contract/tests not implemented | worker adapter implementation + independent security review |
| 3. Real Pi-Agent milestone through harness | Not started | needs 1–2 |
| 4. Independent review | Pending external reviewer | reviewer unavailable; self-review cannot substitute |
| 5. M1 streaming / Phase 2 live providers | Not started | gated on 1–4 |

No status was promoted by this record.
