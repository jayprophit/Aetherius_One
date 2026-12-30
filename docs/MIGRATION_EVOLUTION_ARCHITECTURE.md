# Migration evolution architecture

**Status:** implemented framework (DEF-MIG-0001 / WP-AONE-MIG-001..005); independent acceptance pending.

## Three independently verifiable layers

1. **Immutable historical source archive** — original source revision, archive members, manifests, licences and historical digests. Preserved unchanged.
2. **Verified migration baseline** — `SOURCE_MANIFEST.json` records how each original file was transferred or mapped; its digest is pinned by the verifier CLI trust anchor and verifies both archive members and the target baseline.
3. **Authorized evolving destination** — active application files may receive dependency updates, security patches, refactoring, features and integrations only through explicit destination-evolution records rooted in the baseline.

Historical evidence is never rewritten to make current tests pass.

## Shared framework

`migrations/consolidated/migration_evolution.py` provides:

- `validate_legacy_pi_agent_entry` — preserves the existing Pi-Agent v1 nested `previous_destination` chain semantics.
- `verify_evolution_ledger` — validates a v2 ledger against baseline file digests and current destination bytes.
- `verify_evolution_ledger_with_observed` — additionally refuses unregistered extra files when the caller supplies the observed scope.
- `load_ledger` / `parse_ledger_bytes` — strict JSON with duplicate-key rejection and bounded size.

Both the Pi-Agent and IDE-Workspace migration verifiers consume this shared module.

## Destination evolution ledger v2

File: `migrations/consolidated/<migration>/DESTINATION_EVOLUTION.json` (optional; absent means exact baseline parity).

Header:

- `schema`: `aetherius.migration-destination-evolution/v2`
- `migration_id`: e.g. `ide-workspace`
- `baseline_manifest_sha256`: must equal the verifier trust anchor
- `records`: ordered list

Each record contains:

- `sequence` (strictly 1..N, detects reordering/missing rows)
- `evolution_id` (permanent `EVO-<MIGRATION>-<6 digits>`)
- `operation`: `add`, `modify`, `remove`, `rename` or `move`
- `category`: `dependency_update`, `security_patch`, `refactor`, `integration`, `generated_artifact`, `configuration` or `documentation`
- `source_paths` / `destination_path`
- `previous_sha256` / `resulting_sha256`
- `parent_evolution` (must equal the current lineage head for the path)
- `candidate_commit` (commit containing the resulting destination bytes)
- `justification`
- `requirement_ids`
- `authorization` (must use an owner authority prefix such as `standing-owner-authority:`)
- `qualification_evidence`
- `review_status`: `pending_independent_review`, `owner_reviewed` or `independent_accepted`

## What verification rejects

- Tampered archive chunks, archive members, source manifests or trust anchors.
- Destination changes without a matching evolution record.
- Wrong previous/resulting digests, missing or duplicate sequence numbers, duplicate evolution IDs.
- Broken or conflicting parent lineage, modifying removed paths, adding over active paths, invalid rename/move transitions, retired paths still present.
- Unauthorized, incomplete or unqualified records.
- Extra unregistered destination files when the caller supplies the observed scope.

## Boundaries

Verification is local cooperating-repository verification. It does not establish remote snapshot authenticity, ledger completeness against a compromised repository/verifier, semantic equivalence, source retirement, third-party licensing acceptance, or independent acceptance. Owner authorization is recorded text, not a cryptographic signature. Independent review remains required.

## Applying to future absorptions

Pi-Agent → Aetherius ONE keeps its legacy v1 ledger (validated through the shared module). IDE-Workspace → Aetherius ONE uses v2 destination evolution. Future absorptions (IDE Workspace → Aetherius OS, Poietek, Universal Bridge) must preserve an immutable archive and verified baseline and use the v2 ledger for destination evolution.
