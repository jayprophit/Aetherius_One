# Dual Hive Mind and orchestration modes

## Ownership
- Genesis owns native intelligence, native Hive Mind, Singular Mind, cognitive Smart Mesh, reasoning, learning, memory and default intelligent orchestration when active.
- Aetherius ONE owns provider-independent Hive Mind execution infrastructure, external/local provider adapters, universal IDE, workflows, budgets, security and AUEH qualification.
- Neither Hive Mind depends on the other for fundamental operation.

## Selection rules
- If the user explicitly selects an orchestrator, honour it (never silently transfer authority).
- Else if Genesis is active, default to Genesis.
- Else fall back to Aetherius ONE, then manual if configured.
- Handover preserves task state, permissions, memory boundaries and audit history; permissions cannot expand during handover.

## Implemented initial module
`harness/hive_mind_orchestrator.py` implements the selection policy plus delegation, permission and budget enforcement, circular/depth guards, failure recovery reassignment, consensus calculation, handover checkpoints and cross-Hive loop prevention. It is a tested foundation, not a claim of complete multi-provider/LLM orchestration.
