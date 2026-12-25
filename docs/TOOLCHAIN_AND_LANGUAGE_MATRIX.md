# Toolchain & language matrix — full-stack coverage for the estate

**Recorded:** 2026-12-22 · **Status:** PLAN OF RECORD (no language runtime is installed by this file; CI/runners must supply it)
Complement to `docs/AETHERIUS_ONE_AND_OS_ROADMAP.md`. Answers: which languages/toolchains are needed so every project can be built front-to-back, on every target OS, and in the Aetherius ONE IDE.

## 1. Language inventory (needed across the estate)

### Web front-end
| Language / tech | Used for | Projects | CI setup |
|---|---|---|---|
| **TypeScript** (TSX) | Web/PWA/IDE shell, Tauri front-end, Pi extensions | Aetherius-OS, IDE-Workspace, Poietek, LedgerLands, Pi-Agent extensions, Genesis Human UI | `actions/setup-node` (Node 22/24) + `npm ci` |
| **JavaScript** | build scripts, service workers, browser renderer | Aetherius-OS (sw.js, scripts), Agent-Bridge avatar, MAT viewer | Node |
| **HTML5 / CSS** (plain + Tailwind v4) | shell markup, layouts | Aetherius-OS, IDE-Workspace, MAT, football-card-game | Vite |
| **WebGL / Three.js / GLSL** | 3D avatar + game/3D UIs | Genesis Human / Agent-Bridge avatar, football-card-game 3D, aetherion-engine | Node + browser (headless Chrome) |
| **WebAssembly** (via Emscripten/Rust wasm32) | running C++/Rust kernels in browser (3D, engines) | aetherion-engine, Universal-Bridge browser side, kernel demos | emscripten or rust target wasm32 |

### Back-end & services
| Language | Used for | Projects | CI setup |
|---|---|---|---|
| **Python 3.12–3.14** (stdlib-first, plus FastAPI/uvicorn, pytest, PyTorch, numpy) | Pi-Agent harness, Agent-Bridge runtime, Aetherius Cloud identity/sync MVP, Genesis-Model, hive-mind scripts, Aetherius-OS tooling/kernel/tests | Pi-Agent, Agent-Bridge, Genesis-Model, Aetherius-OS, hive-mind, IDE integration tests | `actions/setup-python` |
| **Node.js (TypeScript)** | APIs, sync worker, BFF, IDE bridge client | Aetherius-OS (`api/server.mjs`, sync worker), LedgerLands (Fastify), IDE-Workspace, Pi-Agent web surface | `actions/setup-node` |
| **Go** | small single-binary cloud agents/CLI (optional, recommended for Aetherius Cloud sidecars) | Aetherius Cloud (planned) | `actions/setup-go` |
| **Rust** | desktop shell (Tauri), native services, high-performance core, wasm | Aetherius-OS (src-tauri), Poietek (src-tauri), future kernel/runtime | `dtolnay/rust-toolchain` + apt webkit deps |
| **Java / Kotlin (JVM)** | Android native, cross-platform desktop, enterprise adapters | Android companion (planned), Agent-Bridge runtime adapters | `actions/setup-java` (Temurin), Gradle |
| **C# / .NET** | Windows-native integrations, Agent-Bridge .NET adapters (agent-framework fork is .NET/Python) | Windows desktop, adapter host | `actions/setup-dotnet` |
| **PHP / Ruby** | web app adapters (CMS/legacy integrations in Aetherius-OS ecosystem registry) | optional plugins | apt + composer/bundler |
| **SQL** (PostgreSQL, SQLite) | canonical data store, sync, mission control | Aetherius-OS Prisma/Postgres, LedgerLands, Agent-Bridge sessions, Genesis memory | Postgres service container; SQLite stdlib |
| **GraphQL** (query language) | API shape for Aetherius Cloud sync queries (optional) | Aetherius Cloud | Node/Python libs |

### Native / desktop / mobile
| Language | Used for | Projects | CI setup |
|---|---|---|---|
| **C++20 / C** | organism/runtime, native kernel scaffold, Universal-Bridge, audio bridge, emulators | Aetherius-OS `kernel`, `native/`, Genesis organism, Universal-Bridge, Poietek native-core | gcc/clang + CMake/Ninja on Ubuntu; MSVC on Windows; Xcode on macOS |
| **Objective-C / Swift** | Apple-native iOS/macOS companions | Genesis Human iOS (planned), Aetherius ONE iOS (needs Apple certificate/Xcode) | macOS runner + signing (owner-gated) |
| **Kotlin / Java** | Android apps + Tauri Android wrapper | Aetherius ONE Android, Genesis Human Android | Android SDK (`android-actions/setup-android`) + JDK; APK signing owner-gated |
| **Dart / Flutter** (optional) | alternative cross-platform mobile UI | mobile companion if chosen | Flutter action |
| **PowerShell** | Windows maintenance/install scripts | hive-mind `tools/*.ps1`, Aetherius-OS launchers | pwsh preinstalled on Windows runners |
| **POSIX Shell / Bash** | launchers, build/deploy, Arch PKGBUILD | Aetherius-OS `scripts/build-deploy.sh`, Arch distro profile, hive-mind | ubuntu/macos shells |

### Embedded / hardware / research
| Language | Used for | Projects | CI setup |
|---|---|---|---|
| **C / C++ (Arduino)** | Arduino firmware / device-node bridge (sensors only; not a web app) | future device node / Universal-Bridge endpoints | `arduino-cli` on Ubuntu (compile only; hardware owner-gated) |
| **MicroPython / Python** | Raspberry Pi OS services and headless agents | Aetherius OS on RPi, hive-mind, Agent-Bridge | RPi is Linux arm64 — same CI as Ubuntu arm64 |
| **Rust embedded / ARM assembly** | low-level device/OS experiments | kernel research | `rustup target add thumbv7em-none-eabihf` / arm targets |
| **Verilog / SystemVerilog / VHDL** | ternary/quantum/kernel research (existing forks: verilator, cocotb, circt) | Aetherius-OS kernel research | `verilator`, `iverilog`, `cocotb` |
| **Solidity** | blockchain adapters (practice/testnet only; no mainnet) | LedgerLands, Aetherius-OS sovereign finance | solc/hardhat |
| **CUDA / OpenCL** | GPU kernels for Genesis-Model / inference / 3D | Genesis-Model (future), inference | **No GPU on GitHub-hosted runners** — needs GPU runner/VPS (owner-gated) |
| **Python ML stack** (PyTorch, numpy) | Genesis-Model training/inference | Genesis-Model | pip install (CPU wheels work on runners for tests; training needs GPU) |
| **R / Julia** (optional) | scientific data (MAT) | MAT research | apt |

### Data / config / docs (validator languages)
YAML, JSON, TOML, Markdown, XML — parsed by Python/Node tooling and validated in CI (already part of validate/CI jobs).

## 2. Project → stack map

| Project | Front-end | Back-end / runtime | Native / mobile | Data / AI |
|---|---|---|---|---|
| **Pi-Agent** | TypeScript extensions, Python web surface | Python stdlib harness | — | SQLite-FTS5, YAML/JSON registries |
| **Agent-Bridge** | JS/HTML avatar + Three.js (web), optional UI | Python runtime, FastAPI `/v1`, adapters in many languages (intent) | optional C++/C# adapters | SQLite/JSON state, local Ollama models |
| **Aetherius-OS** | TypeScript + React + Vite + Tailwind + PWA | Node API (`api/server.mjs`), Python tools/kernel | Rust (Tauri), C/C++ native kernel scaffold, C#? no | Postgres/Prisma, Python kernel (numpy), simulated ternary/quantum |
| **IDE-Workspace** | React 19 + Vite + TypeScript + CSS (student+shell) | Python integration layer driving Agent-Bridge | Rust/Tauri for desktop packaging (planned) | JSON-RPC/HTTP |
| **Aetherius ONE** (integrating) | TS/React + Monaco/CodeMirror editor | Pi-Agent harness + Agent-Bridge agents (Python) | Rust/Tauri; Swift/Kotlin wrappers later | model gateway via Bridge/Ollama |
| **Genesis-Model** | local HTTP runtime (`/v1`, `/v1/agent`) | Python + PyTorch | C++/CUDA kernels (roadmap) | own tokenizer, checkpoints, SFT data |
| **Genesis organism** | — | C++20 (`Aetherius-OS/kernel/Genesis`) | — | memory/identity/registry (JSON/TSV) |
| **Genesis Human** | TS + WebGL/Three.js avatar | Python TTS/STT glue (Whisper, Kokoro/Piper) | Swift/Kotlin wrappers (future) | voice/vision models |
| **hive-mind REA** | minimal HTML | Python stdlib scripts; PowerShell/Bash launchers | — | SQLite knowledge.db, YAML/JSON configs, Grafana/Ollama |
| **MAT** | HTML/JS/CSS book+studio | Node build scripts, Python validators | — | YAML records, JSON indexes (289 MB data) |
| **Poietek** | React/TS/Vite | Tauri Rust backend, Node sidecar? | Rust + C++ native-core, WebAudio | SQLite/project files, MIDI/audio |
| **LedgerLands** | React/Vite/TS | Node Fastify + WS | — | Postgres/Prisma, Solidity adapters |
| **football-card-game** | React/TS/JS/HTML/CSS | Node server | — | Postgres schema (txt) |
| **Universal-Bridge** | — | C++20, Python bindings/tools, CMake | Windows WinMM/WASAPI/VST3, MSI | JSON/SQLite |
| **THE-ARCHITECTURE-OF-SHADOWS** | HTML/CSS/JS reader | Python build/verify scripts | — | Pandoc EPUB/PDF |

## 3. CI runners required (GitHub-hosted or self-hosted)

| Target | Runner / setup |
|---|---|
| Linux x64 | `ubuntu-latest` + Node 22, Python 3.12/3.13, JDK/Gradle, Go, .NET, Rust, gcc/clang, CMake/Ninja, Verilator, solc |
| Linux arm64 (Raspberry Pi OS class) | `ubuntu-24.04-arm` (public preview) or self-hosted RPi; Node/Python same |
| Windows x64 | `windows-latest` + MSVC, Node, Python, .NET, PowerShell, CMake |
| macOS (Intel) | `macos-15-intel` (x64) — arm64 pool was capacity-constrained |
| macOS (Apple silicon) | `macos-latest` (arm64) when capacity allows; native build requires Xcode |
| Android | ubuntu runner + Android SDK/NDK + JDK 17 (build only; signing key owner-gated) |
| iOS | macOS runner + Xcode + Apple Developer signing (owner-gated) |
| GPU / CUDA | not on hosted runners: owner-provided GPU box or rented GPU VPS |
| Arduino / hardware | compile-only via `arduino-cli` / `platformio`; flashing needs physical board |

## 4. What this means honestly

- Languages already in production code here (verified by audit): **Python, TypeScript, JavaScript, HTML, CSS, C++/C, Rust, SQL, Shell/PowerShell**.
- Needed for the target scope but not yet exercised in CI of this estate: **Go, Java/Kotlin (Android), C#/.NET, Swift (iOS), Dart, Solidity, Verilog/SystemVerilog, CUDA, Arduino C++, WebAssembly**. These can be built on GitHub runners (except CUDA/signing/hardware); each addition should ship with its own CI job + evidence, not just a mention in this document.
- No language is installed on the iPad itself (no compilers/runtimes beyond Python stdlib); every compile/build runs on GitHub Actions (free for public repos) or an owner-approved Linux VPS.

## 5. Next actions

1. Add a shared `toolchain` CI job (or per-repo jobs) for the languages of record: Node/Python/Rust on ubuntu+macos+windows; Android SDK build job for Aetherius ONE; `arduino-cli` compile check for any firmware folder; `solc`+tests for LedgerLands contracts; Verilator/Cocotb for HDL research.
2. Register languages in `registry/TOOLCHAINS.yaml` (later, when the registry schema is extended in the round line).
3. Aetherius ONE editor: support syntax sets in Monaco/CodeMirror for all §1 languages; language servers optional per-tool availability (honest "not installed" state).
