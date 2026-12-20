---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
<!-- refreshed: 2026-12-19 -->
# Architecture

**Analysis Date:** 2026-12-19

## System Overview

FinControl is a single-user personal-finance app. One FastAPI process owns one SQLite database; one React/TypeScript bundle (`frontend/dist/`) is wrapped by four shells (browser PWA, Capacitor iOS/Android, Tauri desktop, legacy AppKit). The same Python backend runs in three deployment modes: remote server (VPS), embedded desktop sidecar (Tauri), embedded Android (Chaquopy).

```text
┌───────────────────────────────────────────────────────────────────────────┐
│                         Clients (one React bundle)                         │
├──────────────┬────────────────┬───────────────────┬───────────────────────┤
│ Web PWA      │ Capacitor iOS  │ Capacitor Android │ Tauri 2 desktop       │
│ `sw.ts`      │ `ios/`         │ flavors nuvem/    │ `src-tauri/src/`      │
│ (Caddy dist) │ (remote API)   │ local             │ (sidecar backend)     │
└──────┬───────┴───────┬────────┴─────────┬─────────┴───────────┬───────────┘
       │ same-origin   │ HTTPS + CORS     │ nuvem: HTTPS        │ 127.0.0.1:<port>
       │               │ (native origins) │ local: 127.0.0.1    │ + X-FinControl-Token
       ▼               ▼                  ▼                     ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  Client data layer: `frontend/src/api.ts` (+ `offline/`, `sessao.ts`)      │
│  Bearer JWT · refresh single-flight · GET cache · offline write queue      │
└──────────────────────────────────┬────────────────────────────────────────┘
                                   ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  ASGI middleware stack: `backend/app/main.py`                              │
│  LimiteCorpo (25 MB) → CorsPorOrigem → [DesktopGuard in desktop/android]   │
├───────────────────────────────────────────────────────────────────────────┤
│  `/api` routers (`backend/app/routers/*.py`), all behind `require_auth`    │
│  + `auth.py` (public), `webauthn_routes.py` (public), `/calendar/{tok}.ics`│
├───────────────────────────────────────────────────────────────────────────┤
│  Domain helpers: `util.py`, `regras.py`, `lembretes.py`, `ics.py`,          │
│  `openrouter.py` (AI), `cripto.py` (Fernet)                                │
└──────────────────────────────────┬────────────────────────────────────────┘
                                   ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  `backend/app/db.py` — SQLite WAL, one connection per request              │
│  `backend/app/migrations/NNN_*.sql` applied by `inicializar()` at boot     │
│  `$FINCONTROL_DATA/fincontrol.db` + `uploads/` (attachments)               │
└───────────────────────────────────────────────────────────────────────────┘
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
| Local-mode guard | Host/Origin/token (HMAC health proof) ASGI guard | `backend/app/desktop_guard.py` |
| Frontend shell | Boot sequencing per platform, lock screen, router mount | `frontend/src/main.tsx` |
| Frontend layout/routes | Hub layout, route table, error boundary | `frontend/src/App.tsx` |
| API client | Fetch wrapper, auth refresh, offline cache + queue, money helpers | `frontend/src/api.ts` |
| Offline layer | IndexedDB cache/queue, optimistic update, replay | `frontend/src/offline/` |
| Platform detection | `isTauri`/`isAndroidLocal`/`isBackendLocal`/`isNativo`, SW registration | `frontend/src/plataforma.ts` |
| Tauri shell | Window, keychain vault commands, sidecar lifecycle, updater | `frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs` |
| Android local shell | Kotlin runtime that starts the embedded Python backend | `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt` |

## Pattern Overview

**Overall:** Modular monolith — layered FastAPI (router → raw SQL) over SQLite, with a thin offline-first SPA client reused across web and native shells.

**Key Characteristics:**
- One router module per resource; each owns its Pydantic schemas, SQL and business rules (no service/repository layer). Routers import from `backend/app/util.py`, `backend/app/db.py`, never from each other (exceptions: `ia.py` and `lembretes.py` read shared domain data directly with SQL).
- Raw `sqlite3` with `sqlite3.Row`; no ORM. Schema lives only in versioned SQL migrations.
- Money is INTEGER cents everywhere (`valor_cents`); BRL formatting only at the edge (`brl()` in `backend/app/util.py`, `brl`/`paraCents` in `frontend/src/api.ts`).
- Single user (`sub: "dono"`): no tenants, no RBAC, no user_id columns.
- Runtime mode is selected by `FINCONTROL_MODO` (`desktop` | `android` | unset = server) and changes which routers, middleware and boot checks apply (`MODO_DESKTOP` in `backend/app/auth.py`).
- Same bundle everywhere: platform differences are decided at runtime in `frontend/src/plataforma.ts`, not at build time (except `--mode desktop` for Vite in `frontend/vite.config.ts`).

## Layers

**HTTP/ASGI edge:**
- Purpose: size cap, CORS, local-mode guard, rate limit, error shaping (`detail` in Portuguese).
- Location: `backend/app/main.py`, `backend/app/desktop_guard.py`
- Contains: `LimiteCorpo`, `CorsPorOrigem`, `DesktopGuard`, exception handlers for `RateLimitExceeded` and `ConflitoDeVersao`.
- Depends on: `backend/app/auth.py` (limiter, flags).
- Used by: every request.

**Routers (API + business rules):**
- Purpose: one resource per file, prefix `/<recurso>` mounted under `/api`.
- Location: `backend/app/routers/`
- Contains: `categorias`, `contas_fixas`, `contas_bancarias`, `transferencias`, `variaveis`, `entradas`, `metas`, `compromissos`, `dashboard`, `analises`, `busca`, `orcamentos`, `regras`, `lote`, `anexos`, `calendario`, `ia`, `push`, `importador`.
- Depends on: `backend/app/db.py` (`get_db`), `backend/app/util.py`, `backend/app/regras.py`, `backend/app/openrouter.py`.
- Used by: `backend/app/main.py` (registered with `dependencies=[Depends(require_auth)]`).

**Domain/support modules:**
- Purpose: logic shared by more than one router or by background jobs.
- Location: `backend/app/util.py`, `backend/app/regras.py`, `backend/app/lembretes.py`, `backend/app/ics.py`, `backend/app/openrouter.py`, `backend/app/cripto.py`
- Depends on: `sqlite3.Connection` passed in as an argument (never opens its own, except `lembretes._rodar_isolado`).

**Persistence:**
- Purpose: schema, connection policy, migrations.
- Location: `backend/app/db.py`, `backend/app/migrations/`
- Pragmas: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`; custom SQL function `norm()` (accent/case-insensitive search, from `util.normalizar_busca`).

**Client data layer:**
- Purpose: single exit point to the API, auth refresh, caching, offline queue.
- Location: `frontend/src/api.ts`, `frontend/src/sessao.ts`, `frontend/src/servidor.ts`, `frontend/src/backendLocal.ts`, `frontend/src/offline/`
- Depends on: `frontend/src/plataforma.ts`, `frontend/src/nativo/`.
- Used by: all of `frontend/src/pages/` and `frontend/src/components/`.

**UI:**
- Purpose: pages (one per route) and shared components.
- Location: `frontend/src/pages/`, `frontend/src/components/`, global styles in `frontend/src/app.css`.
- State: React context only (`frontend/src/estado.tsx`: selected competência + data-version signal; `frontend/src/components/Toast.tsx`). No Redux/Query library.

**Native shells:**
- Purpose: host the bundle and (in local mode) the backend.
- Location: `frontend/src-tauri/` (Rust), `frontend/android/` (Kotlin/Java, flavors `nuvem` and `local`), `frontend/ios/` (Capacitor SPM), `macos/` (legacy Swift/AppKit fallback).

## Data Flow

### Primary Request Path (authenticated read/write)

1. Page calls `api<T>(path, options)` (`frontend/src/api.ts:287`). GET goes to `buscarComCache`; mutations to `executarMutacao`.
2. `comAuth` attaches `Authorization: Bearer <access>`; on 401 it refreshes once (single-flight) via `/api/auth/refresh`, then retries.
3. `buscar()` routes the fetch: same-origin/`VITE_API_BASE` normally, or `127.0.0.1:<port>` + `X-FinControl-Token` when `isBackendLocal()` (`frontend/src/api.ts`, `frontend/src/backendLocal.ts`).
4. ASGI stack runs: `LimiteCorpo` → `CorsPorOrigem` → (`DesktopGuard` in local mode) → router (`backend/app/main.py:228-345`).
5. `require_auth` (`backend/app/auth.py:517`) decodes the HS256 JWT, checks `type=access` and `ver == config.refresh_version`.
6. Router handler gets `db = Depends(get_db, scope="function")` (`backend/app/db.py:34`), runs SQL, returns a dict/list; `get_db` commits on success only, closes always.
7. Client stores the GET body in IndexedDB (`guardarGet`) for offline reads.

### Offline Write Path

1. Mutation fails with a network error (`TypeError`/`AbortError`) and the path prefix is in `ENFILEIRAVEIS` (`frontend/src/api.ts`).
2. `enfileirar` persists `{method, path, body, ifMatch}` in the `fila` store (`frontend/src/offline/fila.ts`); `aplicarOtimista` patches the cached list (`frontend/src/offline/otimista.ts`) and a synthetic response (`{id: -n}`) is returned.
3. On `online`/foreground/boot, `sincronizar()` → `drenarFila` replays in order (`frontend/src/offline/sincronizador.ts`): 2xx drops, 409 → `conflito` (does not block others), 400/422 → `permanente`, 5xx → `erro` (retry), network failure stops the drain.

### Boot Path (backend)

1. `uvicorn app.main:app` (server) or `python -m app.desktop` / `app.android.iniciar` (embedded).
2. Embedded entries read secrets (stdin JSON / Kotlin vault), validate, back up the DB if migrations are pending, then import `app.main` (side-effect free) (`backend/app/desktop.py`, `backend/app/android.py`).
3. `inicializar()` (`backend/app/inicializacao.py`): `_validar_ambiente()` (fail closed on default secrets) → snapshot secrets (`backend/app/segredos.py`) → `migrate()` → `_avisar_se_sem_conta()`. Called by `lifespan` (VPS; a failure exits uvicorn with code 3, "Application startup failed"), `desktop.main()` and `android.iniciar()`, after the pre-migration backup and before scrubbing `os.environ`. `DesktopGuard` is built lazily on the first http scope.
4. `lifespan` starts `lembretes.agendador()` as an asyncio task when VAPID keys exist and `FINCONTROL_AGENDADOR != 0` (`backend/app/main.py`).

### Fixed-expense generation (on access, no cron)

1. `GET /dashboard/{competencia}`, `/contas-fixas`, `/ia/*` call `gerar_lancamentos_fixos(db, competencia)` (`backend/app/util.py:63`).
2. It inserts missing `lancamentos_fixos` rows for active `contas_fixas` in that month; idempotent.

### Reminder job

1. `agendador()` runs at start and daily at `FINCONTROL_LEMBRETE_HORA` (default 8h) (`backend/app/lembretes.py:590`).
2. `enviar_lembretes` collects due bills, budget alerts, commitments, and (day 1) the monthly AI insight; sends Web Push; dedupes via `lembretes_enviados` (migration `007_lembretes.sql`).

**State Management:**
- Server: SQLite only; `config` table holds key/value state (password hash, TOTP secret, `refresh_version`, encrypted AI key, calendar token).
- Client: access token in memory + `localStorage` (web) or native vault (`frontend/src/nativo/cofre.ts`); refresh token httpOnly cookie (web) or vault (native); IndexedDB for cache and queue (`frontend/src/offline/banco.ts`).

## Key Abstractions

**`get_db` per-request connection:**
- Purpose: transaction-per-request; commit on success, no commit when the handler raises.
- Examples: `backend/app/db.py`, every file in `backend/app/routers/`.
- Pattern: FastAPI generator dependency, `Depends(get_db, scope="function")`. Handlers that must persist before raising call `db.commit()` explicitly (see refresh-token revocation in `backend/app/auth.py`).

**Row versioning (`versao` + `If-Match`):**
- Purpose: optimistic concurrency across devices and the offline queue.
- Examples: `conferir_versao` / `ConflitoDeVersao` in `backend/app/util.py:91-99`, handler in `backend/app/main.py`, `ifMatch` in `frontend/src/offline/fila.ts`.
- Pattern: client sends `If-Match: <versao>`; missing header = last-write-wins; mismatch → 409 `{detail, atualizado_em}` (value is the `versao` counter). Columns added by migrations `013_versao_de_linha.sql` and `018_versao_resto.sql`.

**Competência (`YYYY-MM`):**
- Purpose: monthly accounting period; all monthly queries filter by `data LIKE 'YYYY-MM-%'` or `competencia = ?`.
- Examples: `validar_competencia`, `somar_meses`, `vencimento` in `backend/app/util.py`.

**Validated date type `DataISO` / `DataFiltro`:**
- Purpose: reject malformed dates at the schema level (`backend/app/util.py`). Use in every Pydantic model that stores a date.

**Runtime mode switch (`FINCONTROL_MODO`):**
- Purpose: same code, three hosts. `MODO_DESKTOP` (true for `desktop` and `android`) disables docs, passkey, push and calendar routers and enables `DesktopGuard` (`backend/app/main.py:301-345`).

**Platform predicates (frontend):**
- Purpose: one place to decide behaviour per shell — `isTauri`, `isAndroidLocal`, `isBackendLocal`, `isNativo` in `frontend/src/plataforma.ts`.

**Automation rules (`regras`):**
- Purpose: user-defined condition → action rules applied to transactions on create/import; rules win, never write on their own (`backend/app/regras.py`, `backend/app/routers/regras.py`, migration `019_regras.sql`).

## Entry Points

**Backend (server):**
- Location: `backend/app/main.py` (`app`)
- Triggers: `uvicorn app.main:app` (systemd unit `deploy/fincontrol.service`, dev: `--reload`).
- Responsibilities: validate env, migrate, mount API; serves `frontend/dist` when present and not in desktop mode.

**Backend (desktop sidecar):**
- Location: `backend/app/desktop.py`, frozen via `backend/desktop.spec` / `backend/fincontrol_desktop.py`
- Triggers: Tauri `frontend/src-tauri/src/sidecar.rs` spawns it, passes secrets on stdin; EOF on stdin = exit.

**Backend (Android):**
- Location: `backend/app/android.py` (`iniciar(dados, segredos)`)
- Triggers: Kotlin `RuntimeBackend.kt` via Chaquopy (flavor `local`).

**Account bootstrap CLI:**
- Location: `backend/app/setup_user.py` (`python -m app.setup_user`); VAPID keys: `backend/app/gerar_vapid.py`.

**Frontend:**
- Location: `frontend/src/main.tsx` (`iniciar()` → `iniciarLocal()` when `isBackendLocal()`).
- Triggers: `frontend/index.html`.
- Responsibilities: pick server/session/biometric lock, mount `EstadoProvider` + `ToastProvider` + `Raiz` → `App`.

**Service worker:**
- Location: `frontend/src/sw.ts` (Workbox precache; navigation fallback to `/index.html`, denylist `/api/` and `/calendar/`). Registered only for web, iOS, Android `nuvem` (`prepararServiceWorker` in `frontend/src/plataforma.ts`).

**Tauri:**
- Location: `frontend/src-tauri/src/main.rs` → `lib.rs` (vault commands restricted to `token`/`refresh_token`, `CHAVES_DA_INTERFACE`).

## Architectural Constraints

- **Threading:** Backend handlers are sync `def` (FastAPI thread pool), one SQLite connection per request, `check_same_thread=False`. The only asyncio task is the reminder scheduler (`backend/app/lembretes.py:590`), which runs work isolated via `_rodar_isolado`. The Android backend runs uvicorn in a daemon thread. Frontend is single-threaded; offline replay is single-flight (`sincronizacaoEmVoo` in `frontend/src/api.ts`).
- **Global state:** `backend/app/auth.py` (`limiter`, `ENV`, `MODO_DESKTOP`, `COOKIE_SECURE`) read at import; `auth.SECRET_KEY` and `cripto._MASTER_KEY` no longer exist (accessors read the secrets snapshot in `backend/app/segredos.py`); `backend/app/db.py` (`DATA_DIR`, `DB_PATH`) read at import from `FINCONTROL_DATA`. `app.main` import is side-effect free: `inicializar()` (`backend/app/inicializacao.py`) validates env → snapshots secrets → `migrate()` → warns if no account, and is called by `lifespan` (VPS), `desktop.main()` and `android.iniciar()` after the pre-migration backup and before scrubbing `os.environ`. `DesktopGuard` is built lazily on the first http scope (`GuardaDesktopTardia` in `backend/app/main.py`). Frontend module-level singletons: `accessToken`/`refreshToken` (`frontend/src/sessao.ts`), `salva` API base (`frontend/src/servidor.ts`), local backend `{base, token}` (`frontend/src/backendLocal.ts`), `sincronizacaoEmVoo` (`frontend/src/api.ts`).
- **Circular imports:** Avoided on the frontend by keeping `plataforma.ts` free of `api.ts` imports (documented in its header). Backend: `android.py` imports `desktop.py`; `routers/anexos.py` imports from `auth` and `desktop_guard`; no known cycles.
- **Secrets by mode:** server reads `FINCONTROL_SECRET_KEY`/`FINCONTROL_FERNET_KEY` from env (`backend/.env`); desktop/android receive them via stdin/vault and scrub `os.environ` after `inicializar()` (`backend/app/desktop.py`).
- **Server-only routes:** `calendario` and `push` routers, `webauthn_routes`, and the public `.ics` feed are not mounted when `MODO_DESKTOP` (`ROTAS_SO_SERVIDOR` in `backend/app/main.py`).
- **Body size:** 25 MB ASGI cap (`LimiteCorpo`) mirrors Caddy `request_body max_size 25MB` (`deploy/Caddyfile`); single attachment limit 15 MB (`backend/app/routers/anexos.py`).
- **Timezone:** business time is `America/Sao_Paulo` (`TZ` in `backend/app/util.py`); use `agora_iso()`/`hoje()`, not SQLite `CURRENT_TIMESTAMP`, for user-visible stamps.
- **Single version source:** `VERSION` at repo root; mirrored by `frontend/package.json`, Xcode `MARKETING_VERSION`, `FastAPI(version=...)` via `backend/app/versao.py`; enforced by `backend/tests/test_versao.py`.

## Anti-Patterns

### Opening a second DB connection inside a request

**What happens:** `connect()` is called directly in handler code.
**Why it's wrong:** bypasses the commit-on-success contract and the per-request transaction; SQLite write locks then conflict with the request's own connection.
**Do this instead:** take `db: sqlite3.Connection = Depends(get_db, scope="function")` as in `backend/app/routers/contas_fixas.py`. `connect()` is for boot-time code only (`backend/app/db.py:migrate`, `backend/app/main.py:_avisar_se_sem_conta`, `backend/app/lembretes.py`).

### Writing a date or competência without schema validation

**What happens:** a `str` field stores a non-ISO date.
**Why it's wrong:** monthly totals filter by string prefix, so a malformed date disappears from dashboard/budgets while still counting in unfiltered sums (see the docstring of `validar_data` in `backend/app/util.py`).
**Do this instead:** use `DataISO` for stored dates and `DataFiltro` for query filters; call `validar_competencia` for `YYYY-MM` path params.

### Mutating a versioned row without bumping `versao`

**What happens:** an UPDATE (including AI-driven writes in `backend/app/routers/ia.py`) leaves `versao` unchanged.
**Why it's wrong:** the offline queue replays with a stale `If-Match`, producing false conflicts or silently overwriting.
**Do this instead:** `versao = versao + 1` in every UPDATE of a versioned table, and call `conferir_versao` when `If-Match` is supplied (pattern in `backend/app/routers/contas_fixas.py`).

### Enqueuing server-dependent calls offline

**What happens:** adding AI, push, auth, import or attachment paths to `ENFILEIRAVEIS`.
**Why it's wrong:** they need the server at call time or are multipart; the queue cannot replay them.
**Do this instead:** keep `ENFILEIRAVEIS` in `frontend/src/api.ts` limited to plain JSON CRUD resources.

### Branching on platform inside components

**What happens:** a page checks `navigator.userAgent` or `window.Capacitor` itself.
**Why it's wrong:** duplicates detection and breaks the local-backend/test seams.
**Do this instead:** import predicates from `frontend/src/plataforma.ts`; platform styling goes through `document.documentElement.dataset.plataforma` (set in `frontend/src/main.tsx`) and `frontend/src/app.css`.

## Error Handling

**Strategy:** HTTP errors carry a Portuguese `detail`; the client turns `detail` (string or FastAPI 422 list) into a readable message.

**Patterns:**
- Backend: `raise HTTPException(status, "mensagem")`; validation 422 from Pydantic; `ConflitoDeVersao` → 409 via handler in `backend/app/main.py`; rate limit → 429 `detail` via custom handler; body cap → 413 JSON from `LimiteCorpo`.
- Production boot fails closed on default/short secrets (`_validar_ambiente` in `backend/app/inicializacao.py`), desktop boot fails closed on missing secrets/token/port (`_validar_desktop`), embedded boot refuses to migrate a corrupt DB or when the pre-migration copy fails (`backend/app/android.py`).
- Migrations: each runs in one transaction with its `schema_migrations` row; with `PRAGMA foreign_keys=OFF` scripts an orphan check runs before COMMIT and rolls back on failure (`backend/app/db.py:migrate`).
- Frontend: `mensagemDeErro` in `frontend/src/api.ts`; `LimiteErro` error boundary per screen in `frontend/src/App.tsx`; global `telaDeErro` fallback in `frontend/src/main.tsx`; network errors (not HTTP errors) alone trigger offline paths (`ehFalhaDeRede`).

## Cross-Cutting Concerns

**Logging:** Python `logging` via the `uvicorn.error` logger (`backend/app/main.py`); embedded Android writes one line per boot step to stderr without values (`backend/app/android.py`). Never log secrets or tokens.
**Validation:** Pydantic models inline in routers; shared types in `backend/app/util.py`; DB `CHECK` constraints in migrations; row-version precondition via `If-Match`.
**Authentication:** `require_auth` dependency applied at router-registration time in `backend/app/main.py` (not per route). Public: `/api/auth/*` (status, cadastro, login, refresh, logout), WebAuthn login, `/api/health`, `/calendar/{token}.ics`. Sessions: access JWT 30 min, refresh JWT 30 days rotated with 30 s grace window, max 10 sessions, TOTP anti-replay, passkeys optional.
**Rate limiting:** slowapi `limiter` (`backend/app/auth.py`), decorators on login/refresh/logout and AI endpoints (`@limiter.limit("10/minute")` in `backend/app/routers/ia.py`).
**Deploy topology:** Caddy terminates TLS, proxies `/api/*` and `/calendar/*` to uvicorn on `127.0.0.1:8000`, serves `frontend/dist` for everything else (`deploy/Caddyfile`, `deploy/fincontrol.service`, `deploy/deploy.sh`).
**Release pipeline:** GitHub Actions in `.github/workflows/` (`testes.yml`, `security.yml`, `release.yml`, `wheels-android.yml`).

---

*Architecture analysis: 2026-12-19*
