---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 06
subsystem: docs-and-final-battery
tags: [docs, changelog, validation, sec-05, sec-08, sec-09, sec-10, sec-11, sec-12]
requires: ["06-01", "06-02", "06-03", "06-04", "06-05"]
provides:
  - "CHANGELOG `[Não lançado]`: nota de upgrade da VPS (age + FINCONTROL_BACKUP_PUBKEY antes do próximo deploy.sh), --require-hashes, dependabot.yml, --locked, Cargo.lock no versao.sh, latest.json estrito, SO_EXCLUSIVEADDRUSE e prova {porta}:{nonce}, regra do marco SEC-12"
  - "README: validação do release com tag vX.Y.Z-rc.N; Cargo.lock como espelho de versão"
  - "AGENTS.md, TAREFAS_PENDENTES.md e CONCERNS.md alinhados com a fase 6"
  - "06-VALIDATION.md validado com os resultados reais da bateria final"
affects: []
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified:
    - CHANGELOG.md
    - README.md
    - AGENTS.md
    - TAREFAS_PENDENTES.md
    - .planning/codebase/CONCERNS.md
    - .planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-VALIDATION.md
    - frontend/src-tauri/Cargo.toml
    - backend/tests/test_desktop_boot.py
key-decisions:
  - "Descrições da prova antiga (HMAC só do nonce) corrigidas em Cargo.toml (comentário), test_desktop_boot.py (docstring), CHANGELOG e TAREFAS_PENDENTES; o pytest test_prova_porta_nonce.py já vigia essas formas"
  - "`node --test` não é aplicável a `latest-json.test.mjs` (importa vitest); o teste Node roda pelo vitest, que a CI usa"
status: complete
commits: 2
plan_head_before: 1e1652b5e05ac80d6a3ea20a7884aa2df6dde65b
plan_head_after: 528c4d164c3b40d05239b0495aa3d610fc1036f9
actuals:
  tokens: 11000
  tasks: 2
  commits: 2
# SEC-12 parcial no marco (ver 06-04/06-05); demais requisitos verificados
requirements-completed: [SEC-05, SEC-08, SEC-09, SEC-10, SEC-11, SEC-12]
---

# Phase 6 Plan 06: Documentação e bateria final Summary

Operação e contribuição documentadas (upgrade da VPS, marco SEC-12, validação com `-rc`) e bateria final da fase 6 verde em todos os comandos locais, com o Rust provado na CI do windows-latest.

## Tasks

| # | Tarefa | Commit |
|---|--------|--------|
| 1 | CHANGELOG, README, AGENTS, TAREFAS_PENDENTES, CONCERNS e as descrições antigas da prova | 3d1135f |
| 2 | Bateria final e 06-VALIDATION.md com resultados reais | 528c4d1 |

### Documentação

- **Nota de upgrade (CHANGELOG, Segurança, em destaque):** a VPS que já existe precisa de `age` instalado e `FINCONTROL_BACKUP_PUBKEY` (sem aspas) no `backend/.env` **antes** do próximo `deploy.sh`, porque o `preflight.sh check` roda antes do `git pull`; segue o passo do `deploy/README.md` (gerar a chave, backup + restore). O deploy passa a instalar com `--require-hashes`.
- **Regra do marco SEC-12 (CHANGELOG, README, AGENTS, TAREFAS_PENDENTES):** app desktop e APK `local` regerados juntos (`apk-local.sh`); a verificação humana do APK segue pendente; o bind exclusivo no Windows só se prova numa tag de pré-release `vX.Y.Z-rc.N` (job `build` do windows-latest).
- Descrições obsoletas da prova (`Cargo.toml:43`, `CHANGELOG.md` linha da prova de prontidão e do smoke, `TAREFAS_PENDENTES.md:151`, docstring de `test_desktop_boot.py`) atualizadas para `HMAC-SHA256(token, "{porta}:{nonce}")`.
- TAREFAS_PENDENTES: `min-release-age` do npm 10 ignorado, regeneração dos locks nos PRs do Dependabot em pip, exceção do `actionlint` em `wheels-android.yml:93` (SC2035, pré-existente), validação humana do SEC-12. CONCERNS: item da porta do sidecar marcado "Mitigado na fase 6", com o risco residual (janela escolha-de-porta/bind; socket do Rust deferido).

## Bateria final (comandos reais, todos exit 0)

Pré-requisito conferido: 06-04 e 06-05 com `status: complete` (par SEC-12 inteiro).

| Comando | Resultado |
|---------|-----------|
| `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q -p no:randomly` | 1076 passed, 1 skipped (linha de base 976/1) |
| `/tmp/fcvenv12r/bin/python -m pytest tests -q -p randomly --randomly-seed=1`, `2`, `3` | 1076 passed, 1 skipped em cada seed |
| `/tmp/fcvenv12r/bin/python -m pytest tests -k desktop -q -p randomly --randomly-seed=1`, `2`, `3` | 131 passed, 946 deselected em cada seed |
| `/tmp/fcvenv12/bin/python -m ruff check . --output-format=concise` | All checks passed |
| `npm run lint` / `npx tsc --noEmit` | exit 0 / exit 0 |
| `npx vitest run` | 27 arquivos, 332 passed (inclui `scripts/latest-json.test.mjs`: 7) |
| `bash -n` `deploy/{preflight,deploy,backup,csp-hash}.sh`, `scripts/versao.sh`, `frontend/scripts/*.sh` | exit 0 |
| `shellcheck -S warning deploy/preflight.sh scripts/versao.sh` | exit 0 |
| `actionlint release.yml testes.yml security.yml` | exit 0 |
| `bash scripts/versao.sh` | 1.2.1 coerente (package.json, Xcode, Cargo.toml, Cargo.lock) |
| `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` | ok |

Nenhuma falha na bateria, nenhum código de produção alterado.

### Evidência Rust do 06-05

Workflow `Testes`, run **50650919508**, branch `gsd/phase-6` (PR #112), SHA `1e1652b`: conclusion `success`. Job `tauri` (windows-latest, rustc 1.100.1): `cargo test --locked` → `running 15 tests ... 15 passed; 0 failed`, incluindo `prova_confere_com_hmac_do_python`, `prova_de_outra_porta_e_recusada`, `prova_do_protocolo_antigo_e_recusada` e `prova_errada_e_recusada`. Jobs `backend` e `frontend` também `success`. Os commits deste plano mexem só em docs, um comentário do `Cargo.toml` e uma docstring de teste; o `Cargo.lock` não mudou.

## NÃO validado localmente (registrado como manual/CI, nenhum marcado verde)

- Smoke do executável congelado no Windows e 2º bind recusado (WSAEACCES): só no `release.yml`, numa tag `vX.Y.Z-rc.N`.
- APK `local` abre e chega a `pronto`: `bash frontend/scripts/apk-local.sh debug`, instalar, abrir; logcat sem token/nonce/prova.
- VPS real: instalar `age`, chave, backup + restore e primeiro `deploy.sh` com `--require-hashes`.
- `node --test` não se aplica ao `latest-json.test.mjs` (usa `vitest`); o teste roda pelo vitest, como na CI.

## Deviations from Plan

None - plan executed exactly as written. O README ganhou também a menção do `Cargo.lock` na lista de espelhos de versão, e AGENTS.md na lista de espelhos da seção de release (ficaria falso sem isso).

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: CHANGELOG.md, README.md, AGENTS.md, TAREFAS_PENDENTES.md, .planning/codebase/CONCERNS.md, 06-VALIDATION.md
- FOUND commits: 3d1135f, 528c4d1
