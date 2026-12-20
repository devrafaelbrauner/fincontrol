# Phase 4: Refatoração do Backend - Context

**Gathered:** 2026-12-20
**Status:** Ready for planning

<domain>
## Phase Boundary

O backend sobe de forma explícita e previsível, e nenhum PATCH ou rota versionada depende de convenção silenciosa. Requisitos: DEBT-01, DEBT-02, DEBT-03, DEBT-04, TEST-05. Só backend (`backend/`); sem mudança de contrato público de API.

Critérios de sucesso do ROADMAP:
1. `import app.main` num REPL não migra o banco nem lê segredos; `desktop.py` e `android.py` chamam a inicialização explicitamente e os quatro modos continuam subindo.
2. `test_desktop_modo.py` verifica comportamento (sem `inspect.getsource`) e `test_desktop_boot.py` também passa isolado.
3. A suíte do backend passa em ordem aleatória, com `-p no:randomly` e com `-k` isolando os testes de desktop.
4. Todo PATCH que monta `UPDATE ... SET` usa lista de colunas permitidas ou o helper único, e um teste com chave injetada falha se uma coluna não permitida for aceita.
5. Um teste varre `app.routes` e falha se uma rota mutável de tabela versionada não exigir `If-Match`.

</domain>

<decisions>
## Implementation Decisions

### Fronteira de inicialização (DEBT-01/02)
- Importar `app.main` sem efeitos: nada de `migrate()`, `_validar_ambiente()` nem `_avisar_se_sem_conta()` em escopo de módulo (hoje `main.py:75-76,98`), e sem ler segredos no import (`auth.py:21-36`, `cripto.py:20-29`, `db.py:9-11` resolvem configuração/chave ao importar). Uma função explícita de inicialização, chamada pelo `lifespan` no servidor (VPS) e explicitamente por `desktop.py` e `android.py` depois do backup pré-migração; os quatro modos (VPS, sidecar desktop, Android embutido, Capacitor remoto = cliente do servidor) continuam subindo. — **Reversibility:** costly — toca a montagem do app e todos os modos de boot; desfazer exige reabrir `desktop.py`/`android.py`/`main.py`.
- `test_desktop_modo.py` passa a verificar comportamento (sem `inspect.getsource`); `test_desktop_boot.py` passa isolado e fora de ordem (hoje a fixture `no_ar` é de módulo e `test_eof_no_stdin_encerra_em_ate_3s` encerra o processo compartilhado).
- Ordem aleatória: adicionar `pytest-randomly` como dependência de dev pinada com hash (`requirements-dev.txt` + `requirements-dev.lock`); suíte passa com ele, com `-p no:randomly` e com `-k desktop`.

### PATCH seguro (DEBT-03)
- Um helper único que recebe os campos e um conjunto explícito de colunas permitidas e rejeita/ignora o resto, em vez de confiar na serialização do modelo Pydantic. Sítios (10): categorias, compromissos (já tem `COLUNAS_EDITAVEIS`), contas_bancarias, contas_fixas, metas (e itens), regras, transferencias, variaveis, e `lote`. Teste com chave injetada falha se uma coluna fora da lista for aceita. Local e nome do helper ficam a critério do Claude. — **Reversibility:** reversible (assinatura interna `(campos, colunas_permitidas)`).

### If-Match (DEBT-04/TEST-05)
- Header continua opcional em runtime (o contrato atual, afirmado por `test_concorrencia.py`, não muda). O teste varre `app.routes` e falha se uma rota mutável (PATCH/PUT/DELETE e as POST de ação de linha existente) de tabela em `TABELAS_VERSIONADAS` não declarar o parâmetro `If-Match` e chamar a checagem de versão. A associação rota→tabela é registrada explicitamente (metadado/registro mantido), não inferida do texto do caminho. — **Reversibility:** moderate (o registro vira contrato mantido).
- Exceções documentadas no próprio teste, com motivo: `POST /api/lote` (versão por item no corpo), rotas de IA que atualizam linha versionada (`ia.py:275-297,307-333,553-569`), criações (sem linha anterior), e `regras` (fora de `TABELAS_VERSIONADAS`, intencional). O endurecimento dessas rotas vai para `TAREFAS_PENDENTES.md`, fora desta fase.

### Decided autonomously
- [pytest-randomly] Q: "como obter ordem aleatória" → Selected: "dev-dependency pinada com hash, mesmo padrão dos locks de `uv pip compile`; verificar legitimidade do pacote antes de instalar" — reversible: só dev
- [escopo] Q: "bugs achados pelos testes ficam fora" → Selected: "só DEBT-01..04 e TEST-05; achados da fase 2 (analisar sem MAX_LINHAS, DTSTAMP, OFX) seguem no backlog" — reversible: backlog

### Claude's Discretion
Nome e local do helper de PATCH, forma do registro rota→tabela, nome da função de inicialização, como isolar os testes de desktop.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `backend/app/util.py:142-145` `TABELAS_VERSIONADAS`; `conferir_versao` (`util.py:173`); `COLUNAS_EDITAVEIS` em `compromissos.py` e `metas.py` (itens) como modelo do helper; fixtures de `backend/tests/conftest.py` (fase 2: `limiter_ligado`, harness de login); `test_desktop_boot.py` (subprocesso real).

### Established Patterns
- Python 3.12 venv `/tmp/fcvenv12` (o python do sistema falha com SQLite 3.45); `ruff` com `ruff.toml` (imports no topo, exceto em `app/main.py`); locks com hash gerados por `uv pip compile --universal --python-version 3.12 --generate-hashes`.

### Integration Points
- `desktop.py:194` e `android.py:139` importam `app.main` depois de definir segredos no ambiente; hoje o desktop remove os segredos depois.

</code_context>

<specifics>
## Specific Ideas

Código e comentários em português. Nenhuma mudança de contrato público.

</specifics>

<deferred>
## Deferred Ideas

- Endurecer IA/`lote` com checagem de versão; header If-Match obrigatório (428); achados da fase 2.

</deferred>
