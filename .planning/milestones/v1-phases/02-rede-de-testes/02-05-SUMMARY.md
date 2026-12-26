---
phase: 02-rede-de-testes
plan: 05
subsystem: testing
tags: [pytest, slowapi, rate-limit, auth]
requires: []
provides:
  - fixture única `limiter_ligado` em backend/tests/conftest.py
  - tabela "quem desliga e quem liga o limiter" na docstring de `banco_limpo`
  - backend/tests/test_login_429.py (teto de força bruta de /auth/login)
affects: [fase 5 SEC-02 (teto de login)]
tech-stack:
  added: []
  patterns: [fixture central de limiter; `ia_sem_rede` depende de `limiter_ligado`]
key-files:
  created: [backend/tests/test_login_429.py]
  modified:
    - backend/tests/conftest.py
    - backend/tests/test_limite_429.py
    - backend/tests/test_ia_limite.py
    - backend/tests/test_importador.py
key-decisions:
  - "Fixtures locais de IA viraram `ia_sem_rede(monkeypatch, limiter_ligado)`: só falsificam o OpenRouter, a regra de reset fica no conftest"
  - "test_login_429 não afirma qual decorador (5/min por IP ou 30/min global) disparou"
requirements-completed: [TEST-03]
status: complete
commits: 3
plan_head_before: de8217d37e88f91d27d3618968f93e2e620b09b7
plan_head_after: e9cc337775ff21ee821ce89a3c30e70a6e6ca92a
actuals:
  tokens: 6000
  tasks: 3
  commits: 3
completed: 2026-12-19
---

# Phase 2 Plan 05: limiter_ligado e login 429 Summary

Fixture única `limiter_ligado` no `conftest.py` e `test_login_429.py` provando 429 + `Retry-After: 60` + `detail` em português no `/auth/login` com o limiter ligado.

## Tasks

| Task | Commit | Resultado |
|------|--------|-----------|
| 1 (tracer) | 1b2c2d7 | fixture central + teste da 6ª tentativa 429 no venv 3.12 |
| 2 | 5a798a4 | três cópias locais removidas; tabela do limiter na docstring de `banco_limpo` |
| 3 | e9cc337 | mais 3 testes de login (conta tentativas, volta após `reset()`, tentativa certa dentro do limite sem `Retry-After`) |

(`commits: 3` é a contagem dos commits deste plano; `git rev-list` de `plan_head_before` até `plan_head_after` dá 4 porque o plano 02-01 commitou em paralelo no mesmo checkout.)

## Verification

- `pytest tests/test_login_429.py tests/test_limite_429.py tests/test_ia_limite.py tests/test_importador.py tests/test_access_revogavel.py tests/test_webauthn.py` em /tmp/fcvenv12 (3.12): 96 passed (antes do Task 3; test_login_429 sozinho: 4 passed depois).
- `ruff check .` (backend): verde. Uma única `def limiter_ligado` em backend/tests.
- Mutação de sanidade: `@limiter.limit("5/minute")` por IP de /auth/login (auth.py L383) trocado por `50/minute` deixou 3 dos 4 testes vermelhos (força bruta, conta tentativas, volta após reset); revertido com `git checkout -- backend/app/auth.py`; `git diff --name-only 76f1ae4 -- backend/app` vazio.

## Notes for later phases

- Fase 5 (SEC-02) deve acrescentar o caso do teto global (30/minuto, `key_func` fixa "login") sem alterar estes testes.
- Observação: com a mutação `50/minute`, o teto global de 30/min ainda protege; os testes vermelhos porque 5 tentativas por IP deixam de barrar. A divisão IP/global fica para SEC-02.

## Deviations from Plan

- [Rule 1 - ajuste] O Task 1 foi commitado sem `from .conftest import SENHA` (F401: ainda não usado); o import entrou no Task 3.

## Known Stubs

None.

## Self-Check: PASSED
Arquivos e commits 1b2c2d7, 5a798a4, e9cc337 existem; backend/app inalterado.
