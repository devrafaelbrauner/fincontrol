---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 06
subsystem: database
tags: [sqlite, triggers, migration, totp, sec-04]
requires:
  - phase: 05-03
    provides: totp_segredo.cifrar_legado (backfill em inicializar()) e slots totp_secret_enc / totp_secret_pendente_enc
provides:
  - "Migration aditiva 024_totp_cifrado.sql: gatilhos totp_sem_texto_plano_ins e totp_sem_texto_plano_upd em config"
  - "Qualquer escrita nova de totp_secret/totp_secret_pendente em claro (INSERT, upsert, UPDATE, renomear chave) levanta IntegrityError"
affects: [05-08]
status: complete
commits: 1
plan_head_before: c1106d4
plan_head_after: 74c2f6e
actuals:
  tokens: 4500
  tasks: 1
  commits: 1
tech-stack:
  added: []
  patterns:
    - "Migration só de gatilhos, com WHEN restrito às duas chaves planas: DELETE e outras chaves de config seguem livres"
    - "Texto plano legado só é semeado em banco construído com as migrations < 024 (fixture banco_antigo do 05-03)"
key-files:
  created: [backend/app/migrations/024_totp_cifrado.sql]
  modified: [backend/tests/test_totp_cifrado.py]
key-decisions:
  - "O gatilho de UPDATE usa BEFORE UPDATE OF chave, valor e testa NEW.chave, cobrindo também o rename de totp_secret_enc para o nome plano"
  - "O UPDATE de linha plana já existente é provado dentro de uma transação desfeita, derrubando o gatilho de INSERT só ali (uma linha plana não existe num banco com a 024)"
requirements-completed: [SEC-04]
---

# Phase 5 Plan 06: Migration 024 com gatilhos anti-texto-plano do TOTP Summary

Migration aditiva 024: dois gatilhos em `config` que fazem qualquer escrita nova do TOTP em texto plano falhar alto, sem tocar em linhas existentes, em DELETE nem nas demais chaves.

## Accomplishments

- `024_totp_cifrado.sql` com cabeçalho pt-BR (slots cifrados, backfill em Python, gatilhos, aviso de pré-deploy sobre chave Fernet estável/backup/rollback) e os dois gatilhos `RAISE(ABORT, 'TOTP em texto plano ...')`.
- Testes em `test_totp_cifrado.py`: INSERT e upsert das duas chaves planas bloqueados; UPDATE/rename bloqueados; outras chaves, `totp_secret_enc` e DELETE passam; 024 é a 24ª e última migration, aplicada duas vezes sem erro e registrada uma vez; o plano existente sobrevive à criação dos gatilhos e o backfill do 05-03 cifra e apaga com eles presentes.
- Os testes de boot de desktop/Android (que aplicam todas as migrations menos a última) passam executando a 024 de verdade.

## Verification run

- `ruff check .` limpo.
- `pytest tests/test_totp_cifrado.py tests/test_migracoes.py tests/test_desktop_boot.py tests/test_android_boot.py -q`: 82 passed.
- Aceitação por grep: `totp_sem_texto_plano` = 2, `RAISE(ABORT` = 2, `commit` = 0.
- Mutação (arquivo commitado copiado para /tmp, mutado, restaurado por `cp`): remover o `WHEN` do gatilho de INSERT faz o `INSERT` de qualquer chave abortar; a suíte do arquivo passa a dar erro em todos os testes (já na fixture `banco_limpo`), ou seja, a mutação é detectada. Arquivo restaurado, sem diff.
- Não rodei a suíte completa (gate do 05-08).

## Deviations from Plan

None - plan executed exactly as written. A fixture `banco_antigo` do 05-03 já filtrava `< "024"`, então nenhum teste existente precisou mudar.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: backend/app/migrations/024_totp_cifrado.sql
- FOUND: commit 74c2f6e
