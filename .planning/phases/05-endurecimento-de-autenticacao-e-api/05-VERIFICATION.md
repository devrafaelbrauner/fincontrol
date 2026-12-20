---
phase: 05-endurecimento-de-autenticacao-e-api
verified: 2026-12-20T15:38:45Z
status: passed
score: 6/6 must-haves verified
covered_files:
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-01-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-01-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-02-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-02-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-03-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-03-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-04-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-04-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-05-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-05-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-06-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-06-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-07-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-07-SUMMARY.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-08-PLAN.md
  - .planning/phases/05-endurecimento-de-autenticacao-e-api/05-08-SUMMARY.md
  - CHANGELOG.md
  - README.md
  - backend/app/auth.py
  - backend/app/inicializacao.py
  - backend/app/migrations/024_totp_cifrado.sql
  - backend/app/openrouter.py
  - backend/app/routers/calendario.py
  - backend/app/routers/ia.py
  - backend/app/segredos.py
  - backend/app/setup_user.py
  - backend/app/totp_segredo.py
  - backend/app/webauthn_routes.py
  - backend/tests/conftest.py
  - backend/tests/test_boot_sem_efeitos.py
  - backend/tests/test_ia_erros.py
  - backend/tests/test_ics.py
  - backend/tests/test_login_429.py
  - backend/tests/test_mfa_politica.py
  - backend/tests/test_segredos.py
  - backend/tests/test_setup_user.py
  - backend/tests/test_status_publico.py
  - backend/tests/test_totp_cifrado.py
  - backend/tests/test_webauthn.py
  - deploy/.env.example
  - deploy/README.md
  - deploy/preflight.sh
  - frontend/scripts/apk-teste.sh
  - frontend/src/api.test.ts
  - frontend/src/api.ts
  - frontend/src/pages/Config.tsx
  - frontend/src/pages/Login.test.tsx
  - frontend/src/pages/Login.tsx
  - frontend/src/passkeys.ts
  - macos/Sources/main.swift
covered_digest: "v4:sha256:8759755cf58ece98015e979cb21375df4183d0d2ad1940cb3d634190acaa884f"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 5: Endurecimento de Autenticação e API Verification Report

**Phase Goal:** Contas, segredos e respostas do backend não permitem que um token roubado, um atacante ou o provedor de IA exponham ou tranquem os dados do dono
**Verified:** 2026-12-20T15:38:45Z
**Status:** passed
**Re-verification:** No — initial verification

Método: o SUMMARY não foi usado como evidência. Cada critério foi exercitado contra o código real, com
processos reais (uvicorn em subprocesso, `env -i`), bancos construídos e mutados só em cópias em `/tmp/p5v`,
e mutação do código em uma cópia de `backend/` para provar que os testes da fase falham quando o
comportamento é removido. Nenhum arquivo rastreado foi alterado (`git status` limpo, salvo `.planning/state.json` pré-existente).

## Goal Achievement

### Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|--------------------|--------|----------|
| 1 | Desativar MFA sem senha, ou só com TOTP, é recusado (403); senha conferida primeiro; há teste de `/auth/mfa/*` | ✓ VERIFIED | `auth.py:mfa_desativar` confere `body.senha`/`senha_hash` e `ph.verify` antes de `_ler_totp`/`_totp_ja_usado`; 403 para ausente/errada. `tests/test_mfa_politica.py` (fluxo iniciar/confirmar/status/desativar, 403 sem senha, senha errada vence código errado, código não é queimado quando a senha falha, 429 na 6ª, 503 com slot ilegível). Mutações na cópia: ordem TOTP-antes-da-senha, senha dispensada e só-senha-sem-TOTP — as três derrubam o teste. |
| 2 | Teto de login só por IP: um 2º IP entra depois de o 1º esgotar; 429 traz `Retry-After` | ✓ VERIFIED | `auth.py:login` tem só `@limiter.limit("5/minute")`; balde global removido. `test_login_429.py`: IP A esgota (5×401, 6ª 429, `Retry-After: 60`), IP B (`TestClient(client=(ip,porta))`) entra 200; 7 IPs × 5 tentativas = 35×401 sem 429. Mutação (reintroduzir `30/minute` de chave constante) derruba o teste. Confirmado também por HTTP real em produção: 429 com `retry-after: 60` e corpo `{"detail":"Muitas tentativas…"}`. |
| 3 | Subir sem `FINCONTROL_ENV` (não embutido) falha com mensagem clara e sem criar banco | ✓ VERIFIED | `uvicorn app.main:app` real com `env -i`: `RuntimeError: FINCONTROL_ENV ausente: defina FINCONTROL_ENV=production … ou FINCONTROL_ENV=dev …`, "Application startup failed", exit 3, diretório de dados NÃO criado (também com `FINCONTROL_ENV="  "`). Com `dev` sobe e cria o banco. Modo embutido (desktop/android) isento: `test_boot_sem_efeitos.py::test_modo_embutido_sem_ambiente_sobe`. `-k desktop` 118 passed; `test_desktop_boot/android_boot/desktop_modo/desktop_guard/versao` 154 passed. |
| 4 | Migration 024 + backfill: `totp_secret` cifrado em repouso; login com MFA segue funcionando; teste usa cópia de banco | ✓ VERIFIED | Banco pré-024 construído (migrations <024 + TOTP em texto plano), copiado com `backup`, boot real por uvicorn na cópia: log "TOTP em texto plano cifrado (2 slot(s))", `config` passa a ter `totp_secret_enc`/`totp_secret_pendente_enc` (Fernet), chaves planas sumiram, `grep` do segredo no `.db`/`-wal` = 0 ocorrências (secure_delete + checkpoint TRUNCATE); original intocado (sha256). Login HTTP: senha sem código → 401 `codigo_totp_necessario`; senha + TOTP do segredo antigo → 200 com token. Chave Fernet errada na cópia migrada: login com senha certa → 503 "MFA indisponível…" (não "sem MFA"); senha errada/e-mail errado → 401 (503 nunca é sinal pré-autenticação). Chave malformada num banco pré-024: boot falha ("FINCONTROL_FERNET_KEY inválida: o 2FA não foi cifrado"), exit 3, texto plano MANTIDO; novo boot com chave certa conclui o backfill. Gatilhos: INSERT, upsert `ON CONFLICT`, `INSERT OR REPLACE` e rename de outra chave para `totp_secret`/`totp_secret_pendente` abortam com `IntegrityError`; update do slot cifrado passa. Mutações (retirar conferência de releitura; retirar gatilhos; engolir `TotpIndisponivel`) derrubam `test_totp_cifrado.py`. Nenhum outro código lê o texto plano (grep). |
| 5 | Erros do provedor de IA: mensagem fixa ao cliente, detalhe só no log | ✓ VERIFIED | 12 rotas de `ia.py` passam por `_falha_ia` (502 com texto fixo por rota; sem chave → mensagem acionável fixa). Detalhe sanitizado (`_sanitizar`: chave exata e `sk-…`) em `openrouter.py`; resposta 200 sem `choices` resume sem despejar o dicionário. `test_ia_erros.py` parametrizado nas 12 rotas com sentinela: ausente na resposta, presente no log `uvicorn.error`; chave não aparece no log. Mutação (`str(erro)` no 502) derruba o teste. Os `HTTPException(400, str(e))` restantes são validação de competência, não do provedor. |
| 6 | `/auth/status` e `/auth/webauthn/status` não revelam conta/passkey; `login/begin` uniforme; `.ics` → 429 | ✓ VERIFIED | Produção, uvicorn real, dois bancos (com conta e sem conta): `/auth/status` = `{"configurado":true}` nos dois; `/auth/webauthn/status` = `{"cadastrado":true}` nos dois; `login/begin` 200 com mesma forma e mesmo id-isca estável (entre servidores e chamadas); login sem conta = 401 "E-mail ou senha incorretos" idêntico ao de senha errada (isca Argon2); cadastro 403. Em dev o status segue honesto (teste). `.ics`: 10×404 e depois 429 com `retry-after: 60` (inclusive token inexistente). Mutações (status honesto em prod; sem `@limiter` no feed) derrubam `test_status_publico.py` / `test_ics.py`. |

**Score:** 6/6 truths verified (0 present-but-behavior-unverified)

### Decisões do 05-CONTEXT conferidas

- SEC-07 login do app sem `temPasskey`: `Login.tsx` sempre mostra o formulário de senha e (fora do modo local) botão de passkey que não consulta booleano; `passkeys.ts:temPasskey` removida; cadastro pela UI só aparece quando `/auth/status` devolve `false` (dev/local) — em produção é constante `true`, link some. `Login.test.tsx` e `api.test.ts` atualizados.
- SEC-01 UI: `Config.tsx` ganhou o campo "Senha atual (para desativar)" (`required`), `mfaAlterar("desativar", codigo, senha)`. Verificado com teste descartável (renderizou `Config`, digitou código+senha, `mfaAlterar` chamado com `("desativar","123456","minha-senha")`; sem senha o envio é bloqueado) — arquivo removido depois.
- SEC-06 / SEC-07 .ics: limiter compartilhado (`from ..auth import limiter`), 10/min por IP.
- Contrato público: `app.openapi()` do commit-base (`332a7ba`) vs HEAD difere só em versão e docstrings — nenhum path, parâmetro ou schema novo/alterado. Mudanças de comportamento são as listadas no CONTEXT (403 com senha, 502 fixo, status constante, `login/begin` 200 uniforme).
- Fora de escopo respeitado: `git diff 332a7ba HEAD` não toca `.github/`, `requirements*.txt|lock`, `package.json`/`package-lock.json` nem `src-tauri/` (lock/CI inalterados). SEC-05/08..12 não tocados.

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `backend/app/totp_segredo.py` | ✓ VERIFIED | substantivo (slots cifrados, `existe` ≠ `ler`, `cifrar_legado` transacional com releitura) e ligado (`auth.py`, `inicializacao.py`, `setup_user.py`) |
| `backend/app/migrations/024_totp_cifrado.sql` | ✓ VERIFIED | só gatilhos (aditiva); aplicada pelo `migrate()` real |
| `backend/app/segredos.py` / `inicializacao.py` | ✓ VERIFIED | `ambiente()` sem default; recusa antes de tocar o banco |
| `backend/app/openrouter.py`, `routers/ia.py`, `routers/calendario.py` | ✓ VERIFIED | ver SC 5/6 |
| `backend/app/webauthn_routes.py` | ✓ VERIFIED | id-isca HMAC estável; status constante |
| `frontend/src/pages/{Login,Config}.tsx`, `api.ts`, `passkeys.ts` | ✓ VERIFIED | ver acima |
| Testes novos (`test_mfa_politica`, `test_totp_cifrado`, `test_ia_erros`, `test_status_publico`, + extensões) | ✓ VERIFIED | todas as 10 mutações aplicadas na cópia foram detectadas (ver SC 1–6) |

`gsd-tools verify.artifacts`: 8/8 planos `all_passed: true`.

### Key Link Verification

`verify.key-links` devolveu `verified:false / "Target not referenced in source"` em todos os planos: é limitação da ferramenta (procura o caminho do arquivo-alvo como texto no fonte, mas Python/TS importam por nome de módulo). Conferido à mão:

| From | To | Via | Status |
|------|----|-----|--------|
| `auth.py` | `segredos.py`, `totp_segredo.py` | `from . import segredos, totp_segredo`; `ENV = segredos.ambiente()`; `login`/`mfa_*` usam `totp_segredo.existe/ler/gravar/apagar` | WIRED |
| `inicializacao.py` | `totp_segredo.py` | `_cifrar_totp_legado()` chamada em `inicializar()` após `migrate()` (observado no log do boot real) | WIRED |
| `routers/ia.py` | `openrouter.py` | `except OpenRouterError as e: raise _falha_ia(rota, e)` nas 12 rotas | WIRED |
| `routers/calendario.py` | `auth.py` | `from ..auth import limiter` + `@limiter.limit("10/minute")` | WIRED |
| `webauthn_routes.py` | `segredos.py` | `from . import segredos` (ambiente + chave do HMAC da isca) | WIRED |
| `Config.tsx` | `api.ts` | `import { api, mfaAlterar }`; `mfaAlterar("desativar", mfaCodigo, mfaSenha)` | WIRED |
| `Login.tsx` | `passkeys.ts` | `entrarComPasskey` importado e usado | WIRED |
| `api.ts` | `auth.py` | `POST /auth/mfa/desativar` com `{codigo, senha}` → `CodigoBody` | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| login com MFA | semente TOTP | `config.totp_secret_enc` → `cripto.descriptografar` | sim (login 200 com TOTP do segredo migrado) | ✓ FLOWING |
| `/auth/mfa` ativo | `totp_segredo.existe` | linha em `config` | sim | ✓ FLOWING |
| 502 de IA | mensagem | tabela `_MENSAGENS_IA` (fixa, por desígnio); detalhe → `_log.warning` | n/a | ✓ |

### Behavioral Spot-Checks / Execução

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Boot sem `FINCONTROL_ENV` | `env -i … uvicorn app.main:app` | exit 3, mensagem clara, sem diretório de dados | ✓ PASS |
| Backfill + login MFA em cópia pré-024 | uvicorn real + `httpx` | 401 → 200; plano sumiu do `.db`/`-wal` | ✓ PASS |
| Chave errada / malformada | idem | 503 / boot aborta com plano mantido | ✓ PASS |
| Status/begin/login/ics em produção | uvicorn real, 2 bancos | respostas idênticas; 429 + Retry-After | ✓ PASS |
| Suíte backend completa (cópia, sem aleatoriedade) | `pytest -q -p no:randomly` | 970 passed + 4 falhas apenas de `test_versao.py` por a cópia não ter a raiz do repo; esses 4 testes + `test_desktop_boot/android_boot/desktop_modo/desktop_guard` rodados na árvore real: 154 passed; `-k desktop`: 118 passed | ✓ PASS |
| Frontend | `vitest run` / `tsc --noEmit` / `eslint --max-warnings 0` / `ruff check` | 325 passed; limpos | ✓ PASS |

### Probe Execution

Step 7c: nenhum probe declarado nos planos nem `scripts/*/tests/probe-*.sh` — SKIPPED.

### Requirements Coverage

| Requirement | Descrição | Status | Evidence |
|-------------|-----------|--------|----------|
| SEC-01 | desativar MFA exige senha + TOTP; teste de `/auth/mfa/*` | ✓ SATISFIED | SC 1 |
| SEC-02 | teto de login só por IP, 429 com Retry-After | ✓ SATISFIED | SC 2 |
| SEC-03 | recusa subir sem `FINCONTROL_ENV` | ✓ SATISFIED | SC 3 |
| SEC-04 | `totp_secret` cifrado com migração sem perda | ✓ SATISFIED | SC 4 |
| SEC-06 | erros de IA fixos, detalhe só no log | ✓ SATISFIED | SC 5 |
| SEC-07 | status opacos + rate limit do `.ics` | ✓ SATISFIED | SC 6 |

Sem requisitos órfãos (SEC-05 e SEC-08..12 são da fase 6). Observação de bookkeeping (não bloqueia): `REQUIREMENTS.md` ainda mostra SEC-01..04/06/07 "Pending" e `ROADMAP.md` os 8 planos de fase 5 com `[ ]` — o orquestrador deve marcar na conclusão da fase.

### Anti-Patterns Found

Nenhum. `TBD|FIXME|XXX|TODO|HACK|PLACEHOLDER` nos arquivos da fase: só "TODOS" em português (prosa/prompt). Sem stubs.

### Human Verification Required

Nenhum item bloqueante. Verificações visuais de UI (aparência do campo de senha em Config, do botão de passkey em Login) não foram vistas em navegador real; o comportamento (envio da senha, bloqueio sem senha, formulário de senha sempre presente) está provado por teste de componente.

### Observações (informativas)

- Risco residual declarado e aceito no CONTEXT: sem balde global, IPs rotativos fazem N×5 verificações Argon2/min (contador global só de falhas ficou adiado).
- Cópias/backups anteriores à 024 mantêm o TOTP em texto plano (documentado em `totp_segredo.py` e `deploy/README.md`; no desktop/Android a cópia `pre-migracao-*.db` é o único caminho de recuperação).
- `login/begin` em produção devolve 500 se `FINCONTROL_WEBAUTHN_RP_ID` não estiver definido — comportamento anterior à fase, uniforme com e sem conta.

### Gaps Summary

Nenhum. Fase 5 atingiu o objetivo.

---

_Verified: 
_Verifier: Claude (gsd-verifier)_
