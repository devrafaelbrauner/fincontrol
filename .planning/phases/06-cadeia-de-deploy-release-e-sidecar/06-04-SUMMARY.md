---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 04
subsystem: sidecar-handshake
tags: [sec-12, hmac, so_exclusiveaddruse, uvicorn, sidecar]
requires: []
provides:
  - "desktop_guard.prova_de(token, nonce, porta) = HMAC-SHA256(token, \"{porta}:{nonce}\")"
  - "desktop.criar_socket(porta, *, windows, fabrica) e desktop.SAIDA_PORTA_OCUPADA = 4"
  - "desktop.main(): bind antes do app/inicializar(); uvicorn.Server(Config).run(sockets=[sock])"
affects: ["sidecar.rs (06-05)", "RuntimeBackend.kt (06-05)", ".github/workflows/release.yml smoke (06-05)"]
tech-stack:
  added: []
  patterns: ["socket pré-ligado entregue ao uvicorn.Server.run (mesmo padrão do android.py)", "ramo Windows provado com fábrica de socket falsa"]
key-files:
  created: []
  modified:
    - backend/app/desktop_guard.py
    - backend/app/desktop.py
    - backend/app/android.py
    - backend/tests/test_desktop_guard.py
    - backend/tests/test_desktop_modo.py
    - backend/tests/test_desktop_boot.py
    - backend/tests/test_android_boot.py
key-decisions:
  - "Porta ocupada: mensagem só com o número da porta e o tipo da exceção, exit 4, antes de importar app.db (nenhum banco criado)"
  - "criar_socket não chama listen(): o asyncio o faz em create_server(sock=...)"
status: complete
commits: 3
plan_head_before: 3a43859731297c4aa626aa1c67a5b6c0a513d2c3
plan_head_after: aa3f6966a909bbcc7be5c4db75649da1a09dde3b
actuals:
  tokens: 14000
  tasks: 3
  commits: 3
# SEC-12 parcial no marco: codigo verificado; bind exclusivo no Windows real pendente (06-VERIFICATION, human_needed)
requirements-completed: [SEC-12]
---

# Phase 6 Plan 04: SEC-12 Python (socket exclusivo + prova amarrada à porta) Summary

A guarda responde `HMAC-SHA256(token, "{porta}:{nonce}")` (vetores fixos conferidos) e o sidecar liga a porta num socket próprio (SO_EXCLUSIVEADDRUSE no Windows) antes de importar o app, entregando-o a `uvicorn.Server.run(sockets=[sock])`.

## Janela SEC-12 aberta

**O handshake está pela metade.** Com 06-04 aplicado e 06-05 ausente, a guarda emite `HMAC(token, "{porta}:{nonce}")` enquanto `sidecar.rs`, `RuntimeBackend.kt` e o smoke do `release.yml` ainda verificam `HMAC(token, nonce)`: o shell Tauri nunca chega a `pronto`, o APK `local` fica em `falhou` e o smoke de tag falha (pytest e `cargo test` seguem verdes).

- O **06-05 é obrigatório** antes de qualquer tag, release, build de APK ou merge/push para `main`.
- Nada deste plano pode ser publicado sozinho; o par 06-04 + 06-05 é um só marco SEC-12. O 06-06 deve conferir que ambos estão concluídos antes da bateria final.

## Tasks

| Task | Nome | Commit | Arquivos |
| ---- | ---- | ------ | -------- |
| 1 (tracer) | Prova HMAC amarrada à porta, vetores fixos, boot real | 66debd1 | desktop_guard.py, android.py (docstring), test_desktop_guard.py, test_android_boot.py, test_desktop_boot.py |
| 2 | criar_socket + Server.run(sockets=[sock]) + FILHO_BOOT reescrito | b51d02f | desktop.py, test_desktop_modo.py |
| 3 | Porta ocupada → exit 4 sem banco; 2º bind falha com sidecar no ar | aa3f696 | test_desktop_boot.py |

## Verificação executada

- `pytest tests/test_desktop_guard.py tests/test_desktop_modo.py tests/test_desktop_boot.py tests/test_android_boot.py -p no:randomly`: 157 passed; o mesmo conjunto em ordem aleatória (`/tmp/fcvenv12r`): 157 passed.
- `ruff check app tests`: All checks passed.
- Mutação (arquivo commitado copiado para /tmp, mutado, restaurado): guarda emitindo `HMAC(token, nonce)` → 7 testes de `test_desktop_guard.py` falham (inclui o vetor antigo 030ffc11…); `except OSError` do `main()` trocado → `test_porta_ocupada_sai_com_codigo_4` falha (exit 1 em vez de 4).
- O RED da Task 1 foi provado por mutação pós-commit, não por execução antes da implementação (testes e guarda editados no mesmo passo). O RED da Task 2 foi executado antes da implementação (7 falhas).
- Não validável localmente: ramo Windows real do SO_EXCLUSIVEADDRUSE (só com fábrica falsa aqui; execução real no smoke do windows-latest do release), Rust/Kotlin (06-05).

## Deviations from Plan

None - plan executed as written. Nota: `commits: 3` é a contagem dos commits próprios (por hash); `git rev-list ${plan_head_before}..HEAD` inclui commits de planos irmãos da wave 1 intercalados na mesma branch.

## Known Stubs

None.

## Threat Flags

None (superfícies cobertas por T-06-13, T-06-14, T-06-14b, T-06-15).
