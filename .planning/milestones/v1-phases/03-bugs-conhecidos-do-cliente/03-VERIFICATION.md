---
phase: 03-bugs-conhecidos-do-cliente
verified: 2026-12-20T23:45:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-01-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-01-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-02-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-02-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-03-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-03-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-04-PLAN.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-04-SUMMARY.md"
  - ".planning/phases/03-bugs-conhecidos-do-cliente/03-05-SUMMARY.md"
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
  - "frontend/src/offline/travaEntreAbas.test.ts"
  - "frontend/src/offline/travaEntreAbas.ts"
  - "frontend/src/pages/Dashboard.test.tsx"
  - "frontend/src/pages/Dashboard.tsx"
covered_digest: "v4:sha256:e1029b98651d0e159ce4a41c7433c79c3d1d3b673aebebb50037e2dccdd823c1"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed:
    - "Drain da fila duplicado entre abas (cada escrita era enviada duas vezes): achado num teste com duas abas no Chromium depois da verificação inicial. Fechado pelo plano 03-05 (trava Web Locks)"
    - "Os 3 itens de verificação humana foram resolvidos pelo 03-UAT.md (3/3 pass)"
  gaps_remaining: []
  regressions: []
advisory:
  - finding: "Retry-After do 429 não é legível cross-origin em apps nativos/modo local (CORSMiddleware sem expose_headers); o cliente usa o padrão de 60 s"
    category: other
    reason: "Decisão do plano 03-02 (fase só-cliente), registrada em TAREFAS_PENDENTES.md como backlog do backend. Não bloqueia o SC3"
    evidence_status: "documented in 03-02-PLAN and TAREFAS_PENDENTES.md"
  - finding: "A suíte versionada não trava o guarda `r !== RESULTADO_OUTRA_ABA` em sincronizar(): sem ele, os 50 testes de api/trava continuam verdes"
    category: other
    reason: "O comportamento foi observado por uma sonda temporária (fora do repositório). Com o guarda, o timer de Retry-After sobrevive a um resultado neutro e o teste passa. Sem o guarda, o timer é cancelado e o teste falha com expected +0 to be 1. O efeito é pequeno: só ocorre entre o prazo vencer e o timer disparar. Para resolver, versionar esse teste em api.test.ts"
    evidence_status: "probe run by verifier in /tmp copy; not committed"
---

# Phase 3: Bugs Conhecidos do Cliente Verification Report

**Phase Goal:** A fila offline não perde nem esconde escritas e a Visão geral não diz coisas sem sentido com dados zerados
**Verified:** 2026-12-20T23:45:00Z
**Status:** passed
**Re-verification:** Sim. A verificação anterior ficou `human_needed`. Depois dela vieram o UAT 3/3 e o plano de fechamento de gap 03-05 (commits `526ebb1` e `1793043`).

O SUMMARY do 03-05 não foi tomado como evidência. Li o código e rodei a suíte, o lint e o tsc. Para as mutações, usei uma cópia de `frontend/` em `/tmp/p3mut` com `node_modules` linkado. Nenhum arquivo versionado foi alterado nem restaurado com `git checkout`. Ao final, `cmp` confirmou que os arquivos da cópia batem com o repositório, a cópia foi apagada, e `git status` mostra só `.planning/state.json`, que já existia não rastreado.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: id atômico da fila (autoIncrement) e migração v1/v2→v3 que preserva os itens | ✓ VERIFIED (regressão) | `banco.ts`: `VERSAO = 3` (L37) e `createObjectStore(LOJA_FILA, {keyPath:"id", autoIncrement:true})` (L50/58). `fila.ts` L42: `enfileirar` → `armazem().adicionar`, e `proximoId` não existe mais. Desde a verificação anterior, `git diff --name-only 4f69d91 HEAD` não toca `banco.ts`, `fila.ts` nem `sincronizador.ts`. Testes de concorrência e de migração em `banco.idb.test.ts` e `offline.test.ts` verdes na suíte completa. Real-browser: o UAT 3 passou ("versão 3, os 2 itens preservados e os 4 sincronizaram"). |
| 2 | SC2: item `permanente` aparece na OfflineBar e pode ser descartado | ✓ VERIFIED (regressão + UAT) | `OfflineBar.tsx` (estado `recusadas`, L34) não mudou. `OfflineBar.test.tsx` verde. O UAT 2 passou nos dois temas, inclusive descartar e o toast. |
| 3 | SC3: 429 vira `erro` retentável, com `Retry-After` limitado a [1 s, 5 min] | ✓ VERIFIED (regressão) | `sincronizador.ts` L106-107: no 429 chama `marcarErro`, e L42-58 faz o clamp entre `ESPERA_MINIMA_MS = 1_000` e `ESPERA_MAXIMA_MS = 300_000`. Em `api.ts`, o guarda `naoAntesDe` e `agendarRetry` estão intactos. O único ponto alterado é que `agendarRetry` passou a ser pulado quando o resultado é neutro (ver truth 5). Os testes de 429 em `api.test.ts` passam, inclusive com a trava. |
| 4 | SC4: Visão geral zerada sem "fecha o mês com economia" | ✓ VERIFIED (regressão + UAT) | `Dashboard.tsx` L231: `zerado` exige entradas, fixas e variáveis em 0. O eyebrow `Saldo do mês` e a cor `var(--content)` aparecem nas L245/247. O UAT 1 passou nos dois temas. |
| 5 | Fechamento do gap: o drain da fila é serializado entre abas, e cada escrita chega ao servidor uma única vez | ✓ VERIFIED | `travaEntreAbas.ts`: `gerente.request(NOME_TRAVA_DRENAGEM, {ifAvailable:true}, trava => trava === null ? RESULTADO_OUTRA_ABA : drenar())`. **(a) Leitura da fila dentro da trava:** `drenar` é o callback, e `drenarFila` só lê a fila quando roda. **(b) Trava ocupada devolve resultado neutro:** `RESULTADO_OUTRA_ABA` é um objeto congelado com tudo em 0 e sem `retryAfterMs`, e nesse caso o callback não lê nem envia nada. **(c) Resultado neutro não chama `agendarRetry`:** `api.ts` L443 (`if (r !== RESULTADO_OUTRA_ABA)`). **(d) Fallback:** se `navigator.locks` não existe, `drenar()` é chamado direto. Ligação: `sincronizar()` em `api.ts` L442 envolve `drenarFila` em `drenarEntreAbas`. **Mutações** na cópia em /tmp: M1 (sem trava) e M2 (aba ocupada drena mesmo assim) quebram 3 testes cada. M4 (`api.ts` sem `drenarEntreAbas`) quebra 1 teste. M3 (sem o guarda de `agendarRetry`) passa na suíte versionada, mas a sonda temporária mostra a diferença (advisory). Real-browser: o orquestrador relatou um novo teste no Chromium após o fix, com cada uma das 4 escritas registrada uma vez no servidor e a fila vazia ao final. [REPORTED, não reexecutado aqui] |

**Score:** 5/5 truths verificadas (4 critérios do ROADMAP + o gap fechado pelo 03-05). 0 behavior-unverified.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `frontend/src/offline/travaEntreAbas.ts` | `drenarEntreAbas`, `RESULTADO_OUTRA_ABA`, `GerenteDeTravas` | ✓ VERIFIED | 50 linhas, sem stub. Importado e usado por `api.ts` |
| `frontend/src/offline/travaEntreAbas.test.ts` | concorrência entre duas abas, aba que pula, liberação após erro, fallback, 429 repassado | ✓ VERIFIED | 5 testes. Pelo menos um falha em cada mutação M1 e M2 |
| `frontend/src/api.ts` | `sincronizar` com trava e guarda | ✓ VERIFIED | L442-443 |
| `frontend/src/api.test.ts` | `sincronizar` com trava ocupada e livre | ✓ VERIFIED | O teste falha nas mutações M1, M2 e M4 |
| Artefatos das fases 03-01..04 (`banco.ts`, `fila.ts`, `sincronizador.ts`, `estadoOffline.ts`, `OfflineBar.tsx`, `app.css`, `Dashboard.tsx` + testes) | Inalterados desde a verificação inicial | ✓ VERIFIED | Fora do diff `4f69d91..HEAD` |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `api.ts` `sincronizar` | `travaEntreAbas.ts` | `drenarEntreAbas(() => drenarFila(executarDaFila, …))` | WIRED (M4 prova) |
| `travaEntreAbas.ts` | `navigator.locks` | `gerenteDoNavegador()` como default | WIRED (o fallback sem `locks` é testado. O caminho com o gerente real é testado no `api.test.ts` com `navigator.locks` injetado) |
| `api.ts` `.then` | `agendarRetry` | só quando `r !== RESULTADO_OUTRA_ABA` | WIRED (provado pela sonda) |
| `fila.ts` → `banco.ts`, `OfflineBar.tsx` → `fila.ts`/`estadoOffline.ts`, `executarDaFila` → `sincronizador.ts` | (verificação inicial) | — | WIRED (inalterados) |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `OfflineBar.tsx` | `recusadas` / `estado.recusadas` | `listarFila()` / `atualizarContadores()` sobre a fila IndexedDB | Sim | ✓ FLOWING |
| `Dashboard.tsx` | `atual.*_cents` | API do dashboard | Sim | ✓ FLOWING |
| `sincronizar()` | `Resultado` | `drenarFila` sobre a fila real (com trava) ou `RESULTADO_OUTRA_ABA` | Sim | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Suíte completa do frontend | `cd frontend && npx vitest run` | 28 arquivos, 338 passed | ✓ PASS |
| Lint | `npm run lint` (`eslint . --max-warnings 0`) | sem saída de erro | ✓ PASS |
| Tipos | `npx tsc --noEmit` | exit 0 | ✓ PASS |
| Linha de base na cópia em /tmp | `vitest run src/offline/travaEntreAbas.test.ts src/api.test.ts` | 50 passed | ✓ PASS |
| M1: sem trava (`if (true) return drenar();`) | idem | 3 failed: concorrência entre duas abas, aba que pula, `sincronizar` com trava ocupada | ✓ PASS (vermelho provado) |
| M2: aba ocupada drena mesmo assim (`(trava) => drenar()`) | idem | 3 failed (os mesmos) | ✓ PASS (vermelho provado) |
| M4: `api.ts` sem `drenarEntreAbas` | idem | 1 failed (`sincronizar` com trava ocupada) | ✓ PASS (vermelho provado) |
| M3: sem o guarda `r !== RESULTADO_OUTRA_ABA` | idem | 50 passed (mutante sobrevive) | ℹ️ ver sonda |
| Sonda: o resultado neutro não cancela o timer de Retry-After | teste temporário na cópia: 429, `setSystemTime` +31 s sem disparar o timer, trava ocupada e `sincronizar()` | original: 1 passed. M3: `expected +0 to be 1` | ✓ PASS (comportamento observado) |

### Probe Execution

Step 7c: SKIPPED. A fase não declara probes, e nenhum `scripts/*/tests/probe-*.sh` se relaciona a ela.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| BUG-01 | 03-01, 03-05 | Fila confiável: id atômico e nenhuma escrita duplicada | ✓ SATISFIED | Truths 1 e 5 |
| BUG-02 | 03-02, 03-03, 03-05 | `permanente` visível e descartável; 429 retentável com `Retry-After` | ✓ SATISFIED | Truths 2, 3 e 5 |
| BUG-03 | 03-04 | Visão geral zerada sem "economia" | ✓ SATISFIED | Truth 4 |

Nenhum requisito ficou órfão. Observação: o 03-05 tem SUMMARY, mas não tem PLAN.md. Ele foi um fechamento de gap executado direto, e a rastreabilidade está no frontmatter do SUMMARY (`requirements-completed: [BUG-01, BUG-02]`).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `travaEntreAbas.ts`, `api.ts` | — | TBD/FIXME/XXX/TODO | — | Nenhum encontrado |
| `api.test.ts` | — | Guarda do resultado neutro sem teste versionado | ℹ️ Info / 📋 Advisory | O comportamento está correto (sonda), mas uma regressão nesse guarda passaria pela suíte |

### Human Verification (resolvida pelo 03-UAT.md)

| # | Item | Resultado do UAT |
|---|------|------------------|
| 1 | Visão geral zerada (claro e escuro, mobile) | pass: "sim, passou nos dois temas" |
| 2 | OfflineBar com item recusado (visual e descartar) | pass: "sim, passou em todos" |
| 3 | Upgrade do IndexedDB v2→v3 com duas abas, em navegador real | pass: "versão 3, os 2 itens preservados e os 4 sincronizaram" |

Não restam itens humanos pendentes. A trava entre abas foi verificada com testes e mutações. O novo teste em Chromium real foi relatado pelo orquestrador: cada escrita chegou uma vez e a fila terminou vazia.

### Gaps Summary

Nenhum gap. Os quatro critérios do ROADMAP continuam no código e as suítes da fase estão verdes. O gap de drain duplicado entre abas foi fechado com Web Locks: a fila é lida dentro da trava, a aba que não pega a trava devolve um resultado neutro sem tocar a fila nem o timer de Retry-After, e há fallback quando `navigator.locks` não existe. Os testes versionados falham quando a trava é removida ou contornada. Os três itens humanos passaram no UAT. Ficam dois advisories não bloqueantes: o header `Retry-After` não exposto via CORS (backlog do backend) e a falta de um teste versionado para o guarda do resultado neutro.

---

_Verified: 2026-12-20T23:45:00Z_
_Verifier: Claude (gsd-verifier)_
