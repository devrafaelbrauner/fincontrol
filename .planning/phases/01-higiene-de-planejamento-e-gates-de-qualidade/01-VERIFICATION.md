---
phase: 01-higiene-de-planejamento-e-gates-de-qualidade
verified: 2026-12-19T18:30:00Z
status: passed
score: 4/4 must-haves verified (1 com parte observável só no GitHub)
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
covered_digest: "v4:sha256:4d83df7d33afcdee85ccfb5ccbecca86d1dc90f92ebad3dce6f5f485a94a1ab3"
behavior_unverified: 0
overrides_applied: 0
human_verification: []
---

# Phase 1: Higiene de Planejamento e Gates de Qualidade — Verification Report

**Phase Goal:** O planejamento reflete o que está mesclado na `main` e a CI barra regressões de estilo e imports antes de qualquer outra mudança
**Verified:** 2026-12-19T18:30:00Z
**Status:** passed
**Re-verification:** No — initial verification

Postura: partiu-se da hipótese de que o objetivo não foi atingido; os SUMMARYs não foram usados como evidência. Tudo abaixo vem de leitura do código/docs e de execuções locais.

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `TAREFAS_PENDENTES.md` e `MELHORIAS.md` mostram #99–#104 como feitos e #92, #96, #97 como drafts fora do código, conferidos contra o `git log` | ✓ VERIFIED | `TAREFAS_PENDENTES.md` l.273 `[x] #98 (19fa490)`, l.284–289 `[x] #99 e800ac2`, `#100 bc8a3ca`, `#101 63534b1`, `#102 46967c6`, `#103 9991d4e`, `#104 f91d2db`; todos os 7 SHAs aparecem em `git log main` com o `(#N)` correspondente. L.274–276: `[ ] #97/#96/#92 (draft, fora da main; branch origin/nx/...)`, uma ocorrência `**#N**` cada; as 3 branches existem em `git branch -a` e nenhum commit `(#92/#96/#97)` está na `main`. `MELHORIAS.md` l.252/284: "#87–#95 e #98–#104 estão mesclados; #92, #96 e #97 são drafts fora da `main`". `CHANGELOG.md` l.115–122: seção "Drafts não mesclados (fora da main)" com backup em zip (#97) e Android S3a (#96); nenhuma outra menção a eles fora dessa seção. |
| 2 | `pipeline/` não existe mais na raiz e `PLANO.md` não aponta para caminhos inexistentes | ✓ VERIFIED | `ls pipeline` → não existe; `git ls-files pipeline` vazio (commit 74c1314 removeu os 7 arquivos). `grep -rn "pipeline/"` no repo (sem node_modules/.git) só acha `.planning/PROJECT.md:35`, que é o texto do requisito histórico, não um caminho consumido. `PLANO.md` l.7 traz a linha de status ("plano original, mantido como referência histórica") e não contém `projects/fincontrol`. `.planning/codebase/*` sem referências ao diretório. |
| 3 | `testes.yml` roda `ruff` no backend e um linter no frontend, e ambos passam na `main` | ✓ VERIFIED localmente / ? parte "na main" é humana | `testes.yml`: passo `ruff` (`ruff check . --output-format=github`) no job `backend` depois de `pip install --require-hashes -r requirements-dev.lock` e antes de `pytest`; passo `eslint` (`npm run lint`) no job `frontend` entre `npm ci --ignore-scripts` e `tsc`; jobs `backend`/`frontend`/`tauri` com nomes inalterados. Execução local: `uvx ruff==0.17.7 check .` → "All checks passed!" (exit 0); `npm run lint` (`eslint . --max-warnings 0`, Node 22.22.3) → exit 0. A execução real no GitHub Actions na `main` não é observável aqui → item de verificação humana. |
| 4 | `main.py` não tem imports de `JSONResponse` (ou outros) dentro de handlers | ✓ VERIFIED | `JSONResponse` importado uma vez, no topo (l.13), usado nos handlers l.135/146; `lembretes` no topo (l.17). Único import fora do topo é `from .webauthn_routes import router` (l.330), dentro de `if not MODO_DESKTOP:` no escopo de módulo (não em função), com comentário de motivo — e `ruff check .` com `PLC0415` ligada para `app/main.py` passa (a regra só flagra escopo de função/classe). |

**Score:** 4/4 truths verified (critério 3 depende de confirmação no GitHub para a cláusula "na main")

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
| `.planning/REQUIREMENTS.md` | 12–13, 42–43, 83–86 | PLAN-01/02, DEBT-05/06 ainda `[ ]` / `Pending` | ℹ️ Info | Bookkeeping do orquestrador; atualizar ao fechar a fase |
| `.planning/PROJECT.md` | 35 | Menciona `pipeline/` | ℹ️ Info | Texto histórico do requisito, não caminho consumido |
| `.planning/ROADMAP.md`, `.planning/state.json` | — | Alterações não commitadas na árvore (ROADMAP 3/3) | ℹ️ Info | Do orquestrador |

Nenhum marcador TBD/FIXME/XXX nos arquivos tocados (verificação de dívida sem ocorrências bloqueantes nos arquivos de código lidos). Nenhum stub detectado.

### Human Verification Required

#### 1. Workflow `Testes` verde na `main`

**Test:** Publicar a fase na `main` (a `main` local está 20 commits à frente de `origin/main`) e conferir a execução do workflow `Testes` no GitHub Actions.
**Expected:** `backend` (com o passo `ruff`), `frontend` (com o passo `eslint`) e `tauri` verdes.
**Why human:** O critério 3 do ROADMAP fala em "passam na `main`"; a execução no GitHub não é observável localmente. Localmente, ruff 0.17.7 e `npm run lint` saem 0 e o YAML está no lugar certo. Risco residual: diferenças de ambiente da CI (Node 22 "latest 22.x" vs 22.22.3 local; npm 10 da CI ignora `min-release-age`; passo "Locks em dia" recompila o lock com uv 0.13.10, que não foi reexecutado aqui).

### Gaps Summary

Nenhuma lacuna encontrada. Os quatro critérios de sucesso do ROADMAP são sustentados por evidência no código e em execuções locais; resta apenas a confirmação humana de que o workflow `Testes` fica verde na `main` real, o que determina o status `human_needed`.

---

_Verified: 2026-12-19T18:30:00Z_
_Verifier: Claude (gsd-verifier)_

## Resolução da verificação humana (2026-12-19)

Workflow `Testes` executado no GitHub Actions sobre o PR #106 (`gsd/phase-1`, run 50523435349): jobs `backend` (ruff), `frontend` (eslint, tsc, vitest, vite build) e `tauri` verdes. Observação: a evidência vem do PR, ainda não mesclado na `main`; o workflow `Security` falhou no mesmo PR por advisories novos em dependências já existentes (vite 7.x crítico, terser, 3 crates Rust), fora do escopo da fase 1 e a tratar em fases posteriores.
