---
phase: 02-rede-de-testes
plan: 04
subsystem: testing
tags: [vitest, jsdom, react, contas-fixas, dashboard, if-match, conta_versao]
requires:
  - phase: 02
    provides: harness de página de 02-02 (Entradas.test.tsx), copiado inline
provides:
  - frontend/src/pages/ContasFixas.test.tsx com 14 testes (listar, KPIs, pagar, desfazer, editar, excluir, recusar, 409 e erro comum nas três escritas)
  - frontend/src/pages/Dashboard.test.tsx com 10 testes (seis meses, saldo +/-, mês zerado, sem valor, vazio, orçamentos, erro, Analisar mês)
affects: [fase 3 (BUG-03 muda o texto do mês zerado), fase 4 (If-Match garantido por teste)]
actuals:
  tokens: 4900  # chars/4 sobre os dois arquivos de teste (~19.7k chars)
  tasks: 3
  commits: 3  # 3ffe76b, cf5d4e2, 00d951a; contados à mão, o checkout é compartilhado com outro executor
plan_head_before: 759a690
plan_head_after: 00d951a
tech-stack:
  added: []
  patterns: ["versao e conta_versao distintos nos dados para provar qual vai no If-Match", "it.each sobre as três escritas para o contrato do 409 (recarrega) x erro comum (só avisa)"]
key-files:
  created: [frontend/src/pages/ContasFixas.test.tsx, frontend/src/pages/Dashboard.test.tsx]
  modified: []
key-decisions:
  - "A frase 'fecha o mês com economia' e o rótulo do herói no mês zerado NÃO são fixados (BUG-03, Fase 3)."
  - "Cada tarefa virou um commit próprio; ContasFixas.test.tsx recebeu o helper `conflito` só na Task 2 para o eslint do commit da Task 1 ficar limpo."
requirements-completed: [TEST-02]
status: complete
---

# Phase 2 Plan 04: ContasFixas e Dashboard Summary

As páginas ContasFixas e Dashboard têm testes que falham se a rota, o `If-Match` (`versao` do lançamento ao pagar x `conta_versao` ao editar/excluir), os indicadores, os rótulos de saldo ou o tratamento de "sem valor" mudarem.

## Cobertura

**ContasFixas (14):** lista com Total/Pago/Em aberto/Atrasado calculados à mão (350/100/250/50, o atrasado conta como em aberto); estado vazio sem indicadores; pagar (`POST .../2/pagar`, `If-Match: 3`, a lista é buscada de novo e o Pago sobe); desfazer (`.../1/desfazer-pagamento`, `If-Match: 2`); editar (modal com nome/dia/valor preenchidos, `PATCH /contas-fixas/11` com corpo `{nome, dia_vencimento, valor_estimado_cents}` e `If-Match: 8` = `conta_versao`, não 2); cancelar sem rede; excluir (`DELETE /contas-fixas/22`, `If-Match: 9`, confirmação cita nome e "histórico"); recusa sem rede; `it.each` pagar/editar/excluir para 409 (toast sem estilo de erro e GET repetido) e para erro comum (toast `erro`, sem GET novo).

**Dashboard (10):** as seis chamadas `/dashboard/2026-03..08`; "Economia mensal" com herói, Receitas, Despesas (fixas+variáveis) e "Variável por dia (até hoje)" (1.500/15 = 100,00); "Faltando no mês" com herói `-R$ 1.500,00`; mês zerado sem `NaN`/`undefined`/`Infinity`; "sem valor" (nunca 0,00) ao lado de um valor normal; "Nada pendente neste mês." sem tabela; orçamentos (120% negativo, 90% aviso, 25% positivo, por texto e pela cor do ponto); seção ausente sem orçamentos; erro da API vira `p.erro`; "Analisar mês" faz `POST /ia/insights/2026-08` com corpo `{}`, mostra destaque/alerta/sugestão e o botão vira "Recalcular".

## Verificação executada

- `npx vitest run src/pages/ContasFixas.test.tsx src/pages/Dashboard.test.tsx` -> 24/24 verdes.
- `npx eslint <os dois arquivos> --max-warnings 0`, `npm run lint` e `npx tsc --noEmit` limpos.
- Mutações (todas revertidas com `git checkout -- <arquivo>`):
  1. `ContasFixas.tsx`: PATCH com `If-Match` fixo "2" -> "editar abre o modal..." vermelho.
  2. `ContasFixas.tsx`: DELETE com `l.versao` no lugar de `l.conta_versao` -> "excluir confirmado..." vermelho.
  3. `Dashboard.tsx`: rótulo "Faltando no mês" trocado -> "saldo negativo..." vermelho.
  4. `Dashboard.tsx`: ramo `valor_cents === null` desligado (renderiza `brl(null)`) -> "sem valor" vermelho.
- `git diff --name-only 76f1ae4 -- frontend/src ':(exclude)*.test.tsx' ':(exclude)*.test.ts'` vazio; `grep -c 'fecha o mês com economia' Dashboard.test.tsx` = 0.

## Deviations from Plan

Nenhuma de comportamento. Ajustes de forma: o texto real é "Nada pendente neste mês. 🎉", então o teste casa por regex; o `it.each` foi duplicado (409 e erro comum), dando 14 testes em ContasFixas (o plano pedia 10 ou mais).

## Findings

- Orçamentos expõem de forma estável o texto `gasto de base · N%` e a cor em `style` do `.ponto`; ambos foram afirmados.
- Produção intocada. Nenhum stub, nenhuma superfície de ameaça nova.

## Self-Check: PASSED

- FOUND: frontend/src/pages/ContasFixas.test.tsx, frontend/src/pages/Dashboard.test.tsx
- FOUND commits: 3ffe76b, cf5d4e2, 00d951a
