---
phase: 02-rede-de-testes
plan: 02
subsystem: testing
tags: [vitest, jsdom, react, entradas, add-transacao-modal, page-harness]
requires:
  - phase: 01
    provides: CI de testes verde (PR #106)
provides:
  - frontend/src/pages/Entradas.test.tsx com o harness de página (api roteado, providers reais, Date fixa) e 8 testes
  - frontend/src/components/AddTransacaoModal.test.tsx com 12 testes (criar x4, validação sem rede, erro do servidor)
affects: [02-03, 02-04 (repetem o harness), fase 3 (fila offline), fase 4 (refactor)]
actuals:
  tokens: 3900  # chars/4 sobre os dois arquivos de teste (15685 chars)
  tasks: 3
  commits: 3  # git log --grep '(02-02)'; o checkout é compartilhado com outro executor, então rev-list ..HEAD contaria commits alheios
plan_head_before: 0c9932980d7f6e53841e9a0888c20f85b63478bb  # pai do primeiro commit do 02-02
plan_head_after: 76fdd5a
tech-stack:
  added: []
  patterns: ["vi.mock('../api') com spread do módulo real e só `api` trocada; roteador por (método, caminho) que lança em rota inesperada; vi.useFakeTimers({ toFake: ['Date'] })"]
key-files:
  created: [frontend/src/pages/Entradas.test.tsx, frontend/src/components/AddTransacaoModal.test.tsx]
  modified: []
key-decisions:
  - "Validação de faixa (parcelas 2..72, dia 1..31) é exercitada com fireEvent.submit no formulário: os inputs têm min/max e o navegador/jsdom barram o clique em Salvar antes do onSubmit."
  - "Total do mês em Entradas é conferido pelo textContent de .hero-valor: ValorHero parte o valor em dois nós (centavos num span)."
patterns-established:
  - "Harness de página inline por arquivo: estado mutável do 'servidor' + roteador que lança em rota não prevista, para o GET seguinte a uma escrita refletir a escrita."
requirements-completed: [TEST-02]
status: complete
---

# Phase 2 Plan 02: Harness de página, Entradas e AddTransacaoModal Summary

Entradas (listar, excluir com `If-Match`, recusa do confirm, 409, erro 500, PATCH de conta vinculando e desvinculando com `null` explícito, 409 no PATCH) e o `AddTransacaoModal` (POST exato dos quatro tipos em centavos, validação sem rede, erro do servidor preservando campos) têm teste que falha se o contrato HTTP mudar.

## Tarefas

| Tarefa | Commit | Resultado |
| ------ | ------ | --------- |
| 1 (tracer) Harness + listar e excluir | 9cfc8be | 2/2 verdes; eslint limpo |
| 2 Recusar, 409, 500, trocar conta | f8c4244 | 8 testes no arquivo; eslint limpo; mutação provada vermelha e revertida |
| 3 AddTransacaoModal | 76fdd5a | 12 testes (it.each expandido); eslint e `tsc --noEmit` limpos; mutação provada vermelha e revertida |

## Verificação executada

- `npx vitest run src/pages/Entradas.test.tsx src/components/AddTransacaoModal.test.tsx` -> 2 arquivos, 20 testes passando (8 + 12).
- `npx eslint <os dois arquivos> --max-warnings 0`, `npm run lint` e `npx tsc --noEmit` limpos.
- Mutação 1: em `Entradas.tsx` troquei `String(i.versao)` do DELETE por `"0"`: o teste "excluir confirmado manda DELETE com If-Match e a linha some" ficou vermelho (1 falha, 7 verdes). Revertido com `git checkout -- frontend/src/pages/Entradas.tsx`; `git diff --stat` vazio.
- Mutação 2: em `AddTransacaoModal.tsx` troquei `valor_cents: cents` do POST de `/variaveis` por `cents * 100`: o teste "despesa: POST /variaveis com valor em centavos e fecha" ficou vermelho (1 falha, 11 verdes). Revertido com `git checkout --` no arquivo.
- `git diff --name-only 76f1ae4 -- frontend/src ':(exclude)*.test.ts' ':(exclude)*.test.tsx'` vazio: nenhum arquivo de produção alterado.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug no teste planejado] Validação de faixa não é alcançável por clique em Salvar**
- **Found during:** Task 3
- **Issue:** o plano manda clicar Salvar e ver "Entre 2 e 72 parcelas." / "Dia entre 1 e 31.". Os inputs `#add-parcelas` e `#add-dia` têm `min`/`max`; com valor fora da faixa o clique em Salvar é barrado pela validação nativa antes do `onSubmit` (comportamento do jsdom e dos navegadores), então a mensagem do modal nunca aparece por essa via.
- **Fix:** cada caso clica Salvar e afirma que nenhum POST saiu (barreira nativa), depois envia o formulário com `fireEvent.submit` e afirma a mensagem do modal e, de novo, nenhum POST. Cobre os dois níveis sem alterar produção.
- **Files modified:** frontend/src/components/AddTransacaoModal.test.tsx
- **Commit:** 76fdd5a

Fora isso, plano executado como escrito. Valor "0" e "abc" e descrição vazia passam direto pelo clique (não há min/max nesses campos).

## Findings

- A validação de faixa do `AddTransacaoModal.validar()` (parcelas e dia) é, na prática, uma segunda linha de defesa: em navegador o `min`/`max` nativo barra antes. Não é bug; vale lembrar no refactor da Fase 4 (remover `min`/`max` ou `noValidate` mudaria qual camada mostra a mensagem).
- `assinarRetorno` (estado.tsx) revalida por foco/visibilidade com intervalo de 30 s medido por `Date.now()`; com `Date` fixa os testes não sofrem GETs extras, e a contagem de GETs da lista (1 inicial, 2 após 409) é determinística.
- Nenhum teste fixa texto de BUG-03.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: frontend/src/pages/Entradas.test.tsx
- FOUND: frontend/src/components/AddTransacaoModal.test.tsx
- FOUND commits: 9cfc8be, f8c4244, 76fdd5a
