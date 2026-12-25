# jayprophit/hive-mind-rea-template — what it is and what we take from it

**Inspected (read-only) 19 Dec 2026:** repo metadata + recursive tree + README.md + AGENTS.md + core/stack.yaml, via GitHub API/raw. Public, default branch `main`, ~4.8 MB, 302 tree entries, last push 2026-11-26, no licence in metadata. No files were copied into Pi-Agent; nothing in the repo was changed.

## What it actually is
A portable **configuration template** (not a running system) for a local-first AI team on desktop OSes: "codes, reviews, researches, drives the desktop, reverse-engineers binaries, and keeps a written record of every turn in an Obsidian vault". Components: `core/stack.yaml` (single source of truth: components/ports/models/roles), `scripts/doctor.py` (health check), `scripts/bootstrap.py` (installer/config writer, `--scaffold-vault`), `platforms/` (per-OS notes), `opencode/agents/` (22 portable agent prompts), `hermes/profiles/` (role configs), `obsidian-vault/` (the one vault), `grafana/provisioning/` (datasources + work-matrix dashboard), `docker/` (OpenProject, Chatwoot, LiveKit), `mcp/`, `tools/`, `tests/`, `docs/` (42 deep-research docs), `evidence/rea/` (real REA samples), `graphify-out/`, `data/` (offline knowledge base).

## Conventions worth taking (not duplicating — reuse)
| From hive | We take | Where it lands here |
|---|---|---|
| `data/knowledge.db` = SQLite + FTS5 index built from vault/docs by `scripts/build_index.py`, plus `scripts/query.py` (`--stats --search --facts --doc`) | Reuse this pattern for the Pi-Agent second brain index (portable, offline, no vector service) instead of building another search engine | TODO P2 "second-brain index (SQLite FTS5)" |
| Obsidian vault layout: `Daily/`, `Work/PROJECT_MATRIX.md`, `Projects/`, `Templates/`, `Dashboards/`; **one row per agent turn keyed by requestId — replay updates the row, never duplicates** | Adopt the one-row-per-turn/id keyed-write rule for our audit + notes (already mirrored by client_key idempotency in harness) | second-brain structure note; harness already idempotent |
| "One vault. Exactly one." + "pick one semantic layer, never let two tools write an index into the same vault" | Confirms D-007 dedupe rule; Graphify/Demobase are optional index layers disabled by default | COMPONENT_MAP duplication_watch |
| `core/stack.yaml` schema (`stack/v1`: requirements, ports, components with `detect`/`install`/`required`/`models`, `env`) | Adopt same shape if we ever define an on-device/Android stack manifest | backlog (optional) |
| Grafana provisioning + work-matrix dashboard JSON | Reuse as the starting point for God's Eye dashboards when a Grafana host exists (remote worker) | TODO God's Eye MVP |
| `craft-anything` as an MCP tool (`craft-anything 0.6.0`, 38 tools over stdio) + doctor probing install roots | Note for REA/Craft Anything workbench: MCP client already available in Pi app — wire once Craft Anything host is reachable | TODO P2 |
| REA loop wording (Plan→Design→Build→Check→Research→Recheck…→Next version), each pass ends with a written row | Same loop is our build loop; keep | AGENTS.md §5 already compatible |
| Troubleshooting notes (Hermes plugin `__init__.py`, GUI installers not on PATH, pip `_vendor` issue, two runs colliding/retry 90 s) | Reference for our own failure registry | FAILURE registry (future) |
| 42 research docs (Polsia deep research, REA platforms, finance guardrails, monetization, legal review, smart contracts, etc.) | **Primary source to reuse for Polsia-inspired org, REA and finance workstreams — read before writing any new research on those topics** | TODO: index hive docs into second brain; do not redo Polsia/REA research |
| `core/stack.yaml` models chosen for 8 GB RAM/CPU-only (lfm3:1.7b, qwen2.5-coder:1.5b, llama3.2:3b, qwen3:4b) | Useful shortlist for PocketPal/local tests | RESOURCES (local models shortlist) |
| `hermes/profiles/*` with `SOUL.md` + `config.yaml` | Persona-file pattern comparable to our `agents/*.md` | no change; keep our format |

## What the README itself says about names we asked about
- **demobase** — "a sample/vector store for demos", optional index layer, disabled by default, not shipped.
- **graphify** — "a graph export of wikilinks (Obsidian already draws this natively)"; skill under `.opencode/skills/graphify/` with references (query/path/explain/add-watch/exports…). **Owner confirmed 19 Dec 2026: "Graphite is graphify"** — so Graphite in our registries = this graphify layer (wikilink graph export / skill).
- **Craft Anything** — real MCP tool used there; "not installed" is a PATH/install-root issue per README.
- **Laya** — not mentioned anywhere in the repo; still unknown to me (owner to clarify).
- The repo's own AGENTS.md is about graphify usage (query graph before grep; `graphify update .` after edits; use `graphify-out/wiki/index.md` for navigation).
