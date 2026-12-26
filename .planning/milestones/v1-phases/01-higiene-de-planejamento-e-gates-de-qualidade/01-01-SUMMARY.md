---
phase: 01-higiene-de-planejamento-e-gates-de-qualidade
plan: 01
subsystem: planning-docs
tags: [docs, git-log-reconciliation, housekeeping]
requires: []
provides:
  - TAREFAS_PENDENTES.md, MELHORIAS.md e CHANGELOG.md reconciliados com o `git log main`
  - pipeline/ removido da raiz, sem referência quebrada
  - PLANO.md sem caminho de máquina e com linha de status
affects: [fases 2-6 (planejamento parte destes docs)]
actuals:
  tokens: 7000
  tasks: 3
  commits: 2
plan_head_before: c0ea3cffe3d2d6b34255b75b21b00ace575478db
plan_head_after: 74c1314d577ea78de2bd5d398181e5b519f81701
tech-stack:
  added: []
  patterns: ["checkbox [x] sempre com `(mesclado, <sha>)` conferido por `git log main -E --grep=\"\\(#N\\)$\"`"]
key-files:
  created: []
  modified:
    - TAREFAS_PENDENTES.md
    - MELHORIAS.md
    - CHANGELOG.md
    - PLANO.md
    - .planning/codebase/STRUCTURE.md
    - .planning/codebase/ARCHITECTURE.md
    - .planning/codebase/CONCERNS.md
  deleted:
    - pipeline/ (7 arquivos rastreados)
key-decisions:
  - "pipeline/ removido (git rm -r), decisão do dono no checkpoint da Task 1 (`remover`)"
  - "Backup em zip (#97) e Android S3a (#96) permanecem no CHANGELOG, mas na subseção `### Drafts não mesclados (fora da main)`"
requirements-completed: [PLAN-01, PLAN-02]
status: complete
---

# Phase 1 Plan 01: Higiene de planejamento Summary

Docs de planejamento batem com o `git log main` (#98–#104 mesclados com SHA conferido; #92/#96/#97 como drafts fora da `main`) e `pipeline/` saiu da árvore sem deixar referência.

## Checkpoint resolvido

- **Task 1 (checkpoint:decision, pipeline/):** resolvido pelo dono como `remover` → `git rm -r pipeline`. Nenhum commit próprio; a remoção entrou na Task 3.

## Tasks

| Task | Nome | Commit |
|------|------|--------|
| 1 | Decidir destino de pipeline/ (resolvido: remover) | — |
| 2 | Reconciliar TAREFAS_PENDENTES/MELHORIAS/CHANGELOG com o git log | 4a2597f |
| 3 | Remover pipeline/, corrigir PLANO.md e mapa do codebase | 74c1314 |

## Accomplishments

- TAREFAS_PENDENTES.md: #98 (19fa490), #99 (e800ac2), #100 (bc8a3ca), #101 (63534b1), #102 (46967c6), #103 (9991d4e) e #104 (f91d2db) como `[x]`; #92/#96/#97 uma única vez cada, `[ ]`, com a branch `origin/nx/*`; frases "Nenhum foi mesclado" e "nenhum PR mesclado" removidas. As informações novas do #97 (4 rodadas appsec, sem ALTO aberto) foram para o item da onda 1.
- MELHORIAS.md: as duas seções de onda dizem "drafts fora da `main`"; semgrep marcado feito (PR #100); cláusula do aviso antes do "Sair" (PR #99) removida do item de IndexedDB; nota sobre o job `guarda` (PR #91) no item "CI conferir tag × versão".
- CHANGELOG.md: 4 itens de #96/#97 movidos sem reescrita para `### Drafts não mesclados (fora da main)`, última subseção de `[Não lançado]`.
- PLANO.md: linha `*Status:`; caminho `~/projects/fincontrol/` trocado por "raiz do repositório" (as âncoras §2/§5 não foram tocadas).
- `.planning/codebase`: entradas do `pipeline/` removidas de STRUCTURE.md/ARCHITECTURE.md; bloco "Docs de planejamento defasadas" removido de CONCERNS.md (bloco do `JSONResponse` mantido para o plano 01-02).

## Verification

Os comandos `<automated>` das Tasks 2 e 3 foram executados após as edições e saíram 0 (contagem de `[x]` #98–#104 = 7, `[ ]` #99–#104 = 0, SHAs iguais ao git log, 3 drafts únicos sem aparição na `main`, `pipeline/` ausente e sem `pipeline/` em PLANO/README/AGENTS/CHANGELOG/.github/deploy/scripts/.planning/codebase, CHANGELOG sem `PR #96/#97` fora da subseção). `git show --stat HEAD` da Task 3 não lista PROJECT/REQUIREMENTS/ROADMAP.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Frase residual "nenhum PR mesclado" na introdução da onda 1**
- **Found during:** Task 2
- **Issue:** o parágrafo da onda de correções 2026-12 em TAREFAS_PENDENTES.md ainda dizia "nenhum PR mesclado", contradizendo os itens `[x]`.
- **Fix:** removida a oração.
- **Files modified:** TAREFAS_PENDENTES.md
- **Commit:** 4a2597f

**2. [Rule 1 - Bug] "Ao lado dos seus outros projetos" na tabela do PLANO.md**
- Não alterado: é justificativa histórica da decisão e o plano pede só trocar o caminho. Registrado apenas como observação.

Contagem de commits: `git rev-list c0ea3cf..HEAD` retorna 3 porque o executor paralelo do plano 01-02 commitou no mesmo intervalo (2e0de7a); `commits: 2` conta só os do 01-01 (`--grep='(01-01)'`).

## Known Stubs

Nenhum.

## Threat Flags

Nenhum.

## Self-Check: PASSED

- 4a2597f e 74c1314 são ancestrais de HEAD.
- `pipeline/` ausente; os 4 docs de produto e os 3 mapas existem.
