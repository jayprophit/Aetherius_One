# Round 15 report — owner key-loss recovery and cross-platform environment selection

Baseline: `f46a6bc9edace4a56b58ba14563132a592bc17ae`. Pi-assisted work; self-tested only; no independent review; no live provider calls.

## Owner key-loss recovery (PI-003 partial)
- `harness/identity.py`: `issue_recovery_codes(count, owner_key)` (owner-key required; (re)issuing invalidates previous unused codes) returns high-entropy one-time codes once; only PBKDF2-SHA256 salted hashes are stored. `recovery_status()` reports remaining/used counts. `redeem_recovery_code(actor, new_public_key, recovery_code)` requires an enrolled owner actor, consumes one unused code (constant-time compare), replaces the enrolled owner key, records previous key, and revokes outstanding challenges for that actor without needing `AETHERIUS_OWNER_KEY`.
- Interface operations: `identity.recovery.issue`, `identity.recovery.status`, `identity.recovery.redeem`.
- Tests (`harness/tests/test_round15.py`, 2): issue requires owner key, codes are unique and plaintext never stored (also schema-valid state); reissue invalidates old codes; wrong code refused without consuming; non-owner actor refused; valid code rotates key, revokes outstanding challenge, decrements count; used code replay refused; challenge signed by old key refused and new key accepted only after rotation.

## Honest limits
- Recovery codes must be issued and stored offline **while** the owner key is available; a lost owner key with no pre-issued codes is still unrecoverable.
- Key rotation does not re-encrypt existing evidence/budgets; it only changes future authorisation identity. App signing UI still not built. Recovery is single-owner; reviewer key recovery requires owner re-enrollment.
- Recovery codes are printed once through the interface; avoid exposing them in logs/screenshots.

## Cross-platform environment selection
Recorded in `docs/PLATFORM_STRATEGY.md`: installable responsive PWA as the single UI across iPadOS, Android, macOS, Windows, Linux and other browsers; optional thin native shells later for store/Keystore integration; Python harness core as portable authority; pluggable isolated worker with GitHub Actions first (zero-cost, ephemeral Linux), then local container/VM workers on desktops/laptops, then Android/Termux weak-isolation node; iPad control/client only; no mandatory desktop, Android or new subscription. Matrix and permission limits documented there.
