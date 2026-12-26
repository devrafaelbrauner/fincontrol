---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# Technology Stack

**Analysis Date:** 2026-12-22

FinControl é um app de finanças pessoais single-user (UI e linguagem de domínio em pt-BR). Um backend FastAPI atende quatro cascas de cliente: PWA web, app desktop Tauri 2 (macOS/Windows), app Capacitor (iOS/Android) e um sabor Android que embute o próprio backend (Chaquopy). Versão `1.2.1` (`VERSION` é a fonte única; espelhos em `frontend/package.json`, `frontend/src-tauri/Cargo.toml`/`Cargo.lock` e Xcode `MARKETING_VERSION`, mantidos por `scripts/versao.sh` e checados por `backend/tests/test_versao.py` e pelo job `guarda` de `.github/workflows/release.yml`).

## Languages

**Primary:**
- Python 3.12 - backend API (`backend/app/`). CI e locks usam 3.12 (`.github/workflows/testes.yml` `python-version: "3.12"`; `uv pip compile --python-version 3.12`); `backend/ruff.toml` fixa `target-version = "py312"` (f-string PEP 701 em `backend/app/lembretes.py`). `deploy/README.md` exige Python 3.12+ e Node ≥20.19/≥22.13/≥24 na VPS.
- TypeScript ^5.5 (lock 5.9.3) - frontend (`frontend/src/`), `strict: true`, target ES2020, lib `ES2020 + DOM` (`frontend/tsconfig.json`). Nada acima de ES2020 em tipos (ex.: `new Error(msg, { cause })` não tipa).

**Secondary:**
- Rust (edition 2021, toolchain `stable` via `dtolnay/rust-toolchain` fixado por SHA) - casca Tauri: janela, cofre do SO, ciclo de vida do sidecar, updater (`frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs`).
- Kotlin 2.0.21 - casca do sabor Android `local` (`frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/*.kt`), JVM target 21.
- Python 3.13 - apenas dentro do APK (Chaquopy 17.2; `backend/requirements-android.txt`, `frontend/android/app/build.gradle`).
- Swift 5.9 - projeto Capacitor iOS (`frontend/ios/App/`) e wrapper macOS legado/experimental (`macos/Sources/main.swift`, `macos/project.yml`).
- SQL (dialeto SQLite) - migrações numeradas `backend/app/migrations/001_inicial.sql` … `024_totp_cifrado.sql`.
- Bash - deploy/ops/release (`deploy/deploy.sh`, `deploy/backup.sh`, `deploy/preflight.sh`, `deploy/csp-hash.sh`, `scripts/versao.sh`, `frontend/scripts/*.sh`); Node ESM para scripts de build (`frontend/scripts/*.mjs`, ex. `checar-api-base.mjs`, `latest-json.mjs`).

## Runtime

**Environment:**
- Backend: CPython 3.12 sob uvicorn na VPS (`deploy/fincontrol.service`); congelado com PyInstaller para o desktop (`backend/desktop.spec`, entrada `backend/fincontrol_desktop.py`); CPython 3.13 no APK.
- Frontend: Node `^20.19.0 || ^22.13.0 || >=24` (`engines` em `frontend/package.json`) com `engine-strict=true` (`frontend/.npmrc`). CI usa Node 22.
- Desktop: Tauri 2 (WebView2 no Windows, WKWebView no macOS), macOS mínimo 11.0 (`frontend/src-tauri/tauri.conf.json`).
- Android: `minSdkVersion 24`, `compileSdk`/`targetSdk 36` (`frontend/android/variables.gradle`), Android Gradle Plugin 8.13.0, JVM 21.
- iOS: deployment target iOS 15 (`frontend/ios/App/CapApp-SPM/Package.swift`).

**Package Manager:**
- pip (backend): dependências diretas em `backend/requirements.txt` (faixas mínimas `>=`); locks totalmente fixados com hash `backend/requirements.lock` e `backend/requirements-dev.lock`, gerados com `uv pip compile --universal --python-version 3.12 --generate-hashes`. CI instala com `pip install --require-hashes -r requirements-dev.lock` e reprova lock defasado (passo "Locks em dia com os requirements*.txt", `uv==0.13.10` via pipx). Lock Android separado: `backend/requirements-android.txt` (tudo `==`, Python 3.13).
- npm (frontend): `frontend/package-lock.json`; CI roda `npm ci --ignore-scripts`. `frontend/.npmrc` define `min-release-age=7` (só versões com >7 dias; npm 11.10+, ignorado silenciosamente pelo npm 10 do Node 22 — lá vale o lockfile).
- Cargo (casca Tauri): `frontend/src-tauri/Cargo.lock`; CI e release usam `--locked`.
- Gradle wrapper (`frontend/android/gradlew`), Swift Package Manager (`frontend/ios/App/CapApp-SPM/Package.swift`), XcodeGen (`macos/project.yml`).
- Dependabot semanal agrupado com `cooldown` de 7 dias para github-actions, cargo, npm e pip (`.github/dependabot.yml`). PR de pip só mexe nos `.txt`: regenere os dois `.lock` antes de passar no CI. Pins que o Dependabot ignora: `dtolnay/rust-toolchain`, `tauri-plugin-single-instance`, `tauri-plugin-biometry`, `pydantic-core`, `cryptography`; `requirements-android.txt` excluído.

## Frameworks

**Core (backend; versões do `backend/requirements.lock`):**
- FastAPI 0.165.0 (Starlette 1.10.0, Pydantic 2.14.4) - API HTTP, routers em `backend/app/routers/`, montagem do app em `backend/app/main.py`.
- uvicorn[standard] 0.55.0 - servidor ASGI (`--proxy-headers --forwarded-allow-ips 127.0.0.1` atrás do Caddy).
- `sqlite3` (stdlib) - SQL cru, sem ORM; WAL, `foreign_keys=ON`, `busy_timeout=5000`, função SQL `norm()` (`backend/app/db.py`). Helper `montar_set()` em `backend/app/util.py` monta `SET` de UPDATE com lista de colunas permitidas (`frozenset`).
- slowapi 0.1.10 - rate limit por IP (`5/minute` em cadastro, login e MFA; `30/minute` no refresh; `10/minute` no logout e nas rotas de passkey; `backend/app/auth.py`, `backend/app/webauthn_routes.py`).
- Boot: `inicializar()` em `backend/app/inicializacao.py` (valida ambiente, retrata segredos, migra, avisa). Importar `app.main` não tem efeito colateral. Segredos em `backend/app/segredos.py` (retrato imutável, falha fechada fora de `FINCONTROL_ENV=dev`).

**Core (frontend; versões do `frontend/package-lock.json`):**
- React 18.3.1 + react-dom 18.3.1 (`frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/`).
- react-router-dom 7.18.5.
- Tailwind CSS 4.3.3 via `@tailwindcss/vite` (`frontend/src/app.css`).
- Fontsource variable: Inter, IBM Plex Sans, JetBrains Mono (`@fontsource-variable/*` ^5.3).
- qrcode ^1.5.4 - QR de ativação do TOTP.
- Sem biblioteca de estado global (estado em `frontend/src/estado.tsx`); camada offline em `frontend/src/offline/` (IndexedDB: `banco.ts`, `fila.ts`, `sincronizador.ts`; trava entre abas por Web Locks API em `frontend/src/offline/travaEntreAbas.ts`, sem `navigator.locks` cai no comportamento sem trava).

**Core (cascas nativas):**
- Tauri 2.11.5 (lock) com plugins: `tauri-plugin-opener` 2.5.5, `tauri-plugin-biometry` 0.2.8, `tauri-plugin-updater` 2.11.0, `tauri-plugin-process` 2.3.1, `tauri-plugin-single-instance =2.4.5` (pin exato: 2.5 exige tauri ^2.12) (`frontend/src-tauri/Cargo.toml`, `Cargo.lock`).
- Crates: `keyring 3` (features `apple-native`, `windows-native`, `sync-secret-service`, `crypto-rust`), `getrandom 0.3`, `base64 0.22`, `hmac 0.12`, `sha2 0.10`, `serde 1`, `serde_json 1`, `windows-sys 0.61` (Job Object no Windows).
- Capacitor 8.4.2 (`@capacitor/core|android|ios|cli`) + `@aparajita/capacitor-biometric-auth ^10`, `@aparajita/capacitor-secure-storage ^8` (`frontend/capacitor.config.ts`).
- Chaquopy 17.2.0 (plugin Gradle) - Python embutido no sabor `local` (`frontend/android/build.gradle`).
- PyInstaller `>=6,<7` (onedir, sem UPX) - sidecar desktop (`backend/requirements-desktop.txt`, `backend/desktop.spec`).

**Testing:**
- pytest 9.2.0 + pytest-randomly 5.1.0 (ordem aleatória; a semente aparece no log da CI) - `backend/tests/` (60 arquivos `test_*.py` + `conftest.py`); deps em `backend/requirements-dev.txt`.
- Vitest 4.1.11 (`^4.1`) + jsdom 30.0.1 + `@testing-library/react ^16.3`, `@testing-library/user-event ^14.6`, `@testing-library/jest-dom ^7`, `fake-indexeddb ^6.2` - `frontend/src/**/*.test.ts(x)` (jsdom por arquivo via `// @vitest-environment jsdom`); testes de script em `frontend/scripts/*.test.mjs`.
- `cargo test --locked` - casca Rust, em `windows-latest`.

**Lint / qualidade:**
- ruff 0.17.7 (pin exato) com `backend/ruff.toml`: `select = ["E4","E7","E9","F"]`, `ignore = ["E741","E731"]`, `extend-select = ["PLC0415"]` valendo só para `backend/app/main.py` (per-file-ignore `"!app/main.py"`). Sem `ruff format`, sem `pyproject.toml`.
- ESLint 10.16.0 + typescript-eslint 8.75.0 + eslint-plugin-react-hooks 7.1.1 + `@eslint/js 10.0.1` + `globals 17.14.0` (`frontend/eslint.config.js`): só `rules-of-hooks` (error) e `exhaustive-deps` (warn) do React; `npm run lint` usa `--max-warnings 0`.

**Build/Dev:**
- Vite 7.3.8 (`^7.3.8`) + `@vitejs/plugin-react ^5.2` - bundler/dev server, proxy `/api` → `http://localhost:8000` (`frontend/vite.config.ts`).
- `vite-plugin-pwa 1.3.0` + Workbox 7.4.1 (`workbox-core|precaching|routing`) com estratégia `injectManifest` e SW próprio `frontend/src/sw.ts`; `--mode desktop` emite SW auto-destrutivo.
- `@tauri-apps/cli` 2.11.4 / `@tauri-apps/api` 2.11.1 - bundling desktop (`npm run macos`, `npm run windows`).
- `npm run build` = `tsc --noEmit && vite build`.

## Key Dependencies

**Critical (backend, `backend/requirements.txt` → `backend/requirements.lock`):**
- `pyjwt 2.15.1` - JWT de acesso (30 min) com `FINCONTROL_SECRET_KEY` (`backend/app/auth.py`).
- `pyotp 2.12.2` - TOTP com anti-replay (janela de 95 s) (`backend/app/auth.py`). A semente fica só cifrada com Fernet em `config` (`totp_secret_enc`, `totp_secret_pendente_enc`; `backend/app/totp_segredo.py`, backfill do legado em `inicializar()`, migração `backend/app/migrations/024_totp_cifrado.sql`).
- `argon2-cffi 25.1.0` - hash de senha.
- `cryptography 50.0.2` (VPS/desktop) - Fernet para a chave de IA e a semente TOTP (`backend/app/cripto.py`). No Android fica em 42.0.8 (wheel do índice Chaquopy).
- `webauthn 3.0.1` - passkeys (`backend/app/webauthn_routes.py`); exige `cryptography>=49`, por isso fora do lock Android.
- `pywebpush 2.5.0` - Web Push (`backend/app/routers/push.py`, `backend/app/lembretes.py`).
- `httpx 0.29.0` - HTTP de saída para provedores de IA (`backend/app/openrouter.py`).
- `python-multipart 0.0.34` - uploads de anexos/importação.
- `defusedxml 0.7.1` - parsing seguro de OFX 2.x (`backend/app/routers/importador.py`).
- `tzdata 2026.6` - `ZoneInfo("America/Sao_Paulo")` no Windows.

**Critical (frontend):**
- `@tauri-apps/plugin-updater ^2.11`, `@tauri-apps/plugin-process ^2.3.1`, `@choochmeque/tauri-plugin-biometry-api ^0.2.8` - updater, relaunch e biometria no desktop.
- `workbox-*` - precache do service worker e fallback de navegação.

**Android (`backend/requirements-android.txt`, Python 3.13, tudo `==`):**
- fastapi 0.162.0, pydantic 2.14.2, `pydantic-core 2.50.2` (wheel Android própria em `frontend/android/app/wheels/` + `SHA256SUMS`), uvicorn 0.54.0 (asyncio + h11, sem `[standard]`), cryptography 42.0.8, cffi 1.17.1, httpx 0.28.1, httpcore 1.0.9. Sem webauthn e sem pywebpush (passkey e push são só da VPS). Exceções de `pip-audit` documentadas no cabeçalho do arquivo.

**Infrastructure:**
- Caddy (pacote do sistema) - TLS (Let's Encrypt), estáticos de `frontend/dist/`, reverse proxy (`deploy/Caddyfile`).
- systemd: `deploy/fincontrol.service` (uvicorn endurecido, `NoNewPrivileges`, `PrivateTmp`, `ReadWritePaths`) e `deploy/fincontrol-backup.{service,timer}` (`OnCalendar=*-*-* 03:30:00`).
- `sqlite3` CLI, `rclone`, `age` - backup (`deploy/backup.sh`).
- cibuildwheel - wheels Android do `pydantic-core` (`.github/workflows/wheels-android.yml`).

## Configuration

**Environment (backend, prefixo `FINCONTROL_`; modelo `deploy/.env.example`; o arquivo real `backend/.env` é gitignored — nunca ler):**
- Obrigatórias em produção: `ENV=production`, `SECRET_KEY` (>=32 chars), `FERNET_KEY`, `COOKIE_SECURE=1`; o app recusa subir sem elas (`backend/app/inicializacao.py`, `backend/app/segredos.py`). `FERNET_KEY` também decifra a semente TOTP: chave perdida/trocada = login 503 (`backend/app/totp_segredo.py`).
- Dados: `DATA` (SQLite + `uploads/`, default `backend/data/`).
- Opcionais: `CORS_ORIGINS`, `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN` (obrigatórios em produção para passkey; localhost é rejeitado em prod), `VAPID_PUBLIC`, `VAPID_PRIVATE`, `VAPID_SUBJECT`, `LEMBRETE_HORA`, `AGENDADOR`.
- Modos embutidos (desktop/Android): `MODO` (`desktop`|`android`), `PORTA`, `DESKTOP_TOKEN`, `DESKTOP_DEV`. Segredos chegam por stdin (JSON), entram no retrato de `backend/app/segredos.py` e são removidos de `os.environ` (`backend/app/desktop.py`, `backend/app/android.py`).
- Backup: `BACKUP_DIR`, `BACKUP_REMOTE`, `BACKUP_DIAS`, `BACKUP_PUBKEY`.
- Caddy lê `/etc/fincontrol/caddy.env` (`FINCONTROL_DOMAIN`, `FINCONTROL_FRONTEND_DIST`, `FINCONTROL_ACME_EMAIL`), não o `.env` do backend.

**Environment (frontend/build):**
- `VITE_API_BASE` - origem da API embutida em builds nativos (`frontend/.env.native.example`, validada por `frontend/scripts/checar-api-base.mjs`); vazia no web (same-origin).
- `FINCONTROL_ANDROID_TESTE_LOCAL=1` - habilita conteúdo misto para testes em LAN (`frontend/capacitor.config.ts`).
- `FINCONTROL_KEYSTORE_PROPERTIES` - caminho do `keystore.properties` Android (default `~/.fincontrol-keys/keystore.properties`).
- Secrets de CI: `VITE_API_BASE`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `RELEASES_PAT`.

**Build:**
- `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/eslint.config.js`, `frontend/capacitor.config.ts`, `frontend/src-tauri/tauri.conf.json`, `frontend/src-tauri/Cargo.toml`, `frontend/src-tauri/capabilities/default.json`, `frontend/src-tauri/.cargo/audit.toml`.
- `frontend/android/build.gradle`, `frontend/android/app/build.gradle`, `frontend/android/gradle.properties` (`fincontrolVersionCode=6`, incrementado por APK distribuído).
- `backend/desktop.spec`, `backend/ruff.toml`, `macos/project.yml`.
- Headers de segurança/CSP: `deploy/Caddyfile` espelhado em `frontend/src-tauri/tauri.conf.json`; hash do script inline mantido por `deploy/csp-hash.sh`.
- Varredura de segredos: `.gitleaks.toml` (allowlist só do ID público da chave minisign do updater).

## CI/CD Tooling

Todas as actions fixadas por SHA de commit com comentário de versão (`uses: x@<sha> # v4`; o Dependabot troca SHA e comentário juntos). Workflows em `.github/workflows/`:
- `testes.yml` (push em `main` e PRs; `concurrency` cancela runs antigos fora da `main`): job `backend` (Ubuntu, Python 3.12: lock em dia → `pip install --require-hashes` → `ruff check . --output-format=github` → `pytest tests` (aleatório) → `pytest tests -p no:randomly` → `pytest tests -k desktop`); job `frontend` (Node 22: `npm ci --ignore-scripts` → `npm run lint` → `tsc --noEmit` → `vitest run` → `vite build`); job `tauri` (`windows-latest`, placeholders de sidecar/`dist`, `cargo test --locked`).
- `security.yml`: `backend` (pip-audit 2.10.1 `--strict` sobre `requirements-dev.lock`, semgrep 1.187.0 `p/owasp-top-ten`), `frontend` (`npm audit --omit=dev --audit-level=high`), `secrets` (gitleaks-action, histórico completo), `cargo-audit` (cargo-audit 0.22.2, não obrigatório; exceções em `frontend/src-tauri/.cargo/audit.toml`). Os jobs `backend`, `frontend` e `secrets` são checks obrigatórios da proteção da `main`: não renomear.
- `release.yml` (tag `v*` ou manual): `guarda` → `build` (macOS `aarch64-apple-darwin` app+dmg; Windows `x86_64-pc-windows-msvc` msi com fallback NSIS; PyInstaller + smoke do sidecar) → `release` (`latest.json` + publicação). Detalhes em `INTEGRATIONS.md`.
- `wheels-android.yml`: manual; constrói `pydantic-core` Android (arm64_v8a, x86_64) a partir de sdist com SHA-256 conferido.
- APKs Android são construídos localmente (`frontend/scripts/apk-release.sh`, `apk-teste.sh`, `apk-local.sh`), fora do CI.

## Platform Requirements

**Development:**
- Venv Python 3.12 (`cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`); testes: `.venv/bin/python -m pytest tests -q`; lint: `.venv/bin/ruff check .`.
- Node ^20.19 / ^22.13 / >=24 (`cd frontend && npm ci && npm run dev`, porta 5173, proxy para uvicorn na 8000).
- Rust stable + pré-requisitos do Tauri para desktop; Xcode para iOS; Android Studio / JDK 21 + `python3.13` no PATH para o sabor `local`.
- Bootstrap do usuário: `python -m app.setup_user` (senha + TOTP).

**Production:**
- VPS Linux (Debian/Ubuntu): Caddy → uvicorn em `127.0.0.1:8000` → SQLite + uploads em disco, usuário systemd `fincontrol`, código em `/opt/fincontrol`. Deploy com `deploy/deploy.sh` (como root).
- Desktop: bundles Tauri assinados (macOS `.dmg` + `.app.tar.gz`; Windows `.msi`/NSIS) publicados no repo `devrafaelbrauner/fincontrol-releases`.
- Android: sabores `nuvem` (arm64-v8a, fala com a VPS, assinado com keystore local) e `local` (backend Python embutido, `applicationIdSuffix ".local"`, assinado debug); iOS via Xcode/Capacitor. App id: `com.rafaelbrauner.fincontrol`.

---

*Stack analysis: 2026-12-22*
