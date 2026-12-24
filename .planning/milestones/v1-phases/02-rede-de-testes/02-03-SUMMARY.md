---
phase: 02-rede-de-testes
plan: 03
subsystem: testing
tags: [vitest, jsdom, react, variaveis, if-match, parcelamento, desdobrar]
requires:
  - phase: 02
    provides: harness de página de 02-02 (Entradas.test.tsx), copiado inline
provides:
  - frontend/src/pages/Variaveis.test.tsx com 17 testes (listar, buscar, 3 formas de exclusão, PATCH de categoria e conta, 409, desdobramento)
affects: [fase 3 (fila offline), fase 4 (If-Match garantido por teste)]
actuals:
  tokens: 4100  # chars/4 sobre Variaveis.test.tsx (~16.4k chars)
  tasks: 3
  commits: 1  # um commit único contém as três tarefas (arquivo único, checkout compartilhado com outro executor, então rev-list ..HEAD contaria commits alheios)
plan_head_before: f00db7f
plan_head_after: 03a1a73
tech-stack:
  added: []
  patterns: ["api roteado por (método, caminho) sobre estado mutável, com rota /variaveis/parcelado/:id separada de /variaveis/:id"]
key-files:
  created: [frontend/src/pages/Variaveis.test.tsx]
  modified: []
key-decisions:
  - "As três tarefas foram implementadas e verificadas juntas e entraram num único commit (arquivo único)."
  - "Opções de selects repetidos por linha são esperadas com findAllByRole (há um seletor de categoria e de conta por linha)."
requirements-completed: [TEST-02]
status: complete
---

# Phase 2 Plan 03: Variaveis.test.tsx Summary

`Variaveis.tsx` tem testes que falham se a rota, o corpo ou o `If-Match` mudarem em qualquer um dos três DELETE (simples, parcela, compra inteira), nos dois PATCH de categoria em parcela (todas x só esta), no PATCH de conta por linha e no POST de desdobramento.

## Cobertura (17 testes)

- Listar com total e filtrar pela busca sem nova chamada de rede.
- Excluir simples (`DELETE /variaveis/1`, `If-Match: 4`), parcela (pergunta com `(2/3)`, `If-Match` da parcela = 4, sem tocar o parcelamento), compra inteira (`DELETE /variaveis/parcelado/5`, `If-Match` de `parcelamento_versao` = 9, pergunta com "INTEIRA" e "3 parcelas"); confirm recusado nas três = nenhuma rede.
- 409 ao excluir: toast sem estilo de erro e GET da lista repetido; erro comum: toast `erro` e lista NÃO recarregada.
- Categoria: simples (sem confirm), parcela com confirm verdadeiro (`/variaveis/parcelado/5`, versão 9) e falso (`/variaveis/2`, versão 4, pergunta cita `(2/3)`); seletor só mostra categorias do tipo variável.
- Conta: PATCH só da linha (nem para parcela há confirm nem rota de grupo); desvincular manda `conta_id: null`.
- PATCH com 409: aviso, recarga, e a lista volta ao valor do servidor.
- Desdobrar: abre com soma fechando, 40+50 desabilita salvar, 60+40 habilita e o POST leva `If-Match` da versão e `valor_cents` 6000/4000; linha vazia mantém desabilitado.

## Verificação executada

- `npx vitest run src/pages/Variaveis.test.tsx` -> 17/17 verdes.
- `npx eslint src/pages/Variaveis.test.tsx --max-warnings 0`, `npm run lint` e `npx tsc --noEmit` limpos.
- Mutações (todas revertidas com `git checkout -- frontend/src/pages/Variaveis.tsx`):
  1. DELETE da compra inteira com `String(i.versao)` -> "excluir a compra parcelada inteira..." vermelho (1 falha).
  2. PATCH de categoria em todas as parcelas com `String(item.versao)` -> "categoria de uma parcela com confirm verdadeiro..." vermelho (1 falha).
  3. Botão de salvar do desdobramento sem a checagem da soma -> teste de desdobramento vermelho (1 falha).
- `git diff --name-only 76f1ae4 -- frontend/src ':(exclude)*.test.ts' ':(exclude)*.test.tsx'` vazio: produção intocada.

## Deviations from Plan

- Tarefas 1 a 3 num único commit em vez de três, por serem o mesmo arquivo escrito de uma vez; todos os critérios de aceitação das três tarefas foram verificados no estado final.
- Teste extra além do plano: "erro comum ao excluir não recarrega" (listado na Task 2), "só categorias do tipo variável" e "linha ilegível mantém o botão desabilitado".
- `findByRole("option")` ambíguo (uma opção por linha): trocado por `findAllByRole`. Mocks de `confirm` tipados com `(_texto: string)` para o `tsc` aceitar `mock.calls[0]`.

## Observações (possíveis problemas, não corrigidos)

- Em `definirCategoria` e `definirConta`, um 409 recarrega a lista duas vezes (`aoFalhar` chama `carregar()` e o `catch` chama `carregar()` de novo). Inofensivo, mas duplica o GET; relevante para a fila offline (Fase 3).
- `desfazerDesdobramento` (`POST /variaveis/:pai_id/desfazer-desdobramento`) não faz parte deste plano e segue sem teste de frontend.
- A categoria é atualizada de forma otimista antes do PATCH; se a escrita falha por erro comum (não 409), o `catch` recarrega a lista, então a UI se corrige.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- frontend/src/pages/Variaveis.test.tsx existe; commit 03a1a73 é ancestral de HEAD.
