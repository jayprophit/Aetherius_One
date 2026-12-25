# Capability reconciliation (Round 10)

Historical CAP records are retained as a chronological record. They are not rewritten to pretend earlier claims were always current. Current reality is superseded by the notes below and by later CAP-GOV records.

| Historical record | Earlier claim | Current reality |
|---|---|---|
| CAP-INF-0003 | `repo_sync` Contents API uploader | **Retired.** Installed/committed `repo_sync.ts` registers zero tools and has no write path. Superseded by `repo_batch.ts` (CAP-GOV-0006+, manual owner-mediated export only). |
| CAP-INF-0004 | “no harness code exists yet” | **Historical.** Superseded by CAP-HRN-0001 and CAP-GOV-0007…0011. |
| CAP-INF-0007 | repo_sync preflight/write | **Retired** with repo_sync. |
| CAP-AGT-0004 / CAP-AGT-0006 / CAP-AGT-0007 | live gateway calls with owner keys | **Historical/disabled.** Round 9 refuses TypeScript model transport before network and disables `harness_llm`; Python calls require a one-use `ProviderGate` under mocked transport only (CAP-GOV-0010). Ordinary Pi conversation model access is separate and not controlled by the Aetherius ledger. |
| CAP-GOV-0007 | “repo_sync retired” | At Round 6 publication the installed copy was still active; corrected in Round 7, verified by Kai in Round 7. |
| CAP-GOV-0008 | Round 7 components | Accepted as working multi-component prototype; superseded for workflow integration by CAP-GOV-0009/0010. |
| CAP-GOV-0009 | Round 8 unified workflow | Accepted synthetically; Round 9 corrected critical priority findings (budget order, staging trust, validation consistency) in CAP-GOV-0010. |
| CAP-GOV-0010 | Round 9 operational readiness | Self-tested; independent review pending. Live providers remain disabled. |

Current documented capability levels are in `docs/OPERATIONAL_READINESS.md` and `docs/ATTRIBUTION_AND_STATUS.md`. “Implemented”, “self-tested” and “operational” are not synonyms.
