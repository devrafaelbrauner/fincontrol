---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 05
subsystem: auth
tags: [slowapi, argon2, totp, mfa, rate-limit, enumeration]
requires:
  - phase: 05-03
    provides: slot TOTP cifrado (totp_segredo.existe/_ler_totp/apagar)
provides:
  - "login com teto só por IP (sem balde global)"
  - "POST /auth/mfa/desativar exige senha atual + TOTP (403 senha, 400 código)"
  - "GET /auth/status constante e login sem conta com 401 genérico + Argon2 de isca em produção"
affects: [05-07 (frontend mfaAlterar com senha), 05-08]
tech-stack:
  added: []
  patterns: ["isca Argon2 sob demanda (functools.lru_cache)", "IS_PROD trocado por monkeypatch.setattr nos testes"]
key-files:
  created:
    - backend/tests/test_mfa_politica.py
    - backend/tests/test_status_publico.py
  modified:
    - backend/app/auth.py
    - backend/tests/test_login_429.py
    - backend/tests/test_access_revogavel.py
key-decisions:
  - "Produção: status constante {configurado: true}; dev/desktop/Android seguem honestos (RESEARCH Q2)"
  - "Produção: login sem conta = 401 genérico após Argon2 de isca (RESEARCH Q1)"
  - "Senha errada/ausente em mfa/desativar = 403, nunca 401 (o frontend leria 401 como sessão expirada)"
requirements-completed: [SEC-01, SEC-02, SEC-07]
status: complete
duration: ~40min
completed: 2026-12-20
commits: 4
plan_head_before: 6f897f83ed59c181400f735076cdb3db6b95a954
plan_head_after: 5221f72c81b4cb5bafc104c3696001b10ddc1bfa
actuals:
  tokens: 14000
  tasks: 3
  commits: 4
---

# Phase 5 Plan 05: MFA, login por IP e status opaco Summary

Teto de login só por IP, desativar MFA com senha + TOTP (403/400, senha antes do TOTP) e status/login opacos em produção com Argon2 de isca.

## Tasks

| Task | Commit | Resultado |
|------|--------|-----------|
| 1 (tracer) teto só por IP | c1106d4 | removido `30/minute` de chave constante; testes de 2 IPs e de 7 IPs x 5 tentativas |
| 2 desativar MFA | ed4d41e, 5221f72 | senha conferida antes do TOTP; 403 sem/errada, 400 código errado/repetido; `test_mfa_politica.py` (10 testes); 7 usos em `test_access_revogavel.py` enviam a senha |
| 3 status/login opacos | a180820 | `status` constante em produção; `_hash_isca`/`_verificar_isca`; 401 genérico sem conta em produção; 503 só fora dela |

`commits: 4` conta só os commits deste plano (o intervalo `plan_head_before..HEAD` também contém commits do plano 05-06, que roda em paralelo no mesmo checkout).

## Verificação executada

- `pytest tests/test_mfa_politica.py tests/test_status_publico.py tests/test_login_429.py tests/test_access_revogavel.py tests/test_login_mfa.py tests/test_cadastro.py tests/test_desktop_modo.py tests/test_totp_cifrado.py`: 105 passed.
- Venv de ordem aleatória (`/tmp/fcvenv12r`): mesmos arquivos + `test_desktop_boot.py`, `test_android_boot.py`, `test_limite_429.py`: 87 passed.
- `ruff check .`: limpo. A suíte completa fica para o gate 05-08.
- Mutações (arquivo commitado copiado para /tmp, mutado e restaurado por `cp`): recolocar o balde global quebra o teste de 7 IPs; 403 -> 401 quebra 3 testes; TOTP antes da senha quebra `test_senha_errada_vence_codigo_errado...`; remover `_verificar_isca` quebra o teste do espião; remover o ramo `IS_PROD` do status quebra o teste de status.

## Deviations from Plan

**1. [Rule 1 - Teste] A ordem senha-antes-do-TOTP não é observável pelo "código não consumido"**
- **Found during:** mutação da Task 2.
- **Issue:** o teste "código não é consumido quando a senha falha" passava mesmo com a ordem invertida: `_totp_ja_usado` grava via `_config_set`, mas `get_db` não faz commit quando a exceção HTTP sobe, então a gravação é desfeita pelo rollback.
- **Fix:** adicionado `test_senha_errada_vence_codigo_errado_e_a_senha_e_conferida_primeiro` (senha e código errados -> 403; na ordem invertida seria 400, oráculo do TOTP), que mata a mutação. O teste do código não consumido permanece como comportamento de contrato. Docstrings de `mfa_desativar` e do módulo de teste ajustados para dizer isso com precisão.
- **Files:** backend/app/auth.py, backend/tests/test_mfa_politica.py. **Commit:** 5221f72.

**2. [Rule 3 - Bloqueio transitório] Testes interferidos pela mutação do plano irmão**
- A primeira execução do Task 2 falhou (`database is locked`/IntegrityError nos gatilhos) porque o 05-06 estava mutando `024_totp_cifrado.sql` no checkout compartilhado. Reexecutado depois que ele restaurou o arquivo; nada alterado por mim. Por isso a fase RED das Tasks 2 e 3 não foi observada como falha isolada (os testes foram escritos junto da implementação e validados por mutação).

**3. Ledger do plano** criado depois do primeiro commit (base = pai de c1106d4); mesma base.

Nenhum stub, nenhum threat flag novo. Contrato para 05-07: `POST /auth/mfa/desativar` aceita `{codigo, senha}`; 403 para senha ausente/errada.

## Self-Check: PASSED

Arquivos criados e commits (c1106d4, ed4d41e, a180820, 5221f72) presentes no histórico.
