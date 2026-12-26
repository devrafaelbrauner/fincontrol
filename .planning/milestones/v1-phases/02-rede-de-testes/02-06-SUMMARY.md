---
phase: 02-rede-de-testes
plan: 06
subsystem: backend-testes
tags: [pytest, cripto, setup_user, gerar_vapid, TEST-04]
requires: []
provides:
  - "Teste direto de cripto.py, setup_user.py e gerar_vapid.py"
affects: [fase-04-refactor-main, fase-05-sec-04-totp-cifrado]
tech-stack:
  added: []
  patterns: ["monkeypatch de getpass/input + capsys para CLIs", "troca de _MASTER_KEY por monkeypatch em vez de reload"]
key-files:
  created:
    - backend/tests/test_cripto.py
    - backend/tests/test_setup_user.py
    - backend/tests/test_gerar_vapid.py
  modified: []
decisions:
  - "Sessão derrubada por setup_user é provada pelo 401 do /auth/refresh com o refresh antigo, não pelo valor de refresh_version (já coberto em test_auth_sessoes)"
metrics:
  duration: "~15min"
  completed: 2026-12-19
status: complete
actuals:
  tokens: 4500
  tasks: 3
  commits: 3
plan_head_before: 90080e5967db8e95ccb15fc43f39d7d342f535b7
plan_head_after: 07c7137
requirements-completed: [TEST-04]
---

# Phase 2 Plan 06: Testes diretos de cripto, setup_user e gerar_vapid Summary

Três arquivos de teste novos (7 + 8 + 5 = 20 testes) cobrem a cifra Fernet com derivação da master key, o CLI de recuperação de acesso (política de senha, 2FA, sessões, cancelamento) e o par VAPID (formato, derivação pública/privada, aceite pelo py_vapid), sem tocar em código de produção.

## Tasks

| Task | Commit | Resultado |
|------|--------|-----------|
| 1 (tracer) venv 3.12 + test_cripto.py | 0c99329 | 7 testes; `/tmp/fcvenv12` (Python 3.12.14) já existia e foi reutilizado |
| 2 test_setup_user.py | b293a21 | 8 testes (caso de cancelamento parametrizado em 2) |
| 3 test_gerar_vapid.py | 07c7137 | 5 testes |

## Verificação

- `pytest tests/test_cripto.py tests/test_setup_user.py tests/test_gerar_vapid.py` → 20 passed.
- `ruff check .` (backend) → verde.
- `git diff --name-only 76f1ae4 -- backend/app` → vazio.
- Sanidade de mutação em `setup_user.py` (revertida com `git checkout --`): sem o `DELETE` do `totp_secret`, `test_2fa_desativado_apaga_o_segredo_antigo` falha; sem `_bump_refresh_version(conn)`, `test_sessoes_abertas_deixam_de_valer` falha (200 em vez de 401).

## Deviations from Plan

None - plan executed exactly as written. (O caso de sessões foi escrito com um token de login único e uma checagem de controle na tabela `refresh_tokens`, em vez de rotacionar via /refresh, para o 401 só poder vir do `main()`.)

## Findings

- `gerar_vapid.py` usa `__import__("cryptography")...` e `import base64` dentro de `main()`: funciona, mas é código esquisito; deixado como está (produção fora de escopo).
- `SENHA` do conftest (`segredo-de-teste-123`) não cumpre a política do `_validar_senha` (sem caractere especial); o login não valida política, então não afeta os testes. Os testes de `setup_user` usam uma senha própria válida.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- backend/tests/test_cripto.py, test_setup_user.py, test_gerar_vapid.py presentes.
- Commits 0c99329, b293a21, 07c7137 são ancestrais do HEAD.
