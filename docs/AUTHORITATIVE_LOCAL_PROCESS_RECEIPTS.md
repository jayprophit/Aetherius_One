# Parent-observed local test process receipts

The live implementation CLI no longer accepts caller/model `test_result`
success labels. Its approved `run_tests` tool invokes a local unittest child
itself, from the scoped workspace, with a minimal environment and temporary
home. Its parent observes the actual process return code, requires one
strict, bounded JSON callback receipt and reconstructs exact positive test
metrics and module-qualified test identities. A zero-test or skipped-only
suite, wrong module, adverse callback, malformed child output, timeout,
launch failure or source mutation cannot become a passing receipt.

Before and after each child run the parent hashes a bounded manifest of the
declared authorised source paths. The receipt binds these hashes, actual
process return code, exact task/worker/input digest, approved target and
callback metrics using canonical SHA-256. Only matching source snapshots
with positive successful callbacks and zero adverse outcomes pass. The
latest successful receipts must still match the current source snapshot when
the CLI finishes. Receipt digest is written into the existing result event
and the complete receipt into the digest-bound raw worker result;
read-only execution replay revalidates both and exports only the receipt
digest, process status and source snapshot digest, not file paths or output.

Bounds: same-host local coordinator and cooperating trusted workspace only;
not a hostile-code sandbox or independently authenticated process attestation.
Source scope is the declared authorised paths (no claim of all imported code
or cross-host coverage); bytecode excluded, a fresh cache prefix prevents stale workspace bytecode reads, 4096 files/64 MiB maximum. Only bounded child receipt documents are accepted, no provider or deployment.
An attacker controlling both local coordinator and process can still forge
a coherent record; retain prior output receipts independently. Existing
legacy/injected test-result traces remain readable but are not classified as
parent-observed process receipts. No independent acceptance inferred.

Partial evidence for INF-170 (Independent runtime verification): a separate
local credential-stripped process is observed by the local authoritative
coordinator, **not** an independent reviewer, production security barrier,
or proof of independent acceptance.

Regression: `harness.tests.test_authoritative_process_receipt`, including
actual subprocesses, scope mutation, malformed output, replay tampering and
existing live CLI integration.
