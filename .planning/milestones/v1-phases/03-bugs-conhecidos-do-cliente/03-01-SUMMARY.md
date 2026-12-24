---
phase: 03-bugs-conhecidos-do-cliente
plan: 01
subsystem: offline
tags: [indexeddb, autoincrement, migration, fila, concurrency]
requires:
  - phase: 02
    provides: fila offline e armazém IndexedDB (banco v2)
provides:
  - Armazem.adicionar (id gerado pela loja dentro da transação)
  - banco IndexedDB v3 (fila keyPath id + autoIncrement) com migração v1/v2 para v3
  - enfileirar atômico, sem leitura-depois-escrita
affects: [03-02]
actuals:
  tokens: 14000
  tasks: 3
  commits: 3   # contagem dos commits deste plano (git log --grep "(03-01)"); a árvore é compartilhada com planos irmãos, então rev-list base..HEAD mistura commits deles
plan_head_before: 7ac461548655fde48dc02c1eb0cdd19392375663
plan_head_after: 4d7f47b
tech-stack:
  added: []
  patterns: ["id gerado pela loja (autoIncrement) em vez de max+1 por leitura", "armazém em memória com contador monotônico imitando autoIncrement"]
key-files:
  created: []
  modified:
    - frontend/src/offline/banco.ts
    - frontend/src/offline/fila.ts
    - frontend/src/offline/offline.test.ts
    - frontend/src/offline/banco.idb.test.ts
key-decisions:
  - "Descritor por loja dentro de ArmazemIndexedDB (fila sem envelope, cache com envelope) e adicionar na interface Armazem; sem métodos próprios da fila"
  - "Migração nunca descarta valor objeto legível: id válido e único entra por put ordenado, id inválido/repetido por add (sem o campo id); só registro sem valor objeto é descartado"
requirements-completed: [BUG-01]
coverage:
  - id: D1
    description: "N enfileirar concorrentes devolvem N ids distintos e N itens, em memória e em IndexedDB"
    requirement: BUG-01
    verification:
      - kind: unit
        ref: "frontend/src/offline/offline.test.ts#fila: id atômico (BUG-01)"
        status: pass
      - kind: unit
        ref: "frontend/src/offline/banco.idb.test.ts#fila sobre IndexedDB: id atômico (BUG-01)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Migração v1/v2 para v3 preserva a fila, ordem por id, próximo id max+1"
    requirement: BUG-01
    verification:
      - kind: unit
        ref: "frontend/src/offline/banco.idb.test.ts#migração do banco v2 → v3"
        status: pass
    human_judgment: false
duration: 25min
completed: 2026-12-20
status: complete
---

# Phase 3 Plan 01: Id atômico da fila (BUG-01) Summary

**Id da fila gerado pela própria loja (IndexedDB v3, autoIncrement keyPath `id`) dentro da transação de escrita, com migração v1/v2 para v3 que preserva todo item legível.**

## Prova de vermelho (Task 1, antes de qualquer mudança de produção)

Commit `61f02c4` (só arquivos de teste). Rodando `vitest -t "BUG-01"` contra o código antigo, 5 testes falharam por asserção, 0 passaram:

- Memória, concorrência: `AssertionError: expected 1 to be 10 // Object.is equality` (os 10 `enfileirar` devolviam o mesmo id; só 1 id distinto).
- IndexedDB fake, concorrência: `AssertionError: expected 1 to be 10 // Object.is equality`.
- Memória e IndexedDB, id removido reaproveitado: `AssertionError: expected 2 to be greater than 2`.
- Memória, `limparFila` reiniciava o gerador: `AssertionError: expected 1 to be greater than 2`.

Depois da Task 2 os mesmos testes, sem edição, passaram.

## Accomplishments

- `Armazem.adicionar` na interface, no `ArmazemIndexedDB` (`add` + id gerado pela loja) e no `armazemMemoria` (contador monotônico, sem `await` entre ler e gravar; apagar/limpar não o fazem recuar).
- `VERSAO = 3`; `migrarFila` reescrita para v1 e v2; `proximoId` removido (0 ocorrências em `frontend/src`).
- `enfileirar` usa `adicionar`; `atualizarItem` ficou como risco residual documentado em comentário.
- 14 testes em `banco.idb.test.ts` (inclui 4 de migração v2→v3, 3 v1→v3, duas conexões concorrentes) e 3 BUG-01 em memória.

## Commits

- `61f02c4` test(03-01): teste de concorrência da fila falha com ids repetidos (BUG-01)
- `fa05784` fix(03-01): id da fila gerado pela loja (autoIncrement) no banco v3 (BUG-01)
- `4d7f47b` test(03-01): migração v2 para v3 e disputa de ids entre duas conexões (BUG-01)

## Deviations from Plan

None - plan executed as written. Os testes da Task 3 passaram de primeira porque `migrarFila` já nascia na Task 2 com a política completa descrita no plano.

## Verification run

- `vitest run src/offline src/sessaoOffline.test.ts src/api.test.ts src/components/AvisoSair.test.tsx`: 5 arquivos, 97 testes verdes.
- `eslint src/offline --max-warnings 0`: limpo.
- `tsc --noEmit`: nenhum erro nos arquivos deste plano. Durante a execução apareceram erros transitórios apenas em `src/components/OfflineBar.test.tsx` (arquivo de plano irmão, usa `Promise.withResolvers` fora da `lib` do tsconfig); não é deste plano e não foi tocado.
- `grep -rn proximoId frontend/src`: 0.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Arquivos modificados existem; commits `61f02c4`, `fa05784`, `4d7f47b` são ancestrais de HEAD.
