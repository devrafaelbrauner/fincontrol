---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# Testing Patterns

**Analysis Date:** 2026-12-22

Três suítes independentes, todas em CI (`.github/workflows/testes.yml`): pytest no backend (~740 funções de teste em 62 arquivos `backend/tests/test_*.py`, mais as parametrizações), vitest no frontend (338 testes em 28 arquivos, medido em 2026-12-22) e `cargo test --locked` na casca Tauri (15 `#[test]`, em `windows-latest`). Kotlin/Swift não têm teste próprio. Não há E2E e **não há medição de cobertura** (nem `pytest-cov`, nem `@vitest/coverage-*`); a "cobertura" é garantida por guards estáticos e por testes de contrato (ver abaixo).

## Test Framework

**Backend:**
- pytest 9.2.0 (`backend/requirements-dev.txt`, `pytest>=8.0`; hash-travado em `backend/requirements-dev.lock`), Python 3.12.
- **pytest-randomly 5.1.0** (`pytest-randomly>=5.0`, requisito TEST-05): embaralha a ordem dos testes **por padrão** em toda execução. Teste que depende de ordem é bug do teste.
- ruff `==0.17.7` no mesmo arquivo de dev (gate de lint, ver `.planning/codebase/CONVENTIONS.md`).
- `fastapi.testclient.TestClient` (httpx) para HTTP; `subprocess`/`socket`/`urllib.request` para boot de processo real; `pyyaml` para ler workflows.
- Sem `pytest.ini`/`pyproject.toml`: `backend/tests/conftest.py` faz todo o setup; `backend/tests/__init__.py` torna `tests` um pacote (`from .conftest import ...`).
- Sem `pytest-asyncio`: handlers são síncronos, os testes também.

**Frontend:**
- vitest `^4.1.10` (lock 4.1.11) + jsdom `^30` + `@testing-library/react ^16`, `@testing-library/user-event ^14`, `fake-indexeddb ^6`.
- **Sem bloco `test:` em `frontend/vite.config.ts` e sem arquivo `vitest.config.*`**: ambiente padrão é `node`, sem `setupFiles`, sem `globals`. Arquivo que precisa de DOM tem `// @vitest-environment jsdom` na linha 1. Importe `describe/it/expect/vi/...` de `"vitest"` explicitamente.
- O vitest roda também `frontend/scripts/latest-json.test.mjs` (padrão default `*.test.mjs`): testa o gerador do `latest.json` do updater como CLI (`spawnSync`) sobre fixtures em diretório temporário.
- `@testing-library/jest-dom` está instalado, mas **não é importado**: asserte com `expect` puro (`document.activeElement`, `queryByRole(...)` → `toBeNull()`).

**Rust:** `#[test]` dentro de `#[cfg(test)] mod testes` ao fim de `frontend/src-tauri/src/sidecar.rs` (10) e `frontend/src-tauri/src/lib.rs` (5); testes que dependem do Windows (Job Object) ficam sob `#[cfg(windows)]`.

**Run Commands:**
```bash
# Backend (a partir de backend/, venv com requirements-dev instalado)
python -m pytest tests                              # tudo, ordem aleatória (a semente aparece no cabeçalho)
python -m pytest tests -p randomly --randomly-seed=N   # reproduz uma falha de ordem
python -m pytest tests -p no:randomly               # ordem fixa (alfabética/definição)
python -m pytest tests -k desktop                   # só os testes de desktop, isolados
python -m pytest tests/test_patch_colunas.py        # um arquivo
ruff check .                                        # lint (gate de CI)

# Frontend (a partir de frontend/)
npm test                    # vitest run
npx vitest run src/offline  # um diretório/arquivo
npm run lint                # eslint . --max-warnings 0
npx tsc --noEmit            # tipos
npx vite build              # build

# Tauri (a partir de frontend/src-tauri/)
cargo test --locked
```

**CI** (`.github/workflows/testes.yml`; `concurrency` cancela execução antiga no mesmo ref, exceto na `main`):

| Job | Runner | Passos, em ordem |
|-----|--------|------------------|
| `backend` | `ubuntu-latest`, 20 min | checkout → setup-python 3.12 (cache pip) → **locks em dia** (recompila com `uv==0.13.10` e compara com os `.lock`) → `pip install --require-hashes -r requirements-dev.lock` → **`ruff check . --output-format=github`** → `python -m pytest tests` (ordem aleatória, **sem `-q`** para a linha `Using --randomly-seed=N` ir ao log) → `python -m pytest tests -p no:randomly` (ordem fixa) → `python -m pytest tests -k desktop` (desktop isolado) |
| `frontend` | `ubuntu-latest`, 15 min | `npm ci --ignore-scripts` → `npm run lint` → `npx tsc --noEmit` → `npx vitest run` → `npx vite build` |
| `tauri` | `windows-latest`, 30 min | placeholders de `sidecar-dist/` e `../dist` → `cargo test --locked` |

O backend roda a suíte **três vezes** de propósito: aleatória (acha dependência de ordem), fixa (prova que o resultado não depende só da sorte) e `-k desktop` (prova que os testes de desktop não dependem de estado deixado pelos outros). Segurança (`pip-audit`, `semgrep`, `npm audit`, `gitleaks`, `cargo-audit`) fica em `.github/workflows/security.yml`. O smoke do executável congelado (PyInstaller) roda em `.github/workflows/release.yml`, não nos testes.

**Cobertura:** nenhum alvo imposto, nenhum comando configurado. Para medir pontualmente teria de instalar `pytest-cov` / `@vitest/coverage-v8`; não adicione ao CI sem decisão explícita.

## Test File Organization

**Backend:**
- Plano, um arquivo por assunto/risco (não por módulo-fonte): `backend/tests/test_<assunto>.py`. Exemplos: `test_orcamentos.py`, `test_concorrencia.py` (If-Match/409), `test_migracoes.py`, `test_webauthn.py`, `test_totp_cifrado.py`, `test_boot_sem_efeitos.py`, `test_patch_colunas.py`, `test_prova_porta_nonce.py`, `test_cadeia_release.py`.
- Funções `def test_<comportamento_em_portugues>():` com nome longo que enuncia o comportamento: `test_patch_com_versao_velha_e_409`, `test_sexta_tentativa_de_login_no_minuto_e_429`.
- Divisores de seção: `# ---------- o helper ----------`.
- Fixtures de arquivo de dados: `backend/tests/fixtures/` (`extrato_banco_xml.ofx`, `fatura_cartao_bom.csv`, ...), lidas por `Path(__file__).parent / "fixtures"` nos testes do importador.

**Frontend:**
- Ao lado do código: `src/api.ts` ↔ `src/api.test.ts`; `src/offline/travaEntreAbas.ts` ↔ `src/offline/travaEntreAbas.test.ts`; `src/offline/offline.test.ts` cobre `fila.ts`/`cache.ts`/`sincronizador.ts`/`otimista.ts` juntos.
- `.test.ts` para lógica, `.test.tsx` para JSX; `.idb.test.ts` para IndexedDB real.
- Páginas com teste: `pages/Login.test.tsx`, `Dashboard.test.tsx`, `Entradas.test.tsx`, `Variaveis.test.tsx`, `ContasFixas.test.tsx`. As demais páginas e a maioria dos componentes não têm teste.

```
backend/tests/
├── __init__.py
├── conftest.py            # ambiente, inicializar(), banco_limpo (autouse), cliente, autenticado, limiter_ligado, limpar_movimento
├── fixtures/              # arquivos .ofx/.csv do importador
└── test_*.py              # 62 arquivos planos
frontend/src/
├── *.test.ts(x)           # ao lado do módulo
├── components/*.test.ts(x)
├── offline/{offline,banco.idb,travaEntreAbas}.test.ts
├── pages/*.test.tsx
frontend/scripts/latest-json.test.mjs
frontend/src-tauri/src/    # mod testes em sidecar.rs e lib.rs
```

## Test Structure

**Suíte backend** — docstring de módulo primeiro (invariante e *por que* o teste existe), depois fixtures, helpers e funções planas (sem classes):
```python
"""Orçamentos por categoria: CRUD, gasto do mês e os dois níveis de push
(chegando no limite aos 80%, estouro aos 100%)."""

@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()

def test_estouro_gera_push_uma_unica_vez(db, enviados):
    mercado = cat(db, "Mercado push")
    ...
    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1
```
(`backend/tests/test_orcamentos.py`)

**Padrões backend:**
- Setup: fixture `db` por arquivo (`connect()` + `limpar_movimento(conn)`, `yield`, `close()`); testes de API usam `autenticado`.
- Arrange por SQL direto quando o setup não é o assunto (`cat(db, nome)`, `gasto(db, categoria_id, cents)`); pela API quando o endpoint é o assunto.
- Assert: status primeiro, com `.text` para diagnóstico — `assert r.status_code == 200, r.text` — depois o corpo. Dinheiro em centavos com sublinhado (`80_000`).
- "Hoje" fixo: passe `date` à função (`lembretes.enviar_lembretes(db, HOJE)`), não patche relógio.
- Comentários explicam por que o caso existe; teste de regressão cita o bug original na docstring ou no nome.
- `@pytest.mark.parametrize` para matrizes de rota/modo (`test_ia_erros.py`, `test_ia_limite.py`, `test_desktop_modo.py`: `@pytest.mark.parametrize("windows", [True, False])`).
- `skipif` só para dependência real do ambiente: `bash`/`openssl` ausente (`test_deploy_scripts.py`), `sys.platform == "win32"` (`test_desktop_modo.py`).

**Suíte frontend** — `describe` por unidade, `it` em pt-BR descrevendo comportamento, comentário inicial dizendo por que a suíte existe:
```ts
describe("fila: id atômico (BUG-01)", () => {
  it("enfileiras concorrentes nunca devolvem o mesmo id nem perdem escrita", async () => {
    const itens = await Promise.all(paths.map((path) => enfileirar({ method: "PATCH", path })));
    expect(new Set(itens.map((i) => i.id)).size).toBe(10);
  });
});
```
(`frontend/src/offline/offline.test.ts`)

**Padrões frontend:**
- Import explícito de `vitest`; limpeza com `afterEach(cleanup)` (RTL), `vi.unstubAllGlobals()`, `vi.useRealTimers()` e reset dos seams (`_definirBackendParaTeste(null)`).
- Estado novo por teste: `beforeEach(() => _definirArmazemParaTeste(armazemMemoria()))`.
- `userEvent` para interação, `fireEvent` para evento de baixo nível, `waitFor`/`act` para React assíncrono.
- Título cita o ID de rastreio ou a regressão: `"fila: id atômico (BUG-01)"`, `"replay: 429 e Retry-After (BUG-02)"`, `"... (regressão: foco roubado a cada tecla)"`.
- `it.each`/`describe.each` para repetição parametrizada.
- Concorrência sem relógio real: helper que cede a vez — `async function ceder() { for (let i = 0; i < 10; i += 1) await Promise.resolve(); }` (`offline/travaEntreAbas.test.ts`, `assentar()` em `Login.test.tsx`).

## Isolamento e ordem aleatória (pytest-randomly)

Toda a suíte backend precisa passar em **qualquer ordem**. As regras que sustentam isso:

- **Um banco SQLite por sessão**, num diretório temporário criado em `conftest.py`; não há banco por teste. Isole limpando, não confiando em ordem: `limpar_movimento(conn)` zera `TABELAS_MOVIMENTO` (filhas antes das mães; FKs ligadas) no setup do arquivo e, quando o arquivo deixa lixo que outro enxergaria, também no teardown (`test_patch_colunas.py` também apaga `categorias` com `nome LIKE 'patch-colunas-%'`).
- **Nunca** assuma tabela vazia que você não limpou; **nunca** dependa de dado criado por outro teste. Use nomes únicos por arquivo (`"Mercado orc"`, `"Mercado push"`, `"patch-colunas-..."`) porque `categorias` (semeada pela migration 004) não é zerada.
- Tabela nova de movimento → adicione a `TABELAS_MOVIMENTO` em `backend/tests/conftest.py` em ordem segura para FK; senão asserções globais ("nenhum push enviado") quebram só em certas ordens. Tabelas fora da lista (`webauthn_*`, `regras` em engine) têm fixture própria (`webauthn_limpo` em `test_webauthn.py`, `_motor_zerado` em `test_regras_engine.py`).
- **Singletons globais restaurados no teardown:** `auth.limiter` (ligado/desligado/zerado) e módulos monkeypatchados. Quem liga o limiter usa a fixture `limiter_ligado` (zera contadores na entrada e na saída, deixa desligado; `banco_limpo` religa para a produção). A tabela de "quem liga e desliga o limiter" está na docstring de `banco_limpo` em `backend/tests/conftest.py`: atualize-a ao criar teste de 429.
- Estado de import (`FINCONTROL_MODO`, `FINCONTROL_ENV`, `FINCONTROL_DATA`) **nunca** se testa com `importlib.reload`: use subprocesso (ver Mocking).
- Reproduzir falha de ordem: copie a semente da linha `Using --randomly-seed=N` do log da CI e rode `python -m pytest tests -p randomly --randomly-seed=N`. Se só `-p no:randomly` falha, o teste depende de efeito de outro; se só a ordem aleatória falha, falta limpeza.
- Frontend: vitest isola módulos por arquivo; dentro do arquivo, reinicie estado em `beforeEach` (seams, `vi.resetModules()`, `globalThis.indexedDB = new IDBFactory()`).

## Mocking

**Backend:** só `monkeypatch` do pytest; sem `unittest.mock`, sem `responses`/`respx`. Fakes escritos à mão.

```python
@pytest.fixture
def enviados(monkeypatch):
    capturados = []
    def falso_enviar(_db, titulo, corpo, url="/"):
        capturados.append({"titulo": titulo, "corpo": corpo, "url": url})
        return 1
    monkeypatch.setattr(push, "enviar", falso_enviar)
    return capturados
```
- IA externa: `monkeypatch.setattr(openrouter, "chamar", sem_rede)` levantando `openrouter.OpenRouterError`; `provedor_falho` em `test_ia_erros.py` embute uma sentinela (`SENTINELA-INTERNA`) e o teste prova que ela vai ao log (`caplog`) e **não** à resposta HTTP.
- Infra falhando: classe que embrulha a conexão real e falha só a chamada alvo (`_ConexaoCommitFalha` em `test_commit_antes_resposta.py`).
- Efeito no SO: troque o abridor (`monkeypatch.setattr(anexos, "_abrir_no_sistema", chamadas.append)`).
- Migrations: aponte `db.DATA_DIR`, `db.DB_PATH`, `db.MIGRATIONS_DIR` para `tmp_path` e rode `.sql` sintético (`test_migracoes.py`).
- Sockets: objeto falso injetado por parâmetro — `_SocketFalso` + `desktop.criar_socket(porta, windows=True, fabrica=lambda *_: falso)` prova que o Windows usa só `SO_EXCLUSIVEADDRUSE` e o resto `SO_REUSEADDR` (`test_desktop_modo.py`); o caso real (`test_criar_socket_real_segura_a_porta_contra_um_segundo_bind`) tenta um 2º bind de verdade.
- **Modo lido no import → processo filho**, com o script como constante de módulo: `subprocess.run([sys.executable, "-c", FILHO], cwd=BACKEND, env=...)` (`test_android_boot.py`, `test_boot_sem_efeitos.py`). `_env_limpo(tmp_path, **extra)` monta o ambiente mínimo sem herdar o do pytest.
- Cripto real onde é barato: WebAuthn assina com chaves EC P-256 reais (`test_webauthn.py`); TOTP com `pyotp` real e `Fernet` real (`test_totp_cifrado.py`).

**Frontend:** `vi`.
```ts
vi.mock("@tauri-apps/api/core", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  invoke: vi.fn(),
}));
vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok, status, json: async () => corpo }));
vi.stubGlobal("isTauri", true);
vi.spyOn(Capacitor, "getPlatform").mockReturnValue("android");
const m = vi.hoisted(() => ({ temSessao: vi.fn(() => false) }));
```
- Mock parcial espalha `original` e sobrescreve só o necessário (`api.test.ts`, `backendLocal.test.ts`, `Login.test.tsx`).
- Prefira o **seam** do módulo a `vi.mock` para armazenamento/cofre: `_definirArmazemParaTeste(armazemMemoria())`, `_definirCofreParaTeste(...)`, `_definirBackendParaTeste(...)`.
- **Web Locks:** não toque em `navigator.locks`. Injete um `GerenteDeTravas` em memória que reproduz `ifAvailable` (ocupado → `cb(null)`), como `gerenteFalso()` em `offline/travaEntreAbas.test.ts`; duas "abas" são duas chamadas a `drenarEntreAbas(..., gerente)` sobre o mesmo armazém, com `Promise.all`. Asserte que cada item é enviado **exatamente uma vez**, que a aba que perdeu a trava devolve `RESULTADO_OUTRA_ABA` (identidade) e que a trava é solta se `drenar` rejeitar.
- Simuladores pequenos de ponte nativa: `simularRust(...)` (`backendLocal.test.ts`), `simularAndroid(...)` (`plataforma.test.ts`), `capturarNavegacao()` (`Login.test.tsx`).
- Tempo: `vi.useFakeTimers()` + `vi.advanceTimersByTime(...)`; restaure em `afterEach`.
- APIs de navegador ausentes no jsdom: `Object.defineProperty(document, "hidden", { configurable: true, get: () => oculto })` e dispare evento real.
- Teste de boot importa a entrada dinamicamente após `vi.resetModules()`, pois `main.tsx` executa no import (`bootar()` em `Login.test.tsx`, `main.test.tsx`).

**O que mockar:** rede (`fetch`, OpenRouter), emissor de Web Push, abridores do SO, plugins nativos (Tauri `invoke`/`listen`, Capacitor, biometria, armazenamento seguro), relógio, render de QR (`qrcode`), `LockManager`.

**O que NÃO mockar:**
- SQLite: o backend testa contra o banco real migrado e o app FastAPI real.
- Esquema do IndexedDB: o armazém em memória não pega erro de esquema; `offline/banco.idb.test.ts` usa **`fake-indexeddb`** (ver abaixo).
- Validação Pydantic, JWT, hashing argon2, rate limit (religue-o em vez de mockar).

## fake-indexeddb

`frontend/src/offline/banco.idb.test.ts` é o único arquivo que usa IndexedDB real; os demais testes da fila usam `armazemMemoria()`.
```ts
import "fake-indexeddb/auto";
import { IDBFactory } from "fake-indexeddb";

beforeEach(() => {
  globalThis.indexedDB = new IDBFactory();   // banco novo por teste
  _definirArmazemParaTeste(null);            // volta ao armazém IndexedDB do módulo
});
```
- O import `"fake-indexeddb/auto"` vem **antes** dos módulos do app. Ambiente padrão (node), sem jsdom.
- Reinicie com `new IDBFactory()` a cada teste: sem isso o id `autoIncrement` e as lojas vazam entre testes.
- Use este arquivo (não o armazém em memória) para tudo que depende de semântica real da especificação: `put` sem `keyPath` (`DataError`), `autoIncrement` gerado na transação (base do BUG-01), lojas `LOJA_CACHE`/`LOJA_FILA` isoladas, `limparFila` não reiniciando o gerador de ids.
- Teste novo de esquema/migração do IndexedDB entra aqui; teste de regra de negócio da fila entra em `offline/offline.test.ts` com `armazemMemoria()`.

## Guards estáticos (por AST e por arquivo)

Testes que leem o **código ou a configuração** do repositório para travar invariantes que um teste de comportamento não enxerga. São rápidos, sem rede, e valem em qualquer máquina.

**Por AST Python (`ast.parse` + `ast.walk`):**
- `backend/tests/test_patch_colunas.py` — todo f-string terminando em `SET {…}` precisa estar numa função que chama `montar_set` (nome simples ou atributo). Helpers `funcoes_com_set_interpolado(codigo)` e `sets_sem_helper(codigo)` recebem **código como string**, então o próprio guard é testado com trechos sintéticos que devem e não devem acusar (`test_guarda_ast_acusa_set_interpolado_sem_helper`). Por sítio, o teste injeta uma coluna **real** (`versao`) e exige recusa: se o guard faltasse, a escrita teria sucesso silencioso. `test_lista_permitida_igual_ao_schema_e_ao_modelo` (11 sítios) cruza `COLUNAS_EDITAVEIS` com `PRAGMA table_info` e `model_fields`.
- `backend/tests/test_ia_erros.py::test_todo_handler_de_openrouter_error_usa_falha_ia_com_chave_existente` — percorre `app/routers/ia.py`, e cada `except OpenRouterError` deve levantar `_falha_ia("<chave>", ...)` com chave existente em `_MENSAGENS_IA`; exige `len(handlers) == 12` (comentário: "sem isso, uma rota nova sem teste passaria batida"). Rota de IA nova: some 1 ao contador, entrada em `_MENSAGENS_IA` e em `ROTAS`.

Receita: (1) escreva a função que recebe o **texto** do código e devolve os achados; (2) teste-a com um caso que acusa e outro que não acusa; (3) aplique-a ao arquivo real; (4) fixe o número esperado de ocorrências para a lista não encolher em silêncio.

**Por arquivo/config (texto, YAML, bash):**
- `backend/tests/test_cadeia_release.py` — `yaml.safe_load` de `.github/dependabot.yml` (ecossistemas esperados, `cooldown`, `ignore`) e de `.github/workflows/release.yml` (`TAURI_SIGNING_PRIVATE_KEY` só no passo `tauri build`). Atenção: `on:` vira `True` no PyYAML; só acesse `jobs`/`env`/`steps`.
- `backend/tests/test_prova_porta_nonce.py` — cruza o protocolo `HMAC-SHA256(token, "{porta}:{nonce}")` entre `app/desktop_guard.py::prova_de`, `frontend/src-tauri/src/sidecar.rs` (extrai vetores do texto Rust), `RuntimeBackend.kt` e o smoke de `release.yml` (via `shlex`/regex). Os vetores `PROVA*` em `sidecar.rs` são conferidos aqui.
- `backend/tests/test_versao.py` / `test_release_versao.py` — `VERSION` contra `frontend/package.json`, Xcode, `Cargo.toml`, `Cargo.lock`, `CHANGELOG.md`; `test_release_versao.py` executa `scripts/versao.sh` numa árvore temporária (`RAIZ` vem de `BASH_SOURCE`); `skipif` sem bash.
- `backend/tests/test_deploy_scripts.py` — `deploy/preflight.sh`, instalação com hashes e sintaxe bash (`bash -n`) numa árvore temporária com `backend/.env` sintético; `age`/`openssl` falsos no `PATH` quando o caso exige.
- Raiz do repositório: `RAIZ_REPO = Path(__file__).resolve().parents[2]`.

## Fixtures and Factories

**Backend — `backend/tests/conftest.py`:**
- **Ordem do bootstrap importa.** Antes de importar `app.main`: `FINCONTROL_DATA = tempfile.mkdtemp(prefix="fincontrol-testes-")`, `FINCONTROL_SECRET_KEY`, `FINCONTROL_ENV = "dev"` (sem a variável o boot recusa subir) e `os.environ.pop("FINCONTROL_MODO")`. O import de `app.main` é puro; **`inicializar()` é chamado uma vez no escopo de módulo** do conftest (valida, migra, retrata segredos), porque `banco_limpo` e os helpers usam `connect()` antes de qualquer `TestClient`. O `lifespan` de cada `TestClient` chama `inicializar()` de novo e ele não repete o trabalho (idempotente). Imports depois do ambiente levam `# noqa: E402`.
- `banco_limpo` (autouse): apaga `refresh_tokens` e `config`, grava o hash de `SENHA = "segredo-de-teste-123"`, desliga `auth.limiter`; o teardown religa.
- `cliente`: `with TestClient(app) as c: yield c`.
- `autenticado`: `cliente` logado, com `Authorization: Bearer <token>`. Use em todo teste de funcionalidade; o `cliente` cru só em login/MFA/sessão.
- `limiter_ligado`: ver Isolamento.
- `limpar_movimento(conn)` e `TABELAS_MOVIMENTO`: ver Isolamento.
- Fábricas locais pequenas por arquivo (sem módulo de factories): `cat(db, nome, tipo="variavel")`, `gasto(...)`, `regra(...)`, `_compromisso(autenticado)`.
- Helpers de processo (`backend/tests/test_desktop_boot.py`, reaproveitados por `test_android_boot.py`): `pedir(porta, metodo, caminho, ...)`, `_porta_livre()`, `_segredos()`, classe `Sidecar` (spawna `python -m app.desktop`, entrega segredos como uma linha JSON no stdin, encerra por EOF). Prazos são constantes (`PRAZO_PRONTO = 20`, `PRAZO_EOF = 3`).
- Fixture de caminho temporário (`tmp_path`) em todo teste que escreve em disco; nunca grave em `backend/data/` nem leia `backend/*.db` real.

**Frontend:** builders inline por arquivo (`const ponto = (...) => ({...})`, `const fatia = ...`, `const respondeCom = (corpo, ok, status) => vi.stubGlobal("fetch", ...)`), constantes como `TOKEN_A = "a".repeat(64)`. Sem diretório de fixtures compartilhado.

**Rust:** constantes no topo de `mod testes` com o comentário de como o valor dourado foi produzido (`// hmac.new(TOKEN.encode(), f"{porta}:{NONCE}".encode(), "sha256").hexdigest()`), conferido pelo lado Python em `test_prova_porta_nonce.py`.

## Test Types

**Unitários:** helpers puros (`test_regras_engine.py`, `test_datas_validadas.py`, `test_versao.py`, `test_patch_colunas.py::test_montar_set_*`), motor de migrations isolado (`test_migracoes.py`), módulos frontend lógicos em node (`api.test.ts`, `historico.test.ts`, `bloqueio.test.ts`, `servidor.test.ts`, `sessao.test.ts`, `plataforma.test.ts`).

**Integração (a maior parte do backend):** app FastAPI real + SQLite real + migrations reais via `TestClient`: CRUD, validação (400/404/409/422/429), concorrência otimista (`test_concorrencia.py`, `test_if_match_rotas.py`), lembretes/push, importador. Segurança é primeira classe: path traversal em anexos, CORS nativo, limite de corpo, rotação e reuso de sessão, revogação de access token, replay de WebAuthn, TOTP cifrado em repouso e MFA falhando fechado (`test_totp_cifrado.py`, `test_mfa_politica.py`, `test_login_mfa.py`), segredos (`test_segredos.py`), commit antes da resposta (`test_commit_antes_resposta.py`).

**Processo real:** `test_desktop_boot.py`, `test_android_boot.py`, `test_desktop_modo.py`, `test_desktop_guard.py`, `test_boot_sem_efeitos.py` sobem o sidecar/`uvicorn app.main:app` de verdade e verificam: import sem efeito (gravador de leituras de `os.environ`), `inicializar()` idempotente e fail-closed (sai com código 3 e sem banco em produção sem segredos), bind só em loopback, `Host`/`Origin`/token (400/403/401), prova HMAC `porta:nonce`, segredos fora da saída, encerramento por EOF.

**Frontend de componente/boot:** RTL + jsdom (`Modal`, `AvisoSair`, `TelaBackend`, `TelaServidor`, `Bloqueio`, `OfflineBar`, `AddTransacaoModal`, páginas listadas acima); fila offline com IndexedDB real (`banco.idb.test.ts`) e trava entre abas (`travaEntreAbas.test.ts`).

**E2E:** não usado. A ceremônia WebAuthn real é validada manualmente (dito em `backend/tests/test_webauthn.py`); o executável PyInstaller tem smoke em `release.yml`; verificações de dispositivo/Windows ficam como dívida humana registrada em `.planning/`.

## Common Patterns

**Async no frontend:**
```ts
it("...", async () => {
  await act(async () => { await import("../main"); });
  await waitFor(() => expect(screen.getByText("...")).toBeTruthy());
});
```

**Erro no backend:**
```python
r = autenticado.patch(f"/api/compromissos/{cid}", json={...}, headers={"If-Match": str(versao)})
assert r.status_code == 409, r.text
assert "outro aparelho" in r.json()["detail"]

with pytest.raises(ColunaNaoPermitida):
    montar_set({"versao": 1}, frozenset({"nome"}))
```

**Erro no frontend:** `expect(paraCents("abc")).toBeNaN()`; falha de rede ⇒ `null`, nunca `true`; `await expect(fn()).rejects.toThrow(...)`.

**Concorrência/lock otimista:** simule dois aparelhos lendo `versao` uma vez e fazendo dois PATCH com o mesmo `If-Match`; o segundo é 409 e a primeira escrita persiste (`test_concorrencia.py`). Para duas abas, ver Web Locks acima.

**Rate limit:** use `limiter_ligado`; faça N chamadas e asserte `!= 429`, depois a N+1 é 429 com `detail` e `Retry-After`. Teto por IP: `TestClient(app, client=(ip, porta))` (`test_login_429.py`).

**Segredo não vaza:** gere sentinela, force a falha e asserte `sentinela not in r.text` e `sentinela in caplog.text` (`test_ia_erros.py`).

## Adding Tests — Rules of Thumb

- Endpoint novo → `backend/tests/test_<assunto>.py` com `autenticado` + fixture `db` com `limpar_movimento`; cubra sucesso e 400/404/409/422, estado persistido e, se for PATCH, a lista `COLUNAS_EDITAVEIS` (entre no parametrize de `test_patch_colunas.py`, que fixa o número de sítios).
- Tabela nova com FK → `TABELAS_MOVIMENTO` (ordem FK-safe). Migration nova entra sozinha (o `conftest.py` chama `inicializar()`); comportamento do motor de migrations vai em `test_migracoes.py` com SQL sintético; migration que mexe em dado precisa de teste sobre **cópia** de banco antigo (padrão de `test_totp_cifrado.py`).
- Rota de IA nova → `_MENSAGENS_IA`, `ROTAS` e contador do guard em `test_ia_erros.py`; também `test_ia_limite.py`/`test_limite_429.py` para o 11º-chamada = 429.
- Algo lido no import (`FINCONTROL_MODO`, `FINCONTROL_ENV`) → subprocesso, nunca `reload`.
- Código novo em `app/main.py` não pode importar dentro de função (PLC0415) nem ter efeito no import (`test_boot_sem_efeitos.py` pega).
- Teste que escreve ordem-dependente falha em `pytest-randomly`; rode `python -m pytest tests -p randomly --randomly-seed=<qualquer>` e `-p no:randomly` antes de abrir PR.
- Módulo frontend novo de lógica → `*.test.ts` ao lado, ambiente node; precisa DOM → `// @vitest-environment jsdom` na linha 1 + `afterEach(cleanup)`; toca armazenamento/plugin nativo → seam `_definirXParaTeste` (crie se faltar).
- Mudou esquema/loja do IndexedDB → teste em `offline/banco.idb.test.ts` com `fake-indexeddb`.
- Datas/relógio: passe a data como argumento (backend) ou `vi.useFakeTimers()` (frontend).
- Valores espelhados entre arquivos/linguagens exigem um teste de contrato ou comentário apontando a contraparte (`SENHA_MINIMA` ↔ `REGRAS`, versões, prova HMAC).
- Antes de commitar: `cd backend && ruff check . && python -m pytest tests` e `cd frontend && npm run lint && npx tsc --noEmit && npx vitest run` — é exatamente a ordem da CI.
- Nunca: rede real, chave OpenRouter real, `backend/data/` real, `.env` real, `sleep` longo como sincronização.

---

*Testing analysis: 2026-12-22*
