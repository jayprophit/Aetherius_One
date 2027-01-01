# Aetherius ONE — Unified Engineering, Development and Autonomous Orchestration Environment

> Stage 31 scope restoration: this README restores the intended architectural scope while distinguishing target capabilities from implemented and verified functionality. Historical README preserved in `docs/historical/README_PRE_STAGE31.md`.

## Mission

Aetherius ONE is the provider-neutral engineering harness, development environment, visual development system, orchestration layer and verification system for the Aetherius ecosystem. It executes the continuous engineering loop across local, remote, isolated, cloud and simulated environments, and coordinates Hive Mind roles, shared registries, evidence and verification.

It is not merely a repository for Pi-Agent or IDE-Workspace migrations; those are absorbed components of the broader engineering environment.

## Ecosystem relationships

- **Aetherius ONE (this repository)** — engineering control plane, IDE, visual development, harness, autonomous teams, verification and execution fabric.
- **Genesis** — native intelligence/digital organism and orchestration mechanisms.
- **Aetherius OS** — universal computing ecosystem and applications.
- **Agent Bridge** — authenticated tool, protocol, hardware and worker interoperability.
- **Agent-Bridge-Comm** — versioned communication, acknowledgements and engineering handoff evidence ([source](https://github.com/jayprophit/agent-bridge-comm)).
- **Hive Mind** — intended permanent portfolio coordinator and local-first REA stack; Projects Pi remains the interim portfolio conversation pending qualification ([owner direction and candidate contract](https://github.com/jayprophit/hive-mind/pull/6)). Native collective features in this repository remain separately scoped; neither their presence nor this description establishes deployed cross-repository orchestration.
- **MAT / Codex** — scientific and materials intelligence.

## Complete target scope (preserved; not all implemented)

| Area | Required coverage |
| --- | --- |
| IDE | Complete software development environment (editing, workspace, repository operations, debugging, terminals, build/test systems) |
| Visual development | Drag-and-drop blocks, no-code, low-code, manual and AI-assisted development |
| Harness engineering | Complete request-to-verified-result lifecycle, evidence capture, qualification |
| Execution fabric | Local (iPad/Pi), GitHub Actions Linux x64/ARM64, Windows, macOS, QEMU/OVMF, remote/cloud/edge/isolated workers, container/WASM candidates |
| Orchestration | Independent provider-neutral Hive Mind, Singular Mind, Smart Mesh; persistent missions, task leases, heartbeats, dependency-aware scheduling |
| AI interoperability | Provider-neutral models, tools and routing; local-first with authorised remote fallback |
| Engineering | Software, hardware, firmware, scientific and experimental development |
| Knowledge | Second Brain, Obsidian-compatible notes, Graphify-compatible graph, permanent registries, headless export and pending-sync queue |
| Automation | Durable missions, autonomous specialist teams, continuous engineering, checkpoint recovery |
| Verification | Evidence capture, tests, CI, security scans, independent review packages and qualification gates |

## Current implemented and migrated content

- Programme control store (`harness/programme_control.py`) with tasks, leases, heartbeats, optimistic revisions, event journal, dependency-aware queue; tests in `harness/tests/test_programme_control.py`.
- Programme registries: `programme/TASKS.json` (158 tasks), `programme/TASK_EXECUTION_CHECKPOINT.json`, `programme/review-packages/` (110 review packages prepared), `programme/policies/POL-RESOURCE-0001.json`, `programme/reconciliation/` (authorisations, programme state, session knowledge manifest).
- Migrated Pi-Agent and IDE-Workspace snapshots/components under `migrations/consolidated/` and integrated harness/IDE trees; 620-requirement registry `registry/REQUIREMENT_CROSSWALK.json` (exact Pi-Agent fd11f78 recovery, blob f659042).
- Authoritative programme registries: WORK_PACKAGES, CROSS_REPO_PROGRAMME, REPOSITORY_RETIREMENTS, EXECUTION_ENVIRONMENTS, COMPETITOR_RESEARCH, repository skill/agent/harness modules.

## Not yet complete / unverified

- Full IDE functional integration qualification (BLK-014); full autonomous background operation is not claimed—only actual CI/local executions are evidence.
- Visual development completeness, all execution fabric candidates (Codespaces/Crabbox/containers/WASM/Colab/Kaggle), hardware-in-the-loop and many task types remain queued/target.
- MAT/Genesis/Agent-Bridge integration tasks remain open; independent acceptance 0/620 requirements and 0/46 AUDF findings.
- Review packages prepared (110) await Kai decisions; no verdicts are pre-populated.

## Documentation navigation

- `programme/` — tasks, control state, policies, review packages, reconciliation records.
- `registry/` — authoritative machine-readable registries.
- `harness/` — engineering harness and programme control code/tests.
- `migrations/consolidated/` — absorbed Pi-Agent/IDE-Workspace source archives, metadata, verifiers.
- `docs/historical/README_PRE_STAGE31.md` — pre-expansion README preserved.
- `docs/scope/COMPLETE_PRODUCT_SCOPE.md`, `docs/architecture/MASTER_ARCHITECTURE.md`.

## Licensing, provenance, verification

AGPL-3.0-or-later (see repository licence); preserved third-party notices/provenance. Owner authorisations and standing merge authority recorded in `programme/reconciliation/OWNER_AUTHORIZATIONS.json`. POL-SCOPE-0001 is registered in `registry/POL-SCOPE-0001.json`; Scope register in `registry/SCOPE_REGISTER.json`. Verification evidence is in committed CI runs, task evidence digests and review packages.
