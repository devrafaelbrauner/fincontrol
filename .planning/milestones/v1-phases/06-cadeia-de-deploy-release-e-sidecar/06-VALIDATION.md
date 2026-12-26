---
phase: "6"
slug: "cadeia-de-deploy-release-e-sidecar"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-20"
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (backend, venv `/tmp/fcvenv12`; seeds aleatórios em `/tmp/fcvenv12r`), vitest 4.1.11 (frontend + `scripts/latest-json.test.mjs`), `cargo test --locked` (Rust, só no job tauri do windows-latest) |
| **Config file** | `backend/ruff.toml`, `frontend/vite.config.ts` (sem bloco `test`), `.github/workflows/testes.yml` — nenhuma instalação nova |
| **Quick run command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py tests/test_cadeia_release.py tests/test_release_versao.py tests/test_versao.py tests/test_desktop_guard.py tests/test_prova_porta_nonce.py -q -p no:randomly` |
| **Full suite command** | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q -p no:randomly` e `cd frontend && npx vitest run` (o agente principal roda uma vez no fim; plano 06-06) |
| **Estimated runtime** | quick ~30 s; full backend ~2–3 min; frontend ~1 min |

---

## Sampling Rate

- **After every task commit:** o arquivo de teste tocado (`-k` do requisito), < 30 s
- **After every plan wave:** quick run command + `cd frontend && npx vitest run scripts/latest-json.test.mjs` + `tests/test_desktop_modo.py tests/test_desktop_boot.py tests/test_android_boot.py`
- **Before `/gsd:verify-work`:** suíte completa (backend fixa + seeds 1–3, frontend), `actionlint .github/workflows/release.yml .github/workflows/testes.yml .github/workflows/security.yml` (exceção conhecida: `wheels-android.yml:93` SC2035, pré-existente e fora do escopo; registrada em TAREFAS_PENDENTES), `shellcheck -S warning deploy/preflight.sh scripts/versao.sh`
- **Max feedback latency:** 60 seconds por task (a bateria final do plano 06-06 é a única exceção)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | SEC-05 | T-06-01 / T-06-03 | `preflight.sh check` falha sem PUBKEY (ausente, vazia, comentada, só no ambiente, formato errado); aceita age1 clássica, age1pq1 longa e aspas; falha sem o binário `age` no PATH (PATH controlado) | integration (bash em árvore temp) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py -k preflight -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-01-02 | 01 | 1 | SEC-08 | T-06-02 | `deploy.sh` instala com `--require-hashes -r requirements.lock`; `bash -n` em todos os scripts | static + smoke | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py -k "deploy_lock or sintaxe" -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-01-03 | 01 | 1 | SEC-05 | T-06-03 | `.env.example` com linha ativa `FINCONTROL_BACKUP_PUBKEY=` que nunca é chave válida; README com passo da chave | static | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-02-01 | 02 | 1 | SEC-09 | T-06-05 / T-06-07 | dependabot.yml com 4 ecossistemas/diretórios, weekly, grupos, ignores e exclude-paths | static (YAML) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_cadeia_release.py -k dependabot -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-02-02 | 02 | 1 | SEC-10 | T-06-06 / T-06-08 | chave de assinatura só em `jobs.*.steps[*].env` de passo `tauri build`; mutantes reprovados (inclui `tauri build` com pip/pyinstaller no mesmo passo); sem vacuidade | static (YAML) + mutantes | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_cadeia_release.py -k assinatura -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-03-01 | 03 | 1 | SEC-11 | T-06-11 | `latest-json.mjs` falha em plataforma repetida, prefere MSI, não escreve `latest.json` no erro | integration (Node CLI) | `cd frontend && npx vitest run scripts/latest-json.test.mjs` | ❌ W0 | ✅ green |
| 06-03-02 | 03 | 1 | SEC-11 | T-06-09 / T-06-12 | `versao.sh` sincroniza/confere o `Cargo.lock`; divergência → exit 1 | integration (árvore temp) + unit | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_versao.py tests/test_release_versao.py -k cargo -q -p no:randomly` | ❌ W0 (test_versao.py existe) | ✅ green |
| 06-03-03 | 03 | 1 | SEC-11 | T-06-09 / T-06-10 | `tauri build ... -- --locked` ×3; `needs` guarda→build→release; guarda chama versao.sh; `run` da guarda executado (tag certa exit 0; v9.9.9, Cargo.toml e Cargo.lock divergentes, branch e tag sem v exit 1) | static (YAML) + execução do run da guarda + actionlint | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_release_versao.py -k "locked or portao" -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-04-01 | 04 | 1 | SEC-12 | T-06-14 | JANELA: par com 06-05, wave 1 sozinha quebra o boot; sem tag/release/APK/merge em main até o 06-05; `prova_de(token, nonce, porta)` com vetores fixos; resposta nunca é a do protocolo antigo; boot real | unit + integration (processo) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_desktop_guard.py -q -p no:randomly` | ✅ (atualizar) | ✅ green |
| 06-04-02 | 04 | 1 | SEC-12 | T-06-13 | `criar_socket` (EXCLUSIVEADDRUSE no ramo Windows, REUSEADDR no POSIX); `Server.run(sockets=[sock])`; ordem inicializar → Server.run | unit + integration (filho) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_desktop_modo.py -q -p no:randomly` | ✅ (reescrever FILHO_BOOT) | ✅ green |
| 06-04-03 | 04 | 1 | SEC-12 | T-06-13 / T-06-15 / T-06-16 | porta ocupada → exit 4, sem banco, sem segredos; 2º bind falha com sidecar no ar | integration (processo real) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_desktop_boot.py -q -p no:randomly` | ✅ (acrescentar) | ✅ green |
| 06-05-01 | 05 | 2 | SEC-12 | T-06-17 | fecha a janela SEC-12; ler o job tauri (windows-latest) de testes.yml com gh run antes de fechar; vetores do Rust = `prova_de`; verificador recusa protocolo antigo e outra porta | cross-language (pytest) + unit Rust (CI) | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_prova_porta_nonce.py -k rust -q -p no:randomly` | ❌ W0 | ✅ green (pytest local; `cargo test --locked`: 15 passed na CI, run 50650919508, windows-latest) |
| 06-05-02 | 05 | 2 | SEC-12 | T-06-18 | Kotlin confere `"$porta:$nonce"`; APK `local` fica `pronto` | static (pytest) + manual | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_prova_porta_nonce.py -k kotlin -q -p no:randomly` | ❌ W0 | ✅ green (estático; APK em aparelho: pendente, ver Manual-Only) |
| 06-05-03 | 05 | 2 | SEC-12 | T-06-19 | payloads do smoke executados: prova nova aceita/antiga recusada; 2º bind falha na porta escutando | integration (payload do YAML) + actionlint | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_prova_porta_nonce.py -q -p no:randomly` | ❌ W0 | ✅ green |
| 06-06-01 | 06 | 3 | SEC-05, SEC-08..SEC-12 | T-06-21 | docs operacionais e de contribuição alinhados | grep gates | `grep -c "SO_EXCLUSIVEADDRUSE" CHANGELOG.md` | ✅ | ✅ green |
| 06-06-02 | 06 | 3 | SEC-05, SEC-08..SEC-12 | T-06-22 | bateria final: backend fixo + seeds 1–3 + `-k desktop`, ruff, frontend, shell/actionlint | full suite | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q -p no:randomly` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

## Bateria final (plano 06-06, resultados reais)

Executada na árvore da fase (`main` em `3d1135f`, com a `origin/main` #111 já mesclada), nenhum arquivo de produção editado.

| Comando | Resultado |
|---------|-----------|
| `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q -p no:randomly` | 1076 passed, 1 skipped (linha de base da fase: 976 passed, 1 skipped), exit 0 |
| `/tmp/fcvenv12r/bin/python -m pytest tests -q -p randomly --randomly-seed={1,2,3}` | seeds 1, 2 e 3: 1076 passed, 1 skipped cada, exit 0 |
| `/tmp/fcvenv12r/bin/python -m pytest tests -k desktop -q -p randomly --randomly-seed={1,2,3}` | seeds 1, 2 e 3: 131 passed, 946 deselected cada, exit 0 |
| `/tmp/fcvenv12/bin/python -m ruff check . --output-format=concise` | All checks passed, exit 0 |
| `cd frontend && npm run lint` / `npx tsc --noEmit` | exit 0 / exit 0 |
| `cd frontend && npx vitest run` | 27 arquivos, 332 testes passed (inclui `scripts/latest-json.test.mjs`: 7 passed), exit 0 |
| `bash -n` em `deploy/{preflight,deploy,backup,csp-hash}.sh`, `scripts/versao.sh`, `frontend/scripts/*.sh` | exit 0 |
| `shellcheck -S warning deploy/preflight.sh scripts/versao.sh` | exit 0 |
| `actionlint .github/workflows/release.yml .github/workflows/testes.yml .github/workflows/security.yml` | exit 0 (`wheels-android.yml:93` SC2035 fora do escopo, exceção registrada em TAREFAS_PENDENTES) |
| `bash scripts/versao.sh` | espelhos coerentes em 1.2.1 (package.json, Xcode, Cargo.toml, Cargo.lock), exit 0 |
| `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` | ok, exit 0 |
| Rust: workflow `Testes`, run 50650919508 (branch `gsd/phase-6`, PR #112, SHA `1e1652b`) | conclusion `success`; job `tauri` (windows-latest) `cargo test --locked`: 15 passed, 0 failed, incluindo `prova_de_outra_porta_e_recusada`, `prova_do_protocolo_antigo_e_recusada` e `prova_confere_com_hmac_do_python`; jobs `backend` e `frontend` também `success` |

---

## Wave 0 Requirements

- [x] `backend/tests/test_deploy_scripts.py` — SEC-05, SEC-08 (criado no plano 06-01)
- [x] `backend/tests/test_cadeia_release.py` — SEC-09, SEC-10 (criado no plano 06-02)
- [x] `backend/tests/test_release_versao.py` — SEC-11 (criado no plano 06-03; estendido pela Task 2/3)
- [x] `frontend/scripts/latest-json.test.mjs` — SEC-11 (criado no plano 06-03)
- [x] `backend/tests/test_prova_porta_nonce.py` — SEC-12 entre linguagens (criado no plano 06-05)
- [x] `criar_socket` + testes em `test_desktop_modo.py`/`test_desktop_boot.py` — SEC-12 (plano 06-04)

*Nenhum framework a instalar: pytest/PyYAML/vitest/uvicorn já estão nos locks.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Par SEC-12 (06-04 + 06-05) integrado junto | SEC-12 | a wave 1 sozinha deixa o handshake pela metade (guarda nova, verificadores Rust/Kotlin/smoke antigos); a CI fica verde nessa janela | não taggear, gerar APK nem mergear em `main` com 06-04 sem 06-05; conferir ambos os SUMMARYs antes do release |
| Testes Rust (`prova_valida` com porta, vetores, recusa do protocolo antigo) | SEC-12 | `cargo`/`rustup` não estão instalados nesta máquina; `[UNVALIDATABLE]` localmente | job tauri (windows-latest) de `testes.yml` roda `cargo test --locked`; os vetores já são cruzados por `test_prova_porta_nonce.py` |
| Bind exclusivo real e smoke do executável congelado no Windows | SEC-12 | sem Windows aqui; o smoke do `release.yml` só roda em tag | empurrar uma tag de pré-release `vX.Y.Z-rc.N` e conferir o job `build` (windows-latest): prova com porta, 401/200 e 2º bind recusado |
| APK `local` abre e fica `pronto` com o backend novo | SEC-12 | sem harness JVM/Android | `bash frontend/scripts/apk-local.sh debug`, instalar em aparelho/emulador, abrir; estado `pronto`, dados carregam |
| Instalar `age`, gerar chave, backup + restore e primeiro `deploy.sh` na VPS real | SEC-05, SEC-08 | o `.env` e a VPS reais não são acessíveis daqui | seguir o passo do `deploy/README.md`; conferir `preflight.sh check` e `pip check` no venv da VPS |
| `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` | SEC-09 | ferramenta efêmera que depende de rede; fora da CI | executado no 06-06: ok. Repetir se o `dependabot.yml` mudar |

**Itens que continuam só verificáveis na CI ou por humano (não executados aqui, nenhum marcado como verde):**

1. Smoke do executável congelado no Windows e bind exclusivo real (`SO_EXCLUSIVEADDRUSE`, 2º bind recusado com WSAEACCES): só rodam no `release.yml`, numa tag. Validar com uma tag de pré-release `vX.Y.Z-rc.N` (documentado no README).
2. APK `local` abrindo e chegando a `pronto` com o backend novo (Kotlin só tem prova estática aqui): regerar com `bash frontend/scripts/apk-local.sh debug`, instalar e abrir; logcat sem token, nonce nem prova.
3. VPS real: instalar `age`, gerar a chave, `FINCONTROL_BACKUP_PUBKEY` no `backend/.env`, backup + restore e primeiro `deploy.sh` com `--require-hashes` (a chave precisa existir antes do próximo deploy, pois o preflight roda antes do `git pull`).

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s (exceto a bateria final do plano 06-06)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated (automático) em 2026-12-20; os três itens manuais acima seguem pendentes e não são declarados verdes
