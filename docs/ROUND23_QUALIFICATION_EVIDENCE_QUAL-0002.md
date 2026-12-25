# QUAL-0002 qualification evidence (independently reviewed; operational approval pending)

Status: **bounded synthetic isolation qualification PASS; independent verdict PASS_WITH_NON_BLOCKING_FINDINGS; durable state QUALIFIED; operational approval NOT granted.**

| Field | Value |
|---|---|
| Qualification | `QUAL-0002` |
| Published trigger commit | `8e57cce5c0fd1ad8ff463339b5ec8af6d068f778` |
| Source baseline revision | `6c45487d656d6bc329c79ede94afd1b22c8b325d` |
| Workflow | `.github/workflows/isolated-worker-qualification-push.yml` |
| Workflow file blob SHA | `6ca181b5edb5e4bfcdce0981761c09a03e56b65a` |
| GitHub Actions run / attempt | `50782047807` / `1` (success) |
| Job ID | `156710609374` |
| Artifact ID / size | `17427829983` / `1141` bytes |
| Artifact ZIP SHA-256 | `sha256:15e41c5deaebf4d377a37ac613d52d7cdef8b34a2cc53040f4a6e83556627c98` |
| `proof.json` SHA-256 | `sha256:494a864cb80d0aab562fb0587f1ea50ad966a00a83e239f0d16d5d5e286d8720` |
| Internal `evidence_digest` | `sha256:6954e89277a736de321a9f9a1234724c981403d52c5cb6318d65e69cd28f04fc` |
| Config digest | `sha256:43c31414d7f7fb270f58e1d83d6faffb0ec04a8397fa1300fedaf104d22f3343` |
| Runtime config digest | `sha256:c74ce9867e6041843627a06c80344ac329833dba8a508293087e50cd91245440` |
| Container image | `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14` |
| Challenge nonce | `qual-GM1lMQP3u4P3x-gFgAHy_r2I` |
| Validity (not extended) | `2026-12-21T10:38:04Z` → `2026-12-22T10:38:04Z` |
| Controller ingestion | `PROOF_PENDING_REVIEW`; proof object equals authenticated downloaded bytes |
| Independent reviewer | Kai / ChatGPT (separate reviewer) |
| Independent verdict | `PASS_WITH_NON_BLOCKING_FINDINGS` (bounded synthetic isolation) |
| Durable state after review | `QUALIFIED` |
| Operational approval | Request `APR-6427385a` pending owner; `approved: false` |
| Probe checks | 7/7 true: filesystem_confinement=True, cross_project_isolation=True, credential_absence=True, network_restricted=True, resource_limits=True, process_termination=True, cleanup_verified=True |

Evidence: `reports/round23-qualification-proof-QUAL-0002.json`,
`reports/round23-qualification-evidence-qual0002.json`.

Operational acceptance remains BLOCKED pending separate owner operational approval, an approved
operational trigger publication, and actual restricted Agent Bridge-to-isolated-worker roundtrip.
No production workers, live providers, `harness_llm` or external-project execution enabled.
