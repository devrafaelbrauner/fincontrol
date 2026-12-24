# Phase 1: Higiene de Planejamento e Gates de Qualidade - Research

**Researched:** 2026-12-19
**Domain:** reconciliação de docs de planejamento com o `git log`, remoção/arquivamento de `pipeline/`, e gates de lint na CI (ruff no backend FastAPI, ESLint no frontend React/TS)
**Confidence:** HIGH (baselines de lint medidos nesta sessão com as versões que serão fixadas; mapa PR→commit conferido contra o `git log`). Pontos MEDIUM/LOW estão marcados `[ASSUMED]` e listados no Assumptions Log.

<user_constraints>
## User Constraints (from CONTEXT.md)

Não existe `CONTEXT.md` para esta fase: o dono escolheu seguir sem `/gsd-discuss-phase`. Não há decisões travadas, áreas de discrição nem ideias adiadas formais. Valem como restrições (copiadas de `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md` e do contexto do orquestrador):

### Locked Decisions
- Marco "Endurecimento": **sem features novas**; só itens de `CONCERNS.md`/`MELHORIAS.md`.
- Preservar os **quatro caminhos de execução do backend** (VPS, desktop sidecar, Android embutido, Capacitor remoto). A CI não cobre desktop/Android, então qualquer mudança em `backend/app/` precisa ser mínima e mecânica.
- Migrations só aditivas (esta fase não toca migrations).
- Docs em português onde os docs do projeto são em português; identificadores, comentários e commits em pt-BR (Conventional Commits com escopo).
- Fora do escopo: backup em zip (PR #97), CSP estrita do Tauri (PR #92) e Android S3a (PR #96) — são drafts e **não** entram.

### Claude's Discretion
- Escolha e configuração do linter do frontend (ESLint × Biome), conjunto de regras do ruff, e remover × arquivar `pipeline/`. As recomendações abaixo são prescritivas.

### Deferred Ideas (OUT OF SCOPE)
- Formatador automático (`ruff format`, Prettier): 75 de 81 arquivos Python seriam reescritos (ver Pitfall 6). Fica fora; o requisito DEBT-05 pede lint, não formatação.
- Dependabot (SEC-09), `--locked`/tag×versão (SEC-11), reorganização de `app.main` (DEBT-01, Fase 4).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PLAN-01 | Checkboxes de `TAREFAS_PENDENTES.md` e `MELHORIAS.md` refletem a `main` (#99–#104 feitos; #92, #96, #97 drafts fora do código) | Tabela PR→SHA conferida no `git log`; lista exata de linhas a editar (seção "PLAN-01") |
| PLAN-02 | `pipeline/` arquivado/removido sem deixar referências quebradas em `PLANO.md` | Inventário de referências a `pipeline/` (nenhuma no código/CI/scripts); recomendação `git rm`; ajuste do `~/projects/fincontrol/` em `PLANO.md` |
| DEBT-05 | `ruff` (backend) e linter do frontend rodam em `testes.yml` e passam | Config e baseline medidos: ruff 7 achados, ESLint 4 erros + 6 avisos; trechos de YAML, lock com hash, pitfalls de versão/engines |
| DEBT-06 | `main.py` sem imports duplicados dentro de handlers | `JSONResponse` em `main.py:132` e `:149`; guarda permanente via ruff `PLC0415` só em `app/main.py` |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Não há `./CLAUDE.md` nem `./.claude/CLAUDE.md` [VERIFIED: `ls` na raiz]. As diretivas vivem em `AGENTS.md` (gerado do mapa do código) e `.planning/PROJECT.md`; tratá-las com a mesma autoridade:

- `# noqa: <código>` sempre específico, nunca `# noqa` solto (`AGENTS.md`, seção Linting/typing).
- Comentários explicam o **porquê**, em pt-BR; sem `console.log`; sem `TODO/FIXME` (pendência vive em `TAREFAS_PENDENTES.md`/`MELHORIAS.md`).
- GitHub Actions fixadas por **SHA de commit com a versão em comentário**; locks Python com hash (`uv pip compile --universal --python-version 3.12 --generate-hashes`), instalados com `--require-hashes`; a CI **falha se o lock estiver defasado**.
- `frontend/.npmrc`: `engine-strict=true` e `min-release-age=7` — versões novas (<7 dias) não resolvem no npm ≥ 11.10.
- Commits: `tipo(escopo): descrição em pt-BR (#PR)`.
- `PLANO.md`, `MELHORIAS.md`, `TAREFAS_PENDENTES.md` são os lugares oficiais de pendência.

## Summary

A fase é de baixo risco de produto e alto risco de "gate que nasce vermelho". Os três blocos são independentes: (1) reconciliar docs com o `git log`; (2) tirar `pipeline/` (diretório de estado de uma ferramenta de agentes, sem nenhuma referência de código/CI/script); (3) ligar ruff e ESLint na `testes.yml` **já passando**, o que exige configuração explícita e correção de um punhado de achados reais.

O achado mais importante: **o ruff 0.17 sem configuração liga ~600 regras por padrão** (medido: 180 achados no backend só com os defaults). Se o executor adicionar `ruff check` sem `ruff.toml`, o gate nasce com 180 erros e o "fix" natural vira refactor em massa. A configuração tem que ser explícita (`select = ["E4","E7","E9","F"]`) e fixa em `target-version = "py312"`. O mesmo vale no frontend: o `eslint-plugin-react-hooks@7` com a config `recommended` traz as regras do React Compiler (`set-state-in-effect`, `preserve-manual-memoization`) e dispara 17 erros no padrão `useEffect(carregar, …)` que o projeto usa em toda página; só `rules-of-hooks` e `exhaustive-deps` devem ficar ligadas.

Os gates já pagam o próprio custo: o ESLint achou um **bug real de ordem de hooks** (`useId()` depois de um `return` antecipado em `Sparkline`, `frontend/src/components/graficos.tsx:204`), e o ruff achou um helper de teste morto com `NameError` latente (`tests/test_webauthn.py:71`). Também revelou que `backend/app/lembretes.py:453` usa f-string aninhada com a mesma aspa (sintaxe do Python 3.12), enquanto `deploy/README.md` ainda diz "Python 3.11+".

**Primary recommendation:** três planos — (A) docs/pipeline (PLAN-01, PLAN-02), (B) backend: `backend/ruff.toml` + `ruff` em `requirements-dev.txt`/`.lock` + 7 correções + imports de `main.py` + passo `ruff check` no job `backend`, (C) frontend: ESLint 10 flat config lint-only + 10 correções + `npm run lint` + passo no job `frontend`. B e C editam o mesmo `testes.yml` em jobs diferentes: um plano só deve ser dono do arquivo, ou executar em sequência.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Reconciliar checkboxes com o `git log` | Docs de planejamento (raiz do repo) | — | Só markdown; fonte de verdade é o histórico da `main` |
| Remover/arquivar `pipeline/` | Docs/processo (raiz) | `.planning/codebase/*` (mapa referencia o diretório) | Não é código de runtime; nada o importa |
| Lint Python | CI (`testes.yml`, job `backend`) | `backend/ruff.toml`, `requirements-dev.lock` | Gate roda no mesmo job que o pytest, com a mesma instalação travada por hash |
| Lint TS/React | CI (`testes.yml`, job `frontend`) | `frontend/eslint.config.js`, `package.json` (script `lint`) | Roda antes do `tsc`/`vitest`; `npm ci` já existe no job |
| Guarda contra imports em handlers de `main.py` | Lint (regra `PLC0415` só em `app/main.py`) | — | Impede regressão sem um teste que leia o código-fonte (o projeto está removendo esse tipo de teste: DEBT-02) |
| Corrigir imports em `main.py` | API / Backend | — | Mudança mecânica, sem efeito em runtime nos 4 modos |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| ruff | 0.17.7 (pin via lock) | Lint Python (somente `check`) | Único linter já referenciado pelo código (`# noqa: E402/SIM115/S603/S606`); instala como wheel único, sem dependências |
| eslint | 10.16.0 | Lint TS/TSX | Os `eslint-disable-next-line react-hooks/exhaustive-deps` já existem em `Bloqueio.tsx:31`, `BuscaGlobal.tsx:197`, `Recursos.tsx:248` |
| @eslint/js | 10.0.1 | `js.configs.recommended` | Par oficial do ESLint 10 (peer `eslint ^10`) |
| typescript-eslint | 8.75.0 | Parser + `recommended` para TS | Peer `eslint ^8.57 \|\| ^9 \|\| ^10`, `typescript >=4.8.4 <6.1.0` (projeto: 5.9.3) |
| eslint-plugin-react-hooks | 7.1.1 | `rules-of-hooks` + `exhaustive-deps` | Peer inclui `eslint ^10` |
| globals | 17.14.0 | Globals `browser`/`node` | Exigido pela flat config |

[VERIFIED: npm registry — `npm view` nesta sessão; datas de publicação: eslint 10.16.0 = 2026-11-27, typescript-eslint 8.75.0 = 2026-12-07, eslint-plugin-react-hooks 7.1.1 = 2026-04-17, globals 17.14.0 = 2026-11-01, @eslint/js 10.0.1 = 2026-02-06; ruff 0.17.7 = 2026-12-10, PyPI]. As versões foram escolhidas **≥ 7 dias** de idade para respeitar o `min-release-age=7` do `.npmrc` (a 8.76.0 do typescript-eslint, de 2026-12-14, ainda seria barrada no npm ≥ 11.10). Instalação testada em diretório descartável com o `.npmrc` do projeto (`engine-strict=true`, `min-release-age=7`): 138 pacotes, sem erro.

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| uv | 0.13.10 (fixado na CI) | Regenerar `requirements-dev.lock` | Sempre que `requirements-dev.txt` mudar |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ESLint 10 | Biome 2.6.11 (lint only) | Medido: `recommended` dá 217 diagnósticos (125 erros, quase todos a11y/estilo: `useButtonType` ×90, `noAutofocus` ×15…) e não entende os `eslint-disable` existentes. Exigiria uma lista longa de regras desligadas. Descartado. |
| `ruff format --check` | — | 75/81 arquivos mudariam; descartado nesta fase (Deferred). |
| `ruff` via `pipx install` na CI | `requirements-dev.lock` | `pipx` como o `security.yml` faz com `pip-audit`/`semgrep` evita mexer no lock, mas o dev local não ganha a ferramenta com `pip install -r requirements-dev.txt`. Recomendado o lock: o diff do lock é só o bloco do `ruff` (verificado), e o `pip-audit` passa a cobri-lo. |
| ESLint 9 | — | Não elevaria o piso de Node (engines `^18.18 \|\| ^20.9 \|\| >=21.1`), mas a linha 9.x está fora de suporte [ASSUMED: política de suporte do ESLint, não conferida nesta sessão]. |

**Installation:**
```bash
# backend/requirements-dev.txt: acrescentar a linha  ruff>=0.17
cd backend
uv pip compile --universal --python-version 3.12 --generate-hashes requirements-dev.txt -o requirements-dev.lock
# restaurar o cabeçalho de comentários (linhas 1–7 do lock atual) — o uv o sobrescreve

# frontend
cd frontend
npm install -D --ignore-scripts eslint@10.16.0 @eslint/js@10.0.1 typescript-eslint@8.75.0 eslint-plugin-react-hooks@7.1.1 globals@17.14.0
```

**Version verification:** `npm view <pkg> version time` e `curl pypi.org/pypi/ruff/json` executados em 2026-12-19. O `package-lock.json` deve ser gerado com o npm do projeto; `lockfileVersion` atual é 3 [VERIFIED: `grep lockfileVersion frontend/package-lock.json`].

## Package Legitimacy Audit

Resultado de `gsd-tools query package-legitimacy check` (2026-12-19). O seam avalia a **versão mais recente** do registro; o `SUS` de todos os itens vem só do motivo `too-new` (a última publicação tem < ~14 dias), não de ausência de repositório, downloads ou `postinstall`.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| eslint | npm | latest 2026-12-11 (pacote de 2013) | 227M/sem | github.com/eslint/eslint | SUS (`too-new`) | Fixar 10.16.0 (22 dias); checkpoint `human-verify` antes de instalar |
| typescript-eslint | npm | latest 2026-12-14 | 129M/sem | github.com/typescript-eslint/typescript-eslint | SUS (`too-new`) | Fixar 8.75.0 (12 dias); checkpoint |
| globals | npm | latest 2026-12-01 | — | (sindresorhus) | SUS (`too-new`) | Fixar 17.14.0 (48 dias); checkpoint |
| @eslint/js | npm | 2026-02-06 | 190M/sem | github.com/eslint/eslint | OK | Aprovado |
| eslint-plugin-react-hooks | npm | 2026-04-17 | 126M/sem | github.com/facebook/react | OK | Aprovado |
| ruff | PyPI | latest 2026-12-17 | n/d (PyPI) | docs.astral.sh/ruff | SUS (`too-new`, `unknown-downloads`) | Fixar 0.17.7 (9 dias) no lock com hash; checkpoint |

**Packages removed due to [SLOP] verdict:** nenhum
**Packages flagged as suspicious [SUS]:** eslint, typescript-eslint, globals, ruff — o planner insere um `checkpoint:human-verify` curto antes do `npm install`/`uv pip compile` ("conferir que as versões fixadas são as da tabela acima e que `npm view <pkg>@<ver> scripts.postinstall` é vazio"). `postinstall` de eslint 10.16.0 e typescript-eslint 8.75.0 conferido vazio [VERIFIED: `npm view … scripts.postinstall`; `signals.postinstall = null` no seam]. A instalação usa `--ignore-scripts` (como a CI).

## Architecture Patterns

### System Architecture Diagram

```
 push na main / PR
        │
        ▼
 .github/workflows/testes.yml
   ├── job backend ──► setup-python 3.12 ─► [lock em dia?] ─► pip install --require-hashes
   │                       (requirements-dev.lock, agora com ruff)
   │                                  ├─► NOVO: ruff check .   ◄── backend/ruff.toml (select E4,E7,E9,F; PLC0415 só em app/main.py)
   │                                  └─► pytest tests -q
   ├── job frontend ─► setup-node 22 ─► npm ci --ignore-scripts
   │                                  ├─► NOVO: npm run lint  ◄── frontend/eslint.config.js (flat; --max-warnings 0)
   │                                  ├─► tsc --noEmit ─► vitest run ─► vite build
   └── job tauri (inalterado)

 Docs (sem CI): git log main ──(grep "(#N)$")──► TAREFAS_PENDENTES.md / MELHORIAS.md (checkboxes)
 pipeline/ ──git rm──► (histórico preserva e7653ff…4c462d6) ; PLANO.md: `~/projects/fincontrol/` → raiz do repositório
```

### Recommended Project Structure
```
backend/
├── ruff.toml                 # NOVO (não há pyproject.toml no projeto)
├── requirements-dev.txt      # + ruff>=0.17
└── requirements-dev.lock     # regenerado (só o bloco do ruff é novo)
frontend/
├── eslint.config.js          # NOVO (package.json já é "type": "module")
└── package.json              # + script "lint", + 5 devDependencies, engines.node
.github/workflows/testes.yml  # + 1 passo em cada job (backend, frontend)
```

### Pattern 1: `backend/ruff.toml` explícito e estável
**What:** conjunto fixo de regras; nada herdado dos defaults da versão.
**When to use:** sempre — os defaults do ruff 0.17 mudam o resultado do gate a cada bump.
**Example:**
```toml
# Fonte: medido com ruff 0.17.7 em backend/ com ESTA config: 10 achados (7 de F-classe + 3 PLC0415 em app/main.py), listados em "Correções"
target-version = "py312"   # lembretes.py:453 já usa f-string PEP 701 (3.12+); a CI e os locks são 3.12
line-length = 120          # só informativo: E501 não está selecionada

[lint]
select = ["E4", "E7", "E9", "F"]
# E741 (variável `l`, 39 ocorrências, 38 em testes) e E731 (4 lambdas) são só estilo.
ignore = ["E741", "E731"]

# DEBT-06: import dentro de função é proibido SÓ em app/main.py (nos demais módulos o
# import tardio é deliberado: webauthn, lembretes→push, desktop/android).
extend-select = ["PLC0415"]
[lint.per-file-ignores]
"!app/main.py" = ["PLC0415"]
```
(`extend-select` deve ficar no nível de `[lint]`; o executor valida com `ruff check . --show-settings`. A sintaxe `!glob` em `per-file-ignores` foi testada na 0.17.8: restou só `main.py:103,132,149`.)

### Pattern 2: `frontend/eslint.config.js` lint-only, flat config
**Example:**
```js
// Fonte: testado em /tmp com eslint 10.16.0 + typescript-eslint 8.75.0 (10 achados: 4 erros, 6 avisos)
import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/**", "dev-dist/**", "src-tauri/**", "android/**", "ios/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { globals: { ...globals.browser } },
    plugins: { "react-hooks": reactHooks },
    rules: {
      // Só as duas regras clássicas. NÃO usar `reactHooks.configs.recommended`: no v7 ela traz
      // as regras do React Compiler (set-state-in-effect etc.), 17 erros no padrão do projeto.
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
      // tsconfig tem lib ES2020: `new Error(msg, { cause })` não tipa (ErrorOptions é ES2022).
      "preserve-caught-error": "off",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" }],
    },
  },
  { files: ["scripts/**/*.mjs"], languageOptions: { globals: { ...globals.node } } },
);
```
Script: `"lint": "eslint . --max-warnings 0"`. `src/sw.ts` (excluído do `tsc`) passa no lint sem tratamento especial.

### Pattern 3: passos na `testes.yml` (nenhum job novo, nenhum nome renomeado)
```yaml
      # job backend, logo depois de `pip install --require-hashes -r requirements-dev.lock`
      - name: ruff
        run: ruff check . --output-format=github

      # job frontend, entre `npm ci --ignore-scripts` e `npx tsc --noEmit`
      - name: eslint
        run: npm run lint
```
Passos, não jobs: o `security.yml` avisa que os nomes de job são checks obrigatórios da proteção da `main` ("NÃO renomear"); a pendência H7 do dono é marcar `Testes` (backend, frontend, tauri) como obrigatórios — novos passos entram sem tocar nisso.

### Anti-Patterns to Avoid
- **`ruff check` sem `ruff.toml`:** 180 achados (ruff 0.17.8, defaults) — gate nasce vermelho.
- **Selecionar `I` (isort) agora:** 14 blocos de import reordenados, incluindo `tests/conftest.py`, cuja ordem é carregada de propósito (`# noqa: E402`: env antes de `import app.main`). Reordenar pode quebrar a suíte.
- **`ruff --fix --unsafe-fixes` em massa** e `eslint --fix` sem revisar: as correções são 17 pontuais; aplicar à mão (ou `--fix` só no F401/F541) e ler o diff.
- **`reactHooks.configs.recommended` (v7):** ver Pattern 2.
- **Teste que lê o fonte de `main.py` para provar DEBT-06:** o projeto está removendo `inspect.getsource` (DEBT-02). Use a regra `PLC0415`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Provar "sem imports em handlers" | Script/grep na CI ou teste com `ast` | `PLC0415` do ruff restrito a `app/main.py` | Um único gate, falha com linha e coluna |
| Conferir PR × `main` | Script versionado de reconciliação | `git log main -E --grep="\(#N\)$"` (squash-merge grava `(#N)` no fim do assunto) | É uma conferência pontual; a prova fica no commit message da fase |
| Versão/lock do ruff | `pip install ruff` solto na CI | `requirements-dev.lock` com hash | Padrão do projeto; a CI já falha se o lock divergir |
| Detectar hooks fora de ordem | Revisão manual | `react-hooks/rules-of-hooks` | Achou um bug real |

**Key insight:** o custo da fase está em **configurar** os linters para o código que existe (e não o contrário); cada regra extra vira refactor sem relação com o marco.

## PLAN-01 — Reconciliação com o `git log` (dados conferidos)

Mapa PR → commit na `main` (`git log main -E --grep="\(#N\)$"`) [VERIFIED: saída do comando nesta sessão]:

| PR | Commit | Na `main`? |
|----|--------|-----------|
| #98 | 19fa490 `docs: registra a onda de correções 2026-12 (PRs #87–#97)` | sim |
| #99 | e800ac2 `feat(front): avisa antes de sair com alterações offline pendentes` | sim |
| #100 | bc8a3ca `ci: cadeia de suprimentos (semgrep atual, cargo-audit, locks com hash)` | sim |
| #101 | 63534b1 `fix(auth): renova o access em rotas webauthn e traduz o 429` | sim |
| #102 | 46967c6 `fix(db): foreign_key_check por tabela na migração com FKs desligadas` | sim |
| #103 | 9991d4e `fix(seguranca): endurece refresh, CORS nativo, teto do importador e nosemgrep` | sim |
| #104 | f91d2db `fix(auth): reemite a sessão do aparelho atual ao trocar/desativar o 2FA` | sim |
| #105 | 9c04179 `docs: registra a onda 3 (PRs #99-#104) e as decisões novas` | sim |
| #92 | — | **não** (`origin/nx/tauri-csp-estrita`, 1 commit à frente, 63 arquivos de diferença) |
| #96 | — | **não** (`origin/nx/android-s3a-estatico`, 2 commits à frente) |
| #97 | — | **não** (`origin/nx/backend-backup-zip`, 5 commits à frente; não há router `dados` em `backend/app/`) |

`git branch -r --no-merged origin/main` lista exatamente as 3 branches `nx/*`. A `main` local está 5 commits à frente do `origin/main`, todos de `.planning/` (docs).

**Edições necessárias (números de linha do estado atual):**

`TAREFAS_PENDENTES.md`
- L261: `Ordem de merge (feita até o #94; ficam o #98 e os drafts)` → #98 também foi mesclado (19fa490); ficam só os drafts #97, #96, #92. Acrescentar a linha `- [x] **#98** (mesclado, 19fa490) docs …` junto aos demais itens da onda 1.
- L273–275: #97/#96/#92 seguem `[ ]` (drafts). Acrescentar "fora da `main`; branches `origin/nx/…`" para ficar explícito que não estão no código.
- L281: o texto "**Nenhum foi mesclado** … estes aguardam 'pode mesclar o #N'. Ordem sugerida: …" é falso — substituir por "Mesclados na `main` (2026-12-01)". 
- L283–288: `#99`–`#104` de `[ ]` para `[x]`, no formato já usado na onda 1: `(mesclado, e800ac2)`, `bc8a3ca`, `63534b1`, `46967c6`, `9991d4e`, `f91d2db`. Manter a observação de #103 ("apps primeiro, VPS depois") — é ordem de **publicação**, ainda vale.
- L289–290: duplicam #97/#96/#92 (já em L273–275). Consolidar em uma única ocorrência, mantendo a informação nova de L289 (4 rodadas appsec, sem ALTO aberto).
- L291 ("Fora desta onda por exigir ambiente…") permanece.

`MELHORIAS.md`
- L248 (título "PRs #87–#97") e L279 ("Onda 3 (PRs #99–#104): o que ficou"): acrescentar que #87–#95 e #98–#104 estão mesclados e #92/#96/#97 são drafts fora do código.
- L223: `returntocorp/semgrep-action@v1 roda o semgrep 1.36.0; trocar pela CLI atual (dono: devops)` → `[x]` feito no #100 (`security.yml` usa `pipx install 'semgrep==1.187.0'` [VERIFIED: `.github/workflows/security.yml`]). Verificar os demais itens r12 (gitleaks 8.24.3, actions em Node 20) antes de marcar: continuam abertos.
- L275: `aviso antes do "Sair" quando há escritas pendentes` foi entregue no #99; remover esse trecho do item (o resto do item continua aberto).
- L29 (`CI conferir tag × versão`) está `[ ]`, mas o job `guarda` do `release.yml` já confere tag == `VERSION` == espelhos (#91). **Não fechar aqui**: SEC-11 (Fase 6) pede também o `Cargo.toml` e a falha de `latest-json.mjs`; só deixar uma nota apontando para o `guarda`.
- Os demais itens da seção "Onda 3: o que ficou" (L280–285) são pendências **novas** deixadas pelos PRs e devem permanecer abertos.

`CHANGELOG.md` (não nomeado no requisito, mas é a mesma divergência): `[Não lançado]` descreve como entregues o backup em zip (L18, L86, PR #97 "draft") e o Android S3a (L19, PR #96 "não compilado") — código que **não está** na `main`. Recomendação: mover essas linhas para uma nota "drafts não mesclados" ou removê-las até o merge. É decisão do planner (ver Assumptions A4).

**Conferência final (comando para o executor e o verificador):**
```bash
for n in 99 100 101 102 103 104; do git log main -E --grep="\(#$n\)$" --format="#$n %h" | head -1; done   # 6 linhas
for n in 92 96 97; do git log main -E --grep="\(#$n\)$" --format="#$n %h" | head -1; done                 # nenhuma saída
grep -nE '^\- \[ \] \*\*#(99|100|101|102|103|104)\*\*' TAREFAS_PENDENTES.md                                # nenhuma saída
```
Usar `(#N)$` e não `#N`: os commits de docs (#98, #105) citam "#92 … #97" no assunto e dariam falso positivo.

## PLAN-02 — `pipeline/`

**Conteúdo:** 7 arquivos versionados (`ARCHITECTURE.md`, `READINESS.md`, `SPEC.md`, `STATE.json`, `TASKS.md`, `gates.json`, `reviews/readiness.json`), 4 commits (`4c462d6`, `34b7c69`, `69395be`, `e7653ff`) [VERIFIED: `git ls-files pipeline`, `git log -- pipeline`]. É estado de um ciclo de agentes (pós-1.2.1) já encerrado: `TASKS.md` marca P1 e P2 feitos e os commits `14501b1`/`7462fc0` estão na `main`; `STATE.json` ainda diz "WIP … uncommitted" e `gates.json` está `configured=false` com checks `npm run lint/typecheck/test/build` que não existem como o arquivo supõe.

**Referências a `pipeline/` fora dele** [VERIFIED: `grep -rIni pipeline` excluindo `.git`, `node_modules`, `.planning`]: só `AGENTS.md:71`, que é a palavra "pipeline" do `npm run build` (falso positivo). **Nenhum** código, workflow, script ou doc de produto aponta para o diretório. Dentro de `.planning/`: `codebase/STRUCTURE.md:68,123-124`, `codebase/ARCHITECTURE.md:282`, `codebase/CONCERNS.md:55-58`, `PROJECT.md:35`, `REQUIREMENTS.md:13`, `ROADMAP.md:30`.

**Recomendação: `git rm -r pipeline/`** (remoção). Motivos: nada depende dele; o histórico git preserva tudo; manter um `STATE.json` falso e um `gates.json` não configurado engana quem ler o repo (foi apontado em `CONCERNS.md`); as decisões duráveis do ciclo já estão em `docs/runs/onda-1-2026-12/DECISIONS.md`, `CHANGELOG.md` e `MELHORIAS.md`. **Alternativa aceita pelo requisito** ("arquivado"): `git mv pipeline docs/runs/pos-1.2.1-pipeline`, que é a convenção de arquivo do repo (`docs/runs/…`); nesse caso o texto interno continua citando `pipeline/…` como caminhos antigos (inofensivo, mas é ruído). A escolha entre as duas é do dono — ver Assumptions A3.

**`PLANO.md`:** não menciona `pipeline/` [VERIFIED: grep]. O único "caminho" que não existe é `~/projects/fincontrol/` (L18 e L166; o repo está em outro lugar e a pasta é só um local de máquina). Âncoras citadas por `README.md` (`PLANO.md §2 e §5`) existem e não mudam. Ações mínimas: trocar `~/projects/fincontrol/` por "raiz do repositório (monorepo `backend/` + `frontend/`)" e acrescentar no topo uma linha de status ("Fases 0–4 entregues até a 1.2.1; este documento é o plano original — o estado atual está em `CHANGELOG.md`, `TAREFAS_PENDENTES.md` e `MELHORIAS.md`"). Sem reescrever o conteúdo (é histórico).

**Depois da remoção, atualizar o mapa:** `.planning/codebase/STRUCTURE.md` (linhas 68 e 123–124), `ARCHITECTURE.md` (282) e marcar o bloco de `CONCERNS.md:52-58` como resolvido; `PROJECT.md:35` vira `[x]` na transição de fase (rotina do `/gsd-transition`).

## Correções que o gate exige (baseline medido)

**Backend — `ruff check .` com a config acima: 10 achados = 7 abaixo + 3 `PLC0415` em `app/main.py` (DEBT-06, próxima subseção)** (ruff 0.17.7, config final conferida):

| Local | Regra | Correção |
|-------|-------|----------|
| `app/routers/contas_bancarias.py:22` | F401 | remover `Field` do import (`--fix` seguro) |
| `tests/test_versao.py:23` | F401 | remover `ler_versao` do import |
| `tests/test_contas_estrutura.py:289`, `tests/test_regras_api.py:85` | F541 | tirar o prefixo `f` |
| `tests/test_contas_bancarias.py:58` (`conta`), `tests/test_contas_estrutura.py:344` (`d`) | F841 | manter a chamada, descartar a variável (a chamada pode ter efeito colateral) |
| `tests/test_webauthn.py:71` | F821 | `_der_para_raw` é helper **sem nenhum chamador** (grep) e usa `decode_dss_signature` sem import: apagar o helper |

Com os defaults do 0.17.8 (sem config) seriam 180 achados; com `E4,E7,E9,F` e sem `ignore` seriam 50 (39 × E741, 4 × E731 + os 7).

**Backend — `main.py` (DEBT-06):** [VERIFIED: `backend/app/main.py:11`] `from fastapi.responses import FileResponse`; [VERIFIED: `main.py:132` e `:149`] `from fastapi.responses import JSONResponse` dentro de `_limite_excedido` e `_conflito`; [VERIFIED: `main.py:103`] `from . import lembretes` dentro de `lifespan`. Correção: `from fastapi.responses import FileResponse, JSONResponse` no topo e apagar as duas linhas locais. `lembretes` também deve subir ao topo para a regra `PLC0415` passar em `main.py` sem exceção: `lembretes.py` só importa `.db` e `.util` (não importa `main`; sem ciclo) [VERIFIED: `lembretes.py:17-25`], e os testes já o importam direto. O `from .webauthn_routes import router` de `main.py:335` está em nível de módulo dentro de `if not MODO_DESKTOP` (deliberado, tem comentário) e **não** é flagrado pela regra. Manter o diff mínimo: a Fase 4 (DEBT-01) reescreve `main.py`.

**Frontend — `npm run lint` com a config acima: 4 erros + 6 avisos** (`--max-warnings 0` torna os avisos bloqueantes):

| Local | Regra | Correção |
|-------|-------|----------|
| `components/graficos.tsx:204` | `rules-of-hooks` (erro) | **Bug real:** `useId()` vem depois de `if (valores.length < 2) return …` (L190). Mover `const id = useId();` para antes do `return` antecipado. Mesmo padrão já corrigido em `graficos.tsx:241-244` ("Todos os hooks antes de qualquer return"). |
| `pages/Importar.tsx:446` (×2) | `no-useless-escape` | `[/\-]` → `[/-]` (mesma semântica) |
| `pages/Importar.tsx:543` | `no-unused-vars` | `(c, i) =>` → `(c) =>` |
| `pages/Analises.tsx:178`, `Calendario.tsx:33`, `Compromissos.tsx:125`, `Dashboard.tsx:183`, `Recursos.tsx:200` | `exhaustive-deps` (aviso) | `versao` (de `useAtualizacao`) entra no `useCallback` só como gatilho de recarga. Seguir a convenção existente: `// eslint-disable-next-line react-hooks/exhaustive-deps` **com o motivo** (`versao` é o gatilho de recarga; não é lido no corpo). |
| `pages/Login.tsx:132` | `exhaustive-deps` (aviso) | `useEffect(…, [])` usa `local`; `local = isBackendLocal()` é constante por montagem → incluir `local` em `[local]` ou disable com motivo |

`pages/Login.test.tsx:15` (`_opcoes`) deixa de ser achado por causa do `argsIgnorePattern: "^_"`. Sugestão de teste de regressão pequeno: renderizar `Sparkline` com 1 valor e re-renderizar com 3 sem lançar (o React lança "Rendered more hooks than during the previous render" [ASSUMED: comportamento padrão do React 18, não reproduzido aqui]).

## Common Pitfalls

### Pitfall 1: Defaults do ruff 0.17
**What goes wrong:** `ruff check` sem config reporta 180 erros (B008 ×117 por `Depends()` em defaults do FastAPI, BLE001, UP031…).
**Why it happens:** o ruff 0.17 ampliou o conjunto padrão de regras [VERIFIED: `ruff check --show-settings` lista regras `YTT`, `ASYNC`, `S`, `B`, `C4`, `DTZ`… habilitadas sem config].
**How to avoid:** `ruff.toml` com `select` explícito; nunca confiar em defaults.
**Warning signs:** `ruff check` verde em um commit e vermelho após bump do lock.

### Pitfall 2: `lock` Python defasado derruba o job antes do ruff
**What goes wrong:** editar `requirements-dev.txt` sem regenerar o lock falha o passo "Locks em dia com os requirements*.txt".
**How to avoid:** regenerar com `uv pip compile --universal --python-version 3.12 --generate-hashes requirements-dev.txt -o requirements-dev.lock` **escrevendo no mesmo arquivo** (o uv parte das versões já travadas; só o bloco `ruff==… ` entra) e **restaurar o cabeçalho** de 7 linhas, que o uv sobrescreve. Simulado com uv 0.13.10 (o da CI): diff = só `ruff`. Ruff só em `requirements-dev.txt`: não vai para a VPS (`requirements.txt`/`requirements.lock` ficam intactos).

### Pitfall 3: ESLint 10 eleva o piso de Node (inclusive no deploy da VPS)
**What goes wrong:** `eslint@10` declara `engines.node: ^20.19.0 || ^22.13.0 || >=24`; o projeto declara `^20.19.0 || >=22.12.0`. Com `engine-strict=true`, um Node 22.12.x falha o `npm ci`. E `deploy/deploy.sh:67` roda `npm ci --no-audit --no-fund --include=dev` **na VPS**, então o piso sobe também lá.
**How to avoid:** atualizar `engines.node` do `frontend/package.json` para `^20.19.0 || ^22.13.0 || >=24` e `deploy/README.md` (L11: "Node ≥ 20.19 ou ≥ 22.12") e conferir a versão de Node da VPS antes do próximo deploy (não verificável daqui — ver Open Questions).
**Warning signs:** `npm error engine Unsupported engine` no deploy.

### Pitfall 4: `min-release-age=7` barra versões recentes
**What goes wrong:** `typescript-eslint@8.76.0` (5 dias) não resolve no npm ≥ 11.10 local. **How to avoid:** versões fixadas da tabela. A CI (npm 10) ignora a chave; o `package-lock.json` decide.

### Pitfall 5: `react-hooks` v7 `recommended` ≠ regras clássicas
Ver Pattern 2. Medido: com `recommended`, 28 problemas (22 erros) — 15 × `set-state-in-effect` + 1 × `preserve-manual-memoization`; sem elas, 10.

### Pitfall 6: Formatador
`ruff format --check .` → "75 files would be reformatted, 6 files already formatted". Não ligar.

### Pitfall 7: Python 3.11 × código
`lembretes.py:453` (`f"{i['nome']}{f' ({i['credor']})' if … }"`) só compila no Python ≥ 3.12; o ruff com `target-version=py311` acusa `invalid-syntax`. `deploy/README.md:11` e `AGENTS.md` dizem "Python 3.11+". A produção evidentemente roda ≥ 3.12 (o código já está na `main`); corrigir o texto do README para "Python 3.12+" é uma linha — incluir no plano do backend ou registrar em `MELHORIAS.md`.

### Pitfall 8: `.planning/` fica desatualizado
Depois de remover `pipeline/` e marcar checkboxes, `STRUCTURE.md`/`ARCHITECTURE.md`/`CONCERNS.md` ainda descrevem o estado antigo. Incluir a atualização no mesmo plano do PLAN-02.

## Code Examples

### Dependência e lock do ruff
```text
# backend/requirements-dev.txt (acrescentar)
ruff>=0.17
```
Resultado esperado no lock (verificado em simulação): um novo bloco `ruff==0.17.x \ --hash=… # via -r requirements-dev.txt`, sem outras mudanças.

### Script e engines do frontend
```json
// frontend/package.json
"scripts": { "lint": "eslint . --max-warnings 0" },
"engines": { "node": "^20.19.0 || ^22.13.0 || >=24" }
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `.eslintrc*` | `eslint.config.js` (flat) obrigatório no ESLint 10 | ESLint 9/10 | Sem config legada |
| `eslint-plugin-react-hooks` só com 2 regras | v7 `recommended` inclui regras do React Compiler | react-hooks 7.x | Escolher regras explicitamente |
| ruff com poucos defaults (`E4,E7,E9,F`) | defaults muito mais amplos | ruff 0.17 [VERIFIED: `--show-settings`] | `select` explícito |

**Deprecated/outdated:** `returntocorp/semgrep-action` (já trocado no #100); `.eslintrc`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A linha 9.x do ESLint está fora de suporte, por isso ESLint 10 | Standard Stack | Baixo: ESLint 9 funciona igual e não eleva o piso de Node; trocar se o dono preferir não mexer em `engines`/VPS |
| A2 | O Node da VPS é ≥ 22.13 | Pitfall 3 | Médio: `npm ci --include=dev` falha no deploy; mitigar conferindo `node --version` na VPS antes do merge |
| A3 | O dono aceita **remover** `pipeline/` (vs. arquivar em `docs/runs/`) | PLAN-02 | Baixo: ambos satisfazem o requisito; o git preserva o conteúdo |
| A4 | O `CHANGELOG.md` deve deixar de descrever #96/#97 como entregues | PLAN-01 | Baixo: é consistência, não requisito literal |
| A5 | Sem `useId` antes do return, `Sparkline` quebra ao passar de <2 para ≥2 pontos | Correções | Baixo: a correção é neutra de qualquer forma |
| A6 | A produção roda Python ≥ 3.12 | Pitfall 7 | Médio se for 3.11: `lembretes.py` já nem compilaria; confirma-se pela VPS |
| A7 | `ignore = ["E741","E731"]` é aceitável (em vez de renomear `l` e converter 4 lambdas) | Pattern 1 | Baixo: decisão de estilo |

## Open Questions

1. **Versão de Node na VPS**
   - O que sabemos: `deploy.sh:67` instala devDependencies lá; ESLint 10 exige ≥ 22.13.
   - O que falta: `node --version` da VPS (sem acesso daqui).
   - Recomendação: `checkpoint:human-verify` antes do merge do plano frontend, ou escolher ESLint 9 para não mexer no piso.
2. **Remover ou arquivar `pipeline/`** — default recomendado: remover (A3).
3. **CHANGELOG com #96/#97** — mover para nota de drafts ou deixar? (A4)
4. **`deploy/README.md` "Python 3.11+"** — corrigir agora (1 linha) ou registrar em MELHORIAS? (Pitfall 7)
5. **Prova de "passam na `main`"**: só a primeira execução do GitHub Actions confirma; localmente rodam `ruff check` e `npm run lint`, mas o `testes.yml` não é executável aqui. Tratar como verificação humana de fim de fase (`human_verify_mode: end-of-phase`).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| uv / uvx | rodar ruff e regenerar o lock | ✓ | 0.13.12 (CI fixa 0.13.10: `uvx --from 'uv==0.13.10' uv …`) | — |
| node / npm | ESLint, lock do frontend | ✓ | 22.22.3 / 12.2.0 (CI: Node 22 + npm 10) | — |
| Python 3.12 | rodar pytest local | ✗ (locais: 3.14, 3.15) | — | CI roda 3.12; `uv python install 3.12` se o executor quiser rodar o pytest |
| git | conferência PR × `main` | ✓ | — | — |
| rede (npm/PyPI) | instalar linters | ✓ | — | — |

**Missing dependencies with no fallback:** nenhuma.
**Missing dependencies with fallback:** Python 3.12 local (o ruff não precisa dele; só o pytest).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (backend), vitest ^4.1 + jsdom (frontend); lint: ruff 0.17.7, ESLint 10.16.0 |
| Config file | backend: `ruff.toml` (novo), sem `pytest.ini`; frontend: `eslint.config.js` (novo), sem bloco `test:` no `vite.config.ts` |
| Quick run command | `cd backend && ruff check .` ; `cd frontend && npm run lint` |
| Full suite command | `cd backend && python -m pytest tests -q` ; `cd frontend && npx tsc --noEmit && npx vitest run && npx vite build` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PLAN-01 | #99–#104 `[x]`; #92/#96/#97 `[ ]` e fora do código | doc check | `for n in 99 100 101 102 103 104; do git log main -E --grep="\(#$n\)$" --format="#$n %h" \| head -1; done` + `grep -nE '^\- \[ \] \*\*#(99\|100\|101\|102\|103\|104)\*\*' TAREFAS_PENDENTES.md` (sem saída) | ✅ (comandos) |
| PLAN-02 | `pipeline/` ausente; sem referência quebrada | doc check | `test ! -e pipeline && ! grep -rIn "pipeline/" PLANO.md README.md AGENTS.md CHANGELOG.md docs .github deploy scripts` | ✅ |
| DEBT-05 (backend) | ruff passa | lint | `cd backend && ruff check .` (exit 0) | ❌ Wave 0: `backend/ruff.toml` |
| DEBT-05 (frontend) | ESLint passa sem avisos | lint | `cd frontend && npm run lint` (exit 0) | ❌ Wave 0: `eslint.config.js` + script |
| DEBT-05 (CI) | passos existem e rodam | inspeção | `grep -nE "ruff check\|npm run lint" .github/workflows/testes.yml` (2 linhas) + run verde no GitHub | ❌ (edição do YAML) |
| DEBT-06 | `main.py` sem import em função | lint | `cd backend && ruff check app/main.py` (regra `PLC0415` ativa só aí) | ❌ Wave 0 (mesma `ruff.toml`) |
| (não regressão) | correções em testes/app não quebram nada | unit | `cd backend && python -m pytest tests -q`; `cd frontend && npx tsc --noEmit && npx vitest run` | ✅ |
| (regressão do bug achado) | `Sparkline` troca de <2 para ≥2 valores sem lançar | unit (opcional) | `cd frontend && npx vitest run src/components/graficos.test.tsx` | ❌ Wave 0 (arquivo novo, opcional) |

### Sampling Rate
- **Per task commit:** `ruff check .` ou `npm run lint` (segundos) + o teste do arquivo tocado.
- **Per wave merge:** pytest completo do backend e `tsc` + vitest do frontend.
- **Phase gate:** as duas linhas de lint verdes localmente, suítes verdes e **execução verde do `Testes` no GitHub** antes do `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `backend/ruff.toml`
- [ ] `frontend/eslint.config.js` + script `lint` em `package.json`
- [ ] `ruff` em `requirements-dev.txt`/`.lock`; 5 devDependencies no `package.json`/`package-lock.json`
- [ ] (opcional) `frontend/src/components/graficos.test.tsx` — regressão do `useId`
- Framework install: `npm ci --ignore-scripts` (frontend), `pip install --require-hashes -r requirements-dev.lock` (backend)

## Security Domain

`security_enforcement` está ativo (config sem `false`, ASVS nível 1, bloqueio em `high`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | não | fase não toca auth |
| V3 Session Management | não | — |
| V4 Access Control | não | — |
| V5 Input Validation | não | — |
| V6 Cryptography | não | — |
| V10/V14 (build, dependências, configuração) | **sim** | versões fixas e com hash, `--ignore-scripts`, ações por SHA, `min-release-age` |

### Known Threat Patterns for {CI + dependências de dev}

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Pacote dev sequestrado/slopsquat (ESLint tem ~130 dependências transitivas) | Tampering | Pin exato + lock com integridade (`npm ci`), `--ignore-scripts`, versões ≥ 7 dias, `npm audit --omit=dev` continua só nas dependências de produção; `pip-audit` passa a cobrir o `ruff` no lock |
| Linter novo exposto a segredos do job | Information disclosure | Passos de lint no job `testes.yml`, que tem só `contents: read` e nenhum secret |
| Ruff vindo de `pip install` sem hash | Tampering | Entrar pelo `requirements-dev.lock` (`--require-hashes`) |
| Docs afirmando que código está na `main` quando é draft (#97 backup, #92 CSP) | Repudiation/Spoofing (confiança operacional) | Reconciliação PLAN-01; decisões de segurança não devem assumir mitigação que não está no código |

## Sources

### Primary (HIGH confidence)
- Repositório `fincontrol` @ `5f2c8a3`: `.github/workflows/testes.yml`, `security.yml`, `release.yml`, `backend/app/main.py`, `backend/app/lembretes.py`, `frontend/package.json`, `frontend/.npmrc`, `frontend/tsconfig.json`, `deploy/deploy.sh`, `deploy/README.md`, `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `CHANGELOG.md`, `PLANO.md`, `pipeline/*`
- `git log`/`git branch -r --no-merged` (mapa PR→commit)
- npm registry (`npm view`) e PyPI JSON (versões, datas, engines, peerDependencies)
- Execuções locais: `ruff 0.17.7/0.17.8` em `backend/` (config do projeto e defaults), `eslint 10.16.0/10.17.0` + `typescript-eslint 8.75.0/8.76.0` + `eslint-plugin-react-hooks 7.1.1` sobre cópia de `frontend/src`, Biome 2.6.11 (comparação), simulação do lock com `uv 0.13.10`
- `gsd-tools query package-legitimacy check`

### Secondary (MEDIUM confidence)
- Nenhuma fonte web externa foi usada; documentação oficial de ruff/ESLint não foi consultada (o comportamento foi medido executando as ferramentas).

### Tertiary (LOW confidence)
- Política de suporte do ESLint 9 (A1) e comportamento do React ao trocar o nº de hooks (A5): conhecimento prévio, não verificado.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versões instaladas e executadas contra o código real, com `.npmrc` do projeto.
- Architecture: HIGH — apenas passos novos em jobs existentes; padrões de lock/CI já existem.
- Pitfalls: HIGH para os medidos (defaults do ruff, `recommended` do react-hooks, piso de Node, `min-release-age`); MEDIUM para o impacto na VPS (A2).
- PLAN-01/02: HIGH — conferidos contra o `git log` e `grep`.

**Research date:** 2026-12-19
**Valid until:** 2026-12-26 (7 dias: ruff, typescript-eslint e eslint publicam a cada 1–2 semanas; reconferir versões/idade antes de fixar se passar disso)
