---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# Codebase Structure

**Analysis Date:** 2026-12-19

## Directory Layout

```
fincontrol/
├── VERSION                     # Single source of truth for the app version (1.2.1)
├── README.md                   # Setup, auth/push overview, versioning rules
├── CHANGELOG.md                # Per-version notes (test_versao.py requires the section)
├── PLANO.md                    # Original phased roadmap (Phases 0–4; partly outdated)
├── MELHORIAS.md                # Improvement backlog
├── TAREFAS_PENDENTES.md        # Pending tasks list
├── .github/workflows/          # CI: testes, security, release, wheels-android
├── .gitleaks.toml              # Secret-scan config
├── backend/                    # FastAPI + SQLite service (Python)
│   ├── app/                    # Application package
│   │   ├── main.py             # ASGI app assembly, middleware, router registration
│   │   ├── db.py               # SQLite connection + migration runner
│   │   ├── auth.py             # Login/refresh/logout/MFA, JWT, rate limiter, require_auth
│   │   ├── webauthn_routes.py  # Passkeys (server mode only)
│   │   ├── util.py             # Dates, competência, versioning, fixed-expense generation
│   │   ├── regras.py           # Automation-rule engine
│   │   ├── lembretes.py        # Daily push reminder scheduler
│   │   ├── openrouter.py       # AI provider client
│   │   ├── cripto.py           # Fernet encryption helpers
│   │   ├── ics.py              # .ics calendar feed generator
│   │   ├── versao.py           # Reads ../../VERSION
│   │   ├── desktop.py          # Tauri sidecar entry (stdin secrets)
│   │   ├── desktop_guard.py    # Host/Origin/token ASGI guard for embedded modes
│   │   ├── android.py          # Chaquopy entry for Android `local` flavor
│   │   ├── setup_user.py       # CLI: set password + 2FA
│   │   ├── gerar_vapid.py      # CLI: generate VAPID keys
│   │   ├── migrations/         # 001…023_*.sql, applied in filename order
│   │   └── routers/            # One APIRouter per resource (19 modules)
│   ├── tests/                  # pytest suite (conftest.py + test_*.py)
│   ├── desktop.spec            # PyInstaller spec for the sidecar
│   ├── fincontrol_desktop.py   # PyInstaller entry stub
│   ├── requirements*.txt       # Direct deps (server, dev, desktop, android)
│   └── requirements*.lock      # Hashed lock files (CI installs these)
├── frontend/                   # React + TS + Vite SPA and native shells
│   ├── src/                    # Application source
│   │   ├── main.tsx            # Boot (web/native/local-backend)
│   │   ├── App.tsx             # Layout + routes
│   │   ├── api.ts              # API client, money helpers
│   │   ├── sessao.ts, servidor.ts, backendLocal.ts, plataforma.ts, bloqueio.ts, tema.ts, atualizacao.ts, historico.ts, passkeys.ts, estado.tsx, sw.ts
│   │   ├── pages/              # One file per route
│   │   ├── components/         # Shared UI
│   │   ├── offline/            # IndexedDB cache, write queue, replay
│   │   ├── nativo/             # Native bridges (biometria, cofre, Android shell)
│   │   └── app.css             # Global stylesheet (Tailwind v4 + custom CSS)
│   ├── public/                 # PWA icons
│   ├── assets/                 # Logo/splash sources
│   ├── scripts/                # Shell/Node build helpers (apk-*.sh, checar-api-base.mjs, latest-json.mjs)
│   ├── src-tauri/              # Tauri 2 desktop shell (Rust)
│   ├── android/                # Capacitor Android project (flavors nuvem/local)
│   ├── ios/                    # Capacitor iOS project (SPM)
│   ├── capacitor.config.ts, vite.config.ts, tsconfig.json, index.html, package.json
├── deploy/                     # VPS artifacts: Caddyfile, systemd units, deploy/backup/preflight scripts
├── macos/                      # Legacy AppKit WKWebView wrapper (fallback only)
├── scripts/versao.sh           # Bump/sync version mirrors
├── docs/runs/                  # Archived run briefs/decisions (android-local, onda-1-2026-12)
├── pipeline/                   # Agent-pipeline specs/state (SPEC, TASKS, ARCHITECTURE, gates.json)
└── .planning/                  # GSD planning output (this map)
```

## Directory Purposes

**`backend/app/`:**
- Purpose: whole backend. Flat modules for cross-cutting concerns, `routers/` for resources.
- Contains: Python 3.12+ modules, Portuguese identifiers and docstrings.
- Key files: `backend/app/main.py`, `backend/app/db.py`, `backend/app/auth.py`, `backend/app/util.py`.

**`backend/app/routers/`:**
- Purpose: HTTP resources, each `router = APIRouter(prefix="/<recurso>", tags=["<recurso>"])`.
- Contains: `analises.py`, `anexos.py`, `busca.py`, `calendario.py`, `categorias.py`, `compromissos.py`, `contas_bancarias.py`, `contas_fixas.py`, `dashboard.py`, `entradas.py`, `ia.py`, `importador.py`, `lote.py`, `metas.py`, `orcamentos.py`, `push.py`, `regras.py`, `transferencias.py`, `variaveis.py`.
- Registered in the explicit tuple at `backend/app/main.py:338`; a new router does nothing until added there.

**`backend/app/migrations/`:**
- Purpose: versioned schema. Files `NNN_snake_case.sql` (zero-padded 3 digits, currently up to `023_importacoes.sql`).
- Rules: runs inside a transaction opened by the runner — never write `BEGIN`/`COMMIT`/`SAVEPOINT`/`VACUUM`; expand-only; a rebuild of a parent table must start a line with `PRAGMA foreign_keys=OFF` (see `016_compromisso_valor_e_prazo_opcionais.sql`) so the orphan check runs.
- Generated: No. Committed: Yes.

**`backend/tests/`:**
- Purpose: pytest suite; `backend/tests/conftest.py` sets `FINCONTROL_DATA` to a temp dir and a test `FINCONTROL_SECRET_KEY` BEFORE importing `app.main`.
- Naming: `test_<tema>.py` (e.g. `test_auth_sessoes.py`, `test_importador.py`, `test_migracoes.py`).

**`frontend/src/pages/`:**
- Purpose: route components. `Dashboard`, `Analises`, `Assistente`, `Importar`, `ContasFixas`, `Variaveis`, `Entradas`, `Metas`, `Compromissos`, `Recursos`, `Calendario`, `Regras`, `Config`, `Login`.
- Routes declared in `frontend/src/App.tsx`; titles in its `TITULOS` map.

**`frontend/src/components/`:**
- Purpose: shared UI (modals, charts, lock screen, offline bar, server/backend splash screens, global search). Co-located `*.test.tsx`.
- Key files: `frontend/src/components/Modal.tsx`, `frontend/src/components/AddTransacaoModal.tsx`, `frontend/src/components/graficos.tsx`, `frontend/src/components/icones.tsx`.

**`frontend/src/offline/`:**
- Purpose: `banco.ts` (IndexedDB store abstraction, injectable in tests), `cache.ts`, `fila.ts`, `sincronizador.ts`, `otimista.ts`, `estadoOffline.ts`.

**`frontend/src/nativo/`:**
- Purpose: JS bridges to native capabilities: `biometria.ts`, `cofre.ts` (secure storage per platform), `cascaAndroid.ts` (Capacitor plugin `BackendLocal` client).

**`frontend/src-tauri/`:**
- Purpose: Tauri 2 shell. `src/lib.rs` (window, vault commands, updater), `src/sidecar.rs` (backend process lifecycle), `src/main.rs`, `tauri.conf.json`, `capabilities/default.json`, `Cargo.toml`, `icons/`.
- Generated: `target/`, `gen/`, `sidecar-dist/` (gitignored).

**`frontend/android/`:**
- Purpose: Capacitor Android. Gradle flavor dimension `modo`: `nuvem` (remote API; `src/nuvem/…/PluginsDoSabor.java`) and `local` (embedded Python via Chaquopy; `src/local/…/{RuntimeBackend,BackendLocalPlugin,CofreBackend,FinControlApp,PluginsDoSabor}.kt`). Shared `src/main/java/com/rafaelbrauner/fincontrol/MainActivity.java`. Prebuilt Python wheels under `app/wheels/`.

**`frontend/ios/`:**
- Purpose: Capacitor iOS project (`App/App.xcodeproj`, `App/CapApp-SPM`).

**`deploy/`:**
- Purpose: production on a single VPS: `Caddyfile`, `fincontrol.service`, `fincontrol-backup.{service,timer}`, `deploy.sh`, `backup.sh`, `preflight.sh`, `csp-hash.sh`, `.env.example`, `README.md`.

**`macos/`:**
- Purpose: experimental/obsolete Swift AppKit wrapper (`Sources/main.swift`, `project.yml` for XcodeGen). No new features.

**`pipeline/` and `docs/runs/`:**
- Purpose: process documents for the agent pipeline (specs, task lists, readiness gates, run briefs). Not part of the runtime.

## Key File Locations

**Entry Points:**
- `backend/app/main.py`: ASGI `app` (server mode).
- `backend/app/desktop.py`: desktop sidecar entry; `backend/app/android.py`: Android entry.
- `backend/app/setup_user.py`: first-run account creation.
- `frontend/src/main.tsx`: SPA boot; `frontend/index.html`: HTML shell.
- `frontend/src-tauri/src/main.rs`: Tauri binary.

**Configuration:**
- `frontend/vite.config.ts`: Vite + Tailwind + PWA (`injectManifest`, `sw.ts`); `--mode desktop` disables SW/manifest.
- `frontend/tsconfig.json`, `frontend/capacitor.config.ts`, `frontend/src-tauri/tauri.conf.json`.
- `frontend/android/app/build.gradle`, `frontend/android/gradle.properties` (`fincontrolVersionCode`).
- `deploy/.env.example`: server env template (`FINCONTROL_*`).
- `.gitleaks.toml`, `.gitattributes`, `.gitignore`.

**Core Logic:**
- `backend/app/util.py`: dates, competência, `DataISO`, `conferir_versao`, `gerar_lancamentos_fixos`.
- `backend/app/routers/variaveis.py`, `entradas.py`, `contas_fixas.py`: core ledger.
- `backend/app/routers/importador.py`: OFX/CSV import with `origem_hash` dedupe.
- `backend/app/routers/ia.py` + `backend/app/openrouter.py`: AI features.
- `frontend/src/api.ts`: every API call goes through here.

**Testing:**
- Backend: `backend/tests/` (`conftest.py` fixtures).
- Frontend: co-located `frontend/src/**/*.test.ts(x)` (vitest, jsdom, `fake-indexeddb`).
- Tauri: `cargo test` in `frontend/src-tauri/` (see `.github/workflows/testes.yml`).

## Naming Conventions

**Files:**
- Backend modules: `snake_case.py` in Portuguese (`contas_fixas.py`, `desktop_guard.py`).
- Migrations: `NNN_snake_case.sql`.
- Backend tests: `test_<tema>.py`.
- Frontend pages/components: `PascalCase.tsx` (`ContasFixas.tsx`, `AddTransacaoModal.tsx`).
- Frontend non-component modules: `camelCase.ts` in Portuguese (`sessao.ts`, `backendLocal.ts`, `estadoOffline.ts`).
- Frontend tests: `<name>.test.ts(x)` next to the source; IndexedDB-specific: `banco.idb.test.ts`.

**Directories:**
- Lowercase Portuguese, no separators (`nativo`, `offline`, `routers`).

**Identifiers:**
- Domain names are Portuguese (`competencia`, `lancamentos_variaveis`, `valor_cents`, `versao`); API paths are kebab-case (`/contas-fixas`, `/contas-bancarias`); JSON fields snake_case.

## Where to Add New Code

**New API resource (e.g. `/cartoes`):**
- Router: `backend/app/routers/cartoes.py` with `router = APIRouter(prefix="/cartoes", tags=["cartoes"])`, `db = Depends(get_db, scope="function")`.
- Import it and add `cartoes.router` to both the import line and the `for r in (...)` tuple in `backend/app/main.py` (it will inherit `require_auth`). If it must not exist in desktop/Android, add it to `ROTAS_SO_SERVIDOR` there.
- Schema: new `backend/app/migrations/024_<nome>.sql` (next free number). Money as `INTEGER` cents; add `versao INTEGER NOT NULL DEFAULT 1` if edited from multiple devices, and use `conferir_versao` + `versao = versao + 1` in updates.
- Tests: `backend/tests/test_<nome>.py` using the `conftest.py` fixtures.
- Frontend: if offline-writable, add the prefix to `ENFILEIRAVEIS` in `frontend/src/api.ts` and a case in `frontend/src/offline/otimista.ts`.

**New page/screen:**
- Component: `frontend/src/pages/<Nome>.tsx`.
- Route + title: add `<Route>` and a `TITULOS` entry in `frontend/src/App.tsx`; add a hub link where the other pages are linked (`frontend/src/pages/Recursos.tsx` / Dashboard).
- Data: call `api<T>()` from `frontend/src/api.ts`; use `useCompetencia()` / `useAtualizacao` from `frontend/src/estado.tsx`.
- Styles: `frontend/src/app.css`.

**New shared component:**
- Implementation: `frontend/src/components/<Nome>.tsx`, test `frontend/src/components/<Nome>.test.tsx`.

**New native capability:**
- JS-side wrapper in `frontend/src/nativo/<nome>.ts` that branches via `frontend/src/plataforma.ts`.
- Tauri: add a `#[tauri::command]` in `frontend/src-tauri/src/lib.rs` and permit it in `frontend/src-tauri/capabilities/default.json`.
- Android: add plugin methods in `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/BackendLocalPlugin.kt` (local flavor) or register in both `PluginsDoSabor` files.

**Background job / reminder:**
- Add to `backend/app/lembretes.py` (collect → message → dedupe key in `lembretes_enviados`); the scheduler is started by `lifespan` in `backend/app/main.py`.

**Utilities:**
- Backend shared helpers: `backend/app/util.py` (date/competência/validation) — keep router-specific helpers private (`_nome`) inside their router.
- Frontend shared helpers: `frontend/src/api.ts` (money/date: `brl`, `paraCents`, `hojeISO`), otherwise a new `camelCase.ts` beside it in `frontend/src/`.

**Deploy/ops:**
- `deploy/` (scripts and unit files); document in `deploy/README.md`.

**Version bump:**
- `./scripts/versao.sh [major|minor|patch]`, then a `CHANGELOG.md` section.

## Special Directories

**`backend/data/` (runtime):**
- Purpose: SQLite DB (`fincontrol.db`) and `uploads/` (default `FINCONTROL_DATA`).
- Generated: Yes. Committed: No (gitignored).

**`backend/.venv/`, `frontend/node_modules/`:**
- Generated: Yes. Committed: No.

**`frontend/dist/`, `frontend/dev-dist/`:**
- Purpose: Vite build output; served by Caddy in production and by `backend/app/main.py` when present (not in desktop mode).
- Generated: Yes. Committed: No.

**`frontend/src-tauri/target/`, `gen/`, `sidecar-dist/`; `backend/build/`; `macos/build/`, `macos/FinControl.xcodeproj/`:**
- Purpose: Tauri/PyInstaller/Xcode outputs. Generated: Yes. Committed: No.

**`frontend/android/app/wheels/`:**
- Purpose: prebuilt Python wheels for Chaquopy (built by `.github/workflows/wheels-android.yml`).

**`.planning/`:**
- Purpose: GSD planning artifacts, including `.planning/codebase/`. Committed per project policy.

---

*Structure analysis: 2026-12-19*
