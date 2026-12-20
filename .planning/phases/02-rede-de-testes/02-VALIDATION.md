---
phase: 2
slug: rede-de-testes
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-19"
---

# Phase 2 — Validation Strategy

> Contrato de validação da fase para amostragem de feedback durante a execução. Fase só de testes: o "produto" da fase são arquivos `*.test.*`, `conftest.py` e `backend/tests/fixtures/`; nenhum arquivo de produção muda.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | backend: pytest 9.2.0 (FastAPI `TestClient` + SQLite real) no venv Python 3.12 do `requirements-dev.lock`; frontend: vitest 4.1.11 + jsdom + Testing Library |
| **Config file** | backend: nenhum (tudo em `tests/conftest.py`; lint em `ruff.toml`); frontend: nenhum `test:` em `vite.config.ts`, lint em `eslint.config.js` |
| **Ambiente backend** | `/tmp/fcvenv12` criado com `uv venv --python 3.12 /tmp/fcvenv12` e `uv pip install --python /tmp/fcvenv12/bin/python --require-hashes -r backend/requirements-dev.lock`. NÃO usar o `python3` 3.13/SQLite 3.45 da máquina: falha 15 testes e dá 35 erros (literais `25_000` em SQL, 02-RESEARCH Pitfall 1). O passo de criação é a Wave 0 de cada plano de backend (os comandos `<automated>` recriam o venv se faltar). |
| **Quick run command** | frontend: `cd frontend && npx vitest run <arquivo>`; backend: `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/<arquivo>.py -q -p no:cacheprovider` |
| **Full suite command** | `cd frontend && npm run lint && npx tsc --noEmit && npx vitest run` e `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests -q -p no:cacheprovider` |
| **Baseline medido (02-RESEARCH)** | backend 722 passed, 1 skipped, ~45 s; ruff verde; frontend 210 passed em 19 arquivos, ~2 s |
| **Estimated runtime** | quick: 2 a 5 s por arquivo; full: ~50 s backend + ~25 s frontend (lint + tsc + vitest) |

---

## Sampling Rate

- **After every task commit:** rodar o comando rápido do(s) arquivo(s) tocado(s) (uma linha, <= 5 s).
- **After every plan wave:** rodar a suíte completa (backend e frontend, comandos acima).
- **Before `/gsd:verify-work`:** suíte completa verde; contagem final >= baseline + testes novos; nenhum teste existente removido, exceto os 11 movidos de `Login.test.tsx` para `main.test.tsx` (17 = 11 + 6).
- **Gate "só testes":** `test -z "$(git diff --name-only 76f1ae4 -- backend/app)"` e `test -z "$(git diff --name-only 76f1ae4 -- frontend/src ':(exclude)*.test.ts' ':(exclude)*.test.tsx')"` precisam ser vazios.
- **Sanidade de mutação (1 por alvo, nunca commitada):** o executor altera uma linha de produção, confirma o vermelho do teste novo e reverte com `git checkout --`.
- **Max feedback latency:** 60 s (suíte completa do backend é o teto).

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | TEST-01 | T-02-01 | boot e resume do `main.tsx` trancam com sessão e biometria | component/boot | `cd frontend && npx vitest run src/main.test.tsx` (11 testes) | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | TEST-01 | T-02-01, T-02-02 | `Login.test.tsx` só do Login; 17 = 11 + 6; produção intocada | component | `cd frontend && npx vitest run src/main.test.tsx src/pages/Login.test.tsx` (17) + eslint + tsc | ✅ | ⬜ pending |
| 02-02-01 | 02 | 1 | TEST-02 | T-02-04 | excluir entrada manda `If-Match` com a versão da linha | component | `cd frontend && npx vitest run src/pages/Entradas.test.tsx` | ❌ W0 | ⬜ pending |
| 02-02-02 | 02 | 1 | TEST-02 | T-02-04 | 409 recarrega; erro 500 mantém a linha; PATCH de conta com `If-Match` | component | `cd frontend && npx vitest run src/pages/Entradas.test.tsx` | ✅ | ⬜ pending |
| 02-02-03 | 02 | 1 | TEST-02 | T-02-05 | modal cria despesa/receita/fixa/parcelada em centavos; validação sem rede | component | `cd frontend && npx vitest run src/components/AddTransacaoModal.test.tsx` | ❌ W0 | ⬜ pending |
| 02-03-01 | 03 | 1 | TEST-02 | T-02-07 | listar, buscar e excluir simples com `If-Match` | component | `cd frontend && npx vitest run src/pages/Variaveis.test.tsx` | ❌ W0 | ⬜ pending |
| 02-03-02 | 03 | 1 | TEST-02 | T-02-07 | parcela x compra inteira (`parcelamento_versao`); 409 | component | `cd frontend && npx vitest run src/pages/Variaveis.test.tsx` | ✅ | ⬜ pending |
| 02-03-03 | 03 | 1 | TEST-02 | T-02-07, T-02-08 | PATCH categoria/conta; desdobrar só com a soma fechando | component | `cd frontend && npx vitest run src/pages/Variaveis.test.tsx` | ✅ | ⬜ pending |
| 02-04-01 | 04 | 1 | TEST-02 | T-02-10 | KPIs e pagar com `If-Match` = `versao` | component | `cd frontend && npx vitest run src/pages/ContasFixas.test.tsx` | ❌ W0 | ⬜ pending |
| 02-04-02 | 04 | 1 | TEST-02 | T-02-10 | editar/excluir com `If-Match` = `conta_versao`; 409 | component | `cd frontend && npx vitest run src/pages/ContasFixas.test.tsx` | ✅ | ⬜ pending |
| 02-04-03 | 04 | 1 | TEST-02 | T-02-11 | Visão geral: saldo +/-, "sem valor", vazio, erro, Analisar mês; sem fixar BUG-03 | component | `cd frontend && npx vitest run src/pages/Dashboard.test.tsx` | ❌ W0 | ⬜ pending |
| 02-05-01 | 05 | 1 | TEST-03 | T-02-13, T-02-14 | 6ª tentativa de login é 429 + `Retry-After`; fixture única | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_login_429.py tests/test_limite_429.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-05-02 | 05 | 1 | TEST-03 | T-02-14 | cópias da fixture removidas; tabela do limiter no `conftest.py` | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_login_429.py tests/test_limite_429.py tests/test_ia_limite.py tests/test_importador.py tests/test_access_revogavel.py tests/test_webauthn.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 02-05-03 | 05 | 1 | TEST-03 | T-02-13 | conta tentativas, volta após reset, mutação do teto vermelha | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_login_429.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 02-06-01 | 06 | 1 | TEST-04 | T-02-18, T-02-19 | ida e volta Fernet, `None` com chave errada, `_master_key()` por ambiente | unit | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_cripto.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-06-02 | 06 | 1 | TEST-04 | T-02-16, T-02-17 | `setup_user`: política, 2FA, sessões derrubadas, cancelamento seguro | unit/CLI | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_setup_user.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-06-03 | 06 | 1 | TEST-04 | T-02-18 | par VAPID utilizável (derivação, tamanho, `py_vapid`) | unit/CLI | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_gerar_vapid.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-07-01 | 07 | 1 | TEST-04 | T-02-21, T-02-22 | dashboard: login, 400, saldo, desdobrado fora, idempotência | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_dashboard.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-07-02 | 07 | 1 | TEST-04 | T-02-22 | próximos vencimentos: paga, parcial, quitado, sem valor, sem data, ordem | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_dashboard.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 02-07-03 | 07 | 1 | TEST-04 | T-02-20 | feed `.ics` (UID, alarme, escape, 75 octetos) e token público (404, regenerar) | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_dashboard.py tests/test_ics.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-08-01 | 08 | 2 | TEST-06 | T-02-26 | OFX SGML latin-1 real: analisar e confirmar; dedupe | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_importador_limites.py tests/test_importador.py -q -p no:cacheprovider` | ❌ W0 | ⬜ pending |
| 02-08-02 | 08 | 2 | TEST-06 | T-02-26 | OFX XML e três CSV (BOM, R$, parênteses, ponto decimal, linha inválida) | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_importador_limites.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 02-08-03 | 08 | 2 | TEST-06 | T-02-24, T-02-25, T-02-26 | fronteira de bytes (N/N+1), 2000/2001 linhas, binário renomeado | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_importador_limites.py tests/test_importador.py -q -p no:cacheprovider` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] Venv `/tmp/fcvenv12` (Python 3.12 do `requirements-dev.lock`) — criado como passo 0 dos planos 02-05, 02-06, 02-07 e 02-08; os comandos recriam se faltar
- [ ] `frontend/src/main.test.tsx` — TEST-01 (plano 02-01)
- [ ] `frontend/src/pages/{Entradas,Variaveis,ContasFixas,Dashboard}.test.tsx` e `frontend/src/components/AddTransacaoModal.test.tsx` — TEST-02 (planos 02-02, 02-03, 02-04)
- [ ] `backend/tests/conftest.py` (fixture `limiter_ligado` + tabela) e `backend/tests/test_login_429.py` — TEST-03 (plano 02-05, dono do `conftest.py`)
- [ ] `backend/tests/test_{cripto,setup_user,gerar_vapid}.py` (plano 02-06) e `test_{dashboard,ics}.py` (plano 02-07) — TEST-04
- [ ] `backend/tests/fixtures/*` e `backend/tests/test_importador_limites.py` — TEST-06 (plano 02-08, depende do 02-05)
- [ ] Instalação de framework: nenhuma (vitest, jsdom, Testing Library, user-event, pytest, ruff e py-vapid já instalados)

---

## Manual-Only Verifications

All phase behaviors have automated verification.

Registro obrigatório nos SUMMARY (achados, sem correção de produção): `/importar/analisar` não aplica `MAX_LINHAS` (plano 02-08); `DTSTAMP` do `.ics` rotula hora local de São Paulo com `Z` (plano 02-07); o texto "fecha o mês com economia" não foi fixado (BUG-03, Fase 3); o teste de login 429 não afirma qual decorador disparou (SEC-02, Fase 5).

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
