# Coverage audit — everything supplied vs what is built (19 Dec 2026)

Legend: ✅ built + tested (evidence in `registry/CAPABILITIES.yaml`) · 📄 specified/registered (proposal, no code) · 🔵 owner/other-repo action · 🗂 inventoried only (not a build input) · ⛔ blocked by platform (stated honestly).

## 1. Prompt / idea stream (the long conversation)
| Area | Where it lives | Status |
|---|---|---|
| Hermes guide → Pi adaptation (route/host/model/interface, standing orders, security, backups, verification) | `research/HERMES_PI_GAP_ANALYSIS.md`, `AGENTS.md`, `SECURITY.md`, `docs/SETUP_GUIDE.md` | 📄→✅: rules/guide applied; device-only parts replaced by real permission/policy code (`harness/policy.py`, `harness/approvals.py`) and vault (CAP-HRN-0003) |
| Master engineering spec Part I + II (§1–24), INF-001…620 | `docs/MASTER_SPEC.md`, `registry/INFRASTRUCTURE.yaml` | 📄 (620 proposed requirements; no renumbering) |
| Patent candidates PAT-001…090 | `registry/PATENTS.yaml` | 📄 research candidates only (no searches run — never claimed) |
| Polsia-inspired org, departments, workforce, dynamic agents | `departments/departments.yaml` (12 depts, 66 agent ids), SPEC §4–5 | 📄 design; sub-agent execution live (CAP-AGT-0001/0007) |
| God's Eye (observability, SOC, public intel) | `harness/live.py`†, `extensions/mission.ts`, `harness/dashboard.py` | ✅ MVP live (real endpoints; CAP-GE-0001/0012); 📄 full SOC/alerts/watcher |
| JARVIS (voice, avatar, modes, personal assistant) | `harness/jarvis.py` | ✅ text router MVP (CAP-HRN-0011); 📄 voice/camera/avatar |
| Universal Capability Engine (skills/plugins/adapters/marketplace) | `harness/skills.py`, SPEC §8 | ✅ loader/validator (CAP-HRN-0008); 📄 UCE runtime & marketplace |
| Universal Permission Engine, financial engine/mandates, credential vault | `SECURITY.md`, `harness/policy.py`, `harness/approvals.py`, `harness/vault.py` | ✅ policy/approvals/vault (CAP-GOV-0001, CAP-HRN-0003); 📄 banking/trading integrations (owner + licences) |
| Own harness (Aetherius ONE) | `harness/*` (16 modules) + `extensions/*` (4) + 88 tests | ✅ MVP (state/policy/tasks/evidence/verify/routing/decision/vault/kb/pagination/skills/rea/craft/approvals/jarvis/dashboard/web/search/live/research) · 📄 own model adapter (gateway is extension-side), UI beyond static page, unsigned proof-of-independence with harness-native HTTP |
| Gateway: OpenCode Go Flash/V4 Pro, OpenRouter free fallback, session header, usage meters | `extensions/subagents.ts`, `docs/GATEWAY.md` | ✅ live-verified (CAP-AGT-0003/0005/0007) |
| Laya (alternative to JEV), JEV free version | `harness/decision.py` | ✅ implemented + 6+11 tests (CAP-HRN-0004/0005) |
| Signed receipts (Secure Enclave) | `extensions/receipts.ts` | ✅ live sign+verify (CAP-HRN-0009) |
| Second Brain, dedupe, TODO, obsidian/graphite/demobase/JEV/Laya/REA/Craft notes | `second-brain/*`, `registry/COMPONENT_MAP.yaml`, `docs/TODO.md` | ✅ (CAP-KNW-0002/0003/0004/0005/0006) |
| REA, Craft Anything | `harness/rea.py`, `harness/craft.py` | ✅ MVPs (CAP-REA-0001, CAP-CRAFT-0001) |
| Web access, Brave, deep research, lawful data earning | `harness/web.py`, `harness/search.py`, `harness/research.py`, note | ✅ modules + tests; 🔵 `BRAVE_API_KEY` live test pending; 📄 earnings = owner-approved paths |
| Ops/full-stack (onion, data analysis, DevOps/CodeOps/MLOps/AIOps, containers/Docker/K8s, ordinals, opcodes, stacks) | `second-brain/notes/OPS-FULLSTACK.md`, RESOURCES | 📄 catalogue + explicit platform decisions (containers ⛔ on iPadOS → remote-only; onion 🔵 Android/host; others 📄) |
| Hive-mind-rea-template reuse | `second-brain/notes/HIVE-MIND-REA-TEMPLATE.md` | ✅ inspected; patterns reused (FTS5 index, vault rules, grafana provisioning planned) |

## 2. Files & attachments supplied — what happened to each
| File | Handling | Status |
|---|---|---|
| `hermes-live-agent-complete-guide-v1.0-nat-atlas.zip` | unzipped, converted to text, gap analysis | ✅ |
| `Aetherius_ONE_Mobile_Setup_Guide.md` (+dup) / `Aetherius_ONE_Pi_Bootstrap_Prompt.md` (+dup) | superseded by `docs/SETUP_GUIDE.md` (same stages + device facts) | ✅ |
| `Genesis_Mobile_Aetherius_Deep_Dive.md`, `Genesis_Research_Link_Register.csv` | verbatim in `research/genesis/`; abstract; CSV parsed (461 rows) | ✅ |
| `GAP-ANALYSIS-HANDOFF.md`, `NOTE-TO-JONATHAN.md`, `ONE-PAGER-REVIEW.md` | prior review docs — summarised in conversation; not copied into repo (review artefacts about other repos) | 🗂 |
| `Aetherius_Mobile_Agent_Foundation_2026-12-17.zip` | **opened this session**: proposal + handoff for `IDE-Workspace` (20 feature IDs, PROPOSED/not-implemented, M0 prototype) | 📄 registered in `second-brain/notes/AETHERIUS-MOBILE-AGENT-FOUNDATION.md`; 🔵 IDE-Workspace track, deliberately not absorbed |
| `Pasted image …14.50.45 1.png` & `… 2.png` (1200×600, identical 129,298 bytes), `Photo …15.36.37.jpg`, `Photo …15.37.49.jpg` (1316×~1480) | inventoried (dimensions/bytes); **not visually analysed** — no prompt asked for their content; user photos not copied to repo | 🗂 |
| `Invoice001.pdf`, `Invoice002.pdf` (~349 KB each) | identified as PDFs; not opened/parsed (personal finance docs; no build input) | 🗂 |
| `Iphone 14 Pro.stl` (738 KB binary STL) | identified as 3D model; not used | 🗂 |
| Pasted conversation contents (INF/PAT lists, departments, Genesis ideas, prompts) | all encoded in registries/notes | ✅ |

## 3. Recommendations / what is still missing (prioritised)
**P1 (can be done next, no owner input):**
1. Wire `harness/research.py` as an agent tool (`research_run`) and a `research` CLI command; run the first real Brave research once `BRAVE_API_KEY` exists (🔵).
2. Harness-native HTTP adapter (stdlib http.client) for providers → removes last Pi-extension dependency in the model path; then signed receipts recorded per completion automatically.
3. `harness/research.py` findings → `kbindex.build()` refresh; add `kb-build` / `kb-search` CLI.
4. Reviewer-agent pass over the *new* modules (p1/p2/ops/web/search/research) at ≥1500 token budget.
5. GitHub Actions: publish the Mission Control page as an artefact/Pages build; upload coverage list.
6. `web/` scaffold (FastAPI + React/Vite) consuming `mission_control` snapshot JSON — built only in Actions; containers remote-only.
**P2 (owner/device/other repo):**
7. Android/Termux node test (run the 88 tests there), Orbot SOCKS onion route, Termux pre-flight script.
8. Go quota/usage: optional alert threshold in `mission_control` when rolling > 80%.
9. `IDE-Workspace` mobile-agent track: follow the zip's M0→M1 handoff on a feature branch (never master) after auditing its current state.
10. Banking/landlord/finance integrations, marketplace, Nostr/blockchain adapters, voice/camera JARVIS, full God's Eye watcher — specified in SPEC, awaiting owner decisions/credentials/host.
11. Licences and SEC-01…10 history closure for the other repos; delete old token `Aetherius-Pi-Agent`.
**Platform truths (not gaps):** containers/Docker/K8s cannot run on iPadOS; Tor is not a system proxy on iOS; no 24/7 background daemon; no subprocesses. Each is handled by remote workers/Actions/Android as documented.
