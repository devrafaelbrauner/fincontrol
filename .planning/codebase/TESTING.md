---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# Testing Patterns

**Analysis Date:** 2026-12-19

Three independent suites, all run in CI (`.github/workflows/testes.yml`): backend pytest (~515 tests in 41 files), frontend vitest (~193 tests in 18 files), and Rust `cargo test` for the Tauri shell. Kotlin/Swift native shells have no tests (only the Capacitor template `ExampleInstrumentedTest.java`). There is no E2E framework and no coverage tooling.

## Test Framework

**Backend:**
- pytest `>=8.0` (`backend/requirements-dev.txt`, hash-locked in `backend/requirements-dev.lock`), Python 3.12 in CI.
- FastAPI `TestClient` (starlette, over `httpx`) for HTTP; stdlib `subprocess`/`http.client`/`socket` for process-level boot tests.
- Config: none (no `pytest.ini`/`pyproject.toml`); `backend/tests/conftest.py` does all setup; `backend/tests/__init__.py` makes `tests` a package (so `from .conftest import ...` and `from tests.test_desktop_boot import ...` work).

**Frontend:**
- vitest `^4.1.10` + jsdom `^30` + `@testing-library/react` `^16`, `@testing-library/user-event` `^14`, `fake-indexeddb` `^6` (`frontend/package.json`).
- No `test:` block in `frontend/vite.config.ts`, no setup file, no `globals`. Default environment is **node**; DOM tests opt in per file.
- `@testing-library/jest-dom` is installed but not imported anywhere; assert with plain `expect(...)` on DOM properties (`document.activeElement`, `queryByRole(...)` → `toBeNull()`).

**Rust:** built-in `#[test]` inside `#[cfg(test)] mod testes` at the bottom of `frontend/src-tauri/src/sidecar.rs` and `frontend/src-tauri/src/lib.rs`; Windows-only tests behind `#[cfg(windows)]` (CI runs on `windows-latest`).

**Run Commands:**
```bash
# Backend (from backend/, venv with requirements-dev installed)
.venv/bin/python -m pytest tests/ -q                 # all
.venv/bin/python -m pytest tests/test_orcamentos.py -q   # one file
.venv/bin/python -m pytest tests/test_versao.py -q   # version-mirror guard

# Frontend (from frontend/)
npm test                       # vitest run (alias in package.json)
npx vitest run src/api.test.ts # one file
npx tsc --noEmit               # typecheck gate (also part of `npm run build`)

# Tauri shell (from frontend/src-tauri/)
cargo test --locked
```
CI order — backend: lock freshness check → `pip install --require-hashes -r requirements-dev.lock` → `python -m pytest tests -q`. Frontend: `npm ci --ignore-scripts` → `npx tsc --noEmit` → `npx vitest run` → `npx vite build`. Security gates (`pip-audit`, `semgrep`, `npm audit`, `gitleaks`, `cargo-audit`) live in `.github/workflows/security.yml`.

No watch-mode or coverage commands are configured.

## Test File Organization

**Backend:**
- All tests in `backend/tests/test_<assunto>.py`, flat, one file per feature/risk (not per source module): `test_orcamentos.py`, `test_concorrencia.py` (If-Match/409), `test_migracoes.py`, `test_webauthn.py`, `test_limite_429.py`, `test_desktop_boot.py`, `test_android_boot.py`.
- Test functions: `def test_<comportamento_em_portugues>():`, long descriptive snake_case names that state the behaviour: `test_patch_com_versao_velha_e_409`, `test_decima_primeira_chamada_de_ia_no_minuto_e_429`, `test_gasto_exatamente_no_limite_nao_diz_estourado`.
- Section dividers inside a file: `# ---------- /abrir: a mesma conferência nos dois modos ----------`.

**Frontend:**
- Co-located with the source: `frontend/src/api.ts` ↔ `frontend/src/api.test.ts`; `frontend/src/components/Modal.tsx` ↔ `Modal.test.tsx`; `frontend/src/offline/offline.test.ts` covers `fila.ts`/`cache.ts`/`sincronizador.ts`/`otimista.ts` together.
- `.test.ts` for logic, `.test.tsx` when rendering JSX. Files that need a DOM start with `// @vitest-environment jsdom` on line 1.
- Pages/components without tests today: most of `frontend/src/pages/*` (only `Login.test.tsx`, which actually boots `main.tsx`) and most of `frontend/src/components/*`.

**Structure:**
```
backend/tests/
├── __init__.py
├── conftest.py            # env bootstrap, banco_limpo (autouse), cliente, autenticado, limpar_movimento
└── test_*.py              # 41 flat files
frontend/src/
├── *.test.ts(x)           # next to the module under test
├── components/*.test.tsx
├── offline/*.test.ts
└── pages/Login.test.tsx
frontend/src-tauri/src/    # #[cfg(test)] mod testes inside sidecar.rs / lib.rs
```

## Test Structure

**Backend suite organization** — module docstring first (states the invariant and *why* the test exists), then fixtures, helpers, plain functions (no classes):
```python
"""Orçamentos por categoria: CRUD, gasto do mês e os dois níveis de push
(chegando no limite aos 80%, estouro aos 100%)."""

@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('x', 'y', 'z')")
    conn.commit()
    yield conn
    conn.close()

def test_estouro_gera_push_uma_unica_vez(db, enviados):
    mercado = cat(db, "Mercado push")
    ...
    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1
```
(`backend/tests/test_orcamentos.py`)

**Backend patterns:**
- Setup: per-file `db` fixture opens `connect()`, calls `limpar_movimento(conn)`, yields, closes. API tests take `autenticado` (already-logged-in `TestClient`).
- Arrange via direct SQL helpers (`cat(db, nome)`, `gasto(db, categoria_id, cents)`) when the setup is not the subject; arrange via the API when the endpoint is.
- Act: `autenticado.post("/api/orcamentos/...", json={...})`. All routes are under `/api`.
- Assert status first with `.text` for diagnostics: `assert r.status_code == 200, r.text`; then body fields.
- Assertions on money use integer cents with underscores for readability (`80_000`).
- Fixed "today": pass a `date` into the function under test (`lembretes.enviar_lembretes(db, HOJE)` with `HOJE = date(2026, 8, 15)`), do not patch the clock.
- Comments inside tests explain *why a case exists* (`# Rodar de novo (restart, segundo gasto no mesmo mês): nada repete.`). Regression tests state the original bug in the docstring.
- `@pytest.mark.parametrize` for endpoint/mode matrices (`test_ia_limite.py`, `test_anexos.py`, `test_android_boot.py`).

**Frontend suite organization** — `describe` per unit/behaviour, `it` titles in pt-BR describing behaviour; leading JSDoc comment on *why* the suite exists:
```ts
describe("fila de escritas", () => {
  it("numera em ordem de criação e separa pendentes de conflitos", async () => {
    const a = await enfileirar({ method: "PATCH", path: "/variaveis/1", body: "{}", ifMatch: "1" });
    ...
    expect((await conflitos())[0]).toMatchObject({ id: 1, status: "conflito", erro: "..." });
  });
});
```
(`frontend/src/offline/offline.test.ts`)

**Frontend patterns:**
- Explicit imports from `vitest` (`import { afterEach, describe, expect, it, vi } from "vitest"`) — never rely on globals.
- Cleanup: `afterEach(cleanup)` for RTL; `afterEach(() => vi.unstubAllGlobals())`; `vi.useRealTimers()` after fake timers; reset seams (`_definirBackendParaTeste(null)`).
- Fresh state per test via `beforeEach(() => _definirArmazemParaTeste(armazemMemoria()))`.
- Use `userEvent.type/keyboard` for interactions, `fireEvent` for low-level events, `waitFor`/`act` for async React.
- Regression tests say so in the title: `"mantém o foco no campo enquanto o usuário digita (regressão: foco roubado a cada tecla)"`.
- `it.each` / `describe.each` for parametrised store tests (`frontend/src/offline/banco.idb.test.ts`).

## Mocking

**Backend framework:** pytest `monkeypatch` only; no `unittest.mock`, no `responses`/`respx`. Hand-written fakes instead.

**Patterns:**
```python
@pytest.fixture
def enviados(monkeypatch):
    capturados = []
    def falso_enviar(_db, titulo, corpo, url="/"):
        capturados.append({"titulo": titulo, "corpo": corpo, "url": url})
        return 1
    monkeypatch.setattr(push, "enviar", falso_enviar)
    return capturados
```
- External AI: `monkeypatch.setattr(openrouter, "chamar", sem_rede)` raising `openrouter.OpenRouterError`, or `openrouter.api_key` → `lambda _db: "sk-or-falsa"`. Tests never hit the network.
- Failing infrastructure: wrap a real connection in a class that fails only the call under test (`_ConexaoCommitFalha` in `backend/tests/test_commit_antes_resposta.py`).
- OS side effects: swap the opener (`monkeypatch.setattr(anexos, "_abrir_no_sistema", chamadas.append)`).
- Migrations: patch `db.DATA_DIR`, `db.DB_PATH`, `db.MIGRATIONS_DIR` to a `tmp_path` so synthetic `.sql` files run against an isolated DB (`backend/tests/test_migracoes.py`).
- Rate limiter: disabled globally in `banco_limpo`; tests that assert 429 re-enable it and `auth.limiter.reset()`, restoring in teardown (`test_ia_limite.py`, `test_limite_429.py`).
- Import-time mode (`FINCONTROL_MODO` desktop/android is read at import): test in a **child process** (`subprocess.run([sys.executable, "-c", FILHO], cwd=BACKEND, env=...)`), with the script embedded as a module-level string constant (`FILHO`, `FILHO_FALHA` in `backend/tests/test_android_boot.py`).
- Real crypto where cheap: WebAuthn tests build real EC P-256 keys and sign what a browser would (`backend/tests/test_webauthn.py`) rather than mocking verification.

**Frontend framework:** `vi` (vitest).
```ts
vi.mock("@tauri-apps/api/core", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  invoke: vi.fn(),
}));
vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok, status, json: async () => corpo, statusText: "" }));
vi.stubGlobal("isTauri", true);                       // simulate the Tauri shell
vi.spyOn(Capacitor, "getPlatform").mockReturnValue("android");
const m = vi.hoisted(() => ({ temSessao: vi.fn(() => false) }));  // hoisted mock state
vi.mock("../sessao", () => ({ temSessao: m.temSessao, ... }));
```
- Partial module mocks spread `original` and override only what is needed (`api.test.ts`, `backendLocal.test.ts`, `Login.test.tsx`).
- Prefer the module's own seam over `vi.mock` for storage/secure vault: `_definirArmazemParaTeste(armazemMemoria())`, `_definirCofreParaTeste(cofreFalso)`, `_definirBackendParaTeste(...)`.
- Build small simulators for native bridges (`simularRust(estado, ...infos)` in `frontend/src/backendLocal.test.ts`, `simularAndroid(comPlugin)` in `plataforma.test.ts`, `capturarNavegacao()` in `Login.test.tsx`).
- Time: `vi.useFakeTimers()` + `vi.advanceTimersByTime(...)`; restore in `afterEach`.
- Browser APIs jsdom lacks: redefine with `Object.defineProperty(document, "hidden", { configurable: true, get: () => oculto })` and dispatch real events.
- Boot-style tests import the entry dynamically after `vi.resetModules()` because `main.tsx` runs on import (`bootar()` in `Login.test.tsx`).
- Await microtasks deterministically with a helper: `async function assentar() { for (let i = 0; i < 10; i++) await Promise.resolve(); }`.

**What to Mock:**
- Network (`fetch`, OpenRouter), Web Push sender, OS openers, native plugins (Tauri `invoke`/`listen`, Capacitor plugins, biometrics, secure storage), clocks, QR rendering (`qrcode`).

**What NOT to Mock:**
- SQLite — backend tests use the real migrated database (a temp dir created in `conftest.py`) and the real FastAPI app.
- IndexedDB schema — `frontend/src/offline/banco.idb.test.ts` uses `fake-indexeddb` because the in-memory armazém cannot catch schema errors (it documents this).
- Pydantic validation, auth/JWT, argon2 hashing — exercised for real.

## Fixtures and Factories

**Backend shared fixtures** (`backend/tests/conftest.py`):
- Module-level bootstrap **before** importing `app.main`: sets `FINCONTROL_DATA` to a `tempfile.mkdtemp` dir, `FINCONTROL_SECRET_KEY`, pops `FINCONTROL_ENV`/`FINCONTROL_MODO` (tests run in dev mode, not desktop). `app.main` validates secrets and runs migrations at import, so this order matters; imports below it carry `# noqa: E402`.
- `banco_limpo` (autouse): deletes `refresh_tokens` and `config`, writes the password hash for `SENHA = "segredo-de-teste-123"`, disables the rate limiter, re-enables it after.
- `cliente`: `with TestClient(app) as c: yield c`.
- `autenticado`: `cliente` logged in; sets `Authorization: Bearer <token>`. Use it for every feature test; use the raw `cliente` only for login/MFA/session flows.
- `limpar_movimento(conn)`: deletes all rows of `TABELAS_MOVIMENTO` (children before parents; FKs are ON). It deliberately **skips** `categorias` (seeded by migration `004`) and `config`. When adding a new movement table, add it to `TABELAS_MOVIMENTO` in FK-safe order — otherwise global assertions ("no push was sent") break silently.
- The database is **shared across the whole session** (one temp dir). Isolate by cleaning in fixtures and by using unique names (`"Mercado orc"`, `"Mercado push"`, `"Régua push"`) so tests do not collide on seeded categories.
- Per-file autouse fixtures for extra tables: `webauthn_limpo` in `test_webauthn.py`, `_motor_zerado` in `test_regras_engine.py` (deletes `regras` afterward so rules never leak across files).
- Tiny local factories rather than a shared factory module: `cat(db, nome, tipo="variavel")`, `gasto(db, categoria_id, cents, data=...)`, `regra(db, quando, acoes, ...)`, `_compromisso(autenticado)`.

**Process-level helpers** (`backend/tests/test_desktop_boot.py`, reused by `test_android_boot.py`): `pedir(porta, metodo, caminho, ...)` (raw HTTP with `Host: 127.0.0.1:<port>`), `_porta_livre()`, `_segredos()` (fresh hex secret/Fernet key/token), `Sidecar` class that spawns `python -m app.desktop`, feeds secrets as one JSON line on stdin and shuts it down via EOF. Timeouts are constants (`PRAZO_PRONTO = 20`, `PRAZO_EOF = 3`).

**Frontend fixtures:** inline per file — small builders like `const ponto = (competencia, e, f, v) => ({...})`, `const fatia = (rotulo, valor, cor) => ({...})`, `const respondeCom = (corpo, ok, status) => vi.stubGlobal("fetch", ...)`; constants such as `TOKEN_A = "a".repeat(64)`. No shared fixtures directory.

**Rust:** shared constants at the top of `mod testes` (`TOKEN`, `NONCE`, `PROVA`), with a comment recording how the golden value was produced (`// hmac.new(TOKEN.encode(), NONCE.encode(), "sha256").hexdigest() no Python.`) — cross-language contract tests against the Python backend.

## Coverage

**Requirements:** None enforced; no coverage config in either suite.

**View Coverage:** not configured (would need `pytest --cov` / `vitest --coverage`, neither dependency is installed).

## Test Types

**Unit tests:**
- Backend: pure helpers (`test_regras_engine.py`, `test_datas_validadas.py`, `test_versao.py`), migration engine in isolation (`test_migracoes.py`).
- Frontend: pure/logic modules in node env (`api.test.ts`, `historico.test.ts`, `bloqueio.test.ts`, `graficos.test.ts`, `servidor.test.ts`, `sessao.test.ts`, `plataforma.test.ts`).

**Integration tests (the bulk of the backend suite):**
- Real FastAPI app + real SQLite + real migrations through `TestClient`; cover CRUD, validation (400/404/409/422/429), optimistic concurrency (`test_concorrencia.py`), cross-feature flows (`test_compromissos_integracao.py`), reminders/push (`test_lembretes.py`, `test_orcamentos.py`).
- Security-oriented regression tests are first-class: path traversal in attachments, CORS for native origins, request body size limits, session rotation and reuse detection, access-token revocation, WebAuthn replay (`test_anexos.py`, `test_cors_nativo.py`, `test_limite_corpo.py`, `test_auth_sessoes.py`, `test_access_revogavel.py`, `test_webauthn.py`).
- Process-level boot tests spawn the real sidecar (`test_desktop_boot.py`, `test_android_boot.py`, `test_desktop_modo.py`, `test_desktop_guard.py`) and verify the contract with the Rust/Kotlin shells (stdin secrets, loopback-only bind, HMAC proof of token, 401 without token, EOF shutdown, secrets absent from output).
- Repo-consistency tests read files outside `backend/`: `test_versao.py` checks `VERSION` against `frontend/package.json`, the Xcode project, `Cargo.toml` and `CHANGELOG.md` via `RAIZ_REPO = Path(__file__).resolve().parents[2]`.
- Frontend component/boot tests with RTL + jsdom: `Modal.test.tsx`, `AvisoSair.test.tsx`, `TelaBackend.test.tsx`, `TelaServidor.test.tsx`, `Bloqueio.test.tsx`, `Login.test.tsx`; offline queue/cache over a real IndexedDB implementation (`frontend/src/offline/banco.idb.test.ts`).

**E2E tests:** Not used. The frozen PyInstaller executable gets a smoke test in `.github/workflows/release.yml`; WebAuthn ceremony is validated manually (stated in `backend/tests/test_webauthn.py`).

**Rust tests:** pure-logic tests in `frontend/src-tauri/src/sidecar.rs` (proof validation, single-process reservation with `thread::scope`, Job Object lifecycle on Windows) and `frontend/src-tauri/src/lib.rs`.

## Common Patterns

**Async testing (frontend):**
```ts
it("...", async () => {
  await act(async () => { await import("../main"); });
  await waitFor(() => expect(screen.getByText("...")).toBeTruthy());
});
```
Backend handlers are sync, so backend tests are plain sync functions (no `pytest-asyncio`).

**Error testing:**
```python
# HTTP errors: assert the status, then the message/payload
r = autenticado.patch(f"/api/compromissos/{cid}", json={...}, headers={"If-Match": str(versao)})
assert r.status_code == 409, r.text
assert "outro aparelho" in r.json()["detail"]

# Exceptions from library code
with pytest.raises(sqlite3.OperationalError):
    db.migrate()
```
```ts
expect(paraCents("abc")).toBeNaN();
expect(await contaConfigurada()).toBeNull();   // network failure ⇒ null, never `true`
```

**Concurrency / optimistic locking:** simulate two devices by reading `versao` once and PATCHing twice with the same `If-Match`; second must be 409, first write must persist (`backend/tests/test_concorrencia.py`).

**Rate-limit tests:** loop N calls asserting `!= 429`, then assert the N+1th is 429 (`test_ia_limite.py`).

## Adding Tests — Rules of Thumb

- New backend endpoint → new or extended `backend/tests/test_<assunto>.py` using `autenticado` and a `db` fixture that calls `limpar_movimento`; assert status codes (success + 400/404/409/422 paths) and persisted state.
- New table with FKs → add it to `TABELAS_MOVIMENTO` in `backend/tests/conftest.py`; new migration → covered automatically because `conftest.py` imports `app.main` (which runs `migrate()`); migration-engine behaviour goes in `test_migracoes.py` with synthetic SQL.
- Anything that reads env at import (`FINCONTROL_MODO`, `FINCONTROL_ENV`) → child-process test, never `importlib.reload`.
- New frontend logic module → co-located `*.test.ts` in node env; needs DOM → first line `// @vitest-environment jsdom` + `afterEach(cleanup)`.
- Anything touching storage/native plugins → use the `_definir…ParaTeste` seam; add one if the module lacks it.
- Fixed dates/clocks: pass dates as arguments (backend) or `vi.useFakeTimers()` (frontend); never depend on the real "today" except where the test explicitly mirrors it (`hojeISO` test).
- Mirrored values (`SENHA_MINIMA` ↔ `REGRAS` in `Login.tsx`, version mirrors) must have a test or comment that points at the counterpart.
- Never write tests that hit the network, a real OpenRouter key, or the developer's real `backend/data/` (the suite always uses its temp `FINCONTROL_DATA`).

---

*Testing analysis: 2026-12-19*
