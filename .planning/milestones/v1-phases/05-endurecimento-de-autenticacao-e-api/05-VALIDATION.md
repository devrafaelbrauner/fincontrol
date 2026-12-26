---
phase: "5"
slug: "endurecimento-de-autenticacao-e-api"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-20"
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (+ pytest-randomly 5.1.0 só no venv `/tmp/fcvenv12r`), Vitest 4.1.x, ESLint (`--max-warnings 0`), `tsc --noEmit`, ruff |
| **Config file** | none para pytest (`backend/tests/conftest.py` define `FINCONTROL_ENV=dev`, `FINCONTROL_SECRET_KEY`, `FINCONTROL_DATA` temporário e chama `inicializar()`); `backend/ruff.toml`; `frontend/vite.config.ts` |
| **Quick run command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/<arquivo>.py -q -x` (0,3–7 s por arquivo) · `cd frontend && npx vitest run src/pages/Login.test.tsx src/api.test.ts` (~2 s) |
| **Full suite command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q` (ordem fixa) e `cd backend && /tmp/fcvenv12r/bin/python -m pytest tests -p randomly --randomly-seed=<N> -q`; `cd backend && /tmp/fcvenv12/bin/ruff check .`; `cd frontend && npx tsc --noEmit && npm run lint && npx vitest run` |
| **Estimated runtime** | ~45–60 s a suíte completa do backend (linha de base: 904 passed, 1 skipped) |

Sempre `/tmp/fcvenv12/bin/python` (o Python do sistema falha com SQLite 3.45). NUNCA instale `pytest-randomly` em `/tmp/fcvenv12`.

---

## Sampling Rate

- **After every task commit:** o(s) arquivo(s) de teste tocado(s) + `ruff check .` (backend) ou `npx vitest run <arquivos>` (frontend), < 10 s
- **After every plan wave:** os arquivos de teste dos planos da wave juntos + `ruff check .` (e `tsc --noEmit` + `vitest run src/api.test.ts` quando a wave tocou `frontend/`); a suíte completa em ordem fixa e aleatória fica para o gate final do plano 05-08 Task 2
- **Before `/gsd:verify-work`:** bateria do plano 05-08 Task 2 (único ponto que roda a suíte completa) — ordem fixa, `-p no:randomly`, sementes 1 2 3, `-k desktop` (sementes 1 2), ruff, frontend completo
- **Max feedback latency:** 60 segundos

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 5-01-01 | 01 | 1 | SEC-03 | T-05-01 / T-05-02 / T-05-03 | `inicializar()` e uvicorn real sem `FINCONTROL_ENV` (e sem modo embutido) recusam subir (saída 3, sem banco, mensagem nomeia a variável); desktop/android e `dev` explícito sobem | subprocess + in-process | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_boot_sem_efeitos.py -q -x -k "ambiente_ausente or embutido_sem_ambiente or ambiente_dev_explicito or producao"` | ✅ (testes novos criados pela tarefa) | ⬜ pending |
| 5-01-02 | 01 | 1 | SEC-03 | T-05-01 | seletor de modo: ambiente ausente = estrito; documentos/scripts de dev declaram `FINCONTROL_ENV=dev` | unit + suíte | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_segredos.py tests/test_boot_sem_efeitos.py -q -x` | ✅ | ⬜ pending |
| 5-02-01 | 02 | 1 | SEC-06 | T-05-05 / T-05-07 | `categorizar`: 502 com mensagem fixa; sentinela só no log (`uvicorn.error`); prompt não vai ao log | integration (caplog) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_ia_erros.py tests/test_ia_limite.py tests/test_limite_429.py -q -x` | ❌ W0 (criado pela tarefa tracer) | ⬜ pending |
| 5-02-02 | 02 | 1 | SEC-06 | T-05-05 | as 12 rotas de IA: corpo fixo, sentinela fora do corpo e no log; guarda AST (12 handlers, todos via `_falha_ia`) | integration + AST | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_ia_erros.py tests/test_ia_limite.py tests/test_limite_429.py tests/test_conversa_assistente.py tests/test_ia_versao.py tests/test_lembretes.py -q -x` | ✅ | ⬜ pending |
| 5-02-03 | 02 | 1 | SEC-06 | T-05-06 / T-05-08 | `_sanitizar` redige `sk-…` e a chave exata em rede/corpo/JSON do modelo; resposta inesperada sem o dicionário; `OpenRouterNaoConfigurado` com texto acionável | unit/integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_ia_erros.py tests/test_conversa_assistente.py tests/test_ia_limite.py tests/test_limite_429.py tests/test_lembretes.py -q -x` | ✅ | ⬜ pending |
| 5-02-04 | 02 | 1 | SEC-07 | T-05-09 / T-05-10 | feed `.ics`: 11ª requisição/min → 429 + `Retry-After: 60` (404 de token errado conta); sem `request` o SlowAPI quebraria a coleta | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_ics.py -q -x -k "limite"` | ✅ | ⬜ pending |
| 5-03-01 | 03 | 2 | SEC-04 | T-05-11 / T-05-12 / T-05-14 / T-05-15 | ativar MFA grava só ciphertext; backfill sobre CÓPIA de banco 001-023 (migrations reais na hora do boot) cifra, relê, confere e só então apaga; login real pede/aceita o código; chave trocada → 503 (nunca 200), senha errada → 401; texto do 503 por modo (servidor cita `setup_user`; apps embutidos citam `pre-migracao-*.db` e o README, nunca `setup_user`) | integration (cópia de banco) | `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests/test_totp_cifrado.py tests/test_login_mfa.py tests/test_auth_sessoes.py tests/test_access_revogavel.py -q -x` | ❌ W0 (criado pela tarefa tracer) | ⬜ pending |
| 5-03-02 | 03 | 2 | SEC-04 | T-05-12 / T-05-14 / T-05-16 | `setup_user` grava/apaga só os slots cifrados; recuperação do servidor provada contra chave trocada ("n" apaga os dois slots, "S" regrava com a chave atual, login volta); chave Fernet malformada falha alto, nomeia a variável, sem vazar o segredo e preservando o plano | integration | `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests/test_setup_user.py tests/test_totp_cifrado.py -q -x` | ✅ | ⬜ pending |
| 5-04-01 | 04 | 2 | SEC-07 | T-05-18 / T-05-19 / T-05-20 | `login/begin` 200 uniforme (com passkey, sem passkey, sem conta), id-isca estável, `login/finish` isca → 401 nunca 503; rotas de passkey seguem sob 10/min com o limiter LIGADO, mas a fixture `webauthn_limpo` zera os contadores (`auth.limiter.reset()`) antes e depois de cada teste, então nenhum begin/finish novo bate no teto em qualquer ordem | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_webauthn.py -q -x` | ✅ | ⬜ pending |
| 5-04-02 | 04 | 2 | SEC-07 | T-05-18 | `webauthn/status` constante `{"cadastrado": true}` sem desafio; produção ainda exige rpId/origin (ambiente lido na chamada) | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_webauthn.py -q -x` | ✅ | ⬜ pending |
| 5-04-03 | 04 | 2 | SEC-07 | T-05-18 | Login.tsx sem `temPasskey`: senha sempre; botão de passkey só fora do modo local; `contaConfigurada` decide cadastro | component | `cd frontend && npx vitest run src/pages/Login.test.tsx src/api.test.ts` | ✅ | ⬜ pending |
| 5-05-01 | 05 | 3 | SEC-02 | T-05-23 / T-05-24 | IP A esgota (5×401, 6º 429 + `Retry-After: 60`), IP B entra; 7 IPs × 5 tentativas → nenhum 429 (sem balde global) | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_login_429.py tests/test_limite_429.py -q -x` | ✅ | ⬜ pending |
| 5-05-02 | 05 | 3 | SEC-01 | T-05-25 / T-05-26 / T-05-27 | desativar MFA: sem/errada senha → 403 (nunca 401), código errado/repetido → 400, código não consumido quando a senha falha, 6ª tentativa → 429, slot ilegível → 503; fluxo `/auth/mfa/*` | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_mfa_politica.py tests/test_access_revogavel.py tests/test_login_mfa.py tests/test_totp_cifrado.py -q -x` | ❌ W0 (criado pela tarefa) | ⬜ pending |
| 5-05-03 | 05 | 3 | SEC-07 | T-05-28 / T-05-29 | produção: status público de conta constante com/sem conta, login sem conta → 401 genérico com Argon2 de isca (espião conta 1); dev/local honestos (503 informativo e status real); boot desktop/Android e cadastro seguem verdes | integration | `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests/test_status_publico.py tests/test_cadastro.py tests/test_desktop_modo.py tests/test_login_mfa.py tests/test_login_429.py tests/test_mfa_politica.py -q -x` | ❌ W0 (criado pela tarefa) | ⬜ pending |
| 5-06-01 | 06 | 3 | SEC-04 | T-05-13 / T-05-17 / T-05-35 | migration 024: gatilhos barram texto plano (INSERT/upsert/UPDATE), DELETE e outras chaves passam; 024 idempotente e única nova; teste de cópia do 05-03 segue verde com a 024; boot desktop/Android aplica a 024 | integration + subprocess | `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests/test_totp_cifrado.py tests/test_migracoes.py tests/test_desktop_boot.py tests/test_android_boot.py -q -x` | ✅ | ⬜ pending |
| 5-07-01 | 07 | 4 | SEC-01 | T-05-36 | `mfaAlterar(acao, codigo, senha?)` envia `{codigo, senha}` (e só `{codigo}` sem senha) | unit (vitest) | `cd frontend && npx vitest run src/api.test.ts` | ✅ | ⬜ pending |
| 5-07-02 | 07 | 4 | SEC-01 | T-05-30 | Config com campo de senha atual (password, current-password), limpo em sucesso e erro | tsc + eslint + unit | `cd frontend && npx tsc --noEmit && npm run lint && npx vitest run src/api.test.ts` | ✅ | ⬜ pending |
| 5-08-01 | 08 | 5 | SEC-01..04, 06, 07 | T-05-31 / T-05-32 / T-05-33 | CHANGELOG/README (Recuperação do 2FA)/deploy README/AGENTS/MELHORIAS corrigidos; aviso de pré-deploy da chave Fernet, rollback e recuperação por modo; texto do 503 embutido e README citam a mesma seção | grep + testes tocados | `grep -q "Recuperação do 2FA" README.md && grep -q "Recuperação do 2FA" backend/app/auth.py && grep -q "totp_secret_enc" CHANGELOG.md && grep -q "totp_secret_enc" deploy/README.md && ! grep -q "023_importacoes" AGENTS.md` | ✅ | ⬜ pending |
| 5-08-02 | 08 | 5 | SEC-01..04, 06, 07 | T-05-34 | bateria final (ÚNICO ponto que roda a suíte completa): ordem fixa, aleatória (sementes 1 2 3), `-k desktop`, ruff, frontend completo | full suite | `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests -q` e `cd frontend && npx tsc --noEmit && npm run lint && npx vitest run` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `backend/tests/test_ia_erros.py` — SEC-06 (criado pela Task 1 do plano 05-02, red-first)
- [ ] `backend/tests/test_totp_cifrado.py` — SEC-04 (criado pela Task 1 do plano 05-03, red-first; usa cópia de banco, nunca o banco compartilhado, e restaura `DATA_DIR`/`DB_PATH`/`MIGRATIONS_DIR`, `inicializacao._feito` e `segredos._cache` por `monkeypatch`)
- [ ] `backend/tests/test_mfa_politica.py` — SEC-01 (criado pela Task 2 do plano 05-05, red-first)
- [ ] `backend/tests/test_status_publico.py` — SEC-07 (criado pela Task 3 do plano 05-05, red-first; patch de `auth.IS_PROD` por `monkeypatch`, nunca `importlib.reload`)
- Framework: nenhuma instalação (nenhuma dependência nova na fase).

*Os arquivos acima nascem dentro das próprias tarefas, na etapa RED de cada uma; não há tarefa de scaffold separada.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Wrapper legado do macOS passa `FINCONTROL_ENV=dev` ao uvicorn que ele sobe | SEC-03 | `macos/Sources/main.swift` não é compilado nem testado neste ambiente (RESEARCH A4, prioridade baixa) | em um Mac com o toolchain, abrir o wrapper e conferir que o backend sobe; o `grep` do plano 05-08 só prova que a linha existe |
| Deploy real no VPS com banco de produção (backfill do TOTP) | SEC-04 | a verificação automática usa bancos temporários e cópias; nenhuma tarefa toca em banco real | antes do deploy: `deploy/backup.sh` + backup da `FINCONTROL_FERNET_KEY`; depois: login com MFA da conta existente; rollback = restaurar o backup |
| Recuperação do 2FA nos apps desktop e Android (chave do cofre perdida ou trocada): restaurar `backups/pre-migracao-*.db` | SEC-04 | os apps empacotados não têm CLI; o caminho é uma operação de arquivo na pasta de dados do app, sem automação neste ambiente (o texto do 503 por modo e a seção do README são conferidos por grep/teste) | com o app fechado: apagar `fincontrol.db-wal`/`-shm`, copiar a cópia `pre-migracao-*.db` mais nova sobre `fincontrol.db`, abrir o app e entrar com senha + o código do autenticador da época da cópia |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
