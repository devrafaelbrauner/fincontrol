---
phase: 04-refatoracao-do-backend
plan: 04
subsystem: api
tags: [fastapi, sqlite, patch, sql-injection-guard, allow-list, ast]
requires:
  - phase: 04-01
    provides: "montar_set + ColunaNaoPermitida em util.py"
provides:
  - "Os 6 sítios restantes de UPDATE ... SET (lote, contas_bancarias, contas_fixas, regras, transferencias, variaveis) montam o SET só por montar_set + lista fechada"
  - "COLUNAS_EDITAVEIS_POR_TABELA no lote (montar_set dentro do laço por tabela)"
  - "test_patch_colunas.py: injeção nos 10 sítios (lote = 2 tabelas), igualdade lista x schema x modelo (11 casos), guarda por AST contra SET interpolado sem helper"
affects: []
status: complete
commits: 3
plan_head_before: 24f2004
plan_head_after: 8b0d8e4
actuals:
  tokens: 14000
  tasks: 3
  commits: 3
tech-stack:
  added: []
  patterns: ["lista fechada por tabela + montar_set", "guarda AST sobre backend/app com contagem exata (não vacuosa)"]
key-files:
  created: []
  modified:
    - backend/app/routers/lote.py
    - backend/app/routers/contas_bancarias.py
    - backend/app/routers/contas_fixas.py
    - backend/app/routers/regras.py
    - backend/app/routers/transferencias.py
    - backend/app/routers/variaveis.py
    - backend/tests/test_patch_colunas.py
key-decisions:
  - "regras não tem coluna versao: o teste de injeção usa a coluna real criado_em"
  - "O fixture db do teste passou a limpar movimento e categorias patch-colunas-% também ao sair"
  - "A guarda por AST fixa em 10 o número de funções com SET interpolado: PATCH novo exige classificação consciente"
completed: 2026-12-20
requirements-completed: [DEBT-03]
---

# Phase 4 Plan 04: DEBT-03 completo (6 sítios restantes + guarda AST) Summary

Todo PATCH com `UPDATE ... SET {sets}` usa lista de colunas permitidas + `montar_set`; nenhum `f"{c} = ?" for c in campos` sobra fora de `util.py`, e uma guarda por AST reprova um novo SET interpolado sem o helper.

## Tasks

| Task | Commit | O quê |
| ---- | ------ | ----- |
| 1 (tracer) | fe9cfd5 | lote: `COLUNAS_EDITAVEIS_POR_TABELA`, `montar_set` dentro do `for tabela` |
| 2 | 9077d0e | contas_bancarias, contas_fixas, regras, transferencias, variaveis: `COLUNAS_EDITAVEIS` + `montar_set`; `nosemgrep` atualizado |
| 3 | 8b0d8e4 | testes: injeção x10 (+ lote misto 422, PATCH legítimo), esquema x11, guarda AST com controles sintéticos |

## Verificação executada

- `pytest tests/test_patch_colunas.py tests/test_lote.py`: 54 passed (venv12 e venv aleatório fcvenv12r).
- `ruff check .`: limpo.
- Suíte completa backend (com o trabalho do 04-05 já no checkout): 893 passed, 1 skipped.
- `grep 'f"{c} = ?" for c in' backend/app`: só `util.py:217`.
- Mutações (via cp para /tmp, arquivos já commitados, restaurados por cp): SET por join em `lote` + `variaveis` => 3 injeções (variaveis, lote x2) e a guarda AST falham; `forma_pagamento` na lista de `entradas` => caso de esquema [10] falha.

## Deviations from Plan

- Removi um `test_patch_legitimo_continua_funcionando` duplicado (o do 04-01 foi estendido com contas_bancarias, variaveis e lote) para evitar F811 do ruff. Sem efeito de contrato.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED
- fe9cfd5, 9077d0e, 8b0d8e4 presentes na história; arquivos modificados confirmados.
