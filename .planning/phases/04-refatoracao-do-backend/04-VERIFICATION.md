---
phase: 04-refatoracao-do-backend
verified: 2026-12-20T12:40:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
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
  - backend/app/inicializacao.py
  - backend/app/main.py
  - backend/app/segredos.py
  - backend/app/util.py
  - backend/tests/test_boot_sem_efeitos.py
  - backend/tests/test_busca.py
  - backend/tests/test_compromissos_integracao.py
  - backend/tests/test_if_match_rotas.py
  - backend/tests/test_patch_colunas.py
covered_digest: "v4:sha256:3636349b775abbb9c7ba76396a2b8f639cf24a46f6f0e42a18d43b2a5715f4e4"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "A suíte do backend passa em ordem aleatória (ROADMAP SC3; TEST-05: nenhum teste depende da ordem)"
    status: failed
    reason: "`pytest --randomly-seed=7` falha de forma determinística (reproduzido 2x): tests/test_busca.py::test_periodo_sozinho_e_ordenacao recebe um compromisso 'Atrasado' (2026-08-13) vazado por tests/test_compromissos_integracao.py, que não limpa `compromissos` ao final; a fixture `db` de test_busca só apaga lancamentos_fixos, contas_fixas, lancamentos_variaveis e entradas. Sementes 8-13 passam, 7 falha: o passo `pytest` da CI (sem semente fixa) fica vermelho de forma intermitente."
    artifacts:
      - path: "backend/tests/test_busca.py"
        issue: "fixture `db` não zera `compromissos` (a busca global lê compromissos); usa lista manual de tabelas em vez de `limpar_movimento`"
      - path: "backend/tests/test_compromissos_integracao.py"
        issue: "fixture `db` limpa na entrada mas não tem teardown: deixa compromissos/push_subscriptions para o teste seguinte"
    missing:
      - "Fixture `db` de test_busca.py chamar `limpar_movimento(conn)` (ou apagar `compromissos` também) antes de semear"
      - "Teardown (limpar_movimento) na fixture `db` de test_compromissos_integracao.py"
      - "Varrer outras sementes (p.ex. 1-30) até ficar verde e registrar o intervalo realmente exercitado, em vez de 1-5"
---

# Phase 4: Refatoração do Backend Verification Report

**Phase Goal:** O backend sobe de forma explícita e previsível, e nenhum PATCH ou rota versionada depende de convenção silenciosa
**Verified:** 2026-12-20T12:40:00Z
**Status:** passed (após fechamento de gap, ver abaixo)
**Re-verification:** No — initial verification

Venvs usados: `/tmp/fcvenv12` (sem plugin) e `/tmp/fcvenv12r` (pytest-randomly 5.1.0). Nada do que está abaixo foi tirado dos SUMMARY: cada linha foi executada ou lida no código atual (HEAD `432d494`).

## Goal Achievement

### Observable Truths

| # | Truth (ROADMAP Success Criteria) | Status | Evidence |
|---|---|---|---|
| 1 | `import app.main` não migra nem lê segredos; `desktop.py`/`android.py` chamam a inicialização; os modos sobem | ✓ VERIFIED | Ver "Boot" abaixo |
| 2 | `test_desktop_modo.py` sem `inspect.getsource`; `test_desktop_boot.py` passa isolado | ✓ VERIFIED | `grep inspect\|getsource` nos dois arquivos: 0 ocorrências; `test_desktop_boot.py` isolado: 14 passed; `test_desktop_modo.py` isolado: 40 passed |
| 3 | Suíte passa em ordem aleatória, com `-p no:randomly` e com `-k desktop` | ✗ FAILED | `-p no:randomly`: 904 passed/1 skipped; `-k desktop` (sementes 7, 21, 22 e padrão): 118 passed; aleatória: sementes 8-13 passam, **semente 7 falha** (ver Gaps) |
| 4 | Todo `UPDATE ... SET` dinâmico usa `montar_set`; teste com chave injetada falha se a lista for relaxada | ✓ VERIFIED | 10 sítios, todos mutados; ver "DEBT-03" |
| 5 | Teste varre `app.routes` e falha se rota mutável de tabela versionada perde `If-Match` | ✓ VERIFIED | 37 passed; 3 controles negativos no app real falham como devem; ver "DEBT-04" |

**Score:** 4/5 truths verified (0 behavior-unverified)

### Boot (SC1) — executado em subprocesso, não lido do SUMMARY

- `env -i … FINCONTROL_DATA=<tmp>/dados python -c "import app.main"` com `sqlite3.connect` espiado: 0 conexões, diretório de dados **não criado**, `segredos._cache is None`, `inicializacao._feito is False`.
- Gravador em `os.environ.__getitem__` com as 5 variáveis de segredo definidas no ambiente: 0 leituras de `FINCONTROL_SECRET_KEY/FERNET_KEY/VAPID_PRIVATE/DESKTOP_TOKEN/PORTA` no import. (Restam no import só seletores de modo — `FINCONTROL_ENV`, `FINCONTROL_MODO`, `COOKIE_SECURE`, `DATA`, `CORS_ORIGINS`, `VAPID_PUBLIC`, `DESKTOP_DEV` — que não são segredos.)
- Fail-closed após o scrub: com import limpo em `production`, `desktop` e `android` sem segredos, `segredos.secret_key()` e `cripto.chave_mestra()` levantam `RuntimeError("Os segredos ainda não foram carregados…")` e `inicializar()` levanta antes de criar o diretório/banco, deixando o retrato `None`. Com env válido em modo desktop: `inicializar()` → `remover_segredos_do_ambiente()` → `os.environ` sem segredos, `secret_key()`/Fernet continuam funcionando (retrato), a guarda tardia segue recusando sem token (401) e com `Host` errado (400).
- VPS real: `uvicorn app.main:app` com `FINCONTROL_ENV=production` e segredos válidos subiu, `/api/health` 200, o banco foi criado no startup do lifespan, `/api/versao` 401, aviso de "NENHUMA CONTA CONFIGURADA". Boots desktop (subprocesso real) e Android (`iniciar`) cobertos pelos testes `test_desktop_boot.py`, `test_android_boot.py`, `test_boot_sem_efeitos.py` (todos verdes na suíte completa e no `-k desktop`).
- `desktop.py:195-199` e `android.py:139-142` importam `app.main` e chamam `inicializar()` explicitamente; `android.py` limpa o ambiente no `finally` depois. `desktop.py` chama `inicializar()` depois do backup e antes de `remover_segredos_do_ambiente()` (provado por `test_desktop_inicializa_antes_de_limpar_o_ambiente…`).
- `inicializar()`: valida antes de tocar no banco, `migrate()` uma vez (trava + flag marcada só após sucesso), descarta o retrato em falha.

### DEBT-03 (SC4): mutação em cópia (`/tmp/v4mut`, árvore rastreada intacta; restaurada por `cp`, `diff -rq` idêntico)

- `grep UPDATE` em `app/`: os 10 `UPDATE ... SET {sets}` interpolados (categorias, compromissos, contas_bancarias, contas_fixas, lote, metas ×2, regras, transferencias, variaveis) chamam `montar_set` com lista fechada; os demais UPDATE têm colunas literais. Não há outro `SET` montado por f-string/concatenação.
- Mutante A (`montar_set` ignora extras): 16 testes falham. Mutante B (checagem desligada): 16 falham.
- Relaxar a lista de cada sítio com `"versao"`: o teste de chave injetada do sítio falha com `DID NOT RAISE ColunaNaoPermitida` em categorias, compromissos, contas_bancarias, contas_fixas, metas, item de meta, transferencias, variaveis e lote (variaveis e entradas); `test_lista_permitida_igual_ao_schema_e_ao_modelo[n]` também falha em todos. **Nota:** em `regras` o teste de chave injetada (`criado_em`) *não* falha com a lista relaxada com `"versao"` (coluna inexistente em `regras`); quem falha é o teste de igualdade com o schema. Relaxando com `"criado_em"` (a coluna que o teste injeta), os dois falham (`test_regras_recusa_chave_injetada` e o de igualdade). Sem impacto no veredicto.

### DEBT-04 / TEST-05 (SC5): controles negativos no app real (cópia)

- Linha de base: `test_if_match_rotas.py` 37 passed.
- N1 (PATCH `/api/categorias/{id}` perde o parâmetro `If-Match`): `test_o_app_real_esta_totalmente_classificado` e `test_espiao_rota_registrada_confere_a_versao[PATCH /api/categorias/…]` falham ("sem If-Match").
- N2 (header declarado, `conferir_versao` removido em compromissos): o espião falha.
- N3 (nova rota DELETE sem classificação): "classifique esta rota: DELETE /api/categorias/nova/{x}".
- 7 controles do verificador sobre app sintético passam; varredura usa `iter_route_contexts` (não vazia: >60 rotas /api).

### Artefatos e contratos

| Verificação | Resultado |
|---|---|
| OpenAPI antes (`dd166c5^`) × depois (HEAD), gerado do `app.openapi()` | **idêntico** (9175 linhas, diff vazio) — sem mudança de contrato público |
| `requirements-dev.lock` | +6 linhas: só `pytest-randomly==5.1.0` com 2 hashes sha256 (conferidos com o PyPI: whl `fb9004e6…`, sdist `cdf8af20…`; autor Adam Johnson; `requires_dist: pytest>=8`; publicado 2026-11-08, > 7 dias) e a anotação `via` do pytest. `requirements-dev.txt`: `pytest-randomly>=5.0` |
| `.github/workflows/testes.yml` | 3 passos: `pytest` (aleatório, sem `-q` para mostrar a semente), `pytest -p no:randomly`, `pytest -k desktop` |
| `ruff check .` (backend) | All checks passed |
| Diff da fase | só `backend/`, `.github/workflows/testes.yml`, `AGENTS.md`, `TAREFAS_PENDENTES.md` (backlog IA-VERSAO, IF-MATCH-428, FASE2-ACHADOS, ROTAS-COLECAO) |
| `desktop.spec` / PyInstaller | `app.inicializacao`/`app.segredos` entram por imports estáticos (função e módulo); sem hiddenimport novo necessário |

### Requirements Coverage

| Requirement | Descrição | Status | Evidência |
|---|---|---|---|
| DEBT-01 | import sem efeitos; `desktop`/`android` chamam a inicialização | ✓ SATISFIED | Boot acima |
| DEBT-02 | `test_desktop_modo.py` sem `inspect.getsource` | ✓ SATISFIED | grep vazio; teste comportamental `FILHO_BOOT` |
| DEBT-03 | `UPDATE ... SET` com lista/helper + chave injetada | ✓ SATISFIED | 10/10 sítios mutados |
| DEBT-04 | rota mutável versionada exige `If-Match`, garantido por varredura | ✓ SATISFIED | N1-N3 |
| TEST-05 | nenhum teste do backend depende da ordem | ✗ BLOCKED | semente 7 falha por vazamento entre `test_compromissos_integracao` e `test_busca` |

Nenhum requisito órfão (REQUIREMENTS.md mapeia exatamente DEBT-01..04 e TEST-05 à fase 4; todos declarados nos planos).

### Anti-Patterns Found

| Arquivo | Pattern | Severidade | Impacto |
|---|---|---|---|
| `tests/test_busca.py` (fixture `db`) | lista manual de tabelas em vez de `limpar_movimento` | 🛑 Blocker | causa a falha em ordem aleatória (SC3/TEST-05) |
| `tests/test_compromissos_integracao.py` (fixture `db`) | sem teardown | 🛑 Blocker | origem do vazamento |
| `grep TBD\|FIXME\|XXX` nos arquivos da fase | — | — | nenhum marcador de dívida |

### Human Verification Required

Nenhum item novo. (Os boots reais de Tauri/Windows/APK permanecem fora do alcance da CI desta fase; a cobertura é por subprocesso e pelos testes `test_desktop_boot`/`test_android_boot`.)

### Gaps Summary

Quatro dos cinco critérios do ROADMAP estão provados no código e por execução (import puro, `montar_set` em 10/10 sítios com mutantes, varredura de `If-Match` com controles negativos, contrato OpenAPI inalterado, lock com hash só com `pytest-randomly`).

O critério 3 **não** está atendido. Os executores validaram as sementes 1-5; a semente 7 expõe uma dependência de ordem preexistente que a fase 4 tinha como objetivo eliminar (TEST-05): `test_busca.py` (fixture `db`) não apaga `compromissos`, e `test_compromissos_integracao.py` os deixa para trás. Como o passo `pytest` da CI roda com semente aleatória, essa dependência já produz vermelho intermitente (1 falha em 12 sementes conhecidas: 1-5 pelos executores, 7-13 aqui). A correção é de dois testes e não toca produção; depois dela convém varrer um intervalo maior de sementes (p.ex. 1-30) para achar outros vazamentos do mesmo tipo.

## Gap closure

Gap do critério 3 (ordem aleatória) fechado só em testes, sem tocar produção:

- `tests/test_busca.py`: a fixture `db` agora chama `limpar_movimento(conn)` (helper compartilhado do `conftest.py`, que já inclui `compromissos`) em vez de uma lista manual de quatro tabelas.
- `tests/test_compromissos_integracao.py`: a fixture `db` ganhou teardown com `limpar_movimento(conn)`, então não deixa compromissos nem `push_subscriptions` para o teste seguinte.

Reprodução antes/depois: `pytest tests -p randomly --randomly-seed=7` (falhava em `test_busca.py::test_periodo_sozinho_e_ordenacao`) passa com 904 passed, 1 skipped.

Varredura executada de fato (`/tmp/fcvenv12r`, pytest-randomly 5.1.0, suíte inteira, `-p randomly --randomly-seed=N`):

- Sementes 1 a 30: todas verdes (904 passed, 1 skipped em cada), sem nenhum outro vazamento de ordem encontrado.
- `-p no:randomly` (`/tmp/fcvenv12`): 904 passed, 1 skipped.
- `-k desktop`: 118 passed, tanto aleatório (`/tmp/fcvenv12r`) quanto em ordem de arquivo (`/tmp/fcvenv12`).
- `ruff check .`: All checks passed.

Critério 3 do ROADMAP atendido; os cinco critérios da fase estão provados.

---

_Verified: 2026-12-20T12:40:00Z_
_Gap closure: 2026-12-20_
_Verifier: Claude (gsd-verifier)_
