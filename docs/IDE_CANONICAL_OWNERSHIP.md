# Canonical IDE ownership (WP-AONE-IDE-001)

**Status:** inventory completed; ownership decision recorded; versioned integration contract and convergence work pending.

## Decision

Aetherius ONE is the canonical active IDE and engineering development environment. IDE-Workspace is a preserved predecessor. Aetherius OS must consume versioned Aetherius ONE components/services rather than maintain a divergent complete IDE. Historical source repositories are not deleted or rewritten.

## Sources inspected

- **Aetherius ONE `ide/`** — 273 files: 271 integrated migration-baseline files plus `WORKSPACE_MIGRATION_PROVENANCE.md` and `workspace_state.ts`. React/TypeScript workspace with `CodeEditor`, `FileExplorer`, `Terminal`, task/model centers, Genesis bridge/supervisor UI, workspace state and integration bridge clients/tests.
- **Archived IDE-Workspace** — 289 preserved archive files: `workspace/app` 115, `references/vibe-prototype` 43, archive-only visuals 18, `workspace/integration` 13, plus docs and predecessor scripts. Preserved under `migrations/consolidated/ide-workspace/` with canonical migration and destination-evolution records.
- **Pi-Agent archive** — historical harness/workspace capabilities; preserved under `migrations/consolidated/pi-agent/`.
- **Aetherius OS** — inspected roots/apps/components: app-oriented OS shell with `aetherius-terminal`, `aetherius-textEditor`, `aetherius-source`, `aetherius-remote`, `aetherius-taskManager`, `aetherius-preview`, native `src-tauri` shell and `components/apps/Terminal.tsx`. No complete independent IDE core was identified in the inspected paths.

## Ownership matrix

| Component | Authoritative owner |
| --- | --- |
| IDE core and workspace management | Aetherius ONE |
| Code editor and language integration | Aetherius ONE |
| AI-assisted development interface | Aetherius ONE |
| Engineering project management | Aetherius ONE |
| Universal language and file interfaces | Shared AUIE contracts |
| Harness and qualification interfaces | Shared UHEF contracts |
| Autonomous engineering lifecycle | Ergynth |
| Governed execution | Agent-Bridge |
| Agent communication | Agent-Bridge-Comm |
| Collective intelligence | Hive Mind |
| AI models and reasoning | Genesis |
| Native runtime and OS integration | Aetherius OS |
| Programme-level coordination | Projects Pi |

## Duplicate / superseded items

- IDE-Workspace `workspace/app` → absorbed into canonical Aetherius ONE `ide/workspace/app`; dependency updates are now authorized through `DESTINATION_EVOLUTION.json` (EVO-IDE-000001/000002).
- Aetherius OS terminal/text-editor/source app surfaces → converge to thin OS wrappers consuming canonical Aetherius ONE components; OS-specific native integration stays in Aetherius OS.
- Pi-Agent workspace/UI pieces → informational archive only.
- IDE-Workspace `references/vibe-prototype` and visuals → archive-only reference; 18 visual files intentionally excluded from active destination.

## Capability gaps recorded

- Present/partial: file explorer, code editor UI, terminal UI, workspace state, task/model centers, Genesis/supervisor UI, bridge integration and tests.
- Missing/unqualified: LSP diagnostics/completion, debugger/DAP and profiling, Git/PR panels, extension/plugin/MCP host, testing/verification/evidence UI integration, scientific/visual/database/API/hardware studios, full cross-device/native qualification.

## Next executable work

1. Define the versioned Aetherius ONE IDE component API and compatibility policy.
2. Define shared AUIE file/language capability contracts and UHEF qualification interfaces.
3. Converge Aetherius OS app shells onto canonical Aetherius ONE components without deleting historical sources.
4. Map IDE capabilities to permanent requirements and submit bounded candidates to independent verification.

Machine-readable inventory: `registry/IDE_CAPABILITY_OWNERSHIP.json`.
