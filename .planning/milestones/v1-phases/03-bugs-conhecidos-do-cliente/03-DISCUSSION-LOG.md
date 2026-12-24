# Phase 3 Discussion Log

## Area 1: id atômico da fila (hard to reverse)
| Option | Result |
|---|---|
| autoIncrement na loja (DB v3) — recomendado | **Selected** (form timed out; default = recomendação) |
| UUID + timestamp, schema v2 | not selected |

## Area 2: item permanente na OfflineBar (preferência)
You decide (default após timeout) → Claude's Discretion.

## Area 3: Visão geral zerada (preferência)
You decide (default após timeout) → Claude's Discretion.

## Decided autonomously
[auto] [429] — Q: "como tratar 429 no replay" → Selected: "erro retentável, parar o drain, reagendar após Retry-After" (reversible technical — lógica local)
[auto] [Testes] — Q: "como provar concorrência" → Selected: "intercalar enfileirar no armazém de teste, sem dependência nova" (reversible technical — só testes)
