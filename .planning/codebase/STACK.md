---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# Technology Stack

**Analysis Date:** 2026-12-19

FinControl is a single-user personal-finance app (UI and domain language in pt-BR). One FastAPI backend serves
four client shells: a web PWA, a Tauri 2 desktop app (macOS/Windows), a Capacitor app (iOS/Android) and an
Android flavor that embeds the backend itself (Chaquopy). Version `1.2.1` (`VERSION`, single source of truth).

## Languages

**Primary:**
- Python 3.12 - backend API (`backend/app/`), CI target (`.github/workflows/testes.yml`, `python-version: "3.12"`; locks compiled with `--python-version 3.12`). VPS needs Python 3.11+ (`deploy/README.md`).
- TypeScript ^5.5 (lock: 5.9.3) - frontend (`frontend/src/`), `strict: true`, `noUnusedLocals`, target ES2020 (`frontend/tsconfig.json`).

**Secondary:**
- Rust (edition 2021, stable toolchain) - Tauri shell: window, OS vault, sidecar lifecycle, updater (`frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs`).
- Kotlin 2.0.21 - Android `local` flavor shell (`frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/*.kt`).
- Python 3.13 - only inside the Android APK (Chaquopy 17.2) (`frontend/android/app/build.gradle`, `backend/requirements-android.txt`).
- Swift 5.9 - experimental legacy macOS AppKit wrapper (`macos/Sources/main.swift`, `macos/project.yml`) and Capacitor iOS project (`frontend/ios/App/`).
- SQL (SQLite dialect) - versioned migrations `backend/app/migrations/001_inicial.sql` … `023_importacoes.sql`.
- Bash - deploy/ops (`deploy/deploy.sh`, `deploy/backup.sh`, `deploy/preflight.sh`, `deploy/csp-hash.sh`, `scripts/versao.sh`, `frontend/scripts/*.sh`).

## Runtime

**Environment:**
- Backend: CPython 3.12 on the VPS under uvicorn (`deploy/fincontrol.service`); frozen with PyInstaller for desktop (`backend/desktop.spec`); CPython 3.13 inside the APK (Chaquopy).
- Frontend build: Node `^20.19.0 || >=22.12.0` enforced by `engines` + `engine-strict=true` (`frontend/package.json`, `frontend/.npmrc`). CI uses Node 22.
- Desktop shell: Tauri 2 (WebView2 on Windows, WKWebView on macOS). macOS minimum 11.0 (`frontend/src-tauri/tauri.conf.json`).
- Android: `minSdkVersion 24`, `compileSdk`/`targetSdk 36` (`frontend/android/variables.gradle`), Gradle plugin 8.13.0, JVM target 21.
- iOS: deployment target iOS 15 (`frontend/ios/App/CapApp-SPM/Package.swift`).

**Package Manager:**
- pip (backend) - direct deps in `backend/requirements.txt`; fully pinned + hashed locks `backend/requirements.lock` and `backend/requirements-dev.lock` (generated with `uv pip compile --universal --python-version 3.12 --generate-hashes`; CI installs with `pip install --require-hashes`). Android lock: `backend/requirements-android.txt` (`==` pins, Python 3.13).
- npm (frontend) - `frontend/package-lock.json` present; CI runs `npm ci --ignore-scripts`. `frontend/.npmrc` sets `min-release-age=7` (supply-chain delay).
- Cargo (Tauri shell) - `frontend/src-tauri/Cargo.lock` present; CI runs `cargo test --locked`.
- Gradle wrapper (`frontend/android/gradlew`), Swift Package Manager (`frontend/ios/App/CapApp-SPM/Package.swift`), XcodeGen for the legacy macOS wrapper (`macos/project.yml`).

## Frameworks

**Core (backend, lock versions from `backend/requirements.lock`):**
- FastAPI 0.165.0 (on Starlette 1.10.0, Pydantic 2.14.4) - HTTP API, routers in `backend/app/routers/`, app wiring in `backend/app/main.py`.
- uvicorn[standard] 0.55.0 - ASGI server (`--proxy-headers --forwarded-allow-ips 127.0.0.1` behind Caddy).
- sqlite3 (stdlib) - raw SQL, no ORM; WAL, `foreign_keys=ON`, `busy_timeout=5000`, custom `norm()` SQL function (`backend/app/db.py`).
- slowapi 0.1.10 - rate limiting (login 5/min per IP) (`backend/app/auth.py`).

**Core (frontend):**
- React 18.3.1 + react-dom 18.3.1 - UI (`frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/`).
- react-router-dom 7.18.5 - routing.
- Tailwind CSS 4.3.3 via `@tailwindcss/vite` - styling (`frontend/src/app.css`).
- Fontsource variable fonts: Inter, IBM Plex Sans, JetBrains Mono (`@fontsource-variable/*`).
- qrcode 1.5.4 - TOTP enrollment QR.
- No state-management library; state in `frontend/src/estado.tsx`; offline layer in `frontend/src/offline/` (IndexedDB: `banco.ts`, `fila.ts`, `sincronizador.ts`).

**Core (native shells):**
- Tauri 2.11.5 (`tauri = "2"`), plugins `tauri-plugin-opener 2`, `tauri-plugin-biometry =0.2.8`, `tauri-plugin-updater 2.11.0`, `tauri-plugin-process 2`, `tauri-plugin-single-instance =2.4.5` (pinned: 2.5 needs tauri ^2.12) (`frontend/src-tauri/Cargo.toml`).
- Rust crates: `keyring 3.6.3` (Keychain / Credential Manager / Secret Service), `getrandom 0.3`, `base64 0.22`, `hmac 0.12`, `sha2 0.10`, `serde 1`, `serde_json 1`, `windows-sys 0.61` (Windows Job Object).
- Capacitor 8.4.2 (`@capacitor/core|android|ios`, `@capacitor/cli`) with `@aparajita/capacitor-biometric-auth ^10`, `@aparajita/capacitor-secure-storage ^8` (`frontend/capacitor.config.ts`).
- Chaquopy 17.2.0 Gradle plugin - embeds Python in the Android `local` flavor (`frontend/android/build.gradle`).
- PyInstaller >=6,<7 (onedir, no UPX) - desktop sidecar (`backend/requirements-desktop.txt`, `backend/desktop.spec`).

**Testing:**
- pytest 9.2.0 - backend (`backend/tests/`, ~45 `test_*.py` files; deps in `backend/requirements-dev.txt`).
- Vitest ^4.1 (lock 4.1.11) + jsdom ^30 + `@testing-library/react ^16`, `@testing-library/user-event ^14`, `@testing-library/jest-dom ^7`, `fake-indexeddb ^6` - frontend (`frontend/src/**/*.test.ts(x)`; jsdom selected per file via `// @vitest-environment jsdom`).
- `cargo test --locked` - Rust shell, run on `windows-latest` (`.github/workflows/testes.yml`).

**Build/Dev:**
- Vite ^7 (lock 7.3.7) + `@vitejs/plugin-react ^5.2` - bundler/dev server, proxies `/api` to `http://localhost:8000` (`frontend/vite.config.ts`).
- `vite-plugin-pwa ^1.3` + Workbox 7.4 (`workbox-core|precaching|routing`) - `injectManifest` strategy with custom service worker `frontend/src/sw.ts`; `--mode desktop` emits a self-destroying SW.
- `@tauri-apps/cli ^2` / `@tauri-apps/api ^2.11.1` - desktop bundling (`npm run macos`, `npm run windows`).
- `tsc --noEmit && vite build` is the `npm run build` pipeline.

## Key Dependencies

**Critical (backend, `backend/requirements.txt` → locked):**
- `pyjwt 2.15.1` - access-token JWT (30 min) signed with `FINCONTROL_SECRET_KEY` (`backend/app/auth.py`).
- `pyotp 2.12.2` - TOTP 2FA with anti-replay.
- `argon2-cffi 25.1.0` - password hashing.
- `cryptography 50.0.2` - Fernet encryption of the stored AI API key (`backend/app/cripto.py`).
- `webauthn 3.0.1` - passkey registration/login (`backend/app/webauthn_routes.py`).
- `pywebpush 2.5.0` - Web Push delivery (`backend/app/routers/push.py`, `backend/app/lembretes.py`).
- `httpx 0.29.0` - outbound HTTP to AI providers (`backend/app/openrouter.py`).
- `python-multipart 0.0.34` - attachment/import uploads.
- `defusedxml 0.7.1` - safe OFX 2.x (XML) parsing (`backend/app/routers/importador.py`).
- `tzdata 2026.6` - `ZoneInfo("America/Sao_Paulo")` on Windows.

**Critical (frontend):**
- `@tauri-apps/plugin-updater ^2.11`, `@tauri-apps/plugin-process ^2.3`, `@choochmeque/tauri-plugin-biometry-api ^0.2.8` - desktop updater/relaunch/biometrics.
- `workbox-*` - service worker precache and navigation fallback.

**Infrastructure:**
- Caddy (system package) - TLS (Let's Encrypt), static hosting of `frontend/dist/`, reverse proxy (`deploy/Caddyfile`).
- systemd units `deploy/fincontrol.service` (hardened uvicorn) and `deploy/fincontrol-backup.{service,timer}`.
- `sqlite3` CLI, `rclone`, `age` - backup tooling (`deploy/backup.sh`).
- Android pydantic-core wheels built from sdist with cibuildwheel (`frontend/android/app/wheels/*.whl` + `SHA256SUMS`, `.github/workflows/wheels-android.yml`).

## Configuration

**Environment (backend, all prefixed `FINCONTROL_`; template `deploy/.env.example`, real file `backend/.env` is gitignored - never read it):**
- Required in production: `ENV=production`, `SECRET_KEY` (>=32 chars), `FERNET_KEY`, `COOKIE_SECURE=1`; app refuses to boot otherwise (`backend/app/main.py` `_validar_ambiente`).
- Storage: `DATA` (SQLite + `uploads/`, default `backend/data/`).
- Optional: `CORS_ORIGINS`, `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`, `VAPID_PUBLIC`, `VAPID_PRIVATE`, `VAPID_SUBJECT`, `LEMBRETE_HORA`, `AGENDADOR`.
- Desktop/Android embedded modes: `MODO` (`desktop`|`android`), `PORTA`, `DESKTOP_TOKEN`, `DESKTOP_DEV` (secrets arrive via stdin/JSON, then are stripped from `os.environ`; `backend/app/desktop.py`, `backend/app/android.py`).
- Backup: `BACKUP_DIR`, `BACKUP_REMOTE`, `BACKUP_DIAS`, `BACKUP_PUBKEY`.
- Caddy variables live in `/etc/fincontrol/caddy.env` (`FINCONTROL_DOMAIN`, `FINCONTROL_FRONTEND_DIST`, `FINCONTROL_ACME_EMAIL`), not in the backend `.env`.

**Environment (frontend):**
- `VITE_API_BASE` - API origin baked into native builds (`frontend/.env.native.example`, validated by `frontend/scripts/checar-api-base.mjs`). Empty for web (same-origin).
- `FINCONTROL_ANDROID_TESTE_LOCAL=1` - enables mixed content for LAN tests in `frontend/capacitor.config.ts`.
- `FINCONTROL_KEYSTORE_PROPERTIES` - override path of Android signing props (default `~/.fincontrol-keys/keystore.properties`).
- CI secrets: `VITE_API_BASE`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `RELEASES_PAT`.

**Build:**
- `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/capacitor.config.ts`, `frontend/src-tauri/tauri.conf.json`, `frontend/src-tauri/Cargo.toml`, `frontend/src-tauri/capabilities/default.json`
- `frontend/android/build.gradle`, `frontend/android/app/build.gradle`, `frontend/android/gradle.properties` (`fincontrolVersionCode=6`, bumped per distributed APK)
- `backend/desktop.spec`, `macos/project.yml`
- Version mirrors kept in sync by `scripts/versao.sh` and asserted by `backend/tests/test_versao.py`: `VERSION`, `frontend/package.json`, `frontend/src-tauri/Cargo.toml`, Xcode `MARKETING_VERSION`.
- Security headers/CSP: `deploy/Caddyfile` mirrored in `frontend/src-tauri/tauri.conf.json`; inline-script hash maintained by `deploy/csp-hash.sh`.
- Secret scanning config: `.gitleaks.toml` (allowlists only the public Tauri updater minisign key ID).

## Platform Requirements

**Development:**
- Python 3.12 venv (`cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`; dev: `requirements-dev.txt`).
- Node ^20.19 or >=22.12 (`cd frontend && npm install && npm run dev`, port 5173, proxy to uvicorn on 8000).
- Rust stable + Tauri prerequisites for desktop; Xcode for iOS; Android Studio / JDK 21 + `python3.13` on PATH for the Android `local` flavor.
- Initial user bootstrap: `python -m app.setup_user` (password + TOTP).

**Production:**
- Linux VPS (Debian/Ubuntu): Caddy → uvicorn on `127.0.0.1:8000` → SQLite + uploads on disk, systemd service user `fincontrol`, code in `/opt/fincontrol`. Deploy with `deploy/deploy.sh` (run as root).
- Desktop distribution: signed Tauri bundles (macOS `aarch64-apple-darwin` `.dmg` + `.app.tar.gz`; Windows `.msi`/NSIS) published to the GitHub repo `devrafaelbrauner/fincontrol-releases` by `.github/workflows/release.yml` on `v*` tags.
- Android: APK flavors `nuvem` (arm64-v8a, talks to the VPS, release-signed with a local keystore) and `local` (embedded Python backend, `applicationIdSuffix ".local"`, debug-signed); iOS via Xcode from Capacitor. App id: `com.rafaelbrauner.fincontrol`.

---

*Stack analysis: 2026-12-19*
