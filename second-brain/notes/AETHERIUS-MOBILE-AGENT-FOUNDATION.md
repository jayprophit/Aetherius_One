# Aetherius Mobile Agent Foundation zip (17 Dec 2026) — inspected 19 Dec 2026, registered not built

**File:** `attachments/Aetherius_Mobile_Agent_Foundation_2026-12-17.zip` (12,628 bytes) — opened read-only this session; contents listed and read:
| Entry | What it is |
|---|---|
| `AETHERIUS_MOBILE_AGENT_V1.md` (16.6 KB) | "Aetherius Mobile Agent — architecture and execution contract (proposal v0.1)": purpose/non-goals, reference research + clean-room rule, proposed architecture, backend capability contract, 20 feature IDs + priorities, REA/Craft workflow, safety/privacy gates, delivery sequence with acceptance gates, first vertical slice |
| `IMPLEMENTATION_HANDOFF.md` (3.9 KB) | "Pi implementation handoff — Aetherius Mobile Agent (M0 → M1)": add mobile-first UI + device-capability layer **to `jayprophit/IDE-Workspace`**; Genesis agent authority + Agent-Bridge execution authority preserved; work order = inspect IDE default branch, branch `feature/mobile-agent-foundation` (never master), add M0 proposal + manifest under `docs/mobile/`, then M1 vertical slice reusing Bridge APIs; keep Genesis PR #2 untouched |
| `MOBILE_AGENT_CAPABILITIES.json` | versioned feature/adapter manifest: lifecycle PROPOSED, implementation_state NOT_IMPLEMENTED, device_tests NOT_RUN; owner repo IDE-Workspace, agent repo Genesis, runtime repo Agent-Bridge, governance repo Aetherius-OS; adapter ids incl. android-app, termux, ios-ipados, remote Bridge |
| `PROTOTYPE_VERIFICATION.md` | M0 pure capability-contract prototype record (Node v22.16.0, TS 5.8.3) — explicitly "separate unintegrated prototype, does not run commands or speak to Termux" |
| `prototype/capability.ts` + `.node.test.mjs` | small capability-label prototype + node test |

**Decision (senior dev):** this is a **proposal for the IDE-Workspace repo**, not for Pi-Agent. It is NOT rebuilt here; it is registered so nothing is lost:
- Its 20 feature IDs / adapter manifest stay its own; reference them from `registry/COMPONENT_MAP.yaml` and `docs/TODO.md`.
- Before any implementation: audit current `IDE-Workspace` branch state (remote was on `master`, last push 2026-12-18 — per handoff, never commit new dev to master) and reconcile the proposal with what IDE already has.
- Nothing in the zip has been executed or copied into Pi-Agent.
**Status:** 🔵 owner/project-track item (IDE-Workspace), registered, not built. Needs a later session focused on IDE-Workspace with your approval to touch that repo.
