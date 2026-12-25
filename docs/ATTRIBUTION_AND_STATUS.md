# Attribution and status vocabulary

Aetherius ONE does not autonomously execute development work today. Rounds 1–9 were performed in the ordinary Pi session with Pi tools and model assistance. Relabelling that as autonomous Aetherius execution is prohibited by the evidence-bound status policy; the distinction below is kept explicit in every report and crosswalk record.

| Term | Meaning | Evidence required |
|---|---|---|
| Proposed work | An idea, registry entry or backlog item | An ID/statement; no execution proof |
| Pi-assisted work | Work produced in the ordinary Pi conversation session with model/tool assistance | Session/tool record; not Aetherius autonomy |
| Implemented change | Code or documentation exists at a reviewed revision | File path + revision |
| Self-tested change | Tests written and run by the same implementer | Test command/output at that revision |
| Independently verified change | A separately authenticated reviewer re-ran tests/checks on exact hashes | Reviewer report bound to revision |
| Integrated change | Verified components exercised in one connected workflow through shared state | End-to-end test/workflow evidence |
| Operational capability | Supervised, usable capability with documented limits and monitoring | Integrated evidence + accepted risks; never implied by CI alone |

## Current status by layer
- **Pi-assisted:** all Round 1–10 coding/review responses in the ordinary Pi session.
- **Implemented + self-tested:** local harness modules and synthetic fixtures; Python suite passes on iPad.
- **Independently verified (reported by Kai):** Rounds 1–8 baseline commits, exporter mocked checks, gateway mock suite.
- **Integrated:** shared synthetic workflow on the reviewed Round 9 commit; project registry; read-only assessment; JSON interface; Mission Control.
- **Operational (supervised only):** local project registry, static assessment, synthetic completion demonstration, read-only dashboard. **Not operational:** live provider calls, external-project execution, autonomous development, publishing, cross-device sync.

## Capability reconciliation
Historical CAP records are retained unchanged. Current reality is stated in `docs/CAPABILITY_RECONCILIATION.md` and in newer CAP-GOV records:
- CAP-INF-0003 (`repo_sync` Contents API uploader) is **superseded/retired**; the installed and committed file registers no tool and cannot write. Use `repo_batch.ts` (CAP-GOV-0006+, under manual owner review).
- CAP-INF-0004 (“no harness code exists yet”) is **historical**. The harness now exists as modules listed in CAP-HRN-0001 and CAP-GOV-0007…0011.
- CAP-AGT-0004/0006/0007 live-gateway claims are **historical**. Round 9 disables TypeScript model transport and `harness_llm`; the Python path requires a one-use ProviderGate under mocked tests only (CAP-GOV-0010).
- CAP-GOV-0007’s “repo_sync retired” claim was corrected in Round 7 by rewriting the actual installed/committed file; the earlier report was inaccurate at the time it was written.
