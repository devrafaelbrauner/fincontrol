# Painel de vida (etapas 0 e 1A): plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deixar a base pronta (código na `main`, servidor com backup, teste do Google em andamento) e entregar a tela "Hoje" com lembretes próprios e vencimentos.

**Architecture:** Uma tabela nova (`lembretes`), duas rotas novas (`/api/lembretes`, `/api/vencimentos`) e duas telas novas (`/` = Hoje, `/lembretes`). O resumo financeiro atual muda de `/` para `/financas`. A tela "Hoje" faz duas buscas independentes, então uma falha não derruba a outra e o modo offline existente funciona sem mudança. No modo local (desktop e Android com backend embutido) nada muda para o dono.

**Tech Stack:** Python 3.12, FastAPI, SQLite; React 18, TypeScript, Vite, vitest. Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-25-painel-de-vida-design.md`

## O que este plano não cobre

A spec divide a etapa 1 em duas partes que dependem do teste de 8 dias:

- **1A (este plano):** tela "Hoje", lembretes no painel, vencimentos.
- **1B (plano seguinte):** Google Calendar e Google Tarefas, ou o plano B (push e agenda por iCal). É escrito com o resultado da Tarefa 3 em mãos.

**Consequência para o dono:** ao fim da 1A os lembretes aparecem na tela, mas **ainda não avisam no celular**. Os lembretes do iPhone continuam necessários até a 1B.

## Global Constraints

- Base: branch `painel-etapa-1a`, criada da `main` **depois** da Tarefa 1.
- Nenhum agente mescla PR nem publica no servidor sem um "sim" explícito do dono.
- O repositório é público: nenhum dado real, domínio, token ou chave em código, testes, documentos ou commits.
- Migrations só aditivas. Nenhuma alteração nas tabelas financeiras.
- `backend/app/migrations/025_lembretes.sql` é a próxima da sequência (a última é a 024).
- As rotas novas entram em `ROTAS_SO_SERVIDOR` (`backend/app/main.py`): 404 no desktop e no Android embutidos.
- Interface, nomes e mensagens em pt-BR; mensagens de erro são frases que o dono entende.
- SQL sem interpolação de valores. Em SQL, números sem separador (`25000`, nunca `25_000`): o SQLite 3.45, comum em servidores, não aceita.
- Linha versionada: coluna `versao`, `If-Match` no PATCH e no DELETE, `conferir_versao` antes de escrever.
- "Hoje" no backend vem de `app.util.hoje()`; no frontend, de `hojeISO()` (`src/api.ts`).
- Verificação completa, exigida antes de cada PR:
  - `backend/`: `ruff check .` e `python -m pytest tests`
  - `frontend/`: `npm run lint`, `npx tsc --noEmit`, `npx vitest run`, `npx vite build`
- Ambiente de teste do backend precisa de SQLite 3.46 ou mais novo (`python -c "import sqlite3; print(sqlite3.sqlite_version)"`). Com 3.45, 42 testes **já existentes** falham com `unrecognized token`; isso não é regressão.

## Review Focus

1. **O mesmo lembrete recorrente concluído em dois aparelhos** deve gerar uma única próxima ocorrência. (Tarefa 5)
2. **App deixado aberto de um dia para o outro:** ao voltar, "Hoje" mostra o dia novo, e o que era de ontem aparece como atrasado. (Tarefa 8)
3. **Uma das duas buscas falha:** o outro bloco continua na tela, e o que falhou mostra o que já tinha, com aviso. (Tarefa 8)
4. **Lembrete criado sem internet:** aparece na hora, mas não pode ser concluído nem editado até ser salvo no servidor, e a tela explica por quê. (Tarefa 7)
5. **Vencimento na virada do mês:** no dia 28, a conta do dia 2 aparece, sem que consultar congele o valor do mês seguinte. (Tarefa 6)

## Arquivos

| Arquivo | Responsabilidade |
|---|---|
| `scripts/teste_google.py` | Teste descartável da autorização de 8 dias |
| `backend/app/migrations/025_lembretes.sql` | Tabela `lembretes` |
| `backend/app/recorrencia.py` | Calcular a próxima data; sem banco |
| `backend/app/routers/lembretes_pessoais.py` | CRUD, conclusão e reabertura |
| `backend/app/vencimentos.py` | Projetar vencimentos; só lê |
| `backend/app/routers/vencimentos.py` | Rota de vencimentos |
| `frontend/src/lembretes.ts` | Tipos e funções puras de lembrete |
| `frontend/src/components/LembreteModal.tsx` | Criar e editar |
| `frontend/src/components/LembreteLinha.tsx` | Uma linha com caixa de concluir |
| `frontend/src/components/MenuAdicionar.tsx` | "+ Adicionar": lembrete ou transação |
| `frontend/src/pages/Lembretes.tsx` | Lista completa, inclusive sem data e concluídos |
| `frontend/src/pages/Hoje.tsx` | Tela inicial |

`backend/app/lembretes.py` já existe e é o envio de notificações financeiras. Não misturar: por isso o router novo se chama `lembretes_pessoais`.

---

# Etapa 0: preparação

### Task 1: Levar o "v1 Endurecimento" para a `main`

**Files:**
- Modify: `.planning/PROJECT.md` (linha "Escopo" em Constraints) e o bloco gerado correspondente em `AGENTS.md`

**Situação conferida em 25/12/2026:** `gsd/phase-6` está 225 commits à frente da `main`, a `main` não tem nada que falte nela, e a junção não gera conflito.

- [ ] **Step 1: Abrir o PR**

Na branch `gsd/phase-6`, trocar a restrição "sem features novas" (nos dois arquivos) por:

> **Escopo**: o marco v1 (sem features novas) terminou. O marco atual é o painel de vida pessoal, conforme `docs/superpowers/specs/2026-12-25-painel-de-vida-design.md`

Commit `docs: abre o marco do painel de vida`. Abrir PR de `gsd/phase-6` para `main`.

- [ ] **Step 2: Conferir a CI**

Esperado: `Testes` e `Security` verdes. Se algo falhar, relatar antes de corrigir.

- [ ] **Step 3: Pedir ao dono o "sim" para mesclar e, só então, mesclar**

- [ ] **Step 4: Criar a branch de trabalho e trazer spec e plano**

```bash
git switch main && git pull && git switch -c painel-etapa-1a
git add -- docs/superpowers/specs/2026-12-25-painel-de-vida-design.md docs/superpowers/plans/2026-12-25-painel-de-vida-etapas-0-e-1a.md
git commit -m "docs: design e plano do painel de vida"
```

Verificar: `ls backend/app/migrations | tail -1` imprime `024_totp_cifrado.sql`.

### Task 2: Servidor no ar com backup restaurado (feito pelo dono)

**Files:** nenhum no repositório. O roteiro completo é `deploy/README.md`.

- [ ] **Step 1: Descobrir se já está no ar** (na VPS)

```bash
systemctl is-active fincontrol && systemctl is-active fincontrol-backup.timer
curl -s http://127.0.0.1:8000/api/health
```

Esperado se estiver no ar: `active`, `active`, `{"ok":true}`. Se não estiver, seguir `deploy/README.md` do passo 1 ao 9 e voltar aqui.

- [ ] **Step 2: Se já estava no ar, preparar o `.env` antes de atualizar**

Sem `FINCONTROL_BACKUP_PUBKEY`, o deploy desta versão para no início. Na sua máquina, não na VPS:

```bash
mkdir -p ~/.fincontrol-keys && age-keygen -o ~/.fincontrol-keys/backup.age
```

Copie a linha `age1...` que aparecer. Na VPS, abra o arquivo:

```bash
sudo nano /opt/fincontrol/backend/.env
```

Acrescente `FINCONTROL_BACKUP_PUBKEY=age1...` (sem aspas) e confira que existe `FINCONTROL_ENV=production`. Salve com `Ctrl+O`, `Enter`, e saia com `Ctrl+X`. Depois:

```bash
sudo apt install -y age && sudo /opt/fincontrol/deploy/preflight.sh check
```

Esperado: nenhum item faltando.

- [ ] **Step 3: Atualizar**

```bash
cd /opt/fincontrol && sudo ./deploy/deploy.sh
```

Atenção: a partir desta versão, entrar com 2FA depende da `FINCONTROL_FERNET_KEY`. Guarde uma cópia dela fora do servidor.

- [ ] **Step 4: Fazer e restaurar um backup de verdade**

Seguir o bloco "TESTE OBRIGATÓRIO de backup + restore" do `deploy/README.md`. Esperado: `PRAGMA integrity_check` imprime `ok`.

- [ ] **Step 5: Registrar** em `TAREFAS_PENDENTES.md` a data do teste de restauração, sem domínio nem IP.

### Task 3: Teste da autorização do Google por 8 dias

**Files:**
- Create: `scripts/teste_google.py` (descartável, removido ao fim da 1B)

**Interfaces:**
- Produces: a resposta "a autorização dura mais de 7 dias?", que decide o plano da 1B.

- [ ] **Step 1: Criar o projeto no Google Cloud (dono)**

1. Em `console.cloud.google.com`, criar um projeto e ativar **Google Calendar API** e **Google Tasks API**.
2. Em Google Auth Platform, escolher público **Externo** e preencher nome e e-mails.
3. Em **Público-alvo (Audience)**, clicar em **Publicar app** e confirmar que o estado mostra **Em produção**.
4. Em **Clientes**, criar um cliente do tipo **App para computador** e baixar o JSON.
5. Guardar fora do repositório: `mv ~/Downloads/client_secret_*.json ~/.fincontrol-google-cliente.json`

Se o botão "Publicar app" estiver desabilitado, anotar isso e **continuar mesmo assim**: em modo de teste, os 8 dias vão confirmar a expiração.

- [ ] **Step 2: Escrever `scripts/teste_google.py`** (só biblioteca padrão, sem testes)

Três comandos:

- `autorizar`: abre o navegador, recebe o retorno em `http://127.0.0.1:<porta livre>`, com PKCE, `state`, `access_type=offline` e `prompt=consent`; grava o refresh token e a data em `~/.fincontrol-google-teste.json` com permissão `600`.
- `verificar`: troca o refresh token por um access token e imprime `OK: autorização válida há N dias` ou `EXPIROU após N dias: <erro do Google>`.
- `ensaio`: cria um calendário secundário "FinControl teste", cria, lê e apaga um evento com hora; cria, lê e apaga uma tarefa com data; apaga o calendário; imprime um `OK` por passo.

Permissões pedidas, e nenhuma outra:

```
https://www.googleapis.com/auth/calendar.app.created
https://www.googleapis.com/auth/calendar.events.readonly
https://www.googleapis.com/auth/calendar.calendarlist.readonly
https://www.googleapis.com/auth/tasks
```

O script nunca imprime token nem segredo.

- [ ] **Step 3: Rodar no dia 0 (dono)**

```bash
python3 scripts/teste_google.py autorizar && python3 scripts/teste_google.py ensaio && python3 scripts/teste_google.py verificar
```

Esperado: todos os passos com `OK` e `autorização válida há 0 dias`.

- [ ] **Step 4: Commit** `chore: teste descartável da autorização do Google`

- [ ] **Step 5: Rodar `verificar` a partir do 8º dia** e registrar o resultado em `TAREFAS_PENDENTES.md`.

Os passos 1 a 4 liberam a Tarefa 4. Não é preciso esperar os 8 dias.

---

# Etapa 1A: tela "Hoje"

### Task 4: Tabela de lembretes e cálculo de repetição

**Files:**
- Create: `backend/app/migrations/025_lembretes.sql`, `backend/app/recorrencia.py`
- Modify: `backend/tests/test_totp_cifrado.py` (`test_024_e_a_unica_migration_nova_e_idempotente`), `backend/tests/conftest.py` (`TABELAS_MOVIMENTO`)
- Test: `backend/tests/test_recorrencia.py`

**Interfaces:**
- Produces: `REPETICOES: tuple[str, ...]` e `proxima_data(data: date, repeticao: str, dia_ancora: int | None, hoje_: date) -> date`

- [ ] **Step 1: Escrever os testes**

```python
from datetime import date
import pytest
from app.recorrencia import proxima_data

D = date.fromisoformat

@pytest.mark.parametrize("data, repeticao, ancora, hoje_, esperado", [
    ("2026-01-05", "diaria", None, "2026-01-05", "2026-01-06"),
    ("2026-01-05", "diaria", None, "2026-01-08", "2026-01-09"),   # 3 dias de atraso
    ("2026-01-06", "diaria", None, "2026-01-05", "2026-01-07"),   # concluído antes da hora
    ("2026-01-05", "semanal", None, "2026-01-07", "2026-01-12"),  # mantém a segunda-feira
    ("2026-01-05", "semanal", None, "2026-01-12", "2026-01-19"),
    ("2026-01-31", "mensal", 31, "2026-01-31", "2026-02-28"),
    ("2026-02-28", "mensal", 31, "2026-02-28", "2026-03-31"),     # volta ao dia 31
    ("2026-12-10", "mensal", 10, "2026-12-10", "2027-01-10"),
    ("2028-02-29", "anual", 29, "2028-02-29", "2029-02-28"),
    ("2031-02-28", "anual", 29, "2031-02-28", "2032-02-29"),
])
def test_proxima_data(data, repeticao, ancora, hoje_, esperado):
    assert proxima_data(D(data), repeticao, ancora, D(hoje_)) == D(esperado)

def test_sem_repeticao_nao_tem_proxima():
    with pytest.raises(ValueError):
        proxima_data(D("2026-01-05"), "nenhuma", None, D("2026-01-05"))
```

- [ ] **Step 2: Rodar** `python -m pytest tests/test_recorrencia.py`. Esperado: falha com `No module named 'app.recorrencia'`.

- [ ] **Step 3: Implementar `backend/app/recorrencia.py`**

`REPETICOES = ("nenhuma", "diaria", "semanal", "mensal", "anual")`. Regra única: a primeira data da série que seja maior que `max(data, hoje_)`. Mensal e anual usam `dia_ancora`, limitado ao último dia do mês.

- [ ] **Step 4: Criar a migration**

```sql
-- Lembretes pessoais. Não confundir com lembretes_enviados (007), que é o registro
-- das notificações financeiras já enviadas.
CREATE TABLE lembretes (
  id INTEGER PRIMARY KEY,
  titulo TEXT NOT NULL,
  nota TEXT,
  data TEXT,                 -- YYYY-MM-DD
  hora TEXT,                 -- HH:MM
  repeticao TEXT NOT NULL DEFAULT 'nenhuma'
    CHECK (repeticao IN ('nenhuma', 'diaria', 'semanal', 'mensal', 'anual')),
  dia_ancora INTEGER,        -- dia original (31 continua 31 depois de fevereiro)
  -- UNIQUE: concluir duas vezes nunca cria duas próximas ocorrências.
  gerado_de INTEGER UNIQUE REFERENCES lembretes(id) ON DELETE SET NULL,
  concluido_em TEXT,
  versao INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (hora IS NULL OR data IS NOT NULL),
  CHECK (repeticao = 'nenhuma' OR data IS NOT NULL)
);
CREATE INDEX idx_lembretes_abertos ON lembretes (concluido_em, data);
```

- [ ] **Step 5: Ajustar os dois testes que travam a lista**

Em `test_totp_cifrado.py`, remover só a linha `assert nomes[-1] == "024_totp_cifrado.sql"` e renomear o teste para `test_024_mantem_a_posicao_e_e_idempotente`. Em `conftest.py`, acrescentar `"lembretes"` a `TABELAS_MOVIMENTO`.

- [ ] **Step 6: Rodar** `python -m pytest tests/test_recorrencia.py tests/test_totp_cifrado.py tests/test_migracoes.py`. Esperado: tudo passa.

- [ ] **Step 7: Commit** `feat(lembretes): tabela e cálculo da próxima ocorrência`

### Task 5: API de lembretes

**Files:**
- Create: `backend/app/routers/lembretes_pessoais.py`
- Modify: `backend/app/main.py` (import, `ROTAS_SO_SERVIDOR`, laço de `include_router`), `backend/app/util.py` (`TABELAS_VERSIONADAS`), `backend/tests/test_if_match_rotas.py` (`REGISTRO`), `backend/tests/test_desktop_modo.py` e `backend/tests/test_android_boot.py` (listas de rotas que dão 404)
- Test: `backend/tests/test_lembretes_pessoais.py`

**Interfaces:**
- Consumes: `proxima_data`, `REPETICOES`; `conferir_versao`, `montar_set`, `DataISO`, `hoje` de `app.util`
- Produces: item JSON `{id, titulo, nota, data, hora, repeticao, concluido: bool, concluido_em, versao}` e as rotas:

| Rota | Efeito |
|---|---|
| `GET /api/lembretes` | Abertos; com data primeiro, por data e hora (sem hora por último no dia); sem data no fim |
| `GET /api/lembretes?concluidos=1` | Os 100 concluídos mais recentes |
| `POST /api/lembretes` | 201, `{"id"}` |
| `PATCH /api/lembretes/{lembrete_id}` | Edita, conclui (`concluido: true`) ou reabre (`concluido: false`) |
| `DELETE /api/lembretes/{lembrete_id}` | `{"ok": true}` |

- [ ] **Step 1: Escrever os testes** (fixture `db` com `limpar_movimento`, cliente `autenticado`; datas fixas, com `hoje` do router trocado por `monkeypatch` para 05/01/2026)

| Teste | Confere |
|---|---|
| `test_criar_e_listar_na_ordem` | Criados fora de ordem: 05/01 09:00, 05/01 sem hora, 06/01, sem data saem nesta ordem |
| `test_titulo_vazio_422` | `"  "` dá 422 "Informe o título do lembrete" |
| `test_hora_sem_data_422` | 422 "Escolha uma data para usar um horário" |
| `test_repeticao_sem_data_422` | 422 "Escolha uma data para repetir o lembrete" |
| `test_hora_invalida_422` | `"25:00"`, `"9:00"` e `"09:60"` dão 422 |
| `test_tirar_a_data_de_um_recorrente_422` | PATCH `{"data": null}` em semanal dá 422 e a linha não muda |
| `test_concluir_sai_dos_abertos` | Some de `GET /lembretes`; aparece em `?concluidos=1` com `concluido: true` |
| `test_concluir_recorrente_cria_a_proxima` | Semanal de 05/01 concluído: resta um aberto em 12/01, com mesmo título, nota, hora e repetição |
| `test_mensal_no_dia_31_volta_ao_31` | Concluir 31/01 dá 28/02; concluir esse dá 31/03 |
| `test_concluir_duas_vezes_gera_uma_so` | Dois PATCH `concluido: true` sem `If-Match`: um único aberto |
| `test_reabrir_remove_a_proxima_intocada` | Reabrir: só o original aberto |
| `test_reabrir_preserva_a_proxima_editada` | Próxima editada (versão 2) antes de reabrir: as duas abertas; concluir o original de novo não cria outra |
| `test_versao_velha_409` | `If-Match: 1` após uma edição dá 409 e nada muda |
| `test_excluir_e_404` | DELETE dá 200; repetir, ou PATCH no id, dá 404 |

- [ ] **Step 2: Rodar** `python -m pytest tests/test_lembretes_pessoais.py`. Esperado: falham com 404.

- [ ] **Step 3: Implementar o router**, no padrão de `routers/compromissos.py`

  - `COLUNAS_EDITAVEIS = frozenset({"titulo", "nota", "data", "hora", "repeticao", "dia_ancora"})`. `concluido` não é coluna: é tratado à parte, depois dos outros campos, na mesma transação.
  - Hora validada por `^([01]\d|2[0-3]):[0-5]\d$`.
  - As regras de data valem para o **estado final** da linha (atual mais PATCH), não só para o que veio no corpo.
  - `dia_ancora` = dia de `data` quando a repetição é mensal ou anual; recalculado quando `data` ou `repeticao` mudam; copiado para a próxima ocorrência.
  - Concluir: grava `concluido_em` e, se houver repetição, `INSERT OR IGNORE` da próxima com `gerado_de` = id. Já concluído: responde `{"ok": true}` sem escrever.
  - Reabrir: limpa `concluido_em` e apaga a linha com `gerado_de` = id somente se ela estiver aberta e com `versao = 1`.

- [ ] **Step 4: Registrar nas listas obrigatórias**

  - `TABELAS_VERSIONADAS`: `"lembretes"`.
  - `REGISTRO`: `("PATCH", "/api/lembretes/{lembrete_id}"): "lembretes"` e o mesmo para `DELETE`.
  - `ROTAS_SO_SERVIDOR`: `lembretes_pessoais.router`.
  - Listas de 404 nos testes de desktop e Android: `("GET", "/api/lembretes")` e `("POST", "/api/lembretes")`.

- [ ] **Step 5: Rodar** `python -m pytest tests/test_lembretes_pessoais.py tests/test_if_match_rotas.py tests/test_patch_colunas.py tests/test_desktop_modo.py tests/test_android_boot.py && ruff check .`. Esperado: tudo passa.

- [ ] **Step 6: Commit** `feat(lembretes): API de lembretes pessoais`

### Task 6: API de vencimentos

**Files:**
- Create: `backend/app/vencimentos.py`, `backend/app/routers/vencimentos.py`
- Modify: `backend/app/main.py`, `backend/tests/test_desktop_modo.py`, `backend/tests/test_android_boot.py`
- Test: `backend/tests/test_vencimentos.py`

**Interfaces:**
- Consumes: `vencimento`, `competencia_de`, `somar_meses` de `app.util`; `DIAS_ATRASO_MAX` de `app.lembretes`
- Produces: `proximos(db: sqlite3.Connection, hoje_: date, dias: int) -> dict` e `GET /api/vencimentos?dias=7` (0 a 31, padrão 7), que devolvem:

```json
{"itens": [{"tipo": "fixa", "nome": "Condomínio", "valor_cents": 90000,
            "vencimento": "2026-01-10", "status": "pendente"}],
 "falta_pagar_mes_cents": 310000}
```

`tipo`: `fixa` ou `compromisso`. `status`: `pendente` ou `atrasado`. `valor_cents` pode ser `null` (compromisso sem valor).

- [ ] **Step 1: Escrever os testes** (chamam `proximos` com data fixa)

| Teste | Confere |
|---|---|
| `test_janela_inclui_hoje_e_o_ultimo_dia` | Em 05/01 com `dias=7`: contas dos dias 5 e 12 entram, a do dia 13 não |
| `test_virada_de_mes_sem_gravar` | Em 28/01, conta do dia 2 aparece em `2026-02-02`; `COUNT(*)` de `lancamentos_fixos` é igual antes e depois |
| `test_valor_editado_vale_mais_que_o_estimado` | Lançamento do mês com valor editado: usa o editado |
| `test_paga_nao_aparece` | Nem em `itens` nem na soma |
| `test_atraso_do_mes_anterior` | Lançamento de dezembro existente e não pago aparece `atrasado`; conta criada hoje não gera atraso em dezembro |
| `test_atraso_com_mais_de_60_dias_fica_fora` | Não aparece |
| `test_compromisso_parcial_mostra_o_que_falta` | Total 120000, pago 40000: `valor_cents` 80000 |
| `test_compromisso_sem_valor` | Aparece com `valor_cents: null` e não entra na soma |
| `test_falta_pagar_conta_o_mes_inteiro` | Em 05/01, conta do dia 25 fora de `itens`, mas dentro de `falta_pagar_mes_cents` |
| `test_ordem` | Por vencimento, depois nome |
| `test_rota_valida_dias` | `dias=32` dá 422; sem parâmetro equivale a 7 |

- [ ] **Step 2: Rodar** `python -m pytest tests/test_vencimentos.py`. Esperado: falha de import.

- [ ] **Step 3: Implementar**

A regra de projeção é a de `lembretes.pendencias`: ler `contas_fixas` ativas, usar `lancamentos_fixos` só para valor editado e pagamento, e aceitar mês anterior apenas quando a linha existe. **Não chamar `gerar_lancamentos_fixos`**: gravar o mês seguinte congelaria o valor estimado. `falta_pagar_mes_cents` soma o que está em aberto com vencimento no mês de `hoje_`.

- [ ] **Step 4: Montar a rota** em `main.py` e em `ROTAS_SO_SERVIDOR`; acrescentar `("GET", "/api/vencimentos")` às duas listas de 404.

- [ ] **Step 5: Rodar** `python -m pytest tests/test_vencimentos.py tests/test_lembretes.py tests/test_dashboard.py tests/test_desktop_modo.py tests/test_android_boot.py && ruff check .`. Esperado: tudo passa.

- [ ] **Step 6: Commit** `feat(vencimentos): próximos vencimentos sem gravar lançamentos`

### Task 7: Tela de lembretes, com uso sem internet

**Files:**
- Create: `frontend/src/lembretes.ts`, `frontend/src/components/LembreteModal.tsx`, `frontend/src/components/LembreteLinha.tsx`, `frontend/src/pages/Lembretes.tsx`
- Modify: `frontend/src/api.ts` (`ENFILEIRAVEIS`), `frontend/src/offline/otimista.ts` (`RECURSOS`), `frontend/src/App.tsx` (rota e título), `frontend/src/components/Atalhos.tsx`
- Test: `frontend/src/lembretes.test.ts`, `frontend/src/pages/Lembretes.test.tsx`, `frontend/src/offline/offline.test.ts`

**Interfaces:**
- Produces:

```ts
export type Repeticao = "nenhuma" | "diaria" | "semanal" | "mensal" | "anual";
export type Lembrete = {
  id: number; titulo: string; nota?: string | null; data?: string | null; hora?: string | null;
  repeticao?: Repeticao; concluido?: boolean; concluido_em?: string | null; versao?: number;
};
export function estaPendente(l: Lembrete): boolean;              // id < 0: ainda não salvo no servidor
export function separarHoje(lista: Lembrete[], hoje: string):
  { comHora: Lembrete[]; semHora: Lembrete[]; atrasados: Lembrete[] };  // só abertos com data <= hoje
export async function concluirLembrete(l: Lembrete, concluido: boolean): Promise<void>;
// <LembreteModal aberto aoFechar lembrete={Lembrete | null} />
// <LembreteLinha lembrete aoEditar mostrarData? atrasado? />
```

Os campos opcionais existem porque o item criado sem internet traz só o que foi digitado.

- [ ] **Step 1: Escrever os testes das funções e do offline**

```ts
const L = (p: Partial<Lembrete>): Lembrete => ({ id: 1, titulo: "x", ...p });

it("separa e ordena os lembretes do dia", () => {
  const r = separarHoje([
    L({ id: 1, data: "2026-01-05", hora: "14:00" }), L({ id: 2, data: "2026-01-05", hora: "09:00" }),
    L({ id: 3, data: "2026-01-05" }), L({ id: 4, data: "2026-01-03" }), L({ id: 5, data: "2026-01-06" }),
    L({ id: 6 }), L({ id: 7, data: "2026-01-05", concluido: true }),
  ], "2026-01-05");
  expect(r.comHora.map((l) => l.id)).toEqual([2, 1]);
  expect(r.semHora.map((l) => l.id)).toEqual([3]);
  expect(r.atrasados.map((l) => l.id)).toEqual([4]);
});
```

Em `offline.test.ts`: `localizarRecurso("/lembretes/3")` dá `{ id: 3, ehGrupo: false }`, e um POST em `/lembretes` põe a linha com id negativo no snapshot.

- [ ] **Step 2: Escrever os testes da tela** (`api` simulada, como em `Dashboard.test.tsx`)

| Teste | Confere |
|---|---|
| `agrupa em Atrasados, Hoje, Próximos e Sem data` | Títulos sob o grupo certo; grupo vazio não aparece |
| `cria um lembrete` | POST `/lembretes` com `{titulo, nota, data, hora, repeticao}`; vazios vão como `null` |
| `sem data, hora e repetição ficam desabilitadas` | E a tela diz "Escolha uma data para usar horário ou repetição" |
| `conclui com a versão lida` | PATCH `/lembretes/1`, corpo `{"concluido":true}`, `If-Match: "3"` |
| `lembrete ainda não salvo não pode ser concluído` | id `-2`: caixa e botão de editar desabilitados, com o texto "Aguardando conexão para salvar" |
| `conflito recarrega` | Erro 409: aviso "Este lembrete mudou em outro aparelho. A lista foi atualizada." e nova busca |
| `mostra concluídos e reabre` | Alternar busca `/lembretes?concluidos=1`; reabrir manda `{"concluido":false}` |
| `lista vazia convida a criar` | "Nenhum lembrete. Crie o primeiro." |

- [ ] **Step 3: Rodar** `npx vitest run src/lembretes.test.ts src/pages/Lembretes.test.tsx src/offline`. Esperado: os novos falham.

- [ ] **Step 4: Implementar**

  - `RECURSOS`: `{ prefixo: "/lembretes", campoId: "id", container: null, aceitaPost: true }`. `ENFILEIRAVEIS`: `"/lembretes"`.
  - As listas descartam `concluido === true` ao mostrar abertos: é assim que concluir sem internet tira o item da tela.
  - `LembreteModal` usa `Modal`, `useToast` e `useAtualizacao`, como `pages/Compromissos.tsx`. Excluir pede confirmação.
  - `Atalhos` e a rota `/lembretes` só existem quando `!isBackendLocal()`. O atalho entra logo depois de "Visão geral", com `IcSino`.

- [ ] **Step 5: Rodar** `npx vitest run && npm run lint && npx tsc --noEmit`. Esperado: tudo passa.

- [ ] **Step 6: Commit** `feat(lembretes): tela de lembretes com uso offline`

### Task 8: Tela "Hoje" e mudança do resumo para `/financas`

**Files:**
- Create: `frontend/src/pages/Hoje.tsx`
- Modify: `frontend/src/App.tsx`, `frontend/src/components/Atalhos.tsx`, `frontend/src/pages/Dashboard.tsx` (deixa de renderizar `Atalhos` fora do modo local), `frontend/src/app.css`
- Test: `frontend/src/pages/Hoje.test.tsx`, `frontend/src/App.test.tsx`

**Interfaces:**
- Consumes: `separarHoje`, `LembreteLinha`, `LembreteModal`; `GET /lembretes`; `GET /vencimentos?dias=7`

- [ ] **Step 1: Escrever os testes de `Hoje`**

| Teste | Confere |
|---|---|
| `mostra os lembretes na ordem` | 09:00, 14:00, sem hora, e por fim o atrasado com a palavra "atrasado" |
| `mostra vencimentos e o total` | "Condomínio", "10/01", "R$ 900,00" e "Falta pagar no mês: R$ 3.100,00" |
| `vencimento sem valor` | "valor a definir", nunca "R$ 0,00" |
| `falha nos vencimentos não some com os lembretes` | Lembretes na tela e "Não foi possível carregar os vencimentos." com "Tentar de novo" |
| `falha depois de carregar mantém o que havia` | Na segunda busca com erro, os itens anteriores continuam, com o aviso |
| `vira o dia` | Com o relógio em 05/01, "Pagar guia" de 05/01 está em hoje; relógio em 06/01 e evento `fincontrol:atualizar`: aparece como atrasado, e o cabeçalho mostra o dia novo |
| `blocos vazios ocupam uma linha` | "Nada para hoje. Criar lembrete" e "Nenhuma conta vence nos próximos 7 dias." |

- [ ] **Step 2: Escrever os testes de `App`** (páginas simuladas)

| Teste | Confere |
|---|---|
| `servidor: início é Hoje` | `/` mostra Hoje; `/financas` mostra o Dashboard |
| `modo local: início continua o resumo` | Com `isBackendLocal() = true`, `/` e `/financas` mostram o Dashboard; `/lembretes` volta para `/` |
| `seletor de mês só nas telas financeiras` | Ausente em `/` e `/lembretes`; presente em `/financas` e `/fixas` |

- [ ] **Step 3: Rodar** `npx vitest run src/pages/Hoje.test.tsx src/App.test.tsx`. Esperado: falham.

- [ ] **Step 4: Implementar**

  - Cada bloco tem seu próprio estado de carregamento e erro. Um erro nunca limpa os dados já exibidos.
  - `hojeISO()` é lido a cada atualização, não uma vez ao montar.
  - Ordem no celular: lembretes, vencimentos, atalhos. No desktop, lembretes e vencimentos lado a lado, atalhos abaixo.
  - Clicar em um vencimento leva a `/fixas` ou `/compromissos`. Marcar como pago ali é da etapa 3.
  - Atalhos no servidor: "Hoje" (`/`) e "Finanças" (`/financas`, `IcVisao`). No modo local, a lista atual, sem mudança.
  - Projetos e "Para rever" não aparecem ainda: são da etapa 2.

- [ ] **Step 5: Rodar** `npx vitest run && npm run lint && npx tsc --noEmit && npx vite build`. Esperado: tudo passa.

- [ ] **Step 6: Conferir na tela**, com o app rodando: 390 px e 1280 px de largura, claro e escuro, sem rolagem lateral.

- [ ] **Step 7: Commit** `feat(hoje): tela inicial com lembretes e vencimentos`

### Task 9: Menu "+ Adicionar"

**Files:**
- Create: `frontend/src/components/MenuAdicionar.tsx`
- Modify: `frontend/src/App.tsx` (botão do cabeçalho e botão flutuante)
- Test: `frontend/src/components/MenuAdicionar.test.tsx`

**Interfaces:**
- Produces: `<MenuAdicionar aberto aoFechar aoLembrete={() => void} aoTransacao={() => void} />`

- [ ] **Step 1: Escrever os testes:** o menu mostra "Lembrete" e "Transação"; cada um chama só o seu retorno e fecha o menu; Esc fecha. Em `App.test.tsx`: no modo local, o botão abre a transação direto, sem menu.

- [ ] **Step 2: Rodar** `npx vitest run src/components/MenuAdicionar.test.tsx src/App.test.tsx`. Esperado: falham.

- [ ] **Step 3: Implementar** sobre `Modal`, que já cuida de Esc e foco. No servidor o botão se chama "Adicionar". "Nota" e "Ideia de projeto" entram na etapa 2.

- [ ] **Step 4: Rodar** `npx vitest run && npm run lint && npx tsc --noEmit`. Esperado: tudo passa.

- [ ] **Step 5: Commit** `feat(hoje): menu para adicionar lembrete ou transação`

### Task 10: Lembretes na busca global

**Files:**
- Modify: `backend/app/routers/busca.py`, `frontend/src/components/BuscaGlobal.tsx`
- Test: `backend/tests/test_busca.py`, `frontend/src/components/BuscaGlobal.test.tsx` (novo)

**Interfaces:**
- Produces: item de busca `{"tipo": "lembrete", "id", "descricao", "valor_cents": null, "data": str | null, "concluido": bool}`

- [ ] **Step 1: Escrever os testes**

Backend: "reuniao" acha "Reunião" pelo título e pela nota; filtro de período recorta por `data` e exclui os sem data; **com `valor_min` ou `valor_max`, nenhum lembrete volta**; lembrete sem data não quebra a ordenação e fica por último. Frontend: o grupo "Lembretes" aparece sem valor em reais, sem caixa de seleção, e clicar leva a `/lembretes`.

- [ ] **Step 2: Rodar** `python -m pytest tests/test_busca.py` e `npx vitest run src/components/BuscaGlobal.test.tsx`. Esperado: os novos falham.

- [ ] **Step 3: Implementar.** Seguir as fontes que já existem em `busca.py`, com `LIMITE + 1`. Conferir a ordenação final e todo uso de `valor_cents` e `data` no frontend, que hoje não esperam `null`. No modo embutido (`MODO_DESKTOP`), a fonte é ignorada.

- [ ] **Step 4: Rodar** os mesmos comandos, mais `ruff check .`, `npm run lint` e `npx tsc --noEmit`. Esperado: tudo passa.

- [ ] **Step 5: Commit** `feat(busca): inclui lembretes`

### Task 11: Documentação e entrega

**Files:**
- Modify: `CHANGELOG.md`, `README.md`, `PLANO.md`, `TAREFAS_PENDENTES.md`

- [ ] **Step 1: Atualizar os documentos**

  - `CHANGELOG.md`, em "Não lançado": tela Hoje, lembretes, vencimentos, resumo em `/financas`; dizer que os lembretes ainda não notificam.
  - `README.md`: o app deixa de ser só de finanças, em uma frase.
  - `PLANO.md`: na decisão "Calendário", registrar que a integração com o Google foi reaberta em 25/12/2026, com link para a spec.
  - `TAREFAS_PENDENTES.md`: resultado do teste do Google, etapa 1B e etapas 2 a 4.

- [ ] **Step 2: Rodar a verificação completa** (Global Constraints), mais `python -m pytest tests -p no:randomly` e `python -m pytest tests -k desktop`. Esperado: zero falhas.

- [ ] **Step 3: Testar o caminho inteiro**, com o app rodando e um banco de teste: criar lembrete para hoje; vê-lo em "Hoje"; desligar a rede, concluir, religar; conferir que continua concluído. Criar um semanal, concluir e ver a próxima data.

- [ ] **Step 4: Commit** `docs: painel de vida, etapa 1A` e abrir o PR `painel-etapa-1a` para `main`.

- [ ] **Step 5: Pedir ao dono o "sim" para mesclar.** Publicar no servidor é um segundo "sim", com `cd /opt/fincontrol && sudo ./deploy/deploy.sh`.
