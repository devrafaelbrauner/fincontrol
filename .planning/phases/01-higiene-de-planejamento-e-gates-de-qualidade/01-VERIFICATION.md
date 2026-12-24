---
phase: 01-higiene-de-planejamento-e-gates-de-qualidade
verified: 2026-12-24T02:28:30Z
status: passed
score: 4/4 must-haves verified (re-verificado no HEAD ff4c880)
covered_files:
  - ".github/workflows/testes.yml"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-01-PLAN.md"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-01-SUMMARY.md"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-02-PLAN.md"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-02-SUMMARY.md"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-03-PLAN.md"
  - ".planning/phases/01-higiene-de-planejamento-e-gates-de-qualidade/01-03-SUMMARY.md"
  - "CHANGELOG.md"
  - "MELHORIAS.md"
  - "PLANO.md"
  - "TAREFAS_PENDENTES.md"
  - "backend/app/main.py"
  - "backend/ruff.toml"
  - "frontend/eslint.config.js"
  - "frontend/package.json"
  - "frontend/src/components/graficos.test.tsx"
  - "frontend/src/components/graficos.tsx"
covered_digest: "v4:sha256:bcea861f7493a4a6254c9aa796e71931b0f115e3dc101941f7869309ecbaf4b8"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 4/4
  reason: "stale — fases 4-6 alteraram testes.yml, CHANGELOG.md, MELHORIAS.md, TAREFAS_PENDENTES.md, backend/app/main.py e frontend/package.json depois de 87a4bcc"
  gaps_closed: []
  gaps_remaining: []
  regressions: []
human_verification: []
---

# Phase 1: Higiene de Planejamento e Gates de Qualidade — Verification Report

**Phase Goal:** O planejamento reflete o que está mesclado na `main` e a CI barra regressões de estilo e imports antes de qualquer outra mudança
**Verified:** 2026-12-24T02:28:30Z (inicial: 2026-12-19T18:30:00Z)
**Status:** passed
**Re-verification:** Yes — refresh no HEAD `ff4c880` porque arquivos cobertos mudaram nas fases 4–6; nenhuma regressão

### O que mudou desde a verificação de 2026-12-19 (`git diff 87a4bcc HEAD` nos arquivos cobertos)

- **`.github/workflows/testes.yml`:** só o job `backend` ganhou passos de pytest (sem `-q`, `-p no:randomly`, `-k desktop`) depois do `ruff`. O passo `ruff` (`ruff check . --output-format=github`, l.61–62, depois do `pip install --require-hashes -r requirements-dev.lock`) e o passo `eslint` (`npm run lint`, l.94–95) continuam no lugar.
- **`backend/app/main.py`:** refatorado nas fases 4 (`dd166c5`, `9202739`: `inicializar()` como fronteira de boot, retrato de segredos). Imports todos no topo (l.1–22; `JSONResponse` l.11, usado em l.60/71; `lembretes` l.15). O único import fora do topo segue sendo `from .webauthn_routes import router` (l.283), no escopo de módulo dentro de `if not MODO_DESKTOP:` com o motivo comentado; nenhum import dentro de função/handler.
- **`TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `CHANGELOG.md`:** acréscimos das fases seguintes (itens de endurecimento marcados `[x]`, notas de vite/totp). A reconciliação da fase 1 está intacta: `TAREFAS_PENDENTES.md` l.274 `[x] #98 (19fa490)`, l.285–290 `[x] #99 e800ac2 … #104 f91d2db` (7/7 SHAs em `git log main`), l.275–277 `[ ] #97/#96/#92 (draft, fora da main; branch origin/nx/...)`, nenhum commit `(#92|#96|#97)` na `main`; `MELHORIAS.md` l.252/284 com a frase dos drafts; `CHANGELOG.md` l.131 "Drafts não mesclados (fora da main)".
- **`frontend/package.json`:** só `vite ^7.3.6 → ^7.3.8`; script `lint` e versões exatas do ESLint inalterados.
- `PLANO.md`, `ruff.toml`, `eslint.config.js`, `graficos.tsx`/`.test.tsx` e os PLAN/SUMMARY da fase: sem mudança.

**Checks reexecutados nesta re-verificação:**
- `cd backend && ruff check .` (ruff 0.17.7 do venv 3.12 com `requirements-dev.lock`) → `All checks passed!`, exit 0.
- `cd frontend && npm run lint` (`eslint . --max-warnings 0`) → exit 0.
- `npx vitest run src/components/graficos.test.tsx` → 2 passed.
- `ls pipeline` → não existe; `git ls-files pipeline` → 0; `PLANO.md` sem `pipeline/` nem `projects/fincontrol`, linha de status l.7 presente.
- `ruff format --check .` → 84 arquivos seriam reformatados (exit 1). **Não é gate da fase:** `ruff.toml` declara "Sem `ruff format`" e o critério 3 exige `ruff` (lint) na CI, que é o que o workflow roda. Registrado como Info.
- Workflow `Testes` em `origin/main`: o último run (50647661648, 2026-12-20) é anterior à publicação da fase 1 (a `main` local está 215 commits à frente de `origin/main`), então não tem os passos `ruff`/`eslint`; a evidência de CI segue sendo o run 50523435349 do PR #106 (seção "Resolução" ao fim) mais os checks locais acima no HEAD.

Postura: partiu-se da hipótese de que o objetivo não foi atingido; os SUMMARYs não foram usados como evidência. Tudo abaixo vem de leitura do código/docs e de execuções locais.

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `TAREFAS_PENDENTES.md` e `MELHORIAS.md` mostram #99–#104 como feitos e #92, #96, #97 como drafts fora do código, conferidos contra o `git log` | ✓ VERIFIED | `TAREFAS_PENDENTES.md` l.273 `[x] #98 (19fa490)`, l.284–289 `[x] #99 e800ac2`, `#100 bc8a3ca`, `#101 63534b1`, `#102 46967c6`, `#103 9991d4e`, `#104 f91d2db`; todos os 7 SHAs aparecem em `git log main` com o `(#N)` correspondente. L.274–276: `[ ] #97/#96/#92 (draft, fora da main; branch origin/nx/...)`, uma ocorrência `**#N**` cada; as 3 branches existem em `git branch -a` e nenhum commit `(#92/#96/#97)` está na `main`. `MELHORIAS.md` l.252/284: "#87–#95 e #98–#104 estão mesclados; #92, #96 e #97 são drafts fora da `main`". `CHANGELOG.md` l.115–122: seção "Drafts não mesclados (fora da main)" com backup em zip (#97) e Android S3a (#96); nenhuma outra menção a eles fora dessa seção. |
| 2 | `pipeline/` não existe mais na raiz e `PLANO.md` não aponta para caminhos inexistentes | ✓ VERIFIED | `ls pipeline` → não existe; `git ls-files pipeline` vazio (commit 74c1314 removeu os 7 arquivos). `grep -rn "pipeline/"` no repo (sem node_modules/.git) só acha `.planning/PROJECT.md:35`, que é o texto do requisito histórico, não um caminho consumido. `PLANO.md` l.7 traz a linha de status ("plano original, mantido como referência histórica") e não contém `projects/fincontrol`. `.planning/codebase/*` sem referências ao diretório. |
| 3 | `testes.yml` roda `ruff` no backend e um linter no frontend, e ambos passam na `main` | ✓ VERIFIED (local no HEAD + CI do PR #106, ver "Resolução") | `testes.yml`: passo `ruff` (`ruff check . --output-format=github`) no job `backend` depois de `pip install --require-hashes -r requirements-dev.lock` e antes de `pytest`; passo `eslint` (`npm run lint`) no job `frontend` entre `npm ci --ignore-scripts` e `tsc`; jobs `backend`/`frontend`/`tauri` com nomes inalterados. Execução local: `uvx ruff==0.17.7 check .` → "All checks passed!" (exit 0); `npm run lint` (`eslint . --max-warnings 0`, Node 22.22.3) → exit 0. A execução real no GitHub Actions foi confirmada no run 50523435349 (PR #106); re-verificação 2026-12-24: ruff 0.17.7 e `npm run lint` saem 0 no HEAD `ff4c880` e os dois passos seguem no workflow. |
| 4 | `main.py` não tem imports de `JSONResponse` (ou outros) dentro de handlers | ✓ VERIFIED | (Linhas no HEAD `ff4c880`.) `JSONResponse` importado uma vez, no topo (l.11), usado nos handlers l.60/71; `lembretes` no topo (l.15). Único import fora do topo é `from .webauthn_routes import router` (l.283), dentro de `if not MODO_DESKTOP:` no escopo de módulo (não em função), com comentário de motivo — e `ruff check .` com `PLC0415` ligada para `app/main.py` passa (a regra só flagra escopo de função/classe). |

**Score:** 4/4 truths verified (0 present, behavior-unverified). Re-verificação: as 4 seguem válidas no HEAD `ff4c880`; a cláusula "na main" do critério 3 foi resolvida pelo run 50523435349 (seção "Resolução").

### Plan must-haves adicionais

| Truth | Status | Evidence |
|-------|--------|----------|
| `ruff.toml` explícita (select E4,E7,E9,F; PLC0415 só em app/main.py; py312) | ✓ VERIFIED | `backend/ruff.toml` lido: `select = ["E4","E7","E9","F"]`, `extend-select = ["PLC0415"]`, `"!app/main.py" = ["PLC0415"]`, `target-version = "py312"`. |
| ruff só em dev, versão fixa 0.17.7 com hash; `requirements.txt`/`.lock` intactos | ✓ VERIFIED | `requirements-dev.txt` l.11 `ruff==0.17.7`; `requirements-dev.lock` com bloco `ruff==0.17.7` + `--hash=sha256:`; `git diff 5f2c8a3 HEAD` não toca `backend/requirements.txt` nem `requirements.lock`. |
| Bug de ordem de hooks em `Sparkline` corrigido e travado por teste | ✓ VERIFIED | `graficos.tsx`: `useId()` antes do `return` antecipado (diff de 86292db confere). `npx vitest run src/components/graficos.test.tsx` → 2 passed (3→1→3 e 1→3 valores). |
| ESLint lint-only, versões exatas, engines/docs de Node coerentes | ✓ VERIFIED | `eslint.config.js`: só `rules-of-hooks` (error) e `exhaustive-deps` (warn) mais recommended JS/TS; `package.json` com `eslint 10.16.0`, `@eslint/js 10.0.1`, `typescript-eslint 8.75.0`, `eslint-plugin-react-hooks 7.1.1`, `globals 17.14.0` exatos e `engines.node ^20.19.0 \|\| ^22.13.0 \|\| >=24`; `AGENTS.md` l.39/114, `deploy/README.md` l.11–13 e `.npmrc` (`engine-strict`) com o mesmo piso. |
| Supressões de lint não escondem bug | ✓ VERIFIED | 5 `eslint-disable-next-line react-hooks/exhaustive-deps` adicionados na fase (Analises, Calendario, Compromissos, Dashboard, Recursos) todos com o motivo na linha anterior (`versao` é só gatilho de recarga). Bloqueio.tsx e BuscaGlobal.tsx já tinham o disable antes da fase. |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `TAREFAS_PENDENTES.md` | checkboxes reconciliados | ✓ VERIFIED | ver truth 1 |
| `MELHORIAS.md` | drafts rotulados | ✓ VERIFIED | ver truth 1 |
| `CHANGELOG.md` | seção Drafts não mesclados | ✓ VERIFIED | l.115 |
| `PLANO.md` | status + caminho corrigido | ✓ VERIFIED | l.7 |
| `backend/ruff.toml` | config explícita | ✓ VERIFIED | substantiva e usada (ruff a descobre; exit 0) |
| `backend/requirements-dev.lock` | ruff com hash | ✓ VERIFIED | bloco com `--hash` |
| `frontend/eslint.config.js` | flat config | ✓ VERIFIED | usada por `eslint .` (exit 0) |
| `frontend/package.json` | script lint + deps fixas | ✓ VERIFIED | l.14 `lint` |
| `.github/workflows/testes.yml` | passos ruff e eslint | ✓ VERIFIED | ver truth 3 |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| testes.yml (backend) | ruff.toml | `ruff check .` com `working-directory: backend` | WIRED | ruff descobre a config; exit 0 |
| requirements-dev.txt | requirements-dev.lock | passo "Locks em dia" | WIRED | bloco `ruff==0.17.7` presente nos dois (a recompilação com uv 0.13.10 não foi reexecutada nesta verificação; ver Anti-Patterns/Info) |
| testes.yml (frontend) | package.json `lint` | `npm run lint` | WIRED | script existe e roda |
| package.json | eslint.config.js | `eslint .` | WIRED | config descoberta |
| TAREFAS_PENDENTES.md | git log main | SHA por item | WIRED | 7/7 SHAs conferem |

### Data-Flow Trace (Level 4)

N/A — fase de docs e gates de CI; nenhum artefato renderiza dado dinâmico novo.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| ruff passa no backend | `uvx ruff==0.17.7 check .` (em `backend/`) | All checks passed! | ✓ PASS |
| eslint passa no frontend | `npm run lint` (em `frontend/`) | exit 0 | ✓ PASS |
| Regressão do Sparkline | `npx vitest run src/components/graficos.test.tsx` | 2 passed | ✓ PASS |
| Backend não regrediu nos arquivos tocados | `pytest tests/test_limite_429.py test_versao.py test_contas_estrutura.py test_regras_api.py` (lock de dev, py3.12) | 56 passed | ✓ PASS |

Suíte completa não foi rodada (fora do escopo de verificação rápida).

### Probe Execution

Step 7c: SKIPPED (a fase não declara probes; nenhum `scripts/*/tests/probe-*.sh` citado nos PLANs).

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| PLAN-01 | 01-01 | checkboxes refletem a `main` (#99–#104 feitos; #92/#96/#97 drafts) | ✓ SATISFIED | truth 1 |
| PLAN-02 | 01-01 | `pipeline/` removido sem referências quebradas em `PLANO.md` | ✓ SATISFIED | truth 2 |
| DEBT-05 | 01-02, 01-03 | ruff e linter do frontend rodam na CI e passam | ✓ SATISFIED localmente; confirmação na `main` pendente (humano) | truth 3 |
| DEBT-06 | 01-02 | `main.py` sem imports duplicados dentro de handlers | ✓ SATISFIED | truth 4 |

Sem requisitos órfãos: REQUIREMENTS.md mapeia exatamente PLAN-01, PLAN-02, DEBT-05, DEBT-06 à Fase 1, e todos aparecem em PLANs.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `.planning/PROJECT.md` | 35 | Menciona `pipeline/` | ℹ️ Info | Texto histórico do requisito, não caminho consumido |
| `.planning/ROADMAP.md`, `.planning/state.json` | — | Alterações não commitadas na árvore | ℹ️ Info | Do orquestrador |
| `backend/` | — | `ruff format --check` reprova 84 arquivos | ℹ️ Info | Formatação não é gate (ruff.toml: "Sem `ruff format`"); só `ruff check` está na CI |

Nenhum marcador TBD/FIXME/XXX nos arquivos tocados (verificação de dívida sem ocorrências bloqueantes nos arquivos de código lidos). Nenhum stub detectado.

### Human Verification Required

#### 1. Workflow `Testes` verde na `main`

**Test:** Publicar a fase na `main` (a `main` local está 20 commits à frente de `origin/main`) e conferir a execução do workflow `Testes` no GitHub Actions.
**Expected:** `backend` (com o passo `ruff`), `frontend` (com o passo `eslint`) e `tauri` verdes.
**Why human:** O critério 3 do ROADMAP fala em "passam na `main`"; a execução no GitHub não é observável localmente. Localmente, ruff 0.17.7 e `npm run lint` saem 0 e o YAML está no lugar certo. Risco residual: diferenças de ambiente da CI (Node 22 "latest 22.x" vs 22.22.3 local; npm 10 da CI ignora `min-release-age`; passo "Locks em dia" recompila o lock com uv 0.13.10, que não foi reexecutado aqui).

### Gaps Summary

Nenhuma lacuna encontrada. Os quatro critérios de sucesso do ROADMAP são sustentados por evidência no código e em execuções locais; resta apenas a confirmação humana de que o workflow `Testes` fica verde na `main` real, o que determina o status `human_needed`.

---

_Verified: 2026-12-19T18:30:00Z; re-verificado 2026-12-24T02:28:30Z_
_Verifier: Claude (gsd-verifier)_

## Resolução da verificação humana (2026-12-19)

Workflow `Testes` executado no GitHub Actions sobre o PR #106 (`gsd/phase-1`, run 50523435349): jobs `backend` (ruff), `frontend` (eslint, tsc, vitest, vite build) e `tauri` verdes. Observação: a evidência vem do PR, ainda não mesclado na `main`; o workflow `Security` falhou no mesmo PR por advisories novos em dependências já existentes (vite 7.x crítico, terser, 3 crates Rust), fora do escopo da fase 1 e a tratar em fases posteriores.
