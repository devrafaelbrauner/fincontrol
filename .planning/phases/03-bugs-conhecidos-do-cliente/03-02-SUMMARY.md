---
phase: 03-bugs-conhecidos-do-cliente
plan: 02
subsystem: offline
tags: [fila, replay, 429, retry-after, timers]
requires:
  - phase: 03-01
    provides: fila com id gerado pela loja (marcarErro regrava pelo formato novo)
provides:
  - ramo 429 em drenarFila (item vira `erro`, drain para, `retryAfterMs`)
  - esperaDoRetryAfter (parse puro de Retry-After com clamp 1 s a 5 min, padrão 60 s)
  - RespostaFila.retryAfter e Resultado.retryAfterMs (campos opcionais)
  - sincronizar() com guarda `naoAntesDe` e um único timer de retry
  - _reiniciarSincronizacaoParaTeste
affects: [03-03]
actuals:
  tokens: 13000
  tasks: 2
  commits: 2   # git log --grep "(03-02)"; a árvore é compartilhada com planos irmãos
plan_head_before: f30ddd591a5ded181ce5dd6e430743bf5a34de26
plan_head_after: 10a052c
tech-stack:
  added: []
  patterns: ["guarda de prazo + UM setTimeout com cancelamento por closure", "parse puro de header não confiável com clamp"]
key-files:
  created: []
  modified:
    - frontend/src/offline/sincronizador.ts
    - frontend/src/offline/offline.test.ts
    - frontend/src/api.ts
    - frontend/src/api.test.ts
    - TAREFAS_PENDENTES.md
key-decisions:
  - "429 para o drain mas NÃO é falha de rede: parouPorRede false, definirOffline(true) nunca chamado; o rabo comum roda definirOffline(false)"
  - "O timer é a autoridade do prazo: ao disparar zera naoAntesDe antes de chamar sincronizar(), então um disparo adiantado não é recusado pelo próprio guarda"
  - "Handle do timer não é tipado: o cancelamento fica num closure (`cancelarRetry`), evitando `number` (DOM) vs `Timeout` (@types/node)"
requirements-completed: [BUG-02]
coverage:
  - id: D1
    description: "429 no replay marca erro (nunca permanente), para o drain, informa retryAfterMs e não marca offline"
    requirement: BUG-02
    verification:
      - kind: unit
        ref: "frontend/src/offline/offline.test.ts#replay: 429 e Retry-After (BUG-02)"
        status: pass
    human_judgment: false
  - id: D2
    description: "esperaDoRetryAfter: segundos, data HTTP, ausente/inválido = 60 s, clamp [1 s, 5 min]"
    requirement: BUG-02
    verification:
      - kind: unit
        ref: "frontend/src/offline/offline.test.ts#esperaDoRetryAfter"
        status: pass
    human_judgment: false
  - id: D3
    description: "sincronizar() lê o header, recusa disparos antes do prazo sem tocar o servidor, retoma sozinha e nunca acumula timers"
    requirement: BUG-02
    verification:
      - kind: unit
        ref: "frontend/src/api.test.ts#sincronizar: 429 e Retry-After (BUG-02)"
        status: pass
    human_judgment: false
duration: 20min
completed: 2026-12-20
status: complete
---

# Phase 3 Plan 02: 429 e Retry-After (BUG-02) Summary

**Um 429 durante a sincronização vira erro retentável: o item volta como `erro`, o drain para sem dizer "Sem conexão", e a nova tentativa só acontece depois do `Retry-After` (segundos ou data HTTP, clamp 1 s a 5 min, padrão 60 s), via guarda em `sincronizar()` e um único timer.**

## Prova de vermelho (antes de qualquer código de produção)

Task 1, `vitest -t "429"` contra o código antigo: 12 falhas, 1 passou (o teste "aparelho segue online", que é regressão e já valia).
- `AssertionError: expected { aplicados: +0, conflitos: +0, …(3) } to deeply equal { aplicados: +0, conflitos: +0, …(4) }` (item ficava `permanente`, sem `retryAfterMs`).
- `AssertionError: expected "vi.fn()" to be called 1 times, but got 3 times` (o drain não parava no 429).
- `AssertionError: expected undefined to be 60000`.
- 8 testes de parse: `TypeError: esperaDoRetryAfter is not a function`.

Task 2, com o hook de teste e a assinatura já presentes mas sem guarda nem timer: 4 falhas por asserção.
- `AssertionError: expected { aplicados: +0, conflitos: +0, …(4) } to match object { erros: 1, retryAfterMs: 30000, …(1) }` (o header não era lido).
- `AssertionError: expected { aplicados: 2, … } to match object { aplicados: 1, erros: +0 }` (o fetch rodava de novo antes do prazo).
- `AssertionError: expected +0 to be 1` (nenhum timer armado).
- `AssertionError: expected [ { method: 'POST', …(7) } ] to have a length of +0 but got 1` (sem retomada automática).

## O que foi feito

- **Task 1** (`ecde448`): `esperaDoRetryAfter` pura; ramo `status === 429` depois do `>= 500` e antes do 4xx genérico, com `break` (cai no rabo comum); os dois ramos finais idênticos viraram um só `else`; comentário de política atualizado.
- **Task 2** (`10a052c`): `executarDaFila` devolve `RespostaFila` com `retryAfter: res.headers.get("Retry-After")`; `sincronizar()` com guarda `naoAntesDe`, Resultado sintético dentro do prazo, `agendarRetry` (cancela o timer anterior, um `setTimeout`, nunca `setInterval`); item deferido do backend registrado em `TAREFAS_PENDENTES.md`.

## Deviations from Plan

None - plan executed as written. Um detalhe de implementação: o plano sugeria `ReturnType<typeof setTimeout>` para o handle; como o `tsc` do projeto vê o `setTimeout` do `@types/node` (`Timeout`) e o ambiente de teste é Node (sem `window`), o cancelamento foi guardado num closure (`cancelarRetry`), sem tipar o handle.

## Verificação executada

- `npx vitest run src/api.test.ts src/offline src/components/AvisoSair.test.tsx src/sessaoOffline.test.ts`: 0 falhas; 13 testes "429 e Retry-After" (offline) e 5 "sincronizar: 429 e Retry-After" (api) passando.
- `npx tsc --noEmit`: limpo.
- `npx eslint src --max-warnings 0`: limpo.
- Guardas: ramo 429 sem `definirOffline(true)`; `grep -c setInterval frontend/src/api.ts` = 0; `grep -c expose_headers TAREFAS_PENDENTES.md` = 1; `git diff --name-only -- backend` vazio.

## Known Stubs

None.

## Deferred

- `expose_headers=["Retry-After"]` no `CORSMiddleware` do backend (apps nativos e modo local usam o padrão de 60 s sem isso): registrado em `TAREFAS_PENDENTES.md` como **BUG-02 backend**.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: frontend/src/offline/sincronizador.ts, frontend/src/api.ts, frontend/src/offline/offline.test.ts, frontend/src/api.test.ts, TAREFAS_PENDENTES.md
- FOUND commits: ecde448, 10a052c
