# Phase 3: Bugs Conhecidos do Cliente - Context

**Gathered:** 2026-12-19
**Status:** Ready for planning

<domain>
## Phase Boundary

A fila offline não perde nem esconde escritas e a Visão geral não diz coisas sem sentido com dados zerados. Requisitos: BUG-01, BUG-02, BUG-03. Só cliente (frontend); sem mudança de backend.

Critérios de sucesso do ROADMAP:
1. Duas abas enfileirando escritas offline ao mesmo tempo nunca geram o mesmo `id`, provado por teste de concorrência.
2. Um item `permanente` aparece na `OfflineBar` e o usuário consegue descartá-lo.
3. Uma resposta 429 durante a sincronização vira erro retentável e a nova tentativa respeita `Retry-After`.
4. Com todos os valores em R$ 0,00 a Visão geral não exibe "fecha o mês com economia".

</domain>

<decisions>
## Implementation Decisions

### Id atômico da fila (BUG-01)
- Recriar a loja `fila` no banco IndexedDB v3 com `autoIncrement` e keyPath `id`, migrando os itens existentes preservando a ordem; remover `proximoId()` (leitura-depois-escrita) em favor do id gerado pela própria loja na transação — **Reversibility:** costly — desfazer exige outro bump de versão do banco com nova migração, e itens enfileirados em campo precisam sobreviver à migração.
- O armazém em memória dos testes deve imitar o auto-incremento atômico para o teste de concorrência (duas chamadas `enfileirar` intercaladas nunca devolvem o mesmo `id`); o teste prova a falha antes da correção.

### Item `permanente` na OfflineBar (BUG-02)
- Mostrar o item (método, caminho e texto do erro do servidor) e a ação "Descartar"; o detalhe de confirmação, estilo e se há "Tentar de novo" ficam a critério do Claude (delegado pelo usuário), seguindo o padrão visual dos botões de conflito e o contrato do UI-SPEC.
- Itens `permanente` entram no contador/estado de `estadoOffline` (novo campo) para que a barra apareça mesmo sem pendentes/conflitos/offline; `atualizarContadores` conta cada status.

### Texto da Visão geral zerada (BUG-03)
- Com entradas, fixas e variáveis todas em R$ 0,00, a frase de projeção não afirma economia nem vermelho; texto exato e eventual rótulo neutro no hero ficam a critério do Claude (delegado), dentro do UI-SPEC. Não alterar o comportamento com valores não zerados.

### Decided autonomously
- [429] Q: "como tratar 429 no replay" → Selected: "status `erro` (retentável), parar o drain como falha de rede e reagendar o próximo drain após Retry-After (segundos ou data HTTP, com teto e padrão de 60s quando ausente)" — reversible: lógica local em sincronizador.ts, sem contrato persistido
- [Testes] Q: "como provar concorrência" → Selected: "teste que intercala duas chamadas enfileirar sobre o armazém de teste e, se o fake-indexeddb já existir no repo, um teste de integração em IndexedDB fake; nenhuma dependência nova" — reversible: só arquivos de teste
- [Escopo] Q: "bugs achados pelos testes da fase 2 ficam fora" → Selected: "só BUG-01..03 (ex.: 409 duplo carregar em Variaveis fica para depois)" — reversible: backlog

### Claude's Discretion
Texto e rótulos finais (BUG-03), confirmação/ações extras da UI de itens `permanente` (BUG-02), nomes internos.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `frontend/src/offline/{fila,sincronizador,estadoOffline,banco}.ts`, `components/OfflineBar.tsx` (padrão de botões de conflito), `pages/Dashboard.tsx` (frase em ~L257, eyebrow ~L242), testes existentes `offline.test.ts`, `banco.idb.test.ts`, `Dashboard.test.tsx` (fase 2, não fixa o texto BUG-03).

### Established Patterns
- `useSyncExternalStore` com objeto de estado trocado inteiro; status `pendente|conflito|erro|permanente`; regra "nunca sumir com uma escrita em silêncio".

### Integration Points
- `api.sincronizar()` chama `drenarFila`; `fincontrol:atualizar` revalida telas.

</code_context>

<specifics>
## Specific Ideas

Nenhuma além dos critérios. Código e textos em português.

</specifics>

<deferred>
## Deferred Ideas

- 409 que recarrega a lista duas vezes em `Variaveis`; `desfazerDesdobramento` sem teste (achados da fase 2).

</deferred>
