# Delegated acceptance-criteria approval (OWNER-DELEGATED)

**Authority.** Owner standing authorisation — Stage 43 directive, 2026-12-26: qualified engineering and
verification agents may elaborate, reconcile, validate and approve technical acceptance criteria on the
owner's behalf within the established programme scope. Recorded as `OWNER-DELEGATED`; never described as
owner-personal review.

**Policy gate (all 10 must be `ok` in the approval record):** preserves owner intent · preserves/strengthens
function · no silent scope removal · measurable & reproducible · positive/negative/boundary/failure tests ·
security/safety/privacy/integrity · integration/dependencies stated · provenance & version history ·
assurance scrutiny recorded separately · no unauthorised spend or objective change.

**Immutability.** Original proposed criteria documents are never rewritten. `registry/REQUIREMENT_CRITERIA.json`
stays `PROPOSED — OWNER APPROVAL PENDING`; approval lives in a separate `approvals/<INF-ID>.approval.json`
carrying the criteria snapshot and `criteria_digest`. A changed criteria document or approval record
invalidates any decision bound to the old digest (the validator reports it).

**What this policy does NOT do.** It does not substitute for independent verification, does not convert
conditional acceptance automatically, and does not authorise scope expansion or spend.

**Escalate instead of approving** when: the criteria change owner intent or scope, reduce security/safety,
or the technical requirement is genuinely ambiguous.
