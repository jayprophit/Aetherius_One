#!/bin/sh
# Stage 51 — Codespaces worker bootstrap (run INSIDE an authorised Linux Codespace checkout).
# Creates N isolated git worktrees for concurrent workers; does not start AI agents by itself.
# Usage: sh tools/worker_bootstrap.sh <N> <base-branch>
set -eu
N="${1:-2}"; BRANCH="${2:-main}"
ROOT="$(pwd)"
if [ ! -d "$ROOT/.git" ] && [ ! -f "$ROOT/.git" ]; then echo "run from a git checkout"; exit 2; fi
i=1
while [ "$i" -le "$N" ]; do
  WT="../wt-worker-$i"
  if [ ! -d "$WT" ]; then git worktree add "$WT" -b "worker/$i-$(date +%Y%m%d%H%M%S)" "$BRANCH" >/dev/null 2>&1 || git worktree add "$WT" "$BRANCH"; fi
  echo "worker $i worktree: $WT"
  i=$((i+1))
done
echo "AI agents require a model credential in the environment (e.g. OPENROUTER_API_KEY). That is an owner-side secret; this script never reads or prints credentials."
