# Cross-platform environment selection (recommendation, adopted by senior developer)

Goal: one Aetherius ONE experience across iPad Pro, Android tablets/phones, and Apple/Microsoft/Linux desktops and laptops, with no mandatory desktop, no Android dependency, and no new paid subscription. This is a target architecture; only the iPad Pi app and JSON interface exist today.

## Selected client environment: one installable progressive web app (PWA) + thin optional shells
- **Primary UI:** a responsive, installable **PWA/web app** served by the harness over localhost or the owner's private LAN/VPN, using the stable JSON/progress API. The same code runs in Safari (iPadOS), Chrome (Android/desktop), Edge (Windows), Firefox, etc. It can be installed to the Home Screen/desktop, supports offline caching of read-only Mission Control/project views, and requests notifications only where the platform supports them.
- **Why PWA over separate native apps:** one audited codebase; no app-store dependency or subscription; works on every listed OS; can use browser-safe permissions (file picker, camera/mic with visible consent, notifications) without claiming unrestricted OS control.
- **Optional shells later:** Capacitor/WKWebView/Android WebView wrappers can package the same PWA where store distribution or Secure Enclave/Keystore-backed device keys are needed. Native shells are packaging, not a second UI.
- **Why not Pi extension-only:** Pi is optional; the `/aetherius` Pi app remains a convenience client, not the architecture.

## Selected backend and execution environments
- **Authoritative harness:** Python 3 stdlib core (`harness/`) runs on any host where Python is available: iPad (client/control only), Android/Termux node, macOS/Linux/Windows laptop or desktop, or a private server. State is portable JSON with file locking; single-writer per state root.
- **Isolated code-execution worker (previously selected GitHub Actions):** adopt a **pluggable worker contract** with priority order:
  1. **GitHub Actions hosted runner** — zero-cost for the public repo, ephemeral Linux, no owner server; used via owner-approved commit/job spec with least-privilege token and digest-returned artifacts.
  2. **Local container/VM worker** on macOS/Linux/Windows desktops/laptops when the owner wants offline or private-repo execution.
  3. **Android/Termux worker** as an optional mobile node; never claimed to provide strong sandboxing on unrooted devices.
  4. **iPad:** control/client only; no imported-code execution (no enforceable isolation).
- **Provider/model gate:** Python `ProviderGate` stays authoritative; TypeScript model calls stay disabled. Ordinary Pi conversation access remains outside the ledger.
- **Sync/identity:** device keys via Secure Enclave (Apple) / Android Keystore where available; challenge-response pairing; append-only sync with conflict rejection; no last-write-wins for approvals/budgets/evidence.

## Platform capability matrix (target, honest)
| Platform | UI | Harness core | Device signing | Isolated worker | Notes |
|---|---|---|---|---|---|
| iPad Pro | PWA / Pi app | control only | Secure Enclave via Pi/WebAuthn later | no | foreground/PWA limits apply |
| Android phone/tablet | PWA | optional Termux node | Keystore (native shell later) | Termux adapter (weak isolation) | background limits apply |
| macOS | PWA / optional shell | yes | Secure Enclave (native shell later) | local VM/container | |
| Windows | PWA / optional shell | yes | TPM/WebAuthn later | local VM/container | |
| Linux | PWA | yes | software/TPM | container/VM | preferred self-host host |
| Other (browser-only) | PWA | remote harness | WebAuthn if available | via GitHub Actions | no local install |

## Constraints preserved
No unrestricted device/application/call control is promised on any OS; permissions are explicit, revocable and foreground where required. No mandatory cloud account beyond the owner's existing OpenCode Go/GitHub access. No desktop/laptop required to use it, only optional for local workers.
