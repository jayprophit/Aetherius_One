# Round 25 crosswalk dependency investigation

Read-only analysis of `registry/REQUIREMENT_CROSSWALK.json` at `foundation-hardening` head `2b131b7e…`.

- Counts unchanged: **620 requirements**, **13 evidence-mapped**, **607 unmapped/unverified**.
- Status distribution: 607 unmapped / proposed; 10 partial / self-tested; 1 partial / restricted-manual; 1 not_implemented / design_only; 1 experimental / self-tested.
- Keyword screen for MCP/tool/plugin/security/evidence/worker terms found **82 relevant records, 78 of them unmapped**.

Relevant unmapped dependencies for this tranche include:

| ID | Requirement | Round 25 relationship |
|---|---|---|
| INF-003 | Agent Bridge | Candidate contract drafted in Pi-Agent; Agent Bridge remains authoritative and integration is not done |
| INF-070 / INF-071 | Universal Skill / Plugin Format | Existing plugin manifest/skill loader reused; no new competing format |
| INF-081 | MCP integration | Protocol/session validation contract only; no transport or arbitrary server connection |
| INF-096 | Plugin sandboxing | Logical policy boundary only; real OS/container isolation remains blocked |
| INF-101 / INF-130 | Universal access/permission engine/interface | Side-effect classes, delegated permissions and approval bindings are candidate pieces only |
| INF-119 / INF-122 | Temporary credential delegation / permission revocation | Secret-free arguments, revocation and emergency stop hooks; vault credential injection not implemented |
| INF-136 | Context isolation | Per-call delegated context and project scoping; not an OS process/context boundary |
| INF-047 / INF-026 | Evidence/provenance; security governance | Redacted tool audit records; not independently signed/tamper-evident yet |

No crosswalk record was marked implemented/mapped in this change because no Agent Bridge integration, independent review or operational verification exists. Status vocabulary retained: unmapped, planned, contract defined, implemented, locally tested, CI verified, integration verified, independently reviewed, operationally approved, blocked, superseded.
