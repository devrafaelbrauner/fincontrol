---
phase: 04-refatoracao-do-backend
plan: 06
subsystem: backend-tests
tags: [pytest-randomly, ordem-aleatoria, fixtures, desktop, ci, lock]
status: complete

requires:
  - phase: 04-05
    provides: inicializar() como fronteira de boot (o teste comportamental grava a ordem inicializar -> uvicorn.run)
provides:
  - "test_desktop_boot.py: fixture no_ar por funcao (um sidecar por teste)"
  - "test_desktop_modo.py: boot do desktop verificado por comportamento (sem inspect), cadastro com sidecar proprio, /abrir com varredura achatada"
  - "pytest-randomly 5.1.0 pinado com hash no lock de dev (so dev)"
  - "CI em tres passos: aleatorio (semente visivel), -p no:randomly, -k desktop"
affects: []

actuals:
  tokens: 20000
  tasks: 4
  commits: 3  # proprios; base medida em c4965e1 (HEAD no inicio da execucao; o ledger em .git nao foi criado antes do 1o commit)
plan_head_before: c4965e1
plan_head_after: 56cce5e6caa666a3e0e0b99e60c6cd03169fceef

tech-stack:
  added: ["pytest-randomly 5.1.0 (somente dev)"]
  patterns: ["filho com gravadores (reuso de tests.test_android_boot._filho) para afirmar ordem e ambiente do boot", "varredura de rotas achatada com iter_route_contexts e asserção de sanidade"]

key-files:
  created: []
  modified: [backend/tests/test_desktop_boot.py, backend/tests/test_desktop_modo.py, backend/requirements-dev.txt, backend/requirements-dev.lock, .github/workflows/testes.yml, AGENTS.md, .planning/codebase/ARCHITECTURE.md, backend/app/desktop_guard.py]

key-decisions:
  - "Checkpoint de legitimidade de pytest-randomly 5.1.0 APROVADO pelo usuario ('sim'): autor Adam Johnson, repo github.com/pytest-dev/pytest-randomly (org pytest-dev), publicado em 2026-11-08, requires_dist pytest>=8, Python>=3.11"
  - "Teste do boot reaproveita o helper _filho de test_android_boot.py em vez de duplicar o leitor com prazo"
  - "O filho mantem-se vivo com threading.Event().wait(); o EOF do stdin o encerra pelo _vigiar_stdin"

requirements-completed: [DEBT-02, TEST-05]

completed: 2026-12-20
---

# Phase 4 Plan 06: Suite independente de ordem Summary

**A suite do backend passa em ordem aleatoria (sementes 1-5), com `-p no:randomly` e com `-k desktop`: `no_ar` ficou por funcao, o teste de boot do desktop afirma comportamento (nao le codigo-fonte) e `pytest-randomly==5.1.0` entrou no lock de dev com hashes, com a CI rodando os tres modos.**

## Tasks

| Task | Descricao | Commit |
|------|-----------|--------|
| 1 (tracer) | `no_ar` sem `scope="module"`; baseline com plugin: sementes 1, 2, 3 e 5 falhavam (3, 1, 4 e 2 falhas); depois 1-5 passam e a ordem de arquivo tambem | b2c9cfb |
| 2 (checkpoint) | Legitimidade de `pytest-randomly` aprovada pelo usuario (ver key-decisions) | - |
| 3 | `pytest-randomly>=5.0` em requirements-dev.txt; lock regenerado por `uv pip compile --universal --python-version 3.12 --generate-hashes` com o cabecalho de 8 linhas de comentario restaurado; CI: pytest sem `-q` + passo `-p no:randomly` + passo `-k desktop` | a9ed196 |
| 4 | Teste comportamental (`desktop.main()` num filho com `uvicorn.run` e `inicializar` trocados por gravadores), cadastro com sidecar proprio, `/abrir` com `iter_route_contexts` e sanidade, docs (AGENTS.md, ARCHITECTURE.md, docstring de `desktop_guard.py`) | 56cce5e |

## Diff do lock (conferido antes do commit)

So o plugin: `pytest-randomly==5.1.0` com os hashes `cdf8af20...ad58` e `fb9004e6...64d8`, mais as linhas `# via` (a entrada de `pytest` ganhou `# via -r requirements-dev.txt` / `# pytest-randomly`, porque o plugin depende dele). Nenhuma outra versao mudou; `backend/requirements.lock` (producao) sem diff. Gate da CI reproduzido (recompilar em pasta temporaria, diff ignorando `#`): sem diferencas.

## Verificacao executada

- Suite completa (904 passed, 1 skipped): sementes 1, 2, 3, 4, 5 com `/tmp/fcvenv12r`, e `-p no:randomly`.
- `-k desktop`: 118 passed nas sementes 1-4 (aleatorio) e em ordem de arquivo (`/tmp/fcvenv12`).
- `test_desktop_boot.py` (14) e `test_desktop_modo.py` (40) isolados passam; `test_android_boot.py` sementes 1 e 2: 36 passed.
- `ruff check .`: limpo. `grep -c inspect tests/test_desktop_modo.py` = 0; `scope="module"` em `test_desktop_modo.py` = 2 (`desktop_no_ar` e `jwt_desktop`, somente leitura); 0 em `test_desktop_boot.py`.
- Mutacao conferida e revertida (copia em /tmp, sem `git checkout`): mover `remover_segredos_do_ambiente()` para antes de `inicializar()` em `desktop.py` reprova `test_desktop_inicializa_antes_de_limpar_o_ambiente_e_sobe_sem_proxy_headers`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Cabecalho do lock com 8 linhas de comentario, nao 7**
- **Found during:** Task 3
- **Issue:** o plano manda restaurar 7 linhas; o cabecalho real tem 8 (a ultima e "Nao vale para requirements-android.txt..."). Com 7, o diff removia essa linha.
- **Fix:** restauradas as 8 linhas do `HEAD`; o diff passou a conter so o plugin.
- **Files modified:** backend/requirements-dev.lock
- **Commit:** a9ed196

**2. [Rule 2 - Docs] AGENTS.md ganhou menção ao plugin e a `inicializacao.py`**
- A secao de stack cita `pytest-randomly 5.1.0` e a tabela de componentes ganhou a linha "Boot boundary"; `AGENTS.md` nao e gerado por ferramenta de forma que impeça a edicao (so os blocos `GSD:` marcados, nenhum tocado).
- **Commit:** 56cce5e

**3. [Registro] `commits:` medido sem ledger em disco**
- O ledger `gsd-plan-head-before-04-06` nao existiu antes do 1o commit; a base e `c4965e1` (HEAD registrado no inicio), `git rev-list --count c4965e1..HEAD` = 3.

## Auth Gates

Nenhum. O checkpoint da Task 2 (legitimidade do pacote) foi resolvido pelo usuario antes da execucao.

## Known Stubs

Nenhum.

## Threat Flags

Nenhum: nenhuma superficie nova em runtime (so dependencia de dev com hash, testes e docs).

## Self-Check: PASSED

- Commits b2c9cfb, a9ed196, 56cce5e presentes no historico.
- Arquivos modificados existem; `requirements-dev.lock` contem `pytest-randomly==5.1.0`; `requirements.lock` nao.
