---
phase: "03"
slug: bugs-conhecidos-do-cliente
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-20"
---

# Phase 03 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | vitest 4.1.x (+ jsdom por arquivo via `// @vitest-environment jsdom`, @testing-library/react 16, user-event 14, fake-indexeddb 6.2.8) |
| **Config file** | none (sem bloco `test:` em `vite.config.ts`; ambiente padrão node) |
| **Quick run command** | `cd frontend && npx vitest run src/offline src/api.test.ts src/components/OfflineBar.test.tsx src/components/AvisoSair.test.tsx src/sessaoOffline.test.ts src/pages/Dashboard.test.tsx` |
| **Full suite command** | `cd frontend && npm test && npm run lint && npx tsc --noEmit` |
| **Estimated runtime** | ~5 seconds (quick), ~30 seconds (full) |

---

## Sampling Rate

- **After every task commit:** rodar `npx vitest run <arquivos de teste tocados>` (cada um < 2 s)
- **After every plan wave:** rodar o quick run command e `npx tsc --noEmit`
- **Before `/gsd:verify-work`:** `npm test && npm run lint && npx tsc --noEmit` verdes
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | BUG-01 | T-03-03 | concorrência prova ids repetidos (vermelho) antes da correção | unit + integration | `cd frontend && npx vitest run src/offline/offline.test.ts src/offline/banco.idb.test.ts -t "BUG-01"` | ❌ W0 (testes novos) | ⬜ pending |
| 03-01-02 | 01 | 1 | BUG-01 | T-03-01, T-03-02, T-03-03 | id gerado pela loja; migração v3 sem perder escrita | unit + integration | `cd frontend && npx vitest run src/offline src/sessaoOffline.test.ts src/api.test.ts src/components/AvisoSair.test.tsx` | ✅ | ⬜ pending |
| 03-01-03 | 01 | 1 | BUG-01 | T-03-01, T-03-02, T-03-03 | migração v1/v2 para v3 preserva valores legíveis; duas conexões nunca colidem | integration | `cd frontend && npx vitest run src/offline/banco.idb.test.ts` | ✅ | ⬜ pending |
| 03-03-01 | 03 | 1 | BUG-02 | T-03-09, T-03-12 | itens `permanente` visíveis, erro do servidor só como texto, truncado | component | `cd frontend && npx vitest run src/components/OfflineBar.test.tsx` | ❌ W0 (arquivo novo) | ⬜ pending |
| 03-03-02 | 03 | 1 | BUG-02 | T-03-10, T-03-11 | descarte confirmado; cancelar e falha nunca removem da fila | component | `cd frontend && npx vitest run src/components/OfflineBar.test.tsx` | ❌ W0 | ⬜ pending |
| 03-04-01 | 04 | 1 | BUG-03 | T-03-14 | estado zerado vermelho e casos parciais verdes antes da correção | component | `cd frontend && npx vitest run src/pages/Dashboard.test.tsx` | ✅ | ⬜ pending |
| 03-04-02 | 04 | 1 | BUG-03 | T-03-14 | hero zerado neutro, sem economia/vermelho, sem Fio | component | `cd frontend && npx vitest run src/pages/Dashboard.test.tsx` | ✅ | ⬜ pending |
| 03-02-01 | 02 | 2 | BUG-02 | T-03-05, T-03-06, T-03-08 | 429 vira `erro`, para o drain, `retryAfterMs` com clamp 1 s a 5 min | unit | `cd frontend && npx vitest run src/offline/offline.test.ts -t "429"` | ✅ | ⬜ pending |
| 03-02-02 | 02 | 2 | BUG-02 | T-03-05, T-03-07 | `sincronizar()` respeita o prazo, um só timer, retoma sozinho | unit (fake timers) | `cd frontend && npx vitest run src/api.test.ts -t "Retry-After"` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] Testes de concorrência do BUG-01 (memória e IndexedDB fake) escritos e vistos VERMELHOS antes de tocar `banco.ts`/`fila.ts` (plano 03-01, Task 1)
- [ ] `frontend/src/components/OfflineBar.test.tsx` — arquivo novo, BUG-02 (UI)
- [ ] Helper `abrirV2()` em `banco.idb.test.ts` para a migração v2 para v3
- [ ] Hook `_reiniciarSincronizacaoParaTeste()` em `api.ts` para o estado de módulo de `sincronizar()`

*Framework e dependências já existem (vitest, jsdom, fake-indexeddb, testing-library): nenhuma instalação.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Duas abas reais do navegador enfileirando offline ao mesmo tempo | BUG-01 | O IndexedDB fake simula conexões independentes, mas não duas abas reais | Opcional: abrir o app em duas abas, ficar offline, lançar uma variável em cada aba quase juntas, voltar online e conferir que as duas chegam ao servidor |
| Aspecto da OfflineBar com item recusado nos dois temas e em tela estreita | BUG-02 | Contraste e `max-height: 40vh` são CSS; não há asserção visual | Forçar uma resposta 422 no replay, abrir o app nos temas escuro e claro e em 360px de largura e conferir texto legível e rolagem da lista |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
