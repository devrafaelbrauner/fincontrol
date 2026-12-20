---
phase: 03-bugs-conhecidos-do-cliente
verified: 2026-12-20T00:00:00Z
status: human_needed
score: 4/4 must-haves verified
covered_files:
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-01-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-01-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-02-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-02-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-03-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-03-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-04-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-04-SUMMARY.md"
  - "frontend/src/api.test.ts"
  - "frontend/src/api.ts"
  - "frontend/src/app.css"
  - "frontend/src/components/OfflineBar.test.tsx"
  - "frontend/src/components/OfflineBar.tsx"
  - "frontend/src/offline/banco.idb.test.ts"
  - "frontend/src/offline/banco.ts"
  - "frontend/src/offline/estadoOffline.ts"
  - "frontend/src/offline/fila.ts"
  - "frontend/src/offline/offline.test.ts"
  - "frontend/src/offline/sincronizador.ts"
  - "frontend/src/pages/Dashboard.test.tsx"
  - "frontend/src/pages/Dashboard.tsx"
covered_digest: "v4:sha256:feac57bf6b431cc5f0eb9d4903cbad2975d97f5624e659a7650bc56feab349be"
behavior_unverified: 0
overrides_applied: 0
advisory:
  - finding: "Retry-After do 429 não é legível cross-origin em apps nativos/modo local (CORSMiddleware sem expose_headers); o cliente cai no padrão de 60 s"
    category: other
    reason: "Decisão consciente do plano 03-02 (fase só-cliente); registrada em TAREFAS_PENDENTES.md como item de backlog do backend. Não bloqueia SC3: o 429 vira erro retentável e a espera respeita o header quando legível (web same-origin) e 60 s caso contrário"
    evidence_status: "documented in 03-02-PLAN and TAREFAS_PENDENTES.md"
human_verification:
  - test: "Abrir o app (tema escuro e claro) com um item `permanente` na fila (ex.: forçar um 422 no replay) e olhar a OfflineBar"
    expected: "Bloco 'recusadas' legível nos dois temas: título, frase de apoio, `Servidor: …` em tom secundário, botões Descartar/Sim, descartar (vermelho) e Cancelar; lista com rolagem acima de 40vh; alvos de 44px em touch"
    why_human: "Aparência/CSS (app.css) não é verificável em jsdom; os testes cobrem DOM, foco e comportamento, não renderização"
  - test: "Abrir a Visão geral num mês sem nenhum lançamento"
    expected: "Eyebrow 'Saldo do mês', R$ 0,00 em cor neutra (não verde), parágrafo neutro, sem fio do mês; nos dois temas e no mobile sem estourar o hero"
    why_human: "Cor/layout do hero é visual; os testes só checam `style.color` e o texto"
  - test: "Em navegador real, duas abas abertas (uma delas ainda na v2 do banco) e enfileirar escritas offline nas duas"
    expected: "Upgrade v2→v3 sem travar (a aba antiga fecha via onversionchange), nenhuma escrita sobrescrita, itens pendentes antigos preservados"
    why_human: "Os testes usam fake-indexeddb, que segue a especificação mas não é o motor IndexedDB de um navegador/WebView real"
---

# Phase 3: Bugs Conhecidos do Cliente Verification Report

**Phase Goal:** A fila offline não perde nem esconde escritas e a Visão geral não diz coisas sem sentido com dados zerados
**Verified:** 2026-12-20
**Status:** human_needed
**Re-verification:** No — initial verification

Os critérios de sucesso do ROADMAP foram conferidos contra o código e os testes, não contra os SUMMARYs. Os testes só provam o que dizem se falharem sem a correção, então mutei o código de produção e revertei com `git checkout -- <arquivo>`. O `git status` terminou limpo, só com `.planning/state.json` não rastreado, que já existia.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: duas abas enfileirando offline nunca geram o mesmo `id`, provado por teste de concorrência | ✓ VERIFIED | `fila.ts` `enfileirar` chama `armazem().adicionar` e `proximoId` foi removido (grep: só aparece em docs `.planning`). `banco.ts`: `VERSAO = 3`, a loja `fila` é criada com `{keyPath:"id", autoIncrement:true}` e o id vem de `s.add()` na transação readwrite. **Mutação:** com a `fila.ts` anterior à fase (`proximoId` + `gravar`), 6 testes ficam vermelhos: `offline.test.ts` (concorrente, id reaproveitado, limparFila) e `banco.idb.test.ts` (concorrente `expected 1 to be 10`, id reaproveitado, duas conexões `expected 4 to be 6`). Revertido; com a correção os mesmos testes passam. |
| 1b | Migração v1/v2→v3 atômica preserva itens da fila | ✓ VERIFIED | `migrarFila` roda dentro da transação de `onupgradeneeded`: lê com `getAll`, apaga e recria a loja, faz `put` dos ids válidos e únicos em ordem e `add` dos demais. Só descarta registro sem `valor` objeto. Testes em `banco.idb.test.ts` com banco v2 e v1 criados como a produção criava: preserva e ordena, o próximo id é max+1, id inválido ou repetido não é descartado, o cache é mantido, reabrir a v3 não remigra, e `onblocked` rejeita com mensagem. |
| 2 | SC2: item `permanente` aparece na OfflineBar e dá para descartá-lo | ✓ VERIFIED | `estadoOffline.ts` ganhou `recusadas`, contado em `atualizarContadores` só para `permanente`. `OfflineBar.tsx` (L114) só devolve null se `recusadas === 0` também. O bloco `offline-recusadas` mostra `{method} {path}` e `Servidor: {erro}` (corte em 280, `title`, fallback sem `undefined`). "Descartar" abre confirmação inline, `Sim, descartar` chama `removerItem`, depois `atualizarContadores`, `fincontrol:atualizar` e toast. Falha mantém o item e mostra toast de erro. `OfflineBar.test.tsx` tem 16 testes sobre a fila real em memória (só `../api` é mockado). Não há "Tentar de novo" (decisão do UI-SPEC). |
| 3 | SC3: 429 no replay vira erro retentável e a nova tentativa respeita `Retry-After` | ✓ VERIFIED | `sincronizador.ts`: o ramo 429 chama `marcarErro` (não `permanente`), `erros += 1`, define `retryAfterMs = esperaDoRetryAfter(...)` e dá `break`. Não chama `definirOffline(true)` e `parouPorRede` fica false. `esperaDoRetryAfter` aceita segundos ou data HTTP, usa 60 s por padrão e limita a `[1000, 300000]` ms. `api.ts`: `executarDaFila` lê o header `Retry-After`. `sincronizar()` guarda `naoAntesDe`, recusa disparos antes do prazo sem tocar o servidor e mantém no máximo um timer (`cancelarRetry`), que é zerado se não houver 429. **Mutação:** sem o ramo 429 caem 9 testes (`offline.test.ts` + `api.test.ts`); com teto 3 000 000 cai o teste "gigante cai no teto de 5 min". Revertido. Testes cobrem: drain para (2º e 3º itens não são enviados), `offline` fica false (sem "Sem conexão"), 8 casos de parse/clamp, retomada por fake timers. |
| 4 | SC4: com tudo em R$ 0,00 a Visão geral não exibe "fecha o mês com economia" | ✓ VERIFIED | `Dashboard.tsx`: `zerado = entradas===0 && fixas===0 && variaveis===0` (os três valores, não o saldo). Zerado: eyebrow `Saldo do mês`, cor `var(--content)`, parágrafo neutro e sem `FioDoMes`. Não zerado: ramo idêntico ao anterior, só reindentado (diff conferido). **Mutação** `zerado = saldo_cents === 0`: cai o teste "entradas iguais às despesas (saldo 0) mantém 'Economia mensal'". Revertido. `grep economia|vermelho` em `Dashboard.tsx`: as frases restantes ficam só no ramo não zerado ou na legenda do Fio, que o ramo zerado omite. |
| 5 | Backend não foi tocado | ✓ VERIFIED | `git diff --name-only 942d163 HEAD` fora de `.planning/`: só `frontend/src/**` e `TAREFAS_PENDENTES.md` (nota de backlog). Nenhum arquivo em `backend/`. |

**Score:** 4/4 critérios do ROADMAP verificados (mais 1b e 5 como truths do contexto), 0 behavior-unverified.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `frontend/src/offline/banco.ts` | `adicionar`, v3, migração, memória atômica | ✓ VERIFIED | Fica entre as linhas lidas; contador só avança (`apagar`/`limpar` não o recuam; `gravar` com id válido o eleva) |
| `frontend/src/offline/fila.ts` | `enfileirar` via `adicionar` | ✓ VERIFIED | WIRED: usado por `api.ts` (`enfileirar`) |
| `frontend/src/offline/sincronizador.ts` | ramo 429, `esperaDoRetryAfter`, `retryAfterMs` | ✓ VERIFIED | WIRED a `api.sincronizar` |
| `frontend/src/api.ts` | `executarDaFila` com header, guarda e timer, hook de teste | ✓ VERIFIED | `_reiniciarSincronizacaoParaTeste` usado em `api.test.ts` |
| `frontend/src/offline/estadoOffline.ts` | campo `recusadas` | ✓ VERIFIED | Consumido por `OfflineBar.tsx` |
| `frontend/src/components/OfflineBar.tsx` | bloco recusadas + descarte | ✓ VERIFIED | Montada em `App.tsx` L163; `atualizarContadores()` roda no boot em `main.tsx` L34/44, então um `permanente` de sessão anterior aparece |
| `frontend/src/app.css` | `.offline-erro`, `.offline-recusadas ul`, `.offline-confirma`, 44px | ✓ VERIFIED | Classes presentes e usadas no TSX |
| `frontend/src/pages/Dashboard.tsx` | ramo zerado | ✓ VERIFIED | |
| Testes (`offline.test.ts`, `banco.idb.test.ts`, `api.test.ts`, `OfflineBar.test.tsx`, `Dashboard.test.tsx`) | cobertura BUG-01/02/03 | ✓ VERIFIED | |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `fila.ts` | `banco.ts` | `armazem().adicionar<ItemFila>(LOJA_FILA, …)` | WIRED | |
| `banco.ts` `abrir` | `migrarFila` | `onupgradeneeded` com `VERSAO` 3 | WIRED | |
| `api.ts` `executarDaFila` | `sincronizador.ts` | `RespostaFila.retryAfter` → `Resultado.retryAfterMs` → `agendarRetry` | WIRED | |
| `OfflineBar.tsx` | `fila.ts` | `listarFila` (filtra `permanente`) e `removerItem` | WIRED | |
| `OfflineBar.tsx` | `estadoOffline.ts` | `estado.recusadas` e `atualizarContadores()` | WIRED | |
| `Dashboard.tsx` | `Dashboard.test.tsx` | `.eyebrow`, `.hero-valor`, `.leitura`, `.fio` | WIRED | |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `OfflineBar.tsx` | `recusadas` (lista) | `listarFila()` → IndexedDB `fila` | Sim | ✓ FLOWING |
| `OfflineBar.tsx` | `estado.recusadas` | `atualizarContadores()` sobre a fila real | Sim | ✓ FLOWING |
| `Dashboard.tsx` | `atual.*_cents` | resposta da API do dashboard | Sim | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Suítes da fase verdes | `npx vitest run src/api.test.ts src/components/OfflineBar.test.tsx src/pages/Dashboard.test.tsx src/offline src/components/AvisoSair.test.tsx` | 6 arquivos, 140 passed | ✓ PASS |
| Teste de concorrência falha no código antigo | `fila.ts` anterior à fase + `offline.test.ts` e `banco.idb.test.ts` | 6 failed | ✓ PASS (vermelho provado, revertido) |
| Testes do 429 falham sem o ramo 429 | mutação do `status === 429` | 9 failed | ✓ PASS (revertido) |
| Teto de 5 min travado por teste | `ESPERA_MAXIMA_MS` 3 000 000 | 1 failed | ✓ PASS (revertido) |
| Teste do zerado trava a condição dos 3 valores | `zerado = saldo === 0` | 1 failed | ✓ PASS (revertido) |
| Lint e tipos | `eslint` nos arquivos tocados; `tsc --noEmit` | sem erros | ✓ PASS |

A suíte completa do frontend não foi reexecutada: a regra deste verificador é no máximo uma execução, e o orquestrador já informou 319 testes verdes em 26 arquivos.

### Probe Execution

Step 7c: SKIPPED. A fase não declara probes e não há `scripts/*/tests/probe-*.sh` relacionados.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| BUG-01 | 03-01 | Id atômico da fila, com teste de concorrência | ✓ SATISFIED | Truths 1 e 1b |
| BUG-02 | 03-02, 03-03 | `permanente` visível e descartável; 429 retentável com `Retry-After` | ✓ SATISFIED | Truths 2 e 3 |
| BUG-03 | 03-04 | Visão geral zerada sem "economia" | ✓ SATISFIED | Truth 4 |

Nenhum requisito órfão: REQUIREMENTS.md mapeia BUG-01..03 à fase 3 e os quatro planos os reivindicam.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (nenhum) | – | TBD/FIXME/XXX/TODO/placeholder nos arquivos de produção tocados | – | `eslint` limpo. O único "risco residual" é `atualizarItem` (leitura-depois-escrita de status), documentado em `fila.ts`, fora do escopo do CONTEXT |

### Deferred / Advisory

- 📋 **Advisory:** `Access-Control-Expose-Headers: Retry-After` não é enviado pelo backend. O 429 vira erro retentável e o drain para, mas em apps nativos o header não é legível e vale o padrão de 60 s. Decisão registrada no plano 03-02 e em `TAREFAS_PENDENTES.md`. Nenhuma fase posterior do ROADMAP o menciona (a Fase 5 trata do 429 de `/auth/login`), então fica como backlog do backend.
- CI no GitHub: a evidência está pendente e fica com o orquestrador.

### Human Verification Required

### 1. Aparência da OfflineBar com item recusado

**Test:** Abrir o app (tema escuro e claro) com um item `permanente` na fila (ex.: forçar um 422 no replay) e olhar a barra.
**Expected:** Bloco legível nos dois temas, com título, frase de apoio, `Servidor: …` em tom secundário, botões vermelhos para descartar e `Cancelar` neutro. Rolagem a partir de 40vh e alvos de 44px em touch.
**Why human:** CSS e renderização não são cobertos por jsdom.

### 2. Aparência da Visão geral zerada

**Test:** Abrir a Visão geral num mês sem lançamentos.
**Expected:** `Saldo do mês`, R$ 0,00 neutro, parágrafo neutro, sem fio do mês, sem estourar o hero no mobile, nos dois temas.
**Why human:** Cor e layout são visuais.

### 3. Upgrade v2→v3 em navegador/WebView real com duas abas

**Test:** Com duas abas abertas, uma ainda na v2 do banco, enfileirar escritas offline nas duas.
**Expected:** O upgrade não trava, nenhuma escrita é sobrescrita e os pendentes antigos continuam na fila.
**Why human:** Os testes usam `fake-indexeddb`, não o IndexedDB de um motor real.

### Gaps Summary

Nenhum gap. Os quatro critérios de sucesso estão no código, com testes que falham quando a correção é removida. O status é `human_needed` só pelos três itens visuais e de ambiente real acima, que testes automatizados não alcançam. O backend não foi tocado. A evidência de CI no GitHub continua com o orquestrador.

---

_Verified: 2026-12-20_
_Verifier: Claude (gsd-verifier)_
