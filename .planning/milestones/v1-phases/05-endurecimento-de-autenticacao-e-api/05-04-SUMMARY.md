---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 04
subsystem: auth
tags: [webauthn, passkey, fastapi, react, enumeration-oracle, hmac]
requires:
  - phase: 05-01
    provides: segredos.ambiente(), segredos.ENV_PRODUCAO, segredos.secret_key()
provides:
  - "webauthn_routes._id_isca() -> bytes (HMAC-SHA256 da SECRET_KEY, estável)"
  - "POST /auth/webauthn/login/begin: 200 uniforme com passkey, sem passkey e sem conta"
  - "POST /auth/webauthn/login/finish: sem 503; token de isca termina em 401 'Passkey desconhecida'"
  - "GET /auth/webauthn/status constante {cadastrado: true}"
  - "Login.tsx sem temPasskey: senha sempre + botão 'Entrar com passkey' fora do modo local"
affects: [05-05, 05-08]
status: complete
commits: 2
plan_head_before: eb5a1bd
plan_head_after: 472ae8d
actuals:
  tokens: 12000
  tasks: 3
  commits: 2
tech-stack:
  added: []
  patterns: ["id-isca determinístico (HMAC) para resposta uniforme em rota pública", "fixture zera o limiter (reset antes e depois do yield) em arquivo com limiter ligado"]
key-files:
  created: []
  modified:
    - backend/app/webauthn_routes.py
    - backend/tests/test_webauthn.py
    - frontend/src/passkeys.ts
    - frontend/src/pages/Login.tsx
    - frontend/src/pages/Login.test.tsx
key-decisions:
  - "Status constante em true (não false): bundles antigos em cache seguem mostrando o botão de passkey, que cai na isca; senha sempre disponível"
  - "login_finish perde _exigir_configurado; register/begin e register/finish (autenticadas) mantêm"
  - "As Tasks 1 e 2 (mesmos arquivos de backend, testes entrelaçados) foram commitadas juntas"
completed: 2026-12-20
requirements-completed: [SEC-07]
---

# Phase 5 Plan 04: Passkey opaca (SEC-07) Summary

`login/begin` responde 200 com o mesmo formato com passkey, sem passkey e sem conta (id-isca HMAC da SECRET_KEY, estável), `login/finish` com isca termina em 401, `webauthn/status` é constante e o `Login.tsx` não depende mais de nenhum booleano de passkey.

## Tasks

| Task | Resultado | Commit |
|------|-----------|--------|
| 1 (tracer) login/begin uniforme + isca + finish sem 503 | feito | f76c56b |
| 2 status constante + `segredos.ambiente()` em `_eh_producao` | feito (mesmo commit da Task 1) | f76c56b |
| 3 Login.tsx/passkeys.ts sem `temPasskey` | feito | 472ae8d |

## Verificação executada

- `pytest tests/test_webauthn.py` (19 passed), também no venv de ordem aleatória `/tmp/fcvenv12r`; `pytest tests` completo: 944 passed, 1 skipped; `ruff check .` limpo.
- Frontend: `vitest run` completo 324 passed; `tsc --noEmit` e `npm run lint` limpos.
- Mutações (arquivo commitado copiado para /tmp, mutado, restaurado por `cp`): isca com `secrets.token_bytes(32)` -> `test_id_isca_e_estavel_entre_chamadas` falha; status `false` -> teste do status falha; `_exigir_configurado` de volta em `login_finish` -> `test_login_finish_com_token_de_isca_e_401[False]` falha; botão de passkey desligado em `Login.tsx` -> 2 testes de Login falham.
- Gates de aceitação: `Nenhuma passkey cadastrada` 0 no backend, `_exigir_configurado` 3 ocorrências, `hmac` >= 2, `temPasskey`/`comPasskey`/`login-senha` 0 no frontend, `auth.limiter.reset()` 2 vezes na fixture.

## Deviations from Plan

None - plan executed as written. A mutação do `auth.limiter.reset()` (remoção da fixture) não foi exercitada.

## Notes

- Docs que ainda descrevem o contrato antigo (`CHANGELOG.md:207`, item aberto em `MELHORIAS.md:286`) pertencem ao plano 05-08.
- `test_android_boot.py`/`test_desktop_modo.py` listam `/auth/webauthn/status` como rota pública e seguem verdes.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Arquivos modificados existem; commits f76c56b e 472ae8d são ancestrais de HEAD.
