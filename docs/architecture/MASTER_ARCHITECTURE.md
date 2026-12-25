# Aetherius ONE master architecture (scope reconciliation)

Status: target architecture + implementation map. Not all elements are implemented or independently verified.

Layers:
1. Control plane — programme state, task registry, leases/heartbeats, authorization/audit, checkpoint recovery.
2. Engineering harness — builds, tests, CI dispatch, evidence collection, review packages.
3. Development environment — IDE, visual development, AI coding, agents, terminals, workspace/repository operations.
4. Orchestration — provider-neutral Hive Mind, Singular Mind, Smart Mesh, role assignment, dependency scheduling.
5. Execution fabric — local iPad controller, GitHub Actions (Linux x64/ARM64/Windows/macOS), QEMU/OVMF, future remote/isolated workers.
6. Knowledge — registries, headless Second Brain/Obsidian-compatible notes, Graphify-compatible graphs, pending-sync queue.
7. Verification — tests, security scans, independent reviewer packages, acceptance records.
8. Interoperability — Agent Bridge, provider routing, tool permissions, evidence and provenance.

Boundaries: implementation is not verification; CI green is not independent acceptance; local HMAC is not production distributed trust; generated planning does not prove execution.
