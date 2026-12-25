# Craft Anything — reconstruction & creation capability (note)

- **IDs:** INF-019 (Craft Anything), INF-571.., PAT-010/070; cap: proposed.
- **Status:** specified; **no code yet**. Owner in COMPONENT_MAP: "Craft Anything (specified)".
- **Purpose:** take a REA functional spec (or an owner requirement) and build an **original, clean-room** implementation through the harness: plan → tasks → generation/adaptation → tests → independent verification → packaging; produces documents, code, CAD, media, music, games, simulations via generation adapters (SPEC §18).
- **Hard rules:** clean-room — no copied proprietary source/branding/assets; licence check before any third-party engine/asset; every artefact gets manifest + quality/functional check + legally-usable check; spec lineage recorded so provenance is auditable; original work labelled.
- **Workflow:** spec (from REA) → `harness` tasks w/ acceptance criteria → implement (agents/sub-agents) → evidence files (test logs, renders) → reviewer verdict → package + changelog → registry update.
- **Adapters (candidate per SPEC):** Godot/Phaser (games), Blender/Three.js (3D), CAD (FreeCAD/OpenSCAD/CadQuery), audio (AudioCraft/LMMS), video (FFmpeg), docs (Markdown/CSV/PDF), web (HTML/CSS/JS). Remote compute where heavy.
- **MVP task:** P2 in `docs/TODO.md` (planner that converts a REA spec into a harness task tree with acceptance criteria).
