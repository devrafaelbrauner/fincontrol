---
phase: "4"
slug: "refatoracao-do-backend"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-20"
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (+ pytest-randomly 5.1.0 a partir do plano 04-06; só dev, com hash no `requirements-dev.lock`) |
| **Config file** | none (sem `pytest.ini`/`pyproject.toml`); `backend/tests/conftest.py` prepara o ambiente e chama `inicializar()`; `backend/ruff.toml` para o lint |
| **Quick run command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/<arquivo>.py -q` (≈0,3–7 s por arquivo; venv sem o plugin = ordem fixa) |
| **Full suite command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q` (ordem fixa) e `cd backend && /tmp/fcvenv12r/bin/python -m pytest tests -p randomly --randomly-seed=<N> -q` (aleatória; `/tmp/fcvenv12r` já tem o plugin) |
| **Estimated runtime** | ~45 s a suíte completa (linha de base: 796 passed, 1 skipped) |

Sempre `cd backend && /tmp/fcvenv12/bin/python -m pytest ...` e `/tmp/fcvenv12/bin/ruff check .` (o python do sistema falha com SQLite 3.45). NUNCA instale `pytest-randomly` em `/tmp/fcvenv12`: randomizaria toda execução futura.

---

## Sampling Rate

- **After every task commit:** o(s) arquivo(s) de teste tocado(s) (≤ 7 s) + `ruff check .`
- **After every plan wave:** suíte completa em ordem fixa (`/tmp/fcvenv12`) e uma ordem aleatória (`/tmp/fcvenv12r`, semente nova)
- **Before `/gsd:verify-work`:** suíte completa verde nas sementes 1 2 3 4 5, com `-p no:randomly` e com `-k desktop` (sementes 1–4 e ordem de arquivo); cada arquivo de desktop sozinho; `tests/test_android_boot.py` com sementes 1 e 2; lock em dia pelo critério da CI
- **Max feedback latency:** 60 segundos

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 4-01-01 | 01 | 1 | DEBT-03 | T-04-01 / T-04-02 | `montar_set` recusa coluna fora da lista (incl. `versao`, `id`, SQL injetado); PATCH de categorias com chave injetada levanta `ColunaNaoPermitida` e a linha não muda | unit + integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_patch_colunas.py tests/test_cor_categoria.py tests/test_concorrencia.py -q -x` | ❌ W0 (criado pela tarefa tracer) | ⬜ pending |
| 4-01-02 | 01 | 1 | DEBT-03 | T-04-01 | compromissos, meta e item de meta rejeitam (não filtram) chave injetada; listas = colunas reais do schema | integration + schema | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_patch_colunas.py tests/test_compromissos.py tests/test_compromissos_integracao.py tests/test_metas_itens.py tests/test_concorrencia.py tests/test_ia_versao.py -q -x` | ✅ | ⬜ pending |
| 4-02-01 | 02 | 1 | DEBT-04, TEST-05 | T-04-04 | varredura achatada não é vacuosa (>60 rotas, rota conhecida presente); uma rota provada com espião (409) | in-process | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_if_match_rotas.py -q -x` | ❌ W0 (criado pela tarefa tracer) | ⬜ pending |
| 4-02-02 | 02 | 1 | DEBT-04 | T-04-03 / T-04-05 | closed-world: toda rota mutável está no REGISTRO (26) ou em EXCECOES (22) com motivo; espião prova `conferir_versao(tabela, id, "9999")` + 409 nas 26 rotas | in-process | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_if_match_rotas.py -q` | ✅ | ⬜ pending |
| 4-02-03 | 02 | 1 | DEBT-04 | T-04-03 / T-04-04 | o verificador acusa rota sem header, não classificada, entrada obsoleta e tabela fora de `TABELAS_VERSIONADAS`; aceita o caso limpo | in-process (app sintético) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_if_match_rotas.py tests/test_concorrencia.py -q` | ✅ | ⬜ pending |
| 4-03-01 | 03 | 1 | DEBT-01 | T-04-06 / T-04-07 | retrato de segredos falha fechado em produção/desktop/android (sem retrato → RuntimeError; chave default/curta recusada) e carrega sob demanda em dev; JWT assina/verifica pelo retrato | unit + integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_segredos.py tests/test_auth_sessoes.py tests/test_access_revogavel.py tests/test_login_mfa.py tests/test_desktop_modo.py -k "not cripto" -q -x` | ❌ W0 (criado pela tarefa tracer) | ⬜ pending |
| 4-03-02 | 03 | 1 | DEBT-01 | T-04-08 | chave mestra Fernet deriva pela mesma fórmula e sobrevive à limpeza do ambiente | unit | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_cripto.py tests/test_segredos.py tests/test_desktop_modo.py -k "cripto or segredos" -q -x` | ✅ | ⬜ pending |
| 4-04-01 | 04 | 2 | DEBT-03 | T-04-09 / T-04-10 | `lote` com lista por tabela e `montar_set` dentro do laço; injeção recusada nas duas tabelas | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_patch_colunas.py tests/test_lote.py -q -x` | ✅ | ⬜ pending |
| 4-04-02 | 04 | 2 | DEBT-03 | T-04-09 / T-04-11 | contas_bancarias, contas_fixas, regras, transferencias, variaveis recusam chave injetada | integration | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_patch_colunas.py tests/test_contas_bancarias.py tests/test_contas_estrutura.py tests/test_transferencias.py tests/test_regras_api.py tests/test_parcelado_conta.py tests/test_concorrencia.py -q -x` | ✅ | ⬜ pending |
| 4-04-03 | 04 | 2 | DEBT-03 | T-04-09 | 10 listas = subconjunto das colunas reais e superconjunto dos modelos; guarda por AST reprova SET interpolado sem `montar_set` | unit/AST | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_patch_colunas.py -q -x` | ✅ | ⬜ pending |
| 4-05-01 | 05 | 2 | DEBT-01 | T-04-12 / T-04-13 / T-04-14 / T-04-15 | `inicializar()` é a única porta de boot (lifespan, desktop, android, conftest); backup → init → limpeza preservados; guarda tardia | subprocess + in-process | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_desktop_boot.py tests/test_desktop_modo.py tests/test_desktop_guard.py tests/test_android_boot.py tests/test_cors_nativo.py tests/test_limite_corpo.py tests/test_login_mfa.py -q -x` | ✅ | ⬜ pending |
| 4-05-02 | 05 | 2 | DEBT-01 | T-04-12 / T-04-15 / T-04-17 | `import app.main` não lê SECRET/FERNET/DESKTOP_TOKEN/VAPID_PRIVATE nem cria banco (3 variantes); `inicializar()` idempotente, fail-closed, migra até a última migration | subprocess (gravador) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_boot_sem_efeitos.py tests/test_push_allowlist.py tests/test_lembretes.py -q -x` | ❌ W0 (criado nesta tarefa) | ⬜ pending |
| 4-05-03 | 05 | 2 | DEBT-01 | T-04-14 / T-04-16 | boot real `uvicorn app.main:app` migra no lifespan e serve `/api/health`; produção sem segredos sai com código 3; guarda tardia 401/200 e falha sem retrato | subprocess + in-process | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_boot_sem_efeitos.py -q -x` | ✅ | ⬜ pending |
| 4-06-01 | 06 | 3 | TEST-05 | — | `test_desktop_boot.py` passa isolado e nas 5 sementes (fixture `no_ar` por função) | subprocess | `cd backend && for s in 1 2 3 4 5; do /tmp/fcvenv12r/bin/python -m pytest tests/test_desktop_boot.py -p randomly --randomly-seed=$s -q \|\| exit 1; done` | ✅ | ⬜ pending |
| 4-06-02 | 06 | 3 | TEST-05 | T-04-18 / T-04-SC | gate humano de legitimidade de `pytest-randomly` antes de fixá-lo (não auto-aprovável) | checkpoint | — (human-verify, `gate="blocking-human"`) | n/a | ⬜ pending |
| 4-06-03 | 06 | 3 | TEST-05 | T-04-18 | dependência de dev pinada com hash; lock em dia pelo critério da CI; CI com 3 passos e semente visível | config | comando de lock fresco do plano 04-06 (Task 3) | ✅ | ⬜ pending |
| 4-06-04 | 06 | 3 | DEBT-02, TEST-05 | T-04-19 / T-04-20 | `test_desktop_modo.py` sem `inspect`, boot verificado por comportamento, cadastro com sidecar próprio, `/abrir` sem vacuidade; `-k desktop` aleatório e fixo passam | subprocess | `cd backend && for s in 1 2 3 4; do /tmp/fcvenv12r/bin/python -m pytest tests -k desktop -p randomly --randomly-seed=$s -q \|\| exit 1; done` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `backend/tests/test_patch_colunas.py` — criado pela tarefa tracer do plano 04-01 (DEBT-03)
- [ ] `backend/tests/test_if_match_rotas.py` — criado pela tarefa tracer do plano 04-02 (DEBT-04)
- [ ] `backend/tests/test_segredos.py` — criado pela tarefa tracer do plano 04-03 (DEBT-01)
- [ ] `backend/tests/test_boot_sem_efeitos.py` — criado pelo plano 04-05 (DEBT-01)
- [ ] `backend/requirements-dev.txt` + `.lock` — `pytest-randomly` só depois do checkpoint de legitimidade (plano 04-06, Task 2/3)
- [ ] `/tmp/fcvenv12r` — venv com o lock + plugin para as execuções aleatórias (já existe; recriar com `uv venv` + `uv pip install --require-hashes -r requirements-dev.lock` se sumir)

*Nenhum comando `<automated>` usa o sentinel `MISSING`: cada arquivo novo nasce na tarefa tracer do próprio plano, e o `<automated>` dessa tarefa o executa.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Legitimidade do pacote `pytest-randomly` (a seam marcou `[SUS]` por dado ausente) | TEST-05 | Confirmação humana de supply chain exigida por `security_enforcement` | Plano 04-06, Task 2: conferir PyPI (5.1.0, 2026-11-08, atestado), repositório `pytest-dev/pytest-randomly` e o diff do lock (uma entrada, dois hashes) |
| Controle negativo do If-Match: remover uma chamada `conferir_versao` e ver o teste cair | DEBT-04 | Mutação temporária de código de produção (reverter em seguida) | Plano 04-02, Task 2: documentar o resultado no SUMMARY |
| Executável congelado (PyInstaller) sobe com o módulo novo | DEBT-01 | Só o `release.yml` constrói o sidecar; módulos novos são importados estaticamente (assunção A2 da RESEARCH) | Conferir o smoke do `release.yml` no próximo release; sem alteração de `desktop.spec` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
