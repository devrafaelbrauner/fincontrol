---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 07
subsystem: frontend-auth
tags: [mfa, password, react, sec-01]
requires:
  - phase: 05-endurecimento-de-autenticacao-e-api
    provides: "POST /auth/mfa/desativar exige {codigo, senha}; senha errada = 403 (plano 05-05)"
provides:
  - "mfaAlterar(acao, codigo, senha?) com senha opcional no corpo"
  - "Campo de senha atual no formulário de desativar MFA em Config"
affects: [05-08]
tech-stack:
  added: []
  patterns: ["senha só em estado de React, limpa em sucesso e erro"]
key-files:
  created: []
  modified:
    - frontend/src/api.ts
    - frontend/src/api.test.ts
    - frontend/src/pages/Config.tsx
key-decisions:
  - "Senha opcional em mfaAlterar: só vai ao corpo quando fornecida; confirmar não muda"
status: complete
commits: 3
plan_head_before: 7bfc3282c6238d3aa0e6a690b86a575cb3b5af4b
plan_head_after: 706c5aefc3d07673d2bca7274df53f7bb9716f7d
actuals:
  tokens: 3000
  tasks: 2
  commits: 3
requirements-completed: [SEC-01]
completed: 2026-12-20
---

# Phase 5 Plan 07: Senha atual ao desativar o MFA (frontend) Summary

`mfaAlterar` envia `{codigo, senha}` quando há senha (só `{codigo}` caso contrário) e a tela de Configurações pede a senha atual (`type="password"`, `autoComplete="current-password"`, obrigatório) ao desativar o MFA.

## Tasks

| Task | Commit | Notes |
|------|--------|-------|
| 1 (tracer, RED) | 7b9d0ac | teste de corpo `{codigo, senha}` / `{codigo}`; falhou antes (corpo sem `senha`, tsc TS2554) |
| 1 (GREEN) | b58a659 | `mfaAlterar(..., senha?)`, docstring registra 403 sem derrubar a sessão |
| 2 | 706c5ae | estado `mfaSenha`, campo `cfg-mfa-senha`, limpo em sucesso e erro |

## Verification

- RED observado: `npx vitest run src/api.test.ts` → 1 failed (corpo sem `senha`); `tsc` TS2554.
- GREEN: `api.test.ts` 44/44 passam; `npx tsc --noEmit` e `npm run lint` (`--max-warnings 0`) limpos.
- Mutação: trocar o corpo por `{ codigo }` fez a asserção de corpo falhar (1 failed | 43 passed); restaurado por cp e 44/44 de novo.
- Vitest completo do frontend não rodado (gate do plano 05-08 Task 2).

## Threat model

- T-05-30: campo `type="password"`, estado limpo em sucesso e erro, nada em armazenamento.
- T-05-36: 403 chega como erro comum exibido via `setMfaMsg`; sessão não é derrubada; docstring registra a distinção.

## Deviations from Plan

None - plan executed as written. Nota: o critério `grep -c "mfaSenha" >= 4` (case-sensitive, por linha) dá 3, pois o setter se chama `setMfaSenha`; com `-i` dá 5 (estado, uso em `desativarMfa`, limpeza em sucesso, limpeza em erro, campo). Intenção do critério atendida.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Arquivos modificados e os 3 commits (7b9d0ac, b58a659, 706c5ae) existem no histórico.
