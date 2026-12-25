# Aetherius ONE status

## Implemented / published in this migration batch
- Full Pi-Agent source archive at `9e64c8e852bbbad729dc4a1a194813883d29c5cd` preserved under `migrations/consolidated/pi-agent/`.
- SHA-256 source manifest (568 files), branch/ref snapshot, 12 issue/PR metadata records, release metadata (empty) captured.
- Authoritative Pi-Agent harness (`harness/`), registries (`registry/`), agents/extensions/skills/web paths, CI workflows and root configuration copied into Aetherius_One consolidation branch while preserving functional paths.
- AGPL-3.0 licensing boundary and third-party notice files added; no relicensing performed.

## Not yet complete / blockers
- Complete Git object history backup and independently verified restoration for Pi-Agent are still outstanding (archive + metadata captured so far).
- Pi-Agent retirement requires independent review; source repository is not deleted.
- Historical requirements audit against the 620 requirements and 280 research candidates is pending.
- Logical Aetherius ONE directories such as `core/`, `providers/`, `protocols/`, `evaluation/`, `business/` are target structure, not completed functionality.
- Protected-branch integration and CI qualification of the migrated harness at Aetherius_One are pending.
- Other five consolidation retirements remain pending.
- Universal financial, commerce, education and employment capabilities remain programme scope, not implemented in this batch.
