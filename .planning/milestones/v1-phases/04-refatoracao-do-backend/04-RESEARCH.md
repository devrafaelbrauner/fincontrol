# Phase 4: Refatoração do Backend - Research

**Researched:** 2026-12-20
**Domain:** Python 3.12 / FastAPI 0.165.0 backend boot sequence, raw-SQL PATCH safety, optimistic-concurrency (If-Match) guard tests, pytest ordering
**Confidence:** HIGH (every central claim below was reproduced by running code in this session; the few `[ASSUMED]` items are listed in the Assumptions Log)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Fronteira de inicialização (DEBT-01/02)**
- Importar `app.main` sem efeitos: nada de `migrate()`, `_validar_ambiente()` nem `_avisar_se_sem_conta()` em escopo de módulo (hoje `main.py:75-76,98`), e sem ler segredos no import (`auth.py:21-36`, `cripto.py:20-29`, `db.py:9-11` resolvem configuração/chave ao importar). Uma função explícita de inicialização, chamada pelo `lifespan` no servidor (VPS) e explicitamente por `desktop.py` e `android.py` depois do backup pré-migração; os quatro modos (VPS, sidecar desktop, Android embutido, Capacitor remoto = cliente do servidor) continuam subindo. — **Reversibility:** costly — toca a montagem do app e todos os modos de boot; desfazer exige reabrir `desktop.py`/`android.py`/`main.py`.
- `test_desktop_modo.py` passa a verificar comportamento (sem `inspect.getsource`); `test_desktop_boot.py` passa isolado e fora de ordem (hoje a fixture `no_ar` é de módulo e `test_eof_no_stdin_encerra_em_ate_3s` encerra o processo compartilhado).
- Ordem aleatória: adicionar `pytest-randomly` como dependência de dev pinada com hash (`requirements-dev.txt` + `requirements-dev.lock`); suíte passa com ele, com `-p no:randomly` e com `-k desktop`.

**PATCH seguro (DEBT-03)**
- Um helper único que recebe os campos e um conjunto explícito de colunas permitidas e rejeita/ignora o resto, em vez de confiar na serialização do modelo Pydantic. Sítios (10): categorias, compromissos (já tem `COLUNAS_EDITAVEIS`), contas_bancarias, contas_fixas, metas (e itens), regras, transferencias, variaveis, e `lote`. Teste com chave injetada falha se uma coluna fora da lista for aceita. Local e nome do helper ficam a critério do Claude. — **Reversibility:** reversible (assinatura interna `(campos, colunas_permitidas)`).

**If-Match (DEBT-04/TEST-05)**
- Header continua opcional em runtime (o contrato atual, afirmado por `test_concorrencia.py`, não muda). O teste varre `app.routes` e falha se uma rota mutável (PATCH/PUT/DELETE e as POST de ação de linha existente) de tabela em `TABELAS_VERSIONADAS` não declarar o parâmetro `If-Match` e chamar a checagem de versão. A associação rota→tabela é registrada explicitamente (metadado/registro mantido), não inferida do texto do caminho. — **Reversibility:** moderate (o registro vira contrato mantido).
- Exceções documentadas no próprio teste, com motivo: `POST /api/lote` (versão por item no corpo), rotas de IA que atualizam linha versionada (`ia.py:275-297,307-333,553-569`), criações (sem linha anterior), e `regras` (fora de `TABELAS_VERSIONADAS`, intencional). O endurecimento dessas rotas vai para `TAREFAS_PENDENTES.md`, fora desta fase.

**Decided autonomously**
- [pytest-randomly] dev-dependency pinada com hash, mesmo padrão dos locks de `uv pip compile`; verificar legitimidade do pacote antes de instalar — reversible: só dev
- [escopo] só DEBT-01..04 e TEST-05; achados da fase 2 (analisar sem MAX_LINHAS, DTSTAMP, OFX) seguem no backlog — reversible: backlog

### Claude's Discretion
Nome e local do helper de PATCH, forma do registro rota→tabela, nome da função de inicialização, como isolar os testes de desktop.

### Deferred Ideas (OUT OF SCOPE)
- Endurecer IA/`lote` com checagem de versão; header If-Match obrigatório (428); achados da fase 2.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DEBT-01 | `import app.main` não migra o banco nem lê segredos; `migrate()` e a validação de ambiente rodam em `lifespan` ou `criar_app()`, e `desktop.py`/`android.py` chamam essa função explicitamente | §Import-time side effects (spike table), §Pattern 1 (boot seam `inicializar()`), §Pattern 2 (lazy secrets), §Pattern 3 (lazy `DesktopGuard`), §Runtime State Inventory |
| DEBT-02 | `test_desktop_modo.py` testa comportamento em vez de `inspect.getsource` | §Pattern 6 (spy on `uvicorn.run` in a subprocess — spiked, works today), §Order-dependence findings |
| DEBT-03 | Todo PATCH com `UPDATE … SET` usa lista de colunas permitidas ou helper único, com teste de chave injetada | §The 10 UPDATE sites (verified table), §Pattern 4 (`montar_set`), §Validation Architecture |
| DEBT-04 | Toda rota mutável de tabela versionada exige `If-Match`, garantido por teste que varre `app.routes` | §FastAPI 0.165 route-tree finding, §Pattern 5 (closed-world registry + scan + spy), exception list |
| TEST-05 | Nenhum teste do backend depende da ordem (`test_desktop_modo.py`, `test_desktop_boot.py`), conferido com `-p no:randomly`/`-k` isolado e em ordem aleatória | §pytest-randomly (legitimacy, lock regeneration, seed experiments), §Order-dependence findings |
</phase_requirements>

## Summary

All claims below are reproducible from `/tmp/spike_*.py` scripts and the temporary venvs described in *Environment Availability*. Today `import app.main` (clean env, temp `FINCONTROL_DATA`) **creates the data dir, creates `fincontrol.db`, applies all 23 migrations**, and reads `FINCONTROL_SECRET_KEY`, `FINCONTROL_FERNET_KEY`, `FINCONTROL_COOKIE_SECURE`, `FINCONTROL_ENV`, `FINCONTROL_MODO`, `FINCONTROL_CORS_ORIGINS`, `FINCONTROL_VAPID_PRIVATE`/`PUBLIC`, `FINCONTROL_LEMBRETE_HORA`, `FINCONTROL_WEBAUTHN_*` and `FINCONTROL_DATA` (recorded by wrapping `os.environ.__getitem__`). In production without secrets it raises `RuntimeError` at import; in desktop mode without secrets it raises before touching the DB. Only the **secrets** (`SECRET_KEY`, `FERNET_KEY`, `DESKTOP_TOKEN`, `VAPID_PRIVATE`) and the **side effects** (`_validar_ambiente`, `migrate`, `_avisar_se_sem_conta`) need to move; mode flags (`ENV`, `MODO`, `COOKIE_SECURE`, `CORS_ORIGINS`) and path constants (`DATA_DIR`) are configuration, shape the route table/middleware stack at import, and are patched by existing tests — they should stay import-time.

The suite is healthy today (**796 passed, 1 skipped, ~41 s**, Python 3.12.14, no randomisation). With `pytest-randomly 5.1.0` installed, **only the two desktop files fail, and they fail deterministically in every seed tried** (3 full-suite seeds, 4 `-k desktop` seeds): 791–794 tests pass in random order, the failures are `test_desktop_boot.py` (module-scoped `no_ar` killed by `test_eof_no_stdin_encerra_em_ate_3s` / `test_segredos_fora_da_saida_e_do_app_data`) and `test_desktop_modo.py::test_cadastro_so_com_banco_vazio_e_sem_cookie` (module-scoped `jwt_desktop` creates the account first → 409 instead of 201). Each file passes alone and with `-k desktop` in file order (14 / 40 / 114 passed). So TEST-05 = fix fixture scoping in two files + add the plugin.

Two findings change the obvious plan: (1) **FastAPI 0.165.0 no longer flattens `app.routes`** — `include_router` produces lazy `_IncludedRouter` objects (22 of them; only 6 top-level objects have a `.path`), so a naive `for r in app.routes: r.path` scan is **vacuous**, and the existing `test_abrir_nao_existe_fora_do_desktop` already is (it does `getattr(r, "path", "")` on `app.routes`). Use `fastapi.routing.iter_route_contexts(app.routes)` (spiked: yields 26 `If-Match` routes, 81 mutable routes). (2) The **middleware stack is built at the first ASGI scope, which is the `lifespan` scope, before lifespan startup runs** (verified in Starlette source) — so `DesktopGuard(token=…, porta=…)` cannot be constructed lazily "in lifespan"; it must be constructed lazily on the first *http* scope (spiked) or its inputs must exist before `uvicorn.run`.

**Primary recommendation:** Create one small module (`app/inicializacao.py`) with an idempotent, lock-guarded `inicializar()` = validate env → load+cache secrets → `migrate()` → warn-if-no-account; call it from `lifespan` (VPS), and from `desktop.main()`/`android.iniciar()` after the pre-migration backup and *before* `remover_segredos_do_ambiente()`; make `auth.SECRET_KEY`, `cripto._MASTER_KEY`, `push.VAPID_PRIVATE` and the `DesktopGuard` token lazy and cached by that function; add one `montar_set(campos, permitidas)` helper used by the 10 sites; write the If-Match test as a **closed-world classification** (every mutable route is in a registry or in a reasoned exception list) plus a **spy** that proves `conferir_versao` is actually called with the registered table; fix the two desktop files with function-scoped sidecars; add `pytest-randomly>=5.0` to `requirements-dev.txt` and regenerate the lock (verified: only that package is added).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Env validation, secrets resolution, `migrate()`, account warning | API / Backend (boot seam) | — | Pure process-boot concern; no UI/browser tier involvement |
| Pre-migration DB backup + `quick_check` (desktop/Android) | API / Backend (embedded entry points) | Database / Storage | Already in `desktop.py` / `android.py`; must stay *before* the init call |
| Secret scrubbing from `os.environ` (desktop/Android) | API / Backend (embedded entry points) | — | Must happen *after* init has cached secrets, *before* serving |
| Token/Host/Origin guard (embedded modes) | API / Backend (ASGI middleware) | — | `DesktopGuard` stays unchanged; only when it is constructed moves |
| Whitelisted-column UPDATE assembly | API / Backend (routers + `util.py`) | Database / Storage | SQL string built in Python; allow-list must equal real table columns (checked against schema) |
| If-Match precondition | API / Backend (handlers call `conferir_versao`) | Database / Storage (`versao` column) | Header optional at runtime; test-time enforcement only |
| Random-order test discipline | Test infrastructure (pytest + plugin) | CI (`testes.yml`) | Dev-only; no runtime tier touched |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pytest | 9.2.0 (already locked) | test runner | `[VERIFIED: pip list in /tmp/fcvenv12r]` already pinned in `requirements-dev.lock` |
| pytest-randomly | 5.1.0 (uploaded 2026-11-08) | random test order, reproducible by `--randomly-seed` | `[VERIFIED: https://pypi.org/pypi/pytest-randomly/json]` pytest-dev project, Python >=3.11, only dependency `pytest>=8`; 5.0.0 made the shuffle seed-reproducible across environments |
| FastAPI / Starlette / uvicorn | 0.165.0 / 1.10.0 / 0.55.0 (locked) | app, middleware, lifespan | `[VERIFIED: /tmp/fcvenv12 site-packages, AGENTS.md STACK]` |
| uv | 0.14.0 local; CI pins 0.13.10 | lock regeneration | `[VERIFIED: ran both]` both produce the identical lock diff |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `fastapi.routing.iter_route_contexts` | in FastAPI 0.165.0 | flatten `_IncludedRouter` into effective routes (`.path`, `.methods`, `.endpoint`, `.original_route`) | the If-Match scan and the fixed `/abrir` test |
| stdlib `ast`, `inspect`, `subprocess` | 3.12 | drift guard for dynamic SQL; boot-behaviour subprocess tests | already the test style (`test_android_boot.py`, `test_desktop_boot.py`) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `iter_route_contexts` | `app.openapi()["paths"]` (public API) | public, but loses `.endpoint`/`dependant`, hides `include_in_schema=False` routes; recommended only as fallback if `iter_route_contexts` disappears |
| `pytest-randomly` | `pytest-random-order` / `-p` custom shuffle | randomly is the standard, reseeds `random`, prints reproducible seed; CONTEXT locks randomly |
| Dependency-based `If-Match` (`Depends(...)` carrying the table) | handler-level `conferir_versao` + registry | dependency would make detection trivial **but** FastAPI resolves sub-dependencies before body validation errors surface, so a stale `If-Match` + invalid body would return 409 instead of 422 → public contract change. Rejected. |

**Installation:**
```bash
# backend/requirements-dev.txt: add one line
#   pytest-randomly>=5.0
cd backend && uv pip compile --universal --python-version 3.12 --generate-hashes requirements-dev.txt -o requirements-dev.lock
# restore the 7-line comment header of the lock (CI diff ignores lines starting with '#', so a restored header never fails the freshness check)
```

**Version verification:** `pytest-randomly` 5.1.0 uploaded 2026-11-08T23:48:11 (42 days before today; the project rule is ≥7 days) `[VERIFIED: PyPI JSON]`. Regenerating the lock in a temp dir with both uv 0.14.0 and `uvx uv==0.13.10` (CI's version) from the current `requirements-dev.lock` yields exactly one new entry (the 6 diff lines were `# via -r requirements-dev.txt / # pytest-randomly` + `pytest-randomly==5.1.0` + the two hashes `cdf8af20…ad58`, `fb9004e6…64d8`), nothing else changes `[VERIFIED: ran uv pip compile, diff]`. Baseline: recompiling the *unchanged* `.txt` reproduces the existing lock byte-for-byte (minus header), so the freshness gate stays green.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| pytest-randomly | PyPI | ~10 yrs (repo created 2016-04-08; first listed release 3.7.0 in 2021; 5.1.0 on 2026-11-08) | ~14.3M last month / ~3.5M last week `[VERIFIED: pypistats.org API]` | github.com/pytest-dev/pytest-randomly (725★, MIT, pushed 2026-12-19, not archived) `[VERIFIED: GitHub API]` | **[SUS]** per `gsd-tools query package-legitimacy check` (reasons `unknown-downloads`, `no-repository` — the seam could not resolve downloads or the `project_urls` repo; both are tool limitations, refuted below) | Approved after human confirmation; planner adds one `checkpoint:human-verify` before the install |

Evidence refuting the seam's signals: maintainer Adam Johnson, project under the `pytest-dev` org; PyPI metadata `requires_dist: ['pytest>=8']`, `project_urls.Repository = https://github.com/pytest-dev/pytest-randomly`; PyPI publish **attestation (provenance) bundle exists for 5.1.0** (`/integrity/pytest-randomly/5.1.0/.../provenance` returned an attestation bundle) `[VERIFIED: curl]`; no install-time scripts (pure-Python `py3-none-any` wheel; since 5.0.0 the sdist backend is `uv_build`, but pip picks the wheel under `--require-hashes`). The seam's SUS verdict is therefore a data gap, not a risk signal; the checkpoint is a cheap confirmation that the lock diff matches the two hashes above. `[CITED: https://github.com/pytest-dev/pytest-randomly/blob/main/CHANGELOG.rst]`

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** `pytest-randomly` (see above) — planner inserts `checkpoint:human-verify` before installing.

## Findings from the spikes

### Import-time side effects of `import app.main` today `[VERIFIED: /tmp/spike_import.py, clean env via env -i, FINCONTROL_DATA=<tmp>/d]`

| Observation | Result |
|---|---|
| Data dir before import | did not exist |
| After `import app.main` | dir exists, `fincontrol.db` created, `SELECT count(*) FROM schema_migrations` → `(23,)` |
| `FINCONTROL_*` env keys read during import (instrumented `os.environ.__getitem__`) | `FINCONTROL_COOKIE_SECURE, FINCONTROL_CORS_ORIGINS, FINCONTROL_DATA, FINCONTROL_ENV, FINCONTROL_FERNET_KEY, FINCONTROL_LEMBRETE_HORA, FINCONTROL_MODO, FINCONTROL_SECRET_KEY, FINCONTROL_VAPID_PRIVATE, FINCONTROL_VAPID_PUBLIC, FINCONTROL_VAPID_SUBJECT, FINCONTROL_WEBAUTHN_ORIGIN, FINCONTROL_WEBAUTHN_RP_ID` |
| `cripto._MASTER_KEY` after import | resolved (derived from the dev default because no key was set) |
| Dev, no secrets | logs the "SECRET_KEY de desenvolvimento" warning at import |
| `FINCONTROL_ENV=production` without secrets | `RuntimeError: Configuração de produção inválida … FINCONTROL_SECRET_KEY ausente … FINCONTROL_FERNET_KEY ausente` at import |
| `FINCONTROL_MODO=desktop` without secrets | `RuntimeError: Configuração do modo desktop inválida: … SECRET_KEY …; FERNET_KEY …; DESKTOP_TOKEN …; PORTA …`; **no data dir created** (validation precedes `migrate()`) |
| Top-level `app.routes` | 28 objects: 4 `Route` + 2 `APIRoute` + **22 `_IncludedRouter`** |

Where the secrets/side effects live (`[VERIFIED: read this session]`):

| Item | File:line | Verbatim |
|---|---|---|
| validate + migrate + warn at module scope | `main.py:75,76,98` | `_validar_ambiente()  # valida os segredos ANTES de tocar no banco` / `migrate()` / `_avisar_se_sem_conta()` |
| JWT secret | `auth.py:29` | `SECRET_KEY = os.environ.get("FINCONTROL_SECRET_KEY", SECRET_KEY_DEFAULT)` (used at `auth.py:212,241,260,420,499,522,594`) |
| mode flags (not secrets) | `auth.py:21,22,26,36` | `ENV = …`, `IS_PROD = ENV in ("production", "prod")`, `MODO_DESKTOP = … in ("desktop", "android")`, `COOKIE_SECURE = …` |
| Fernet master key | `cripto.py:29` | `_MASTER_KEY = _master_key()` |
| desktop guard secrets | `main.py:303-304` | `token=os.environ["FINCONTROL_DESKTOP_TOKEN"],` / `porta=int(os.environ["FINCONTROL_PORTA"]),` |
| VAPID private key | `routers/push.py:24` | `VAPID_PRIVATE = os.environ.get("FINCONTROL_VAPID_PRIVATE")` |
| paths | `db.py:9,10` | `DATA_DIR = Path(os.environ.get("FINCONTROL_DATA", BASE_DIR / "data"))` / `DB_PATH = DATA_DIR / "fincontrol.db"` |

### Boot sequences today `[VERIFIED: desktop.py:181-199, android.py:106-150 read this session]`
- **desktop.main()**: read stdin secrets → set `os.environ` (SECRET/FERNET/DESKTOP_TOKEN) → `from app import db` → if DB exists and `migracoes_pendentes(...)` → `copiar_antes_de_migrar(db.DB_PATH, db.DATA_DIR / "backups", VERSAO)` (failure → exit 3) → `from app.main import app  # roda migrate() na importação e lê os segredos` → `remover_segredos_do_ambiente()` → `uvicorn.run(app, …, proxy_headers=False)`.
- **android.iniciar()**: validate → bind socket → `os.environ.update(…secrets…, FINCONTROL_MODO="android")` → `from . import db` → `_preparar_banco(db.DB_PATH, db.MIGRATIONS_DIR, db.DATA_DIR / "backups", VERSAO)` (quick_check + backup) → `from .main import app` (migrates) → `finally: desktop.remover_segredos_do_ambiente()` → `uvicorn.Server(...lifespan="on")` in a thread.
- **VPS**: `deploy/fincontrol.service:17` `uvicorn app.main:app …`; no pre-migration backup in-process (`deploy/deploy.sh` runs `backup.sh` before `systemctl restart`).
- uvicorn runs `lifespan.startup()` **before** `loop.create_server` (`uvicorn/server.py:116` vs `:154`), so moving migrate into lifespan keeps "port not accepting until migrated"; a startup exception makes uvicorn exit with **code 3** and "Application startup failed. Exiting." (spiked with a raising lifespan; previously an import error → exit 1). `deploy.sh:82` only checks `systemctl is-active`, `Restart=on-failure`, `RestartSec=3` — behaviour unchanged.
- Starlette builds the middleware stack on the **first scope, including `lifespan`**, before lifespan startup (`Starlette.__call__`: `if self.middleware_stack is None: self.middleware_stack = self.build_middleware_stack()`) `[VERIFIED: source printed]`.

### Order-dependence (pytest-randomly 5.1.0 in `/tmp/fcvenv12r`, lock-installed) `[VERIFIED: ran]`

| Run | Result |
|---|---|
| baseline `pytest tests -q` (no plugin) | 796 passed, 1 skipped, 41 s |
| full suite, seed 1 | 4 failed: `test_cadastro_so_com_banco_vazio_e_sem_cookie`, `test_health_prova_o_token_sem_entrega_lo`, `test_sem_token_401_e_com_token_200` (boot), `test_health_responde_em_127` |
| full suite, seed 2 | 2 failed: `test_eof_no_stdin_encerra_em_ate_3s`, `test_cadastro_so_com_banco_vazio_e_sem_cookie` |
| full suite, seed 3 | 5 failed (same family) |
| `-k desktop` seeds 1,2,3,4 | 4 / 2 / 5 / 1 failed — always inside the two desktop files; `test_cadastro_…` fails in every seed |
| `test_android_boot.py`, seeds 1,2 | 36 passed (already isolated: one child process per scenario) |
| isolated: `test_desktop_boot.py`, `test_desktop_modo.py`, `-k desktop`, and `-k` for each of the 3 victim tests, all with `-p no:randomly` | 14 / 40 / 114 passed; each single test passes (0.5 s) |

Root causes (`tests/test_desktop_boot.py:133` and `tests/test_desktop_modo.py:30,142`, module-scoped fixtures):
1. `no_ar` (module) is killed by `test_eof_no_stdin_encerra_em_ate_3s` (`fechar_stdin()` → `returncode == 0`) and by `test_segredos_fora_da_saida_e_do_app_data` (`no_ar.fechar_stdin()`); any test scheduled after them gets `ConnectionRefused`/"o sidecar saiu antes de ficar pronto".
2. `jwt_desktop` (module fixture) creates the account if absent; `test_cadastro_so_com_banco_vazio_e_sem_cookie` asserts the *first* cadastro is 201 and the second 409 on the same shared `desktop_no_ar` → 409 when any `jwt_desktop` consumer ran first (≥30 tests use it).
3. A sidecar boots in **~0.5 s** (single-test runs), so function scope for the sidecar fixtures is affordable.

No other test in the 796 was order-dependent in 3 full seeds. (The planner should still run ≥5 seeds at the end; the 3 seeds above are evidence, not proof.)

### Latent vacuous test `[VERIFIED: route scan]`
`tests/test_desktop_modo.py:319-320` `test_abrir_nao_existe_fora_do_desktop`: `assert not any(getattr(r, "path", "").endswith("/abrir") for r in app_web.routes)` — `app.routes` holds `_IncludedRouter` objects without `.path`, so the assertion can never fail. Fix together with DEBT-02 using the same flattening helper as the If-Match scan.

### The 10 dynamic `UPDATE … SET` sites `[VERIFIED: grep + reads; exactly these 10 matches for `SET {` in app/]`

| # | Site | Table | Current guard | Allowed columns (= Patch model fields, verified to be real columns via `PRAGMA table_info`) |
|---|---|---|---|---|
| 1 | `routers/categorias.py:67-70` | categorias | none (Pydantic fields) | `nome, cor, ativa` |
| 2 | `routers/compromissos.py:184-188` | compromissos | `COLUNAS_EDITAVEIS` filter then `400 "Nada para atualizar"` | `nome, credor, categoria_id, valor_total_cents, data_limite, forma_pagamento, orientacao_texto, lembrete_dias_antes, ativo` |
| 3 | `routers/contas_bancarias.py:476-480` | contas_bancarias | none | `banco, nome, ativa, tipo, fechamento_dia, vencimento_dia` |
| 4 | `routers/contas_fixas.py:73-76` | contas_fixas | none | `nome, categoria_id, dia_vencimento, valor_estimado_cents, lembrete_dias_antes, ativa` |
| 5 | `routers/lote.py:168,181` | `lancamentos_variaveis` **or** `entradas` (dict `TABELAS`) | none (`AlteracoesLote` fields) | per table: variáveis `categoria_id, data, forma_pagamento`; entradas `categoria_id, data` (**`entradas` has no `forma_pagamento` column** — verified missing; the router blocks it with a 422 today, a per-table allow-list turns the same mistake into a hard fail) |
| 6 | `routers/metas.py:106-109` | metas | none | `nome, valor_total_cents, prazo, estrategia_texto, ativa` |
| 7 | `routers/metas.py:163-165` | metas_itens | `COLUNAS_EDITAVEIS = frozenset({"nome", "valor_cents", "descricao"})` filter | `nome, valor_cents, descricao` |
| 8 | `routers/regras.py:113-115` | regras | none | `nome, ativa, ordem, quando, acoes` |
| 9 | `routers/transferencias.py:168-172` | transferencias | none | `data, valor_cents, conta_origem_id, conta_destino_id, descricao` |
| 10 | `routers/variaveis.py:274-277` | lancamentos_variaveis | none | `anexo_id, categoria_id, descricao, valor_cents, data, forma_pagamento, conta_id` |

Verified facts that make a **raising** helper behaviour-neutral: for compromissos and metas_itens the `COLUNAS_EDITAVEIS` set equals the Patch model's fields exactly (9 and 3), so the existing "ignore extras" filter is a no-op; the Patch models never set `extra="forbid"` and `model_dump(exclude_unset=True)` only emits declared fields, so a non-allowed key can only appear if someone adds a model field without updating the list — the helper turns that into a loud error rather than a silent SQL-name injection. Static (non-dynamic) updates (e.g. `entradas.py:108` `UPDATE entradas SET conta_id = ?`) need no change. Each site has a `# nosemgrep: …sqlalchemy-execute-raw-query` comment — keep them accurate (security.yml runs `semgrep scan --config p/owasp-top-ten --error`).

### Mutable-route inventory for DEBT-04 `[VERIFIED: /tmp/spike_routes.py, /tmp/spike_reg.py, /tmp/spike_routes3.py]`
81 mutable (POST/PUT/PATCH/DELETE) `APIRoute`s via `iter_route_contexts(app.routes)`; **26 declare `If-Match` and call `conferir_versao` with a literal table** (all consistent today). Registry as produced by the runtime scan (verbatim):

```python
("PATCH", "/api/categorias/{categoria_id}"): "categorias",
("PATCH", "/api/contas-fixas/{conta_id}"): "contas_fixas",
("DELETE", "/api/contas-fixas/{conta_id}"): "contas_fixas",
("POST", "/api/contas-fixas/lancamentos/{lancamento_id}/pagar"): "lancamentos_fixos",
("PATCH", "/api/contas-fixas/lancamentos/{lancamento_id}/anexo"): "lancamentos_fixos",
("POST", "/api/contas-fixas/lancamentos/{lancamento_id}/desfazer-pagamento"): "lancamentos_fixos",
("PATCH", "/api/contas-bancarias/{conta_id}"): "contas_bancarias",
("DELETE", "/api/contas-bancarias/{conta_id}"): "contas_bancarias",
("PATCH", "/api/transferencias/{transferencia_id}"): "transferencias",
("DELETE", "/api/transferencias/{transferencia_id}"): "transferencias",
("PATCH", "/api/variaveis/parcelado/{parcelamento_id}"): "parcelamentos",
("DELETE", "/api/variaveis/parcelado/{parcelamento_id}"): "parcelamentos",
("PATCH", "/api/variaveis/{lancamento_id}"): "lancamentos_variaveis",
("DELETE", "/api/variaveis/{lancamento_id}"): "lancamentos_variaveis",
("POST", "/api/variaveis/{lancamento_id}/desdobrar"): "lancamentos_variaveis",
("POST", "/api/variaveis/{lancamento_id}/desfazer-desdobramento"): "lancamentos_variaveis",
("PATCH", "/api/entradas/{entrada_id}"): "entradas",
("DELETE", "/api/entradas/{entrada_id}"): "entradas",
("PATCH", "/api/metas/{meta_id}"): "metas",
("DELETE", "/api/metas/{meta_id}"): "metas",
("PATCH", "/api/metas/{meta_id}/itens/{item_id}"): "metas_itens",
("DELETE", "/api/metas/{meta_id}/itens/{item_id}"): "metas_itens",
("PATCH", "/api/compromissos/{compromisso_id}"): "compromissos",
("DELETE", "/api/compromissos/{compromisso_id}"): "compromissos",
("PUT", "/api/orcamentos/{categoria_id}"): "orcamentos",
("DELETE", "/api/orcamentos/{categoria_id}"): "orcamentos",
```

`TABELAS_VERSIONADAS` (verbatim, `util.py:142-146`): `"compromissos", "contas_fixas", "contas_bancarias", "lancamentos_variaveis", "lancamentos_fixos", "entradas", "metas", "metas_itens", "metas_aportes", "categorias", "orcamentos", "parcelamentos", "transferencias"`. Every table except `metas_aportes` is in the registry; `metas_aportes` is only ever inserted (`POST /api/metas/{meta_id}/aportes`) — document it as "sem rota de edição/remoção".

The 55 mutable routes **without** `If-Match` (from the spike; auth/webauthn excluded below) group as:
- **Creations (collection POST, no row-id path param)**: `/api/categorias`, `/contas-fixas`, `/contas-bancarias`, `/transferencias`, `/variaveis/parcelado`, `/variaveis`, `/entradas`, `/metas`, `/compromissos`, `/regras`, `/anexos`, `/importar/analisar|confirmar`, … → structurally out of scope (no previous row).
- **Child inserts that do not modify the parent row** (verified: only `INSERT` into a child table; `versioned_touch` shows INSERT only): `POST /api/metas/{meta_id}/itens`, `POST /api/metas/{meta_id}/aportes`, `POST /api/compromissos/{compromisso_id}/pagamentos` (inserts a `lancamentos_variaveis` row), `POST /api/contas-bancarias/{conta_id}/saldos` and `DELETE …/saldos/{saldo_id}` (`saldos_conta` is not versioned; `test_versao_da_linha_nao_e_a_data_do_saldo` pins that the conta's `versao` is untouched).
- **`POST /api/lote`**: per-item `versao` in the body (`ItemLote.versao`), `conferir` done inline.
- **IA routes that UPDATE a versioned row** (the three named in CONTEXT): `POST /api/ia/categorizar-lote` (UPDATE `lancamentos_variaveis`), `POST /api/ia/estrategia-meta/{meta_id}` (UPDATE `metas`), `POST /api/ia/orientacao-compromisso/{compromisso_id}` (UPDATE `compromissos`). Other IA routes with a path id (`extrair`, `extrair-itens`, `planejar-meta`, `plano-compromisso`, `insights`) touch no versioned table.
- **Non-versioned tables**: `PATCH/DELETE /api/regras/{regra_id}`, `POST /api/regras[/testar]`, `DELETE /api/anexos/{anexo_id}`, `/api/calendario/regenerar`, `/api/ia/config`, `/api/ia/conversa`, `/api/push/*`, `/api/auth/*` incl. `PATCH|DELETE /api/auth/webauthn/credenciais/{cred_id}`.

### Spiked If-Match spy (feasibility) `[VERIFIED: temp pytest file, deleted after]`
Monkeypatching `conferir_versao` in each endpoint's router module with a spy that records `(tabela, id, if_match)` and raises `ConflitoDeVersao(7)`, then sending `If-Match: 9999` + body `{}` to each of the 26 routes (path params → `1`): **22 reached the spy and returned 409**; 4 returned 422 *before* the handler because their body model has required fields: `PATCH /api/variaveis/parcelado/{id}` (`categoria_id` — send `{"categoria_id": null}`), `POST /api/variaveis/{id}/desdobrar` (`parcelas`: ≥2 `ParcelaIn` with `valor_cents` ≥ 0), `PATCH /api/entradas/{id}` (`conta_id` required, may be null), `PUT /api/orcamentos/{categoria_id}` (`limite_cents` > 0). A per-route body-override dict for these 4 completes the test. Note `orcamentos` calls `conferir_versao(..., coluna_id="categoria_id")`, so the spy signature must be `(db, tabela, id_, if_match, coluna_id="id")`.

## Architecture Patterns

### System Architecture Diagram

```
                    process start
   ┌──────────────────┬───────────────────────┬─────────────────────────┐
   │ VPS: uvicorn      │ desktop: python -m     │ Android: android.iniciar │   (Capacitor remoto = cliente
   │ app.main:app      │ app.desktop (sidecar)  │ (Chaquopy thread)        │    do servidor VPS; sem boot próprio)
   └────────┬──────────┘ └─────────┬────────────┘ └──────────┬─────────────┘
            │                      │ stdin secrets → os.environ │ JSON secrets → os.environ
            │                      │ backup if migrations pending (BEFORE init)   [quick_check on Android]
            │                      ▼                           ▼
            │            import app.main (NO side effects, NO secret reads)
            │                      │
            │                      ▼
            │            inicializar()  ◄── idempotent, lock-guarded, flag
            │              1 validar ambiente (prod / desktop fail-closed)
            │              2 carregar + cachear segredos (SECRET_KEY, Fernet, token/porta, VAPID_PRIVATE)
            │              3 migrate()
            │              4 avisar_se_sem_conta()
            │                      │
            │                      ▼ (desktop/android only)
            │            remover_segredos_do_ambiente()   → uvicorn.run / uvicorn.Server
            ▼                      ▼
   uvicorn lifespan.startup ──► lifespan: inicializar()  (no-op if already done)
                                   │ then agendador task
                                   ▼
                          first http scope → lazy DesktopGuard built from cached config
                                   ▼
                            routers (require_auth) → handlers
                              PATCH: montar_set(campos, PERMITIDAS) → UPDATE … SET …
                              versioned: conferir_versao(db, "<tabela>", id, if_match)
```

### Recommended Project Structure
```
backend/app/
├── inicializacao.py     # NEW: inicializar(), flag/lock, _validar_ambiente/_validar_desktop/_avisar_se_sem_conta (moved from main.py)
├── segredos.py          # NEW (or inside inicializacao.py): carregar_segredos()/segredos() cache; no import-time reads
├── main.py              # app composition only; lifespan calls inicializar(); lazy DesktopGuard wrapper
├── auth.py              # secret_key() accessor; mode flags stay
├── cripto.py            # chave_mestra() lazy; _master_key(env) stays pure (tests rely on it)
├── util.py              # + ColunaNaoPermitida, montar_set()
└── desktop.py / android.py   # call inicializar() explicitly
backend/tests/
├── test_boot_sem_efeitos.py     # NEW: import purity + inicializar + uvicorn lifespan modes
├── test_patch_colunas.py        # NEW: helper unit + per-site injection + drift + schema match
├── test_if_match_rotas.py       # NEW: closed-world scan + spy
└── test_desktop_*.py            # fixtures re-scoped; getsource test replaced
```
(Module names are discretion; the **shape** is what matters. Keep it statically importable so PyInstaller's analysis includes it — `desktop.spec` needs no change; the release.yml smoke exercises the frozen exe `[ASSUMED: no spec change needed because imports are static]`.)

### Pattern 1: One idempotent boot seam
**What:** `inicializar()` does validate → secrets → `migrate()` → warn, once per process, guarded by a lock and a module flag; returns immediately on later calls.
**When to use:** called by `lifespan` (every TestClient `with` and the VPS), by `desktop.main()` / `android.iniciar()` explicitly (after backup, before scrub), and by `tests/conftest.py` once at import (replaces the implicit migrate-on-import).
**Why idempotent:** (a) `lifespan` runs on **every** `with TestClient(app)` (the `cliente` fixture) — without the flag the suite would re-run `_validar_ambiente` + `migrate()` per test; (b) on desktop/Android the explicit call happens first and lifespan runs later *after the env scrub* — a second real run would re-read missing secrets.
**Failure semantics (verified):** lifespan raising → uvicorn exit **3** + "Application startup failed. Exiting." (was exit 1 at import). `deploy.sh`'s `systemctl is-active` readiness check and `Restart=on-failure` behave the same. For desktop, an explicit-call failure keeps the `RuntimeError` text (`"Configuração do modo desktop inválida: …"`), which `test_modo_desktop_sem_segredos_nao_sobe` asserts via `b"modo desktop" in r.stderr` and `chave.encode() in r.stderr`.
**Example:**
```python
# Source: this research (pattern); lifespan shape verified against the current main.py:101-112
_trava = threading.Lock()
_feito = False

def inicializar() -> None:
    global _feito
    with _trava:
        if _feito:
            return
        _validar_ambiente()          # fail closed BEFORE touching the DB (order preserved)
        segredos.carregar()          # resolves + caches while env still has them
        migrate()
        _avisar_se_sem_conta()
        _feito = True               # set only after success: a failed init may be retried

@asynccontextmanager
async def lifespan(_app):
    inicializar()
    tarefa = asyncio.create_task(lembretes.agendador()) if lembretes.agendador_habilitado() else None
    ...
```

### Pattern 2: Lazy, cached secrets (no import-time read)
- `auth.SECRET_KEY` (7 call sites in `auth.py` + 3 test files use `auth.SECRET_KEY`: `test_access_revogavel.py:87,193,274`, `test_auth_sessoes.py:37,39,94`) → accessor `secret_key()` backed by the cache. Update those tests (they only need a getter).
- `cripto._MASTER_KEY` → `chave_mestra()` lazily resolved via the existing pure `_master_key()` (kept — `test_cripto.py` calls it directly with `monkeypatch.setenv`). `test_cripto.py:43` (`monkeypatch.setattr(cripto, "_MASTER_KEY", …)`) and `test_desktop_modo.py:236-240` (`cripto._MASTER_KEY`) must be rewritten against the new accessor/cache. Keep the invariant "desktop strips env; encryption still works" as a test (`test_cripto_segue_funcionando_sem_as_variaveis`).
- `push.VAPID_PRIVATE` (`push.py:24`, used `:68,85`) → function; `VAPID_PUBLIC`/`SUBJECT` are public config and can stay. `test_push_allowlist.py:17-18` monkeypatches both names → adapt.
- **Fail-closed trap:** in dev the secret defaults to the public constant. If the cache is first populated *after* the desktop env scrub (init never ran), `secret_key()` would silently fall back to the public default → forgeable JWTs. The loader must itself refuse the default/short secret when `IS_PROD or MODO_DESKTOP` (i.e. call the same validation), so "forgot to call `inicializar()`" is a crash, not a vulnerability.
- Keep import-time: `ENV/IS_PROD/MODO_DESKTOP/COOKIE_SECURE`, `CORS_ORIGINS`, `FINCONTROL_DESKTOP_DEV`, `db.DATA_DIR/DB_PATH`, `LEMBRETE_HORA`, `WEBAUTHN_RP_ID/ORIGIN`: they select routers/middleware/docs at composition (`main.py:115-118,296-321`, `anexos.py:168`), are non-secret, and tests monkeypatch `db.DATA_DIR/DB_PATH` (`test_contas_estrutura.py:73-74`, `test_migracoes.py:30-31,317-318`). `[ASSUMED: this reading of "sem ler segredos" — see A1]`

### Pattern 3: `DesktopGuard` built lazily on the first http scope
Because the middleware stack is built on the `lifespan` scope (before startup) a constructor that needs the token cannot run "in lifespan". Register a thin wrapper (`app.add_middleware(GuardaDesktopTardia)`) that passes `lifespan` scopes straight through and, on the first `http`/`websocket` scope, builds the real `DesktopGuard(app, token=cfg.token, porta=cfg.porta, dev=cfg.dev)` from the cached config. Spiked: lifespan sets config → first request builds the guard (`/tmp/spike_lazy.py`). `DesktopGuard` itself and `tests/test_desktop_guard.py` stay untouched; its constructor validation remains as defence in depth. Real boot tests (`test_desktop_boot.py`, `test_desktop_modo.py`, `test_android_boot.py`) already exercise the token/Host/Origin behaviour end to end.

### Pattern 4: `montar_set` helper (DEBT-03)
```python
# util.py — next to TABELAS_VERSIONADAS/conferir_versao
class ColunaNaoPermitida(ValueError):
    """Bug de programação (campo novo no modelo sem atualizar a lista), nunca erro do cliente."""

def montar_set(campos: dict, permitidas: frozenset[str]) -> tuple[str, tuple]:
    extras = sorted(set(campos) - permitidas)
    if extras:
        raise ColunaNaoPermitida(f"colunas fora da lista: {extras}")
    return ", ".join(f"{c} = ?" for c in campos), tuple(campos.values())
```
Call sites: `sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)` then `db.execute(f"UPDATE t SET {sets}, … WHERE id = ?", (*valores, id))`. Keep each router's own `COLUNAS_EDITAVEIS` (the existing pattern in `compromissos.py:69` and `metas.py:148`), or a central dict keyed by table — either way the **schema-equality test** below catches drift. For `lote`, key the allow-list by `TABELAS[tabela]` so `forma_pagamento` on `entradas` cannot reach SQL. Empty-`campos` handling (`400 "Nada para atualizar"`) stays in the callers and must run before the helper (an empty dict would yield `UPDATE t SET , versao…`). `ColunaNaoPermitida` propagates as a 500 — intentional and invisible to clients today (a model field and list are equal).

### Pattern 5: Closed-world If-Match test (DEBT-04 / TEST-05)
Three layers in one test file:
1. **Flatten + sanity**: `contextos = [c for c in iter_route_contexts(app.routes) if isinstance(c.original_route, APIRoute)]`; assert the scan sees > 60 routes and contains `("PATCH", "/api/compromissos/{compromisso_id}")` (guards against the vacuous-scan failure mode found above).
2. **Closed-world classification**: define `mutavel = método ∈ {PATCH, PUT, DELETE}` **or** (`POST` with ≥1 path parameter). Every such `(método, path)` must be a key of `REGISTRO` (→ table) or of `EXCECOES` (→ `(categoria, motivo)`); an unknown mutable route fails with "classifique esta rota"; a registry/exception key with no matching route fails too (stale). Registry association is explicit (dict), never derived from the path text. Exception categories asserted by the test: `tabela_nao_versionada` (the named table must **not** be in `TABELAS_VERSIONADAS` — if someone versions `regras` later the test forces the review), `filho_criado` (insert-only child), `ia_adiado` (the 3 IA routes), `lote_versao_no_corpo`. Collection `POST` creations are structurally outside the set; list `POST /api/lote` in a documentation-only tuple since CONTEXT names it.
3. **Per registered route**: (a) `"If-Match" in [p.alias for p in route.original_route.dependant.header_params]` (verified to read `['If-Match']`); (b) `tabela ∈ TABELAS_VERSIONADAS`; (c) the **spy** test above: records `(tabela, id, if_match)` and the assertion `chamadas == [(REGISTRO[...], 1, "9999")]` + status 409. Plus (d) every table in `TABELAS_VERSIONADAS` appears in the registry or in `SEM_ROTA_MUTAVEL = {"metas_aportes"}`.
Why spy over AST: it survives refactors that move the call into a helper, and fails closed if a router stops importing the name the spy patches. Why not "dependency carries the table": rejected above (409-vs-422 ordering change).

### Pattern 6: Behavioural replacement for `inspect.getsource` (DEBT-02)
The current assertion (`test_desktop_modo.py:228-234`) checks source order import < remove < `uvicorn.run(` and `"proxy_headers=False"`. Replace by a subprocess that **replaces `uvicorn.run` with a recorder** and calls `desktop.main()` with a real stdin secrets line, env `FINCONTROL_MODO=desktop`, `FINCONTROL_DATA`, `FINCONTROL_PORTA`, `FINCONTROL_AGENDADOR=0`; it prints one JSON line (keep stdin open until read — `_vigiar_stdin` calls `os._exit(0)` on EOF): `{"kw": {"host": "127.0.0.1", "port": 12345, "workers": 1, "access_log": false, "log_level": "warning", "proxy_headers": false}, "segredos_no_env": [], "main_importado": true, "banco": true}` — **spiked against today's code and passes**, and after the refactor additionally assert `inicializado` (init ran) and that the DB exists before the recorder is called. Same pattern as `FILHO`/`FILHO_FALHA` in `test_android_boot.py`. In `FILHO_FALHA` the fake `app.main` module (`falso.app = None`) stays valid only if `inicializar()` lives outside `app.main` (recommended module layout) — otherwise add a no-op `falso.inicializar`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Random test order + reproducible seed | custom `pytest_collection_modifyitems` shuffler | `pytest-randomly` | seed printing/replay (`--randomly-seed=N`), reseeding of `random`, stable across environments since 5.0 |
| Flattening FastAPI routers | recursion over `_IncludedRouter.original_router` / private fields | `fastapi.routing.iter_route_contexts(app.routes)` | gives effective path, methods, endpoint with include prefixes/dependencies applied |
| Column allow-listing | per-site regex/`isidentifier()` checks | one `montar_set(campos, permitidas)` + schema-equality test | a name filter doesn't know which columns are *editable*; the list does |
| "Was the check called?" | AST pattern matching on handler source | spy on `conferir_versao` through the real HTTP stack | survives refactors; proves ordering relative to body validation |
| Process-boot assertions | reading source text | subprocess with recorder/spy (`FILHO` pattern) | tests behaviour, matches DEBT-02 |

**Key insight:** every guard in this phase is a *closed-world* check (allow-list, classified-route registry, secret-read recorder). Open-world heuristics (path-text inference, "ignore unknown keys") are exactly what the phase removes.

## Runtime State Inventory

> Refactor of the boot sequence; no rename or data migration.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | None — no key, collection, table or migration changes (`schema_migrations` count stays 23; no migration added) — verified by import spike | none |
| Live service config | `deploy/fincontrol.service:17` runs `uvicorn app.main:app`; failure moves from import (exit 1) to lifespan (exit 3), `Restart=on-failure`/`RestartSec=3` and `deploy.sh`'s `systemctl is-active` check unchanged | none; mention exit code in CHANGELOG/AGENTS only if documented there |
| OS-registered state | None found (no launchd/Task Scheduler entries reference import behaviour) | none |
| Secrets/env vars | Names unchanged (`FINCONTROL_SECRET_KEY`, `FINCONTROL_FERNET_KEY`, `FINCONTROL_DESKTOP_TOKEN`, `FINCONTROL_VAPID_PRIVATE`, …) | none; Phase 5 SEC-03/SEC-04 will extend the same seam (`_validar_ambiente`, migration `024`) |
| Build artifacts | PyInstaller sidecar must be rebuilt to carry the new module; `.github/workflows/release.yml` smoke covers the frozen exe | none beyond normal release build |

Docs that describe the old behaviour (update with the code): `AGENTS.md:251` ("migrate-on-import"), `AGENTS.md:358`, `.planning/codebase/ARCHITECTURE.md:43,148,225` and the `cripto.py` module docstring ("resolvida uma vez, na importação") + `test_cripto.py` docstring; ruff PLC0415 applies only to `app/main.py` (`ruff.toml` `"!app/main.py" = ["PLC0415"]`), so move the validation helpers out of `main.py` rather than adding inline imports there.

## Common Pitfalls

### Pitfall 1: Vacuous route scan
**What goes wrong:** `for r in app.routes: r.path/methods` sees 6 objects, never the 26 guarded routes; the test passes while checking nothing.
**Why it happens:** FastAPI 0.165 `include_router` → `_IncludedRouter` (lazy), spiked: `Counter({'_IncludedRouter': 22, 'Route': 4, 'APIRoute': 2})`.
**How to avoid:** `iter_route_contexts` + the sanity assertion (> 60 routes, known route present); fix `test_abrir_nao_existe_fora_do_desktop` the same way.
**Warning signs:** a scan whose parametrization list is short or whose paths lack the `/api` prefix.

### Pitfall 2: Constructing `DesktopGuard` "in lifespan"
**What goes wrong:** lifespan startup runs *after* the stack is built → `KeyError`/`RuntimeError` or a guard built from scrubbed env.
**How to avoid:** lazy-on-first-http-scope wrapper (Pattern 3) fed from cached config.

### Pitfall 3: Secrets cached after the scrub (silent default key)
**What goes wrong:** `inicializar()` not called before `remover_segredos_do_ambiente()` → first `secret_key()` call falls back to the public default.
**How to avoid:** loader fails closed in prod/desktop; desktop test asserts init ran before the recorder (Pattern 6); order in `desktop.main()`/`android.iniciar()` = backup → import → `inicializar()` → scrub → serve (Android: `inicializar()` inside the `try`, before the `finally` scrub).

### Pitfall 4: `lifespan` re-running init per `TestClient`
**What goes wrong:** per-test `_validar_ambiente` + `migrate()`; or, worse, a second *real* run after env changes.
**How to avoid:** flag + lock; `conftest.py` calls `inicializar()` at import (after setting env, as today) because many tests use `connect()` before any `with TestClient`.

### Pitfall 5: Seed invisible in CI
**What goes wrong:** `pytest tests -q` hides the header, so a random-order failure in CI shows no `Using --randomly-seed=N` (verified: `-q` output has no seed line; without `-q` it prints `Using --randomly-seed=2548710372`).
**How to avoid:** drop `-q` from the CI pytest step (or add `-p randomly` with `-v`), and document `python -m pytest tests -p randomly --randomly-seed=N` for replay. Add steps for the other two criteria (`-p no:randomly`, `-k desktop`) — they cost ~45 s and ~7 s.

### Pitfall 6: Module-scoped sidecars shared across mutating tests
**How to avoid:** function-scoped `no_ar` (5 tests, ~0.5 s boot each); in `test_desktop_modo.py` keep one module-scoped sidecar for read-only tests but give `test_cadastro_so_com_banco_vazio_e_sem_cookie` its own fresh sidecar (and keep `jwt_desktop` self-sufficient). Don't rely on test definition order anywhere.

### Pitfall 7: Allow-list drifting from the schema
**How to avoid:** a test that, for each (table, allow-list), asserts `lista ⊆ {name for PRAGMA table_info(table)}` (verified true today) and that `lista ⊇` the Patch model's fields (catches "added a field, forgot the list" in tests, not at runtime).

### Pitfall 8: `-q`/`--randomly-seed` interplay with subprocess tests
Subprocess children do not load the plugin; they are order-independent by construction. Only the in-process fixtures matter.

## Code Examples

### Import-purity test (subprocess, recorder) — verified shape
```python
# Source: /tmp/spike_import.py, adapted
SCRIPT = """
import os, json, pathlib
lidas = []
cls = type(os.environ); orig = cls.__getitem__
def gi(self, k):
    if isinstance(k, str) and k.startswith("FINCONTROL_"):
        lidas.append(k)
    return orig(self, k)
cls.__getitem__ = gi
import app.main
cls.__getitem__ = orig
data = pathlib.Path(os.environ["FINCONTROL_DATA"])
print(json.dumps({"lidas": sorted(set(lidas)), "dir": data.exists(), "db": (data / "fincontrol.db").exists()}))
"""
# assert: set(lidas).isdisjoint({"FINCONTROL_SECRET_KEY","FINCONTROL_FERNET_KEY",
#   "FINCONTROL_DESKTOP_TOKEN","FINCONTROL_VAPID_PRIVATE"}) and dir is False and db is False
# variants: dev; ENV=production with valid secrets; MODO=desktop with valid secrets/token/porta.
# env must be built clean: {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")} + test values (cwd=BACKEND)
```
(`Mapping.get`, `in`, `.items()` and `dict(os.environ)` all route through `__getitem__`, so the recorder sees them — confirmed by the spike output listing every `os.environ.get` read.)

### Real VPS-mode boot (new — no such test exists today)
```python
# python -m uvicorn app.main:app --host 127.0.0.1 --port <livre>  with env FINCONTROL_DATA=<tmp>, SECRET_KEY set
# poll GET /api/health == {"ok": True}; then sqlite: schema_migrations count == len(MIGRATIONS)
# failure variant: FINCONTROL_ENV=production, no secrets → returncode == 3, b"Application startup failed" in output,
#   DB file absent (validation precedes migrate)
```

### Schema-equality + injection tests
```python
@pytest.mark.parametrize("tabela,permitidas", TODAS_AS_LISTAS)
def test_colunas_permitidas_existem_na_tabela(tabela, permitidas):
    reais = {r["name"] for r in connect().execute(f"PRAGMA table_info({tabela})")}   # tabela vem da lista fixa do teste
    assert permitidas <= reais

@pytest.mark.parametrize("chave", ["versao", "id", "atualizado_em", "nome = 'x', versao", "1=1; --"])
def test_montar_set_recusa_coluna_injetada(chave):
    with pytest.raises(ColunaNaoPermitida):
        montar_set({"nome": "ok", chave: 1}, frozenset({"nome"}))
```
Per-site integration: for each of the 10 sites, `monkeypatch.setattr(PatchModel, "model_dump", lambda self, **kw: {**orig(self, **kw), "versao": 999})` (the injected key is a **real column**, so a missing guard would *silently succeed* and bump `versao` — the strongest signal), send a valid PATCH, expect `ColunaNaoPermitida` from `TestClient` (default `raise_server_exceptions=True`) and assert the row unchanged. Drift guard: `ast`-scan `app/routers/*.py` for `JoinedStr` containing `"SET "` + `{…}`; each enclosing function must also call `montar_set` (the only legitimate dynamic SET).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `app.routes` is a flat list of `APIRoute` | `_IncludedRouter` lazy tree; iterate with `iter_route_contexts` | FastAPI ≤0.165 (locked 0.165.0; `requirements.txt` says `fastapi>=0.121`) | scans that read `.path` on `app.routes` silently see nothing |
| pytest-randomly shuffles in a plain `tryfirst` hook | shuffle in a hook wrapper → seed-reproducible regardless of plugin registration order | 5.0.0 (2026-09-01) | `--randomly-seed=N` reproduces failures across machines/CI |
| pytest-randomly `-q` prints header | `-q` suppresses `Using --randomly-seed=…` | 5.1.0 behaviour verified | CI must not use `-q` alone |

**Deprecated/outdated:** `# roda migrate() na importação e lê os segredos` comments in `desktop.py:194` and `android.py:139`; `cripto.py` docstring "resolvida uma vez, na importação"; `FILHO_FALHA` comment "O import real do `app.main` não é o assunto aqui".

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | "Não lê segredos no import" means SECRET_KEY/FERNET/DESKTOP_TOKEN/VAPID_PRIVATE; mode flags, CORS origins and `db.DATA_DIR/DB_PATH` may keep being read at import (they are non-secret, shape the route/middleware table, and existing tests patch them) | Pattern 2 | If the user wants `DATA_DIR` lazy too, ~10 modules (`anexos.UPLOADS_DIR`, tests patching `db.DATA_DIR/DB_PATH`) need a bigger refactor |
| A2 | Frozen PyInstaller build needs no `desktop.spec` change because the new module is statically imported | Recommended Project Structure | frozen sidecar fails at boot; caught by release.yml smoke, not by the pytest suite |
| A3 | `fastapi.routing.iter_route_contexts` stays available while the lock pins 0.165.0; fallback = `app.openapi()` | Standard Stack | scan breaks on a FastAPI bump; the sanity assertion makes it fail loudly rather than pass vacuously |
| A4 | `POST /api/compromissos/{id}/pagamentos` and `POST /api/metas/{id}/(itens|aportes)` are "filho criado" exceptions rather than missing If-Match (they INSERT a child row and do not touch the parent's `versao`) | If-Match inventory | CONTEXT lists "as POST de ação de linha existente" as in scope; if the user counts these, handlers need changes (outside "no contract change") |
| A5 | A raising helper (500 on a programmer error) is acceptable instead of silently ignoring extras | Pattern 4 | none observable: model fields ≡ allow-lists today (verified) |
| A6 | `pytest-randomly>=5.0` (range) vs `==5.1.0` — project convention is ranges in `.txt`, exact pins only for ruff (7-day cooling rule) | Installation | trivial; either regenerates the same lock |

## Open Questions (RESOLVED)

1. **Lazy VAPID private key in scope?** — **RESOLVED: sim.** `push.VAPID_PRIVATE` vira acessor lazy sobre o cache de segredos (plano 04-05: `push.vapid_privada()` lê o retrato de `app/segredos.py`), de modo que o teste de pureza de import afirma o conjunto completo de segredos (SECRET_KEY, FERNET_KEY, DESKTOP_TOKEN, VAPID_PRIVATE). `VAPID_PUBLIC`/`VAPID_SUBJECT` ficam no import (config pública).
2. **Classification of the three child-insert POSTs (A4).** — **RESOLVED: isentas, com motivo explícito** (`filho_criado`): `POST /api/metas/{id}/itens`, `POST /api/metas/{id}/aportes`, `POST /api/compromissos/{id}/pagamentos` (e `saldos` de conta) só inserem linha filha e não tocam a `versao` do pai; o motivo fica documentado no dicionário de exceções do teste e o usuário pode vetar na revisão.
3. **Where `conftest.py` calls `inicializar()`** — **RESOLVED: escopo de módulo**, logo depois de `from app.main import app` (mesmo momento em que o `migrate()` rodava antes), não numa fixture de sessão, porque `banco_limpo` (autouse) e helpers de coleta usam `connect()` antes de qualquer `with TestClient`.
4. **Assumption A1 (DATA_DIR/DB_PATH)** — **RESOLVED: `DATA_DIR`/`DB_PATH` continuam resolvidos no import** (não são segredos; ~10 módulos e vários testes dependem deles). Só SECRET_KEY, FERNET_KEY, DESKTOP_TOKEN/PORTA e VAPID_PRIVATE passam a ser lidos sob demanda.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 venv `/tmp/fcvenv12` | all backend commands | ✓ | 3.12.14 (system python fails with SQLite 3.45, per project note) | — |
| Second venv `/tmp/fcvenv12r` (lock-installed + `pytest-randomly==5.1.0`) | random-order runs | ✓ (created this session, `uv venv` + `uv pip install --require-hashes -r requirements-dev.lock` + plugin) | pytest 9.2.0, randomly 5.1.0 | planner can recreate or `uv pip install pytest-randomly==5.1.0` into any venv; **do not install it into `/tmp/fcvenv12`** unless intended (it would randomise every later run) |
| uv | lock regeneration | ✓ | 0.14.0 (CI 0.13.10 verified via `uvx --from uv==0.13.10`) | `pip install uv` |
| uvicorn CLI | VPS-mode boot test | ✓ | 0.55.0 in `/tmp/fcvenv12/bin` | — |
| Network (PyPI) | lock compile | ✓ | — | — |
| Windows/real devices | SEC-12-style checks | ✗ | — | out of scope this phase; frozen exe covered by release.yml smoke only |

**Missing dependencies with no fallback:** none for this phase.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (+ pytest-randomly 5.1.0 after this phase) |
| Config file | none (no `pytest.ini`/`pyproject.toml`); `backend/tests/conftest.py` sets env + creates the app |
| Quick run command | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/<file>.py -q -p no:randomly` (≈0.3–4 s per file) |
| Full suite command | `cd backend && /tmp/fcvenv12r/bin/python -m pytest tests -p randomly` (≈45 s, prints the seed) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DEBT-01 | `import app.main` in a clean env reads none of SECRET/FERNET/DESKTOP_TOKEN/VAPID_PRIVATE, creates no data dir/DB (variants: dev, production+valid secrets, `MODO=desktop`+valid) | subprocess | `pytest tests/test_boot_sem_efeitos.py -k import -p no:randomly` | ❌ Wave 0 |
| DEBT-01 | `inicializar()` migrates to head (`schema_migrations` == `len(MIGRATIONS)`), is idempotent (`migrate` called once across two calls + a `TestClient` lifespan) | subprocess/in-process with spy | `… -k inicializar` | ❌ Wave 0 |
| DEBT-01 | production without secrets / desktop with each missing secret ⇒ `inicializar()` raises, message contains `modo desktop` + the variable name, **no DB created** (replaces `test_modo_desktop_sem_segredos_nao_sobe`, param table kept) | subprocess | `pytest tests/test_desktop_modo.py -k sem_segredos` | ✅ rewrite |
| DEBT-01 | real `uvicorn app.main:app` migrates in lifespan and serves `/api/health`; production-without-secrets exits 3 with "Application startup failed" and no DB | subprocess | `… -k uvicorn` | ❌ Wave 0 |
| DEBT-01 | desktop: backup → init → scrub → serve (recorder on `uvicorn.run`: `segredos_no_env == []`, `proxy_headers is False`, init done, DB exists) | subprocess | `pytest tests/test_desktop_modo.py -k remove_os_segredos` | ✅ replace `getsource` test |
| DEBT-01 | Android: existing pre-migration backup / corrupt-DB / secrets-out-of-env tests stay green; `FILHO_FALHA` adjusted if `inicializar` lives in `app.main` | subprocess | `pytest tests/test_android_boot.py` | ✅ (36 pass today) |
| DEBT-01 | cripto key survives env scrub; `chave_mestra()` resolved once; JWT `secret_key()` fails closed in prod/desktop when uncached and env empty | in-process | `pytest tests/test_cripto.py tests/test_desktop_modo.py -k "cripto or segredos"` | ✅ adapt |
| DEBT-02 | no `inspect` import left in `test_desktop_modo.py`; `/abrir` absence test uses flattened routes (would fail if `/abrir` were registered outside desktop — prove by temporarily asserting on the desktop sidecar where it exists) | in-process | `pytest tests/test_desktop_modo.py -k abrir` | ✅ fix |
| DEBT-03 | `montar_set` accepts allow-listed, rejects injected keys (`versao`, `id`, `nome = 'x', versao`, `1=1; --`), preserves order | unit | `pytest tests/test_patch_colunas.py -k montar_set` | ❌ Wave 0 |
| DEBT-03 | per-site injected `versao`/extra key via monkeypatched `model_dump` raises `ColunaNaoPermitida` and leaves the row unchanged (10 sites; lote for both tables) | integration | `… -k injetada` | ❌ Wave 0 |
| DEBT-03 | every allow-list ⊆ real columns; no dynamic `SET {…}` f-string outside a function calling `montar_set` | unit/AST | `… -k "schema or deriva"` | ❌ Wave 0 |
| DEBT-04 | flattened scan sanity; closed-world classification (unknown mutable route ⇒ fail, stale entry ⇒ fail); exceptions' tables ∉ `TABELAS_VERSIONADAS` except `ia_adiado`; all registered tables ∈ `TABELAS_VERSIONADAS`; `TABELAS_VERSIONADAS` fully covered | in-process | `pytest tests/test_if_match_rotas.py -p no:randomly` | ❌ Wave 0 |
| DEBT-04 | for the 26 routes: `If-Match` header declared; spy sees `(tabela, 1, "9999")` and response is 409 (body overrides for 4 routes) | in-process | `… -k espiao` | ❌ Wave 0 |
| DEBT-04 | negative control: temporarily remove one `conferir_versao` call (or one `If-Match` param) ⇒ test fails (run once manually during execution; document in SUMMARY) | manual | — | — |
| TEST-05 | suite passes in random order (≥5 seeds, incl. 1,2,3,4 which fail today), with `-p no:randomly`, with `-k desktop` (random and fixed), each desktop file isolated | full-suite | see Sampling Rate | needs `requirements-dev.*` change + fixture re-scope |

### Sampling Rate
- **Per task commit:** the touched test file(s) with `-p no:randomly` (≤ 5 s) plus `ruff check .` (`/tmp/fcvenv12/bin/ruff`, config `backend/ruff.toml`).
- **Per wave merge:** full suite twice — `-p randomly --randomly-seed=<new>` and `-p no:randomly` (~45 s each).
- **Phase gate:** seeds `1 2 3 4 5` full suite; `-k desktop` seeds `1 2 3 4`; `tests/test_desktop_boot.py` and `tests/test_desktop_modo.py` each alone; `tests/test_android_boot.py` seeds `1 2`; `ruff check .`; lock freshness check replayed locally (compile in a temp dir, `diff <(grep -v '^#' …)`).

### Wave 0 Gaps
- [ ] `tests/test_boot_sem_efeitos.py` — import purity, `inicializar()`, VPS `uvicorn` boot (success + exit 3)
- [ ] `tests/test_patch_colunas.py` — helper, per-site injection, schema equality, drift guard
- [ ] `tests/test_if_match_rotas.py` — registry, exceptions, flatten sanity, spy
- [ ] `tests/conftest.py` — call `inicializar()` after the env setup (replaces implicit migrate); keep the `# noqa: E402` ordering
- [ ] `requirements-dev.txt` + `requirements-dev.lock` — add `pytest-randomly>=5.0` and the locked 5.1.0 entry
- [ ] `.github/workflows/testes.yml` — pytest step without `-q` (seed visible) + `-p no:randomly` step + `-k desktop` step
- [ ] `TAREFAS_PENDENTES.md` — new entry: harden IA (`categorizar-lote`, `estrategia-meta`, `orientacao-compromisso`) and `lote` with version checks; optional-header → 428 (deferred ideas)

## Security Domain

> `security_enforcement` is enabled (`security_asvs_level: 1`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (no auth logic changes; JWT secret now lazily resolved) | existing `pyjwt`; fail-closed loader keeps default secrets out of prod/desktop |
| V3 Session Management | no | unchanged |
| V4 Access Control | no | unchanged (`require_auth` at router registration) |
| V5 Input Validation | **yes** — column names reach SQL by interpolation | `montar_set` allow-list; values stay parameterised (`?`); Pydantic models unchanged |
| V6 Cryptography | **yes** — Fernet master key resolution moves | never hand-roll; keep `cryptography.fernet`, keep derive-from-SECRET behaviour, cache once, strip env afterwards |
| V14 Configuration | **yes** — boot validation and secret handling | `inicializar()` keeps fail-closed order (validate before migrate); no secrets in logs/exception text (existing messages name variables, never values) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection through interpolated column names (future model field or dict key) | Tampering | closed allow-list per table + raising helper + schema-equality + AST drift test |
| Secret cached after env scrub resolves to public default (forgeable JWT) | Spoofing / Elevation | loader refuses default/short secret when `IS_PROD or MODO_DESKTOP`; test asserts init-before-scrub |
| Import by tooling/REPL migrates the real DB | Tampering (data integrity) | no side effects at import; recorder test |
| Lost update on a versioned row via an unguarded route | Tampering | closed-world If-Match scan; unguarded routes explicitly listed with reasons |
| Pre-migration backup bypassed by reordering | Tampering | backup stays strictly before `inicializar()`; existing `test_desktop_boot.py::test_copia_o_banco_antes_de_migracao_pendente_e_guarda_5` and the Android lifecycle tests pin it |
| Supply chain (new dev dependency) | Tampering | hash-locked, `--require-hashes`, legitimacy audit above, dev-only (not in `requirements.lock`) |

## Project Constraints (from CLAUDE.md / AGENTS.md)

No `./CLAUDE.md` exists in the project root (`ls` shows `AGENTS.md`; `config.json` points `claude_md_path` at `./.claude/CLAUDE.md`, not present). Actionable directives taken from `AGENTS.md`:
- Code, comments and messages in **Portuguese**; accents in prose, none in identifiers (`versao`, `descricao`).
- Python 3.12 venv; **system python fails** with SQLite 3.45 — run `cd backend && /tmp/fcvenv12/bin/python -m pytest …`; ruff at `/tmp/fcvenv12/bin/ruff` with `backend/ruff.toml` (`select = ["E4", "E7", "E9", "F"]`, `extend-select = ["PLC0415"]`, `"!app/main.py" = ["PLC0415"]`): **no imports inside functions in `app/main.py`**, imports at top elsewhere unless deliberate; specific `# noqa: <code>` only; tests' late imports carry `# noqa: E402`.
- Locks: `uv pip compile --universal --python-version 3.12 --generate-hashes`; CI installs with `pip install --require-hashes -r requirements-dev.lock` and fails if the lock is stale (diff ignoring lines starting with `#`).
- Inside `backend/app/` use relative imports; tests use absolute `from app import …`, `from .conftest import …`, `from tests.test_desktop_boot import …`.
- Test style: flat `tests/test_<assunto>.py`, module docstring first, descriptive Portuguese snake_case names, section dividers `# ---------- … ----------`, no classes.
- Never log secrets/tokens; desktop/Android secrets travel via stdin and are asserted absent from output/`os.environ` in the boot tests.
- No public API contract change; migrations additive only (none needed here); `CHANGELOG.md` only for user-visible behaviour (this phase has none — at most an "Interno" note).
- Line endings LF.

## Sources

### Primary (HIGH confidence)
- Code read and executed this session: `backend/app/{main,auth,cripto,db,desktop,android,desktop_guard,util,lembretes,setup_user}.py`, `backend/app/routers/{categorias,compromissos,contas_bancarias,contas_fixas,entradas,lote,metas,regras,transferencias,variaveis,push}.py`, `backend/tests/{conftest,test_desktop_boot,test_desktop_modo,test_android_boot,test_cripto,test_concorrencia}.py`, `backend/ruff.toml`, `backend/requirements-dev.{txt,lock}`, `.github/workflows/testes.yml`, `deploy/{fincontrol.service,deploy.sh,README.md}`, `.planning/{REQUIREMENTS,STATE,config}`, `.planning/codebase/{TESTING,…}`, `AGENTS.md`.
- Spike scripts (kept in `/tmp`, not committed): `spike_import.py`, `spike_routes{,2,3}.py`, `spike_reg.py`, `spike_cols.py`, `spike_lazy.py`, `spike_desktop_spy.py`, `proto_app.py`; temp pytest spy file (deleted).
- Installed library source: `fastapi/routing.py` (`_IncludedRouter`, `iter_route_contexts`, `RouteContext`), `starlette/applications.py` (`Starlette.__call__`), `uvicorn/server.py` (`startup` order).
- PyPI JSON / provenance / pypistats for `pytest-randomly`; GitHub API for `pytest-dev/pytest-randomly`; `CHANGELOG.rst` (5.0.0, 5.1.0).

### Secondary (MEDIUM confidence)
- `gsd-tools query package-legitimacy check --ecosystem pypi pytest-randomly` → SUS (`unknown-downloads`, `no-repository`) — signals contradicted by direct registry/GitHub evidence above.

### Tertiary (LOW confidence)
- None.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — locked versions read from the venv; plugin legitimacy checked on three independent sources, lock diff reproduced with the CI uv version.
- Architecture: HIGH for the boot seam and lazy-guard (Starlette/uvicorn source read + spikes); MEDIUM for the exact module layout (discretion) and PyInstaller inclusion (A2).
- Pitfalls: HIGH — each pitfall was observed (vacuous route scan, seed-hiding `-q`, order failures reproduced across seeds, 4 routes needing bodies).

**Research date:** 2026-12-20
**Valid until:** 2027-01-19 (30 days; re-check FastAPI minor bump and `iter_route_contexts` before then)
