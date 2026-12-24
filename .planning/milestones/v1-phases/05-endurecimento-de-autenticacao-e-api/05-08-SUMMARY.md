---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 08
subsystem: docs-and-final-gate
tags: [docs, changelog, deploy, fernet, rollback, sec-01, sec-02, sec-03, sec-04, sec-06, sec-07]
requires:
  - phase: 05-endurecimento-de-autenticacao-e-api
    provides: "planos 05-01..05-07 (código e testes de cada requisito)"
provides:
  - "Aviso de pré-deploy/rollback da FINCONTROL_FERNET_KEY no CHANGELOG, deploy/README.md e README.md"
  - "Seção 'Recuperação do 2FA' no README (servidor, desktop, Android), referenciada pelo 503 do auth.py e pelo setup_user.py"
  - "Verificação cruzada final da fase verde"
affects: []
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified:
    - CHANGELOG.md
    - README.md
    - deploy/README.md
    - AGENTS.md
    - MELHORIAS.md
    - macos/Sources/main.swift
    - backend/tests/conftest.py
key-decisions:
  - "A constância do status público da conta vale só com FINCONTROL_ENV=production (IS_PROD); dev, desktop, Android e staging seguem honestos. Documentado no CHANGELOG e no MELHORIAS."
  - "O status de passkey (/auth/webauthn/status) é constante em qualquer modo em que a rota existe; o CHANGELOG antigo de passkeys ganhou uma nota remetendo ao novo contrato em vez de ser reescrito."
  - "Backups e pre-migracao-*.db anteriores à 024 ainda guardam a semente do TOTP em texto plano: avisado no CHANGELOG, deploy/README.md e MELHORIAS."
status: complete
commits: 1
plan_head_before: 8aaa8d81e7ba43163f1d0ba4f3ee71b0e28eb7e7
plan_head_after: 8c77c8a7c07b056a0e39ba02f8be919986b7684a
actuals:
  tokens: 8500
  tasks: 2
  commits: 1
requirements-completed: [SEC-01, SEC-02, SEC-03, SEC-04, SEC-06, SEC-07]
completed: 2026-12-20
---

# Phase 5 Plan 08: Documentação e verificação final da fase Summary

A documentação operacional agora traz o pré-deploy da chave Fernet (backup, 503, recuperação por modo, rollback por backup), `FINCONTROL_ENV` explícito e a conferência da conta pelo log do serviço; a bateria final da fase passou inteira, sem nenhuma correção necessária.

## Tasks

| Task | Commit | Notes |
|------|--------|-------|
| 1 docs | 8c77c8a | CHANGELOG (Alterado/Segurança + nota na entrada antiga de passkeys), README "Recuperação do 2FA", deploy/README (pré-deploy, passo 5 sem `curl`, restauração com a mesma chave), AGENTS (024, `FINCONTROL_ENV`), MELHORIAS (itens feitos), wrapper macOS (`FINCONTROL_ENV=dev` por padrão), docstring de `banco_limpo` |
| 2 verificação | (sem código) | bateria abaixo, tudo verde |

## Bateria final (resultados exatos)

| Comando | Resultado |
|---------|-----------|
| `ruff check .` (fcvenv12) | All checks passed! |
| `pytest tests -q` (fcvenv12, ordem fixa) | 976 passed, 1 skipped, 1 warning in 57.18s |
| `pytest tests -p no:randomly -q` (fcvenv12) | 976 passed, 1 skipped, 1 warning in 55.72s |
| `pytest tests -p randomly --randomly-seed=1 -q` (fcvenv12r) | 976 passed, 1 skipped, 1 warning in 56.24s |
| seed 2 | 976 passed, 1 skipped, 1 warning in 57.08s |
| seed 3 | 976 passed, 1 skipped, 1 warning in 57.18s |
| `-k desktop` seed 1 | 118 passed, 859 deselected |
| `-k desktop` seed 2 | 118 passed, 859 deselected |
| `tsc --noEmit` | exit 0 |
| `npm run lint` (eslint, `--max-warnings 0`) | exit 0 |
| `vitest run` | 26 files, 325 tests passed |

Linha de base 904 passed, 1 skipped → 976 passed, 1 skipped (+72 testes da fase). Existem `test_totp_cifrado.py`, `test_mfa_politica.py`, `test_ia_erros.py` e `test_status_publico.py`. Verificação do Task 1: grep de aceitação OK e `test_login_429.py` + `test_ics.py` = 23 passed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Doc accuracy] AGENTS.md citava `ENV=production`**
- **Found during:** Task 1
- **Issue:** a linha de configuração afirmava `ENV=production`, mas a variável real é `FINCONTROL_ENV` (agora obrigatória em todo modo não embutido).
- **Fix:** frase corrigida (só essa linha).
- **Files modified:** AGENTS.md
- **Commit:** 8c77c8a

Fora isso, plano executado como escrito. Itens do pedido do orquestrador atendidos: CHANGELOG (entrada antiga de passkeys) e MELHORIAS (item de `login/begin`/`status`) atualizados; nota do carve-out IS_PROD; aviso de backups antigos com a semente em texto plano.

## Known Stubs

Nenhum.

## Threat Flags

Nenhum: o plano não adiciona superfície nova (só documentação e o default `FINCONTROL_ENV=dev` do wrapper legado, não compilável aqui; conferido apenas por grep).

## Self-Check: PASSED

- Arquivos modificados existem e o commit 8c77c8a é ancestral de HEAD.
- Todos os critérios de aceitação por grep conferidos (README e `auth.py` com "Recuperação do 2FA", `totp_secret_enc` no CHANGELOG e deploy/README, `023_importacoes` e `auth/status` ausentes).
