# Operational readiness — Round 9

**Status: supervised prototype; NOT production-ready. Live Aetherius-managed provider transport is disabled.**

## Ready for supervised use
- Seven-project registry plus separate synthetic-demo project identity.
- Exact-revision static assessment and 620-record requirement crosswalk.
- Shared task/run/project IDs, evidence, patch and handover retrieval.
- Budget-first synthetic workflow with durable recovery checkpoints.
- Pinned-fixture execution and exact deterministic amendment validation.
- Mission Control/read-only JSON interface.

## Provider lifecycle
Python model transport requires a one-use `ProviderGate` authorisation bound to project, task, agent, provider, model, payload digest, output maximum, scope and expiry. It is consumed before mocked transport and settled once. Unknown/fabricated/replayed/mismatched authorisations never reach transport. Python direct calls without the gate refuse. TypeScript gateway and `harness_llm` bridge refuse all real transport before key access/network. Ordinary Pi conversation model access is Pi infrastructure and is explicitly outside this Aetherius budget ledger.

## Workflow invariant
Policy/emergency-stop and reservation occur before PCE execution. Reconciliation occurs before validation. Task/project verification, patch, handover and Mission Control depend on the common validation gate. Restart uses the persisted reservation/checkpoint and cannot substitute a task ID for accounting.

## Review terminology
PCE review is deterministic self-review by a configured reviewer label, not cryptographically authenticated independent human review. Independent verification is recorded only after Kai or another separately authenticated reviewer confirms evidence.

## Blocking gaps
No isolated worker for imported code; no live provider calls; owner identity is not yet Secure-Enclave challenge/response; current assessment is static; Android interface is design-only; loaded extension closure cannot be independently inspected by Python; automated publishing remains owner-mediated and restricted.
