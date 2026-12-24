---
phase: 04-refatoracao-do-backend
plan: 02
subsystem: testing
tags: [fastapi, pytest, if-match, optimistic-concurrency, route-scan]
requires:
  - phase: 02
    provides: conferir_versao / TABELAS_VERSIONADAS (If-Match opcional em runtime)
provides:
  - Teste closed-world que varre as rotas reais e reprova rota mutável de linha versionada sem If-Match
  - Registro explícito rota->tabela (26 rotas) e exceções classificadas (24) com motivo
  - Espião em conferir_versao provando que cada handler registrado confere a versão (409)
  - Backlog da fase 4 em TAREFAS_PENDENTES.md
affects: [rotas novas de linha versionada, endurecimento de IA/lote, If-Match 428]
actuals:
  tokens: 9500
  tasks: 3
  commits: 3
plan_head_before: dd166c5c6756d4e968fe8a7305324ce83b76de46
plan_head_after: eaf4f2277a96551d3ed616873e853c85ebdaca4e
tech-stack:
  added: []
  patterns:
    - "Varredura com fastapi.routing.iter_route_contexts (FastAPI 0.165 não achata app.routes)"
    - "Verificador puro devolvendo lista de problemas + controles negativos com app sintético"
key-files:
  created: [backend/tests/test_if_match_rotas.py]
  modified: [TAREFAS_PENDENTES.md]
key-decisions:
  - "Exceções sem If-Match ficam documentadas no teste por categoria (tabela_nao_versionada, sem_escrita_versionada, filho_criado, ia_adiado, lote_versao_no_corpo), não inferidas"
  - "A checagem de entrada obsoleta usa TODAS as rotas do app (não só as mutáveis), pois categorizar-lote e lote são POST de coleção listados à mão"
  - "Nenhum código de produção alterado; If-Match segue opcional em runtime"
requirements-completed: [DEBT-04, TEST-05]
status: complete
---

# Phase 4 Plan 02: Varredura If-Match das rotas Summary

**Varredura closed-world sobre `iter_route_contexts(app.routes)` com registro explícito de 26 rotas, 22 exceções classificadas, espião em `conferir_versao` (26 casos) e controles negativos com app sintético — sem tocar código de produção.**

## Accomplishments

- Task 1 (tracer): varredura achatada com sanidade anti-vacuidade (>60 rotas de API; `PATCH /api/compromissos/{compromisso_id}` e `DELETE /api/orcamentos/{categoria_id}` presentes) e uma rota provada de ponta a ponta (header declarado + espião + 409). Mutação (chamada de `conferir_versao` comentada no PATCH de compromissos) reprovou o teste (404 != 409).
- Task 2: `REGISTRO` (26 rotas — a varredura real bateu exatamente com o conjunto da RESEARCH), `EXCECOES` (22 rotas), `SEM_ROTA_MUTAVEL={"metas_aportes"}`, `verificar()` puro e teste do app real `== []`; espião parametrizado nas 26 rotas (corpos válidos para as 4 que dariam 422; orçamento usa uma categoria `variavel` real e confere `coluna_id="categoria_id"`).
- Task 3: 7 controles negativos (sem header, não classificada, obsoleta em REGISTRO e em EXCECOES, tabela fora de TABELAS_VERSIONADAS, exceção citando tabela que virou versionada, tabela versionada sem cobertura) + caso limpo `== []`; seção "fase 4" em `TAREFAS_PENDENTES.md` (IA-VERSAO, IF-MATCH-428, FASE2-ACHADOS, ROTAS-COLECAO).

## Verification run

- `pytest tests/test_if_match_rotas.py tests/test_concorrencia.py -q` → 53 passed (venv `/tmp/fcvenv12`).
- `pytest tests/test_if_match_rotas.py -q` com pytest-randomly (`/tmp/fcvenv12r`) → 37 passed.
- `ruff check tests/test_if_match_rotas.py` → limpo.
- `pytest ... -k espiao --collect-only` → 26 casos.
- Mutações (feitas em CÓPIA do backend em /tmp, descartada): (1) remover o parâmetro `if_match` do DELETE de compromissos → `verificar` acusa "sem If-Match" e o espião reprova; (2) comentar só a chamada `conferir_versao` do DELETE de compromissos mantendo o parâmetro → o espião reprova (404 em vez de 409).
- Suíte completa NÃO rodada (cabe ao join da onda).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Obsolescência de EXCECOES contra o conjunto completo de rotas**
- **Found during:** Task 2
- **Issue:** `POST /api/ia/categorizar-lote` e `POST /api/lote` (POST de coleção, sem `{}`) não são "mutáveis" pela definição, mas o plano manda listá-las em EXCECOES; checar obsolescência só contra as mutáveis as acusaria falsamente.
- **Fix:** a checagem de "entrada obsoleta" compara com todas as rotas do app.
- **Files modified:** backend/tests/test_if_match_rotas.py

**2. [Incidente de coordenação] Reversão de edição não commitada do Plan 04-01**
- Ao reverter a mutação de verificação com `git checkout -- backend/app/routers/compromissos.py`, o arquivo já continha edição não commitada do Plan 04-01 (arquivo estava ` M` por outro executor), que foi descartada. Avisei `Phase4Plan01Executor` imediatamente; as mutações seguintes foram feitas numa cópia em /tmp. O orquestrador deve conferir que o 04-01 refez a mudança em `compromissos.py`.

Nenhuma outra deviação; exceções: `extrair`/`insights` entraram como `tabela_nao_versionada` (anexos / insights_cache), pois gravam em tabela não versionada, e `extrair-itens`, `planejar-meta`, `plano-compromisso` como `sem_escrita_versionada` (tabela None) — leitura confirmada nos handlers.

## Known Stubs

None.

## Threat Flags

None — nenhum código de produção, endpoint ou schema alterado.

## Notes

- `commits: 3` conta os commits deste plano (bfa3289, eb5af6d, eaf4f22); o intervalo `plan_head_before..plan_head_after` inclui commits de planos irmãos na mesma árvore compartilhada.

## Self-Check: PASSED

- backend/tests/test_if_match_rotas.py e TAREFAS_PENDENTES.md existem; commits bfa3289, eb5af6d, eaf4f22 presentes no histórico.
