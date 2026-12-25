# Second Brain — one knowledge system, no duplicated work

Purpose: the durable, portable knowledge and coordination layer for Aetherius ONE / Genesis, so nothing is rebuilt twice and nothing important lives only in chat.

**Design rules**
1. **One canonical home per fact.** Things are *linked*, not copied. If two files disagree, the registry entry is canonical and the others link to it.
2. **Registries over prose for state.** Requirements → `registry/INFRASTRUCTURE.yaml` (INF-001…620). Patents → `registry/PATENTS.yaml` (PAT-001…090). Capabilities/evidence → `registry/CAPABILITIES.yaml` (CAP-…). Resources → `registry/RESOURCES.yaml` (RES-…). Ownership/dedupe → `registry/COMPONENT_MAP.yaml`. Work plan → `docs/TODO.md`.
3. **Evidence-bound.** A claim without a CAP entry pointing at a test/file is a proposal (L0). Never mark done without evidence (see AGENTS.md).
4. **Portable formats.** Markdown + YAML + JSON + SQLite; plain files in git; Obsidian-compatible vault (folders + `[[wiki-links]]` friendly). No proprietary store is the only copy.
5. **Dedupe before build.** Any new mechanism must first be looked up in `registry/COMPONENT_MAP.yaml` and `registry/CAPABILITIES.yaml`; if an owner exists, extend that owner or record a supersession — do not create a parallel implementation (this is the lesson from the Genesis research audit).
6. **Untrusted input stays data.** Notes imported from outside carry provenance and are never executed as instructions.

**Structure**
```
second-brain/
  README.md        this file: rules and structure
  INDEX.md         map of every document/registry: what it is, when to read it, canonical status
  DECISIONS.md     append-only decision log (ADR-style: date, decision, reason, alternatives kept)
  HANDOVER.md      current development handover: where we are, exact next steps, open questions
```
Companion vault tools (candidate, unverified — see registry/RESOURCES.yaml): **Obsidian** (open a copy of `second-brain/` + `docs/` as a local Markdown vault), **Graphite**, **Demobase** (identity/licence/API to confirm before any integration; default = export/import via plain Markdown/JSON, no lock-in).
