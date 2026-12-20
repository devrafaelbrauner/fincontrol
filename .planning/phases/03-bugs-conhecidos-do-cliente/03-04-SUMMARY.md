---
phase: 03-bugs-conhecidos-do-cliente
plan: 04
subsystem: ui
tags: [react, vitest, dashboard, hero]
requires: []
provides:
  - "Hero da Visão geral neutro (rótulo, cor, parágrafo) quando entradas, fixas e variáveis são todas R$ 0,00"
  - "Testes que fixam o texto do estado zerado e protegem os casos parciais"
affects: [frontend/src/pages/Dashboard.tsx]
actuals:
  tokens: 2900
  tasks: 2
  # Medido por hash: 5428817 e bd8ca58. O ledger (base 7ac4615) conta 3 porque o
  # commit 61f02c4 do plano 03-01 foi intercalado na mesma árvore compartilhada.
  commits: 2
plan_head_before: 7ac461548655fde48dc02c1eb0cdd19392375663
plan_head_after: bd8ca58
tech-stack:
  added: []
  patterns: ["ramo local `zerado` derivado dos três valores, sem componente novo"]
key-files:
  created: []
  modified:
    - frontend/src/pages/Dashboard.tsx
    - frontend/src/pages/Dashboard.test.tsx
key-decisions:
  - "A condição `zerado` olha entradas, fixas e variáveis; nunca saldo_cents === 0 (entradas = despesas > 0 continua 'Economia mensal')"
  - "Chip de variação e demais cartões ficam intactos"
requirements-completed: [BUG-03]
coverage:
  - id: D1
    description: "Com tudo zerado o hero mostra 'Saldo do mês', R$ 0,00 em var(--content), parágrafo neutro e sem FioDoMes"
    requirement: BUG-03
    verification:
      - kind: unit
        ref: "frontend/src/pages/Dashboard.test.tsx#entradas, fixas e variáveis em zero: hero neutro, sem afirmar economia nem vermelho"
        status: pass
    human_judgment: false
  - id: D2
    description: "Casos parciais (só entradas, sem entradas com variáveis, saldo 0 com movimento) e chip de variação inalterados"
    requirement: BUG-03
    verification:
      - kind: unit
        ref: "frontend/src/pages/Dashboard.test.tsx#regressão (3 testes) e chip de variação"
        status: pass
    human_judgment: false
duration: 10min
completed: 2026-12-20
status: complete
---

# Phase 3 Plan 04: Visão geral zerada Summary

**Hero da Visão geral com ramo `zerado` (três valores em 0): rótulo `Saldo do mês`, cor neutra, parágrafo literal sem economia/vermelho e sem FioDoMes; casos parciais protegidos por testes de regressão.**

## Accomplishments

- Task 1 (tracer, commit `5428817`): cinco testes em `describe("Dashboard: mês zerado (BUG-03)")`. Os três de regressão passaram no código antigo; o estado zerado e o do chip falharam por asserção, prova de vermelho: `AssertionError: expected 'Economia mensal' to be 'Saldo do mês'`. O comentário de "re-pin" foi removido.
- Task 2 (commit `bd8ca58`): `const zerado = entradas_cents === 0 && fixas_cents === 0 && variaveis_cents === 0` em `Dashboard.tsx`; controla eyebrow, cor do `.hero-valor`, parágrafo `.leitura` e a omissão do `FioDoMes`.

## Verification run

- `npx vitest run src/pages/Dashboard.test.tsx`: 15/15 passam (jq do plano: true).
- `npx eslint src/pages --max-warnings 0`: limpo.
- `npx tsc --noEmit`: limpo.
- grep da condição dos três valores em `Dashboard.tsx`: 1 ocorrência.

## Deviations from Plan

None - plan executed exactly as written. Os testes novos ficaram aninhados no `describe` externo `Dashboard (Visão geral)` (o título completo contém "BUG-03" e "regressão", então os filtros jq do plano se aplicam).

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- `frontend/src/pages/Dashboard.tsx`, `frontend/src/pages/Dashboard.test.tsx`: FOUND
- Commits `5428817`, `bd8ca58`: FOUND em HEAD
