# Aetherius ONE architecture

## Authoritative six-repository architecture
1. **Aetherius-OS** — Parent, Child and Grandchild OS builds, applications, shared OS services.
2. **Aetherius_One** — Unified AI platform, orchestration, Pi-Agent execution harness, AI teams, Polsia-style autonomous business layer.
3. **Genesis** — One unified standalone intelligence architecture: Genesis Model, Organism, Human, World, cognition, learning and native inference.
4. **Agent-Bridge** — Permission-controlled external execution, connectivity and interoperability.
5. **IDE-Workspace** — Universal development, engineering, debugging and deployment environment.
6. **Materials-Atlas-Table-Codex---MAT** — Materials, scientific knowledge, research and industrial engineering.

Genesis is not divided into Parent/Child/Grandchild models. Aetherius OS owns the three OS tiers; each tier hosts an appropriately authorised Genesis instance with separate identity, permissions, state and security boundaries.

## Aetherius ONE logical structure
The migration establishes the following logical destinations while preserving migrated functional paths:

- `harness/` — migrated Pi-Agent authoritative execution harness, requirements engine, programme runner, tools, security boundaries, budgets, workers, tests and schemas.
- `registry/` — authoritative requirements, research candidates, capability/patent candidates, cross-repo programme and provenance registries.
- `agents/`, `skills/`, `extensions/`, `web/` — agent/skill integrations and control interfaces.
- `migrations/consolidated/pi-agent/` — full preserved Pi-Agent source archive at exact revision `9e64c8e852bbbad729dc4a1a194813883d29c5cd`, SHA-256 manifests and metadata snapshots.
- `migrations/consolidation-2026-12-25/` — migration records.
- `core/`, `providers/`, `protocols/`, `workflows/`, `evaluation/`, `workers/`, `security/`, `integrations/`, `interfaces/`, `business/`, `hive-mind/`, `singular-mind/`, `smart-mesh/`, `engineering-knowledge/` — target logical areas to be populated incrementally through the engineering programme; not all are implemented yet.

## Three-part Aetherius OS release architecture
Parent development → sandbox/simulation → qualification → signed immutable release with SBOM/provenance → Child distribution → Grandchild canary rollout (2 → 5 → 10 users) → general release, with rollback and propagation stop controls. Parent source and signing authority are not exposed to Child/Grandchild environments.

## Current status
The Pi-Agent snapshot and harness paths are on the consolidation branch. Complete Git history object backup, authoritative branch merge, functional qualification of migrated mechanisms, retirement acceptance and population of unbuilt logical directories remain outstanding. Nothing in this file claims production readiness.
