# Onion routing & privacy transport (Tor) — requirement record

**Recorded:** 2026-12-22 · **Status:** PROPOSED (design only; no Tor software installed or configured; no onion service exists)
Owner direction: add an onion router so Aetherius services can be reached/use the network anonymously and privately.

## 1. Scope & honest limits

- **What it gives:** Tor v3 **onion services** (inbound `.onion` addresses, no public IP/port exposed) and **SOCKS5 egress** so outbound requests hide the origin IP.
- **What it does NOT give:** it does not encrypt application content end-to-end by itself (use TLS + E2EE for data), does not stop app-level tracking, and exit nodes are untrusted. It is **not** for bypassing access controls, paywalls, auth, sanctions/law, or for hiding unlawful activity. It is opt-in, default **off**, and governed by the same owner policy as every other tool.
- Aetherius Cloud auth/sync remains authenticated (Supabase/OIDC); onion transport is a network option, never an auth bypass.

## 2. Architecture — "Aetherius Onion Router" (component name: `aetherius-onion`)

| Piece | Design |
|---|---|
| Tor client | Local Tor daemon managed as an Aetherius OS service (`tor`/Arti); `SocksPort 127.0.0.1:9050` (loopback only); `ControlPort` off or authenticated & loopback only |
| Inbound `.onion` | v3 onion services for **Aetherius Cloud Sync** and optionally **Agent-Bridge remote worker gateway**; hidden-service keys generated locally, stored in Keychain/secure store (never in git/prompts), rotated on a schedule |
| Private services | v3 **client authorisation keys** for non-public services (only devices holding the key can connect) |
| Outbound egress | Apps/Bridge egress via SOCKS5 (`socks5h://` so DNS resolves through Tor — no DNS leak); fail-closed if Tor is down when "onion-only" policy is selected |
| Leak guards | Block direct egress when onion-only mode is on; reject non-proxied UDP/QUIC/WebRTC leaks in clients; no plaintext credentials over a hidden service (TLS + token still required) |
| Clients | Web/PWA cannot use Tor sockets directly — it uses the normal HTTPS URL or a bridge/proxy endpoint; **Aetherius OS desktop, Agent-Bridge, CLI, Tauri** use Tor natively |
| CI/test | Cannot rely on Tor on GitHub-hosted runners; tests run on the owner's box/Crabbox with a local Tor daemon: loopback HTTPS → onion address round-trip, SOCKS egress IP check, fail-closed test, key-load from Keychain |

## 3. Consumers in the estate

- **Aetherius Cloud** — optional `.onion` mirror of the sync/API service for private access from any device with Tor (Orbot on iPad/Android, Tor Browser/desktop).
- **Agent-Bridge** — outbound research/fetch tools can use the SOCKS egress (per-request policy), and optional private `.onion` endpoint for remote workers/devices pairing.
- **Pi-Agent/JARVIS research** — fetches can be routed through Tor when the task is privacy-sensitive; robots.txt/licence rules still apply.
- **Aetherius OS** — ships "Onion Router" toggle + service units; off by default, visible status (bootstrap %, circuits, onion addresses) without leaking keys.
- **hive-mind** — references onion/Tor in its ops catalogue; align docs rather than duplicate configuration.

## 4. Security rules (non-negotiable)

- Tor keys and client-authorisation keys live in the device Keychain/secure store; never logged, synced as plain profile data, or committed.
- Hidden services bind to localhost upstream only (reverse proxy in front of the sync API); no admin interface exposed.
- All tool calls/MCP requests through `.onion` still pass Agent-Bridge policy/approvals/audit.
- Rate-limit + auth unchanged; do not disable TLS/auth "because it's onion".
- Logging: no rich per-user IP logs from onion connections; log session id + outcome only; comply with retention/export/delete policy.
- The component must not be used for evading the law, abuse, fraud, or unauthorised access; documented as an optional privacy transport.

## 5. Work packages

| ID | Package | Evidence required |
|---|---|---|
| ONION-1 | `aetherius-onion` config generator (torrc, port, hidden-service/client-auth key refs; never prints keys) | unit tests + generated config review on a Linux box |
| ONION-2 | Aetherius Cloud `.onion` mirror (nginx/caddy upstream on loopback; v3 service) + on-device Orbot/Tor access test | reachable `.onion` URL + sync round-trip from a Tor-enabled client |
| ONION-3 | Agent-Bridge SOCKS egress (socks5h, fail-closed, leak-guard, per-request policy) | egress-IP check + no-DNS-leak test + fail-closed test |
| ONION-4 | Aetherius OS "Onion Router" toggle + status UI + service units | OS service starts/stops; status truthful; off by default |
| ONION-5 | Key storage/rotation + backup/restore + security review | Keychain integration tests; rotation drill; documented limits |

## 6. Current state

- **Nothing built:** no Tor daemon bundled, no `.onion` address, no SOCKS egress configured. This file is the requirement/design of record.
