---
phase: 04-refatoracao-do-backend
plan: 03
subsystem: auth
tags: [secrets, jwt, fernet, fail-closed, snapshot]

requires:
  - phase: 03
    provides: backend desktop/Android que apaga os segredos do os.environ depois do import
provides:
  - "app/segredos.py: retrato imutavel e fail-closed dos segredos (carregar/atual/secret_key/modo_estrito)"
  - "auth e cripto sem segredo em constante de modulo (auth.SECRET_KEY e cripto._MASTER_KEY removidos)"
affects: [04-05 (inicializar() e DesktopGuard tardio), 04-06]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2  # proprios (dd166c5, 92e761c); o ledger plan_head_before..HEAD mede 4 porque 04-01 e 04-02 commitaram no mesmo checkout
plan_head_before: 2c016249c1fabc55e8d12fedcf9aebde2f13ef0e
plan_head_after: 92e761cb03f69e1b62e0c0b9bd81e4d88fba6bae

tech-stack:
  added: []
  patterns: ["retrato imutavel de configuracao tirado pelo boot, lido por acessor; falha fechada em modo estrito"]

key-files:
  created: [backend/app/segredos.py, backend/tests/test_segredos.py]
  modified: [backend/app/auth.py, backend/app/cripto.py, backend/app/main.py, backend/tests/test_cripto.py, backend/tests/test_auth_sessoes.py, backend/tests/test_access_revogavel.py, backend/tests/test_desktop_modo.py]

key-decisions:
  - "segredos e modulo folha (so os/threading/dataclasses): auth e cripto o importam sem ciclo"
  - "cripto.chave_mestra() apenas deriva do retrato; a recusa de chave default/curta e do boot e de segredos.secret_key()"
  - "main.py segue validando e migrando no import (interino); so passa a ler pelo retrato e a chamar segredos.carregar() antes de validar"

patterns-established:
  - "Segredo = retrato (segredos.atual()), nunca constante de modulo nem os.environ depois do boot"

requirements-completed: [DEBT-01]

duration: 15min
completed: 2026-12-20
status: complete
---

# Phase 4 Plan 03: Retrato de segredos lazy e fail-closed Summary

**`app/segredos.py` guarda um retrato imutavel dos segredos que sobrevive a limpeza do ambiente; JWT (7 pontos) e chave mestra Fernet leem por ele, e producao/desktop/android falham fechado em vez de cair na chave publica.**

## Accomplishments
- `segredos.py` (folha): `Segredos` frozen, `carregar()`, `descartar()`, `atual()`, `secret_key()`, `modo_estrito()`; em modo estrito `atual()` sem retrato e `secret_key()` com chave default/curta levantam `RuntimeError` (mensagem nomeia a variavel, nunca o valor); em dev carrega sob demanda.
- `auth.py`: `SECRET_KEY`/`SECRET_KEY_DEFAULT` removidos; as 7 assinaturas/verificacoes usam `segredos.secret_key()`; `IS_PROD`/`MODO_DESKTOP` usam `ENV_PRODUCAO`/`MODOS_EMBUTIDOS`.
- `cripto.py`: `_MASTER_KEY` removida; `_master_key(explicita, secret)` pura com a MESMA formula; `chave_mestra()` deriva do retrato.
- `main.py`: `segredos.carregar()` antes de `_validar_ambiente()`; validacoes leem o retrato com as mesmas mensagens.
- Testes: `test_segredos.py` (23 casos), derivacao Fernet fixada com valor literal, testes de sessao/cripto/desktop adaptados.

## Task Commits
1. **Task 1 (tracer): retrato + auth + main** - `dd166c5` (feat)
2. **Task 2: chave mestra Fernet lazy** - `92e761c` (refactor)

## Decisions Made
Ver key-decisions. Um caso parametrizado do plano usava o valor "curta" como chave curta, mas a mensagem de erro contem a palavra "curta"; usei `"s3gr3d0-c0rt0"` para que a asserção "valor ausente da mensagem" seja significativa.

## Deviations from Plan
None funcional. O valor de teste citado acima foi ajustado (Rule 1 - bug no proprio teste planejado).

## Verification run
- Task 1 automated: 100 passed (`test_segredos`, `test_auth_sessoes`, `test_access_revogavel`, `test_login_mfa`, `test_desktop_modo`, `-k "not cripto"`).
- Mutacao: `atual()` carregando incondicionalmente em modo estrito faz 4 testes de `test_segredos.py` falharem; revertido.
- Task 2 automated: 42 passed (`-k "cripto or segredos"`).
- Suite completa do backend no checkout compartilhado: 832 passed, 1 skipped.
- `ruff check` nos 9 arquivos deste plano: limpo. `ruff check .` completo tem 6 F401 em `tests/test_if_match_rotas.py` (arquivo do plano 04-01, fora do escopo).
- Greps de aceitacao: `^SECRET_KEY = ` em auth.py = 0; `auth.SECRET_KEY` em tests = 0; `_MASTER_KEY` em app/tests = 0.

## Issues Encountered
`ruff check .` global falha por arquivos de outro plano em andamento (04-01); nao tratado aqui (escopo).

## Known Stubs
None.

## Threat Flags
None - sem nova superficie; T-04-06/07/08 mitigados (fail-closed, mensagens sem valor, derivacao fixada por teste).

## Next Phase Readiness
04-05 pode trocar `segredos.carregar()` no import por `inicializar()` e o `DesktopGuard` por guarda tardia lendo `segredos.atual()` (`token_desktop`, `porta_desktop` ja estao no retrato).

## Self-Check: PASSED
Arquivos criados existem; `dd166c5` e `92e761c` sao ancestrais de HEAD.
