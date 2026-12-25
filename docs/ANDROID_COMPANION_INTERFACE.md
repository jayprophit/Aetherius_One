# Android companion — minimum independent harness interface (design only)

No Android client or unrestricted device control is claimed.

## Pairing and identity
- Device generates a hardware-backed key where available; owner confirms a short pairing code on the trusted iPad/harness.
- Harness stores device public key, capabilities, issued scope, expiry and revocation state.
- Every request is signed, nonce-bound and replay-protected. Revocation takes effect before new work.

## Versioned operations
`pair.request/confirm/revoke`, `capabilities.negotiate`, `project.list/select`, `task.submit/get/list/cancel`, `task.progress`, `approval.list/decide`, `evidence.get`, `mission.snapshot`, `notification.ack`, `sync.pull/push`.

Task submissions carry project/task/run IDs, source revision, requested scope and idempotency key. Approval decisions bind the exact payload digest. Cancellation is cooperative and its acknowledgement is persisted.

## Offline and conflicts
Android may queue signed read/write intentions locally. Synchronisation is append-only with monotonic sequence numbers. Conflicting project/task revisions are rejected for owner resolution; last-write-wins is forbidden for approvals, budgets, evidence and verification. Uncertain actions remain uncertain and are never replayed automatically.

## Capability negotiation
Report app/interface version, OS version, network/background limits, notification support, biometric/key support and available user-granted permissions. Never infer telephone, accessibility, filesystem, microphone, camera, application-control or background-execution access. Each permission is optional, revocable and purpose-scoped.

## Security boundary
Read-only Mission Control may be cached. Source, secrets and evidence remain encrypted and minimally disclosed. Provider keys never move to Android. Android cannot increase budgets, clear emergency stop, publish, execute code or approve consequential actions unless separately owner-authorised by policy.
