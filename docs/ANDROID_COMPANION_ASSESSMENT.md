# Android/Termux companion assessment (design + minimal contract)

Status: **not device-verified**; Android/Termux hardware execution remains pending owner device access.

## Feasible portable architecture
- Device registration: device id + public key + role/capability manifest; pairing via one-time owner code; revocation list.
- Shared state: encrypted export/import bundle (existing vault ChaCha20-Poly1305) + JSON task/workflow/evidence checkpoints; conflict resolution by revision/vector metadata.
- Offline operation: local TaskBoard/Queue/MemoryStore cache; sync when connectivity returns; idempotent client keys prevent duplicate actions.
- Handoff: `MessageBus`/task checkpoint export from iPad → Android → return; same task/evidence/revision IDs.
- Remote delegation: Android node may act as remote worker only after explicit owner pairing + permission grant; no unrestricted device access claimed.

## Minimal companion-node contract (to implement/test on device later)
- `POST /pair` (owner one-time code) → device token + permissions.
- `GET /state/export?since=...` → encrypted bundle metadata.
- `POST /state/import` (idempotent client_key) → accepted/rejected conflicts.
- `POST /heartbeat` → device health/capabilities.
- All endpoints require device auth, TLS, replay protection, size limits and audit.

iPadOS/Android sandbox restrictions are respected; no camera/microphone/keyboard/touchscreen access is claimed without platform permissions.
