---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# Codebase Structure

**Analysis Date:** 2026-12-22

## Directory Layout

```
fincontrol/
├── VERSION                     # Single source of truth for the app version
├── README.md                   # Setup, auth/push overview, versioning rules
├── CHANGELOG.md                # Per-version notes (backend/tests/test_versao.py requires the section)
├── AGENTS.md                   # Agent instructions for the repo
├── PLANO.md, MELHORIAS.md, TAREFAS_PENDENTES.md   # Historic plan / backlog notes
├── .github/
│   ├── dependabot.yml          # actions, cargo (frontend/src-tauri), npm (frontend), pip (backend)
│   └── workflows/              # testes.yml, security.yml, release.yml, wheels-android.yml
├── .gitleaks.toml              # Secret-scan config
├── backend/                    # FastAPI + SQLite service (Python 3.12)
│   ├── app/                    # Application package
│   │   ├── main.py             # ASGI app assembly, middleware, router registration, SPA serving
│   │   ├── inicializacao.py    # inicializar(): boot boundary (validate, migrate, encrypt TOTP, warn)
│   │   ├── segredos.py         # Frozen secrets snapshot (leaf module)
│   │   ├── db.py               # SQLite connection, get_db, migration runner
│   │   ├── auth.py             # Login/refresh/logout/MFA, JWT, limiter, require_auth, MODO_DESKTOP
│   │   ├── totp_segredo.py     # Fernet-encrypted TOTP seed (active/pending slots)
│   │   ├── webauthn_routes.py  # Passkeys (server mode only)
│   │   ├── util.py             # Dates, competência, DataISO, versioning, montar_set, fixed-expense generation
│   │   ├── regras.py           # Automation-rule engine
│   │   ├── lembretes.py        # Daily push reminder scheduler
│   │   ├── openrouter.py       # AI provider client
│   │   ├── cripto.py           # Fernet helpers (OpenRouter key)
│   │   ├── ics.py              # .ics calendar feed generator
│   │   ├── versao.py           # Reads VERSION
│   │   ├── desktop.py          # Tauri sidecar entry (stdin secrets, exclusive bind, backup)
│   │   ├── desktop_guard.py    # Host/Origin/token ASGI guard + HMAC health proof (desktop and android)
│   │   ├── android.py          # Chaquopy entry for the Android `local` flavor
│   │   ├── setup_user.py       # CLI: set password + 2FA
│   │   ├── gerar_vapid.py      # CLI: generate VAPID keys
│   │   ├── migrations/         # 001_inicial.sql … 024_totp_cifrado.sql, applied in filename order
│   │   └── routers/            # One APIRouter per resource (19 modules)
│   ├── tests/                  # pytest suite (conftest.py + ~80 test_*.py)
│   ├── desktop.spec            # PyInstaller spec for the sidecar (onedir)
│   ├── fincontrol_desktop.py   # PyInstaller entry stub -> app.desktop.main
│   ├── ruff.toml               # Lint config (CI runs ruff before pytest)
│   ├── requirements.txt        # Server direct deps (+ requirements.lock, hashed)
│   ├── requirements-dev.txt    # Test/lint deps incl. pytest-randomly (+ requirements-dev.lock)
│   ├── requirements-desktop.txt, requirements-android.txt   # Embedded-mode dependency sets
├── frontend/                   # React + TS + Vite SPA and native shells
│   ├── src/                    # Application source
│   │   ├── main.tsx            # Boot (web / native / local backend)
│   │   ├── App.tsx             # Layout + routes
│   │   ├── api.ts              # API client, cache, offline enqueue, sincronizar(), money helpers
│   │   ├── sessao.ts, servidor.ts, backendLocal.ts, plataforma.ts, bloqueio.ts, tema.ts, atualizacao.ts, historico.ts, passkeys.ts, estado.tsx, sw.ts
│   │   ├── pages/              # One file per route (+ Login)
│   │   ├── components/         # Shared UI
│   │   ├── offline/            # banco, cache, fila, otimista, sincronizador, travaEntreAbas, estadoOffline
│   │   ├── nativo/             # Native bridges: biometria.ts, cofre.ts, cascaAndroid.ts
│   │   └── app.css             # Global stylesheet (Tailwind v4 + custom CSS)
│   ├── public/                 # PWA icons
│   ├── assets/                 # Logo/splash sources
│   ├── scripts/                # apk-{local,release,teste}.sh, checar-api-base.mjs, latest-json.mjs(+test)
│   ├── src-tauri/              # Tauri 2 desktop shell (Rust)
│   │   ├── src/{main,lib,sidecar}.rs
│   │   ├── capabilities/default.json, tauri.conf.json, Cargo.toml/.lock, build.rs, .cargo/audit.toml
│   ├── android/                # Capacitor Android (flavors nuvem/local; Chaquopy for local)
│   ├── ios/                    # Capacitor iOS (SPM)
│   ├── eslint.config.js, vite.config.ts, tsconfig.json, capacitor.config.ts, index.html, package.json, .npmrc, .env.native.example
├── deploy/                     # VPS artifacts: Caddyfile, systemd units, deploy/backup/preflight/csp-hash scripts, .env.example
├── macos/                      # Legacy AppKit WKWebView wrapper (fallback only)
├── scripts/versao.sh           # Bump/sync version mirrors
├── docs/runs/                  # Archived run briefs/decisions (android-local, onda-1-2026-12)
└── .planning/                  # GSD artifacts: PROJECT, REQUIREMENTS, ROADMAP, STATE, phases/01…06, codebase/
```

## Directory Purposes

**`backend/app/`:**
- Purpose: whole backend. Flat modules for cross-cutting concerns, `routers/` for resources.
- Contains: Python modules with Portuguese identifiers and docstrings.
- Key files: `backend/app/main.py`, `backend/app/inicializacao.py`, `backend/app/segredos.py`, `backend/app/db.py`, `backend/app/auth.py`, `backend/app/util.py`.

**`backend/app/routers/`:**
- Purpose: HTTP resources, each `router = APIRouter(prefix="/<recurso>", tags=["<recurso>"])`.
- Contains: `analises.py`, `anexos.py`, `busca.py`, `calendario.py`, `categorias.py`, `compromissos.py`, `contas_bancarias.py`, `contas_fixas.py`, `dashboard.py`, `entradas.py`, `ia.py`, `importador.py`, `lote.py`, `metas.py`, `orcamentos.py`, `push.py`, `regras.py`, `transferencias.py`, `variaveis.py`.
- Registered in the explicit `for r in (...)` tuple in `backend/app/main.py`; a new router does nothing until added there.

**`backend/app/migrations/`:**
- Purpose: versioned schema. Files `NNN_snake_case.sql` (zero-padded 3 digits; last is `024_totp_cifrado.sql`, next free is `025`).
- Rules: the runner opens the transaction (`BEGIN IMMEDIATE` is prepended) — never write `BEGIN`/`COMMIT`/`SAVEPOINT`/`VACUUM`; expand-only; a rebuild of a parent table must have a line starting with `PRAGMA foreign_keys=OFF` (see `016_compromisso_valor_e_prazo_opcionais.sql`) so the orphan check runs. Embedded entries detect "pending" by file name vs `schema_migrations` (`migracoes_pendentes` in `backend/app/desktop.py`) and back up first.
- Generated: No. Committed: Yes.

**`backend/tests/`:**
- Purpose: pytest suite. `backend/tests/conftest.py` sets `FINCONTROL_DATA` (temp dir), a test `FINCONTROL_SECRET_KEY` and `FINCONTROL_ENV=dev` BEFORE importing `app.main`, then calls `inicializar()` at module scope; autouse `banco_limpo` resets state and disables the limiter.
- Naming: `test_<tema>.py`. Groups: auth (`test_auth_sessoes.py`, `test_login_mfa.py`, `test_totp_cifrado.py`, `test_webauthn.py`), boot (`test_boot_sem_efeitos.py`, `test_segredos.py`, `test_migracoes.py`), embedded (`test_desktop_boot.py`, `test_desktop_guard.py`, `test_android_boot.py`, `test_prova_porta_nonce.py`), release/deploy (`test_cadeia_release.py`, `test_release_versao.py`, `test_deploy_scripts.py`), per-resource API tests.

**`frontend/src/pages/`:**
- Purpose: route components: `Dashboard`, `Analises`, `Assistente`, `Importar`, `ContasFixas`, `Variaveis`, `Entradas`, `Metas`, `Compromissos`, `Recursos`, `Calendario`, `Regras`, `Config`, `Login`.
- Routes declared in `frontend/src/App.tsx`; titles in its `TITULOS` map.

**`frontend/src/components/`:**
- Purpose: shared UI (modals, charts, lock screen `Bloqueio`, `OfflineBar`, `TelaServidor`, `TelaBackend`, `BuscaGlobal`, `BannerVersao`). Co-located `*.test.tsx`.

**`frontend/src/offline/`:**
- Purpose: `banco.ts` (IndexedDB abstraction `armazem()`, injectable in tests via `_definirArmazemParaTeste`/`armazemMemoria`), `cache.ts` (GET snapshots), `fila.ts` (write queue), `sincronizador.ts` (replay), `travaEntreAbas.ts` (Web Locks), `otimista.ts` (cache patching), `estadoOffline.ts` (observable flags/counters).

**`frontend/src/nativo/`:**
- Purpose: JS bridges to native capabilities: `biometria.ts`, `cofre.ts` (secure storage per platform), `cascaAndroid.ts` (client for the Capacitor plugin `BackendLocal`).

**`frontend/src-tauri/`:**
- Purpose: Tauri 2 shell. `src/lib.rs` (plugins, vault commands, backend commands), `src/sidecar.rs` (backend process lifecycle, HMAC proof, Job Object), `src/main.rs`, `tauri.conf.json` (bundles `sidecar-dist/fincontrol-backend/` as a resource), `capabilities/default.json`.
- Generated: `target/`, `gen/`, `sidecar-dist/` (gitignored).

**`frontend/android/`:**
- Purpose: Capacitor Android. Gradle flavor dimension `modo`: `nuvem` (remote API; `src/nuvem/java/…/PluginsDoSabor.java`) and `local` (embedded Python via Chaquopy; `src/local/java/com/rafaelbrauner/fincontrol/{RuntimeBackend,BackendLocalPlugin,CofreBackend,FinControlApp,PluginsDoSabor}.kt`). Shared `src/main/java/com/rafaelbrauner/fincontrol/MainActivity.java`. Prebuilt pydantic-core wheels in `app/wheels/` (checksums in `SHA256SUMS`; built by `.github/workflows/wheels-android.yml`). The `local` build copies backend sources and `VERSION` into the APK (`copiarBackendLocal` in `frontend/android/app/build.gradle`).

**`frontend/ios/`:**
- Purpose: Capacitor iOS project (`App/App.xcodeproj`, `App/CapApp-SPM`).

**`deploy/`:**
- Purpose: single-VPS production: `Caddyfile`, `fincontrol.service`, `fincontrol-backup.{service,timer}`, `deploy.sh`, `backup.sh`, `preflight.sh`, `csp-hash.sh`, `.env.example`, `README.md`.

**`macos/`:**
- Purpose: obsolete Swift AppKit wrapper (`Sources/main.swift`, `project.yml`). No new features.

**`.planning/`:**
- Purpose: GSD artifacts. `codebase/` (this map), `phases/01…06-*` (milestone v1), `PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `v1-MILESTONE-AUDIT.md`.

## Key File Locations

**Entry Points:**
- `backend/app/main.py`: ASGI `app` (server mode; `uvicorn app.main:app`).
- `backend/app/desktop.py` (`main()`), `backend/fincontrol_desktop.py`: desktop sidecar.
- `backend/app/android.py` (`iniciar`): Android backend.
- `backend/app/setup_user.py`: first-run account creation (server).
- `frontend/src/main.tsx`: SPA boot; `frontend/index.html`: HTML shell.
- `frontend/src-tauri/src/main.rs` → `lib.rs`: Tauri binary.

**Configuration:**
- `deploy/.env.example`: server env template (`FINCONTROL_*`).
- `frontend/vite.config.ts`: Vite + Tailwind + PWA (`injectManifest`, `sw.ts`); `--mode desktop` build for Tauri.
- `frontend/tsconfig.json`, `frontend/eslint.config.js`, `frontend/capacitor.config.ts`, `frontend/src-tauri/tauri.conf.json`, `backend/ruff.toml`.
- `frontend/android/app/build.gradle`, `frontend/android/gradle.properties`.
- `.gitleaks.toml`, `.gitattributes`, `.gitignore`.

**Core Logic:**
- `backend/app/util.py`: dates, competência, `DataISO`, `conferir_versao`, `montar_set`, `gerar_lancamentos_fixos`.
- `backend/app/routers/variaveis.py`, `entradas.py`, `contas_fixas.py`, `contas_bancarias.py`, `transferencias.py`: core ledger.
- `backend/app/routers/importador.py`: OFX/CSV import with `origem_hash` dedupe.
- `backend/app/routers/ia.py` + `backend/app/openrouter.py`: AI features.
- `frontend/src/api.ts`: every API call goes through here; `frontend/src/offline/`: offline behavior.

**Testing:**
- Backend: `backend/tests/` (`conftest.py` fixtures).
- Frontend: co-located `frontend/src/**/*.test.ts(x)` (vitest); `frontend/scripts/latest-json.test.mjs`.
- Tauri: `cargo test --locked` in `frontend/src-tauri/` (see `.github/workflows/testes.yml`).

## Naming Conventions

**Files:**
- Backend modules: `snake_case.py` in Portuguese (`contas_fixas.py`, `desktop_guard.py`).
- Migrations: `NNN_snake_case.sql`.
- Backend tests: `test_<tema>.py`.
- Frontend pages/components: `PascalCase.tsx` (`ContasFixas.tsx`, `AddTransacaoModal.tsx`).
- Frontend non-component modules: `camelCase.ts` in Portuguese (`sessao.ts`, `backendLocal.ts`, `travaEntreAbas.ts`).
- Frontend tests: `<name>.test.ts(x)` next to the source; IndexedDB-specific: `banco.idb.test.ts`.
- Rust: `snake_case.rs`; Kotlin: `PascalCase.kt`.

**Directories:**
- Lowercase Portuguese, no separators (`nativo`, `offline`, `routers`).

**Identifiers:**
- Domain names Portuguese (`competencia`, `lancamentos_variaveis`, `valor_cents`, `versao`); API paths kebab-case (`/contas-fixas`, `/contas-bancarias`); JSON fields snake_case; env vars `FINCONTROL_*`.

## Where to Add New Code

**New API resource (e.g. `/cartoes`):**
- Router: `backend/app/routers/cartoes.py` with `router = APIRouter(prefix="/cartoes", tags=["cartoes"])`, `db = Depends(get_db, scope="function")`.
- Register: add to the import line and the `for r in (...)` tuple in `backend/app/main.py` (inherits `require_auth`). If it must not exist in desktop/Android, add it to `ROTAS_SO_SERVIDOR` as well.
- PATCH: declare `COLUNAS_EDITAVEIS = frozenset({...})` and use `montar_set` from `backend/app/util.py`.
- Schema: `backend/app/migrations/025_<nome>.sql` (next free number). Money as `INTEGER` cents; `versao INTEGER NOT NULL DEFAULT 1` if edited from multiple devices, with `conferir_versao` + `versao = versao + 1`.
- Tests: `backend/tests/test_<nome>.py` using `conftest.py` fixtures.
- Frontend: if offline-writable, add the prefix to `ENFILEIRAVEIS` in `frontend/src/api.ts` and a case in `frontend/src/offline/otimista.ts`.

**New page/screen:**
- Component: `frontend/src/pages/<Nome>.tsx`; route + `TITULOS` entry in `frontend/src/App.tsx`; link from `frontend/src/pages/Recursos.tsx` or Dashboard.
- Data via `api<T>()` from `frontend/src/api.ts`; `useCompetencia()` / `useAtualizacao` from `frontend/src/estado.tsx`; styles in `frontend/src/app.css`.

**New shared component:**
- `frontend/src/components/<Nome>.tsx` + `frontend/src/components/<Nome>.test.tsx`.

**New boot step or startup validation (backend):**
- Add inside `inicializar()` in `backend/app/inicializacao.py` (after `_validar_ambiente`, before or after `migrate()` as the data dependency requires); NOT at import time of any module. Extend `backend/tests/test_boot_sem_efeitos.py` expectations if import behavior is touched.

**New secret:**
- Add a field to `Segredos` and read it in `segredos.carregar()` (`backend/app/segredos.py`); add validation to `_validar_ambiente`/`_validar_desktop`; for embedded modes add it to the stdin/vault contract in `backend/app/desktop.py` (`CHAVES`, `SEGREDOS_ENV`) and `frontend/src-tauri/src/sidecar.rs` / `CofreBackend.kt`.

**New offline queue behavior:**
- Replay rules in `frontend/src/offline/sincronizador.ts`; storage in `frontend/src/offline/fila.ts`/`banco.ts` (bump `VERSAO` and add an upgrade path for any schema change); cross-tab concerns in `frontend/src/offline/travaEntreAbas.ts`.

**New native capability:**
- JS wrapper `frontend/src/nativo/<nome>.ts` branching via `frontend/src/plataforma.ts`.
- Tauri: `#[tauri::command]` in `frontend/src-tauri/src/lib.rs`, register in `generate_handler!`, permit in `frontend/src-tauri/capabilities/default.json`.
- Android: plugin methods in `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/BackendLocalPlugin.kt` (local flavor) or register in both `PluginsDoSabor` files.

**Background job / reminder:**
- Add to `backend/app/lembretes.py` (collect → message → dedupe key in `lembretes_enviados`); the scheduler is started by `lifespan` in `backend/app/main.py`.

**Utilities:**
- Backend shared helpers: `backend/app/util.py`; keep router-specific helpers private (`_nome`) inside their router.
- Frontend shared helpers: money/date helpers live in `frontend/src/api.ts` (`brl`, `paraCents`, `hojeISO`); otherwise a new `camelCase.ts` in `frontend/src/`.

**Deploy/ops:**
- `deploy/` scripts and units; document in `deploy/README.md`; `backend/tests/test_deploy_scripts.py` covers script behavior.

**CI/release:**
- Workflows in `.github/workflows/`; dependency ecosystems in `.github/dependabot.yml`. Backend locks must be regenerated when `requirements*.txt` change (CI diffs them).

**Version bump:**
- `./scripts/versao.sh [major|minor|patch|X.Y.Z|sincronizar]`, then a `CHANGELOG.md` section; the release tag must equal `VERSION`.

## Special Directories

**`backend/data/` (runtime default of `FINCONTROL_DATA`):**
- Purpose: `fincontrol.db`, `uploads/`, `backups/` (embedded pre-migration copies). Generated: Yes. Committed: No. Never read the `.db` files when mapping.

**`backend/.venv/`, `frontend/node_modules/`:**
- Generated: Yes. Committed: No.

**`frontend/dist/`, `frontend/dev-dist/`:**
- Purpose: Vite build output; served by Caddy in production and by `backend/app/main.py` when `dist/assets` exists (never in embedded mode). Generated: Yes. Committed: No.

**`frontend/src-tauri/target/`, `gen/`, `sidecar-dist/`; `backend/build/`, `backend/dist/`; `macos/build/`:**
- Purpose: Tauri/PyInstaller/Xcode outputs. Generated: Yes. Committed: No.

**`frontend/android/app/wheels/`:**
- Purpose: prebuilt Python wheels for Chaquopy. Generated: by CI workflow. Committed: Yes.

**`.planning/`:**
- Purpose: GSD artifacts, including `.planning/codebase/`. Committed per project policy.

---

*Structure analysis: 2026-12-22*
