---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 01
subsystem: backend-boot
tags: [sec-03, env, boot, fail-closed]
requires: []
provides:
  - "segredos.ambiente() -> str | None (leitura única de FINCONTROL_ENV)"
  - "inicializar() recusa ambiente ausente fora dos modos embutidos"
  - "conftest com FINCONTROL_ENV=dev explícito (planos 05-02..05-07 herdam)"
affects: [backend/app/segredos.py, backend/app/inicializacao.py, backend/app/auth.py]
tech-stack:
  added: []
  patterns: ["ambiente ausente = estrito (falha fechada)"]
key-files:
  created: []
  modified:
    - backend/app/segredos.py
    - backend/app/inicializacao.py
    - backend/app/auth.py
    - backend/tests/conftest.py
    - backend/tests/test_boot_sem_efeitos.py
    - backend/tests/test_segredos.py
    - README.md
    - deploy/.env.example
    - frontend/scripts/apk-teste.sh
    - deploy/preflight.sh
decisions:
  - "Valores desconhecidos de FINCONTROL_ENV (staging) não são recusados; só a ausência (CONTEXT)."
  - "Checagem em _validar_ambiente (inicializar), não no import: app.main segue puro."
status: complete
commits: 2
plan_head_before: a9c2ee117c8bda38192364effa50b0f3996f17cc
plan_head_after: fe833047a765f33c12c22eb685426f5c6145451a
actuals:
  tokens: 12000
  tasks: 2
  commits: 2
requirements-completed: [SEC-03]
---

# Phase 5 Plan 01: FINCONTROL_ENV obrigatório Summary

Backend recusa subir sem `FINCONTROL_ENV` (fora de desktop/android) com `RuntimeError`/saída 3 antes de criar diretório ou banco; `modo_estrito()` trata ambiente ausente como estrito; todo o ferramental de dev declara `FINCONTROL_ENV=dev`.

## Tasks

| Task | Commit | Resultado |
|------|--------|-----------|
| 1 (tracer) | 25fac4e | `segredos.ambiente()`, `modo_estrito()` estrito para ausente, `auth.ENV = segredos.ambiente() or ""`, `_validar_ambiente` recusa com a mensagem exata do plano, conftest `FINCONTROL_ENV=dev`, testes de boot (in-process, branco, embutido, uvicorn real saída 3) |
| 2 | fe83304 | `test_segredos` (ambiente(), `("", "")`→estrito, `atual()` sem retrato falha fechado), README, `.env.example`, `apk-teste.sh`, `preflight.sh gen` |

## Verification run

- RED confirmado antes do GREEN: 3 testes de ambiente ausente falharam (returncode 0 / uvicorn não saiu).
- Mutação: com a checagem de `_validar_ambiente` desativada (`if False:`), os 3 testes de ambiente ausente falham; arquivo restaurado do commit (cópia em /tmp).
- `pytest tests/test_boot_sem_efeitos.py tests/test_segredos.py`: 48 passed. Random-order (venv /tmp/fcvenv12r) `test_segredos.py`: 33 passed.
- `pytest tests/test_android_boot.py tests/test_anexos.py tests/test_desktop_boot.py tests/test_desktop_modo.py` (demais testes com subprocesso): 105 passed.
- `ruff check .` limpo; `bash -n` em `apk-teste.sh` e `preflight.sh` ok.
- Suíte completa não rodada (gate final do 05-08).

## Deviations from Plan

**1. [Advisory do plan-checker] `deploy/preflight.sh` alterado**
- O plano dizia que `preflight.sh` não muda; por advisory da orquestração, o eco de `gen` agora diz que trocar a `FERNET_KEY` também invalida o segredo do 2FA (login). Só texto, a validação não mudou.

**2. Branch**: commits feitos em `main` (checkout compartilhado conforme o contrato da wave, sem worktree isolado).

**3. Commit 25fac4e inclui só os arquivos do Task 1; `test_segredos.py` ficou com 3 falhas entre os commits 1 e 2** (previsto pelo plano; resolvido no Task 2).

Nenhum outro teste precisou de `FINCONTROL_ENV="dev"` no ambiente de subprocesso.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Arquivos modificados presentes; commits 25fac4e e fe83304 são ancestrais de HEAD.
