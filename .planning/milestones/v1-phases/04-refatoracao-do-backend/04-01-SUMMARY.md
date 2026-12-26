---
phase: 04-refatoracao-do-backend
plan: 01
subsystem: api
tags: [fastapi, sqlite, patch, sql-injection-guard, allow-list]
requires:
  - phase: 03
    provides: If-Match / conferir_versao nos PATCH
provides:
  - "ColunaNaoPermitida e montar_set(campos, permitidas) em util.py"
  - "PATCH de categorias, compromissos, metas e itens de meta montando o SET só pelo helper (recusa em vez de filtrar)"
  - "test_patch_colunas.py: contrato do helper, injeção por sítio e igualdade das listas com o schema"
affects: [04-04]
status: complete
commits: 2
plan_head_before: bfa3289b710a12448a38d2e6d431b17c9717451e
plan_head_after: c838b8e
actuals:
  tokens: 9000
  tasks: 2
  commits: 2
tech-stack:
  added: []
  patterns: ["lista fechada por tabela + montar_set que levanta ColunaNaoPermitida"]
key-files:
  created: [backend/tests/test_patch_colunas.py]
  modified: [backend/app/util.py, backend/app/routers/categorias.py, backend/app/routers/compromissos.py, backend/app/routers/metas.py]
key-decisions:
  - "montar_set recusa chave extra (ColunaNaoPermitida, 500 em voz alta) em vez de ignorar; o 400 'Nada para atualizar' roda antes do helper"
  - "metas.py ganha COLUNAS_EDITAVEIS_META; COLUNAS_EDITAVEIS continua sendo a dos itens"
completed: 2026-12-20
requirements-completed: [DEBT-03]
---

# Phase 4 Plan 01: montar_set + primeiros sítios Summary

Helper único de PATCH seguro (`montar_set` + `ColunaNaoPermitida`) ligado a 4 PATCH (categorias, compromissos, meta, item de meta), com teste de injeção da coluna real `versao` por sítio.

## Tasks

| Task | Commit | O quê |
| ---- | ------ | ----- |
| 1 (tracer) | f95c9a8 | `montar_set`/`ColunaNaoPermitida`, `COLUNAS_EDITAVEIS` de categorias, testes do helper e injeção de ponta a ponta |
| 2 | c838b8e | compromissos, meta e item de meta trocam o filtro silencioso/`join` pelo helper; testes de injeção e igualdade com `PRAGMA table_info` |

## Verification run

- `pytest tests/test_patch_colunas.py tests/test_cor_categoria.py tests/test_concorrencia.py` → 46 passed (após Task 1).
- `pytest tests/test_patch_colunas.py test_compromissos test_compromissos_integracao test_metas_itens test_concorrencia test_ia_versao` → 85 passed.
- Suíte completa do backend (árvore compartilhada, após os dois commits): 867 passed, 1 skipped. `ruff check app tests/test_patch_colunas.py` limpo.
- Mutação: trocar `montar_set` por `join` (categorias) e reintroduzir o filtro/`join` (compromissos, meta, item) faz os 4 testes de injeção falharem com `DID NOT RAISE ColunaNaoPermitida`; arquivos restaurados.
- Acceptance greps: `if c in COLUNAS_EDITAVEIS` = 0 em compromissos.py e metas.py; `montar_set` ≥ 2/3 nos routers.

## Deviations from Plan

**1. [Rule 3 - Blocking, coordenação] Edição de compromissos.py revertida por irmão** — o plano 04-02 rodou `git checkout -- backend/app/routers/compromissos.py` durante sua mutação, descartando minha edição não commitada; refiz a edição, reverifiquei e commitei. Sem efeito no resultado.

**2. Nota sobre `commits:`** — a árvore é compartilhada; `plan_head_before` é o HEAD no meu primeiro commit e o intervalo contém commits dos planos 04-02/04-03. A contagem `2` são só os meus commits (filtrados por arquivo).

**3. Ruff do repositório inteiro** — durante a execução `ruff check .` falhou por F401 em `tests/test_if_match_rotas.py` (arquivo do plano 04-02, em edição). Fora do meu escopo; no fim, `ruff check` em `app` e no meu teste está limpo (e o `ruff check .` do wave join cabe ao orquestrador).

## Known Stubs

Nenhum.

## Threat Flags

Nenhum. T-04-01/T-04-02 mitigados nos 4 sítios; os outros 6 sítios ficam para 04-04.

## Self-Check: PASSED

- backend/tests/test_patch_colunas.py, util.py com `montar_set`: presentes.
- Commits f95c9a8 e c838b8e: ancestrais de HEAD.
