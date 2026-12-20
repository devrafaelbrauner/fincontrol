---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# Coding Conventions

**Analysis Date:** 2026-12-19

Monorepo with four code surfaces: Python/FastAPI backend (`backend/app/`), React/TypeScript frontend (`frontend/src/`), Rust Tauri shell (`frontend/src-tauri/src/`) and Kotlin/Java/Swift native shells (`frontend/android/`, `frontend/ios/`, `macos/`). No formatter or linter config exists in the repo (no `.eslintrc*`, `.prettierrc*`, `biome.json`, `ruff.toml`, `pyproject.toml`, `.flake8`, `.editorconfig`). Consistency is enforced by `tsc --noEmit` (strict), by review, and by the shape of existing code. Match the surrounding file.

## Language of the Codebase

**Identifiers, comments, docstrings, commit messages, user-facing strings and test names are in Brazilian Portuguese (pt-BR), without exception.** Only language/framework keywords, library APIs and HTTP/JSON protocol names stay in English.

- Domain vocabulary: `lancamento`, `entrada`, `compromisso`, `competencia` (`YYYY-MM`), `valor_cents`, `conta_bancaria`, `orcamento`, `meta`, `regra`, `versao`.
- Error messages returned by the API are pt-BR with accents: `raise HTTPException(404, "Entrada não encontrada")` (`backend/app/routers/entradas.py`).
- Write accents in identifiers' prose (comments, strings) but NOT in identifiers: `competencia`, `descricao`, `versao`, `atualizacao`.

## Naming Patterns

**Backend files (`backend/app/`):**
- `snake_case.py`, Portuguese nouns: `lembretes.py`, `regras.py`, `desktop_guard.py`, `webauthn_routes.py`.
- One router per resource in `backend/app/routers/<recurso>.py` (plural, kebab-case in URL, snake_case in filename): `contas_fixas.py` → `/contas-fixas`.
- Migrations: `backend/app/migrations/NNN_descricao_em_snake_case.sql` (3-digit zero-padded, monotonically increasing; last is `023_importacoes.sql`).

**Backend symbols:**
- Functions/variables: `snake_case`, Portuguese verbs/nouns: `criar`, `listar`, `editar`, `excluir`, `conferir_versao`, `aplicar_regras`, `somar_meses`.
- Router handlers use bare verbs for CRUD (`listar`, `criar`, `editar`, `excluir`), not `get_x`/`post_x`.
- Private helpers: leading underscore (`_validar_senha`, `_config_set`, `_e_data_real`).
- Constants: `UPPER_SNAKE` (`SENHA_MINIMA`, `JANELA_GRACA_SEGUNDOS`, `MAX_SESSOES`, `DIAS_ATRASO_MAX`).
- Pydantic models: `PascalCase` with `In`/`Patch`/`Body` suffix: `EntradaIn`, `EntradaPatch`, `LoginBody`, `CadastroBody`.
- Reusable validated field types via `Annotated`: `DataISO`, `DataFiltro` (`backend/app/util.py`), `Cor` (`backend/app/routers/categorias.py`).
- Logger: `_log = logging.getLogger("uvicorn.error")` at module top (`backend/app/main.py`, `backend/app/lembretes.py`).

**Frontend files (`frontend/src/`):**
- Components and pages: `PascalCase.tsx` (`Modal.tsx`, `AddTransacaoModal.tsx`, `pages/Dashboard.tsx`).
- Non-component modules: `camelCase.ts` (`api.ts`, `backendLocal.ts`, `sessaoOffline.test.ts`, `estadoOffline.ts`).
- Tests co-located: `<modulo>.test.ts` / `<Componente>.test.tsx` next to the source.
- Subfolders by concern: `components/`, `pages/`, `offline/`, `nativo/`.

**Frontend symbols:**
- Functions/variables: `camelCase`, Portuguese: `guardarSessao`, `drenarFila`, `competenciaAtual`, `paraCents`, `mensagemDeErro`.
- React components: `PascalCase` default export per file (`export default function Entradas()`).
- Types/interfaces: `PascalCase` (`ItemFila`, `StatusItem`, `Cofre`, `EstadoBackend`); local object types use `type X = {...}`, contracts with docs use `interface`.
- Constants: `UPPER_SNAKE` (`INTERVALO_REVALIDACAO_MS`, `LIMITE_RESUME_MS`, `ENFILEIRAVEIS`).
- Hooks: `useX` (`useToast`, `useCompetencia`, `useAtualizacao`, `useContasAtivas`).
- Predicates: `isX` / `ehX` (`isNativo`, `isTauri`, `ehConflito`, `ehFalhaDeRede`).
- Test seams: `_definirXParaTeste` (underscore prefix, exported): `_definirArmazemParaTeste`, `_definirCofreParaTeste`, `_definirBackendParaTeste`, `_definirCascaParaTeste`. Add a seam like this instead of mocking module internals when a module holds a lazily-created singleton.

**Rust (`frontend/src-tauri/src/`):** standard `snake_case` fns, `PascalCase` types; Portuguese names (`Sidecar`, `Falha`, `prova_valida`, `falha_de_job`); test module is named `testes`.

**Kotlin (`frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/`):** Portuguese names, `internal object` for singletons (`CofreBackend`), KDoc `/** */` explaining the *why* and security properties.

## Code Style

**Formatting (no tool; follow existing code):**
- Python: 4-space indent, double quotes, trailing commas in multi-line calls, lines up to ~120 chars (long SQL strings and `raise HTTPException(...)` lines run longer). Parenthesised implicit string concatenation for long SQL.
- TypeScript: 2-space indent, double quotes, semicolons, trailing commas in multi-line literals, lines up to ~120–140 chars. Compact one-line handlers are common: `const aoFicarVisivel = () => { if (!document.hidden) revalidar(); };`.
- SQL: UPPERCASE keywords, `?` positional params, snake_case Portuguese columns, money in integer `*_cents` columns.
- Line endings LF. `.gitattributes` forces `frontend/index.html` to `eol=lf` (the CSP script hash depends on it) — never convert it to CRLF.

**Linting/typing:**
- Frontend: `frontend/tsconfig.json` has `"strict": true`, `"noUnusedLocals": true`, `"isolatedModules": true`, target ES2020. `npx tsc --noEmit` is a CI gate (`.github/workflows/testes.yml`) and part of `npm run build`. Remove unused locals or the build fails.
- `eslint-disable-next-line react-hooks/exhaustive-deps` appears in a few places (`frontend/src/components/Bloqueio.tsx`, `BuscaGlobal.tsx`, `pages/Recursos.tsx`) although ESLint is not installed; keep the comment where an effect intentionally omits a dep, with a reason.
- Backend: no linter in CI, but code carries Ruff-style suppressions: `# noqa: E402` (imports after env setup in `backend/tests/conftest.py`), `# noqa: SIM115`, `# noqa: S603`, `# noqa: S606`. Keep `# noqa: <code>` specific; never bare `# noqa`.
- Backend SAST: Semgrep `p/owasp-top-ten` runs in CI (`.github/workflows/security.yml`) with `--error`. When an f-string SQL is genuinely safe (identifiers from an allowlist, `?` for values), annotate the line above with `# nosemgrep: <rule-id> — <reason>` (see `backend/app/routers/entradas.py`, `backend/app/util.py`). The reason is mandatory.
- Secrets: `gitleaks` with `.gitleaks.toml`; never commit keys. `.env*` is gitignored; examples live in `deploy/.env.example` and `frontend/.env.native.example`.

## Import Organization

**Python order** (isort-like, blank line between groups):
1. Standard library (`import os`, `import sqlite3`, `from datetime import date`)
2. Third-party (`from fastapi import ...`, `from pydantic import ...`)
3. Local, **relative** imports inside the package (`from ..db import get_db`, `from .util import ...`)

Rules:
- Inside `backend/app/`, always use relative imports (`from ..util import DataISO`); tests use absolute `from app import ...` and `from .conftest import ...` / `from tests.test_desktop_boot import ...`.
- `from __future__ import annotations` appears only in the embedded-runtime modules (`backend/app/android.py`, `desktop.py`, `desktop_guard.py`).
- Imports that must come after environment setup carry `# noqa: E402` (`backend/tests/conftest.py`).

**TypeScript order:**
1. Third-party (`react`, `@testing-library/*`, `@tauri-apps/*`, `@capacitor/*`, `vitest`)
2. Local, relative (`../api`, `./estado`), roughly alphabetical by path
3. Inline `type` imports use `import { type X, y }` (`import { type ItemFila, enfileirar } from "./offline/fila"`); `import type { ... }` for type-only lines.

**Path aliases:** none. Use relative paths (`../components/Toast`). No barrel `index.ts` files.

## Error Handling

**Backend:**
- Validate at the schema boundary with Pydantic (`Field(ge=0)`, `DataISO`, `Cor`), not inside each handler. Invalid shapes → 422 automatically.
- Business-rule failures → `raise HTTPException(<status>, "mensagem pt-BR")`: 400 for bad reference/semantic input (`"categoria_id inexistente"`), 404 for missing rows, 409 for conflicts, 429 from slowapi.
- Translate DB integrity errors at the call site: `except sqlite3.IntegrityError: raise HTTPException(400, "categoria_id inexistente")`.
- Optimistic concurrency: PATCH/DELETE on versioned tables accept `If-Match` and call `conferir_versao(db, tabela, id, if_match)` (`backend/app/util.py`); it raises `ConflitoDeVersao`, mapped to 409 by the handler in `backend/app/main.py`. `versao` is an integer counter incremented in every UPDATE (`versao = versao + 1`); never use `atualizado_em` as the version.
- Transactions: `get_db` (`backend/app/db.py`) is used with `Depends(get_db, scope="function")` so the commit happens before the response is sent. Do not `commit()` inside handlers; do commit in standalone jobs (`connect()` + explicit `db.commit()`).
- Background jobs (`backend/app/lembretes.py`) catch broad exceptions only at the outermost loop and use `_log.exception(...)`; inner code lets errors propagate.
- Startup misconfiguration fails closed with `RuntimeError("... inválida ...")` (`_validar_ambiente`, `_validar_desktop` in `backend/app/main.py`).

**Frontend:**
- All HTTP goes through `api<T>()` in `frontend/src/api.ts`; never call `fetch` directly from a page/component.
- Errors are `Error` objects whose `message` is already user-readable; `mensagemDeErro(detail, fallback)` flattens FastAPI 422 lists to `"campo: mensagem"`. Auth errors also carry `.status`.
- Distinguish network failure (`TypeError`/`AbortError`, `ehFalhaDeRede`) from HTTP errors. Only network failure triggers the offline cache/queue path; 401/409/500 never do.
- Pages catch at the action site and surface with the toast: `toast((e as Error).message, ehConflito(e) ? undefined : "erro")`; on a 409 re-fetch (`carregar()`).
- `catch {}` with an explanatory comment is accepted only for best-effort work (`try { await relerInfo(); } catch { /* ainda reiniciando */ }`).
- Stale-response guard for async loads: a `useRef` request counter (`const id = ++requisicao.current; ... if (id !== requisicao.current) return;`) — see `frontend/src/pages/Entradas.tsx`.

**Rust:** `Result`/`Falha` enums with fatal vs retryable variants (`frontend/src-tauri/src/sidecar.rs`); error strings shown to users must not leak OS details (asserted in tests).

## Logging

- Backend: standard `logging` with the `"uvicorn.error"` logger (`_log.warning/info/exception`), `%`-style lazy args (`_log.warning("... (%r); usando 8h.", bruto)`). `print` only in CLI scripts (`backend/app/setup_user.py`, `gerar_vapid.py`).
- Frontend: no logging framework; `console.warn` only for non-fatal cleanup failures (`frontend/src/sessao.ts`). Do not add `console.log`.
- Never log secrets, tokens, passwords or Fernet keys. Desktop/Android sidecar secrets travel over stdin only and are asserted absent from output/`os.environ` in `backend/tests/test_desktop_boot.py` and `test_android_boot.py`.

## Comments

**This codebase comments the WHY heavily, and long.** Preserve and extend that:
- Every non-obvious rule gets a comment explaining the incident or invariant behind it ("Existe porque...", "Antes, X acontecia...", "Reproduzido com 6 chamadas: 3 sessões viravam 0"). See `backend/app/auth.py` (`JANELA_GRACA_SEGUNDOS`), `backend/app/util.py` (`validar_data`, `normalizar_busca`), `frontend/src/estado.tsx`.
- Module docstring (Python) / leading block comment states purpose and non-goals (`backend/app/lembretes.py`, `backend/app/versao.py`, test modules).
- Cross-file mirrors are called out with "mexeu aqui, mexa lá": `SENHA_MINIMA` in `backend/app/auth.py` ↔ `REGRAS` in `frontend/src/pages/Login.tsx`; theme color in `frontend/src/tema.ts`, `frontend/index.html`, `frontend/capacitor.config.ts`, `frontend/vite.config.ts`. Keep these in sync when editing either side.
- Known limitations are labelled `LIMITAÇÃO CONHECIDA:` (`frontend/src/estado.tsx`).
- No `TODO/FIXME` convention; pending work is tracked in `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `PLANO.md`.
- SQL migrations open with a long header comment documenting semantics and decisions (`backend/app/migrations/022_transferencias_split.sql`).

**Docstrings/JSDoc:**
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

**Exports:**
- Backend: each router module exposes `router = APIRouter(prefix="/x", tags=["x"])`; `backend/app/main.py` includes them all explicitly. A new router must be imported and included there.
- Frontend: pages/components use `export default`; utility modules use named exports; no re-export barrels except deliberate pass-throughs in `frontend/src/api.ts` (`export { isNativo }`).

**Layering / dependency direction:**
- `frontend/src/plataforma.ts` is a leaf (platform detection) to avoid an import cycle with `api.ts`/`sessao.ts`/`nativo/cofre.ts` — keep it dependency-free.
- Native/plugin modules are imported dynamically (`await import("@aparajita/capacitor-secure-storage")`) so they never evaluate in node tests.

## Versioning & Release Hygiene

- Single source of truth: `VERSION` at the repo root. Mirrors (`frontend/package.json`, Xcode `MARKETING_VERSION`, `frontend/src-tauri/Cargo.toml`, `CHANGELOG.md`) are checked by `backend/tests/test_versao.py`. Bump only with `scripts/versao.sh` (`patch|minor|major|X.Y.Z|sincronizar`).
- `CHANGELOG.md` is updated by hand before tagging; the script does not commit or tag.
- Dependency pins: `backend/requirements.txt` / `requirements-dev.txt` hold minimum ranges; `requirements.lock` / `requirements-dev.lock` are hash-pinned (`uv pip compile --universal --python-version 3.12 --generate-hashes`). CI fails if locks are stale. CI installs with `pip install --require-hashes -r requirements-dev.lock`.
- GitHub Actions are pinned by commit SHA with a version comment (`.github/workflows/*.yml`); keep that pattern.

## Commit Messages

Conventional Commits in pt-BR with scope and PR number: `fix(auth): reemite a sessão do aparelho atual ao trocar/desativar o 2FA (#104)`, `feat(front): ...`, `ci: ...`, `docs: ...`, `fix(seguranca): ...`, `fix(db): ...`, `fix(tauri): ...`, `fix(desktop): ...`.

---

*Convention analysis: 2026-12-19*
