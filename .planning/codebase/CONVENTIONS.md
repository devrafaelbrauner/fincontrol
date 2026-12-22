---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# Coding Conventions

**Analysis Date:** 2026-12-22

Monorepo com quatro superfícies de código: backend Python/FastAPI (`backend/app/`), frontend React/TypeScript (`frontend/src/`), casca Rust Tauri (`frontend/src-tauri/src/`) e cascas nativas Kotlin/Java/Swift (`frontend/android/`, `frontend/ios/`, `macos/`). Há dois gates de lint (ruff no backend, eslint no frontend) e um gate de tipos (`tsc --noEmit`), todos bloqueantes em `.github/workflows/testes.yml`. **Não há formatador** (nem `ruff format`, nem prettier, nem `.editorconfig`): o estilo de formatação vem do código vizinho. Case com o arquivo que você está editando.

## Language of the Codebase

**Identificadores, comentários, docstrings, mensagens de commit, textos de UI e nomes de teste são em português do Brasil (pt-BR), sem exceção.** Só palavras-chave da linguagem, APIs de bibliotecas e nomes de protocolo HTTP/JSON ficam em inglês.

- Vocabulário de domínio: `lancamento`, `entrada`, `compromisso`, `competencia` (`YYYY-MM`), `valor_cents`, `conta_bancaria`, `orcamento`, `meta`, `regra`, `versao`.
- Mensagens de erro da API são pt-BR com acento: `raise HTTPException(404, "Entrada não encontrada")` (`backend/app/routers/entradas.py`).
- Acento em prosa (comentários, strings), nunca em identificadores: `competencia`, `descricao`, `versao`, `atualizacao`.

## Naming Patterns

**Arquivos do backend (`backend/app/`):**
- `snake_case.py`, substantivos em português: `lembretes.py`, `regras.py`, `desktop_guard.py`, `webauthn_routes.py`, `totp_segredo.py`, `inicializacao.py`, `segredos.py`.
- Um router por recurso em `backend/app/routers/<recurso>.py` (nome de arquivo em snake_case, URL em kebab-case): `contas_fixas.py` → `/contas-fixas`.
- Migrations: `backend/app/migrations/NNN_descricao_em_snake_case.sql` (3 dígitos, crescente; a última é `024_totp_cifrado.sql`).

**Símbolos do backend:**
- Funções/variáveis: `snake_case` em português: `criar`, `listar`, `editar`, `excluir`, `conferir_versao`, `aplicar_regras`, `somar_meses`, `montar_set`, `inicializar`.
- Handlers de router usam verbos curtos de CRUD (`listar`, `criar`, `editar`, `excluir`), nunca `get_x`/`post_x`.
- Helpers privados: underscore inicial (`_validar_senha`, `_config_set`, `_validar_desktop`, `_falha_ia`).
- Constantes: `UPPER_SNAKE` (`SENHA_MINIMA`, `JANELA_GRACA_SEGUNDOS`, `MAX_SESSOES`, `COLUNAS_EDITAVEIS`).
- Modelos Pydantic: `PascalCase` com sufixo `In`/`Patch`/`Body`: `EntradaIn`, `EntradaPatch`, `LoginBody`.
- Tipos de campo validados reutilizáveis via `Annotated`: `DataISO`, `DataFiltro` (`backend/app/util.py`), `Cor` (`backend/app/routers/categorias.py`).
- Logger: `_log = logging.getLogger("uvicorn.error")` no topo do módulo (`backend/app/inicializacao.py`, `backend/app/lembretes.py`).
- Exceções de domínio: `PascalCase` em português (`ConflitoDeVersao`, `ColunaNaoPermitida` em `backend/app/util.py`).

**Arquivos do frontend (`frontend/src/`):**
- Componentes e páginas: `PascalCase.tsx` (`Modal.tsx`, `pages/Dashboard.tsx`).
- Módulos sem JSX: `camelCase.ts` (`api.ts`, `backendLocal.ts`, `offline/travaEntreAbas.ts`).
- Testes ao lado do código: `<modulo>.test.ts` / `<Componente>.test.tsx`; teste com IndexedDB real leva o sufixo `.idb.test.ts` (`offline/banco.idb.test.ts`).
- Subpastas por assunto: `components/`, `pages/`, `offline/`, `nativo/`.

**Símbolos do frontend:**
- Funções/variáveis: `camelCase` em português: `guardarSessao`, `drenarFila`, `drenarEntreAbas`, `competenciaAtual`, `paraCents`.
- Componentes React: `export default function X()`, um por arquivo.
- Tipos/interfaces: `PascalCase` (`ItemFila`, `Resultado`, `GerenteDeTravas`); `type X = {...}` para formas locais, `interface` para contratos documentados.
- Constantes: `UPPER_SNAKE` (`NOME_TRAVA_DRENAGEM`, `RESULTADO_OUTRA_ABA`, `INTERVALO_REVALIDACAO_MS`).
- Hooks: `useX`. Predicados: `isX` / `ehX` (`isNativo`, `ehConflito`, `ehFalhaDeRede`).
- Seams de teste: `_definirXParaTeste` (underscore + export): `_definirArmazemParaTeste`, `_definirCofreParaTeste`, `_definirBackendParaTeste`. Um módulo com singleton preguiçoso ganha um seam assim em vez de ser mockado por dentro.

**Rust (`frontend/src-tauri/src/`):** `snake_case` em português (`prova_valida`, `falha_de_job`), tipos em `PascalCase` (`Sidecar`, `Falha`); módulo de teste chamado `testes`.

**Kotlin (`frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/`):** nomes em português, `internal object` para singletons (`CofreBackend`), KDoc explicando o porquê e as propriedades de segurança.

## Code Style

**Formatação (sem ferramenta):**
- Python: indentação de 4 espaços, aspas duplas, vírgula final em chamadas multilinha, linhas até ~120 colunas (`line-length = 120` em `backend/ruff.toml` é informativo: E501 não está selecionada). SQL longo usa concatenação implícita entre parênteses.
- TypeScript: 2 espaços, aspas duplas, ponto e vírgula, vírgula final, linhas até ~120–140 colunas. Handlers de uma linha são comuns.
- SQL: palavras-chave em MAIÚSCULAS, parâmetros posicionais `?`, colunas em snake_case português, dinheiro em colunas inteiras `*_cents`.
- Fim de linha LF. `.gitattributes` força `eol=lf` em `frontend/index.html` (o hash do script CSP depende disso): nunca converta para CRLF.

**Lint do backend — ruff (`backend/ruff.toml`, gate de CI):**
- Versão fixa `ruff==0.17.7` em `backend/requirements-dev.txt` (hash-travada em `backend/requirements-dev.lock`): o conjunto de regras muda entre versões, então o pin impede que um lint novo quebre a CI sem mexer no código.
- Config explícita (não há `pyproject.toml`): `target-version = "py312"`, `select = ["E4", "E7", "E9", "F"]`, `ignore = ["E741", "E731"]`, `extend-select = ["PLC0415"]`.
- `PLC0415` (import fora do topo) é erro **só em `backend/app/main.py`**; o per-file-ignore `"!app/main.py" = ["PLC0415"]` o libera nos demais módulos, onde o import tardio é deliberado (webauthn opcional, `lembretes` → push, módulos `desktop`/`android` que só existem em certos modos).
- Sem `I` (isort): a ordem de import de `backend/tests/conftest.py` é deliberada (ambiente antes de `app.main`); sem `ruff format`.
- Rodar: `cd backend && ruff check .` (CI usa `ruff check . --output-format=github`, antes do pytest).
- Supressões: `# noqa: <código>` sempre específico, nunca `# noqa` nu. Em uso: `# noqa: E402` (`backend/tests/conftest.py`), `# noqa: SIM115` (`backend/app/desktop.py`, `tests/test_desktop_boot.py`), `# noqa: S603`/`S606` (`backend/app/routers/anexos.py`). Os códigos SIM/S não são selecionados no ruff atual, mas ficam como marca de intenção.

**Lint do frontend — eslint (`frontend/eslint.config.js`, gate de CI):**
- Flat config com `@eslint/js` recommended + `typescript-eslint` recommended; ignora `dist/**`, `dev-dist/**`, `src-tauri/**`, `android/**`, `ios/**`.
- Em `src/**/*.{ts,tsx}`: `react-hooks/rules-of-hooks` = `error`, `react-hooks/exhaustive-deps` = `warn`. **Só essas duas** regras do plugin: o preset `reactHooks.configs.recommended` (v7, regras do React Compiler) não é usado.
- `preserve-caught-error` desligada (tsconfig com lib ES2020 não tipa `new Error(msg, { cause })`).
- `@typescript-eslint/no-unused-vars` = `error` com `argsIgnorePattern`/`varsIgnorePattern`/`caughtErrorsIgnorePattern: "^_"`: prefixe com `_` o que é ignorado de propósito (`_nome` em `backendLocal.test.ts`, `_opcoes` em `offline/travaEntreAbas.test.ts`, `(_, i)` em `components/graficos.test.ts`).
- `scripts/**/*.mjs` rodam com globais do Node.
- Rodar: `cd frontend && npm run lint` (`eslint . --max-warnings 0`: **aviso reprova o CI**).
- `// eslint-disable-next-line react-hooks/exhaustive-deps` é aceito onde o efeito omite uma dependência de propósito (`components/Bloqueio.tsx`, `components/BuscaGlobal.tsx`, `pages/Analises.tsx`, `Calendario.tsx`, `Compromissos.tsx`, `Dashboard.tsx`, `Recursos.tsx`); sempre com o motivo no comentário vizinho. Nunca desabilite outra regra sem motivo escrito.

**Tipos — TypeScript (`frontend/tsconfig.json`):** `strict`, `noUnusedLocals`, `isolatedModules`, target ES2020, `lib: ["ES2020", "DOM", "DOM.Iterable"]`, `exclude: ["src/sw.ts"]`. `npx tsc --noEmit` é gate de CI e faz parte de `npm run build`. Não use APIs ES2022+ em tipos (por isso `{ cause }` não tipa).

**SAST e segredos (`.github/workflows/security.yml`):**
- Semgrep `p/owasp-top-ten --error`, versão fixa. SQL interpolado só é aceito quando o identificador vem de allowlist e os valores vão por `?`; anote a linha acima com `# nosemgrep: <rule-id> — <motivo>` (o motivo é obrigatório). Exemplo recorrente: `# nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"` em `backend/app/routers/compromissos.py`, `categorias.py`.
- `gitleaks` com `.gitleaks.toml`; `pip-audit --strict`, `npm audit --omit=dev --audit-level=high`, `cargo audit` (este não obrigatório). `.env*` é ignorado pelo git; exemplos em `deploy/.env.example` e `frontend/.env.native.example`.

## Import Organization

**Ordem em Python:**
1. Biblioteca padrão
2. Terceiros (`fastapi`, `pydantic`, `pytest`)
3. Locais: **relativos** dentro de `backend/app/` (`from ..util import DataISO`, `from . import segredos, totp_segredo`)

Regras:
- Em `backend/app/`, sempre import relativo. Testes usam `from app import ...` e `from .conftest import SENHA, limpar_movimento` (e `from tests.test_desktop_boot import ...` quando outro teste reaproveita helpers de processo).
- `from __future__ import annotations` só em módulos de runtime embutido (`backend/app/android.py`, `desktop.py`, `desktop_guard.py`) e em testes que precisam (`backend/tests/test_prova_porta_nonce.py`).
- Import que precisa vir depois do ambiente carrega `# noqa: E402` (`backend/tests/conftest.py`).
- Import tardio dentro de função é proibido em `backend/app/main.py` (PLC0415); nos outros módulos só com motivo comentado.

**Ordem em TypeScript:**
1. Terceiros (`react`, `@testing-library/*`, `@tauri-apps/*`, `@capacitor/*`, `vitest`, `fake-indexeddb`)
2. Locais relativos (`../api`, `./estado`), aproximadamente em ordem alfabética
3. `import { type X, y }` inline para tipos misturados; `import type { ... }` quando a linha só tem tipos.

**Aliases de caminho:** nenhum; use caminhos relativos. Sem arquivos barrel `index.ts`.

## Error Handling

**Backend:**
- Valide na borda com Pydantic (`Field(ge=0)`, `DataISO`, `Cor`), não em cada handler. Forma inválida → 422 automático.
- Regra de negócio → `raise HTTPException(<status>, "mensagem pt-BR")`: 400 referência/semântica inválida, 404 inexistente, 409 conflito, 429 do slowapi.
- Traduza `sqlite3.IntegrityError` no ponto da chamada: `raise HTTPException(400, "categoria_id inexistente")`.
- **PATCH dinâmico:** o nome de coluna nunca vem de fora. Cada router declara `COLUNAS_EDITAVEIS: frozenset[str]` e monta o `SET` só por `montar_set(campos, COLUNAS_EDITAVEIS)` (`backend/app/util.py`); chave fora da lista levanta `ColunaNaoPermitida` em vez de ser ignorada. O 400 "Nada para atualizar" roda **antes** do helper (dict vazio geraria `SET , versao = ...`). Um f-string `... SET {x}` sem `montar_set` na mesma função reprova o guard por AST de `backend/tests/test_patch_colunas.py`.
- **Erros da IA são opacos:** todo `except OpenRouterError` em `backend/app/routers/ia.py` levanta `_falha_ia("<chave>")` com mensagem fixa de `_MENSAGENS_IA`; o detalhe vai só para o log (`_log.warning`). Rota nova de IA precisa de entrada em `_MENSAGENS_IA` e de um item em `ROTAS` em `backend/tests/test_ia_erros.py` (o guard por AST conta os handlers: hoje 12).
- Concorrência otimista: PATCH/DELETE em tabelas versionadas aceitam `If-Match` e chamam `conferir_versao(db, tabela, id, if_match)`; `ConflitoDeVersao` vira 409 em `backend/app/main.py`. `versao` é contador inteiro incrementado em todo UPDATE (`versao = versao + 1`); nunca use `atualizado_em` como versão.
- Transações: `get_db` (`backend/app/db.py`) com `Depends(get_db, scope="function")`, para o commit acontecer **antes** da resposta (`backend/tests/test_commit_antes_resposta.py`). Não faça `commit()` em handler; jobs avulsos usam `connect()` + `db.commit()` explícito.
- Boot: `import app.main` é **puro** (sem criar diretório/banco, sem migrar, sem validar ambiente, sem ler segredo). Tudo isso mora em `inicializar()` (`backend/app/inicializacao.py`), idempotente, chamada pelo `lifespan`, por `desktop.main()`, `android.iniciar()` e pelo `conftest.py`. Não adicione efeito colateral no escopo de módulo.
- Segredos: leia via o retrato `app/segredos.py` (`segredos.carregar()`), não `os.environ` espalhado; o desktop/Android apagam os segredos do `os.environ` depois do boot. Configuração inválida falha fechada com `RuntimeError("... inválida ...")` (`_validar_ambiente`, `_validar_desktop`); sem `FINCONTROL_ENV` o boot recusa subir.
- Auth endurecida: semente TOTP só em repouso **cifrada** (`backend/app/totp_segredo.py`, Fernet em `backend/app/cripto.py`); chave Fernet trocada → 503, nunca "sem MFA" (falha fechada). Limites de taxa por IP via slowapi (`auth.limiter`).
- Jobs de fundo (`backend/app/lembretes.py`) capturam exceção ampla só no laço externo, com `_log.exception(...)`.

**Frontend:**
- Todo HTTP passa por `api<T>()` em `frontend/src/api.ts`; nunca `fetch` direto em página/componente.
- Erros são `Error` com `message` legível; `mensagemDeErro(detail, fallback)` achata a lista 422 do FastAPI. Erros de auth carregam `.status`.
- Falha de rede (`TypeError`/`AbortError`, `ehFalhaDeRede`) é distinta de erro HTTP. Só falha de rede aciona cache/fila offline; 401/409/500 nunca.
- Escritas offline: `enfileirar()` (`frontend/src/offline/fila.ts`) deixa o **id ser gerado pela loja (`autoIncrement`) dentro da transação**; nunca calcule `max+1` lendo a fila. O drain entre abas é serializado por Web Locks via `drenarEntreAbas()` (`frontend/src/offline/travaEntreAbas.ts`, `ifAvailable: true`); sem `navigator.locks` cai no comportamento sem trava.
- Páginas capturam no ponto da ação e mostram toast: `toast((e as Error).message, ehConflito(e) ? undefined : "erro")`; em 409 refazem o `carregar()`.
- `catch {}` vazio só com comentário explicando e só para trabalho best-effort.
- Guarda de resposta velha em carga assíncrona: contador em `useRef` (`const id = ++requisicao.current; ... if (id !== requisicao.current) return;`), ver `frontend/src/pages/Entradas.tsx`.

**Rust:** `Result`/`Falha` com variantes fatal vs. retentável (`frontend/src-tauri/src/sidecar.rs`); a mensagem ao usuário não vaza detalhe do SO (há teste: `assert!(!m.contains("os error"))`).

## Logging

- Backend: `logging` com o logger `"uvicorn.error"`, argumentos `%` preguiçosos (`_log.warning("... (%r); usando 8h.", bruto)`). `print` só em scripts CLI (`backend/app/setup_user.py`, `gerar_vapid.py`).
- Frontend: sem framework; `console.warn` só para falha não fatal de limpeza (`frontend/src/sessao.ts`). Não adicione `console.log`.
- Nunca logue segredo, token, senha ou chave Fernet. Segredos do sidecar viajam por stdin e os testes provam que não aparecem na saída nem em `os.environ` (`backend/tests/test_desktop_boot.py`, `test_android_boot.py`).

## Comments

**Este código comenta o PORQUÊ, e longamente. Preserve e estenda:**
- Toda regra não óbvia explica o incidente ou a invariante ("Existe porque...", "Antes, X acontecia..."): `backend/app/auth.py` (`JANELA_GRACA_SEGUNDOS`), `backend/app/util.py` (`validar_data`, `montar_set`), `backend/tests/conftest.py`.
- Docstring de módulo (Python) / bloco de comentário inicial (TS) dizem o propósito e os não-objetivos; **todo arquivo de teste abre com docstring/comentário do invariante e do motivo de existir**.
- Rastreabilidade: IDs de requisito/bug no texto — `SEC-04`, `SEC-12`, `BUG-01`, `BUG-02`, `DEBT-05`, `DEBT-06`, `TEST-05`. Cite o ID ao mexer na regra correspondente.
- Espelhos entre arquivos são marcados "mexeu aqui, mexa lá": `SENHA_MINIMA` (`backend/app/auth.py`) ↔ `REGRAS` (`frontend/src/pages/Login.tsx`); a prova `HMAC(token, "porta:nonce")` em `backend/app/desktop_guard.py` ↔ `frontend/src-tauri/src/sidecar.rs` ↔ `RuntimeBackend.kt` ↔ smoke de `.github/workflows/release.yml` (travada por `backend/tests/test_prova_porta_nonce.py`); a cor de tema em `frontend/src/tema.ts`, `index.html`, `capacitor.config.ts`, `vite.config.ts`.
- Limitações conhecidas levam o rótulo `LIMITAÇÃO CONHECIDA:` (`frontend/src/estado.tsx`). Não há convenção `TODO/FIXME`; pendências ficam em `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `PLANO.md`.
- Config de ferramenta também explica o porquê de cada escolha (`backend/ruff.toml`, `frontend/eslint.config.js`, `.github/dependabot.yml`).
- Migrations abrem com cabeçalho longo de semântica e decisões (`backend/app/migrations/022_transferencias_split.sql`).

**Docstrings/JSDoc:** Python com docstring triple-quoted onde o comportamento não é óbvio (resumo + prosa, sem campos Sphinx/Google). TypeScript com `/** ... */` em exports, prosa, sem `@param`/`@returns`.

## Function Design

- Handlers de backend são pequenos: validar (schema) → checar regra → um SQL → devolver dict. Dict puro (`{"id": cur.lastrowid}`, `{"ok": True}`, `{"itens": [...], "total_cents": n}`); sem `response_model=`.
- Listas devolvem `{"itens": [...], ...totais}`; criação devolve `{"id": ...}` com `status_code=201`; edição/exclusão devolvem `{"ok": True}`.
- A conexão entra explícita (`db: sqlite3.Connection`); helpers não abrem conexão própria, exceto jobs.
- Handlers sempre síncronos (`def`, não `async def`): SQLite é síncrono.
- Dinheiro é sempre inteiro em centavos (`valor_cents`), nunca float. Datas ISO `YYYY-MM-DD`; meses `YYYY-MM`; todo "hoje" passa por `hoje()`/`agora_iso()` (`backend/app/util.py`, fuso `America/Sao_Paulo`), nunca `date.today()` nem `CURRENT_TIMESTAMP` em carimbo visível.
- Filtro mensal usa prefixo de string (`LIKE '2026-08-%'`): toda data gravada passa por `validar_data`.
- Busca textual usa a função SQL `norm(x)` (sem acento/caixa) registrada em `backend/app/db.py`.
- Frontend: funções puras pequenas exportadas para teste (`paraCents`, `mensagemDeErro`, `assinarRetorno`).
- **Injeção de dependência para testar:** funções com efeito externo recebem o colaborador por parâmetro com padrão real — `drenarEntreAbas(drenar, gerente = gerenteDoNavegador())` (`frontend/src/offline/travaEntreAbas.ts`), `desktop.criar_socket(porta, windows=..., fabrica=...)` (`backend/app/desktop.py`), `lembretes.enviar_lembretes(db, hoje)`. Prefira isso a patch.

## Module Design

**Exports:**
- Backend: cada router expõe `router = APIRouter(prefix="/x", tags=["x"])`; `backend/app/main.py` importa e inclui todos explicitamente.
- Frontend: páginas/componentes com `export default`; utilitários com exports nomeados; sem barrels, salvo repasses deliberados em `frontend/src/api.ts`.

**Direção de dependência:**
- `frontend/src/plataforma.ts` é folha (detecção de plataforma), sem dependências, para evitar ciclo com `api.ts`/`sessao.ts`/`nativo/cofre.ts`.
- Módulos nativos/plugins entram por `await import(...)` dinâmico para nunca avaliarem em testes node.
- `backend/app/segredos.py` e `backend/app/inicializacao.py` ficam entre `auth`/`db` e `main`; `main.py` não executa lógica de boot no import.

## Versioning, Dependencies & Release Hygiene

- Fonte única da versão: `VERSION` na raiz. Espelhos (`frontend/package.json`, Xcode `MARKETING_VERSION`, `frontend/src-tauri/Cargo.toml`, `Cargo.lock`, `CHANGELOG.md`) são conferidos por `backend/tests/test_versao.py` e `test_release_versao.py`. Só mude a versão com `scripts/versao.sh` (`patch|minor|major|X.Y.Z|sincronizar`); ele não comita nem cria tag.
- Dependências Python: `backend/requirements.txt`/`requirements-dev.txt` com faixas mínimas; `requirements.lock`/`requirements-dev.lock` com hash (`uv pip compile --universal --python-version 3.12 --generate-hashes`). O job `backend` falha se o lock estiver defasado e instala com `pip install --require-hashes`. Pin exato quando a versão importa (`ruff==0.17.7`).
- npm: `npm ci --ignore-scripts`; `frontend/.npmrc` define `min-release-age=7`.
- Dependabot semanal agrupado (`.github/dependabot.yml`: github-actions, cargo, npm, pip) com `cooldown` de 7 dias e `ignore` justificado para pins exatos; PR de pip exige regenerar os dois locks. A trava estática é `backend/tests/test_cadeia_release.py`.
- GitHub Actions são fixadas por SHA de commit com comentário de versão (`uses: actions/checkout@<sha> # v4`); mantenha o padrão (`dtolnay/rust-toolchain` usa `# stable` e o mesmo SHA em `release.yml` e `testes.yml`).
- A chave de assinatura do updater (`TAURI_SIGNING_PRIVATE_KEY`) só pode estar no escopo do passo `tauri build` em `.github/workflows/release.yml` (guard em `test_cadeia_release.py`).

## Commit Messages

Conventional Commits em pt-BR com escopo e número do PR: `fix(auth): reemite a sessão do aparelho atual ao trocar/desativar o 2FA (#104)`, `feat(front): ...`, `ci: ...`, `docs: ...`, `docs(phase-6): ...`, `fix(seguranca): ...`, `fix(db): ...`, `fix(tauri): ...`, `fix(desktop): ...`.

---

*Convention analysis: 2026-12-22*
