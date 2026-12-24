---
phase: 02-rede-de-testes
plan: 01
subsystem: testing
tags: [vitest, jsdom, react, main-boot, login]
requires:
  - phase: 01
    provides: CI de testes verde (PR #106)
provides:
  - frontend/src/main.test.tsx com os 11 testes de boot e resume do main.tsx
  - Login.test.tsx só com os 6 testes do componente Login
affects: [fase 3 (boot), fase 4 (boot)]
actuals:
  tokens: 6200
  tasks: 2
  commits: 2  # commits do 02-01 (git log --grep '(02-01)'); o checkout é compartilhado com o executor do 02-05, então rev-list ..HEAD contaria commits alheios
plan_head_before: 1b2c2d772fc422edb4b43de8fb19ba3142e5813e  # pai do primeiro commit do 02-01
plan_head_after: bd09776
tech-stack:
  added: []
  patterns: ["import dinâmico após vi.resetModules() dentro de act() no arquivo ao lado do módulo testado"]
key-files:
  created: [frontend/src/main.test.tsx]
  modified: [frontend/src/pages/Login.test.tsx]
key-decisions:
  - "Fixtures MARCA, emPlataforma e capturarNavegacao ficam duplicadas nos dois arquivos, com comentário apontando a outra cópia (fixtures inline por arquivo)."
patterns-established:
  - "Teste do boot vive em src/main.test.tsx; falha de boot não aparece mais como falha do Login."
requirements-completed: [TEST-01]
status: complete
---

# Phase 2 Plan 01: Boot e resume do main.tsx em main.test.tsx Summary

Os 11 testes de boot (3 plataformas x 3 casos) e de resume do `main.tsx` foram movidos, com os mesmos títulos, para `frontend/src/main.test.tsx`; `Login.test.tsx` ficou com 6 testes e sem nenhum mock de sessão, servidor, biometria, backend local, estado offline, estado ou App.

## Tarefas

| Tarefa | Commit | Resultado |
| ------ | ------ | --------- |
| 1 (tracer) Criar `main.test.tsx` | 7af5fd0 | 11/11 verdes sozinho; eslint `--max-warnings 0` limpo |
| 2 Encolher `Login.test.tsx` | bd09776 | 17 no total (11 + 6), 17 títulos distintos, nenhum `boot`/`resume` no Login |

## Verificação executada

- `npx vitest run src/main.test.tsx src/pages/Login.test.tsx` -> 17 passando (11 + 6), via jq exatamente como no plano.
- `npx eslint src/main.test.tsx src/pages/Login.test.tsx --max-warnings 0` e `npx tsc --noEmit` limpos.
- Sanidade de mutação: em `main.tsx` linha 149 (boot local) neguei `temSessao() && await biometriaDisponivel()`. Resultado: 6 testes de `main.test.tsx` ficaram vermelhos (tranca/"Entrar com senha" em desktop e android, e os 2 de resume); `Login.test.tsx` continuou 6/6 verde. Revertido com `git checkout -- frontend/src/main.tsx`; `git diff --name-only 76f1ae4 -- frontend/src` (excluindo `*.test.*`) vazio.

## Deviations from Plan

None - plano executado como escrito. Dois detalhes menores: `isNativo` foi removido do mock de `../plataforma` em `Login.test.tsx` (nenhum teste restante o usa; o original real é mantido pelo spread), e o mock de `../api` do `main.test.tsx` tem só `sincronizar`, como previsto.

## Findings

- Nenhum código de produção alterado. A mutação só inverteu o ramo do boot local (linha 149); o ramo do servidor (linha 187) não foi mutado, mas os testes de `servidor` cobrem o mesmo contrato de trancar.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: frontend/src/main.test.tsx
- FOUND: frontend/src/pages/Login.test.tsx
- FOUND commits: 7af5fd0, bd09776
