---
phase: 06-cadeia-de-deploy-release-e-sidecar
plan: 05
subsystem: sidecar-handshake
tags: [sec-12, hmac, sidecar, tauri, android, release-smoke]
requires: ["06-04"]
provides:
  - "sidecar.rs: prova_valida(token, porta, nonce, prova) e resposta_valida(corpo, token, porta, nonce) sobre HMAC-SHA256(token, \"{porta}:{nonce}\"), recusando o protocolo antigo"
  - "RuntimeBackend.kt (APK local): saudavel(porta) confere HMAC(token, \"$porta:$nonce\")"
  - "release.yml: smoke confere a prova com {porta}:{nonce} e exige que um 2º bind (SO_REUSEADDR) na porta do sidecar falhe"
  - "backend/tests/test_prova_porta_nonce.py: guarda de deriva Python x Rust x Kotlin x smoke (executa os payloads do smoke)"
affects: ["06-06"]
tech-stack:
  added: []
  patterns: ["vetores fixos no Rust conferidos por pytest contra prova_de", "payloads do workflow extraídos do YAML e executados no pytest nos dois sentidos"]
key-files:
  created:
    - backend/tests/test_prova_porta_nonce.py
  modified:
    - frontend/src-tauri/src/sidecar.rs
    - frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt
    - .github/workflows/release.yml
key-decisions:
  - "Vetores Rust para as portas 52431, 49152, 1 e 65535 mais PROVA_ANTIGA (HMAC só do nonce) fixos em sidecar.rs; o pytest recalcula todos com prova_de"
  - "O 2º bind do smoke vai em heredoc PY_BIND com `|| { echo ...; exit 1; }`; OSError no 2º bind = sucesso (EADDRINUSE no macOS, WSAEACCES no Windows)"
status: complete
commits: 3
plan_head_before: 1a43c15e8394f3219276441ca4a898db77f17b7c
plan_head_after: d69ad279c2666a53443aec77d4e468c3106fc2d4
actuals:
  tokens: 5400
  tasks: 3
  commits: 3
# SEC-12 parcial no marco: codigo verificado; APK local e smoke no Windows real pendentes (06-VERIFICATION, human_needed)
requirements-completed: [SEC-12]
---

# Phase 6 Plan 05: SEC-12 verificadores (Rust, Kotlin, smoke) Summary

Rust, Kotlin e o smoke do release passam a exigir `HMAC-SHA256(token, "{porta}:{nonce}")` e a recusar a prova do protocolo antigo e a de outra porta; o smoke ainda prova que um 2º bind na porta do sidecar falha.

## Janela SEC-12 fechada

A janela aberta pelo 06-04 (guarda Python já emitindo `{porta}:{nonce}`, verificadores antigos) está **fechada** com este plano: os quatro lugares do protocolo (guarda Python, `sidecar.rs`, `RuntimeBackend.kt`, smoke do `release.yml`) usam a mesma mensagem canônica, cruzados por `test_prova_porta_nonce.py`.

**Regra:** 06-04 e 06-05 são um só marco SEC-12. Só podem ser mergeados em `main`, taggeados e empacotados (desktop e APK `local`) **juntos**; nenhuma tag, release, APK ou push com só um dos dois.

## Tasks

| # | Tarefa | Commit |
|---|--------|--------|
| 1 | `sidecar.rs` verifica a prova com porta, recusa a antiga; vetores + testes Rust; pytest cruza Rust x Python | 4132eb0 |
| 2 | `RuntimeBackend.kt` confere `"$porta:$nonce"`; testes de deriva Kotlin | 88eda88 |
| 3 | smoke do `release.yml`: prova com porta (4º argumento) + `PY_BIND`; payloads executados no pytest | d69ad27 |

## Verificação realmente executada

- RED antes de cada edição: 7 falhas (Rust) e 2 (Kotlin) e 8 (smoke) contra o HEAD anterior; GREEN depois.
- `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_prova_porta_nonce.py tests/test_desktop_guard.py tests/test_cadeia_release.py tests/test_release_versao.py -q -p no:randomly`: 116 passed.
- `tests/test_prova_porta_nonce.py` em ordem aleatória (`/tmp/fcvenv12r`): 17 passed.
- `ruff check` e `ruff format --check` no arquivo novo: limpos. `actionlint .github/workflows/release.yml`: sem achados.
- Mutações (commit primeiro, cp para /tmp, mutar, restaurar por cp; árvore voltou limpa): (M1) smoke com HMAC só do nonce, 2 testes falham; (M2) lógica do 2º bind invertida, falha; (M3) `prova_valida` Rust voltando a `nonce.as_bytes()`, falha; (M4) um vetor Rust adulterado, falha; (M5) Kotlin sem a porta, falha. Todas pegas.

## NÃO validado localmente

- **Rust:** `cargo` não está instalado; `cargo test --locked prova` (inclui `prova_do_protocolo_antigo_e_recusada`, `prova_de_outra_porta_e_recusada`) **não foi executado**. Só os vetores e a mensagem foram conferidos por pytest (texto do Rust contra `prova_de`).
- **Job `tauri` (windows-latest) de `testes.yml`: resultado NÃO lido.** `gh` funciona e `gh run list` responde, mas não existe run para o HEAD deste plano (`d69ad27`): os commits não foram empurrados. O orquestrador deve empurrar e ler o job `tauri` desse commit antes de declarar o Rust verde.
- **Smoke do Windows (WSAEACCES no 2º bind) e do release:** só roda em tag; validar com uma tag de pré-release `vX.Y.Z-rc.N` (documentação no 06-06).
- **Kotlin/APK:** sem build Android aqui. Mantida a `<human-check>` do plano: regerar o APK `local` com `bash frontend/scripts/apk-local.sh debug`, instalar e abrir; o estado deve ir a `pronto` (não `falhou`) e o logcat não pode mostrar token, nonce nem prova. Pendente para o verificador de fim de fase.

## Deviations from Plan

None - plan executed exactly as written. O smoke nomeia o vetor extra `PROVA_1`/`PROVA_65535` além do mínimo do plano (portas limite), conforme a seção de vetores do PATTERNS.

## Itens fora do escopo (não alterados)

Comentários/textos que ainda descrevem a prova antiga e não estavam em `files_modified`: `frontend/src-tauri/Cargo.toml:43` (comentário), `CHANGELOG.md:66`, `TAREFAS_PENDENTES.md:151`, docstring de `backend/tests/test_desktop_boot.py:4`. Candidatos ao plano 06-06 (documentação).

## Known Stubs

None.

## Threat Flags

None. Nenhuma superfície nova: o smoke abre um socket de teste em loopback no runner, sem rede externa nem segredo.

## Self-Check: PASSED

- FOUND: backend/tests/test_prova_porta_nonce.py, frontend/src-tauri/src/sidecar.rs, RuntimeBackend.kt, .github/workflows/release.yml
- FOUND commits: 4132eb0, 88eda88, d69ad27
