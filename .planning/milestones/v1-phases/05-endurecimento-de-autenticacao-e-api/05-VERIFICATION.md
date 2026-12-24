---
phase: 05-endurecimento-de-autenticacao-e-api
verified: 2026-12-24T02:29:10Z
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
covered_digest: "v4:sha256:c610f58263722c87171b6f7a032885711ddf0f69659d9f9ea4d9c002a0e8e57b"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 6/6
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 5: Endurecimento de Autenticação e API Verification Report

**Phase Goal:** Contas, segredos e respostas do backend não permitem que um token roubado, um atacante ou o provedor de IA exponham ou tranquem os dados do dono
**Verified:** 2026-12-24T02:29:10Z
**Status:** passed
**Re-verification:** Yes — refresh no HEAD `ff4c880` (o relatório ficou stale porque a fase 6, a trava entre abas da fase 3 e o audit mexeram em arquivos cobertos)

### O que mudou desde a verificação de 2026-12-20 (commit `01f0f64`)

- **Código de produção/teste da fase 5: nada.** `git diff 01f0f64 HEAD` não toca `auth.py`, `totp_segredo.py`, `segredos.py`, `inicializacao.py`, `setup_user.py`, `openrouter.py`, `routers/ia.py`, `routers/calendario.py`, `webauthn_routes.py`, a migration 024, os testes da fase, `Config.tsx`, `Login.tsx`, `Login.test.tsx`, `passkeys.ts` nem `main.swift`.
- **Arquivos cobertos que mudaram (todos alheios aos SEC da fase 5):** SUMMARY 05-01..04 ganharam `requirements-completed` (bookkeeping do audit); `CHANGELOG.md` (entradas da fase 6 e da trava entre abas; as entradas de TOTP cifrado, login por IP, erros de IA e `.ics` seguem intactas); `README.md`, `deploy/README.md`, `deploy/.env.example`, `deploy/preflight.sh` (chave `age` do backup, SEC-05 da fase 6 — a validação da `FINCONTROL_FERNET_KEY` e de `FINCONTROL_ENV=production` no preflight não mudou); `frontend/src/api.ts` e `api.test.ts` (só `sincronizar()` passa por `drenarEntreAbas`; `mfaAlterar("desativar", codigo, senha)` inalterado).
- **Fora da lista coberta:** a fase 6 alterou `desktop.py`/`desktop_guard.py`/`android.py` (bind exclusivo, prova `porta:nonce`); a isenção do modo embutido de `FINCONTROL_ENV` (SC 3) continua valendo — teste abaixo.
- **Reexecutado agora** (CPython 3.12.14, venv com deps de dev, `-p no:randomly`):
  - `pytest tests/test_mfa_politica.py tests/test_totp_cifrado.py tests/test_login_429.py tests/test_ia_erros.py tests/test_ics.py tests/test_status_publico.py tests/test_boot_sem_efeitos.py tests/test_segredos.py tests/test_setup_user.py tests/test_webauthn.py` → **151 passed**.
  - `pytest tests/test_desktop_boot.py tests/test_android_boot.py tests/test_desktop_modo.py tests/test_desktop_guard.py tests/test_versao.py` → **168 passed** (modo embutido sobe sem `FINCONTROL_ENV`; nada quebrou com a fase 6).
  - `npx vitest run src/pages/Login.test.tsx src/api.test.ts` → **56 passed** (2 arquivos).
  - `Config.tsx` não tem teste próprio: refeito o teste descartável de componente (renderiza `Config` com MFA ativo; formulário inválido só com código; com a senha, `mfaAlterar` chamado com `("desativar","123456","minha-senha")`) → **1 passed**; arquivo apagado em seguida.
- As provas por processo real e as 10 mutações da verificação inicial (abaixo) não foram refeitas: o código que elas exercitam é byte a byte o mesmo, e os testes que detectaram as mutações passam no HEAD.

Método (verificação inicial, 2026-12-20): o SUMMARY não foi usado como evidência. Cada critério foi exercitado contra o código real, com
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
| Re-verificação: testes da fase (backend) | `pytest -q -p no:randomly` nos 10 arquivos da fase | 151 passed | ✓ PASS |
| Re-verificação: modo embutido após fase 6 | `pytest -q -p no:randomly test_desktop_boot/android_boot/desktop_modo/desktop_guard/versao` | 168 passed | ✓ PASS |
| Re-verificação: Login/api | `npx vitest run src/pages/Login.test.tsx src/api.test.ts` | 56 passed | ✓ PASS |
| Re-verificação: Config desativar MFA | teste descartável de componente (apagado) | 1 passed | ✓ PASS |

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

Sem requisitos órfãos (SEC-05 e SEC-08..12 são da fase 6). Bookkeeping em dia no HEAD: `REQUIREMENTS.md` marca SEC-01..04/06/07 `[x]`/Complete e `ROADMAP.md` os 8 planos da fase 5 com `[x]`.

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

_Verified: 2026-12-20T15:38:45Z (inicial); re-verificado 2026-12-24T02:29:10Z_
_Verifier: Claude (gsd-verifier)_
