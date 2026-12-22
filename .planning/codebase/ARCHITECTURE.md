---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
<!-- refreshed: 2026-12-22 -->
# Architecture

**Analysis Date:** 2026-12-22

## System Overview

FinControl is a single-user personal-finance app. One FastAPI process owns one SQLite database; one React/TypeScript bundle (`frontend/dist/`) is wrapped by four shells (browser PWA, Capacitor iOS/Android, Tauri desktop, legacy AppKit). The same Python backend runs in three hosts: remote server (VPS behind Caddy), embedded desktop sidecar (Tauri), embedded Android (Chaquopy, flavor `local`).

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
│  ASGI middleware: `backend/app/main.py`                                    │
│  LimiteCorpo (25 MB) → CorsPorOrigem | CORSMiddleware(desktop/android)     │
│  → GuardaDesktopTardia/DesktopGuard (only MODO_DESKTOP)                    │
├───────────────────────────────────────────────────────────────────────────┤
│  `/api` routers (`backend/app/routers/*.py`) behind `require_auth`         │
│  + `auth.py` (public), `webauthn_routes.py` (server only),                 │
│  `/calendar/{tok}.ics` (server only, public)                               │
├───────────────────────────────────────────────────────────────────────────┤
│  Domain helpers: `util.py`, `regras.py`, `lembretes.py`, `ics.py`,          │
│  `openrouter.py` (AI), `cripto.py` + `totp_segredo.py` (Fernet at rest)    │
├───────────────────────────────────────────────────────────────────────────┤
│  Boot boundary: `inicializacao.py` + `segredos.py` (secrets snapshot)      │
└──────────────────────────────────┬────────────────────────────────────────┘
                                   ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  `backend/app/db.py` — SQLite WAL, one connection per request              │
│  `backend/app/migrations/NNN_*.sql` applied by `inicializar()` → `migrate()`│
│  `$FINCONTROL_DATA/fincontrol.db` + `uploads/` + `backups/`                │
└───────────────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| App assembly | Middleware, router registration, SPA static serving. Importing `app.main` is side-effect free (no dir/DB creation, no migrate, no secret read) | `backend/app/main.py` |
| Boot boundary | `inicializar()`: snapshot secrets → validate env → `migrate()` → encrypt legacy TOTP → warn if no account; idempotent, thread-locked | `backend/app/inicializacao.py` |
| Secrets snapshot | Frozen `Segredos` dataclass read from `os.environ` once; fail-closed accessors in strict mode | `backend/app/segredos.py` |
| DB access | `connect()`, `get_db` dependency, migration runner with orphan check | `backend/app/db.py` |
| Auth | Argon2 password, TOTP (anti-replay), JWT access/refresh, session rotation with grace window, `require_auth`, slowapi `limiter` | `backend/app/auth.py` |
| TOTP at rest | Fernet-encrypted TOTP seed, active/pending slots, `cifrar_legado` at boot | `backend/app/totp_segredo.py` |
| Passkeys | WebAuthn register/login (server mode only; rate-limited 10/min) | `backend/app/webauthn_routes.py` |
| Domain helpers | Date/competência validation, `DataISO`, on-access fixed-expense generation, `ConflitoDeVersao`/`conferir_versao`, `montar_set` | `backend/app/util.py` |
| Automation rules | Validate/apply user rules to a candidate transaction | `backend/app/regras.py` |
| Reminders | Daily push scheduler (asyncio task started by `lifespan`) | `backend/app/lembretes.py` |
| AI gateway | OpenRouter calls (extract, categorize, insights, assistant) | `backend/app/openrouter.py` |
| Secrets at rest | Fernet encryption of the OpenRouter key | `backend/app/cripto.py` |
| Calendar feed | `.ics` generation | `backend/app/ics.py` |
| Desktop sidecar entry | stdin secrets, early exclusive bind, pre-migration backup, uvicorn on `127.0.0.1`, EOF watchdog | `backend/app/desktop.py` |
| Android embedded entry | Chaquopy entry `iniciar(dados, segredos)`, bind `:0`, `quick_check`, pre-migration backup, uvicorn in daemon thread | `backend/app/android.py` |
| Local-mode guard | Host/Origin/token ASGI guard + HMAC `porta:nonce` health proof | `backend/app/desktop_guard.py` |
| Version source | Reads `VERSION` (repo root, or copied next to `app/` in the APK) | `backend/app/versao.py` |
| Frontend boot | Per-platform boot sequencing, lock screen, router mount | `frontend/src/main.tsx` |
| Frontend layout/routes | Hub layout, route table, error boundary | `frontend/src/App.tsx` |
| API client | Fetch wrapper, auth refresh, GET cache, offline enqueue, `sincronizar()` | `frontend/src/api.ts` |
| Offline layer | IndexedDB cache/queue, optimistic patch, replay, cross-tab lock | `frontend/src/offline/` |
| Platform detection | `isTauri`/`isAndroidLocal`/`isBackendLocal`/`isNativo`, SW registration | `frontend/src/plataforma.ts` |
| Local backend client | Shared core over Tauri/Capacitor shells: state, `{base, token}`, restart | `frontend/src/backendLocal.ts`, `frontend/src/nativo/cascaAndroid.ts` |
| Tauri shell | Window, keychain vault commands, sidecar lifecycle, updater, single-instance | `frontend/src-tauri/src/lib.rs`, `frontend/src-tauri/src/sidecar.rs` |
| Android local shell | Kotlin runtime that starts the embedded Python backend and proves the health HMAC | `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt` |

## Pattern Overview

**Overall:** Modular monolith — layered FastAPI (router → raw SQL) over SQLite, with a thin offline-first SPA client reused across web and native shells.

**Key Characteristics:**
- One router module per resource; each owns its Pydantic schemas, SQL and business rules (no service/repository layer). Routers import from `backend/app/util.py` and `backend/app/db.py`, not from each other.
- Raw `sqlite3` with `sqlite3.Row`; no ORM. Schema lives only in versioned SQL migrations (`001`…`024`).
- Dynamic `PATCH` updates go through `montar_set(campos, COLUNAS_EDITAVEIS)` (`backend/app/util.py`): column names are interpolated, so only names in the router's `frozenset` pass; anything else raises `ColunaNaoPermitida`. Values stay `?`-parameterized.
- Money is INTEGER cents everywhere (`valor_cents`); BRL formatting only at the edge (`brl()` in `backend/app/util.py`, `brl`/`paraCents` in `frontend/src/api.ts`).
- Single user (JWT `sub: "dono"`): no tenants, no RBAC, no user_id columns.
- Runtime mode is selected by `FINCONTROL_MODO` (`desktop` | `android` | unset = server); `MODO_DESKTOP` (`backend/app/auth.py`) is true for both embedded modes and changes routers, middleware and boot checks.
- Same bundle everywhere: platform differences are decided at runtime in `frontend/src/plataforma.ts`, not at build time (except `--mode desktop` for Vite).

## Layers

**HTTP/ASGI edge:**
- Purpose: size cap, CORS, local-mode guard, rate limit, error shaping (`detail` in Portuguese).
- Location: `backend/app/main.py`, `backend/app/desktop_guard.py`
- Contains: `LimiteCorpo` (25 MB, counts chunked bytes), `CorsPorOrigem` (server: native origins never get credentials), `CORSMiddleware` + `GuardaDesktopTardia` (embedded), handlers for `RateLimitExceeded` (429 + `Retry-After`) and `ConflitoDeVersao` (409 + `atualizado_em`).
- Depends on: `backend/app/auth.py` (limiter, `MODO_DESKTOP`), `backend/app/segredos.py`.
- Used by: every request.

**Routers (API + business rules):**
- Purpose: one resource per file, prefix `/<recurso>` mounted under `/api`.
- Location: `backend/app/routers/`
- Contains: `categorias`, `contas_fixas`, `contas_bancarias`, `transferencias`, `variaveis`, `entradas`, `metas`, `compromissos`, `dashboard`, `analises`, `busca`, `orcamentos`, `regras`, `lote`, `anexos`, `calendario`, `ia`, `push`, `importador`.
- Depends on: `backend/app/db.py` (`get_db`), `backend/app/util.py`, `backend/app/regras.py`, `backend/app/openrouter.py`.
- Used by: `backend/app/main.py` (registered with `dependencies=[Depends(require_auth)]`); `calendario` and `push` are skipped when `MODO_DESKTOP` (`ROTAS_SO_SERVIDOR`).

**Domain/support modules:**
- Purpose: logic shared by more than one router or by background jobs.
- Location: `backend/app/util.py`, `backend/app/regras.py`, `backend/app/lembretes.py`, `backend/app/ics.py`, `backend/app/openrouter.py`, `backend/app/cripto.py`, `backend/app/totp_segredo.py`
- Depends on: a `sqlite3.Connection` passed as argument (never opens its own, except `lembretes._rodar_isolado` and boot code).

**Boot/secrets:**
- Purpose: one explicit boot boundary and one place secrets live in memory.
- Location: `backend/app/inicializacao.py`, `backend/app/segredos.py`
- `segredos.py` is a leaf module (imports nothing from `app`) so `auth` and `cripto` can use it without cycles.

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
- Location: `frontend/src/pages/`, `frontend/src/components/`, global styles `frontend/src/app.css`.
- State: React context only (`frontend/src/estado.tsx`, `frontend/src/components/Toast.tsx`). No Redux/Query library.

**Native shells:**
- Location: `frontend/src-tauri/` (Rust), `frontend/android/` (Kotlin/Java, flavors `nuvem` and `local`), `frontend/ios/` (Capacitor SPM), `macos/` (legacy AppKit, no new features).

## Data Flow

### Primary Request Path (authenticated read/write)

1. Page calls `api<T>(path, options)` (`frontend/src/api.ts`). GET → `buscarComCache`; mutations → `executarMutacao`.
2. `comAuth` attaches `Authorization: Bearer <access>`; on 401 it refreshes once (single-flight) via `/api/auth/refresh`, then retries.
3. `buscar()` routes the fetch: same-origin / `VITE_API_BASE` / cofre `api_base` normally, or `127.0.0.1:<port>` + `X-FinControl-Token` when `isBackendLocal()` (`frontend/src/servidor.ts`, `frontend/src/backendLocal.ts`).
4. ASGI stack: `LimiteCorpo` → CORS → (`DesktopGuard` in embedded mode) → router.
5. `require_auth` (`backend/app/auth.py`) decodes the HS256 JWT with `segredos.secret_key()`, checks `type=access` and `ver == config.refresh_version`.
6. Handler gets `db = Depends(get_db, scope="function")` (`backend/app/db.py`): the commit runs BEFORE the response leaves (`backend/tests/test_commit_antes_resposta.py`); a failing commit becomes a 500, never a lost 200. Connection always closes.
7. Client stores the GET body in IndexedDB (`guardarGet`) for offline reads.

### Boot Path (backend) — `inicializar()`

`inicializar()` (`backend/app/inicializacao.py`) is the only place that validates, migrates and snapshots. Order:

1. `segredos.carregar()` — freeze `FINCONTROL_SECRET_KEY`, `FINCONTROL_FERNET_KEY`, `FINCONTROL_DESKTOP_TOKEN`, `FINCONTROL_PORTA`, `FINCONTROL_VAPID_PRIVATE` into a `Segredos` snapshot.
2. `_validar_ambiente(snap)` — `FINCONTROL_ENV` must be set (else refuse to boot); desktop/android: key ≥32 chars, Fernet key, token 64 hex, port 1–65535; production: non-default `SECRET_KEY` ≥32, Fernet key, `FINCONTROL_COOKIE_SECURE=1`. Runs before touching the DB: a refused config creates and migrates nothing.
3. `db.migrate()` — each `NNN_*.sql` in one transaction together with its `schema_migrations` row.
4. `_cifrar_totp_legado()` — encrypts a plaintext TOTP seed in `config`; verifies round-trip before wiping the plaintext; raises on bad Fernet key.
5. `_avisar_se_sem_conta()` — production without `senha_hash` logs a warning (use `python -m app.setup_user`).

On any exception the snapshot is discarded (`segredos.descartar()`), the flag stays unset and a retry is allowed; strict accessors then raise rather than use the refused config. Success sets `_feito`; later calls are no-ops (lock `_trava`).

Callers:
- **Server (VPS):** `uvicorn app.main:app` → `lifespan` calls `inicializar()` before the port opens (failure = "Application startup failed", exit 3). Then `lifespan` starts `lembretes.agendador()` if `agendador_habilitado()` (VAPID present and `FINCONTROL_AGENDADOR != 0`) and cancels it on shutdown.
- **Desktop sidecar:** `desktop.main()` (below).
- **Android:** `android.iniciar()` (below).
- **Tests:** `backend/tests/conftest.py` calls it at module scope after setting `FINCONTROL_DATA`, `FINCONTROL_SECRET_KEY`, `FINCONTROL_ENV=dev`.

`DesktopGuard` is built lazily by `GuardaDesktopTardia` on the first http/websocket scope (Starlette builds the middleware stack on the `lifespan` scope, before startup), from `segredos.atual()`. Without a valid snapshot it raises and the first request fails closed.

### Desktop sidecar flow (Tauri ↔ Python)

1. `frontend/src-tauri/src/lib.rs` `setup` → `sidecar::iniciar` (own thread; the window opens without waiting). `Sidecar` keeps `Estado` (`iniciando`/`pronto`/`falhou`), a generation counter, up to `MAX_REINICIOS=3` automatic restarts, and a Condvar so only one backend process is live. Windows: child in a Job Object with KILL_ON_CLOSE (mandatory; without it the backend does not start).
2. The shell picks a free port and a fresh 64-hex token per attempt, reads `backend_secret_key`/`backend_fernet_key` from the OS keychain vault (never the `token`), spawns `fincontrol-backend` (PyInstaller onedir from `backend/desktop.spec`, entry `backend/fincontrol_desktop.py`) with public env `FINCONTROL_DATA`, `FINCONTROL_PORTA`, `FINCONTROL_AGENDADOR=0`, `FINCONTROL_MODO=desktop`, and writes ONE JSON line `{"secret_key","fernet_key","token"}` to stdin (kept open).
3. `app.desktop.main()`: validate stdin line and port → `criar_socket(porta)` BEFORE importing the app (Windows `SO_EXCLUSIVEADDRUSE`, else `SO_REUSEADDR`; busy port exits code 4 without creating a DB) → start the stdin-EOF watchdog thread (EOF = `os._exit(0)`) → secrets into `os.environ` → import `app.db`; if DB exists and migrations are pending, `copiar_antes_de_migrar` (SQLite backup API → `<data>/backups/pre-migracao-<versão>-<carimbo>.db`, keep 5, failure exits code 3) → import `app.main` → `inicializar()` → `remover_segredos_do_ambiente()` → `uvicorn.Server.run(sockets=[sock])` on `127.0.0.1`, `proxy_headers=False`.
4. The shell polls `GET /api/health` with `X-FinControl-Nonce` (32 hex); `DesktopGuard` answers `{"ok": true, "prova": HMAC-SHA256(token, "{porta}:{nonce}")}` (`prova_de` in `backend/app/desktop_guard.py`). Only a matching proof makes the state `pronto` (limit 20 s), after which `backend_info` exposes `{base, token}` to the webview.
5. The webview sends `X-FinControl-Token` on every call; the guard returns 400 `host_invalido` (Host ≠ `127.0.0.1:<port>`), 403 `origem_invalida`, 401 `token_local`. Death of the child = new port and token, up to 3 restarts, then `falhou` (UI `frontend/src/components/TelaBackend.tsx`).
6. Release smoke (`.github/workflows/release.yml`, on tags) re-checks proof, exclusive bind, 401/200 token behavior and EOF shutdown against the frozen binary.

### Android local flow (Chaquopy)

1. `FinControlApp.kt` calls `RuntimeBackend` once per process off the main thread: draws a 64-hex token, reads the keys from `CofreBackend.kt` (AndroidKeyStore), starts Python and calls `app.android.iniciar(dados, segredos)`.
2. `android.iniciar`: validate secrets with `desktop.validar_segredos` → single call per process (`_iniciado`) → bind `127.0.0.1:0` → env (`FINCONTROL_MODO=android`, …) → `_preparar_banco` (`PRAGMA quick_check` → `BancoCorrompido`; pending migrations → copy → `CopiaAntesDeMigrarFalhou`) → `inicializar()` → `desktop.remover_segredos_do_ambiente()` in `finally` → uvicorn (`asyncio` + `h11`, `ws="none"`) in a daemon thread → waits up to `PRAZO_PRONTO=20` s for `servidor.started`, returns the port.
3. `RuntimeBackend` only marks `pronto` after the raw-socket `/api/health` returns the same HMAC proof (`{porta}:{nonce}`). Failure reason shown is the exception type name, never the message. Restart = new process (the app is imported once per process).
4. Guard: same `DesktopGuard` with extra allowed Origin `https://localhost` (the Capacitor WebView; not isolating, the token is). The flavor `nuvem` ships no Python and talks to the remote API.
5. Frontend side: `frontend/src/nativo/cascaAndroid.ts` adapts the Capacitor plugin `BackendLocal` (`BackendLocalPlugin.kt`) to the same `Casca` interface as Tauri.

### Offline Write Path

1. A mutation throws a network error (`ehFalhaDeRede`) and the path prefix is in `ENFILEIRAVEIS` (`/variaveis`, `/entradas`, `/metas`, `/categorias`, `/orcamentos`, `/compromissos`, `/contas-fixas`, `/contas-bancarias`) in `frontend/src/api.ts`.
2. `enfileirar` (`frontend/src/offline/fila.ts`) stores `{method, path, body, ifMatch, criadoEm, status}` in the IndexedDB `fila` store. The id is generated by the store itself (`keyPath: "id"`, `autoIncrement`, schema v3 in `frontend/src/offline/banco.ts`) inside the write transaction, so two tabs never share an id. `aplicarOtimista` (`frontend/src/offline/otimista.ts`) patches cached lists; POST returns the synthetic `{id: -item.id}` and PATCH/PUT/DELETE on a negative id throw until synced (`ID_OTIMISTA`).
3. `sincronizar()` (`frontend/src/api.ts`) runs on `online`, visibility → visible, boot, local `pronto`, and the single 429 retry timer. Layers: per-tab single-flight (`sincronizacaoEmVoo`) → per-origin Web Locks (`drenarEntreAbas` in `frontend/src/offline/travaEntreAbas.ts`, lock `fincontrol-drenar-fila-offline`, `ifAvailable: true`) → `drenarFila`.
4. A tab that does not get the lock returns the frozen sentinel `RESULTADO_OUTRA_ABA` (checked by identity; it does not touch the `Retry-After` state). Without `navigator.locks` (jsdom, old WebView) there is no lock. The lock is released when `drenar` resolves or rejects; the queue is read only AFTER the lock is granted.
5. `drenarFila` (`frontend/src/offline/sincronizador.ts`) replays in id order: 2xx drops; 401/403 renews once then stops with `precisaLogin`; 409 → `conflito` (does not block others); 404 on DELETE drops; 5xx → `erro` (retried next drain); 429 → `erro`, stops the drain and arms a timer from `Retry-After` (clamped 1 s–5 min, default 60 s); other 4xx → `permanente`; network failure stops the drain and sets offline. After any applied item it clears the GET cache and dispatches `fincontrol:atualizar`.
6. Known residual race: `atualizarItem` in `fila.ts` is read-then-write for status changes (see `.planning/codebase/CONCERNS.md`).

### Fixed-expense generation (on access, no cron)

1. `GET /dashboard/{competencia}`, `/contas-fixas`, `/ia/*` call `gerar_lancamentos_fixos(db, competencia)` (`backend/app/util.py`).
2. It inserts missing `lancamentos_fixos` rows for active `contas_fixas` in that month; idempotent.

### Reminder job

1. `agendador()` (`backend/app/lembretes.py`) runs at start (catch-up) and daily at `HORA_PADRAO` in `America/Sao_Paulo`; work runs in a thread via `asyncio.to_thread(_rodar_isolado)` with its own connection.
2. `enviar_lembretes` collects due bills, budgets, commitments and the monthly summary; sends Web Push; dedupes via `lembretes_enviados`. Not started in embedded modes (`FINCONTROL_AGENDADOR=0`).

**State Management:**
- Server: SQLite only; `config` table holds key/value state (password hash, encrypted TOTP slots, `refresh_version`, encrypted AI key, calendar token, `totp_usados`).
- Client: access token in memory + `localStorage` (web) or native vault (`frontend/src/nativo/cofre.ts`); refresh token httpOnly cookie (web) or vault (native, sent as `X-Refresh-Token`); IndexedDB `fincontrol-offline` for cache and queue.

## Key Abstractions

**`get_db` per-request connection:**
- Purpose: transaction-per-request; commit on success before the response, rollback via close when the handler raises.
- Examples: `backend/app/db.py`, every file in `backend/app/routers/`.
- Pattern: `Depends(get_db, scope="function")`. Handlers that must persist before raising call `db.commit()` explicitly (refresh-token revocation in `backend/app/auth.py`).

**Row versioning (`versao` + `If-Match`):**
- Purpose: optimistic concurrency across devices and the offline queue.
- Examples: `conferir_versao` / `ConflitoDeVersao` in `backend/app/util.py`, 409 handler in `backend/app/main.py`, `ifMatch` in `frontend/src/offline/fila.ts`.
- Pattern: client sends `If-Match: <versao>`; missing header = last-write-wins; mismatch → 409 `{detail, atualizado_em}`. Columns from migrations `013_versao_de_linha.sql` and `018_versao_resto.sql`.

**`montar_set` + `COLUNAS_EDITAVEIS`:**
- Purpose: safe dynamic `UPDATE ... SET`.
- Examples: `backend/app/routers/categorias.py`, `contas_fixas.py`, `contas_bancarias.py`, `compromissos.py`, `metas.py`, `regras.py`, `lote.py` (per-table dict).
- Pattern: each PATCH module declares a `frozenset` of editable columns; the 400 "Nada para atualizar" check runs BEFORE `montar_set` (empty dict would yield `SET , versao = ...`).

**Secrets snapshot (`segredos.atual()`):**
- Purpose: read secrets from process memory after `os.environ` is scrubbed. `secret_key()` refuses the public default key and keys <32 chars in strict mode (production, embedded, or `FINCONTROL_ENV` unset); only explicit `FINCONTROL_ENV=dev` lazily loads for scripts/REPL.

**Competência (`YYYY-MM`):**
- Purpose: monthly accounting period; monthly queries filter by `data LIKE 'YYYY-MM-%'` or `competencia = ?`. Helpers `validar_competencia`, `somar_meses`, `vencimento` in `backend/app/util.py`.

**Validated date types `DataISO` / `DataFiltro`:**
- Purpose: reject malformed dates at the schema level (`backend/app/util.py`). Use in every Pydantic model that stores or filters a date.

**Runtime mode switch (`FINCONTROL_MODO`):**
- Purpose: same code, three hosts. `MODO_DESKTOP` disables OpenAPI/docs, passkey router, `calendario`/`push` routers and the public feed, swaps `CorsPorOrigem` for a strict `CORSMiddleware` (`HEADERS_DESKTOP`, no credentials), skips SPA static serving (the Tauri shell serves the UI), and enables `GuardaDesktopTardia`. `webauthn_routes` is imported only outside embedded modes (the Android build does not install `webauthn`).

**Platform predicates (frontend):**
- Purpose: one place to decide behaviour per shell — `isTauri`, `isAndroidLocal`, `isBackendLocal`, `isNativo`, `isCapacitorNativo` in `frontend/src/plataforma.ts`. `prepararServiceWorker` registers `/sw.js` only for web, iOS and Android `nuvem`; local modes never register one (a stale bundle would break front×backend pairing).

**Automation rules (`regras`):**
- `backend/app/regras.py`, `backend/app/routers/regras.py`, migration `019_regras.sql`: user condition → action rules applied on create/import.

## Entry Points

**Backend (server):**
- Location: `backend/app/main.py` (`app`)
- Triggers: `uvicorn app.main:app` (systemd `deploy/fincontrol.service`, `--proxy-headers --forwarded-allow-ips 127.0.0.1`).
- Responsibilities: assemble the app; `lifespan` runs `inicializar()` and the reminder scheduler; serves `frontend/dist` when `dist/assets` exists and not in embedded mode.

**Backend (desktop sidecar):**
- Location: `backend/app/desktop.py` (frozen via `backend/desktop.spec` / `backend/fincontrol_desktop.py`; source run `python -m app.desktop`).
- Triggers: `frontend/src-tauri/src/sidecar.rs`.

**Backend (Android):**
- Location: `backend/app/android.py` (`iniciar(dados, segredos)`), via Chaquopy from `RuntimeBackend.kt`.

**CLIs:**
- `backend/app/setup_user.py` (`python -m app.setup_user`: password + 2FA), `backend/app/gerar_vapid.py` (VAPID keys).

**Frontend:**
- Location: `frontend/src/main.tsx` — `iniciar()`: sets `data-plataforma`; `isBackendLocal()` → `iniciarLocal()` (waits for backend `pronto` before any API call, then `carregarSessao` → biometric gate → fila → app; a backend restart while open becomes the offline bar, only `falhou` returns to full-screen `TelaBackend`); otherwise `carregarServidor` → `carregarSessao` → `vigiarConexao` → biometric gate → `sincronizar()` → render `Raiz` → `App`. `TelaServidor` is shown when native and no API base is configured.

**Service worker:**
- `frontend/src/sw.ts` (Workbox precache; navigation fallback to `/index.html`, denylist `/api/` and `/calendar/`).

**Tauri:**
- `frontend/src-tauri/src/main.rs` → `lib.rs`: plugins (single-instance first, opener, biometry, updater, process), commands `cofre_ler|gravar|apagar` (restricted key allow-list; backend secrets refused), `backend_estado`, `backend_info`, `backend_reiniciar`.

## Architectural Constraints

- **Threading:** Handlers are sync `def` (FastAPI thread pool), one SQLite connection per request (`check_same_thread=False`). The only asyncio task is the reminder scheduler. Android runs uvicorn in a daemon thread; desktop runs uvicorn in the main thread plus the stdin-EOF daemon thread. Frontend is single-threaded; replay is single-flight per tab and serialized across tabs by Web Locks.
- **Global state:** `backend/app/auth.py` (`limiter`, `ENV`, `IS_PROD`, `MODO_DESKTOP`, `COOKIE_SECURE`) read at import; `backend/app/db.py` (`DATA_DIR`, `DB_PATH`) read at import from `FINCONTROL_DATA`, so embedded entries set env BEFORE importing `app.db`; `segredos._cache` and `inicializacao._feito` are module singletons. Frontend singletons: `sincronizacaoEmVoo`, `naoAntesDe`, `cancelarRetry` in `frontend/src/api.ts`; listeners in `frontend/src/offline/estadoOffline.ts`; tokens in `frontend/src/sessao.ts`; `salva` in `frontend/src/servidor.ts`.
- **Circular imports:** none known. `segredos.py` is a leaf; `plataforma.ts` does not import `api.ts`; `android.py` imports `desktop.py`.
- **Secrets by mode:** server reads env from `backend/.env`; desktop gets stdin JSON from the keychain vault; Android gets them from `CofreBackend.kt`. Both embedded entries scrub `os.environ` right after `inicializar()` (also on failure in Android).
- **Server-only routes:** `calendario`, `push`, `webauthn_routes`, the public `.ics` feed (`ROTAS_SO_SERVIDOR` in `backend/app/main.py`).
- **Body size:** 25 MB ASGI cap mirrors Caddy `request_body max_size 25MB` (`deploy/Caddyfile`); single attachment limit in `backend/app/routers/anexos.py`.
- **Rate limits (slowapi, per client IP):** `/auth` cadastro/login/MFA 5/min, refresh 30/min, logout 10/min, passkey 10/min, AI/anexos/calendar feed 10/min. In embedded modes uvicorn runs with `proxy_headers=False` so a local client cannot spoof `X-Forwarded-For`. Tests disable the limiter in the autouse fixture and enable it per file (table in `backend/tests/conftest.py`).
- **Timezone:** business time is `America/Sao_Paulo` (`TZ` in `backend/app/util.py`); use `agora_iso()`/`hoje()`, not SQLite `CURRENT_TIMESTAMP`, for user-visible stamps.
- **Single version source:** `VERSION` at repo root; mirrors in `frontend/package.json`, `frontend/src-tauri/Cargo.toml`/`Cargo.lock`, Xcode `MARKETING_VERSION`, Android `versionName`; synced by `scripts/versao.sh`, enforced by `backend/tests/test_versao.py` and `backend/tests/test_release_versao.py`, tag check in `.github/workflows/release.yml`.

## Anti-Patterns

### Opening a second DB connection inside a request

**What happens:** `connect()` is called directly in handler code.
**Why it's wrong:** bypasses the commit-before-response contract and the per-request transaction; SQLite write locks then conflict with the request's own connection.
**Do this instead:** take `db: sqlite3.Connection = Depends(get_db, scope="function")` as in `backend/app/routers/contas_fixas.py`. `connect()` is for boot/job code only (`backend/app/db.py:migrate`, `backend/app/inicializacao.py`, `backend/app/lembretes.py`).

### Reading a secret from `os.environ` after boot

**What happens:** new code calls `os.environ["FINCONTROL_SECRET_KEY"]` (or the token/port/Fernet key) at request time.
**Why it's wrong:** embedded entries scrub those variables after `inicializar()`; the read returns nothing, or falls back to the public default key.
**Do this instead:** `segredos.secret_key()` / `segredos.atual()` (`backend/app/segredos.py`). Never read secrets at import time either: `app.main` import must stay side-effect free (`backend/tests/test_boot_sem_efeitos.py`).

### Interpolating a column name into SQL without `montar_set`

**What happens:** a PATCH handler builds `SET {col} = ?` from request keys.
**Why it's wrong:** a client-chosen key becomes SQL.
**Do this instead:** declare `COLUNAS_EDITAVEIS = frozenset({...})` and call `montar_set(campos, COLUNAS_EDITAVEIS)` (`backend/app/routers/categorias.py`); add `versao = versao + 1` yourself.

### Writing a date or competência without schema validation

**What happens:** a `str` field stores a non-ISO date.
**Why it's wrong:** monthly totals filter by string prefix, so a malformed date vanishes from dashboard/budgets while still counting in unfiltered sums.
**Do this instead:** `DataISO` for stored dates, `DataFiltro` for query filters, `validar_competencia` for `YYYY-MM` path params.

### Mutating a versioned row without bumping `versao`

**What happens:** an UPDATE (including AI-driven writes in `backend/app/routers/ia.py`) leaves `versao` unchanged.
**Why it's wrong:** the offline queue replays with a stale `If-Match`, producing false conflicts or silent overwrites.
**Do this instead:** `versao = versao + 1` in every UPDATE of a versioned table, `conferir_versao` when `If-Match` is supplied.

### Enqueuing server-dependent calls offline

**What happens:** adding AI, push, auth, import or attachment paths to `ENFILEIRAVEIS`.
**Why it's wrong:** they need the server at call time or are multipart; the queue cannot replay them.
**Do this instead:** keep `ENFILEIRAVEIS` in `frontend/src/api.ts` limited to plain JSON CRUD resources, and add a case in `frontend/src/offline/otimista.ts` for each.

### Computing a queue id from the existing queue

**What happens:** `max(id) + 1` read from `listarFila()` before writing.
**Why it's wrong:** two tabs get the same id and the second write replaces the first (BUG-01).
**Do this instead:** `armazem().adicionar(LOJA_FILA, itemSemId)` — the store's `autoIncrement` assigns the id in the write transaction (`frontend/src/offline/fila.ts`).

### Draining the queue without the cross-tab lock

**What happens:** calling `drenarFila` directly from a new trigger.
**Why it's wrong:** two tabs on the same IndexedDB read the same items and send each write twice.
**Do this instead:** go through `sincronizar()` in `frontend/src/api.ts` (single-flight + `drenarEntreAbas`).

### Branching on platform inside components

**What happens:** a page checks `navigator.userAgent` or `window.Capacitor` itself.
**Why it's wrong:** duplicates detection and breaks test seams.
**Do this instead:** import predicates from `frontend/src/plataforma.ts`; platform styling via `document.documentElement.dataset.plataforma` (set in `frontend/src/main.tsx`) and `frontend/src/app.css`.

## Error Handling

**Strategy:** HTTP errors carry a Portuguese `detail`; the client turns `detail` (string or FastAPI 422 list) into a readable message.

**Patterns:**
- Backend: `raise HTTPException(status, "mensagem")`; Pydantic 422; `ConflitoDeVersao` → 409; rate limit → 429 with `detail` + `Retry-After`; body cap → 413 JSON from `LimiteCorpo`; guard → 400/401/403 with machine codes (`host_invalido`, `token_local`, `origem_invalida`, `nonce_invalido`).
- Boot fails closed: missing `FINCONTROL_ENV`, default/short secrets in production, invalid desktop config (`_validar_desktop`), unloaded snapshot in strict mode (`segredos.atual()`), corrupt DB or failed pre-migration copy in embedded modes. Desktop exit codes: 2 invalid input, 3 backup failed, 4 port busy (`backend/app/desktop.py`).
- Migrations: one transaction per file with its `schema_migrations` row; scripts starting a line with `PRAGMA foreign_keys=OFF` get an orphan check before COMMIT and roll back on failure (`backend/app/db.py:migrate`).
- Frontend: `mensagemDeErro` in `frontend/src/api.ts`; `LimiteErro` boundary in `frontend/src/App.tsx`; global `telaDeErro` in `frontend/src/main.tsx`; only network errors (not HTTP errors) trigger offline paths (`ehFalhaDeRede`).

## Cross-Cutting Concerns

**Logging:** Python `logging` via the `uvicorn.error` logger; Android prints one value-free line per boot step to stderr (logcat `python.stderr`); desktop logs only to stderr and the Rust shell keeps a size-capped log (`LOG_LIMITE`). Never log secrets, tokens, nonces or proofs.
**Validation:** Pydantic models inline in routers; shared types in `backend/app/util.py`; DB `CHECK` constraints in migrations; row-version precondition via `If-Match`.
**Authentication:** `require_auth` applied at router-registration time in `backend/app/main.py` (not per route). Public: `/api/auth/*` (status, cadastro, login, refresh, logout), WebAuthn login, `/api/health`, `/calendar/{token}.ics`. Sessions: access JWT 30 min, refresh JWT 30 days rotated with a 30 s grace window, max 10 sessions (`MAX_SESSOES`), TOTP anti-replay over a 95 s window with the seed Fernet-encrypted at rest, MFA changes require re-proving a current factor, passkeys optional (server only). `/api/versao` is behind login; `/api/health` returns only `ok` (plus the HMAC proof in local modes).
**CI/CD:** `.github/workflows/testes.yml` (ruff, pytest random + fixed order + `-k desktop`, eslint, tsc, vitest, vite build, `cargo test`, lockfile freshness check), `security.yml` (audit, SAST, gitleaks, cargo-audit), `release.yml` (tag == `VERSION`, PyInstaller sidecar, health/proof smoke, Tauri build macOS/Windows, `latest.json`), `wheels-android.yml` (pydantic-core wheels for Chaquopy); `.github/dependabot.yml` covers actions, cargo, npm, pip.
**Deploy topology:** Caddy terminates TLS, proxies `/api/*` and `/calendar/*` to uvicorn on `127.0.0.1:8000`, serves `frontend/dist` otherwise (`deploy/Caddyfile`, `deploy/fincontrol.service`, `deploy/deploy.sh`, `deploy/preflight.sh`, `deploy/backup.sh` + timer).

---

*Architecture analysis: 2026-12-22*
