# Hermes Live Agent → Pi (iPad Pro + Android) gap analysis

**Source:** `hermes-live-agent-complete-guide-v1.0-nat-atlas.zip` (uploaded 19 Dec 2026, 2,106,563 bytes), processed read-only.
**Date of this analysis:** 19 Dec 2026. **Method:** unzipped; converted the HTML chapter parts and companion Markdown to plain text; read chapter headings, the machine-readable companion (§0–§11) and the guide's section structure. This is a structural/procedural mapping, not a line-by-line critique of every one of the 176 sub-headings, and nothing from the guide was executed.
**Derived text (session workspace, not committed here):** `research/hermes/hermes-complete-guide.txt` (151 KB), `hermes-quickstart.txt` (21 KB), `hermes-agent-companion.md` (22 KB).

## Archive inventory (verified)

| File | Size |
|---|---|
| README.md | 8,966 |
| hermes-live-agent-agent-companion-v1.0-nat-atlas.md | 22,403 |
| hermes-live-agent-complete-guide-v1.0-nat-atlas.html / .pdf | 348,080 / 2,177,273 |
| hermes-live-agent-quickstart-guide-v1.0-nat-atlas.html / .pdf | 152,466 / 642,305 |
| SOURCE/build-guide.sh, build-quickstart.sh, compare-builds.py, package.sh, rebuild-all.sh, verify.py | build tooling |
| SOURCE/parts/p1..p10.html, q1..q3.html | 306,737 total |

## What the Hermes guide is

- One unified guide, three routes: **A** rented Linux server (LNVPS) + Hermes + OpenCode Go, **B** your own computer, **C** Nous Cloud.
- Conceptual split: **Host** (where agent state lives) / **Model** (thinking) / **Interface** (disposable client). All agent state is one directory (`~/.hermes/`); backups copy that directory.
- Companion "standing orders" for agents (10 rules): one command at a time; explain before acting; compare output to expected success; diagnose before guessing; warn before lockout/data-loss/overwrite; never echo keys; never run as root what a normal user can do; never disable firewall/password-SSH/approvals; reversible first; never claim success without proof.
- Security posture: client-generated keys; fingerprint checkpoint on first connect; firewall before hardening; no root SSH; automatic updates; dedicated `hermes` account with no sudo; swap; linger/service survival across reboot; age-encrypted backups with a **tested restore round-trip**; hardening tiers 1–3; failure table; verification contract.

**Key insight drawn from the guide:** none of it depends on Hermes-the-product. The value is in the *procedures*: separation of host/model/interface, state-in-one-directory backups, least-privilege agent account, verified connection identity, tested restores, evidence-based verification. Those transfer to Pi; the Linux specifics do not.

## Feature-by-feature map

| Hermes guide procedure | Pi / iPad + Android equivalent | Status today |
|---|---|---|
| Standing orders for the agent (§0) | `AGENTS.md` (adapted: same 10 principles + iOS facts, evidence levels L0–L7, permission rules) | **Implemented** (repo file) |
| Conceptual split: Host / Model / Interface (§1) | Host = session workspace + GitHub; Model = OpenRouter/free + later local/Genesis; Interface = Pi app, HTML apps, future Aetherius ONE UI | Specified; separated |
| Detect the machine (read-only) (§2) | Verified audit here: dash, Python 3.14.7 stdlib, 8 cores, 104 GB free, no subprocesses/node/gcc/ffmpeg, ssh unusable, network OK, GitHub API reads OK | **Done** (needs re-run on Android via Termux) |
| Route selection gate (§3) | Routes become: A=GitHub Actions/remote worker, B=device-local, C=free cloud APIs. Desktop/laptop excluded for now | Specified |
| Route A — size the server (§4.1) | Not applicable on device. For remote workers: GitHub Actions free minutes (2-vCPU Linux) — treat as time-limited, never persistent | N/A locally |
| Keys generated on the client, never the server (§4.2) | Keys live in Keychain / vault; extension stores OpenRouter key via `pi.secrets` (never a file, never echoed) | Implemented in `extensions/subagents.ts` (storage path); vault workflow specified |
| First-connection fingerprint checkpoint (§4.3) | No SSH here. Equivalent: verify GitHub remote identity/commit signing + Nostr key/TLS pinning per service. SSH from Android Termux once configured | Gap: device-to-device trust procedure still to write (Tailscale/WireGuard + key fingerprints) |
| Baseline inspection (§4.4) | Capability audit report (this repo + README) | Done for iPad; pending Android |
| Firewall order / SSH hardening (§4.5–4.6) | iOS has no user firewall; Android uses per-app network control (NetGuard/RethinkDNS), VPN (WireGuard/Tailscale). For any future VPS, keep the guide's order | Not started (not needed yet) |
| Automatic security updates (§4.7) | App Store updates; GitHub Dependabot/Renovate on repos; pip pinning; no unattended OS patching possible on iOS | Partial (repo CI: validate workflow) |
| Dedicated unprivileged agent account (§4.8) | No accounts on iOS. Substitute: per-agent **permission levels L0–L7** + Keychain-scoped secrets + separate sessions/sub-agents; Android: separate Termux user not typical → sandbox dirs | Specified (`SECURITY.md`) |
| Swap / memory pressure (§4.9) | iOS memory limits/termination; mitigate: context compression, small/free models, chunking; no swap control | Known limitation |
| Install Hermes as agent user (§4.10) | Pi is already the runtime; extensions added from workspace (`.pi/extensions`), skills in `.pi/skills/` | **Done for Pi**; no Hermes installed (by design) |
| Connect a model / verify it thinks (§4.11) | OpenRouter free model auto-selection (`pickFreeModel`), optional `OPENROUTER_DEFAULT_MODEL`; verify with a trivial `subagent_run` | Code written; **live call not yet run** (awaiting key) |
| Second key for the desktop app (§4.12) | Per-device credentials; Keychain secrets are per-extension/device; `pi.synced` for small settings (128 KB) | Partial (available, not yet used) |
| Survive logout/reboot (§4.13) | iOS suspends apps; no services. Substitutes: durable state in GitHub/files + checkpoints; background checks (≥15 min, best-effort, extension default scope only); GitHub Actions schedules for real cron | Gap: checkpoints/harness not built; Workflows possible |
| Encrypted backups (§7.1–7.3) | No `age` binary here. Options: encrypted archive via Python (e.g. AES-GCM with a key in Keychain/Enclave `pi.keys`), or repository-level private GitHub + Working Copy; verify on a device that has the tools | Not started |
| **Tested restore round trip** (§7.3–7.4) | Procedure to adopt verbatim: create → list/verify archive → decrypt → restore to a scratch dir → compare hashes. Record result in CAPABILITY registry | Not started — highest-value backup task |
| Automated backups (§7.5) | Shortcuts personal automation, GitHub Actions schedule, or manual/extension command; `pi.registerCheck` can't run long jobs | Not started |
| Failure table (§8, "Fourteen failures") | Convert to troubleshooting KB in workspace (mapped to iOS failure modes: no subprocess, sandbox paths, missing binaries, API quota 429) | Partial (knowledge only) |
| Hardening by tier (§9) | Tiers map to: T1 vault+no secrets in git+private repos+2FA; T2 device passcode/Face ID, encrypted backups, least-privilege permissions; T3 Nostr-key custody, network isolation, audit logging | Policy written in `SECURITY.md` |
| Verification contract (§10) | Adopted as evidence levels L0–L7 + independent reviewer agent + "never claim success without proof" | **Implemented** (docs + reviewer agent) |
| Output style for the user (§11) | Adopted in AGENTS.md §5 (one step at a time, reversible-first, explain before act) | Implemented |

## Things in Hermes that have **no** Pi/iPad equivalent (and the substitute)

| Hermes capability | Reality on iPad Pro | Substitute |
|---|---|---|
| systemd user services, `linger` | impossible | GitHub Actions schedules; Shortcuts; best-effort background checks |
| `sudo`/2-user separation, firewalld/ufw, sshd config | impossible on iOS | permission levels; Keychain-scoped secrets; Android app-level network control |
| swap tuning | impossible | context compression, model choice, chunking |
| Linux package installs (apt/npm global) | unavailable | pure-Python pip wheels only; Actions for anything else |
| SSH into the agent | `ssh` binary broken here | Pi app itself; Tailscale to a future VPS from Android/desktop |
| "Any model, local or cloud" server-side | partial | OpenRouter free models now; PocketPal/locally on-device; Genesis later |
| `~/.hermes` one-directory state | Pi sessions are app-managed | Port state to versioned Markdown/YAML/SQLite in workspace + GitHub |

## Bottom line

The guide's **security, backup, verification and standing-order discipline transfers well** and is now reflected in `AGENTS.md`, `SECURITY.md` and the capability registry. Its **Linux host administration** (server, firewall, sshd, systemd, swap, accounts) has no on-device equivalent and is deliberately replaced by permission policies + GitHub Actions + external-vault practice. The only Hermes artefact we adopt directly is the *procedure set*; no Hermes code or dependency is used.

Open items: run one live sub-agent call; build encrypted-backup + tested restore; write the device-trust procedure (iPad ↔ Android via Tailscale/WireGuard); re-run the capability audit on Android/Termux.
