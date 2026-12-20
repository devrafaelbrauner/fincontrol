# Phase 4: Refatoração do Backend - Pattern Map

**Mapped:** 2026-12-20
**Files analyzed:** 30 (7 novos de produção/teste + 23 modificados, contando os 10 sítios de UPDATE um a um)
**Analogs found:** 28 / 30 (2 sem analog direto: o teste "closed-world" de rotas e o wrapper lazy do guard têm só analogs parciais)

Todos os analogs abaixo são arquivos **rastreados** (`git ls-files` confere para `main.py`, `desktop.py`, `android.py`, `conftest.py`, `requirements-dev.lock`, `testes.yml`, `TAREFAS_PENDENTES.md`; os demais são fontes de `backend/app` e `backend/tests` do mesmo tipo). Nenhum espelho/instalação ignorada pelo git.

Convenções do projeto que valem para **todo** arquivo (AGENTS.md / `ruff.toml`): código e comentários em português (acentos em prosa, nenhum em identificador); imports relativos dentro de `backend/app/`, absolutos nos testes (`from app import …`, `from .conftest import …`, `from tests.test_desktop_boot import …`); imports no topo exceto em `app/main.py` (PLC0415 está ligado só lá — **não** crie import dentro de função em `main.py`; mova os helpers de validação para o módulo novo); testes planos `tests/test_<assunto>.py`, docstring do módulo primeiro, nomes `snake_case` descritivos em português, divisores `# ---------- … ----------`, sem classes; `# noqa: E402` só nos imports tardios do `conftest.py`. Comandos: `cd backend && /tmp/fcvenv12/bin/python -m pytest …` (o python do sistema quebra com SQLite 3.45); `ruff` em `/tmp/fcvenv12/bin/ruff`.

## File Classification

| Arquivo novo/modificado | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `backend/app/inicializacao.py` (NOVO: `inicializar()`, flag+lock, validação movida de `main.py`) | service (boot seam) | batch/one-shot, idempotente | `backend/app/main.py:30-98` (código que será movido) + `backend/app/android.py:106-113` (flag+`_trava`) | exact (origem do código) |
| `backend/app/segredos.py` ou dentro de `inicializacao.py` (NOVO: cache lazy de SECRET_KEY/Fernet/token/porta/VAPID_PRIVATE) | utility (config) | request-response (leitura cacheada) | `backend/app/cripto.py:20-33` (`_master_key()` pura + `_fernet()`) | role-match |
| `backend/app/main.py` (MOD: `lifespan` chama `inicializar()`, sem `migrate()`/validate no escopo de módulo, `DesktopGuard` lazy) | config/composition | event-driven (lifespan) | `backend/app/main.py:101-112` (lifespan atual) e `main.py:159-172` (`LimiteCorpo`, ASGI puro) | exact |
| `backend/app/auth.py` (MOD: `SECRET_KEY` → `secret_key()`; 7 usos `auth.py:212,241,260,420,499,522,594`) | service | request-response | `backend/app/cripto.py` (acessor lazy sobre função pura) | role-match |
| `backend/app/cripto.py` (MOD: `_MASTER_KEY` → `chave_mestra()` lazy) | utility | transform | o próprio `cripto.py:20-33` | exact |
| `backend/app/routers/push.py` (MOD: `VAPID_PRIVATE` → função; usos `push.py:68,85`) | router/service | request-response | `push.py:23-25` + `habilitado()` `push.py:67-68` | exact |
| `backend/app/db.py` (MOD mínimo: nada de segredo; `DATA_DIR/DB_PATH` **ficam** no import, A1) | config | file-I/O | `db.py:8-11` | exact (sem mudança de forma) |
| `backend/app/desktop.py` (MOD: `main()` chama `inicializar()` entre backup e `remover_segredos_do_ambiente()`) | entrypoint | request-response (sidecar) | `desktop.py:160-200` | exact |
| `backend/app/android.py` (MOD: `iniciar()` chama `inicializar()` dentro do `try`, antes do `finally` que limpa) | entrypoint | event-driven | `android.py:106-163` | exact |
| `backend/app/util.py` (MOD: `ColunaNaoPermitida` + `montar_set`) | utility | transform | `util.py:140-190` (`TABELAS_VERSIONADAS`, `ConflitoDeVersao`, `conferir_versao`) | exact |
| `routers/categorias.py:62-71` (UPDATE site 1) | router | CRUD | `compromissos.py:168-195` | exact |
| `routers/compromissos.py:168-195` (site 2, já filtra por `COLUNAS_EDITAVEIS`) | router | CRUD | `metas.py:144-171` | exact |
| `routers/contas_bancarias.py:476-480` (site 3) | router | CRUD | `compromissos.py:168-195` | exact |
| `routers/contas_fixas.py:70-78` (site 4) | router | CRUD | `compromissos.py:168-195` | exact |
| `routers/lote.py:168-184` (site 5, por tabela) | router | batch (tudo-ou-nada) | `lote.py:25-28` (`TABELAS` fechado) | exact |
| `routers/metas.py:100-111` (site 6) e `metas.py:155-168` (site 7, já filtra) | router | CRUD | `compromissos.py:168-195` | exact |
| `routers/regras.py:113-115` (site 8, **sem** If-Match, tabela fora de `TABELAS_VERSIONADAS`) | router | CRUD | `compromissos.py:168-195` | role-match |
| `routers/transferencias.py:168-175` (site 9) | router | CRUD | `compromissos.py:168-195` | exact |
| `routers/variaveis.py:274-280` (site 10) | router | CRUD | `compromissos.py:168-195` | exact |
| `backend/tests/conftest.py` (MOD: `inicializar()` após `from app.main import app`) | test infra | event-driven | `conftest.py:9-21` | exact |
| `backend/tests/test_desktop_modo.py` (MOD: sem `inspect`, fixture isolada, `/abrir` com rotas achatadas, cripto via acessor) | test | subprocess/request-response | `test_android_boot.py:45-64,121-154` (filho + recorder) | role-match |
| `backend/tests/test_desktop_boot.py` (MOD: `no_ar` por função; testes que fecham stdin ganham sidecar próprio) | test | subprocess | `test_desktop_boot.py:255-293` (teste com `Sidecar` próprio) | exact |
| `backend/tests/test_boot_sem_efeitos.py` (NOVO: pureza de import, `inicializar()`, `uvicorn app.main:app`) | test | subprocess | `test_desktop_modo.py:156-173` + `test_android_boot.py:121-154` | role-match |
| `backend/tests/test_patch_colunas.py` (NOVO: helper, injeção por sítio, schema, deriva por AST) | test | CRUD/unit | `test_concorrencia.py:8-46` (fixture `db`/`autenticado`) + `test_cripto.py` (unit puro) | role-match |
| `backend/tests/test_if_match_rotas.py` (NOVO: registro closed-world + varredura + espião) | test | request-response | **sem analog** (o mais próximo: `test_concorrencia.py` e `test_ia_versao.py`) | no-analog |
| `backend/tests/test_cripto.py`, `test_access_revogavel.py:87,193,274`, `test_auth_sessoes.py:37,39,94`, `test_push_allowlist.py:17-18` (MOD: acessores novos) | test | unit | os mesmos arquivos | exact |
| `backend/requirements-dev.txt` + `requirements-dev.lock` (MOD: `pytest-randomly`) | config | — | `requirements-dev.txt` (linhas `pytest>=8.0`, `ruff==0.17.7`) | exact |
| `.github/workflows/testes.yml` (MOD: pytest sem `-q`, passos `-p no:randomly` e `-k desktop`) | config (CI) | batch | `testes.yml` passo `pytest` | exact |
| `TAREFAS_PENDENTES.md` (MOD: entrada de backlog IA/lote/428) | docs | — | lista `- [ ] **N — título**` do próprio arquivo | exact |

## Pattern Assignments

### `backend/app/inicializacao.py` (boot seam, idempotente)

**Analog:** o código a mover em `backend/app/main.py:26-98` + a trava de processo único em `backend/app/android.py:106-113`.

**Código a MOVER (não reescrever)** — `main.py:30-43` (`_validar_desktop`), `main.py:46-72` (`_validar_ambiente`), `main.py:79-95` (`_avisar_se_sem_conta`), com `_log = logging.getLogger("uvicorn.error")` e `_HEX64` (`main.py:26-27`). As mensagens ficam **idênticas** (`test_modo_desktop_sem_segredos_nao_sobe` casa `b"modo desktop"` e o nome da variável em `stderr`; `"Configuração de produção inválida — corrija o backend/.env: "`):
```python
# main.py:30-43 (copiar tal e qual; trocar `SECRET_KEY` global pelo acessor lazy)
def _validar_desktop() -> None:
    """Modo desktop: sem segredos próprios e token de sessão, não sobe (fail closed)."""
    problemas = []
    if SECRET_KEY == SECRET_KEY_DEFAULT or len(SECRET_KEY) < 32:
        problemas.append("FINCONTROL_SECRET_KEY ausente, curta (<32) ou igual ao default")
    if not os.environ.get("FINCONTROL_FERNET_KEY"):
        problemas.append("FINCONTROL_FERNET_KEY ausente")
    if not _HEX64.fullmatch(os.environ.get("FINCONTROL_DESKTOP_TOKEN", "")):
        problemas.append("FINCONTROL_DESKTOP_TOKEN ausente ou fora de 64 hex")
    porta = os.environ.get("FINCONTROL_PORTA", "")
    if not porta.isdigit() or not 1 <= int(porta) <= 65535:
        problemas.append("FINCONTROL_PORTA ausente ou fora de 1–65535")
    if problemas:
        raise RuntimeError("Configuração do modo desktop inválida: " + "; ".join(problemas))
```
**Idempotência + trava** (copiar a forma de `android.py:108-113`, mas setar a flag **só após sucesso** para permitir nova tentativa):
```python
# android.py:108-113 (forma)
global _iniciado
...
with _trava:
    if _iniciado:
        raise RuntimeError("backend já iniciado neste processo: ...")
    _iniciado = True
```
Aqui, em vez de `raise`, `return` cedo (o `lifespan` roda a cada `with TestClient(app)` e, no desktop/Android, depois da limpeza do ambiente). Sequência obrigatória (RESEARCH Pattern 1): validar ambiente → carregar+cachear segredos → `migrate()` → `_avisar_se_sem_conta()` → `_feito = True`. **A validação precede `migrate()`** (hoje `main.py:75-76`): `test_modo_desktop_sem_segredos_nao_sobe` exige `not (tmp_path/"app-data"/"fincontrol.db").exists()`.

**Fail-closed do carregador de segredos** (armadilha 3 da RESEARCH): se `IS_PROD or MODO_DESKTOP` e o cache ainda não foi preenchido, o acessor aplica a mesma regra de `_validar_*` (segredo default/curto = `RuntimeError`), nunca recai no default público.

**Teste de ponta:** `inicializar()` precisa ser importável por `desktop.py`/`android.py` sem puxar `app.main` (a ordem do desktop é backup → import → init → limpar). Decida entre "função em `app/main.py`" (então `desktop.py:194` vira `from app.main import app, inicializar`) e módulo próprio; como `ruff` proíbe imports tardios em `main.py` só *dentro de funções de `main.py`*, o módulo próprio evita ciclos (`inicializacao` importa `.auth`, `.db`; `main` importa `inicializacao`).

---

### `backend/app/main.py` (lifespan + DesktopGuard lazy)

**Analog:** `main.py:101-112` (lifespan) e `main.py:159-199` (`LimiteCorpo`: middleware ASGI puro com `__init__(app, …)` / `__call__`).

**Lifespan atual** (alvo da mudança — acrescentar `inicializar()` como 1ª linha, o resto igual):
```python
# main.py:101-112
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Sobe o agendador de lembretes junto com o app (e o encerra junto)."""
    tarefa = asyncio.create_task(lembretes.agendador()) if lembretes.agendador_habilitado() else None
    try:
        yield
    finally:
        if tarefa:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa
```
Remover as linhas `main.py:75-76` (`_validar_ambiente()` / `migrate()`) e `main.py:98` (`_avisar_se_sem_conta()`) do escopo de módulo; remover `migrate`, `SECRET_KEY`, `SECRET_KEY_DEFAULT`, `connect` dos imports de `main.py:18,20` se ficarem sem uso (F401 quebra o gate do ruff).

**DesktopGuard lazy** — hoje lê o ambiente no import (`main.py:296-306`):
```python
if MODO_DESKTOP:
    _desktop_dev = os.environ.get("FINCONTROL_DESKTOP_DEV") == "1"
    app.add_middleware(
        DesktopGuard,
        token=os.environ["FINCONTROL_DESKTOP_TOKEN"],
        porta=int(os.environ["FINCONTROL_PORTA"]),
        dev=_desktop_dev,
    )
```
Substituir por um wrapper com a **mesma forma de `LimiteCorpo`** (classe ASGI, `__init__(self, app, …)`, `__call__(scope, receive, send)`), que repassa `scope["type"] == "lifespan"` direto e constrói `DesktopGuard(app, token=cfg.token, porta=cfg.porta, dev=cfg.dev)` no 1º escopo `http`/`websocket` a partir da config cacheada por `inicializar()`. O Starlette constrói a pilha no 1º escopo, que é o de `lifespan`, **antes** do startup (por isso não dá para construir "dentro do lifespan"). `DesktopGuard` e `tests/test_desktop_guard.py` ficam intactos.

`CorsPorOrigem`, `ORIGENS_NATIVAS`, `origens_cors(os.environ.get("FINCONTROL_CORS_ORIGINS", ""), IS_PROD)` (`main.py:314-320`), `MODO_DESKTOP`, `IS_PROD` e `COOKIE_SECURE` continuam no import (não são segredos; decidem rotas/middleware — A1).

---

### `backend/app/cripto.py`, `backend/app/auth.py`, `backend/app/routers/push.py` (segredos lazy)

**Analog:** `cripto.py:20-33`. A função pura `_master_key()` **fica** (usada direto por `test_cripto.py:50,59`); só a constante de módulo vira cache lazy:
```python
# cripto.py:20-33 (hoje)
def _master_key() -> bytes:
    explicita = os.environ.get("FINCONTROL_FERNET_KEY")
    if explicita:
        return explicita.encode()
    secret = os.environ.get("FINCONTROL_SECRET_KEY", "dev-insecure-troque-em-producao")
    return base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())

_MASTER_KEY = _master_key()          # <- sai do import

def _fernet() -> Fernet:
    return Fernet(_MASTER_KEY)       # <- usa o acessor/cache
```
O docstring do módulo (`cripto.py:8-10`, "resolvida uma vez, na importação") e `test_cripto.py:5-7` precisam ser atualizados.

`auth.py:28-29`: manter `SECRET_KEY_DEFAULT`; `SECRET_KEY = os.environ.get(...)` vira `secret_key()` (acessor); 7 usos em `auth.py` (`212,241,260,420,499,522,594`) e 3 testes (`test_access_revogavel.py:87,193,274`, `test_auth_sessoes.py:37,39,94`) passam a chamar o acessor. `ENV/IS_PROD/MODO_DESKTOP/COOKIE_SECURE` (`auth.py:21-36`) ficam no import.

`push.py:23-25`: `VAPID_PUBLIC`/`VAPID_SUBJECT` ficam; `VAPID_PRIVATE` → função; usos `push.py:68` (`habilitado()`) e `push.py:85` (`vapid_private_key=VAPID_PRIVATE`). `test_push_allowlist.py:17-18` faz `monkeypatch.setattr(push, "VAPID_PUBLIC", …)` e `(push, "VAPID_PRIVATE", …)` → o segundo passa a trocar a função/acessor.

---

### `backend/app/desktop.py` e `backend/app/android.py` (boot explícito)

**Analog (desktop):** `desktop.py:180-200`. Ordem final: backup → import → `inicializar()` → limpar segredos → `uvicorn.run`:
```python
# desktop.py:181-200 (hoje) — pontos de edição marcados
from app import db
from app.versao import VERSAO

if db.DB_PATH.is_file():
    try:
        if migracoes_pendentes(db.DB_PATH, db.MIGRATIONS_DIR):
            copiar_antes_de_migrar(db.DB_PATH, db.DATA_DIR / "backups", VERSAO)
    except (OSError, sqlite3.Error) as e:
        _falhar(f"cópia do banco antes da migração falhou: {type(e).__name__}", SAIDA_BACKUP_FALHOU)

import uvicorn

from app.main import app  # roda migrate() na importação e lê os segredos   # <- comentário obsoleto
                                                                              # <- inicializar() AQUI
remover_segredos_do_ambiente()
uvicorn.run(app, host=HOST, port=porta, workers=1, access_log=False, log_level="warning",
            proxy_headers=False)
```
Atualizar também o docstring (`desktop.py:10-13,15`: "`auth.py`, `cripto.py` … leem na importação", "Antes de o `app.main` rodar `migrate()`").

**Analog (android):** `android.py:131-144` — `inicializar()` vai **dentro do `try`**, antes do `finally: desktop.remover_segredos_do_ambiente()`, para que uma falha limpe o ambiente e feche o socket como hoje:
```python
# android.py:131-144
        from . import db
        from .versao import VERSAO
        _preparar_banco(db.DB_PATH, db.MIGRATIONS_DIR, db.DATA_DIR / "backups", VERSAO)
        import uvicorn
        from .main import app  # roda migrate() na importação e lê os segredos   # <- atualizar
        # <- inicializar() AQUI
    except BaseException:
        sock.close()
        raise
    finally:
        desktop.remover_segredos_do_ambiente()
```
`test_android_boot.py` (`FILHO_FALHA` injeta `sys.modules["app.main"] = falso` com só `.app = None`, linhas 86-88): se `inicializar` morar em `app.main`, o falso precisa ganhar `falso.inicializar = lambda: None`; em módulo próprio (`app.inicializacao`) o stub não é necessário, mas o filho vai executar a `inicializar()` real (migra no `FINCONTROL_DATA` temporário) — conferir que isso não quebra `test_falha_antes_do_pronto_solta_a_porta`.

---

### `backend/app/util.py` — `ColunaNaoPermitida` + `montar_set`

**Analog:** `util.py:140-190` (`TABELAS_VERSIONADAS` → `ConflitoDeVersao` → `conferir_versao`): lista fechada + exceção própria + função, nessa ordem, com docstring explicando o "porquê". Colocar logo abaixo de `conferir_versao`:
```python
# util.py:140-147 (modelo de "lista fechada porque o nome entra no SQL por interpolação")
TABELAS_VERSIONADAS = frozenset({ ... })

class ConflitoDeVersao(Exception):
    """A linha mudou entre a leitura do cliente e este PATCH."""
    def __init__(self, atual: int | None): ...
```
Forma (RESEARCH Pattern 4): `montar_set(campos: dict, permitidas: frozenset[str]) -> tuple[str, tuple]`, levanta `ColunaNaoPermitida(ValueError)` para qualquer chave fora da lista (ordenando as extras na mensagem), devolve `", ".join(f"{c} = ?" ...)` e `tuple(campos.values())`. O "Nada para atualizar" (400) **continua nos chamadores e roda antes** do helper (dict vazio geraria `SET , versao…`).

---

### Os 10 sítios de UPDATE (padrão único)

**Analog canônico:** `compromissos.py:168-195` (PATCH completo com `If-Match` + filtro por lista) e as listas `compromissos.py:66-72` / `metas.py:144-148`.

Padrão de chamada final (substitui a linha `sets = ", ".join(...)` + o `*campos.values()`):
```python
# antes — compromissos.py:184-190
sets = ", ".join(f"{c} = ?" for c in campos)
try:
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas filtradas por COLUNAS_EDITAVEIS; valores via "?"
    cur = db.execute(
        f"UPDATE compromissos SET {sets}, versao = versao + 1, atualizado_em = CURRENT_TIMESTAMP WHERE id = ?",
        (*campos.values(), compromisso_id),
    )
# depois
sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
# … f"UPDATE compromissos SET {sets}, versao = versao + 1, … WHERE id = ?", (*valores, compromisso_id)
```
**Mantenha** cada comentário `# nosemgrep: …sqlalchemy-execute-raw-query` (o `security.yml` roda semgrep `p/owasp-top-ten`) e **atualize o texto** para "colunas via `montar_set` + lista `COLUNAS_EDITAVEIS`" (hoje alguns dizem "o Pydantic descarta extras"). `metas.py:163-168` (site 7) hoje **não tem** nosemgrep; copie o comentário de `compromissos.py:186`.

Listas permitidas (verificadas = campos do `*Patch` = colunas reais via `PRAGMA table_info`; criar `COLUNAS_EDITAVEIS` ao lado de cada `*Patch`, como já existe em `compromissos.py:69` e `metas.py:148`):

| Site | Arquivo:linhas do SET | Lista |
|---|---|---|
| 1 | `categorias.py:67-70` | `nome, cor, ativa` |
| 2 | `compromissos.py:184-188` (já filtra em `:172`) | `nome, credor, categoria_id, valor_total_cents, data_limite, forma_pagamento, orientacao_texto, lembrete_dias_antes, ativo` |
| 3 | `contas_bancarias.py:476-480` | `banco, nome, ativa, tipo, fechamento_dia, vencimento_dia` |
| 4 | `contas_fixas.py:73-76` | `nome, categoria_id, dia_vencimento, valor_estimado_cents, lembrete_dias_antes, ativa` |
| 5 | `lote.py:168,181` | por tabela: `lancamentos_variaveis` → `categoria_id, data, forma_pagamento`; `entradas` → `categoria_id, data` (indexar por `TABELAS[tabela]`; `forma_pagamento` em `entradas` **não é coluna**) |
| 6 | `metas.py:106-109` | `nome, valor_total_cents, prazo, estrategia_texto, ativa` |
| 7 | `metas.py:163-165` (já filtra em `:155`) | `nome, valor_cents, descricao` |
| 8 | `regras.py:113-115` | `nome, ativa, ordem, quando, acoes` (sem `If-Match`; sem `versao` no SET) |
| 9 | `transferencias.py:168-172` | `data, valor_cents, conta_origem_id, conta_destino_id, descricao` |
| 10 | `variaveis.py:274-277` | `anexo_id, categoria_id, descricao, valor_cents, data, forma_pagamento, conta_id` |

**Especificidades que o executor precisa respeitar:**
- `lote.py:168` calcula `sets` **uma vez fora do laço** e reutiliza para as duas tabelas; com lista por tabela, o `montar_set` passa para **dentro** do `for tabela in TABELAS` (`lote.py:170`). A recusa `422` de `forma_pagamento` em entradas (`lote.py:108-112`) continua antes, e o helper vira só a rede de segurança.
- Sites 2 e 7 já fazem `{c: v for c, v in … if c in COLUNAS_EDITAVEIS}` (`compromissos.py:172`, `metas.py:155`). Com `montar_set` levantando, esse filtro silencioso deixa de ter função (a lista é igual ao modelo): trocar por `campos = body.model_dump(exclude_unset=True)` + `montar_set`, para a injeção ser **recusada**, não ignorada (CONTEXT: "rejeita/ignora" — a RESEARCH decidiu *rejeitar*, A5). Se mantiver o filtro, o teste de injeção desses dois sítios nunca falha.
- `metas.py:151-171` (`editar_item`) tem `WHERE id = ? AND meta_id = ?` — manter os dois parâmetros depois de `*valores`.

---

### `backend/tests/conftest.py` (inicializar no import dos testes)

**Analog:** `conftest.py:9-21`. A migração hoje acontece **como efeito colateral** de `from app.main import app` (linha 21); como o import ficará sem efeitos, chamar `inicializar()` logo depois, ainda no escopo de módulo (não numa fixture: `banco_limpo` autouse e helpers de coleta usam `connect()` antes de qualquer `with TestClient`):
```python
# conftest.py:9-21 (hoje)
# O ambiente precisa estar pronto ANTES de importar app.main: ele valida os
# segredos e roda as migrations no import.        # <- comentário a atualizar
os.environ["FINCONTROL_DATA"] = tempfile.mkdtemp(prefix="fincontrol-testes-")
os.environ["FINCONTROL_SECRET_KEY"] = "chave-de-teste-" + "0" * 40
os.environ.pop("FINCONTROL_ENV", None)
os.environ.pop("FINCONTROL_MODO", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app import auth  # noqa: E402
from app.db import connect  # noqa: E402
from app.main import app  # noqa: E402
# <- from app.<modulo> import inicializar  # noqa: E402  e  inicializar()
```
A fixture `cliente` (`conftest.py:94-97`, `with TestClient(app) as c`) dispara o `lifespan` a cada teste → `inicializar()` tem de ser no-op nas chamadas seguintes (flag).

---

### `backend/tests/test_desktop_boot.py` e `backend/tests/test_desktop_modo.py` (TEST-05/DEBT-02)

**Analog para isolar:** `test_desktop_boot.py:255-293` — testes que criam o **próprio** `Sidecar` (`s = Sidecar(data, _linha(_segredos())); try: s.esperar_pronto() … finally: s.encerrar()`), sem fixture compartilhada. O sidecar sobe em ~0,5 s (RESEARCH), então `scope="function"` custa pouco.

Causa-raiz #1 (`test_desktop_boot.py:133-144`): `@pytest.fixture(scope="module") def no_ar` é encerrada por `test_eof_no_stdin_encerra_em_ate_3s` (`:181-184`) e `test_segredos_fora_da_saida_e_do_app_data` (`:187-189`) via `no_ar.fechar_stdin()`. Correção: `no_ar` passa a `scope="function"` (basta tirar `scope="module"`; o corpo já faz `try/yield/finally encerrar`). O `tmp_path_factory.mktemp("desktop-boot")` continua servindo (cria pasta única por chamada).

Causa-raiz #2 (`test_desktop_modo.py:30-41,130-139,142-153`): `desktop_no_ar` e `jwt_desktop` são de módulo; `jwt_desktop` cria a conta se não existir, então `test_cadastro_so_com_banco_vazio_e_sem_cookie` (espera 201 e depois 409) falha em ordem aleatória. Correção: mantenha `desktop_no_ar`/`jwt_desktop` de módulo para os testes somente-leitura, e faça o teste de cadastro subir **seu próprio sidecar** (mesma forma do `desktop_no_ar`: `Sidecar(data, _linha(segredos))` + `esperar_pronto()` + `fechar_stdin()/encerrar()` no `finally`). `jwt_desktop` já é auto-suficiente (`:144-153`).

**Substituição de `inspect.getsource`** (`test_desktop_modo.py:228-233`, import `inspect` na linha 9 sai) — analog: o padrão "filho Python com recorder" de `test_android_boot.py:45-64` (script em string, `subprocess` com `env` limpo de `FINCONTROL_*`, JSON numa linha) e o `env` de `test_desktop_modo.py:162-170`. Script (RESEARCH Pattern 6): substitui `uvicorn.run` por um gravador, chama `desktop.main()` com a linha de segredos no stdin e imprime uma linha JSON; asserções: `kw["proxy_headers"] is False`, `host == "127.0.0.1"`, `segredos_no_env == []` (nenhuma de `desktop.SEGREDOS_ENV` em `os.environ`), `inicializado` verdadeiro (a flag/spy de `inicializar` já rodou antes do `uvicorn.run`) e `fincontrol.db` existe. Manter o stdin aberto até o filho ler (`_vigiar_stdin`, `desktop.py:134-141`, faz `os._exit(0)` no EOF).

**`test_abrir_nao_existe_fora_do_desktop`** (`test_desktop_modo.py:319-320`) é vacuamente verdadeiro (`app.routes` só tem 6 objetos com `.path`; 22 são `_IncludedRouter`). Corrigir com `iter_route_contexts` (ver Shared Patterns) e acrescentar a asserção de sanidade "a varredura enxerga rotas `/api/...`".

**`test_cripto_segue_funcionando_sem_as_variaveis`** (`:236-241`) lê `cripto._MASTER_KEY`; reescrever contra o acessor/cache novo mantendo a invariante "desktop apaga o env e a cifra continua funcionando". `test_remover_segredos_*` (`:214-225`) ficam como estão.

**`test_modo_desktop_sem_segredos_nao_sobe`** (`:156-173`): o filho roda `python -c "import app.main"` — com o import sem efeitos, esse comando **não falha mais**. Trocar o comando do filho para chamar `inicializar()` (`-c "from app.main import app, inicializar; inicializar()"` ou o módulo escolhido), mantendo a tabela de parâmetros, `b"modo desktop" in r.stderr and chave.encode() in r.stderr` e `not (…/fincontrol.db).exists()`.

---

### `backend/tests/test_boot_sem_efeitos.py` (NOVO)

**Analog:** `test_desktop_modo.py:160-173` (subprocesso com `env` limpo + `cwd=BACKEND` + `capture_output=True, timeout=60`) e `test_desktop_boot.py:43-52` (`pedir`) / `test_android_boot.py:121-154` (`_filho`). Reaproveite `from tests.test_desktop_boot import BACKEND, _porta_livre, _segredos` (importação cruzada já é convenção: `test_desktop_modo.py:24`, `test_android_boot.py:39-41`).

Esqueleto (RESEARCH "Import-purity test", spiked):
```python
SCRIPT = """
import os, json, pathlib
lidas = []
cls = type(os.environ); orig = cls.__getitem__
def gi(self, k):
    if isinstance(k, str) and k.startswith("FINCONTROL_"):
        lidas.append(k)
    return orig(self, k)
cls.__getitem__ = gi
import app.main
cls.__getitem__ = orig
data = pathlib.Path(os.environ["FINCONTROL_DATA"])
print(json.dumps({"lidas": sorted(set(lidas)), "dir": data.exists(), "db": (data / "fincontrol.db").exists()}))
"""
# env limpo: {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")} + FINCONTROL_DATA=<tmp>/d
# asserções: lidas ∩ {SECRET_KEY, FERNET_KEY, DESKTOP_TOKEN, VAPID_PRIVATE} == ∅; dir == db == False
# variantes: dev; ENV=production com segredos válidos; MODO=desktop com segredos/token/porta válidos
```
Casos adicionais: `inicializar()` migra até `len(MIGRATIONS)` (`from tests.test_desktop_boot import MIGRATIONS`) e é idempotente (spy em `migrate` contado uma vez ao chamar 2× + um lifespan); boot real `python -m uvicorn app.main:app --host 127.0.0.1 --port <livre>` até `/api/health == {"ok": True}` e `schema_migrations == len(MIGRATIONS)` (modelo do `Popen` + polling: `Sidecar.esperar_pronto`, `test_desktop_boot.py:79-91`); falha: `FINCONTROL_ENV=production` sem segredos ⇒ `returncode == 3`, `b"Application startup failed"` na saída, banco ausente.

---

### `backend/tests/test_patch_colunas.py` (NOVO)

**Analog:** `test_cripto.py` (unit puro, sem fixtures) para `montar_set`; `test_concorrencia.py:8-46` (fixture `db` com `limpar_movimento` + `autenticado`) para os testes por sítio.

Unit:
```python
@pytest.mark.parametrize("chave", ["versao", "id", "atualizado_em", "nome = 'x', versao", "1=1; --"])
def test_montar_set_recusa_coluna_injetada(chave):
    with pytest.raises(ColunaNaoPermitida):
        montar_set({"nome": "ok", chave: 1}, frozenset({"nome"}))
```
Por sítio (10): `monkeypatch.setattr(PatchModel, "model_dump", lambda self, **kw: {**orig(self, **kw), "versao": 999})` — `versao` é coluna real, então um guard ausente **teria sucesso silencioso** (sinal mais forte). Enviar um PATCH válido via `autenticado`, esperar `ColunaNaoPermitida` (`TestClient` padrão propaga exceção do servidor) e conferir a linha inalterada. Para `lote`, os dois tipos de tabela. Criar as linhas pelas rotas POST como em `test_lote.py` (fixture `ids`, `:12-40`, limpa categorias `lote-%` antes e depois).

Esquema: `permitidas ⊆ {r["name"] for r in connect().execute(f"PRAGMA table_info({tabela})")}` (tabela vem de lista fixa do teste) e `permitidas ⊇ campos do Patch model` (`Modelo.model_fields`).

Deriva por AST: `ast.parse` de cada `app/routers/*.py`; achar `JoinedStr` com `"SET "` + expressão interpolada e exigir que a função envolvente chame `montar_set`. (Nenhum teste existente usa `ast`: `grep` só achou `inspect` em `test_desktop_modo.py`.)

---

### `backend/tests/test_if_match_rotas.py` (NOVO) — sem analog direto

**Mais próximos:** `test_concorrencia.py:29-47` (contrato "If-Match velho → 409, ausente passa", com `autenticado`/`db`) e `test_ia_versao.py`. Nenhum teste existente varre `app.routes`.

**Achatar rotas (obrigatório — armadilha 1):** FastAPI 0.165 não achata `app.routes`; usar
```python
from fastapi.routing import APIRoute, iter_route_contexts
contextos = [c for c in iter_route_contexts(app.routes) if isinstance(c.original_route, APIRoute)]
# sanidade anti-vacuidade: len(contextos) > 60 e ("PATCH", "/api/compromissos/{compromisso_id}") presente
```
Três camadas (RESEARCH Pattern 5): (1) sanidade; (2) classificação *closed-world*: mutável = método ∈ {PATCH, PUT, DELETE} **ou** POST com ≥ 1 parâmetro de path; toda `(método, path)` mutável precisa estar em `REGISTRO` (→ tabela, dict explícito, não inferido do texto do path) ou em `EXCECOES` (→ `(categoria, motivo)`); chave desconhecida falha ("classifique esta rota"), chave obsoleta também; categorias: `tabela_nao_versionada` (a tabela **não** pode estar em `TABELAS_VERSIONADAS`), `filho_criado`, `ia_adiado` (`ia.py:275-297,307-333,553-569`), `lote_versao_no_corpo`; `metas_aportes` em `SEM_ROTA_MUTAVEL`; toda tabela de `TABELAS_VERSIONADAS` coberta; (3) por rota registrada: `"If-Match" in [p.alias for p in c.original_route.dependant.header_params]`, tabela ∈ `TABELAS_VERSIONADAS`, e **espião**: `monkeypatch` de `conferir_versao` no módulo do router que a importa (`from ..util import conferir_versao` — patchar o nome no módulo do router, não em `util`) registrando `(tabela, id, if_match)` e levantando `ConflitoDeVersao(7)`; mandar `If-Match: 9999` + corpo `{}` e exigir `chamadas == [(tabela, 1, "9999")]` e 409. Quatro rotas precisam de corpo próprio para passar a validação (422 antes do handler): `PATCH /api/variaveis/parcelado/{id}` (`{"categoria_id": null}`), `POST /api/variaveis/{id}/desdobrar` (≥ 2 `ParcelaIn` com `valor_cents` ≥ 0), `PATCH /api/entradas/{id}` (`conta_id` obrigatório, pode ser null), `PUT /api/orcamentos/{categoria_id}` (`limite_cents` > 0). `orcamentos` chama `conferir_versao(..., coluna_id="categoria_id")`.

Uma única linha por rota: o registro é contrato mantido (CONTEXT, reversibilidade "moderate"); as 26 entradas estão verbatim em `04-RESEARCH.md` §"Mutable-route inventory". Exemplo de forma já usada nos handlers:
```python
# compromissos.py:168-171 — o padrão que a varredura procura (If-Match declarado + conferir_versao)
@router.patch("/{compromisso_id}")
def editar(compromisso_id: int, body: CompromissoPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "compromissos", compromisso_id, if_match)
```

---

### `backend/requirements-dev.txt` + `requirements-dev.lock`

**Analog:** `requirements-dev.txt` (cada dependência com comentário curto de política; `pytest>=8.0` é faixa, `ruff==0.17.7` é pin exato). Acrescentar `pytest-randomly>=5.0` (faixa, convenção do projeto; A6) com comentário em português dizendo por que (ordem aleatória, TEST-05). **Antes de instalar**, `checkpoint:human-verify` (a seam de legitimidade marcou `[SUS]` por dado ausente; evidências em RESEARCH §Package Legitimacy Audit).

Regenerar o lock (do cabeçalho do próprio arquivo, a partir de `backend/`):
```bash
uv pip compile --universal --python-version 3.12 --generate-hashes requirements-dev.txt -o requirements-dev.lock
```
Depois **restaurar o cabeçalho de 7 linhas de comentário** (`# Lock com hashes de requirements-dev.txt …` até `# Não vale para requirements-android.txt …`); o gate de CI ignora linhas `#` (`grep -v '^#'`), então o cabeçalho restaurado nunca reprova. O diff esperado é só a entrada `pytest-randomly==5.1.0` com os dois hashes (`cdf8af20…ad58`, `fb9004e6…64d8`) e `# via -r requirements-dev.txt`. Não instalar o plugin em `/tmp/fcvenv12` (randomizaria toda execução futura); usar o venv `/tmp/fcvenv12r`.

---

### `.github/workflows/testes.yml`

**Analog:** o passo atual (`testes.yml`, job `backend`):
```yaml
      - name: pytest
        run: python -m pytest tests -q
```
`-q` **esconde** o `Using --randomly-seed=N` (verificado). Trocar por `python -m pytest tests` (sem `-q`) e acrescentar passos no mesmo formato `- name: …` / `run: …`: `python -m pytest tests -p no:randomly` (~45 s) e `python -m pytest tests -k desktop` (~7 s). Manter o `working-directory: backend` herdado de `defaults.run` e os SHAs fixos das actions (não tocar).

---

### `TAREFAS_PENDENTES.md`

**Analog:** itens `- [x] **N — título** (…)` / `- [ ] **N — título**` do próprio arquivo (cabeçalho: backlog por etapas, ordem de execução). Acrescentar uma entrada de backlog (não-marcada) com: endurecer `ia.categorizar-lote`, `ia.estrategia-meta`, `ia.orientacao-compromisso` e `POST /api/lote` com checagem de versão; header `If-Match` obrigatório (428); achados da fase 2 (analisar sem `MAX_LINHAS`, DTSTAMP, OFX) seguem no backlog. Seguir o estilo de redação do arquivo (português, negrito no título, parênteses com detalhe).

## Shared Patterns

### Achatar `app.routes` (varredura de rotas)
**Source:** FastAPI 0.165 `fastapi.routing.iter_route_contexts` (verificado na RESEARCH; `app.routes` tem 28 objetos, 22 deles `_IncludedRouter` sem `.path`)
**Apply to:** `test_if_match_rotas.py`, `test_desktop_modo.py::test_abrir_nao_existe_fora_do_desktop`
```python
from fastapi.routing import APIRoute, iter_route_contexts
contextos = [c for c in iter_route_contexts(app.routes) if isinstance(c.original_route, APIRoute)]
```
Sempre com asserção de sanidade (`> 60` rotas e uma rota conhecida presente). Fallback documentado: `app.openapi()["paths"]`.

### Subprocesso com ambiente limpo (testes de boot)
**Source:** `test_desktop_boot.py:63-77` (`Sidecar`) e `test_android_boot.py:121-154` (`_filho`)
**Apply to:** `test_boot_sem_efeitos.py`, o novo teste comportamental de `desktop.main()`
```python
env = {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")}
env.update(FINCONTROL_DATA=str(data), FINCONTROL_PORTA=str(self.porta), FINCONTROL_AGENDADOR="0", FINCONTROL_MODO="desktop")
subprocess.Popen([sys.executable, "-m", "app.desktop"], cwd=BACKEND, env=env,
                 stdin=subprocess.PIPE, stdout=self._arquivo_saida, stderr=subprocess.STDOUT)
```
Filhos não carregam o plugin do pytest; são independentes de ordem por construção.

### Lista fechada + exceção própria para identificadores que entram no SQL
**Source:** `util.py:140-190` (`TABELAS_VERSIONADAS`/`conferir_versao` com `# nosemgrep` explicando a allowlist)
**Apply to:** `montar_set` e todas as `COLUNAS_EDITAVEIS`; manter a linha `# nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — <motivo>` imediatamente acima de cada `db.execute(f"UPDATE …")`.

### Mensagens de erro de configuração sem valores
**Source:** `main.py:30-72` e `desktop.py:48-49` ("A mensagem nunca carrega os valores recebidos")
**Apply to:** `inicializacao.py`, o carregador de segredos, `ColunaNaoPermitida` (nomeia colunas, nunca valores). Nenhum segredo em log/exceção; testes desktop/Android afirmam segredo ausente de `stdout/stderr/app-data`.

### Ordem de boot embutido (invariante)
**Source:** `desktop.py:180-200`, `android.py:131-144`
**Apply to:** `desktop.py`, `android.py`, testes de boot. Backup/`quick_check` → `import app.main` (sem efeito) → `inicializar()` (valida, cacheia segredos, migra) → `remover_segredos_do_ambiente()` → serve. `test_copia_o_banco_antes_de_migracao_pendente_e_guarda_5` (`test_desktop_boot.py:255-293`) e os testes de ciclo de vida do Android (`test_android_boot.py:297-400`) pinam o backup-antes-de-migrar e devem ficar verdes sem alteração.

### Estilo de teste do projeto
**Source:** `test_concorrencia.py:1-26`, `test_cripto.py:1-16`
**Apply to:** os 3 arquivos de teste novos — docstring de módulo com o "porquê", fixtures simples (`@pytest.fixture def db(): conn = connect(); limpar_movimento(conn); yield conn; conn.close()`), `from .conftest import limpar_movimento`, sem classes.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `backend/tests/test_if_match_rotas.py` | test | varredura de rotas + espião | Nenhum teste varre `app.routes` hoje; o único achado (`test_abrir_nao_existe_fora_do_desktop`) é vacuamente verdadeiro. Usar RESEARCH §Pattern 5 e o inventário de 26 rotas |
| wrapper lazy de `DesktopGuard` em `main.py` | middleware | ASGI (lifespan vs http) | `LimiteCorpo` dá a forma da classe ASGI, mas nada no repo difere o `__init__` até o 1º escopo http; ver RESEARCH §Pattern 3 e o spike `/tmp/spike_lazy.py` |

## Metadata

**Analog search scope:** `backend/app/*.py`, `backend/app/routers/*.py`, `backend/tests/*.py`, `backend/requirements-dev.*`, `backend/ruff.toml`, `.github/workflows/testes.yml`, `TAREFAS_PENDENTES.md`
**Files scanned:** ~30 lidos (trechos), 10 sítios de UPDATE conferidos por leitura direta
**Pattern extraction date:** 2026-12-20
