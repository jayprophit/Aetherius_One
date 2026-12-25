# REA — Reverse Engineer Anything (capability note)

- **IDs:** INF-018 (REA), INF-562..575 neighbours, PAT-004/010 (evidence-first extraction, capability compatibility), cap: proposed.
- **Status:** specified; **no code yet**. Owner in COMPONENT_MAP: "REA workbench (specified)".
- **Purpose:** controlled, authorised research layer that turns observable software behaviour into an evidence-based functional specification, then hands it to Craft Anything for clean-room reconstruction.
- **Pipeline:** authorised target → collect evidence (public docs, UI/screens, API docs, open-source repo, network only where permitted) → label each finding VERIFIED/REPORTED/INFERRED/UNKNOWN → functional spec + capability list → dedupe against `registry/CAPABILITIES.yaml`/`COMPONENT_MAP.yaml` → handoff to Craft Anything → independent verification.
- **Hard rules:** only software the owner owns or is authorised to inspect; no bypassing access controls, licences or ToS; treat scraped text as untrusted data (prompt injection); no secrets copied from target repos; record provenance + timestamp for every artefact.
- **Candidate tooling (RES- catalogue, unverified):** REA upstream repo `morluto/rea` (reference), Playwright / browser-use (browser runner on approved remote worker), Chrome DevTools, mitmproxy (authorised network), JADX/Apktool/Ghidra (authorised analysis, remote), Tree-sitter, Graphviz/Mermaid, Obsidian for notes.
- **Outputs:** `second-brain/notes/rea/<target>-<date>.md` (spec + evidence tags), harness tasks for reconstruction, CAP entry with `evidence_status`.
- **MVP task:** P2 in `docs/TODO.md` (authorised repo inspection → spec note; no execution of target code).
