// RETIRED (Round 6/7). This legacy per-file uploader previously registered a write tool that
// defaulted to main. Any functional write path has been REMOVED: this module registers no tool,
// performs no network request, defaults to nothing, and cannot write. Use repo_batch.ts
// (single atomic commit, manifest approval, expected_head, non-forced ref update, never main).
export default function (_pi: any) {
  // Intentionally empty: no registerTool, no fetch, no write operation.
}
