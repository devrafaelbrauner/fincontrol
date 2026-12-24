---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 01
subsystem: infra
tags: [deploy, bash, age, backup, pip, require-hashes, preflight]

requires: []
provides:
  - "preflight.sh check recusa deploy sem FINCONTROL_BACKUP_PUBKEY válida e sem o binário age (SEC-05)"
  - "deploy.sh instala o backend com --require-hashes -r requirements.lock (SEC-08)"
  - "README/.env.example com o passo da chave age e do teste de backup+restore antes do 1º deploy"
  - "backend/tests/test_deploy_scripts.py (preflight em árvore temporária, deploy.sh estático, bash -n)"
affects: [06-06 CHANGELOG/release notes do aviso operacional, deploy da VPS]

actuals:
  tokens: 11000
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "Teste de script bash copiando-o para uma árvore temporária (RAIZ vem de BASH_SOURCE) com .env sintético e PATH controlado (age falso / PATH sem age)"

key-files:
  created: [backend/tests/test_deploy_scripts.py]
  modified: [deploy/preflight.sh, deploy/deploy.sh, deploy/.env.example, deploy/README.md]

key-decisions:
  - "A chave é validada só pelo formato ^age1[0-9a-z]+$, sem tamanho fixo (a pós-quântica do age 1.4 tem ~1959 caracteres)"
  - "O preflight lê só o arquivo backend/.env, nunca o ambiente do processo, e remove aspas que envolvem o valor inteiro (como o `source` do backup.sh)"
  - "O binário age é exigido já no preflight (antes do git pull/build) em vez de abortar tarde no backup.sh"
  - "Sem --no-deps no pip: o lock é completo e universal"

patterns-established:
  - "Mensagens de erro do preflight nunca imprimem o valor lido da chave"

requirements-completed: [SEC-05, SEC-08]

duration: 25min
completed: 2026-12-20
status: complete
plan_head_before: 66debd1307a9a2caf82f0783300e420380bcffe4
plan_head_after: 8a90a4b2f4581b6a937ea5449e60cc082e8850b8
commits: 3
---

# Phase 6 Plan 01: Preflight com chave age obrigatória e deploy com hashes Summary

**`preflight.sh check` falha incondicionalmente sem chave pública age válida e sem o binário `age`, e `deploy.sh` instala o backend só com `pip install --require-hashes -r requirements.lock`.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 3/3
- **Files modified:** 5 (1 criado)

## Accomplishments

- **SEC-05:** `validar()` lê `FINCONTROL_BACKUP_PUBKEY` do arquivo, tira aspas simples/duplas, e falha (acumulando com os demais erros) quando ausente, vazia, comentada, só no ambiente do processo ou fora de `^age1[0-9a-z]+$`. Aceita a chave clássica (age1+58) e a `age1pq1...` longa. `command -v age` também falha o check cedo. `gen` orienta `age-keygen`, onde colar a linha pública e manter a privada fora da VPS.
- **SEC-08:** `deploy.sh` passou a rodar `pip install -q --require-hashes -r requirements.lock`; o `requirements.txt` sem hash saiu do caminho da VPS.
- **Docs:** `.env.example` ganhou a linha ativa `FINCONTROL_BACKUP_PUBKEY=age1...` (placeholder que não passa na validação); README ganhou `age` nos pré-requisitos, geração da chave no passo 4, install com hashes, teste obrigatório de backup+restore antes do primeiro deploy e aviso do lock-out na primeira atualização (o preflight roda antes do `git pull`).
- **Testes:** 29 testes em `test_deploy_scripts.py` (preflight com `age` falso no PATH e com PATH sem `age`, `deploy.sh` estático, `bash -n` de `deploy/*.sh` e `scripts/versao.sh`, placeholder do `.env.example`).

## Task Commits

1. Task 1 (tracer): `c546811` feat(06-01): preflight exige FINCONTROL_BACKUP_PUBKEY age válida e binário age (SEC-05)
2. Task 2: `c9c85f6` feat(06-01): deploy.sh instala o backend com --require-hashes (SEC-08)
3. Task 3: `8a90a4b` docs(06-01): README e .env.example exigem a chave age e o teste de backup+restore

RED confirmado antes de cada edição de script (13 falhas no preflight; 1 falha no deploy_lock).

## Deviations from Plan

None - plano executado como escrito. Observação: o CHANGELOG não está em `files_modified` deste plano (a ameaça T-06-03 o cita junto de README/.env.example); o aviso operacional da primeira atualização fica no README e deve ser repetido nas notas de release/CHANGELOG pelo plano que o possui.

## Verification Run

- `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py -q -p no:randomly` → 29 passed; também no venv de ordem aleatória `/tmp/fcvenv12r` → 29 passed
- `/tmp/fcvenv12/bin/ruff check tests/test_deploy_scripts.py` → limpo
- `bash -n deploy/preflight.sh deploy/deploy.sh deploy/backup.sh deploy/csp-hash.sh` → ok; preflight também exercitado com `/bin/bash` 3.2 (macOS) com chave entre aspas
- `shellcheck -S warning deploy/preflight.sh` limpo; `deploy.sh` só tem o SC1090 já existente
- greps de aceitação: `command -v age`=1, `FINCONTROL_BACKUP_PUBKEY` em preflight.sh=4, linha de pip install=1, `^FINCONTROL_BACKUP_PUBKEY=` no .env.example=1, `age-keygen` no README=2, `require-hashes` no README=2

## Known Stubs

None.

## Threat Flags

None. (T-06-01..T-06-04 mitigados: o valor da chave nunca é impresso; testado.)

## Self-Check: PASSED

- backend/tests/test_deploy_scripts.py, deploy/preflight.sh, deploy/deploy.sh, deploy/README.md, deploy/.env.example: FOUND
- c546811, c9c85f6, 8a90a4b: FOUND em HEAD
