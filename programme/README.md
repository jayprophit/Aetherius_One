# Stage 23 — programme synchronisation checkpoint (Aetherius_One)

This directory centralises cross-session programme evidence recovered from sibling Pi sessions
(29745 engineering-knowledge, 32772 inventory, 21271 GMR/repos, 27053 handoff registries,
38543 round-3 AUDF, 38848 tracking audit) into Aetherius_One.

## Authoritative 620-requirement registry

Recovered from `jayprophit/Pi-Agent` commit `fd11f78440f42cb9cada05e0b3a483f9aec09e01`,
`registry/REQUIREMENT_CROSSWALK.json`, git blob `f65904284c465fb53ffef44940ff050458f3cec8`,
620 records. The copy in `registry/REQUIREMENT_CROSSWALK.json` at Aetherius_One commit
`4ac81a56...` has the same blob SHA; it is accessible independently of Pi-Agent.
`programme/recovered/REQUIREMENT_CROSSWALK.recovered-fd11f78.json` is the recovered copy.

## Contents

- `reconciliation/PROGRAMME_STATE.json` — unified metrics, typed requirement universes,
  contradiction resolutions, blockers, next executable packages.
- `reconciliation/SESSION_KNOWLEDGE_MANIFEST.json` — 39 recovered artifacts with source
  session/path and SHA-256 digests.
- `registries/` — GMR master items (3,433), GMR audit family, GMR v1.4 (38848), AOS capabilities
  (197), completion gates (21), gap register (29745), capability crosswalk.
- `tracking/` — session 38848 deterministic tracking pack (620 requirement register,
  completion/coverage reports, gap/blocker/evidence/execution registers, master registry,
  architecture tree, progress history, CP-0019).
- `knowledge/checkpoints/` — 18 engineering-knowledge checkpoints from session 29745.

## Boundaries

- Copies preserve source content; statuses and verification claims are unchanged.
- No protected branch merges, no repository deletions, no paid resources.
- Independent acceptance remains 0/620 requirements and 0/46 AUDF findings.
- Merged Obsidian/Graphify headless export is published in Aetherius-OS
  `stage23/programme-sync-2026-12-25` under `docs/second-brain-merged` and remains
  `pending_obsidian_graphify_sync`.
