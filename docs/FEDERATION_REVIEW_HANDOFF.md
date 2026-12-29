# Local federation review handoff

`FederationOrchestrator.export_review_handoff(task_id)` exports a strictly
allowlisted digest-only record for a completed local `engineering.file_read`
task. It never dispatches, writes state, approves review or includes file text,
path, credentials or endpoint. It recomputes evidence and UTF-8 content hashes,
checks exact byte count, capability/IDs/destination/runtime, the current
ProgrammeControlStore completion and the exact completed federation request.
Only bounded ASCII identifiers and lowercase digests are exported. Ambiguous
duplicate-key or malformed persisted JSON, stale state or mismatched evidence
fail closed. The SHA-256 handoff digest covers canonical compact sorted UTF-8
JSON excluding the digest itself.

The scope is deliberately `verified-local-file-read-not-independent-acceptance`.
It is a local structural snapshot bound to existing authority, **not**
authentication, independent review, durable external provenance or a statement
about later task state. The consumer must obtain the expected handoff digest
through its own trusted channel.

Regression: `harness.tests.test_federation_review_handoff`.
