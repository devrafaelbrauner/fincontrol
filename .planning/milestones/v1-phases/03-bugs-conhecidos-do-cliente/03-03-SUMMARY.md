---
phase: 03-bugs-conhecidos-do-cliente
plan: 03
subsystem: ui
tags: [react, offline, indexeddb, a11y, vitest]
requires:
  - phase: 03-bugs-conhecidos-do-cliente
    provides: "status `permanente` da fila offline (já existente em fila.ts)"
provides:
  - "EstadoOffline.recusadas (contagem de itens permanente)"
  - "Bloco de recusadas na OfflineBar com Descartar em duas etapas, foco e toast"
  - "Suíte OfflineBar.test.tsx (17 testes)"
affects: [03-02]
status: complete
commits: 2
plan_head_before: bd8ca587d1305695394231c2816f47e8116274a3
plan_head_after: 8f52fe8
actuals:
  tokens: 14000
  tasks: 2
  commits: 2  # só os commits deste plano; o checkout era compartilhado com 03-01 e 03-04
tech-stack:
  added: []
  patterns:
    - "Pedido de foco em ref consumido por useEffect após o render (foco acompanha a troca de DOM)"
    - "Efeito de carga [estado] com flag de cancelamento (vivo) para evitar lista obsoleta"
key-files:
  created:
    - frontend/src/components/OfflineBar.test.tsx
  modified:
    - frontend/src/offline/estadoOffline.ts
    - frontend/src/components/OfflineBar.tsx
    - frontend/src/app.css
key-decisions:
  - "Só `Descartar` (sem `Tentar de novo`), confirmação inline, feedback por Toast (UI-SPEC)"
  - "Sucesso remove o item da lista local de imediato, para o foco ir ao primeiro Descartar restante sem esperar a recarga da fila"
requirements-completed: [BUG-02]
---

# Phase 3 Plan 03: BUG-02 UI (recusadas na OfflineBar) Summary

Itens `permanente` da fila agora aparecem na OfflineBar com método, caminho e o erro do servidor, e o dono pode descartá-los com confirmação inline (foco em Cancelar, Esc cancela, falha mantém o item).

## Accomplishments

- `estadoOffline.recusadas`: conta só `permanente`; `pendentes` e `conflitos` inalterados; inicial 0.
- Barra aparece só com recusadas; bloco depois dos conflitos, título singular/plural síncrono, erro vazio vira `sem detalhe da recusa`, erro > 280 vira 280 + `…` com `title` completo; texto sempre via React.
- `Descartar` → `Descartar esta alteração? Ela não será enviada.` → `Sim, descartar` / `Cancelar`; um item por vez; em andamento `disabled` + `aria-busy` + `Descartando…`; sucesso atualiza contadores, dispara `fincontrol:atualizar` e toast; falha dá toast de erro e o item fica.
- CSS do UI-SPEC (`.offline-erro`, `.offline-recusadas ul` 40vh, `.offline-confirma`, alvo de toque 44px em `pointer: coarse`), sem cor nova.

## Task Commits

1. Task 1 (tracer): `0b3231c` feat(03-03): mostrar itens recusados (permanente) na OfflineBar
2. Task 2: `8f52fe8` feat(03-03): descartar item recusado com confirmação inline

## Verification

- `npx vitest run src/components/OfflineBar.test.tsx` 17/17 (8 em "descartar item recusado", 9 em "itens recusados"); jq dos dois planos passou.
- `npx vitest run src/components src/sessaoOffline.test.ts`: 87/87; `src/offline`: 35/35 no momento da execução (arquivos do 03-01 não rodados por mim além desse sweep).
- `npx tsc --noEmit` e `npx eslint src/components src/offline --max-warnings 0` limpos.
- Guarda: sem `window.confirm`, `Tentar de novo`, `dangerouslySetInnerHTML` em OfflineBar.tsx; `.offline-recusadas` e `pointer: coarse` presentes em app.css.

## Deviations from Plan

None - plano executado como escrito. Observações: os testes de Task 1 foram vistos vermelhos (7/8) antes da implementação; os de Task 2 foram escritos junto da implementação e rodados verdes na primeira execução completa (a primeira rodada acusou 2 corridas de teste, `getByRole` antes da carga da lista, corrigidas com `findByRole`). `Promise.withResolvers` não existe na lib do tsc do projeto; o teste usa o construtor com executor.

## Known Stubs

None.

## Threat Flags

None. T-03-09..T-03-12 mitigados conforme o plano (texto React, confirmação com foco em Cancelar, try/catch com toast, efeito com flag de cancelamento).

## Self-Check: PASSED

- FOUND: frontend/src/components/OfflineBar.test.tsx
- FOUND commits: 0b3231c, 8f52fe8
