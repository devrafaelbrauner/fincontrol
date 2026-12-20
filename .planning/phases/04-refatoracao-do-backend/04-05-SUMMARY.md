---
phase: 04-refatoracao-do-backend
plan: 05
subsystem: backend-boot
tags: [boot, inicializar, lifespan, desktop-guard, vapid, import-puro]
status: complete

requires:
  - phase: 04-03
    provides: app/segredos.py (retrato imutavel dos segredos, fail-closed)
provides:
  - "app/inicializacao.py: inicializar() idempotente (retrata -> valida -> migra -> avisa) e as validacoes movidas de main.py"
  - "import app.main puro: sem diretorio/banco, sem migrate, sem validacao, sem leitura de SECRET_KEY/FERNET_KEY/DESKTOP_TOKEN/VAPID_PRIVATE"
  - "GuardaDesktopTardia: DesktopGuard construido no primeiro escopo http/websocket a partir do retrato"
  - "push.vapid_privada(): chave VAPID privada lida do retrato, nao do ambiente no import"
affects: [04-06]

actuals:
  tokens: 21000
  tasks: 3
  commits: 2  # proprios (9202739, 64138c0); o ledger plan_head_before..HEAD inclui o commit docs do 04-04, que roda no mesmo checkout
plan_head_before: 8b0d8e41b3d287865a1f001658d896268022b085
plan_head_after: 64138c08d8338e89c964914b92817fa6ca83c1a0

tech-stack:
  added: []
  patterns: ["fronteira de boot explicita: inicializar() chamada pelo lifespan, desktop.py, android.py e conftest", "middleware ASGI tardio que le o retrato no primeiro escopo http"]

key-files:
  created: [backend/app/inicializacao.py, backend/tests/test_boot_sem_efeitos.py]
  modified: [backend/app/main.py, backend/app/desktop.py, backend/app/android.py, backend/app/routers/push.py, backend/tests/conftest.py, backend/tests/test_push_allowlist.py, backend/tests/test_desktop_modo.py, backend/tests/test_android_boot.py]

key-decisions:
  - "inicializar() descarta o retrato em qualquer falha (BaseException) e so marca _feito apos o sucesso: nova tentativa permitida, acessores estritos levantam depois de config recusada"
  - "A validacao roda ANTES de migrate(): config recusada nao cria diretorio nem banco"
  - "Falha de boot no VPS passa de saida 1 (import) para 3 (lifespan do uvicorn); systemd Restart=on-failure e deploy.sh nao dependem do codigo"
  - "Tasks 2 e 3 commitadas juntas: ambas escrevem no mesmo arquivo test_boot_sem_efeitos.py"

requirements-completed: [DEBT-01]

duration: 25min
completed: 2026-12-20
---

# Phase 4 Plan 05: inicializar() como fronteira de boot Summary

**`import app.main` virou puro: `inicializar()` (validar → retratar → migrar → avisar, idempotente) é a única porta de boot, chamada pelo lifespan (VPS), por `desktop.py`, por `android.py` e pelo `conftest.py`, com a guarda do desktop construída tardiamente a partir do retrato dos segredos.**

## Tasks

| Task | Descricao | Commit |
|------|-----------|--------|
| 1 (tracer) | `inicializacao.py`; `main.py` sem efeitos no import + `GuardaDesktopTardia`; desktop, Android, conftest e testes de boot ajustados | 9202739 |
| 2 | `push.vapid_privada()`; teste de pureza de import (gravador de leituras de `os.environ`, 3 ambientes); contrato de `inicializar()` | 64138c0 |
| 3 | Boot real `uvicorn app.main:app` (migra no lifespan antes de servir; producao sem segredos sai com 3 e sem banco); guarda tardia (401/200, falha fechada sem retrato) | 64138c0 |

## Verificacao executada

- `tests/test_desktop_boot.py test_desktop_modo.py test_desktop_guard.py test_android_boot.py test_cors_nativo.py test_limite_corpo.py test_login_mfa.py`: 168 passed.
- `tests/test_boot_sem_efeitos.py test_push_allowlist.py test_lembretes.py`: 42 passed, 1 skipped.
- Suite completa do backend: **904 passed, 1 skipped**; `ruff check .` limpo.
- Mutacoes (arquivos ja commitados, restaurados por `cp`): `os.environ.get("FINCONTROL_VAPID_PRIVATE")` no escopo de modulo de `push.py` derruba os 3 testes de pureza; `_feito = True` antes do `migrate()` derruba o teste de falha/retentativa.

## Deviations from Plan

None - plan executed exactly as written. Tasks 2 e 3 compartilham `test_boot_sem_efeitos.py`, entao foram commitadas num unico commit.

## Deferred Issues

- Ordem aleatoria (`/tmp/fcvenv12r`): `tests/test_desktop_modo.py::test_cadastro_so_com_banco_vazio_e_sem_cookie` falha (409 em vez de 201) por dependencia de ordem entre testes do modulo. **Pre-existente**: reproduzido em worktree no commit anterior ao plano (8b0d8e4), mesma falha; passa em ordem de arquivo. Fora do escopo (nao causado por este plano).

## Known Stubs

None.

## Threat Flags

None - sem novas superficies de rede/auth; a guarda tardia falha fechada (T-04-14) e `inicializar()` descarta o retrato em falha (T-04-15).

## Self-Check: PASSED

- `backend/app/inicializacao.py`, `backend/tests/test_boot_sem_efeitos.py`: presentes.
- Commits 9202739 e 64138c0: ancestrais de HEAD.
