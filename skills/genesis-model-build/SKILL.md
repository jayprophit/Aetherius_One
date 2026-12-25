---
name: genesis-model-build
description: Build/verify the Genesis from-scratch model (Genesis-Model) safely. Use for training runs, eval harness, data manifests, BitNet/low-bit work, vision/audio branches.
---
# Genesis model build
1. Never borrow weights/tokenizers; random init, own tokenizer, own data manifest (licence, URL, SHA-256).
2. Read `docs/GENESIS_FULL_BUILD_PLAN.md`, `docs/GENESIS_BITNET_VIRTUAL_ARCHITECTURE_HANDOFF.md`, `docs/GENESIS_ORGANISM_MODEL_HUMAN.md`.
3. Local/CPU: unit tests via GitHub Actions (CPU PyTorch). Training needs a GPU box — never claim a run that did not happen.
4. Report: checkpoint hash, params, tokens, hardware, command, date, held-out bpb/ppl. No benchmark number without these.
5. Tier rule M0–M4: train/evaluate light → medium → heavy separately; no tier skipping.
