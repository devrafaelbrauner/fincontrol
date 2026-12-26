---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 03
subsystem: auth
tags: [fernet, totp, mfa, sqlite, backfill, fail-closed]
requires:
  - phase: 05-01
    provides: FINCONTROL_ENV estrito e retrato de segredos usado por inicializar()
provides:
  - "app/totp_segredo.py: SLOT, SLOT_PENDENTE, TotpIndisponivel, existe, ler, gravar, promover_pendente, apagar, cifrar_legado"
  - "inicializar() cifra o TOTP legado logo depois de migrate() (boot falha alto se a chave Fernet for inválida)"
  - "auth._ler_totp(db, pendente=False) e auth._mfa_indisponivel_detalhe(): 503 de MFA ilegível, texto por modo"
  - "setup_user passa por inicializar() e grava/apaga só os slots cifrados"
affects: [05-05, 05-06, 05-08]
status: complete
commits: 2
plan_head_before: 472ae8d18f9a96157849cf39ba55065826283bbd
plan_head_after: 6a06c9859c8f0228b7e2cb1bcede7f35c8e701b6
actuals:
  tokens: 26000
  tasks: 2
  commits: 2
tech-stack:
  added: []
  patterns:
    - "existe (sem decifrar) decide 'MFA ligado'; ler é a única que decifra e levanta TotpIndisponivel, nunca devolve None por falha"
    - "backfill: cifra, RELÊ do banco, decifra e confere, só então DELETE; tudo numa transação com rollback total"
key-files:
  created: [backend/app/totp_segredo.py, backend/tests/test_totp_cifrado.py]
  modified: [backend/app/auth.py, backend/app/inicializacao.py, backend/app/setup_user.py, backend/tests/test_login_mfa.py, backend/tests/test_auth_sessoes.py, backend/tests/test_setup_user.py]
key-decisions:
  - "Plano e slot coexistindo: o plano vence (só o caminho legado o escreve)"
  - "cifrar_legado roda o DELETE com PRAGMA secure_delete=ON e trunca o WAL no fim (advisory do plan-checker); o valor anterior do pragma é restaurado"
  - "ler também trata chave Fernet malformada (ValueError) como TotpIndisponivel: 503 em vez de 500"
  - "setup_user 'S' também apaga o slot pendente antigo, para uma ativação em andamento não sobreviver ao 2FA novo"
  - "Backups/cópias anteriores a esta versão continuam com a semente em texto plano: aviso no docstring de totp_segredo e de setup_user (README no plano 05-08)"
completed: 2026-12-20
requirements-completed: [SEC-04]
---

# Phase 5 Plan 03: TOTP cifrado em repouso (SEC-04) Summary

A semente do TOTP passa a viver em `config` só como token Fernet (`totp_secret_enc` / `totp_secret_pendente_enc`); o boot migra bancos antigos com releitura antes de apagar o texto plano, e um slot ilegível (chave trocada) vira 503 com texto por modo, nunca "sem MFA".

## Tarefas

| Tarefa | Commit | Resultado |
|--------|--------|-----------|
| 1 (tracer) slot cifrado ponta a ponta, backfill sobre cópia de banco, falha fechada | de005e1 | `totp_segredo.py`, `_cifrar_totp_legado()` em `inicializar()`, `auth.py` só pelo módulo, `test_totp_cifrado.py` |
| 2 `setup_user` + recuperação por modo + chave malformada | 6a06c98 | `setup_user` via `inicializar()`/slots, recuperação 'n' e 'S' provada, malformada preserva o plano |

## Verificação executada

- `ruff check .` limpo.
- `pytest tests/test_totp_cifrado.py tests/test_login_mfa.py tests/test_auth_sessoes.py tests/test_access_revogavel.py tests/test_setup_user.py`: verde.
- 19 arquivos relacionados (totp/mfa/setup_user/boot/desktop/android/webauthn/cadastro/cripto/segredos): 379 passed.
- Venv de ordem aleatória (`/tmp/fcvenv12r`) nos 5 arquivos do plano: 54 passed.
- Mutações (commit primeiro, `cp` para /tmp, restaurado): texto do servidor também no modo embutido -> `test_503_e_ciente_do_modo` falha; `ler` devolvendo None -> login com chave trocada falha; remover o DELETE do plano -> teste de cópia/páginas falha; remover `apagar(pendente=True)` do 'n' -> `test_2fa_desativado_apaga_os_dois_slots` falha.
- Gates de aceitação (greps) todos no valor esperado.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] `ler` trata chave malformada como indisponível**
- **Found during:** Task 1
- **Issue:** `Fernet(chave)` malformada levanta ValueError em tempo de login; seria 500 em vez de 503 ciente do modo.
- **Fix:** `except ValueError` em `totp_segredo.ler` -> `TotpIndisponivel`.
- **Files modified:** backend/app/totp_segredo.py
- **Commit:** de005e1

**2. [Rule 1 - Bug] `setup_user` "S" deixava o slot pendente antigo**
- **Found during:** Task 2
- **Fix:** `apagar(conn, pendente=True)` também no ramo "S".
- **Files modified:** backend/app/setup_user.py
- **Commit:** 6a06c98

**3. [Advisor] secure_delete + checkpoint do WAL** (plan-checker): incluído em `cifrar_legado`; teste `test_backfill_nao_deixa_o_plano_nas_paginas_do_arquivo` varre os bytes do .db/-wal.

Nota de execução: o checkout é compartilhado com o plano 05-04 (frontend, arquivos disjuntos), então `plan_head_before..HEAD` inclui commits do irmão; `commits: 2` conta só os deste plano.

## Known Stubs

Nenhum.

## Threat Flags

Nenhum: sem novo endpoint, caminho de auth ou superfície além dos mitigados (T-05-11..16 cobertos por testes). T-05-17 aceito (rollback exige restaurar backup; gatilhos no plano 05-06).

## Self-Check: PASSED

Arquivos conferidos (totp_segredo.py, test_totp_cifrado.py, SUMMARY) e commits de005e1 e 6a06c98 presentes no histórico.
