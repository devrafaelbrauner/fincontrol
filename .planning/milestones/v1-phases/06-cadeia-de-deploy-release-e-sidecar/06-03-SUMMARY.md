---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 03
subsystem: release-pipeline
tags: [sec-11, release, cargo-lock, latest-json, versao-sh]
requires: []
provides:
  - latest-json.mjs estrito (plataforma repetida falha; MSI > NSIS explícito)
  - versao.sh com Cargo.lock como quinto espelho
  - release.yml com `tauri build -- --locked` x3 e portão da guarda travado por testes
affects: [release.yml (06-05 edita a linha do smoke depois), backend/tests]
tech-stack:
  added: []
  patterns: [teste de script bash em árvore temporária, execução do `run` real de um passo de workflow]
key-files:
  created:
    - frontend/scripts/latest-json.test.mjs
    - backend/tests/test_release_versao.py
  modified:
    - frontend/scripts/latest-json.mjs
    - scripts/versao.sh
    - backend/tests/test_versao.py
    - .github/workflows/release.yml
decisions:
  - "Só candidatos assinados concorrem; um .msi sem .sig não esconde mais um NSIS assinado (mudança deliberada do CONTEXT)"
  - "Dois assets assinados do mesmo tipo na mesma plataforma => exit 1 antes de qualquer writeFileSync"
  - "Entrada do Cargo.lock ancorada em `[[package]]\\nname = \"fincontrol\"\\nversion` (nunca a primeira `version =`)"
requirements-completed: [SEC-11]
status: complete
actuals:
  tokens: 14000
  tasks: 3
  commits: 3
plan_head_before: 45731e15f17578b04fee449c2d5dbabd185b9fc2
plan_head_after: 00e0b5f
---

# Phase 6 Plan 03: SEC-11 (--locked, Cargo.lock, latest-json) Summary

`tauri build -- --locked` nas três invocações do release, `versao.sh` mantendo o `Cargo.lock` sincronizado e conferido, e `latest.json` que falha em plataforma repetida em vez de sobrescrever.

## Tasks

| Task | Commit | O que mudou |
|------|--------|-------------|
| 1 (tracer) latest-json | 53aff94 | seleção explícita por (plataforma, tipo); 2+ assinados do mesmo tipo => exit 1 sem escrever; MSI > NSIS com descarte registrado; 7 testes vitest como CLI |
| 2 versao.sh + Cargo.lock | fbf7398 | `CARGO_LOCK` como 4º argumento dos dois heredocs Python; escrita e conferência; `test_cargo_lock_espelha_o_version`; 7 testes em árvore temporária |
| 3 release.yml --locked + guarda | 00e0b5f | `-- --locked` x3; testes estáticos (`needs`, contagem de invocações) e 7 casos que EXECUTAM o `run` real da guarda |

Nota: o commit do 06-03 foi feito sobre a base compartilhada `45731e1`; `commits: 3` conta só os commits `(06-03)` (a árvore tem commits concorrentes de planos irmãos).

## Verificação executada

- `cd frontend && npx vitest run scripts/latest-json.test.mjs` — 7/7 (RED observado antes da edição: 3 falhas nos casos MSI>NSIS descartado, dois MSI, dois .app.tar.gz).
- `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_versao.py tests/test_release_versao.py -q -p no:randomly` — 29 passed; também no venv de ordem aleatória `/tmp/fcvenv12r` — 29 passed. RED observado antes de editar versao.sh (6 falhas) e antes de editar release.yml (`test_todo_tauri_build_usa_locked`).
- `ruff check .` (backend) — limpo. `bash -n scripts/versao.sh && bash scripts/versao.sh` — exit 0 na árvore real. `actionlint .github/workflows/release.yml` — exit 0. `grep -v '^ *#' release.yml | grep -c -- "-- --locked"` = 3.
- Mutação da guarda (feita sobre uma cópia em /tmp, sem tocar a árvore compartilhada): substituir `[ "$base" != "$versao" ]` por `false` derruba o caso `tag-diverge`; trocar `bash scripts/versao.sh` por `true` derruba 3 casos (Cargo.toml/Cargo.lock divergentes e outro); remover um `-- --locked` derruba `test_todo_tauri_build_usa_locked`.
- Rust/cargo não rodado (cargo não instalado): `--locked` real só se valida no CI.

## Deviations from Plan

None - plano executado como escrito. Dois testes extras de versao.sh (vizinho com versão diferente no lock) além dos listados.

## Known Stubs

None.

## Threat Flags

None. T-06-09..T-06-12 cobertos: `needs`/versao.sh travados por teste, `--locked` x3, latest-json estrito, lock sincronizado. O estado SEC-12 (handshake) segue meio-trocado até o 06-05; a linha do smoke do release.yml não foi tocada.

## Self-Check: PASSED

Arquivos criados e commits 53aff94, fbf7398, 00e0b5f existem em main.
