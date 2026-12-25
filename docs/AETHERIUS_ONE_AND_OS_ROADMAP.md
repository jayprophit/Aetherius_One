# Aetherius ONE & Aetherius OS — owner direction and delivery roadmap

**Recorded:** 2026-12-22 · **Status:** PROPOSED (plan of record for the next build phase; nothing below is a claim of completion)
**Source:** owner direction in the 2026-12-22 session. This file records requirements and the honest current state; the requirement registries remain `registry/INFRASTRUCTURE.yaml` and the per-repo manifests.

## 1. Product definitions (owner direction)

| Thing | What it is |
|---|---|
| **Pi-Agent** | The foundation: harness, state, permissions, evidence, tasks, execution. Template foundation for Aetherius ONE, the IDE and Aetherius OS. |
| **Aetherius ONE** | An all-in-one agentic IDE like Google Antigravity: an advanced VS Code-class editor with built-in AI, agent teams, harness, plus a window to interact with a photorealistic 3D assistant. Uses the IDE as the interface and Pi-Agent/Agent-Bridge as the harness. |
| **Aetherius OS** | An operating system in the Omarchy sense: an opinionated Linux distribution (Arch base + desktop + Aetherius shell/services) with AI at the OS level, plus honest ternary/quantum compute research. Not a from-scratch kernel. |
| **Aetherius Cloud** | Supporting services: one account/login for every app, profile + data sync across devices, model gateway, sync/backup. |
| **Genesis / Genesis-Model / Genesis Human** | One build: model layer (Genesis-1), organism (identity/memory/lifecycle), human (canonical avatar, voice, embodiment). |
| **hive-mind REA template** | Cross-OS workstation/knowledge stack; to be absorbed into Genesis. |
| **IDE-Workspace** | The interface: IDE shell, supervisor dashboard, Genesis UI scaffold. |

## 2. Requirements (this phase)

| ID | Requirement | Honest state 2026-12-22 |
|---|---|---|
| R-OS-1 | Work on Windows, macOS, Linux, ChromeOS, Android, iOS/iPadOS, Raspberry Pi OS | **Web/PWA route**: Aetherius OS web shell deploys to GitHub Pages (workflow ready; Pages site must be switched on by owner) → runs in a browser/PWA on all of the above. **Native desktop**: Windows + Linux builds verified green; macOS build blocked only by GitHub runner capacity so far. **Android APK / iOS app**: need Android SDK + signing keys / Apple certificate (owner-gated). **Arduino**: not an OS target (microcontroller; only firmware/serial bridge possible). |
| R-OS-2 | One web URL for the web app | **LIVE (verified 2026-12-22):** owner enabled Pages (Source: GitHub Actions); deploy run `51126702640` success (build + configure-pages + upload + deploy); browser loaded `https://jayprophit.github.io/Aetherius-OS/` (title "Aetherius Shell", all app launchers rendered; Agent-Bridge/MAT show unreachable localhost — expected with no local backend). Assets served under `/Aetherius-OS/assets/…`; manifest/icons/sw relative → PWA scope OK. |
| R-OS-3 | Aetherius OS as an Omarchy-style distribution | Proposed: `os/arch/` archiso profile (Arch + Hyprland + Aetherius shell + Agent-Bridge + local model runtime), ISO built in CI. Not started. |
| R-OS-4 | AI at kernel/OS level; ternary and quantum | Existing `kernel/compute` is honestly labelled: binary `NATIVE_HOST`, ternary `SIMULATED`, quantum `SIMULATED` (state-vector), remote QPU `BLOCKED_DEPENDENCY`, native kernel not bootable. Real ternary/quantum hardware is unavailable; only simulated modules may be claimed. Kernel-level AI policy can use Linux eBPF/LSM hooks + accelerator dispatch. |
| R-ID-1 | One unique login and one profile synced across all apps and devices | Proposed **Aetherius Cloud** identity service: OIDC/passkey login (Keycloak already in `deploy/selfhost/docker-compose.yml`) + encrypted profile/state sync store; all apps share the same session. Not built. |
| R-ONE-1 | Aetherius ONE = VS Code-class IDE + built-in AI + agent teams + photoreal 3D assistant | Current IDE reality (verified 2026-12-22): `CodeEditor.tsx` is a `<textarea>`-based editor; Genesis UI avatar renderer is an explicit labelled placeholder (`data-live="false"`, no 3D/voice/lip-sync); Model Center and Task Center exist; CI is green on master incl. Agent-Bridge integration tests. To reach the target: real editor engine (Monaco or CodeMirror 6) wired to real files through Agent-Bridge, terminal bound to real execution, AI chat + apply-diff + inline completions, agent-team orchestration via Pi-Agent, and a real 3D avatar (Agent-Bridge's Three.js avatar creator + TTS/STT loop) in a resizable assistant window. |
| R-CLOUD-1 | Cloud services that help it work | Free tier first: GitHub Actions (build/test matrix), GitHub Pages (web URL). Paid, owner-approved only: one small VPS running the repo's 14-service self-host stack (Keycloak, Postgres, Ollama, Qdrant, Grafana, …). No spend has been made. |
| R-SYNC-1 | All projects share data/builds and interoperate | Verified green baselines: Pi-Agent main CI, Aetherius OS master CI, IDE-Workspace master CI (incl. Bridge integration), hive-mind main CI + cross-OS matrix (Ubuntu/macOS/Windows). Shared data contracts and unified sync are not built yet. |

## 3. Delivery order (recommended)

1. **Web URL live** — owner enables Pages; confirm `https://jayprophit.github.io/Aetherius-OS/`; merge `deploy/pages-weburl`.
2. **Cross-OS verify green** — merge `ci/cross-os-matrix` once the macOS (Intel) job lands; keep the matrix on master.
3. **Aetherius Cloud identity + sync MVP** — account service, profile store, schema shared by IDE/OS/ONE; app session wiring.
4. **Aetherius ONE IDE upgrade** — Monaco/CodeMirror editor, real file tree + terminal via Agent-Bridge, AI chat/agent panel with apply-diff, model center live, 3D assistant window.
5. **Genesis unification** — single build graph: model layer (Genesis-Model, real `local_1m_clean` checkpoint) + organism (`Aetherius-OS/kernel/Genesis`) wired over `IModelRuntime` + Human layer scaffold; hive-mind absorbed.
6. **Omarchy-style Arch distro scaffold** — archiso profile + CI ISO build; label ternary/quantum as simulated; eBPF/LSM AI policy hooks.
7. **Honest completion definitions per project** — replace "100%" with measurable exit criteria (tests, verified live paths, platform matrix, release gates).

## 4. Non-negotiables carried from AGENTS.md

- No fabricated capability claims; ternary/quantum stay labelled SIMULATED until real hardware exists.
- No iOS/Android store distribution without owner-held signing identities.
- No paid cloud spend without explicit owner approval.
- Secrets stay in the Keychain; never in git, logs or prompts.
