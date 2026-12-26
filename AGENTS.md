<!-- GSD:project-start source:PROJECT.md -->

## Project

**FinControl**

App pessoal de finanças (single-user, UI e domínio em pt-BR): contas fixas, variáveis, entradas, metas, compromissos, anexos, importação, lembretes/calendário `.ics` e IA via OpenRouter. Um backend FastAPI + SQLite e um bundle React/TypeScript atendem quatro cascas: PWA web (VPS), desktop Tauri 2 (macOS/Windows, backend embutido como sidecar), Capacitor iOS/Android (servidor remoto) e Android `local` (backend embutido via Chaquopy). Versão atual: 1.2.1.

**Core Value:** Os dados financeiros do dono ficam corretos, disponíveis e protegidos em todas as plataformas — nenhuma mudança deve perder, corromper ou expor esses dados.

### Constraints

- **Compatibilidade**: manter os quatro caminhos de execução do backend (VPS, desktop sidecar, Android embutido, Capacitor remoto) funcionando — correções não podem quebrar um modo que a CI não cobre
- **Dados**: sem perda de dados nem migração destrutiva; migrations só aditivas e testadas com cópia de banco real/descartável
- **Escopo**: o marco v1 (sem features novas) terminou. O marco atual é o painel de vida pessoal, conforme `docs/superpowers/specs/2026-12-25-painel-de-vida-design.md`
- **Idioma**: UI e domínio em pt-BR
- **Segurança de release**: assinatura de código (Developer ID/Authenticode) está fora do marco; qualquer tag pública depende de fechar os itens de release listados

<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->

## Technology Stack

## Languages

- Python 3.12 - backend API (`backend/app/`), CI target (`.github/workflows/testes.yml`, `python-version: "3.12"`; locks compiled with `--python-version 3.12`). VPS needs Python 3.12+ (`deploy/README.md`).
- TypeScript ^5.5 (lock: 5.9.3) - frontend (`frontend/src/`), `strict: true`, `noUnusedLocals`, target ES2020 (`frontend/tsconfig.json`).
- Rust (edition 2021, stable toolchain) - Tauri shell: window, OS vault, sidecar lifecycle, updater (`frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs`).
- Kotlin 2.0.21 - Android `local` flavor shell (`frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/*.kt`).
- Python 3.13 - only inside the Android APK (Chaquopy 17.2) (`frontend/android/app/build.gradle`, `backend/requirements-android.txt`).
- Swift 5.9 - experimental legacy macOS AppKit wrapper (`macos/Sources/main.swift`, `macos/project.yml`) and Capacitor iOS project (`frontend/ios/App/`).
- SQL (SQLite dialect) - versioned migrations `backend/app/migrations/001_inicial.sql` … `024_totp_cifrado.sql`.
- Bash - deploy/ops (`deploy/deploy.sh`, `deploy/backup.sh`, `deploy/preflight.sh`, `deploy/csp-hash.sh`, `scripts/versao.sh`, `frontend/scripts/*.sh`).

## Runtime

- Backend: CPython 3.12 on the VPS under uvicorn (`deploy/fincontrol.service`); frozen with PyInstaller for desktop (`backend/desktop.spec`); CPython 3.13 inside the APK (Chaquopy).
- Frontend build: Node `^20.19.0 || ^22.13.0 || >=24` enforced by `engines` + `engine-strict=true` (`frontend/package.json`, `frontend/.npmrc`). CI uses Node 22.
- Desktop shell: Tauri 2 (WebView2 on Windows, WKWebView on macOS). macOS minimum 11.0 (`frontend/src-tauri/tauri.conf.json`).
- Android: `minSdkVersion 24`, `compileSdk`/`targetSdk 36` (`frontend/android/variables.gradle`), Gradle plugin 8.13.0, JVM target 21.
- iOS: deployment target iOS 15 (`frontend/ios/App/CapApp-SPM/Package.swift`).
- pip (backend) - direct deps in `backend/requirements.txt`; fully pinned + hashed locks `backend/requirements.lock` and `backend/requirements-dev.lock` (generated with `uv pip compile --universal --python-version 3.12 --generate-hashes`; CI installs with `pip install --require-hashes`). Android lock: `backend/requirements-android.txt` (`==` pins, Python 3.13).
- npm (frontend) - `frontend/package-lock.json` present; CI runs `npm ci --ignore-scripts`. `frontend/.npmrc` sets `min-release-age=7` (supply-chain delay).
- Cargo (Tauri shell) - `frontend/src-tauri/Cargo.lock` present; CI runs `cargo test --locked` and `release.yml` runs `tauri build ... -- --locked`, so the lock must carry the current version (mirrored by `scripts/versao.sh`).
- Dependabot (`.github/dependabot.yml`) opens weekly grouped PRs for GitHub Actions, cargo, npm and pip. A pip PR only touches `requirements*.txt`: regenerate both `.lock` files before it can pass CI.
- Gradle wrapper (`frontend/android/gradlew`), Swift Package Manager (`frontend/ios/App/CapApp-SPM/Package.swift`), XcodeGen for the legacy macOS wrapper (`macos/project.yml`).

## Frameworks

- FastAPI 0.165.0 (on Starlette 1.10.0, Pydantic 2.14.4) - HTTP API, routers in `backend/app/routers/`, app wiring in `backend/app/main.py`.
- uvicorn[standard] 0.55.0 - ASGI server (`--proxy-headers --forwarded-allow-ips 127.0.0.1` behind Caddy).
- sqlite3 (stdlib) - raw SQL, no ORM; WAL, `foreign_keys=ON`, `busy_timeout=5000`, custom `norm()` SQL function (`backend/app/db.py`).
- slowapi 0.1.10 - rate limiting (login 5/min per IP) (`backend/app/auth.py`).
- React 18.3.1 + react-dom 18.3.1 - UI (`frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/`).
- react-router-dom 7.18.5 - routing.
- Tailwind CSS 4.3.3 via `@tailwindcss/vite` - styling (`frontend/src/app.css`).
- Fontsource variable fonts: Inter, IBM Plex Sans, JetBrains Mono (`@fontsource-variable/*`).
- qrcode 1.5.4 - TOTP enrollment QR.
- No state-management library; state in `frontend/src/estado.tsx`; offline layer in `frontend/src/offline/` (IndexedDB: `banco.ts`, `fila.ts`, `sincronizador.ts`).
- Tauri 2.11.5 (`tauri = "2"`), plugins `tauri-plugin-opener 2`, `tauri-plugin-biometry =0.2.8`, `tauri-plugin-updater 2.11.0`, `tauri-plugin-process 2`, `tauri-plugin-single-instance =2.4.5` (pinned: 2.5 needs tauri ^2.12) (`frontend/src-tauri/Cargo.toml`).
- Rust crates: `keyring 3.6.3` (Keychain / Credential Manager / Secret Service), `getrandom 0.3`, `base64 0.22`, `hmac 0.12`, `sha2 0.10`, `serde 1`, `serde_json 1`, `windows-sys 0.61` (Windows Job Object).
- Capacitor 8.4.2 (`@capacitor/core|android|ios`, `@capacitor/cli`) with `@aparajita/capacitor-biometric-auth ^10`, `@aparajita/capacitor-secure-storage ^8` (`frontend/capacitor.config.ts`).
- Chaquopy 17.2.0 Gradle plugin - embeds Python in the Android `local` flavor (`frontend/android/build.gradle`).
- PyInstaller >=6,<7 (onedir, no UPX) - desktop sidecar (`backend/requirements-desktop.txt`, `backend/desktop.spec`).
- pytest 9.2.0 - backend (`backend/tests/`, ~45 `test_*.py` files; deps in `backend/requirements-dev.txt`). `pytest-randomly 5.1.0` shuffles test order (CI logs the seed; replay with `-p randomly --randomly-seed=N`; CI also runs `-p no:randomly` and `-k desktop`).
- Vitest ^4.1 (lock 4.1.11) + jsdom ^30 + `@testing-library/react ^16`, `@testing-library/user-event ^14`, `@testing-library/jest-dom ^7`, `fake-indexeddb ^6` - frontend (`frontend/src/**/*.test.ts(x)`; jsdom selected per file via `// @vitest-environment jsdom`).
- `cargo test --locked` - Rust shell, run on `windows-latest` (`.github/workflows/testes.yml`).
- Vite ^7 (lock 7.3.7) + `@vitejs/plugin-react ^5.2` - bundler/dev server, proxies `/api` to `http://localhost:8000` (`frontend/vite.config.ts`).
- `vite-plugin-pwa ^1.3` + Workbox 7.4 (`workbox-core|precaching|routing`) - `injectManifest` strategy with custom service worker `frontend/src/sw.ts`; `--mode desktop` emits a self-destroying SW.
- `@tauri-apps/cli ^2` / `@tauri-apps/api ^2.11.1` - desktop bundling (`npm run macos`, `npm run windows`).
- `tsc --noEmit && vite build` is the `npm run build` pipeline.

## Key Dependencies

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
- `@tauri-apps/plugin-updater ^2.11`, `@tauri-apps/plugin-process ^2.3`, `@choochmeque/tauri-plugin-biometry-api ^0.2.8` - desktop updater/relaunch/biometrics.
- `workbox-*` - service worker precache and navigation fallback.
- Caddy (system package) - TLS (Let's Encrypt), static hosting of `frontend/dist/`, reverse proxy (`deploy/Caddyfile`).
- systemd units `deploy/fincontrol.service` (hardened uvicorn) and `deploy/fincontrol-backup.{service,timer}`.
- `sqlite3` CLI, `rclone`, `age` - backup tooling (`deploy/backup.sh`).
- Android pydantic-core wheels built from sdist with cibuildwheel (`frontend/android/app/wheels/*.whl` + `SHA256SUMS`, `.github/workflows/wheels-android.yml`).

## Configuration

- Required in production: `FINCONTROL_ENV=production` (required in every non-embedded mode; `dev` for development), `SECRET_KEY` (>=32 chars), `FERNET_KEY`, `COOKIE_SECURE=1`; app refuses to boot otherwise (`_validar_ambiente` in `backend/app/inicializacao.py`).
- Storage: `DATA` (SQLite + `uploads/`, default `backend/data/`).
- Optional: `CORS_ORIGINS`, `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`, `VAPID_PUBLIC`, `VAPID_PRIVATE`, `VAPID_SUBJECT`, `LEMBRETE_HORA`, `AGENDADOR`.
- Desktop/Android embedded modes: `MODO` (`desktop`|`android`), `PORTA`, `DESKTOP_TOKEN`, `DESKTOP_DEV` (secrets arrive via stdin/JSON, then are stripped from `os.environ`; `backend/app/desktop.py`, `backend/app/android.py`).
- VPS backup/deploy: `FINCONTROL_BACKUP_PUBKEY` (age public key, unquoted, in `backend/.env`) is required by `deploy/preflight.sh check` before every deploy; see `deploy/README.md`.
- Backup: `BACKUP_DIR`, `BACKUP_REMOTE`, `BACKUP_DIAS`, `BACKUP_PUBKEY`.
- Caddy variables live in `/etc/fincontrol/caddy.env` (`FINCONTROL_DOMAIN`, `FINCONTROL_FRONTEND_DIST`, `FINCONTROL_ACME_EMAIL`), not in the backend `.env`.
- `VITE_API_BASE` - API origin baked into native builds (`frontend/.env.native.example`, validated by `frontend/scripts/checar-api-base.mjs`). Empty for web (same-origin).
- `FINCONTROL_ANDROID_TESTE_LOCAL=1` - enables mixed content for LAN tests in `frontend/capacitor.config.ts`.
- `FINCONTROL_KEYSTORE_PROPERTIES` - override path of Android signing props (default `~/.fincontrol-keys/keystore.properties`).
- CI secrets: `VITE_API_BASE`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `RELEASES_PAT`.
- `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/capacitor.config.ts`, `frontend/src-tauri/tauri.conf.json`, `frontend/src-tauri/Cargo.toml`, `frontend/src-tauri/capabilities/default.json`
- `frontend/android/build.gradle`, `frontend/android/app/build.gradle`, `frontend/android/gradle.properties` (`fincontrolVersionCode=6`, bumped per distributed APK)
- `backend/desktop.spec`, `macos/project.yml`
- Version mirrors kept in sync by `scripts/versao.sh` and asserted by `backend/tests/test_versao.py`: `VERSION`, `frontend/package.json`, `frontend/src-tauri/Cargo.toml`, `frontend/src-tauri/Cargo.lock` (its absence breaks `tauri build --locked`), Xcode `MARKETING_VERSION`.
- Security headers/CSP: `deploy/Caddyfile` mirrored in `frontend/src-tauri/tauri.conf.json`; inline-script hash maintained by `deploy/csp-hash.sh`.
- Secret scanning config: `.gitleaks.toml` (allowlists only the public Tauri updater minisign key ID).

## Platform Requirements

- Python 3.12 venv (`cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`; dev: `requirements-dev.txt`).
- Node ^20.19, ^22.13 or >=24 (`cd frontend && npm install && npm run dev`, port 5173, proxy to uvicorn on 8000).
- Rust stable + Tauri prerequisites for desktop; Xcode for iOS; Android Studio / JDK 21 + `python3.13` on PATH for the Android `local` flavor.
- Initial user bootstrap: `python -m app.setup_user` (password + TOTP; with `FINCONTROL_ENV=dev` in development).
- Linux VPS (Debian/Ubuntu): Caddy → uvicorn on `127.0.0.1:8000` → SQLite + uploads on disk, systemd service user `fincontrol`, code in `/opt/fincontrol`. Deploy with `deploy/deploy.sh` (run as root): `deploy/preflight.sh check` runs before `git pull` and refuses to continue without a valid `FINCONTROL_BACKUP_PUBKEY` and the `age` binary; dependencies install with `pip install --require-hashes -r requirements.lock`.
- Desktop distribution: signed Tauri bundles (macOS `aarch64-apple-darwin` `.dmg` + `.app.tar.gz`; Windows `.msi`/NSIS) published to the GitHub repo `devrafaelbrauner/fincontrol-releases` by `.github/workflows/release.yml` on `v*` tags.
- Android: APK flavors `nuvem` (arm64-v8a, talks to the VPS, release-signed with a local keystore) and `local` (embedded Python backend, `applicationIdSuffix ".local"`, debug-signed); iOS via Xcode from Capacitor. App id: `com.rafaelbrauner.fincontrol`.

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

## Language of the Codebase

- Domain vocabulary: `lancamento`, `entrada`, `compromisso`, `competencia` (`YYYY-MM`), `valor_cents`, `conta_bancaria`, `orcamento`, `meta`, `regra`, `versao`.
- Error messages returned by the API are pt-BR with accents: `raise HTTPException(404, "Entrada não encontrada")` (`backend/app/routers/entradas.py`).
- Write accents in identifiers' prose (comments, strings) but NOT in identifiers: `competencia`, `descricao`, `versao`, `atualizacao`.

## Naming Patterns

- `snake_case.py`, Portuguese nouns: `lembretes.py`, `regras.py`, `desktop_guard.py`, `webauthn_routes.py`.
- One router per resource in `backend/app/routers/<recurso>.py` (plural, kebab-case in URL, snake_case in filename): `contas_fixas.py` → `/contas-fixas`.
- Migrations: `backend/app/migrations/NNN_descricao_em_snake_case.sql` (3-digit zero-padded, monotonically increasing; last is `024_totp_cifrado.sql`).
- Functions/variables: `snake_case`, Portuguese verbs/nouns: `criar`, `listar`, `editar`, `excluir`, `conferir_versao`, `aplicar_regras`, `somar_meses`.
- Router handlers use bare verbs for CRUD (`listar`, `criar`, `editar`, `excluir`), not `get_x`/`post_x`.
- Private helpers: leading underscore (`_validar_senha`, `_config_set`, `_e_data_real`).
- Constants: `UPPER_SNAKE` (`SENHA_MINIMA`, `JANELA_GRACA_SEGUNDOS`, `MAX_SESSOES`, `DIAS_ATRASO_MAX`).
- Pydantic models: `PascalCase` with `In`/`Patch`/`Body` suffix: `EntradaIn`, `EntradaPatch`, `LoginBody`, `CadastroBody`.
- Reusable validated field types via `Annotated`: `DataISO`, `DataFiltro` (`backend/app/util.py`), `Cor` (`backend/app/routers/categorias.py`).
- Logger: `_log = logging.getLogger("uvicorn.error")` at module top (`backend/app/main.py`, `backend/app/lembretes.py`).
- Components and pages: `PascalCase.tsx` (`Modal.tsx`, `AddTransacaoModal.tsx`, `pages/Dashboard.tsx`).
- Non-component modules: `camelCase.ts` (`api.ts`, `backendLocal.ts`, `sessaoOffline.test.ts`, `estadoOffline.ts`).
- Tests co-located: `<modulo>.test.ts` / `<Componente>.test.tsx` next to the source.
- Subfolders by concern: `components/`, `pages/`, `offline/`, `nativo/`.
- Functions/variables: `camelCase`, Portuguese: `guardarSessao`, `drenarFila`, `competenciaAtual`, `paraCents`, `mensagemDeErro`.
- React components: `PascalCase` default export per file (`export default function Entradas()`).
- Types/interfaces: `PascalCase` (`ItemFila`, `StatusItem`, `Cofre`, `EstadoBackend`); local object types use `type X = {...}`, contracts with docs use `interface`.
- Constants: `UPPER_SNAKE` (`INTERVALO_REVALIDACAO_MS`, `LIMITE_RESUME_MS`, `ENFILEIRAVEIS`).
- Hooks: `useX` (`useToast`, `useCompetencia`, `useAtualizacao`, `useContasAtivas`).
- Predicates: `isX` / `ehX` (`isNativo`, `isTauri`, `ehConflito`, `ehFalhaDeRede`).
- Test seams: `_definirXParaTeste` (underscore prefix, exported): `_definirArmazemParaTeste`, `_definirCofreParaTeste`, `_definirBackendParaTeste`, `_definirCascaParaTeste`. Add a seam like this instead of mocking module internals when a module holds a lazily-created singleton.

## Code Style

- Python: 4-space indent, double quotes, trailing commas in multi-line calls, lines up to ~120 chars (long SQL strings and `raise HTTPException(...)` lines run longer). Parenthesised implicit string concatenation for long SQL.
- TypeScript: 2-space indent, double quotes, semicolons, trailing commas in multi-line literals, lines up to ~120–140 chars. Compact one-line handlers are common: `const aoFicarVisivel = () => { if (!document.hidden) revalidar(); };`.
- SQL: UPPERCASE keywords, `?` positional params, snake_case Portuguese columns, money in integer `*_cents` columns.
- Line endings LF. `.gitattributes` forces `frontend/index.html` to `eol=lf` (the CSP script hash depends on it) — never convert it to CRLF.
- Frontend: `frontend/tsconfig.json` has `"strict": true`, `"noUnusedLocals": true`, `"isolatedModules": true`, target ES2020. `npx tsc --noEmit` is a CI gate (`.github/workflows/testes.yml`) and part of `npm run build`. Remove unused locals or the build fails.
- `eslint-disable-next-line react-hooks/exhaustive-deps` appears in a few places (`frontend/src/components/Bloqueio.tsx`, `BuscaGlobal.tsx`, `pages/Recursos.tsx`, and the `versao` reload trigger in five pages). ESLint is installed: `npm run lint` (`frontend/eslint.config.js`, `--max-warnings 0`, only `rules-of-hooks` and `exhaustive-deps` from react-hooks) runs in `Testes` (job `frontend`). Keep the comment where an effect intentionally omits a dep, with a reason.
- Backend: `ruff check` runs in `Testes` (job `backend`) with `backend/ruff.toml` (`ruff==0.17.7`, pinned in `requirements-dev.txt`/`.lock`). Rule set is `E4,E7,E9,F` plus `PLC0415` (no imports inside functions) only for `backend/app/main.py`; elsewhere late imports are deliberate. Code carries Ruff-style suppressions: `# noqa: E402` (imports after env setup in `backend/tests/conftest.py`), `# noqa: SIM115`, `# noqa: S603`, `# noqa: S606`. Keep `# noqa: <code>` specific; never bare `# noqa`.
- Backend SAST: Semgrep `p/owasp-top-ten` runs in CI (`.github/workflows/security.yml`) with `--error`. When an f-string SQL is genuinely safe (identifiers from an allowlist, `?` for values), annotate the line above with `# nosemgrep: <rule-id> — <reason>` (see `backend/app/routers/entradas.py`, `backend/app/util.py`). The reason is mandatory.
- Secrets: `gitleaks` with `.gitleaks.toml`; never commit keys. `.env*` is gitignored; examples live in `deploy/.env.example` and `frontend/.env.native.example`.

## Import Organization

- Inside `backend/app/`, always use relative imports (`from ..util import DataISO`); tests use absolute `from app import ...` and `from .conftest import ...` / `from tests.test_desktop_boot import ...`.
- `from __future__ import annotations` appears only in the embedded-runtime modules (`backend/app/android.py`, `desktop.py`, `desktop_guard.py`).
- Imports that must come after environment setup carry `# noqa: E402` (`backend/tests/conftest.py`).

## Error Handling

- Validate at the schema boundary with Pydantic (`Field(ge=0)`, `DataISO`, `Cor`), not inside each handler. Invalid shapes → 422 automatically.
- Business-rule failures → `raise HTTPException(<status>, "mensagem pt-BR")`: 400 for bad reference/semantic input (`"categoria_id inexistente"`), 404 for missing rows, 409 for conflicts, 429 from slowapi.
- Translate DB integrity errors at the call site: `except sqlite3.IntegrityError: raise HTTPException(400, "categoria_id inexistente")`.
- Optimistic concurrency: PATCH/DELETE on versioned tables accept `If-Match` and call `conferir_versao(db, tabela, id, if_match)` (`backend/app/util.py`); it raises `ConflitoDeVersao`, mapped to 409 by the handler in `backend/app/main.py`. `versao` is an integer counter incremented in every UPDATE (`versao = versao + 1`); never use `atualizado_em` as the version.
- Transactions: `get_db` (`backend/app/db.py`) is used with `Depends(get_db, scope="function")` so the commit happens before the response is sent. Do not `commit()` inside handlers; do commit in standalone jobs (`connect()` + explicit `db.commit()`).
- Background jobs (`backend/app/lembretes.py`) catch broad exceptions only at the outermost loop and use `_log.exception(...)`; inner code lets errors propagate.
- Startup misconfiguration fails closed with `RuntimeError("... inválida ...")` (`_validar_ambiente`, `_validar_desktop` in `backend/app/inicializacao.py`). On the VPS the failure surfaces in `lifespan` and uvicorn exits with code 3 ("Application startup failed").
- All HTTP goes through `api<T>()` in `frontend/src/api.ts`; never call `fetch` directly from a page/component.
- Errors are `Error` objects whose `message` is already user-readable; `mensagemDeErro(detail, fallback)` flattens FastAPI 422 lists to `"campo: mensagem"`. Auth errors also carry `.status`.
- Distinguish network failure (`TypeError`/`AbortError`, `ehFalhaDeRede`) from HTTP errors. Only network failure triggers the offline cache/queue path; 401/409/500 never do.
- Pages catch at the action site and surface with the toast: `toast((e as Error).message, ehConflito(e) ? undefined : "erro")`; on a 409 re-fetch (`carregar()`).
- `catch {}` with an explanatory comment is accepted only for best-effort work (`try { await relerInfo(); } catch { /* ainda reiniciando */ }`).
- Stale-response guard for async loads: a `useRef` request counter (`const id = ++requisicao.current; ... if (id !== requisicao.current) return;`) — see `frontend/src/pages/Entradas.tsx`.

## Logging

- Backend: standard `logging` with the `"uvicorn.error"` logger (`_log.warning/info/exception`), `%`-style lazy args (`_log.warning("... (%r); usando 8h.", bruto)`). `print` only in CLI scripts (`backend/app/setup_user.py`, `gerar_vapid.py`).
- Frontend: no logging framework; `console.warn` only for non-fatal cleanup failures (`frontend/src/sessao.ts`). Do not add `console.log`.
- Never log secrets, tokens, passwords or Fernet keys. Desktop/Android sidecar secrets travel over stdin only and are asserted absent from output/`os.environ` in `backend/tests/test_desktop_boot.py` and `test_android_boot.py`.
- Local-mode readiness proof is `HMAC-SHA256(token, "{porta}:{nonce}")` on `/api/health`. The same message is built in four places that must change together: `backend/app/desktop_guard.py` (`prova_de`), `frontend/src-tauri/src/sidecar.rs`, `RuntimeBackend.kt` (APK `local`) and the smoke in `.github/workflows/release.yml`; `backend/tests/test_prova_porta_nonce.py` cross-checks them. Desktop and the `local` APK must be rebuilt together.
- Desktop sidecar socket: `criar_socket` in `backend/app/desktop.py` pre-binds 127.0.0.1 (`SO_EXCLUSIVEADDRUSE` on Windows, `SO_REUSEADDR` elsewhere) and hands it to `Server.run(sockets=[...])`; a busy port exits with code 4 before any database or secret is touched.

## Comments

- Every non-obvious rule gets a comment explaining the incident or invariant behind it ("Existe porque...", "Antes, X acontecia...", "Reproduzido com 6 chamadas: 3 sessões viravam 0"). See `backend/app/auth.py` (`JANELA_GRACA_SEGUNDOS`), `backend/app/util.py` (`validar_data`, `normalizar_busca`), `frontend/src/estado.tsx`.
- Module docstring (Python) / leading block comment states purpose and non-goals (`backend/app/lembretes.py`, `backend/app/versao.py`, test modules).
- Cross-file mirrors are called out with "mexeu aqui, mexa lá": `SENHA_MINIMA` in `backend/app/auth.py` ↔ `REGRAS` in `frontend/src/pages/Login.tsx`; theme color in `frontend/src/tema.ts`, `frontend/index.html`, `frontend/capacitor.config.ts`, `frontend/vite.config.ts`. Keep these in sync when editing either side.
- Known limitations are labelled `LIMITAÇÃO CONHECIDA:` (`frontend/src/estado.tsx`).
- No `TODO/FIXME` convention; pending work is tracked in `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `PLANO.md`.
- SQL migrations open with a long header comment documenting semantics and decisions (`backend/app/migrations/022_transferencias_split.sql`).
- Python: triple-quoted docstrings on public functions where behavior is non-obvious; first line is a summary, then prose paragraphs. No Sphinx/Google field sections.
- TypeScript: `/** ... */` on exported functions/types; prose, not `@param`/`@returns` tags.

## Function Design

- Backend handlers are small: validate (schema) → check rules → one SQL statement → return a dict. Return plain dicts (`{"id": cur.lastrowid}`, `{"ok": True}`, `{"itens": [...], "total_cents": n}`); no `response_model=` is used anywhere.
- List endpoints return `{"itens": [...], ...totals}`; create returns `{"id": ...}` with `status_code=201`; update/delete return `{"ok": True}`.
- Pass the DB connection explicitly as `db: sqlite3.Connection` first/after params; helpers never open their own connection unless they are jobs.
- Sync handlers (`def`, not `async def`) for all routers — SQLite is synchronous.
- Money is always integer cents (`valor_cents`), never float. Dates are ISO strings `YYYY-MM-DD`; months (`competencia`) are `YYYY-MM`; all "today" logic goes through `hoje()`/`agora_iso()` in `backend/app/util.py` (timezone `America/Sao_Paulo`), never `date.today()` or SQLite `CURRENT_TIMESTAMP` for user-visible stamps.
- Monthly filters use string prefix (`LIKE '2026-08-%'`), so every stored date must pass `validar_data`.
- Text search uses the registered SQL function `norm(x)` (accent/case-insensitive) — see `backend/app/db.py`.
- Frontend: async functions return typed promises; small pure helpers are exported for testing (`paraCents`, `mensagemDeErro`, `assinarRetorno`, `ticksBonitos`).

## Module Design

- Backend: each router module exposes `router = APIRouter(prefix="/x", tags=["x"])`; `backend/app/main.py` includes them all explicitly. A new router must be imported and included there.
- Frontend: pages/components use `export default`; utility modules use named exports; no re-export barrels except deliberate pass-throughs in `frontend/src/api.ts` (`export { isNativo }`).
- `frontend/src/plataforma.ts` is a leaf (platform detection) to avoid an import cycle with `api.ts`/`sessao.ts`/`nativo/cofre.ts` — keep it dependency-free.
- Native/plugin modules are imported dynamically (`await import("@aparajita/capacitor-secure-storage")`) so they never evaluate in node tests.

## Versioning & Release Hygiene

- Single source of truth: `VERSION` at the repo root. Mirrors (`frontend/package.json`, Xcode `MARKETING_VERSION`, `frontend/src-tauri/Cargo.toml`, `frontend/src-tauri/Cargo.lock`, `CHANGELOG.md`) are checked by `backend/tests/test_versao.py`. Bump only with `scripts/versao.sh` (`patch|minor|major|X.Y.Z|sincronizar`).
- `CHANGELOG.md` is updated by hand before tagging; the script does not commit or tag.
- Release/deploy chain tests: `backend/tests/test_deploy_scripts.py` (preflight, deploy lock), `test_cadeia_release.py` (dependabot, signing-key scope), `test_release_versao.py` (`--locked`, tag guard, `versao.sh` with `Cargo.lock`), `test_prova_porta_nonce.py` (proof across Python/Rust/Kotlin/smoke) and `frontend/scripts/latest-json.test.mjs` (`latest.json`: duplicated platform fails, MSI preferred over NSIS).
- Dependency pins: `backend/requirements.txt` / `requirements-dev.txt` hold minimum ranges; `requirements.lock` / `requirements-dev.lock` are hash-pinned (`uv pip compile --universal --python-version 3.12 --generate-hashes`). CI fails if locks are stale. CI installs with `pip install --require-hashes -r requirements-dev.lock`.
- GitHub Actions are pinned by commit SHA with a version comment (`.github/workflows/*.yml`); keep that pattern.

## Commit Messages

<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

## System Overview

```text

```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| App assembly | Middleware, router registration, static SPA serving (importing `app.main` is side-effect free) | `backend/app/main.py` |
| Boot boundary | `inicializar()`: validate env → snapshot secrets → `migrate()` → warn if no account | `backend/app/inicializacao.py`, `backend/app/segredos.py` |
| DB access | Connection factory, `get_db` dependency, migration runner with orphan check | `backend/app/db.py` |
| Auth | Argon2 password + TOTP, JWT access/refresh, session rotation, `require_auth`, rate limiter | `backend/app/auth.py` |
| Passkeys | WebAuthn register/login ceremonies (server mode only) | `backend/app/webauthn_routes.py` |
| Domain helpers | Competência/date validation, on-access fixed-expense generation, `ConflitoDeVersao`/`conferir_versao` | `backend/app/util.py` |
| Automation rules | Validate/apply user rules to a candidate transaction | `backend/app/regras.py` |
| Reminders | Daily push scheduler, pending bills/budgets/commitments, monthly summary | `backend/app/lembretes.py` |
| AI gateway | OpenRouter calls (extract, categorize, insights, assistant) | `backend/app/openrouter.py` |
| Secrets at rest | Fernet encryption of the OpenRouter key | `backend/app/cripto.py` |
| Calendar feed | `.ics` generation | `backend/app/ics.py` |
| Desktop sidecar entry | Reads secrets from stdin, pre-migration backup, uvicorn on 127.0.0.1 | `backend/app/desktop.py` |
| Android embedded entry | Chaquopy entry, free-port bind, quick_check, pre-migration backup | `backend/app/android.py` |
| Local-mode guard | Host/Origin/token (HMAC `{porta}:{nonce}` health proof) ASGI guard | `backend/app/desktop_guard.py` |
| Frontend shell | Boot sequencing per platform, lock screen, router mount | `frontend/src/main.tsx` |
| Frontend layout/routes | Hub layout, route table, error boundary | `frontend/src/App.tsx` |
| API client | Fetch wrapper, auth refresh, offline cache + queue, money helpers | `frontend/src/api.ts` |
| Offline layer | IndexedDB cache/queue, optimistic update, replay | `frontend/src/offline/` |
| Platform detection | `isTauri`/`isAndroidLocal`/`isBackendLocal`/`isNativo`, SW registration | `frontend/src/plataforma.ts` |
| Tauri shell | Window, keychain vault commands, sidecar lifecycle, updater | `frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs` |
| Android local shell | Kotlin runtime that starts the embedded Python backend | `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt` |

## Pattern Overview

- One router module per resource; each owns its Pydantic schemas, SQL and business rules (no service/repository layer). Routers import from `backend/app/util.py`, `backend/app/db.py`, never from each other (exceptions: `ia.py` and `lembretes.py` read shared domain data directly with SQL).
- Raw `sqlite3` with `sqlite3.Row`; no ORM. Schema lives only in versioned SQL migrations.
- Money is INTEGER cents everywhere (`valor_cents`); BRL formatting only at the edge (`brl()` in `backend/app/util.py`, `brl`/`paraCents` in `frontend/src/api.ts`).
- Single user (`sub: "dono"`): no tenants, no RBAC, no user_id columns.
- Runtime mode is selected by `FINCONTROL_MODO` (`desktop` | `android` | unset = server) and changes which routers, middleware and boot checks apply (`MODO_DESKTOP` in `backend/app/auth.py`).
- Same bundle everywhere: platform differences are decided at runtime in `frontend/src/plataforma.ts`, not at build time (except `--mode desktop` for Vite in `frontend/vite.config.ts`).

## Layers

- Purpose: size cap, CORS, local-mode guard, rate limit, error shaping (`detail` in Portuguese).
- Location: `backend/app/main.py`, `backend/app/desktop_guard.py`
- Contains: `LimiteCorpo`, `CorsPorOrigem`, `DesktopGuard`, exception handlers for `RateLimitExceeded` and `ConflitoDeVersao`.
- Depends on: `backend/app/auth.py` (limiter, flags).
- Used by: every request.
- Purpose: one resource per file, prefix `/<recurso>` mounted under `/api`.
- Location: `backend/app/routers/`
- Contains: `categorias`, `contas_fixas`, `contas_bancarias`, `transferencias`, `variaveis`, `entradas`, `metas`, `compromissos`, `dashboard`, `analises`, `busca`, `orcamentos`, `regras`, `lote`, `anexos`, `calendario`, `ia`, `push`, `importador`.
- Depends on: `backend/app/db.py` (`get_db`), `backend/app/util.py`, `backend/app/regras.py`, `backend/app/openrouter.py`.
- Used by: `backend/app/main.py` (registered with `dependencies=[Depends(require_auth)]`).
- Purpose: logic shared by more than one router or by background jobs.
- Location: `backend/app/util.py`, `backend/app/regras.py`, `backend/app/lembretes.py`, `backend/app/ics.py`, `backend/app/openrouter.py`, `backend/app/cripto.py`
- Depends on: `sqlite3.Connection` passed in as an argument (never opens its own, except `lembretes._rodar_isolado`).
- Purpose: schema, connection policy, migrations.
- Location: `backend/app/db.py`, `backend/app/migrations/`
- Pragmas: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`; custom SQL function `norm()` (accent/case-insensitive search, from `util.normalizar_busca`).
- Purpose: single exit point to the API, auth refresh, caching, offline queue.
- Location: `frontend/src/api.ts`, `frontend/src/sessao.ts`, `frontend/src/servidor.ts`, `frontend/src/backendLocal.ts`, `frontend/src/offline/`
- Depends on: `frontend/src/plataforma.ts`, `frontend/src/nativo/`.
- Used by: all of `frontend/src/pages/` and `frontend/src/components/`.
- Purpose: pages (one per route) and shared components.
- Location: `frontend/src/pages/`, `frontend/src/components/`, global styles in `frontend/src/app.css`.
- State: React context only (`frontend/src/estado.tsx`: selected competência + data-version signal; `frontend/src/components/Toast.tsx`). No Redux/Query library.
- Purpose: host the bundle and (in local mode) the backend.
- Location: `frontend/src-tauri/` (Rust), `frontend/android/` (Kotlin/Java, flavors `nuvem` and `local`), `frontend/ios/` (Capacitor SPM), `macos/` (legacy Swift/AppKit fallback).

## Data Flow

### Primary Request Path (authenticated read/write)

### Offline Write Path

### Boot Path (backend)

### Fixed-expense generation (on access, no cron)

### Reminder job

- Server: SQLite only; `config` table holds key/value state (password hash, TOTP secret, `refresh_version`, encrypted AI key, calendar token).
- Client: access token in memory + `localStorage` (web) or native vault (`frontend/src/nativo/cofre.ts`); refresh token httpOnly cookie (web) or vault (native); IndexedDB for cache and queue (`frontend/src/offline/banco.ts`).

## Key Abstractions

- Purpose: transaction-per-request; commit on success, no commit when the handler raises.
- Examples: `backend/app/db.py`, every file in `backend/app/routers/`.
- Pattern: FastAPI generator dependency, `Depends(get_db, scope="function")`. Handlers that must persist before raising call `db.commit()` explicitly (see refresh-token revocation in `backend/app/auth.py`).
- Purpose: optimistic concurrency across devices and the offline queue.
- Examples: `conferir_versao` / `ConflitoDeVersao` in `backend/app/util.py:91-99`, handler in `backend/app/main.py`, `ifMatch` in `frontend/src/offline/fila.ts`.
- Pattern: client sends `If-Match: <versao>`; missing header = last-write-wins; mismatch → 409 `{detail, atualizado_em}` (value is the `versao` counter). Columns added by migrations `013_versao_de_linha.sql` and `018_versao_resto.sql`.
- Purpose: monthly accounting period; all monthly queries filter by `data LIKE 'YYYY-MM-%'` or `competencia = ?`.
- Examples: `validar_competencia`, `somar_meses`, `vencimento` in `backend/app/util.py`.
- Purpose: reject malformed dates at the schema level (`backend/app/util.py`). Use in every Pydantic model that stores a date.
- Purpose: same code, three hosts. `MODO_DESKTOP` (true for `desktop` and `android`) disables docs, passkey, push and calendar routers and enables `DesktopGuard` (`backend/app/main.py:301-345`).
- Purpose: one place to decide behaviour per shell — `isTauri`, `isAndroidLocal`, `isBackendLocal`, `isNativo` in `frontend/src/plataforma.ts`.
- Purpose: user-defined condition → action rules applied to transactions on create/import; rules win, never write on their own (`backend/app/regras.py`, `backend/app/routers/regras.py`, migration `019_regras.sql`).

## Entry Points

- Location: `backend/app/main.py` (`app`)
- Triggers: `uvicorn app.main:app` (systemd unit `deploy/fincontrol.service`, dev: `--reload`).
- Responsibilities: validate env, migrate, mount API; serves `frontend/dist` when present and not in desktop mode.
- Location: `backend/app/desktop.py`, frozen via `backend/desktop.spec` / `backend/fincontrol_desktop.py`
- Triggers: Tauri `frontend/src-tauri/src/sidecar.rs` spawns it, passes secrets on stdin; EOF on stdin = exit.
- Location: `backend/app/android.py` (`iniciar(dados, segredos)`)
- Triggers: Kotlin `RuntimeBackend.kt` via Chaquopy (flavor `local`).
- Location: `backend/app/setup_user.py` (`python -m app.setup_user`); VAPID keys: `backend/app/gerar_vapid.py`.
- Location: `frontend/src/main.tsx` (`iniciar()` → `iniciarLocal()` when `isBackendLocal()`).
- Triggers: `frontend/index.html`.
- Responsibilities: pick server/session/biometric lock, mount `EstadoProvider` + `ToastProvider` + `Raiz` → `App`.
- Location: `frontend/src/sw.ts` (Workbox precache; navigation fallback to `/index.html`, denylist `/api/` and `/calendar/`). Registered only for web, iOS, Android `nuvem` (`prepararServiceWorker` in `frontend/src/plataforma.ts`).
- Location: `frontend/src-tauri/src/main.rs` → `lib.rs` (vault commands restricted to `token`/`refresh_token`, `CHAVES_DA_INTERFACE`).

## Architectural Constraints

- **Threading:** Backend handlers are sync `def` (FastAPI thread pool), one SQLite connection per request, `check_same_thread=False`. The only asyncio task is the reminder scheduler (`backend/app/lembretes.py:590`), which runs work isolated via `_rodar_isolado`. The Android backend runs uvicorn in a daemon thread. Frontend is single-threaded; offline replay is single-flight (`sincronizacaoEmVoo` in `frontend/src/api.ts`).
- **Global state:** `backend/app/auth.py` (`limiter`, `ENV`, `MODO_DESKTOP`, `COOKIE_SECURE`) read at import (a missing `FINCONTROL_ENV` is refused by `inicializar()`; the TOTP seed lives in `config` encrypted as `totp_secret_enc`, module `backend/app/totp_segredo.py`); `auth.SECRET_KEY` and `cripto._MASTER_KEY` no longer exist (accessors read the secrets snapshot in `backend/app/segredos.py`); `backend/app/db.py` (`DATA_DIR`, `DB_PATH`) read at import from `FINCONTROL_DATA`. `app.main` import is side-effect free: `inicializar()` (`backend/app/inicializacao.py`) validates env → snapshots secrets → `migrate()` → warns if no account, and is called by `lifespan` (VPS), `desktop.main()` and `android.iniciar()` after the pre-migration backup and before scrubbing `os.environ`. `DesktopGuard` is built lazily on the first http scope (`GuardaDesktopTardia` in `backend/app/main.py`). Frontend module-level singletons: `accessToken`/`refreshToken` (`frontend/src/sessao.ts`), `salva` API base (`frontend/src/servidor.ts`), local backend `{base, token}` (`frontend/src/backendLocal.ts`), `sincronizacaoEmVoo` (`frontend/src/api.ts`).
- **Circular imports:** Avoided on the frontend by keeping `plataforma.ts` free of `api.ts` imports (documented in its header). Backend: `android.py` imports `desktop.py`; `routers/anexos.py` imports from `auth` and `desktop_guard`; no known cycles.
- **Secrets by mode:** server reads `FINCONTROL_SECRET_KEY`/`FINCONTROL_FERNET_KEY` from env (`backend/.env`); desktop/android receive them via stdin/vault and scrub `os.environ` after `inicializar()` (`backend/app/desktop.py`).
- **Server-only routes:** `calendario` and `push` routers, `webauthn_routes`, and the public `.ics` feed are not mounted when `MODO_DESKTOP` (`ROTAS_SO_SERVIDOR` in `backend/app/main.py`).
- **Body size:** 25 MB ASGI cap (`LimiteCorpo`) mirrors Caddy `request_body max_size 25MB` (`deploy/Caddyfile`); single attachment limit 15 MB (`backend/app/routers/anexos.py`).
- **Timezone:** business time is `America/Sao_Paulo` (`TZ` in `backend/app/util.py`); use `agora_iso()`/`hoje()`, not SQLite `CURRENT_TIMESTAMP`, for user-visible stamps.
- **Single version source:** `VERSION` at repo root; mirrored by `frontend/package.json`, Xcode `MARKETING_VERSION`, `FastAPI(version=...)` via `backend/app/versao.py`; enforced by `backend/tests/test_versao.py`.

## Anti-Patterns

### Opening a second DB connection inside a request

### Writing a date or competência without schema validation

### Mutating a versioned row without bumping `versao`

### Enqueuing server-dependent calls offline

### Branching on platform inside components

## Error Handling

- Backend: `raise HTTPException(status, "mensagem")`; validation 422 from Pydantic; `ConflitoDeVersao` → 409 via handler in `backend/app/main.py`; rate limit → 429 `detail` via custom handler; body cap → 413 JSON from `LimiteCorpo`.
- Production boot fails closed on default/short secrets (`_validar_ambiente` in `backend/app/inicializacao.py`), desktop boot fails closed on missing secrets/token/port (`_validar_desktop`), embedded boot refuses to migrate a corrupt DB or when the pre-migration copy fails (`backend/app/android.py`).
- Migrations: each runs in one transaction with its `schema_migrations` row; with `PRAGMA foreign_keys=OFF` scripts an orphan check runs before COMMIT and rolls back on failure (`backend/app/db.py:migrate`).
- Frontend: `mensagemDeErro` in `frontend/src/api.ts`; `LimiteErro` error boundary per screen in `frontend/src/App.tsx`; global `telaDeErro` fallback in `frontend/src/main.tsx`; network errors (not HTTP errors) alone trigger offline paths (`ehFalhaDeRede`).

## Cross-Cutting Concerns

<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
