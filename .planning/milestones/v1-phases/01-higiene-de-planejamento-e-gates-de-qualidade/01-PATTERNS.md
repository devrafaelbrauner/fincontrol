# Phase 1: Higiene de Planejamento e Gates de Qualidade - Pattern Map

**Mapped:** 2026-12-19
**Files analyzed:** 36 (6 novos, 30 modificados/removidos; `pipeline/` = 1 remoção em bloco de 7 arquivos)
**Analogs found:** 33 / 36 (3 sem analog: `ruff.toml`, `eslint.config.js`, e a seção de lint de `package.json` são arquivos de config de ferramenta inéditos no repo; os pontos de apoio estão em "No Analog Found")

Convenções que valem para tudo (de `AGENTS.md` + `01-RESEARCH.md`): comentários em pt-BR explicando o **porquê**; commits `tipo(escopo): descrição em pt-BR` (ex.: `docs(01): pesquisa da fase 1 …`, `ci: cadeia de suprimentos (…)`); `# noqa: <código>` sempre específico; sem `console.log`, sem `TODO/FIXME`. Todos os analogs abaixo foram verificados como **tracked** (`git ls-files`); nenhum é espelho gitignored.

Bloco de trabalho (3 planos recomendados pela pesquisa): **A** docs/pipeline (PLAN-01, PLAN-02), **B** backend (DEBT-05 backend + DEBT-06), **C** frontend (DEBT-05 frontend). B e C editam `.github/workflows/testes.yml` — um só plano deve ser dono do arquivo, ou rodar em sequência.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `TAREFAS_PENDENTES.md` (L261–291) | doc (checklist) | transform (git log → markdown) | o próprio bloco "onda 1" L262–270 (`[x] … (mesclado, <sha>)`) | exact |
| `MELHORIAS.md` (L223, L248, L275, L279; nota em L29) | doc (backlog) | transform | linhas `[x]` da própria seção "Onda de correções 2026-12" (L250 `[x] **429 em português** (PR #101; …)`) | exact |
| `CHANGELOG.md` (L18–19, L86) | doc (changelog) | transform | itens `(PR #NN)` da própria seção `[Não lançado]` | role-match |
| `PLANO.md` (topo, L18, L166) | doc (plano histórico) | transform | cabeçalho L1–5 (`*Refinado em …*`) | role-match |
| `pipeline/` (7 arquivos; `git rm -r`) | doc/estado de agente | — (remoção) | `docs/runs/onda-1-2026-12/` (destino alternativo `git mv`) | role-match |
| `.planning/codebase/STRUCTURE.md` (L68, L123–124) | doc de mapa | transform | linhas vizinhas da árvore/lista | exact |
| `.planning/codebase/ARCHITECTURE.md` (L282) | doc de mapa | transform | linhas vizinhas | exact |
| `.planning/codebase/CONCERNS.md` (L52–58) | doc de mapa | transform | bloco vizinho (`**Docs de planejamento defasadas…**`) | exact |
| `deploy/README.md` (L11; "Python 3.11+" e "Node ≥ …") | doc de deploy | transform | linha 11 atual | exact |
| `backend/ruff.toml` (novo) | config | — | **nenhum** (não há `pyproject.toml`/`ruff.toml`); apoio: `# noqa:` existentes | no analog |
| `backend/requirements-dev.txt` | config (deps) | — | próprio arquivo (`pytest>=8.0`) | exact |
| `backend/requirements-dev.lock` | config (lock gerado) | batch (uv compile) | próprio arquivo (cabeçalho L1–9 + blocos `# via`) | exact |
| `backend/app/main.py` (L11, L103, L132, L149) | API/app wiring | request-response | o próprio topo (L11 `from fastapi.responses import FileResponse`) | exact |
| `backend/app/routers/contas_bancarias.py` (L22) | router | CRUD | n/a (remoção de import) | exact |
| `backend/tests/test_versao.py` (L23) | test | — | n/a (remoção de import) | exact |
| `backend/tests/test_contas_estrutura.py` (L289, L344) | test | — | n/a | exact |
| `backend/tests/test_regras_api.py` (L85) | test | — | n/a | exact |
| `backend/tests/test_contas_bancarias.py` (L58) | test | — | n/a | exact |
| `backend/tests/test_webauthn.py` (L68–70, helper `_der_para_raw`) | test | — | n/a (remoção de helper morto) | exact |
| `.github/workflows/testes.yml` (+1 passo por job) | CI config | batch | passos `pytest` / `tsc` / `vitest` do próprio arquivo | exact |
| `frontend/eslint.config.js` (novo) | config | — | **nenhum**; apoio: `eslint-disable-next-line` existentes (3) | no analog |
| `frontend/package.json` (script `lint`, 5 devDeps, `engines.node`) | config | — | próprio arquivo (`scripts`, `devDependencies`) | exact |
| `frontend/package-lock.json` | config (lock) | batch (`npm install`) | próprio arquivo | exact |
| `frontend/src/components/graficos.tsx` (L190/L204) | component | transform (render) | `AreaChart` L241–244 (hooks antes de qualquer return) | exact |
| `frontend/src/components/graficos.test.tsx` (novo, opcional) | test | request-response (render) | `frontend/src/components/Modal.test.tsx` | role-match |
| `frontend/src/pages/Importar.tsx` (L446, L543) | page | transform | n/a (correções pontuais) | exact |
| `frontend/src/pages/Analises.tsx` (L178) | page | CRUD (load) | `Recursos.tsx:248` / `Bloqueio.tsx:31` (disable com comentário) | exact |
| `frontend/src/pages/Calendario.tsx` (L33) | page | CRUD (load) | idem | exact |
| `frontend/src/pages/Compromissos.tsx` (L125) | page | CRUD (load) | idem | exact |
| `frontend/src/pages/Dashboard.tsx` (L183) | page | CRUD (load) | idem | exact |
| `frontend/src/pages/Recursos.tsx` (L200) | page | CRUD (load) | idem | exact |
| `frontend/src/pages/Login.tsx` (L132) | page | request-response | idem (`[local]` ou disable) | role-match |
| `AGENTS.md` (linhas sobre lint/Python 3.11+/Node) | doc | transform | próprio arquivo | exact |

## Pattern Assignments

### `TAREFAS_PENDENTES.md` (doc, transform) — PLAN-01

**Analog:** o bloco "onda 1" do mesmo arquivo, L261–270. O formato de item mesclado já está definido; copie-o literalmente.

**Formato de item mesclado** (L263–270):
```markdown
- [x] **#87** (mesclado, 044ca39) `fix(deps)` react-router-dom 7.18.5.
- [x] **#91** (mesclado, 0e1fb6b) `ci` workflow `Testes` + guarda do `release.yml`.
- [x] **#94** (mesclado, ce67448) `fix(tauri)` Job Object obrigatório (decisão em aberto).
```
**Formato de item draft (fica `[ ]`)** (L271–273): `- [ ] **#97** (draft) \`feat(backend)\` backup em zip: …` — acrescentar "fora da `main`; branch `origin/nx/backend-backup-zip`".

**Mapa a aplicar** (conferido na pesquisa): #98→`19fa490`, #99→`e800ac2`, #100→`bc8a3ca`, #101→`63534b1`, #102→`46967c6`, #103→`9991d4e`, #104→`f91d2db`. Itens atuais L283–288 (`- [ ] **#99** \`feat(front)\` aviso antes de "Sair" …`) viram `- [x] **#99** (mesclado, e800ac2) \`feat(front)\` …`. Mantenha a nota de #103 ("Ordem de publicação: apps primeiro, VPS depois" — é ordem de publicação, ainda vale).

**Texto a corrigir:** L261 (`Ordem de merge (feita até o #94; ficam o #98 e os drafts)`) e L281 (`**Nenhum foi mesclado**: … estes aguardam "pode mesclar o #N"`) → "Mesclados na `main` (2026-12-01)". L289–290 duplicam #97/#96/#92 (já em L271–273): consolidar numa única ocorrência, mantendo a informação nova de L289 (4 rodadas appsec, sem ALTO aberto).

**Verificação (copiar do RESEARCH):**
```bash
for n in 99 100 101 102 103 104; do git log main -E --grep="\(#$n\)$" --format="#$n %h" | head -1; done   # 6 linhas
for n in 92 96 97; do git log main -E --grep="\(#$n\)$" --format="#$n %h" | head -1; done                 # nenhuma saída
grep -nE '^\- \[ \] \*\*#(99|100|101|102|103|104)\*\*' TAREFAS_PENDENTES.md                                # nenhuma saída
```
Use `(#N)$`, não `#N` (os commits #98/#105 citam "#92 … #97" e dariam falso positivo).

---

### `MELHORIAS.md` (doc, transform) — PLAN-01

**Analog:** itens `[x]` já existentes na seção "Onda de correções 2026-12" (L248+):
```markdown
- [x] **429 em português** (PR #101; o `Retry-After` é a janela inteira, não o tempo restante). — …
- [~] **Claims do JWT** exigidas no refresh … (PR #103). Faltam, …
```
Use `[x]` (feito), `[~]` (parcial, convenção já usada), `[ ]` (aberto), sempre com `(PR #N)` no fim.

**Edições:** L223 (`returntocorp/semgrep-action@v1 roda o semgrep 1.36.0; trocar pela CLI atual (dono: devops)`) → marcar o sub-item como feito no #100 (`security.yml` usa `pipx install 'semgrep==1.187.0'`; gitleaks 8.24.3 e actions em Node 20 continuam abertos — **não** fechar). L248 (título `PRs #87–#97`) e L279 (`Onda 3 (PRs #99–#104): o que ficou`): acrescentar que #87–#95 e #98–#104 estão mesclados e #92/#96/#97 são drafts fora do código. L275: remover só o trecho "aviso antes do 'Sair' quando há escritas pendentes" (entregue no #99); o resto do item segue aberto. L29 (`CI conferir tag × versão`): **não fechar** (SEC-11, Fase 6); só uma nota apontando para o job `guarda` do `release.yml`. Os itens L280–285 são pendências novas: permanecem abertos.

---

### `CHANGELOG.md` (doc, transform) — PLAN-01 (decisão A4 do planner)

**Analog:** formato `(PR #N)` de `[Não lançado]` (L14–22, L84–88). As linhas L18–19 e L86 descrevem como entregues o backup em zip (#97, `draft`) e o Android S3a (#96, "**não compilado**") — código que não está na `main`. Mover para uma nota "drafts não mesclados" ou remover até o merge. Itens de #99–#104 (L14–17, L84, L87) **ficam** (estão na `main`).

---

### `PLANO.md` (doc, transform) — PLAN-02

**Analog:** cabeçalho em itálico, L1–5:
```markdown
# Plano de Desenvolvimento — FinControl (v2, refinado)
App pessoal de finanças (single-user) — …
*Refinado em 24/07/2026 a partir do plano v1. Mudanças principais: …*
```
**Ação:** acrescentar abaixo do cabeçalho uma linha no mesmo estilo itálico: `*Status: Fases 0–4 entregues até a 1.2.1; este documento é o plano original — o estado atual está em `CHANGELOG.md`, `TAREFAS_PENDENTES.md` e `MELHORIAS.md`.*` Trocar `~/projects/fincontrol/` por "raiz do repositório (monorepo `backend/` + `frontend/`)" em **L18** (tabela: `| Local do projeto | \`~/projects/fincontrol/\` (monorepo: …) | Ao lado dos seus outros projetos |`) e **L166** (`2. Gerar o esqueleto do projeto em \`~/projects/fincontrol/\` (Fase 0)`). Não reescrever o conteúdo (é histórico); as âncoras `§2`/`§5` citadas pelo `README.md` não mudam. `PLANO.md` **não** menciona `pipeline/` (verificado).

---

### `pipeline/` (remoção) — PLAN-02

**Ação recomendada:** `git rm -r pipeline/` (default da pesquisa; A3 — dono pode preferir arquivar).
**Alternativa:** `git mv pipeline docs/runs/pos-1.2.1-pipeline`, mesma convenção de arquivo do repo (`docs/runs/android-local/`, `docs/runs/onda-1-2026-12/DECISIONS.md`, ambos tracked).
**Referências a limpar** (só no `.planning/`; nenhuma em código/CI/script — `AGENTS.md:71` é a palavra "pipeline" do `npm run build`):
- `.planning/codebase/STRUCTURE.md:68`: `├── pipeline/                   # Agent-pipeline specs/state (SPEC, TASKS, ARCHITECTURE, gates.json)` → apagar a linha; L123–124 (`**\`pipeline/\` and \`docs/runs/\`:** Purpose: process documents for the agent pipeline …`) → reduzir a `**\`docs/runs/\`:**`.
- `.planning/codebase/ARCHITECTURE.md:282`: `…; the \`pipeline/\` directory holds agent-pipeline specs (…), not application code.` → remover a oração final.
- `.planning/codebase/CONCERNS.md:52–58`: bloco `**Docs de planejamento defasadas em relação ao git:**` → marcar como resolvido (padrão: acrescentar `Resolvido na Fase 1 (…)` ou remover, conforme convenção do arquivo).
- `PROJECT.md:35` vira `[x]` na transição de fase (rotina do `/gsd-transition`), não no plano.
**Prova:** `test ! -e pipeline && ! grep -rIn "pipeline/" PLANO.md README.md AGENTS.md CHANGELOG.md docs .github deploy scripts`.

---

### `backend/ruff.toml` (config) — NOVO, DEBT-05/DEBT-06

**Analog:** nenhum config de linter existe (sem `pyproject.toml`, sem `ruff.toml`). Use o Pattern 1 da pesquisa verbatim e apoie-se nos `# noqa:` já presentes, que provam que o código foi escrito para ruff com códigos específicos:
```python
# backend/app/desktop.py:150
setattr(sys, nome, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
# backend/app/routers/anexos.py:131,134
os.startfile(caminho)  # type: ignore[attr-defined]  # noqa: S606
subprocess.Popen(  # noqa: S603
# backend/tests/conftest.py:16-21 — a ordem de import é deliberada (env antes de `import app.main`)
import pytest  # noqa: E402
from app.main import app  # noqa: E402
```
(`SIM115/S603/S606` não estão em `select = ["E4","E7","E9","F"]`: ficam como `noqa` inertes; `RUF100` não está selecionada, então não geram achado.)

**Conteúdo prescrito** (ruff 0.17.7; validar com `ruff check . --show-settings`):
```toml
target-version = "py312"   # lembretes.py:453 já usa f-string PEP 701; CI e locks são 3.12
line-length = 120          # informativo: E501 não está selecionada

[lint]
select = ["E4", "E7", "E9", "F"]
ignore = ["E741", "E731"]
extend-select = ["PLC0415"]   # DEBT-06
[lint.per-file-ignores]
"!app/main.py" = ["PLC0415"]
```
**Não** selecionar `I` (isort): reordena `tests/conftest.py`, cuja ordem é carregada de propósito. **Não** ligar `ruff format`. Sem `ruff.toml`, `ruff check` dá 180 achados (defaults do 0.17).

---

### `backend/requirements-dev.txt` + `backend/requirements-dev.lock` (config, batch)

**Analog:** os próprios arquivos.

`requirements-dev.txt` atual (L1–8):
```text
# Dependências só de desenvolvimento/teste — não instalar em produção.
#   .venv/bin/pip install -r requirements-dev.txt
# …
-r requirements.txt
pytest>=8.0
```
→ acrescentar `ruff>=0.17` depois de `pytest>=8.0`. **Não** tocar `requirements.txt`/`requirements.lock` (ruff não vai para a VPS).

**Regeneração do lock** (cabeçalho do próprio lock, L1–8, e do `testes.yml`):
```bash
cd backend
uv pip compile --universal --python-version 3.12 --generate-hashes requirements-dev.txt -o requirements-dev.lock
```
O uv **sobrescreve o cabeçalho**: restaurar as 7–8 linhas de comentário originais (`# Lock com hashes de requirements-dev.txt …` até `# Não vale para requirements-android.txt …`) mantendo logo abaixo `# This file was autogenerated by uv via the following command:` / `#    uv pip compile …`. Diff esperado: só o bloco `ruff==0.17.x \ --hash=… # via -r requirements-dev.txt`. Use o uv da CI (0.13.10: `uvx --from 'uv==0.13.10' uv pip compile …`) para o guarda "Locks em dia" não divergir. A CI compara `grep -v '^#'` dos dois, então só os comentários podem diferir.

Checkpoint: `ruff` aparece como SUS (`too-new`) no audit de pacotes → `checkpoint:human-verify` antes do `uv pip compile` (conferir versão 0.17.7 fixada).

---

### `backend/app/main.py` (app wiring, request-response) — DEBT-06

**Analog:** o próprio topo do arquivo; o import de `fastapi.responses` já existe em nível de módulo.

**Estado atual — topo** (L9–12):
```python
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers
from fastapi.responses import FileResponse
```
**Correção (L11):** `from fastapi.responses import FileResponse, JSONResponse`.

**Imports locais a apagar** (idênticos nos dois handlers):
```python
# L98–108 lifespan — o import de lembretes também sobe ao topo
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Sobe o agendador de lembretes junto com o app (e o encerra junto)."""
    from . import lembretes          # ← apagar (L103); `from . import lembretes` no topo

# L126–135 _limite_excedido
    from fastapi.responses import JSONResponse   # ← apagar (L132)
# L145–152 _conflito
    from fastapi.responses import JSONResponse   # ← apagar (L149)
```
`lembretes` no topo: junto aos imports relativos (L19–24, onde já estão `.auth`, `.db`, `.desktop_guard`, `.util`, `.versao`, `.routers`). `lembretes.py` só importa `.db` e `.util` (L17–25) — sem ciclo; os testes já o importam direto. Nenhum efeito em runtime nos 4 modos de execução (mudança mecânica; **não** reorganizar o resto de `main.py` — DEBT-01, Fase 4). O `from .webauthn_routes import router` (L335) está em nível de módulo sob `if not MODO_DES…`: não é achado de `PLC0415`? **Confirmar rodando** `ruff check app/main.py`; a pesquisa mediu só `main.py:103,132,149`.
**Guarda permanente:** a regra `PLC0415` em `ruff.toml` (não criar teste que leia o fonte — o projeto está removendo `inspect.getsource`, DEBT-02).

---

### Correções F-classe do backend (7 pontos) — DEBT-05

Todas pontuais; aplicar à mão (ou `--fix` só em F401/F541) e ler o diff. Nenhuma toca comportamento.

| Arquivo:linha | Regra | Estado atual → correção |
|---|---|---|
| `app/routers/contas_bancarias.py:22` | F401 | `from pydantic import BaseModel, Field, model_validator` → `from pydantic import BaseModel, model_validator` |
| `tests/test_versao.py:23` | F401 | `from app.versao import FALLBACK, VERSAO, ler_versao` → remover `ler_versao` |
| `tests/test_contas_estrutura.py:289` | F541 | `f"/api/entradas/99999"` (em `autenticado.patch(f"/api/entradas/99999", …)`) → tirar o `f` |
| `tests/test_regras_api.py:85` | F541 | `f"/api/regras/999999"` → tirar o `f` |
| `tests/test_contas_bancarias.py:58` | F841 | `conta = criar(autenticado, saldo_inicial_cents=100_000)` → `criar(autenticado, saldo_inicial_cents=100_000)` (manter a chamada: efeito colateral) |
| `tests/test_contas_estrutura.py:344` | F841 | `d = compra(autenticado, 400, "2026-07-02", conta=conta)  # abre AGOSTO` → `compra(...)` sem a variável |
| `tests/test_webauthn.py:~68–70` | F821 | apagar o helper inteiro: `def _der_para_raw(sig_der: bytes) -> bytes: r, s = decode_dss_signature(sig_der); …` (sem chamadores; `decode_dss_signature` não é importado) |

(Números de linha da pesquisa; `grep -n` para confirmar o exato antes de editar — alguns excertos acima mostram o contexto, não a linha exata do achado.) Comentários explicam o **porquê**: se mantiver um `# noqa`, sempre com código específico.

**Fix de Python 3.11→3.12 nos textos:** `deploy/README.md:11` e `AGENTS.md` dizem "Python 3.11+"; `lembretes.py:453` só compila em ≥3.12. Corrigir para "Python 3.12+" (1 linha) ou registrar em `MELHORIAS.md` (decisão do planner — Open Question 4).

---

### `.github/workflows/testes.yml` (CI, batch) — DEBT-05

**Analog:** os passos já existentes do mesmo arquivo. **Passos, não jobs** (o `security.yml` avisa que nomes de job são checks obrigatórios da proteção da `main` — "NÃO renomear"; novos passos entram sem tocar nisso).

**Padrão de passo nomeado com `run`** (job `backend`, L66–67; job `frontend`, L82–89):
```yaml
      - name: pytest
        run: python -m pytest tests -q
      …
      - run: npm ci --ignore-scripts

      - name: tsc
        run: npx tsc --noEmit

      - name: vitest
        run: npx vitest run
```
**Inserções:**
```yaml
      # job backend — depois de `- run: pip install --require-hashes -r requirements-dev.lock`, antes de `pytest`
      - name: ruff
        run: ruff check . --output-format=github

      # job frontend — entre `npm ci --ignore-scripts` e `tsc`
      - name: eslint
        run: npm run lint
```
O job herda `defaults.run.working-directory` (`backend` / `frontend`), então `ruff check .` e `npm run lint` rodam na pasta certa. Comentários no YAML em pt-BR explicando o porquê (padrão do arquivo, ex. o bloco antes de "Locks em dia"). **Ações permanecem fixadas por SHA** (nenhuma action nova é adicionada). O workflow tem só `contents: read` e nenhum secret — não ampliar `permissions`.
Verificação: `grep -nE "ruff check|npm run lint" .github/workflows/testes.yml` → 2 linhas. Prova de verde só na 1ª execução do Actions (human verify de fim de fase).

---

### `frontend/eslint.config.js` (config) — NOVO, DEBT-05

**Analog:** nenhum config de ESLint existe, mas o código já foi escrito contra `react-hooks/exhaustive-deps`: há 3 `eslint-disable-next-line` com o formato a manter.
```tsx
// frontend/src/components/Bloqueio.tsx:27-32
  useEffect(() => {
    montado.current = true;
    tentar();
    return () => { montado.current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
// frontend/src/components/BuscaGlobal.tsx:197
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aberto, q, de, ate, min, max, recarga]);
// frontend/src/pages/Recursos.tsx:248  (idem)
```
**Conteúdo prescrito:** o Pattern 2 da pesquisa verbatim (flat config; `package.json` já é `"type": "module"`, então `.js` ESM funciona). Pontos obrigatórios:
- `ignores: ["dist/**", "dev-dist/**", "src-tauri/**", "android/**", "ios/**"]`.
- **Só** `react-hooks/rules-of-hooks: "error"` e `react-hooks/exhaustive-deps: "warn"`. **Não** usar `reactHooks.configs.recommended` (v7 traz regras do React Compiler: 15× `set-state-in-effect`, 1× `preserve-manual-memoization`).
- `"preserve-caught-error": "off"` (tsconfig `lib: ES2020`, `ErrorOptions` é ES2022).
- `@typescript-eslint/no-unused-vars` com `argsIgnorePattern/varsIgnorePattern/caughtErrorsIgnorePattern: "^_"` (cobre `Login.test.tsx:15 _opcoes`).
- `scripts/**/*.mjs` com `globals.node`.
- `src/sw.ts` (fora do `tsc`: `exclude` em `tsconfig.json`) passa sem tratamento especial.

---

### `frontend/package.json` (config) — DEBT-05

**Analog:** o próprio arquivo.
**Scripts** (padrão atual: nomes curtos, `vitest run` como `test`):
```json
"scripts": {
  "dev": "vite",
  "build": "tsc --noEmit && vite build",
  "test": "vitest run",
  …
  "lint": "eslint . --max-warnings 0"
}
```
**`engines`** — hoje `"node": "^20.19.0 || >=22.12.0"` → `"^20.19.0 || ^22.13.0 || >=24"` (ESLint 10 exige `^20.19.0 || ^22.13.0 || >=24`; com `engine-strict=true` do `.npmrc` um Node 22.12.x falharia no `npm ci`). **Efeito colateral na VPS:** `deploy/deploy.sh:67` roda `npm ci --no-audit --no-fund --include=dev` lá → conferir `node --version` da VPS (A2/Open Question 1) com `checkpoint:human-verify`, ou escolher ESLint 9 para não elevar o piso. Atualizar também `deploy/README.md:10–11` (`**Node ≥ 20.19 ou ≥ 22.12**` → ver nova engine).
**devDependencies** (ordem alfabética, estilo `^`; a pesquisa prescreve pin exato): `eslint` 10.16.0, `@eslint/js` 10.0.1, `typescript-eslint` 8.75.0, `eslint-plugin-react-hooks` 7.1.1, `globals` 17.14.0. Instalação: `npm install -D --ignore-scripts <pkg@ver…>` (versões ≥ 7 dias por causa de `min-release-age=7` do `frontend/.npmrc`; typescript-eslint 8.76.0 é barrada). Regerar `package-lock.json` com o npm do projeto (lockfileVersion 3). `eslint`, `typescript-eslint`, `globals` aparecem SUS (`too-new`) → `checkpoint:human-verify` antes do `npm install` (`npm view <pkg>@<ver> scripts.postinstall` vazio).

---

### `frontend/src/components/graficos.tsx` (component, render) — hooks fora de ordem (bug real)

**Analog (o padrão correto, no mesmo arquivo)** — `AreaChart`, L241–244:
```tsx
export function AreaChart({ dados, modo = "area" }: { … }) {
  const [hover, setHover] = useState<number | null>(null);
  const { ref, largura } = useLargura();
  // Todos os hooks antes de qualquer return: o `useId` ficava DEPOIS da saída
  // por "poucos dados", então uma série que cruzasse esse limiar mudava a
  // ordem dos hooks entre renders — erro do React esperando para acontecer.
  const idFill = useId();
```
**Bug a corrigir — `Sparkline`** (L188–204): `if (valores.length < 2) return <svg … />;` (L190) vem **antes** de `const id = useId();` (L204). Mover `const id = useId();` para o topo da função, antes do `return` antecipado, e repetir o comentário curto no mesmo estilo (por quê, pt-BR). Regra que pega: `react-hooks/rules-of-hooks` (erro).

---

### `frontend/src/components/graficos.test.tsx` (test, render) — NOVO, opcional

**Atenção:** `graficos.test.ts` (sem `x`) **já existe** (testa `corDaCategoria`, `resolverCores`, `ticksBonitos`, `dobrarEmOutros` — funções puras, sem JSX). Um teste que renderiza `Sparkline` precisa de JSX e jsdom → arquivo novo `graficos.test.tsx` (não editar o `.ts`).

**Analog:** `frontend/src/components/Modal.test.tsx` (L1–30):
```tsx
// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import Modal from "./Modal";

afterEach(cleanup);

/** Reproduz o uso real: aoFechar é uma arrow recriada a cada render do pai. */
function Pai() { … }

describe("Modal", () => {
  it("foca o input ao abrir, …", () => {
    const { getByLabelText } = render(<Pai />);
    …
```
**Padrão a copiar:** `// @vitest-environment jsdom` na 1ª linha; `afterEach(cleanup)`; `render` + `rerender`; nome do `it` em pt-BR descrevendo a regressão ("regressão: hooks mudam de ordem quando a série cruza 2 pontos"). Teste: `const { rerender } = render(<Sparkline valores={[1]} />); expect(() => rerender(<Sparkline valores={[1, 2, 3]} />)).not.toThrow();` — o React lança "Rendered more hooks…" sem a correção [ASSUMED A5]. Não é um "bare not-throw" vazio: ele trava um bug real medido pelo gate. Se o planner julgar redundante com o gate, descartar (opcional).

---

### `frontend/src/pages/*.tsx` — avisos `exhaustive-deps` (6 pontos) e erros menores

**Analog:** convenção dos 3 `eslint-disable-next-line` existentes (acima). A pesquisa pede disable **com o motivo** na linha acima, em pt-BR.

**Padrão comum** (5 páginas — `versao` vem de `useAtualizacao` e entra no `useCallback` só como gatilho de recarga, não é lido no corpo):
```tsx
// Dashboard.tsx:178-185 (e Analises.tsx:172-180, Recursos.tsx:196-202 são idênticos no formato)
    } finally {
      if (id === requisicao.current) setCarregando(false);
    }
  }, [competencia, versao]);

  useEffect(() => { carregar(); }, [carregar]);
```
`Calendario.tsx:28–35`:
```tsx
    api<Lancamento[]>(`/contas-fixas/lancamentos/${mes}`)
      .then(setLancamentos)
      …
  }, [mes, versao]);

  useEffect(carregar, [carregar]);
```
`Compromissos.tsx:120–127`: `}, [verArquivados, versao]);` + `useEffect(() => { carregar(); }, [carregar]);`.
**Correção (padrão idêntico nas 5):** inserir imediatamente acima da linha `}, [..., versao]);` do `useCallback`:
```tsx
    // `versao` só serve de gatilho para recarregar (vem de useAtualizacao); o corpo não a lê.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [competencia, versao]);
```
Pontos: `Analises.tsx:178`, `Calendario.tsx:33`, `Compromissos.tsx:125`, `Dashboard.tsx:183`, `Recursos.tsx:200`. **Alternativa por arquivo:** nada impede incluir a dep real se for de fato lida, mas a pesquisa confirma que é gatilho puro. Use sempre o formato do analog (`// eslint-disable-next-line react-hooks/exhaustive-deps` + motivo), nunca um `eslint-disable` de arquivo.

**`Login.tsx:125–132`:** `useEffect(() => { … if (tem !== false && !local) temPasskey()…; else setComPasskey(false); }); }, []);` usa `local`; como `const local = isBackendLocal()` é constante por montagem, trocar `[]` → `[local]` (sem disable) ou disable com motivo. Preferir `[local]`.

**`Importar.tsx:446`** (×2 `no-useless-escape`): `const RE_DATA_PREVIEW = /^\d{4}-\d{2}-\d{2}$|^\d{1,2}[/\-]\d{1,2}[/\-]\d{4}$/;` → `[/-]` nas duas classes (mesma semântica; o comentário imediatamente acima documenta que a regex só decide a UI).
**`Importar.tsx:543`** (`no-unused-vars`): `colunasCabecalho.map((c, i) => [c, c] as [string, string])` → `(c) =>` (o `i` do ramo `Array.from` ao lado é usado; só este não é).

**Não tocar** os 3 disables já existentes (`Bloqueio.tsx:31`, `BuscaGlobal.tsx:197`, `Recursos.tsx:248`): continuam válidos.

---

### `AGENTS.md` / `deploy/README.md` (docs)

**Analog:** linhas existentes. `AGENTS.md` (seção Linting/typing) é a fonte da regra de `# noqa` específico — atualizar a menção de lint para dizer que `ruff check` e `npm run lint` rodam em `testes.yml`, e "Python 3.11+" → "3.12+". `deploy/README.md:10–11` (`Python 3.11+, **Node ≥ 20.19 ou ≥ 22.12** (exigência do Vite 7 — …)`) → atualizar piso de Node conforme decisão sobre ESLint 10 (Pitfall 3) e o texto sobre Vite/ESLint.

## Shared Patterns

### Lint com config explícita (nunca defaults)
**Source:** `backend/ruff.toml` (novo) e `frontend/eslint.config.js` (novo)
**Apply to:** todo plano que liga um gate. Cada regra extra vira refactor sem relação com o marco; sem `select` explícito o ruff 0.17 dispara 180 achados, e `reactHooks.configs.recommended` (v7) dispara +17 erros no padrão `useEffect(carregar, …)` do projeto.

### Suprimir com motivo e código específico
**Source:** `backend/app/desktop.py:150` (`# noqa: SIM115`), `backend/tests/conftest.py:16-21` (`# noqa: E402`), `frontend/src/components/Bloqueio.tsx:31` (`// eslint-disable-next-line react-hooks/exhaustive-deps`)
**Apply to:** toda supressão nova — sempre o código da regra, uma linha, com comentário pt-BR de **por quê**; nunca `# noqa` solto nem `eslint-disable` de arquivo inteiro.

### Cadeia de suprimentos de dependências
**Source:** `.github/workflows/testes.yml` (passo "Locks em dia…", `pip install --require-hashes`, `npm ci --ignore-scripts`), `frontend/.npmrc` (`engine-strict`, `min-release-age=7`)
**Apply to:** `requirements-dev.txt`/`.lock` e `package.json`/`package-lock.json`. Versões fixadas com idade ≥ 7 dias; lock Python com hash gerado pelo uv 0.13.10; `--ignore-scripts` em instalações; nenhuma action nova (e qualquer nova seria por SHA com versão em comentário).

### Edições mecânicas, mínimas em `backend/app/`
**Source:** restrição travada do PROJECT.md (4 caminhos de execução do backend; a CI não cobre desktop/Android)
**Apply to:** `main.py`, `contas_bancarias.py`. Diff mínimo; só imports; sem reorganizar; rodar `python -m pytest tests -q` (CI usa 3.12; o dev local tem 3.14/3.15 — `uv python install 3.12` se for rodar pytest).

### Reconciliação docs × `git log`
**Source:** `git log main -E --grep="\(#N\)$"` (squash-merge grava `(#N)` no fim do assunto)
**Apply to:** `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `CHANGELOG.md`. Marcar `[x]` só com SHA conferido; #92/#96/#97 permanecem `[ ]`/draft e **não** entram como entregues.

### Teste de regressão no estilo do projeto
**Source:** `frontend/src/components/Modal.test.tsx` (comentário `// @vitest-environment jsdom`, `afterEach(cleanup)`, nome do `it` descrevendo a regressão em pt-BR)
**Apply to:** qualquer teste novo de componente. Testes de backend: comentário de docstring de módulo explicando o nível do teste (ex.: `tests/test_webauthn.py` L1–8).

## No Analog Found

Files with no close match (planner should use RESEARCH.md patterns instead):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `backend/ruff.toml` | config | — | Nenhum config de linter/formatter no repo (sem `pyproject.toml`); usar o Pattern 1 da pesquisa |
| `frontend/eslint.config.js` | config | — | Nenhum config de ESLint; usar o Pattern 2 da pesquisa (apoio: os 3 `eslint-disable` existentes) |
| `deploy/README.md` (texto sobre Node/Python) | doc | — | Edição de uma frase; depende da decisão A2 (Node da VPS) |

## Metadata

**Analog search scope:** raiz do repo (docs de planejamento), `.github/workflows/`, `backend/app/`, `backend/tests/`, `backend/requirements-dev.*`, `frontend/src/{components,pages}`, `frontend/package.json`, `.planning/codebase/`, `deploy/`
**Files scanned:** ~45 (leituras diretas + `git ls-files`; todos os paths citados são tracked)
**Pattern extraction date:** 2026-12-19

**Pontos de atenção para o planner**
1. `graficos.test.ts` já existe; o teste novo do `Sparkline` é `graficos.test.tsx` (JSX + jsdom).
2. `testes.yml` é compartilhado entre os planos B e C: um dono ou ordem sequencial.
3. `.planning/PROJECT.md:35` e `REQUIREMENTS.md`/`ROADMAP.md` só mudam na transição de fase.
4. Os números de linha das correções F-classe e de `pages/*.tsx` vêm da pesquisa; confirmar com `ruff check .` / `npm run lint` antes de editar (as linhas podem deslocar após os primeiros edits).
5. Decisões abertas do dono: remover × arquivar `pipeline/` (A3), CHANGELOG #96/#97 (A4), ESLint 10 × 9 (A1/A2), "Python 3.11+" → "3.12+".
