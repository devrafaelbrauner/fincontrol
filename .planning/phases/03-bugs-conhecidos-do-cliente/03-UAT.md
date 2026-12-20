---
status: testing
phase: 03-bugs-conhecidos-do-cliente
source: [03-01-SUMMARY.md, 03-02-SUMMARY.md, 03-03-SUMMARY.md, 03-04-SUMMARY.md, 03-VERIFICATION.md]
started: 2026-12-20T00:00:00Z
updated: 2026-12-20T00:00:00Z
---

## Current Test

number: 1
name: Visão geral zerada (visual, claro e escuro)
expected: |
  Num mês sem nenhum lançamento: rótulo "Saldo do mês", R$ 0,00 em cor neutra (não verde), parágrafo neutro (sem "fecha o mês com economia"), sem o fio do mês; legível nos temas claro e escuro e, no mobile, sem estourar o hero.
awaiting: user response

## Tests

### 1. Visão geral zerada (visual, claro e escuro)
expected: Rótulo "Saldo do mês", R$ 0,00 neutro, parágrafo neutro, sem fio do mês, nos dois temas e no mobile
result: [pending]

### 2. OfflineBar com item recusado (visual e descartar)
expected: Bloco "recusadas" legível nos dois temas (título, frase de apoio, "Servidor: …" secundário, Descartar → Sim, descartar / Cancelar); lista rola acima de 40vh; alvos de 44px em touch; descartar remove o item e mostra o toast
result: [pending]

### 3. Upgrade do IndexedDB v2→v3 com duas abas (navegador real)
expected: Upgrade sem travar (a aba antiga fecha via onversionchange), nenhuma escrita sobrescrita ao enfileirar offline nas duas abas, itens pendentes antigos preservados
result: [pending]

## Summary

total: 3
passed: 0
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps

[none yet]
