---
name: pi-agent-engineering
description: Evidence-first engineering loop for the Aetherius estate (Pi-Agent, Agent-Bridge, Aetherius-OS, IDE-Workspace). Use when fixing CI, adding features, merging branches, or recording requirements across jayprophit repos.
---
# Pi-Agent engineering loop
1. Recover: check `git branch`/CI runs; never assume old reports true (`gh_runs`, `gh_apply`, `gh_ref` tools exist via `gh_push` extension).
2. Read AGENTS.md rules: no fabricated claims, no self-approval, protected merges are owner decisions, secrets only in Keychain/secrets.
3. Baseline tests before edits (pure Python: `python3 -m unittest discover -s harness/tests -p 'test_*.py'`).
4. Small branch → edit → local tests → `gh_apply` commit → watch CI (`gh_runs`) → report run URL. On conflict: sync the conflicting file to the tested side via `gh_apply`, then `gh_api` merges.
5. Record decisions/requirements in docs; never merge protected branches without owner words ("merge it").
