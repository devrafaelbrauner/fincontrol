---
phase: "1"
slug: "higiene-de-planejamento-e-gates-de-qualidade"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-19"
---

# Phase 1 — Validation Strategy

> Contrato de validação da fase para amostragem de feedback durante a execução. Derivado de `## Validation Architecture` em `01-RESEARCH.md`.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (backend), vitest ^4.1 + jsdom (frontend); lint: ruff 0.17.7, ESLint 10.16.0 |
| **Config file** | backend: `ruff.toml` (novo, Wave 0), sem `pytest.ini`; frontend: `eslint.config.js` (novo, Wave 0) |
| **Quick run command** | `cd backend && ruff check .` ; `cd frontend && npm run lint` |
| **Full suite command** | `cd backend && python -m pytest tests -q` ; `cd frontend && npx tsc --noEmit && npx vitest run && npx vite build` |
| **Estimated runtime** | ~120 seconds |

---

## Sampling Rate

- **After every task commit:** `ruff check .` ou `npm run lint` (segundos) + o teste do arquivo tocado
- **After every plan wave:** pytest completo do backend e `tsc` + vitest do frontend
- **Before `/gsd:verify-work`:** lints verdes, suítes verdes e execução verde do workflow `Testes` no GitHub
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 1-01-02 | 01 | 1 | PLAN-01 | — | N/A | doc check | `<automated>` da Task 2 de `01-01-PLAN.md` (#99–#104 `[x]`, SHAs batem com `git log main`) | ✅ | ⬜ pending |
| 1-01-03 | 01 | 1 | PLAN-02 | — | N/A | doc check | `<automated>` da Task 3 de `01-01-PLAN.md` (`pipeline/` ausente, sem referência quebrada) | ✅ | ⬜ pending |
| 1-02-02 | 02 | 1 | DEBT-06 | T-01-SC | ruff fixado com hash no lock | lint | `cd backend && ruff check app/main.py` (regra `PLC0415` só ali) | ❌ W0 | ⬜ pending |
| 1-02-03 | 02 | 1 | DEBT-05 | — | N/A | lint + unit | `cd backend && ruff check . && python -m pytest <testes tocados> -q` | ❌ W0 | ⬜ pending |
| 1-02-04 | 02 | 1 | DEBT-05 | — | N/A | lint + inspeção | `grep -nE "ruff check" .github/workflows/testes.yml` | ❌ W0 | ⬜ pending |
| 1-03-03 | 03 | 2 | DEBT-05 | T-01-SC | pacotes de lint conferidos antes do install | lint + unit | `cd frontend && npm run lint && npx vitest run src/components/graficos.test.tsx` | ❌ W0 | ⬜ pending |
| 1-03-04 | 03 | 2 | DEBT-05 | — | N/A | lint | `cd frontend && npm run lint` | ❌ W0 | ⬜ pending |
| 1-03-05 | 03 | 2 | DEBT-05 | — | N/A | lint + tsc + unit | `cd frontend && npm run lint && npx tsc --noEmit && npx vitest run` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky. Os comandos exatos e `<fails_when>` vivem nos `<automated>` de cada PLAN.md.*

---

## Wave 0 Requirements

- [ ] `backend/ruff.toml`
- [ ] `frontend/eslint.config.js` + script `lint` em `package.json`
- [ ] `ruff` em `requirements-dev.txt`/`.lock`; devDependencies de lint em `package.json`/`package-lock.json`
- [ ] `frontend/src/components/graficos.test.tsx` — regressão do `useId` em `Sparkline`
- Instalação: `npm ci --ignore-scripts` (frontend), `pip install --require-hashes -r requirements-dev.lock` (backend)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Lint "passa na `main`" | DEBT-05 | Só a primeira execução do GitHub Actions prova | Após merge, conferir execução verde do workflow `Testes` na `main` |
| Piso de Node na VPS vs ESLint 10 | DEBT-05 | Versão de Node da VPS não é observável daqui | Decisão em `01-03` Task 1; conferir `node -v` na VPS |
| Legitimidade de `ruff`, `eslint`, `typescript-eslint`, `globals` (SUS: too-new) | DEBT-05 | Auditoria de supply chain | Checkpoints `human-verify` em `01-02` Task 1 e `01-03` Task 2 |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
