# Stage 37 — Reconciliation report (pinned deep-dive baseline)

Baseline: `jayprophit/Aetherius_One` `cadfc4efd92ca762318a31e4334b539f2bd7c1a735995091e0ae0a493c1ef965`
(`docs/reports/deep-dive-2026-12-25/`). Validation workflow run **51802464410**
(`validate`, push, head `cadfc4ef...`) verified **success** via GitHub API.
This report corrects the published inventory from its own machine-readable artefacts;
it does not claim runtime verification of the ecosystem.

## 1. Corrected aggregate metrics (from symbol_summary.json)

| Metric | Published table | symbol_summary.json sum |
| --- | ---: | ---: |
| exports | 9102 | 9112 |
| env_vars | 286 | 290 |

All other table values match the summary: classes 6,345; functions 7,628; methods 22,413;
routes 532; SQL tables 782; Rust traits 60; hooks 2,219; repositories 14; paths 23,093;
symbol-bearing files 6,309.

## 2. Path / file / directory reconciliation

- FULL_FILE_INDEX counts **directories** as paths. Verified from pinned tarballs:
  Poietek 1,106 paths = 955 files + 151 directories; Universal-Bridge 196 paths = 157 files + 39 directories.
- `catalog.file_count` sums files across every extraction root, so overlays double-count;
  `summary.paths` is a different (index-derived) number. Both are preserved rather than mixed.
- Catalog repos absent: Poietek and Universal-Bridge (1,302 indexed paths combined).
- Aetherius-OS catalog symbol paths include `tools/knowledge_headless.py`, not in FULL_FILE_INDEX;
  Agent-Bridge includes `test_json_registry_validation.py`, not in FULL_FILE_INDEX.

## 3. Genesis discrepancy (127 paths vs 133 symbol-bearing files)

`{genesis_json}`

Root cause: the symbol extractor merged the canonical Genesis worktree with the
`migration/stage/GEN_SCOPE` overlay. 64 files under `migrations/consolidated/genesis-model`
plus 3 restore scripts are migration copies, not canonical Genesis sources. Canonical
(non-migration) Genesis has 66 symbol-bearing files, 123 classes, 167 functions and 84
constants; the migration overlay contributes 67 files, 108 classes, 179 functions and 87
constants. Additionally, the pinned GitHub tree `5dfa029e` (307 blobs + 38 trees) differs
from the 127-path index (188 blobs not indexed, 8 index entries absent from that commit),
which confirms mixed snapshot provenance that the next extractor run must pin explicitly.

## 4. Method-cap correction

40 classes/lists were at the extraction cap behaviour; 10 classes ended exactly at **40**
methods (maximum listed anywhere). AST recounts confirm 9 classes exceed 40, hiding **129**
methods; largest is `ComprehensiveValidator` (113 actual methods). Pi-Agent could not be
recounted because `jayprophit/Pi-Agent` returned **HTTP 404** during this review.

## 5. Poietek and Universal-Bridge (new pinned extraction)

Pinned revisions: Poietek `6917206379a47740cc9559a349006b0d12a52b35`,
Universal-Bridge `c7be53bfbd03206daaac39194fe0c44e24032519`.

| Repo | Paths (dirs+files) | Files | Symbol-bearing files | Key extracted declarations |
| --- | ---: | ---: | ---: | --- |
| Poietek | 1,106 (151+955) | 955 | 849 | 71 classes, 792 interfaces, 322 types, 952 functions, 351 arrow functions, 62 exported consts, 36 components, 5 hooks, 47 route paths, 390 test declarations, 44 SQL tables, 9 Rust structs, 29 Rust fns, 4 Solidity contracts, 21 env vars |
| Universal-Bridge | 196 (39+157) | 157 | 132 | 132 C++ classes/structs, 32 enums, 38 namespaces, 267 functions, 288 qualified calls, 1,132 fields, 4 SQL tables, 20 env vars |

Per-file raw SHA-256 and Git blob SHA-1 are recorded separately in the detail artefact
(`poietek-universal-bridge-symbols.detail.json.gz`); no caps were applied. Poietek has 70
TSX files, 49 JS, 15 Rust, 15 MJS, 7 C++, 3 C headers; Universal-Bridge has 22 C++, 19 HPP.

## 6. Historical duplication and retirement evidence

- Aetherius-OS 4,709 symbol paths: `legacy-imports` 3376 (71.7%), `migrations/consolidated` 152,
  estimated current-source symbol paths 1181 (25.1%). Legacy projects: Veyra 1,471;
  aetherial-platform 688; Aetherial 635; aetherium 390; Niche 120.
- Pi-Agent: 178/179 symbol paths are exact-path duplicates of Aetherius_One files; only unique
  path is `verification/migrations/2026-12-25/history/restore_verify.py`; repository is now 404.
- Genesis-Model: all 64 symbol paths duplicate Genesis paths.
- Cross-repository class-name collisions: 446 names; basename collisions: 500 (duplicate-review
  candidates, not proof of duplication).
- Legacy/migration code is preserved and classified, not deleted.

## 7. Mechanism candidates mapped to source evidence (lifecycle level 1)

All mechanisms below are **Discovered/Registered candidate evidence only** (level 1 of the
12-level lifecycle). None were executed in this review; runtime and independent acceptance remain open.

| Candidate key | Name | Layer | Evidence files/symbol matches | Provisional existing requirement IDs | Sample evidence |
| --- | --- | --- | ---: | --- | --- |
| virtual-low-bit-accelerator | Virtual Low-Bit Accelerator | compute | 8 | REQ-p18-model-fabric, REQ-p17-service-primitives | Aetherius_One:harness/lowbit.py |
| adaptive-precision | Adaptive precision routing | compute | 3 | REQ-p18-model-fabric, REQ-p20-worker-profiles | Aetherius_One:harness/lowbit.py |
| native-hive-mind | Native Hive Mind (Genesis) | cognition | 2 | REQ-p18-model-fabric, REQ-p20-worker-profiles | Genesis:genesis_model/native_hive.py |
| provider-neutral-hive-mind | Provider-neutral Hive Mind (Aetherius ONE) | orchestration | 5 | REQ-p20-worker-profiles, REQ-p18-model-fabric, REQ-p21-sandbox-runners | Aetherius_One:harness/hive_mind_orchestrator.py |
| native-kernel-scheduling | Native kernel scheduler | kernel | 4 | REQ-p24-service-orchestrator, REQ-p17-owned-state | Aetherius-OS:native/kernel/include/aether/sched.h |
| kernel-security | Kernel capability and syscall security | security | 5 | REQ-owner-full-control, REQ-p17-owned-state, REQ-p17-verification-continuity | Aetherius-OS:native/kernel/include/aether/syscall.h |
| virtual-hal | Virtual HAL | platform | 3 | REQ-p21-sandbox-runners, REQ-desktop-capability-fabric | Aetherius-OS:kernel/compute/aetherius_kernel/hal.py |
| distributed-computing | Distributed computing and node transport | execution | 8 | REQ-p21-sandbox-runners, REQ-cloud-persistent-exec | Agent-Bridge:nodes/node_transport.py |
| virtual-cloud | Virtual cloud and execution cells | execution | 5 | REQ-cloud-persistent-exec, REQ-p20-worker-profiles | Aetherius-OS:tools/mesh_network.py |
| second-brain | Second Brain, Obsidian and Graphify | knowledge | 6 | REQ-context-layers, REQ-p19-skill-discovery, REQ-p19-skill-packages | Aetherius-OS:.opencode/plugins/graphify.js |
| digital-organism | Digital organism runtime | genesis | 5 | REQ-p18-model-fabric, REQ-p17-artifact-library | Genesis:genesis_model/organism_sim.py |
| evolutionary-intelligence | Evolutionary and learning mechanisms | genesis | 5 | REQ-p18-model-fabric | Genesis:genesis_model/metacognition.py |
| communication-protocols | Messaging and agent protocols | protocol | 8 | REQ-p27-multichannel-messaging, REQ-mcp-adapter-boundary | Aetherius-OS:tools/audf_protocols.py |
| platform-applications | Platform applications and services | apps | 5 | REQ-p23-chat-work-depths, REQ-desktop-capability-fabric | Genesis:genesis_model/platform_services.py |
| ide | IDE, workspace and engineering harness | tooling | 9 | REQ-ide-genesis-task-loop, REQ-p21-test-impact, REQ-p16-registry | IDE-Workspace:references/vibe-prototype/aetherius-ide/src/components/CodeEditor.tsx |
| scientific-computing | Scientific and materials computing | science | 5 | REQ-mat-claim-registry, REQ-refmap-followup | MAT:scripts/ame2020.mjs |
| rea-knowledge-template | Hive Mind REA knowledge template | knowledge | 6 | REQ-context-layers, REQ-p19-skill-discovery | hive-mind-rea-template:.opencode/plugins/graphify.js |

Keyword facts verified in the catalog: `NativeHiveMind` (Genesis `genesis_model/native_hive.py`);
`UniversalHiveMind` (`harness/hive_mind_orchestrator.py`) and `UniversalHiveREA`
(`harness/hive_mind_rea.py`) in Aetherius_One; `PrecisionRouter` in `harness/lowbit.py`;
`ProgrammeControlStore`, `RequirementsEngine`, `RequirementsAuthority`, `ProgrammeRunner`,
`ContinuousController`, `TaskBoard`, `WorkflowEngine`, `AgentRuntime`, `ToolBoundary`,
`ToolRegistry`, `WorkspacePolicy`, `BudgetService`, `JsonExecutionStore` in Aetherius_One
harness; `BinaryKernel`, `TernaryKernel`, `ComputeKernel`, `TriComputeBridge` in
`kernel/compute/aetherius_kernel`; Graphify plugin files present; **no path or symbol contains
Obsidian or SecondBrain**.

## 8. Issues register

| ID | Severity | Status | Title |
| --- | --- | --- | --- |
| F037-001 | medium | resolved_in_report | Published summary table disagrees with published symbol_summary.json |
| F037-002 | low | resolved_in_report | Path counts include directories, not only files |
| F037-003 | high | mitigated_with_new_evidence | Poietek and Universal-Bridge had zero extraction in the catalog |
| F037-004 | high | resolved_root_cause | Genesis 127 paths vs 133 symbol-bearing files |
| F037-005 | medium | open | Symbol catalog includes paths missing from FULL_FILE_INDEX (overlay leakage) |
| F037-006 | high | reproduced_and_quantified | Class method lists are capped at 40 |
| F037-007 | high | quantified | Aetherius-OS symbol counts are dominated by historical imports |
| F037-008 | high | quantified | Predecessor duplicate candidates and inaccessible Pi-Agent repository |
| F037-009 | medium | open | Catalog lacks per-file Git blob and raw-content digests |
| F037-010 | medium | partially_mitigated | Static extraction only; no compiler/AST semantics for C++/TS/Rust |
| F037-011 | info | recorded | Mechanism candidates exist statically; no runtime qualification |

## 9. Honest verification boundary

- Confirmed by API: baseline commit, file sizes/SHAs, workflow run 51802464410 success.
- Downloaded and parsed: symbol_summary.json, symbol_catalog.json.gz, FULL_FILE_INDEX.md,
  repo_stats.json; tarballs for Poietek and Universal-Bridge; specific capped-class sources.
- New extraction is static (Python AST + line/regex for other languages) with no runtime,
  compiler semantic or call-graph qualification for the 12 catalog repositories.
- No requirement was accepted; the 620-record crosswalk baseline remains unlocated.
- No source code in Aetherius_One was changed in this review, only reconciliation artefacts
  and evidence are added. No paid resources used; no repositories deleted.
