# Round 14 report — PI-003/PI-008 partial: Secure Enclave challenge-response identity and signed owner receipts

Starting revision: `997bc0a9e349d9fed4d69cd11f8cc16fd776efc2`. Pi-assisted work, self-tested only; no independent review; no live calls.

## Implemented
- `harness/identity.py`: stdlib ECDSA P-256 verification (no private keys in Python), SPKI/raw public-key parsing with on-curve check, canonical JSON signing bytes.
- `IdentityStore` (`identities/v1`): enroll/revoke owner and reviewer keys (requires configured owner key), one-use action-bound challenges with expiry; replay, expiry, wrong binding, unknown/revoked identity and tampered signatures are refused.
- Interface operations: `identity.enroll`, `identity.revoke`, `identity.challenge`, `identity.verify`.
- Budget recovery integration: `budget.set_limits` and `budget.clear_stop` accept a one-use signed `owner_receipt` bound to the exact action digest (`action_digest`) in addition to the legacy key; receipts are consumed on use and cannot be replayed.
- Verified against a real public Secure Enclave `receipt_sign` vector (public key + signature, non-sensitive test payload), proving the verifier accepts actual device signatures for canonical JSON bytes.

## Tests
`harness/tests/test_round14.py` (3 tests): real device vector verifies + tampered message/signature/bad key refused; enrollment auth, wrong-binding non-consumption, replay refusal, expiry, revocation; end-to-end interface flow (unauth limits refused, signed receipt succeeds, replay refused, signed emergency-stop recovery bound to reason, wrong-reason receipt refused). Full suite result in delivery message.

## Honest limitations (PI-003/PI-008 remain partial)
- Enrollment and revocation still require the configured `AETHERIUS_OWNER_KEY`; loss of that key is owner-blocked with no recovery mechanism yet.
- The iPad app does not sign challenges yet; receipts must be produced via `receipt_sign`/tooling. Reviewer independence relies on separately enrolled keys plus an authenticated review UI, which is not built.
- Reactivating/changing limits additionally leaves `owner_key` legacy mode available when configured.
- No isolated worker, no live providers, no cross-runtime reservation protocol; TS transport remains disabled.
