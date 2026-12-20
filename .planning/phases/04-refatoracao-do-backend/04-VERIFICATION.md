---
phase: 04-refatoracao-do-backend
verified: 2026-12-20T12:55:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - .github/workflows/testes.yml
  - .planning/phases/04-refatoracao-do-backend/04-01-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-01-SUMMARY.md
  - .planning/phases/04-refatoracao-do-backend/04-02-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-02-SUMMARY.md
  - .planning/phases/04-refatoracao-do-backend/04-03-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-03-SUMMARY.md
  - .planning/phases/04-refatoracao-do-backend/04-04-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-04-SUMMARY.md
  - .planning/phases/04-refatoracao-do-backend/04-05-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-05-SUMMARY.md
  - .planning/phases/04-refatoracao-do-backend/04-06-PLAN.md
  - .planning/phases/04-refatoracao-do-backend/04-06-SUMMARY.md
  - backend/app/android.py
  - backend/app/auth.py
  - backend/app/cripto.py
  - backend/app/desktop.py
  - backend/app/desktop_guard.py
  - backend/app/inicializacao.py
  - backend/app/main.py
  - backend/app/routers/categorias.py
  - backend/app/routers/compromissos.py
  - backend/app/routers/contas_bancarias.py
  - backend/app/routers/contas_fixas.py
  - backend/app/routers/lote.py
  - backend/app/routers/metas.py
  - backend/app/routers/push.py
  - backend/app/routers/regras.py
  - backend/app/routers/transferencias.py
  - backend/app/routers/variaveis.py
  - backend/app/segredos.py
  - backend/app/util.py
  - backend/requirements-dev.lock
  - backend/requirements-dev.txt
  - backend/tests/conftest.py
  - backend/tests/test_access_revogavel.py
  - backend/tests/test_android_boot.py
  - backend/tests/test_auth_sessoes.py
  - backend/tests/test_boot_sem_efeitos.py
  - backend/tests/test_busca.py
  - backend/tests/test_compromissos_integracao.py
  - backend/tests/test_cripto.py
  - backend/tests/test_desktop_boot.py
  - backend/tests/test_desktop_modo.py
  - backend/tests/test_if_match_rotas.py
  - backend/tests/test_patch_colunas.py
  - backend/tests/test_push_allowlist.py
  - backend/tests/test_segredos.py
covered_digest: "v4:sha256:65916831f74970e14a890b8e8b16b4681e43daff4f34b1f1cff40c109764f244"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 4/5
  gaps_closed:
    - "A suíte do backend passa em ordem aleatória (ROADMAP SC3; TEST-05)"
  gaps_remaining: []
  regressions: []
---

# Phase 4: Refatoração do Backend Verification Report

**Phase Goal:** O backend sobe de forma explícita e previsível, e nenhum PATCH ou rota versionada depende de convenção silenciosa
**Verified:** 2026-12-20T12:55:00Z
**Status:** passed
**Re-verification:** Yes — after gap closure (commit `80f1229`; HEAD `25c18b8`, árvore rastreada limpa)

A verificação inicial (`gaps_found`, 4/5) apontou vazamento de `compromissos` entre `test_compromissos_integracao` e `test_busca` (semente 7). O fechamento tocou só testes. Esta reverificação refaz os cinco critérios do ROADMAP contra o código atual; nada vem de SUMMARY. O relatório anterior ficou desatualizado porque os arquivos cobertos mudaram depois do verificador; este regenera o relatório e o digest pelo `verification.fingerprint`.

Venvs: `/tmp/fcvenv12` (sem plugin) e `/tmp/fcvenv12r` (pytest-randomly 5.1.0).

## Goal Achievement

### Observable Truths

| # | Truth (ROADMAP Success Criteria) | Status | Evidence |
|---|---|---|---|
| 1 | `import app.main` não migra nem lê segredos; `desktop.py`/`android.py` chamam a inicialização; os modos sobem | ✓ VERIFIED | Subprocesso de import abaixo; suíte completa (inclui `test_desktop_boot`, `test_android_boot`, `test_boot_sem_efeitos`) verde |
| 2 | `test_desktop_modo.py` sem `inspect.getsource`; `test_desktop_boot.py` passa isolado | ✓ VERIFIED | `grep -E "inspect\|getsource"` nos dois arquivos: 0 ocorrências; `-k desktop` isolado: 118 passed |
| 3 | Suíte passa em ordem aleatória, com `-p no:randomly` e com `-k` de desktop | ✓ VERIFIED | Sementes 41 e 42 (`/tmp/fcvenv12r`, suíte inteira): 904 passed, 1 skipped cada; `-p no:randomly` (`/tmp/fcvenv12`): 904 passed, 1 skipped; `-p no:randomly -k desktop`: 118 passed. Varredura anterior das sementes 1–30 (registrada no fechamento) também verde, incluindo a 7 que falhava |
| 4 | Todo `UPDATE ... SET` dinâmico usa `montar_set`; teste com chave injetada falha se a lista for relaxada | ✓ VERIFIED | Mutação em cópia: ver "DEBT-03" |
| 5 | Teste varre `app.routes` e falha se rota mutável de tabela versionada perde `If-Match` | ✓ VERIFIED | `test_if_match_rotas.py` 37 passed; controles negativos N1–N3 falham como devem |

**Score:** 5/5 truths verified (0 behavior-unverified)

### Boot (SC1) — subprocesso, `env -i`

- `import app.main` com `FINCONTROL_DATA` apontando para um diretório inexistente, `sqlite3.connect` espiado e leituras de `os.environ` das 5 variáveis de segredo (`SECRET_KEY`, `FERNET_KEY`, `VAPID_PRIVATE`, `DESKTOP_TOKEN`, `PORTA`) gravadas: **0 conexões, diretório de dados não criado, `segredos._cache is None`, `inicializacao._feito is False`, 0 leituras de segredo**.
- Fail-closed: em `FINCONTROL_ENV=production`, `FINCONTROL_MODO=desktop` e `FINCONTROL_MODO=android`, `segredos.secret_key()` sem `inicializar()` levanta `RuntimeError("Os segredos ainda não foram carregados…")`. Em dev, o retrato é carregado sob demanda por desenho documentado em `segredos.py` (scripts/REPL), e não é recaída na chave pública em modo estrito.
- `desktop.py` e `android.py` importam `app.main` e chamam `inicializar()` explicitamente (cobertos por `test_desktop_boot.py`, `test_android_boot.py`, `test_boot_sem_efeitos.py`, todos verdes).

### DEBT-03 (SC4) — mutação em cópia (`/tmp/v4mut2`; árvore rastreada intacta, `diff -rq` idêntico após cada mutante)

- Linha de base `test_patch_colunas.py`: 34 testes.
- Mutante A (`montar_set` não recusa extras): 16 failed (`DID NOT RAISE ColunaNaoPermitida`).
- Mutante B (extras descartados em silêncio em vez de recusados): 16 failed.
- Relaxar a lista de cada sítio com `"versao"`/`"criado_em"`: falha em **todos** os 9 módulos (categorias 2, compromissos 2, contas_bancarias 2, contas_fixas 2, lote 2, metas 4, regras 2, transferencias 2, variaveis 2 testes vermelhos).
- Os 10 sítios `UPDATE ... SET {sets}` usam `montar_set` com lista fechada (categorias, compromissos, contas_bancarias, contas_fixas, lote, metas ×2, regras, transferencias, variaveis).

### DEBT-04 / TEST-05 (SC5) — controles negativos no app real (cópia)

- N1 (PATCH `/api/categorias/{id}` perde `If-Match` e a conferência): `test_o_app_real_esta_totalmente_classificado` e `test_espiao_rota_registrada_confere_a_versao[PATCH /api/categorias/…]` falham ("sem If-Match" / "não declara If-Match").
- N2 (header declarado, `conferir_versao` removido em compromissos): o espião falha.
- N3 (nova rota `DELETE /api/categorias/nova/{x}` sem classificação): `classifique esta rota: DELETE /api/categorias/nova/{x}`.

### Required Artifacts

| Artifact | Status | Details |
|---|---|---|
| `backend/app/inicializacao.py` | ✓ VERIFIED | `inicializar()` valida, migra uma vez; chamado por lifespan, `desktop.py`, `android.py` |
| `backend/app/segredos.py` | ✓ VERIFIED | retrato imutável, fail-closed em modo estrito; usado por `auth`, `cripto`, `main` |
| `backend/app/util.py` (`montar_set`, `ColunaNaoPermitida`) | ✓ VERIFIED | usado nos 10 sítios, mutado A/B |
| `backend/tests/test_if_match_rotas.py` | ✓ VERIFIED | varredura closed-world com controles negativos |
| `backend/tests/test_patch_colunas.py` | ✓ VERIFIED | chave injetada por sítio |
| `backend/requirements-dev.lock` | ✓ VERIFIED | `pytest-randomly==5.1.0` pinado com hash |
| `.github/workflows/testes.yml` | ✓ VERIFIED | passos `pytest`, `pytest -p no:randomly`, `pytest -k desktop` |

`ruff check .` (backend): All checks passed.

### Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| DEBT-01 | ✓ SATISFIED | import puro, `inicializar()` explícito |
| DEBT-02 | ✓ SATISFIED | sem `inspect.getsource`; teste comportamental |
| DEBT-03 | ✓ SATISFIED | 10/10 sítios, mutantes |
| DEBT-04 | ✓ SATISFIED | N1–N3 |
| TEST-05 | ✓ SATISFIED | sementes 41, 42 (e 1–30) + `no:randomly` + `-k desktop` verdes; vazamento de `compromissos` corrigido |

Nenhum requisito órfão.

### Anti-Patterns Found

Nenhum marcador `TBD|FIXME|XXX` nos arquivos da fase. O vazamento de fixtures apontado antes (`test_busca`, `test_compromissos_integracao`) foi corrigido com `limpar_movimento`.

### Human Verification Required

Nenhum item. Os boots reais de Tauri/Windows/APK ficam fora do alcance da CI desta fase; a cobertura é por subprocesso e pelos testes de boot.

### Gaps Summary

Sem gaps. Os cinco critérios do ROADMAP estão provados no código atual e por execução.

---

_Verified: 2026-12-20T12:55:00Z_
_Verifier: Claude (gsd-verifier)_
