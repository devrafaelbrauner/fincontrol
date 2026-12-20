---
phase: 01-higiene-de-planejamento-e-gates-de-qualidade
plan: 02
subsystem: testing
tags: [ruff, ci, python, lint, lockfile]

requires: []
provides:
  - "ruff==0.17.7 fixado em requirements-dev.txt/.lock (com hashes); produção intacta"
  - "backend/ruff.toml explícita (E4,E7,E9,F; PLC0415 só em app/main.py; py312)"
  - "Passo `ruff` no job `backend` de testes.yml (gate de CI)"
  - "app/main.py sem imports dentro de função, com guarda permanente"
affects: [01-03, fase-04-divida-main]

actuals:
  tokens: 9000
  tasks: 4
  commits: 3
plan_head_before: 3e7ce3880bd6a4d20bfc877676a8054c8c4baa88
plan_head_after: 2e0de7a3b9cfabe717d7ca1868a86b54ca32547b

tech-stack:
  added: [ruff==0.17.7 (dev only)]
  patterns: ["lint explícito (select/ignore justificados) em vez de defaults do ruff", "regra por arquivo via per-file-ignores negado (!app/main.py)"]

key-files:
  created: [backend/ruff.toml]
  modified:
    - backend/requirements-dev.txt
    - backend/requirements-dev.lock
    - backend/app/main.py
    - backend/app/routers/contas_bancarias.py
    - backend/tests/test_versao.py
    - backend/tests/test_contas_estrutura.py
    - backend/tests/test_regras_api.py
    - backend/tests/test_contas_bancarias.py
    - backend/tests/test_webauthn.py
    - .github/workflows/testes.yml
    - deploy/README.md
    - AGENTS.md

key-decisions:
  - "ruff==0.17.7 com pin exato (checkpoint de legitimidade aprovado pelo usuário: PyPI astral-sh/ruff, não yanked, publicado em 2026-12-10, sem dependências)"
  - "ignore = E741,E731 (só estilo); sem I (isort) e sem ruff format"
  - "PLC0415 restrito a app/main.py; nos demais módulos o import tardio é deliberado"
  - "Textos passam de Python 3.11+ para 3.12+ (lembretes.py usa f-string PEP 701)"

patterns-established:
  - "Gate de lint nasce verde: config explícita + correções no mesmo plano antes de ligar o passo na CI"

requirements-completed: [DEBT-05, DEBT-06]

duration: 15min
completed: 2026-12-19
status: complete
---

# Phase 1 Plan 02: ruff como gate de CI no backend Summary

**`ruff==0.17.7` fixado com hashes, `ruff.toml` explícita (E4,E7,E9,F + PLC0415 só em `app/main.py`), 7 achados reais corrigidos, imports de `main.py` no topo e passo `ruff` ligado no job `backend` do `Testes`.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 4 (1 checkpoint já resolvido, 1 tracer, 2 auto)
- **Files modified:** 13 (12 editados + `ruff.toml` novo)

## Accomplishments
- `ruff check .` em `backend/` sai 0 com a config explícita; PLC0415 comprovado ativo em `app/main.py` e inativo em outro módulo (prova por stdin).
- Lock em dia: o mesmo teste do passo "Locks em dia" da CI (uv 0.13.10) não gera diff; o diff do lock é só o bloco `ruff==0.17.7` com 18 hashes, cabeçalho original preservado. `requirements.txt`/`requirements.lock` intactos.
- `main.py`: `JSONResponse` (handlers 429 e 409) e `lembretes` (lifespan) subiram ao topo; nenhum outro trecho tocado.
- CI: passo `ruff` (`ruff check . --output-format=github`) entre a instalação do lock com hash e o `pytest`; nenhum job renomeado, sem actions novas.
- Docs: "Python 3.11+" → "3.12+" em `deploy/README.md` e `AGENTS.md`; item de lint do backend reescrito.

## Task Commits

1. **Task 1: checkpoint de legitimidade do ruff** - sem commit (resolvido pelo usuário: `approved` para ruff==0.17.7)
2. **Task 2: tracer ruff.toml + lock + imports de main.py** - `a78a13a` (feat)
3. **Task 3: achados F de app/ e testes de versão/URLs/desdobramento** - `c0ea3cf` (fix)
4. **Task 4: testes restantes, passo ruff na CI, textos** - `2e0de7a` (ci)

`commits: 3` conta só os commits deste plano. `git rev-list --count plan_head_before..HEAD` dá 4 porque o commit `4a2597f` do plano 01-01 (paralelo) entrou no intervalo.

## Files Created/Modified
- `backend/ruff.toml` - config explícita do ruff
- `backend/requirements-dev.txt` / `.lock` - pin e hashes do ruff
- `backend/app/main.py` - imports no topo
- `backend/app/routers/contas_bancarias.py` - remove `Field` não usado
- `backend/tests/test_versao.py`, `test_contas_estrutura.py`, `test_regras_api.py`, `test_contas_bancarias.py`, `test_webauthn.py` - 7 achados F corrigidos (incl. helper morto `_der_para_raw` removido)
- `.github/workflows/testes.yml` - passo `ruff`
- `deploy/README.md`, `AGENTS.md` - Python 3.12+ e lint do backend

## Decisions Made
Conforme o plano (ver `key-decisions`). A resolução do checkpoint da Task 1 foi dada pelo usuário antes da execução: `approved` para `ruff==0.17.7`.

## Deviations from Plan

None - plan executed exactly as written. Os 3 achados PLC0415 e os 7 achados F eram exatamente os previstos pela pesquisa; nenhum `# noqa` novo, nenhum `--fix`. Pequena escolha de posicionamento: `from . import lembretes` foi colocado no início do grupo de imports relativos de `main.py` (antes de `.auth`), em ordem alfabética.

## Issues Encountered
None.

## Verification run
- `ruff check .` (0.17.7) em `backend/`: All checks passed.
- `ruff check app/main.py` verde; prova por stdin: PLC0415 dispara em `app/main.py`, não em outro módulo.
- Lock em dia (recompilação em tmp com uv 0.13.10): sem diff.
- pytest: `test_limite_429`, `test_concorrencia`, `test_lembretes` (39 passed, 1 skipped); `test_versao`, `test_contas_estrutura`, `test_regras_api` (55 passed); `test_contas_bancarias`, `test_webauthn` (40 passed).
- `testes.yml`: ordem lock → `ruff` → `pytest` conferida e YAML parseia. Execução verde no GitHub fica para a confirmação do plano 01-03.

## User Setup Required
None.

## Known Stubs
None.

## Threat Flags
None.

## Next Phase Readiness
Gate de ruff pronto. O plano 01-03 ainda atualiza a parte de Node em `deploy/README.md` e confirma a primeira execução verde do `Testes` no GitHub.

## Self-Check: PASSED
- `backend/ruff.toml` existe; commits `a78a13a`, `c0ea3cf`, `2e0de7a` são ancestrais de HEAD.
