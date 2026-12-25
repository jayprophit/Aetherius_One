# Universal visual development and Touch OS foundation

## 1. Owner-original lineage

The Touch OS concept is recovered from the owner's historical "Build touch-first OS" / spatial
operating interface material preserved in:

- `Aetherius-OS/docs/GENESIS_SPATIAL_OS_CONVERSATION_2026-09-17.md`
- `Aetherius-OS/docs/GENESIS_SPATIAL_OS_HANDOFF.md`
- matching historical copies in Genesis docs.

The Aetherius-OS source registry records the original prompt source
`Documents/master prompt/project/touch os.txt` with title "GENESIS — SPATIAL OPERATING INTERFACE"
and SHA-256 digest `bc11cbc086a5c2e4c0c9dbe5e60cccd0da368e187545b3e63e38789071e3f80b`. The original
external prompt file itself is not stored as a separate file in the current repository; only the
recorded source metadata and recovered conversation/handoff documents were inspected in this pass.

The original interaction model remains authoritative for Touch OS: unified pointer input (touch,
stylus/pen, mouse/trackpad, keyboard), touch/spatial gestures, Architect Mode representing real
system relationships, accessibility alternatives, workspaces, grouping and permissions. Fictional
inspiration is not copied as protected artwork or assets.

## 2. Implemented vertical slice in Aetherius ONE

### Canonical graph IR

`harness/visual_studio.py` implements schema `aetherius-visual-graph/v1` with:

- project identity and development mode (`no_code`, `low_code`, `full_code`, `touch_first`,
  `gesture`, `voice`, `ai_assisted`, `autonomous_ai`, `hybrid`, `spatial`);
- nodes with permanent node IDs, block ID/version, typed parameters and canvas positions;
- edges with ID, source/target ports and connection type (`data`, `execution`, `condition`,
  `feedback`, `ai_delegation`, `security`, `physical`);
- `switch_mode()` preserves graph data while recording mode-history entries; it does not require
  rebuilding a project.

### Block registry

`BlockRegistry` provides versioned, extensible block definitions with permanent IDs, category,
typed inputs/outputs, parameter schemas, action permission, purity, cost metadata, licence,
provenance, tests and executable status. Every block marked `executable` has a real callable and
is invoked by the engine; no decorative block is treated as executable.

Implemented Phase 1-2 blocks:

| Category | Blocks implemented |
| --- | --- |
| Data | `core.data.constant` |
| Logic | `core.logic.if`, `and`, `or`, `not`, `equals` |
| Control | `core.control.gate` |
| Mathematics | `add`, `subtract`, `multiply`, `divide`, `sum`, `compare` (finite-number checks, divide-by-zero rejection) |
| Variables | `set`, `get`, `delete` over persistent execution variables |
| Files | `read_text`, `write_text` with workspace confinement and `read_file`/`write_file` policy actions |
| AI | `core.ai.invoke` calling an explicitly registered local/authorised adapter only; no paid provider default |
| Testing | `assert_true`, `assert_equal` |
| Interfaces | declarative `text`, `button`, `panel` component descriptors |

Two non-executable blocks are explicit:

- `core.code.custom` — preserves unsupported source verbatim; execution is refused and must go
  through an authorised code execution harness. No lossless code-to-block conversion is claimed.
- `core.quantum.circuit` — specified only; no executable backend is attached.

Other domains (hardware, robotics, ternary/quantum execution, materials, business, finance,
blockchain, audio/video, games, manufacturing) are not shipped as fake executable blocks. They
remain block-library backlog / research work until backed by real implementations and tests.

### Validation and execution

`validate_graph()` enforces:

- exact schema, valid project and development mode;
- known block/version and parameter schema/type validation (rejects non-finite numbers);
- unique node/edge IDs; no self-loops;
- typed port compatibility and connection-kind/port compatibility;
- cycle rejection; controlled feedback only on pure blocks with bounded `max_iterations` 1..100;
- deterministic topological execution order.

`VisualExecutionEngine.execute()`:

- refuses non-executable blocks before side effects;
- authorises every node up-front through the migrated authoritative `Policy.check(agent, action)`;
- for `needs_approval` actions, consumes an owner approval through the migrated `Approvals` service
  (fail-closed if missing, rejected or already consumed);
- executes real block implementations in dependency order, with bounded feedback passes;
- confines file blocks to the configured workspace (rejecting absolute paths and `..`/symlink
  escapes) and enforces a 1 MB text limit;
- returns outputs, final variables, execution trace and pass count.

No competing permission, budget, approval or execution authority is introduced. Paid AI/provider
activity remains zero by default; `core.ai.invoke` requires an injected adapter and currently has
no paid provider bundled.

### Touch / drag-and-drop browser editor

`visual-studio/index.html` is a dependency-free browser editor (no CDN, no React Flow vendoring)
implementing:

- block library search and drag/drop or tap-to-add onto a canvas;
- pointer-event node dragging (mouse, touch, stylus-compatible);
- typed port connection creation with immediate mismatch rejection;
- connection-kind selection including bounded feedback edges;
- property inspector for block parameters;
- pan, zoom (ctrl/meta wheel), selection, delete, undo/redo;
- development-mode switching preserving nodes/edges;
- canonical graph JSON export/import and local draft save.

This editor produces the shared canonical graph; execution is intentionally performed by the
authoritative Python harness rather than a second JavaScript execution engine. Automated browser
qualification (Playwright/Selenium) has **not** been run in this pass because the iPad execution
environment has no Node/browser test runner; browser-based UI tests remain a required CI work
package.

### Durable project history

`VisualProjectStore` uses the migrated `JsonStore` document `state/visual_projects.json` for
versioned save, load, revision listing and rollback. It stores graphs, not execution authority.

## 3. Cross-project responsibility

| Project | Responsibility | Current status |
| --- | --- | --- |
| Aetherius ONE | canonical graph, registry, compiler/validator, execution integration, visual editor foundation | Phase 1-2 vertical slice implemented |
| Aetherius OS | Touch OS interaction, visual system configuration, native/OS shell, spatial gestures | recovered lineage documented; implementation in OS still outstanding |
| Genesis | intelligent block generation/planning via optional adapters and native Hive Mind | optional adapter seam implemented in engine; Genesis integration not yet qualified |
| Agent Bridge | external tools, APIs, devices and protocols as block actions | not yet integrated; future block adapters required |
| MAT/Codex | scientific/materials blocks, equations, experiments, knowledge graphs | not yet integrated; no fake scientific executability claimed |

## 4. Security boundary

- Every block action is evaluated by the existing `Policy`; unknown actions deny by default.
- Consequential actions requiring approval consume the existing owner `Approvals` grant.
- File blocks are workspace-confined.
- Visual graphs cannot bypass execution security: validation and authorisation occur in the
  authoritative Python engine, not in the editor UI.
- Imported templates/AI-generated graphs must pass the same validation and permission gates;
  marketplace signing/sandbox/vulnerability scanning remains future work.
- No live financial, deployment, hardware or external-network action is enabled by this slice.

## 5. Qualification and limitations

Implementer self-tests: `harness/tests/test_visual_studio.py` covers registry integrity, typed
validation, cycles/feedback bounds and purity, real arithmetic/logic/variable/file blocks,
workspace escape denial, policy denial, owner-approval consumption, optional AI adapter, UI
descriptors, non-executable rejection, mode switching and durable project rollback.

Not yet qualified:

- independent acceptance (AUEH/Kai);
- automated browser/touch usability, accessibility and cross-device testing;
- React Flow/other candidate adoption and licence/security audit (no third-party dependency was
  added in this slice);
- full Blockly-style block language, visual debugger, code generator, templates/marketplace;
- Agent Bridge/Genesis/Aetherius OS/MAT domain adapters;
- native Touch OS integration and Parent/Child/Grandchild OS permission boundaries.

## 6. VS-F001–VS-F025 hardening pass

A subsequent security/integration pass remediated the independent Visual Studio findings and is
recorded in `docs/VS_F_REMEDIATION.md`. Key changes:

- every executable block now runs through the migrated authoritative `ToolBoundary.execute`
  with atomic request receipts, output schema validation, audit records and resource limits;
- non-zero block token costs are reserved and settled through `BudgetService` (default budget zero);
- execution requires a configured identity verifier and per-execution `actor_proof`; policy
  decisions other than exact `allow`/`needs_approval` fail closed;
- owner approvals are bound to exact graph digest, node ID, block version, parameters and feedback
  pass; all preflight checks run before any approval is consumed;
- required/duplicate input connections are validated; condition edges perform real downstream
  skipping; security/physical/AI-delegation connections have domain-specific validation and runtime
  behaviour; execution ports order start/end blocks;
- feedback uses per-edge limits and only repeats cycle-scoped pure nodes; policy/approvals are
  checked and consumed per pass;
- workspace file IO uses directory-fd traversal with `O_NOFOLLOW`, atomic temp+fsync+replace writes
  and `.bak` recovery copies;
- block versions are explicitly pinned; specialised data types enforce finite domain shapes;
  graph/node/output/time/size limits are enforced;
- visual project history requires authenticated actor ownership; execution receipts/checkpoints and
  non-feedback resume are persisted in the authoritative execution store;
- untrusted executable plugins are refused and reviewed plugins require owner approval bound to a
  provenance digest;
- an authenticated `VisualExecutionService.dispatch()` handler exposes validate/execute to a future
  browser HTTP client, and declarative UI blocks can be exported as a standalone interactive HTML
  artifact (partial application-builder scope).

Remaining gaps are explicitly tracked: full data-bound application builder/deployment, dedicated
Touch OS/voice/spatial runtime environments, OS-isolated third-party plugin execution, and automated
Playwright/browser/physical-device qualification.
