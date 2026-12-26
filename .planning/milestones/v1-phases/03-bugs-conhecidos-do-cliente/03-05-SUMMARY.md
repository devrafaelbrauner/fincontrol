---
phase: 03-bugs-conhecidos-do-cliente
plan: 05
subsystem: offline
tags: [offline, indexeddb, web-locks, vitest, gap-closure]
requires: []
provides:
  - "Drain da fila offline serializado entre abas via Web Locks (`navigator.locks`, ifAvailable)"
affects: [frontend/src/api.ts, frontend/src/offline/travaEntreAbas.ts]
actuals:
  tokens: 5200
  tasks: 1
  commits: 1
plan_head_before: 4f69d91
plan_head_after: 526ebb1
key-files:
  created:
    - frontend/src/offline/travaEntreAbas.ts
    - frontend/src/offline/travaEntreAbas.test.ts
  modified:
    - frontend/src/api.ts
    - frontend/src/api.test.ts
    - CHANGELOG.md
key-decisions:
  - "A aba que não pega a trava devolve `RESULTADO_OUTRA_ABA` (neutro, congelado) sem ler a fila; `sincronizar()` o reconhece por identidade e não chama `agendarRetry` (não cancela o timer de Retry-After por um drain que não ocorreu)"
  - "A fila é lida DENTRO da trava (`drenarFila` roda no callback), então a aba que pega a trava depois já vê a fila drenada"
  - "Sem `navigator.locks` (jsdom, WebView antigo) nada muda: sem trava"
  - "Gerente injetável (`GerenteDeTravas`) para teste; single-flight e `naoAntesDe`/`agendarRetry` intactos"
requirements-completed: [BUG-01, BUG-02]
status: complete
completed: 2026-12-20
---

# Phase 3 Plan 05: Trava entre abas no drain da fila Summary

**O replay da fila offline passa por `navigator.locks.request(..., {ifAvailable: true})`: duas abas com a mesma fila no IndexedDB enviam cada escrita uma vez só.**

## Gap

Um teste automatizado com duas abas em Chromium real (offline, mesma fila IndexedDB) mostrou que, ao voltar a conexão, as duas abas recebiam o evento `online` (`main.tsx`) e drenavam a fila: cada item era POSTado duas vezes no servidor. O single-flight `sincronizacaoEmVoo` de `sincronizar()` é por aba e não cobre isso. Atinge BUG-01 (fila confiável: nenhuma escrita duplicada) e BUG-02 (replay/Retry-After).

## Fix

- `frontend/src/offline/travaEntreAbas.ts`: `drenarEntreAbas(drenar, gerente?)`. Com trava livre, executa `drenar()` (que lê a fila e envia) e solta a trava ao resolver ou rejeitar. Com trava ocupada (`ifAvailable` entrega `null`) devolve `RESULTADO_OUTRA_ABA` (todos os contadores 0, `parouPorRede`/`precisaLogin` false, sem `retryAfterMs`) sem tocar a fila nem marcar erro. Sem `navigator.locks`, chama `drenar()` direto.
- `api.ts` `sincronizar()`: `drenarFila(...)` embrulhado em `drenarEntreAbas`; `agendarRetry` só roda para drains reais.
- Aba que pulou não perde trabalho: a fila é compartilhada e quem tem a trava a drena; online, foreground, boot e o retry de 429 continuam disparando drains nesta aba (comentado no código).

## Evidence

- `travaEntreAbas.test.ts` (5 testes): duas abas simultâneas, uma fila e um LockManager falso com semântica `ifAvailable` → cada item enviado exatamente uma vez, fila vazia, aba que pulou recebe o neutro; a aba que pula não lê a fila e a seguinte encontra a fila vazia; trava liberada após drain que lança; fallback sem gerente; 429 repassado com `retryAfterMs`. `api.test.ts`: `sincronizar()` com trava ocupada → neutro, sem fetch, item continua `pendente`, nenhum timer; trava livre → drena.
- Mutation check: cópia do arquivo em `/tmp`, `if (!gerente) return drenar();` trocado por `if (true) return drenar();` (sem trava): 2 testes falharam (`expected [ Array(6) ] to deeply equal [ Array(3) ]` — itens enviados em dobro); arquivo restaurado por `cp` e `cmp` idêntico.
- `npx vitest run src/offline src/api.test.ts src/components src/sessaoOffline.test.ts`: 14 arquivos, 185 testes verdes. `npx vitest run`: 28 arquivos, 338 testes verdes. `npm run lint` (eslint, 0 warnings) e `npx tsc --noEmit`: limpos.
- Rerodar o teste de duas abas em Chromium real fica com o orquestrador (não executado aqui).

## Deviations from Plan

None — gap-closure fix executed as specified.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Arquivos criados presentes; commit `526ebb1` existe.
