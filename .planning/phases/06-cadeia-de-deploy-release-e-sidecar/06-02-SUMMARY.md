---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 02
subsystem: ci-supply-chain
tags: [dependabot, github-actions, tauri-signing, static-tests]
requires: []
provides:
  - ".github/dependabot.yml (actions, cargo, npm, pip; semanal, agrupado)"
  - "backend/tests/test_cadeia_release.py: violacoes(wf) + testes de dependabot e do escopo da chave de assinatura"
affects: [".github/workflows/release.yml (somente leitura)"]
tech-stack:
  added: []
  patterns: ["yaml.safe_load + varredura recursiva de árvore", "mutantes sintéticos sobre deepcopy do workflow real"]
key-files:
  created: [".github/dependabot.yml", "backend/tests/test_cadeia_release.py"]
  modified: []
key-decisions:
  - "ignore de pydantic-core/cryptography no pip é redundante com exclude-paths, mas também silencia PRs desses dois no requirements.txt (subir à mão com os locks); documentado no YAML"
  - "violacoes() aceita só jobs.<job>.steps[i].env.{TAURI_SIGNING_PRIVATE_KEY,_PASSWORD} em passo com `tauri build`, sem pip install/pyinstaller, fora dos jobs guarda e release"
status: complete
commits: 2
actuals:
  tokens: 9000
  tasks: 2
  commits: 2
requirements-completed: [SEC-09, SEC-10]
---

# Phase 6 Plan 02: Dependabot e trava da chave de assinatura Summary

dependabot.yml semanal e agrupado nos 4 ecossistemas (pins exatos do Tauri, Android e dtolnay/rust-toolchain protegidos) e um verificador `violacoes()` que trava, por teste com 13 mutantes, a chave de assinatura do updater só no passo `tauri build`.

## Tasks

| Task | Nome | Commit | Arquivos |
| ---- | ---- | ------ | -------- |
| 1 (tracer) | dependabot.yml + testes (RED: 6 falhas sem o arquivo; GREEN: 6 passam) | 3a43859 | .github/dependabot.yml, backend/tests/test_cadeia_release.py |
| 2 | Escopo da chave de assinatura (SEC-10) | f3ca778 | backend/tests/test_cadeia_release.py |

## Verificação executada

- `pytest tests/test_cadeia_release.py -q -p no:randomly` (venv 3.12): 22 passed; também 22 passed em ordem aleatória (`/tmp/fcvenv12r`).
- `ruff check .` (backend): limpo; arquivo de teste formatado com `ruff format`.
- `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml`: `ok -- validation done`.
- `grep -c package-ecosystem .github/dependabot.yml` = 4; `grep -c "TAURI_SIGNING_PRIVATE_KEY:" release.yml` = 2.
- `actionlint` não rodado: `release.yml` não foi editado por este plano.

## Deviations from Plan

None - plan executed exactly as written. Task 2 não teve fase RED real (o release.yml já estava correto, como o plano prevê); o valor está nos mutantes, todos reprovados.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- .github/dependabot.yml e backend/tests/test_cadeia_release.py existem; commits 3a43859 e f3ca778 existem no histórico.
