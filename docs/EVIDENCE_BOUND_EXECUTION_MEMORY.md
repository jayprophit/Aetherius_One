# Evidence-bound local execution memory

Use a separate local namespace to remember and recall a completed execution
using an output digest retained through a trusted, separate channel:

```text
python tools/evidence_memory.py remember MEMORY_DB EVIDENCE_STORE TASK_ID sha256:LOWERCASE_64_HEX
python tools/evidence_memory.py recall   MEMORY_DB EVIDENCE_STORE TASK_ID sha256:LOWERCASE_64_HEX
```

The immutable memory ID is derived from the task and trusted output receipt.
Every write and recall reconstructs the exact current verified execution
replay, including any parent-observed process receipt digests. Memory contains
only task/worker identities, digests, tool names and outcomes; it never includes
raw text, source content, paths, credentials or arbitrary caller metadata.
Identical writes are idempotent; inconsistent stored memory is rejected, never
silently repaired or overwritten. Recall uses a read-only SQLite connection,
does not create missing storage, and revalidates the source evidence and
exact canonical stored record. Arbitrary free-form memory in the existing
MemoryStore is a separate namespace and cannot count as verified evidence.
A locally rehashed poisoned memory, corrupt evidence or coherently rehashed
source record cannot pass recall against the original trusted receipt.

Local partial evidence for original INF-239 ("Evidence-bound memory") and
INF-353 ("Memory poisoning protection") **within this verified execution
namespace only**. General free-text memory, model prompts, distributed memory,
hostile filesystem and compromised trusted receipt channels are not protected
by this mechanism. There is no independent acceptance, external
authentication, production service or deployment. No tools or tests rerun
when remembering or recalling previously recorded execution evidence.

Regression: `harness.tests.test_evidence_memory`: actual subprocess CLI,
concurrent identical writes, poisoning and stale evidence rejection, and
recall of a real local parent-observed child-process receipt.
