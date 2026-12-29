# Operator execution replay interface

Use the local operator/automation entry point with the prior output digest
obtained through a trusted separate channel:

```text
python tools/live_implementation_cli.py replay STORE_DIR TASK_ID sha256:LOWERCASE_64_HEX
```

The command validates the expected digest before accessing evidence and uses
the existing completed execution replay verifier. It returns the JSON replay
only when the actual bound output digest matches the prior trusted receipt.
Missing tasks, malformed or mismatched digests, corrupt records and locally
rehashing a coherent changed journal are refused (exit 2, JSON error, no
replay). Success is exit 0 with a digest-only recorded trace. No tool runs,
workspace changes, state writes, content/path release or independent acceptance
occur when replaying.

The caller must obtain and protect the trusted digest independently; reading
the digest from the same potentially altered result record does not provide
external provenance. This is scoped local CLI evidence for original INF-295
("Execution replay interface"), not a graphical, distributed or production
authenticated replay service. The existing INF-151 reconstruction remains
unchanged.

Regression: `harness.tests.test_execution_replay_interface`, including actual
CLI subprocesses and a coherent adversarial local rehash.
