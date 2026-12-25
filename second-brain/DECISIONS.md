# Decision log (append-only)

| # | Date | Decision | Reason | Alternatives kept |
|---|---|---|---|---|
| D-001 | 2026-12-19 | Pi is the temporary orchestrator; own harness is the core | Independence from any vendor/harness | stay on Hermes; stay on Pi permanently |
| D-002 | 2026-12-19 | Sub-agents implemented as a Pi extension (independent model calls), not subprocesses | iPadOS has no subprocesses (Errno 45) | external agent frameworks (need Node/Desktop) |
| D-003 | 2026-12-19 | Gateway: OpenCode Go primary (Flash, V4 Pro advanced) → OpenRouter `:free` only; no paid fallback | Owner's £/$ policy; avoid surprise charges | paid API fallback (rejected by owner) |
| D-004 | 2026-12-19 | Go billing requires `/inference/go/openai/v1`; `/inference/openai/v1` is balance-billed (live 402 proved it) | Live test | — |
| D-005 | 2026-12-19 | Harness: stdlib Python, atomic JSON state, policy gate outside model loop, evidence-gated completion, independent verifier | Works on-device; testable offline | SQLite store (later); Node harness (no runtime) |
| D-006 | 2026-12-19 | Encrypted backup: RFC 8439 ChaCha20-Poly1305 + scrypt implemented in stdlib (Poly1305 checked against RFC vector) | No native crypto available to Python; standard primitive, not invented cipher | age/openssl CLI (not available), GPG |
| D-007 | 2026-12-19 | Second Brain = Markdown/YAML registries + Obsidian-compatible vault; Graphite/Demobase as candidate tools only | No lock-in; user requested Obsidian/Graphite/Demobase | adopt a hosted knowledge app (rejected) |
| D-008 | 2026-12-19 | Secrets only via app Keychain; tests use an env overlay, never mutate real env | Selftest collision found live | — |
| D-009 | 2026-12-19 | Pi-Agent repo is canonical; Aetherius_One untouched until its role is decided | Do not overwrite existing development | write directly into Aetherius_One (held) |
