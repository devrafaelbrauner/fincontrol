---
phase: 01-higiene-de-planejamento-e-gates-de-qualidade
plan: 03
subsystem: testing
tags: [eslint, react-hooks, ci, frontend, typescript-eslint]

requires:
  - phase: 01-02
    provides: "testes.yml, deploy/README.md e AGENTS.md já com o gate ruff e Python 3.12+"
provides:
  - "ESLint 10.16.0 lint-only no frontend (`npm run lint`, `--max-warnings 0`), só react-hooks/rules-of-hooks e exhaustive-deps"
  - "Passo `eslint` no job `frontend` de testes.yml, entre `npm ci` e `tsc`"
  - "Sparkline com useId antes do return antecipado + teste de regressão"
  - "Piso de Node coerente em engines, .npmrc, deploy/README.md e AGENTS.md (^20.19.0 || ^22.13.0 || >=24)"
affects: [fase-04-divida-main]

actuals:
  tokens: 90000
  tasks: 5
  commits: 3
plan_head_before: b0ff572
plan_head_after: 22af7388d80c429e8d911f80dd63d0255f3de5da

tech-stack:
  added: [eslint@10.16.0, "@eslint/js@10.0.1", typescript-eslint@8.75.0, eslint-plugin-react-hooks@7.1.1, globals@17.14.0 (todas dev, versão exata)]
  patterns: ["flat config explícita com só duas regras react-hooks (nunca reactHooks.configs.recommended da v7)", "eslint-disable-next-line sempre com motivo na linha acima"]

key-files:
  created:
    - frontend/eslint.config.js
    - frontend/src/components/graficos.test.tsx
  modified:
    - frontend/package.json
    - frontend/package-lock.json
    - frontend/.npmrc
    - frontend/src/components/graficos.tsx
    - frontend/src/pages/Analises.tsx
    - frontend/src/pages/Calendario.tsx
    - frontend/src/pages/Compromissos.tsx
    - frontend/src/pages/Dashboard.tsx
    - frontend/src/pages/Recursos.tsx
    - frontend/src/pages/Importar.tsx
    - frontend/src/pages/Login.tsx
    - .github/workflows/testes.yml
    - deploy/README.md
    - AGENTS.md

key-decisions:
  - "ESLint 10 (decisão do usuário na Task 1), com confirmação de que a VPS roda Node 22.22 (>= 22.13); engines.node sobe para ^20.19.0 || ^22.13.0 || >=24"
  - "Pacotes de lint aprovados pelo usuário (Task 2) e instalados com --ignore-scripts --save-exact"
  - "Só rules-of-hooks e exhaustive-deps de react-hooks; preserve-caught-error desligada (tsconfig lib ES2020)"

patterns-established:
  - "Gate de lint nasce verde: config explícita + correções no mesmo plano antes de ligar o passo na CI"

requirements-completed: [DEBT-05]

duration: 20min
completed: 2026-12-19
status: complete
---

# Phase 1 Plan 03: ESLint como gate de CI no frontend Summary

**ESLint 10.16.0 lint-only (`npm run lint`, `--max-warnings 0`, só `rules-of-hooks` + `exhaustive-deps`) ligado no job `frontend` do `Testes`; bug real de ordem de hooks em `Sparkline` corrigido e travado por teste; 3 erros e 6 avisos restantes zerados sem tocar lógica.**

## Performance

- **Duration:** ~20 min
- **Completed:** 2026-12-19
- **Tasks:** 5 (2 checkpoints resolvidos pelo orquestrador + 3 de execução)
- **Files modified:** 16

## Accomplishments
- `frontend/eslint.config.js` (flat config) + script `lint` + 5 devDependencies exatas; lock regenerado só pelo npm (`npm ci --dry-run` confirma lock em dia).
- `Sparkline`: `useId()` movido para antes do `return` antecipado (`react-hooks/rules-of-hooks` acusava `graficos.tsx:204`).
- 5 avisos `exhaustive-deps` (gatilho `versao` de `useAtualizacao`, nunca lido no corpo — conferido) silenciados com `eslint-disable-next-line` + motivo; `Importar.tsx` (2 `no-useless-escape` + 1 índice não usado) e `Login.tsx` (`[]` → `[local]`) corrigidos.
- Passo `eslint` (`npm run lint`) entre `npm ci --ignore-scripts` e `tsc` em `testes.yml`; jobs não renomeados.
- Docs de Node alinhados (`deploy/README.md`, `AGENTS.md`, `.npmrc`); AGENTS.md não diz mais que o ESLint não está instalado.

## Task Commits

1. **Tasks 1–2** (checkpoints decision/human-verify): resolvidos pelo usuário/orquestrador antes da execução, sem commit.
2. **Task 3: tracer — ESLint, config, script e Sparkline** - `86292db` (feat)
3. **Task 4: 5 avisos `versao`** - `ddcc985` (chore)
4. **Task 5: lint zerado, CI e docs de Node** - `22af738` (ci)

## Verificação executada

- `cd frontend && npm run lint` → sai 0 (sem erros nem avisos).
- `npx tsc --noEmit` → sai 0.
- `npx vitest run src/components/graficos.test.tsx src/components/graficos.test.ts src/pages/Login.test.tsx` → passam (graficos 22 testes; Login+graficos.test.tsx 19).
- Prova por stdin: `rules-of-hooks` dispara em hook após return antecipado (gate ligado).
- Antes da correção: `eslint src/components/graficos.tsx` falhava com `rules-of-hooks` em 204 e o teste de regressão 3→1→3 falhava (`:r2:` ≠ `:r1:`); após a correção ambos passam.
- Ordem `npm ci` < `eslint` < `tsc` em testes.yml e YAML parseável (pyyaml via uv); checagem de coerência dos docs de Node passou.

## Files Created/Modified
Ver frontmatter. Nenhuma linha de lógica de produção mudou além de: posição do `useId`, dois escapes de regex, um parâmetro de índice e o array de dependências de `Login`.

## Decisions Made
Ver `key-decisions`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Teste de regressão do plano não reproduzia o bug**
- **Found during:** Task 3
- **Issue:** O teste proposto (1 → 3 valores, esperando "Rendered more hooks…") passa mesmo sem a correção: o React 18 trata um componente sem hooks no render anterior como montagem (`current.memoizedState === null`) e não lança; na direção inversa também não lança (a detecção de "fewer hooks" exige ao menos um hook no render atual). O efeito real do bug é o `useId` ser descartado ao passar pela saída antecipada e recriado depois, trocando o id do gradiente.
- **Fix:** Mantido o caso 1 → 3 (não lança) e adicionado o caso 3 → 1 → 3, que afirma que o id do `linearGradient` é estável. Confirmado que falha sem a correção e passa com ela.
- **Files modified:** frontend/src/components/graficos.test.tsx
- **Commit:** 86292db

**2. [Rule 2 - consistência] Comentário do `frontend/.npmrc`** citava só o piso do Vite (22.12); passou a citar também o do ESLint 10 e a regra de `engines`.
- **Commit:** 22af738

### Observações
- O baseline medido no repositório antes das correções foi 4 erros + 6 avisos (bate com a pesquisa: 1 em `graficos.tsx`, 3 restantes após Task 3).
- `npm warn deprecated glob@11.1.0` na instalação vem de `workbox-build` (dependência pré-existente de `vite-plugin-pwa`), não dos pacotes de lint; fora de escopo.

## Issues Encountered
Nenhum bloqueio.

## Known Stubs
None.

## Threat Flags
None — nenhum endpoint, caminho de auth ou acesso a arquivo novo; só devDependencies fixadas e um passo de CI sem secrets.

## Human end-of-phase checks (pendentes, não executados)
- Primeira execução verde do workflow `Testes` na `main` (jobs `backend` com `ruff`, `frontend` com `eslint`, `tauri`), sem renomear jobs.
- Na VPS, `node --version` ≥ 22.13 antes do próximo deploy (usuário já informou Node 22.22; reconfirmar no deploy, pois `deploy.sh` roda `npm ci --include=dev` com `engine-strict`).

## Next Phase Readiness
DEBT-05 (frontend e backend) cumprido, restando a confirmação do CI na `main`. Plano 01-03 é o último da fase 1.

## Self-Check: PASSED
- FOUND: frontend/eslint.config.js, frontend/src/components/graficos.test.tsx
- FOUND commits: 86292db, ddcc985, 22af738
