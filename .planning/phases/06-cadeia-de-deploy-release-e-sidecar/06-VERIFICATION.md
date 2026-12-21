---
phase: 06-cadeia-de-deploy-release-e-sidecar
verified: 2026-12-21T05:30:42Z
status: passed
score: 9/9 must-haves verified (SEC-12 bind Windows provado no runner; 3 itens humanos aceitos como dívida)
covered_files:
  - ".github/dependabot.yml"
  - ".github/workflows/release.yml"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-01-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-01-SUMMARY.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-02-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-02-SUMMARY.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-03-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-03-SUMMARY.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-04-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-04-SUMMARY.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-05-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-05-SUMMARY.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-06-PLAN.md"
  - ".planning/phases/06-cadeia-de-deploy-release-e-sidecar/06-06-SUMMARY.md"
  - "backend/app/android.py"
  - "backend/app/desktop.py"
  - "backend/app/desktop_guard.py"
  - "backend/tests/test_android_boot.py"
  - "backend/tests/test_cadeia_release.py"
  - "backend/tests/test_deploy_scripts.py"
  - "backend/tests/test_desktop_boot.py"
  - "backend/tests/test_desktop_guard.py"
  - "backend/tests/test_desktop_modo.py"
  - "backend/tests/test_prova_porta_nonce.py"
  - "backend/tests/test_release_versao.py"
  - "backend/tests/test_versao.py"
  - "deploy/.env.example"
  - "deploy/README.md"
  - "deploy/deploy.sh"
  - "deploy/preflight.sh"
  - "frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt"
  - "frontend/scripts/latest-json.mjs"
  - "frontend/scripts/latest-json.test.mjs"
  - "frontend/src-tauri/src/sidecar.rs"
  - "scripts/versao.sh"
covered_digest: "v4:sha256:66585ab161984ad5ca390d178f528a9763ec5702c455952560d30d2884f24962"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 8/9
  gaps_closed:
    - "O sidecar no Windows liga a porta com SO_EXCLUSIVEADDRUSE (bind exclusivo real) — smoke do run 50734487868 (tag v1.2.1-rc.1, windows-latest): '2º bind recusado'"
  gaps_remaining: []
  regressions: []
human_verification:
  # Aceito como dívida pelo usuário em 2026-12-21, sem verificação (TAREFAS_PENDENTES.md, "Dívida aceita — fase 6").
  # Não bloqueiam a fase: status final passed por decisão do usuário.
  - test: "APK variante `local` num aparelho Android: abrir o app e esperar o backend embutido ficar `pronto`"
    expected: "RuntimeBackend.saudavel(porta) confere HMAC(token, \"$porta:$nonce\") contra o /api/health de app.android e o estado vai a `pronto` sem `falhou`"
    why_human: "O verificador Kotlin não tem teste automatizado e não há JVM/Android aqui; só foi conferido por leitura e pelo vetor de referência do comentário (batido contra Python)"
    resolution: "aceito como dívida (TAREFAS_PENDENTES.md)"
  - test: "Deploy real numa VPS com o `.env` de produção (primeiro deploy depois da fase 6)"
    expected: "Com `age` instalado e FINCONTROL_BACKUP_PUBKEY=age1... no backend/.env, `deploy/deploy.sh` passa no preflight, instala com --require-hashes -r requirements.lock (Python 3.12 na VPS), faz backup cifrado e reinicia; sem a chave o deploy aborta ANTES do git pull"
    why_human: "O .env e a versão de Python da VPS real não são acessíveis daqui; a mudança é operacionalmente disruptiva até a chave ser instalada (nota de upgrade no CHANGELOG)"
    resolution: "aceito como dívida (TAREFAS_PENDENTES.md)"
  - test: "Dependabot no GitHub: depois do merge na main, conferir em Insights > Dependency graph > Dependabot que os 4 ecossistemas aparecem sem erro de configuração"
    expected: "actions, cargo (/frontend/src-tauri), npm (/frontend) e pip (/backend) listados e a 1ª execução semanal abre PRs agrupados"
    why_human: "O schema foi validado offline; só o GitHub confirma que o serviço aceita `cooldown`/`exclude-paths` e acha cada manifesto"
    resolution: "aceito como dívida (TAREFAS_PENDENTES.md)"
---

# Phase 6: Cadeia de Deploy, Release e Sidecar Verification Report

**Phase Goal:** Nenhum deploy, build de release ou sidecar desktop consegue sair inseguro, adulterado ou com versão inconsistente
**Verified:** 2026-12-21T05:30:42Z
**Status:** passed
**Re-verification:** Yes — após o smoke do sidecar no Windows real (run 50734487868) e a decisão do usuário de aceitar os 3 itens humanos restantes como dívida

Nenhuma verdade FALHOU e não há lacuna de implementação (gaps). As 9 verdades estão verificadas; APK em aparelho, deploy real na VPS e Dependabot no GitHub foram aceitos como dívida pelo usuário (TAREFAS_PENDENTES.md), sem verificação.

### O que mudou desde a verificação de 2026-12-20

- **Código da fase: nada.** `git diff 0215863 HEAD` não toca nenhum arquivo de produção/teste coberto; só os SUMMARY 06-02/04/05/06 ganharam `requirements-completed` (bookkeeping), o que mudou o digest.
- **Testes de cadeia reexecutados:** `cd backend && python -m pytest tests/test_cadeia_release.py tests/test_desktop_modo.py -q -p no:randomly` (CPython 3.12, deps de `requirements-dev.lock` com `--require-hashes`) → **68 passed**.
- **SEC-12 Windows observado:** `gh run view 50734487868` → `guarda` ✓, `build (windows-latest, …, msi)` ✓, `build (macos-latest, …)` ✓, `release` ✗ só no passo "Publicar no repositório público de releases" (secret `RELEASES_PAT` ausente; nada publicado). Log do passo "Smoke do backend" no Windows: `guarda ok: prova HMAC de porta:nonce confere, 2º bind recusado, 401 sem token e 200 com token` e `sidecar ok: /api/health 200 com prova, token exigido e saída 0 com o EOF`.

## Goal Achievement

### Observable Truths

| #   | Truth | Status | Evidence |
| --- | ----- | ------ | -------- |
| 1 | `preflight.sh check` falha sem `FINCONTROL_BACKUP_PUBKEY`, com chave malformada e sem `age`; passa com chave válida (SEC-05) | ✓ VERIFIED | Executei uma cópia de `deploy/preflight.sh` numa árvore simulada em /tmp (`backend/.env` sintético, PATH controlado): sem chave → exit 1 ("FALTA: FINCONTROL_BACKUP_PUBKEY"); `ssh-rsa123` → exit 1 ("inválida"); chave válida sem `age` no PATH → exit 1 ("binário `age` não encontrado"); chave válida + `age` → exit 0; chave entre aspas → exit 0 (igual ao `source` do backup.sh); chave no ENV do processo mas não no .env → exit 1 (lê só o arquivo); chave real (1959 caracteres, `age-keygen` do age instalado aqui) + `age` real → exit 0. `deploy.sh:45` roda o preflight antes do `git pull` (`deploy.sh:48`) |
| 2 | `deploy.sh` instala com `pip install --require-hashes -r requirements.lock`, e o comando realmente instala num venv novo py3.12 (SEC-08) | ✓ VERIFIED | `deploy/deploy.sh:64` é `como_app .venv/bin/pip install -q --require-hashes -r requirements.lock`; nenhum `requirements.txt` sobra no deploy/README/.env.example. Venv novo (CPython 3.12.14, `/tmp/v6/venv`) → o mesmo comando (sem `-q`) terminou `Successfully installed ... 56 pacotes` em 5 s (wheels do cache local do pip; o modo `--require-hashes` confere os hashes de qualquer jeito) |
| 3 | `dependabot.yml` valida no schema oficial e cobre actions, cargo (/frontend/src-tauri), npm (/frontend) e pip (/backend) (SEC-09) | ✓ VERIFIED | Validei `.github/dependabot.yml` com `jsonschema` (Draft-07) contra `https://www.schemastore.org/dependabot-2.0.json` (espelho do schema do GitHub): 0 erros; controles negativos (`interval: fortnightly`, `cooldown` inválido) → erros (2 e 1). Pares `(ecossistema, diretório)` = exatamente os 4 pedidos, todos semanais com 1 grupo `*`; os 3 manifestos e `backend/requirements.txt` existem nos diretórios apontados |
| 4 | `TAURI_SIGNING_PRIVATE_KEY(_PASSWORD)` só no `env` do passo `tauri build`; o passo pip/PyInstaller do sidecar não tem a chave (SEC-10) | ✓ VERIFIED | `grep TAURI_SIGNING .github/workflows/*` → só `release.yml:183-184` (Build macOS) e `:193-194` (Build Windows), ambos em passos cujo `run` tem `tauri build`; passo "Build do backend (PyInstaller)" (`:111-116`) e o smoke não têm `env` com a chave; nenhum `env` de workflow/job a tem; jobs `guarda`/`release` sem a chave. `test_cadeia_release.py`: 22 passed. Mutantes numa cópia em /tmp: chave no `env` do passo pip/PyInstaller → 15 falhas; chave no `env` do job `build` → 14 falhas (o verificador `violacoes()` reprova ambos). Os 13 mutantes sintéticos do próprio arquivo também passam |
| 5 | As três invocações `tauri build` têm `-- --locked` (SEC-11) | ✓ VERIFIED | `release.yml:185` (macOS), `:196` e `:197` (Windows msi e fallback nsis) todas `-- --locked`; `grep "tauri build"` não acha nenhuma outra invocação (só comentários); `testes.yml:136` roda `cargo test --locked` |
| 6 | O job `release`/`build` só roda se tag == VERSION == Cargo.toml (e Cargo.lock): o passo `guarda` sai 1 em divergência; `versao.sh` espelha o `Cargo.lock` (SEC-11) | ✓ VERIFIED | Extraí o `run` real do passo `guarda` do YAML e executei numa árvore em /tmp (VERSION 1.2.1): `v1.2.1` e `v1.2.1-rc.1` → exit 0; `v9.9.9` → exit 1 ("diverge do VERSION"); ref de branch → exit 1; `vfoo` → exit 1; `Cargo.toml` com 0.0.1 → exit 1; `Cargo.lock` (entrada `fincontrol`) com 0.0.1 → exit 1; `package.json` com 0.0.1 → exit 1. `versao.sh 9.9.9` reescreveu `Cargo.lock` (`name = "fincontrol"` → `version = "9.9.9"`), e a guarda passou com `v9.9.9` depois. Encadeamento: `build: needs: guarda`, `release: needs: build` (`release.yml:61,208`). `test_release_versao.py` e `test_versao.py` passaram |
| 7 | `latest-json.mjs` falha quando uma plataforma se repete (SEC-11) | ✓ VERIFIED | Rodei o script real com 2 `.msi` assinados + 1 `.app.tar.gz`: "plataforma windows-x86_64 repetida: 2 pacotes msi assinados ... latest.json não publicado", exit 1 e `latest.json` NÃO escrito; removido o 2º `.msi` → exit 0. `npx vitest run scripts/latest-json.test.mjs` → 7 passed (dois MSI, dois app aarch64, MSI>NSIS, NSIS sem MSI, MSI sem .sig, plataforma faltando); o vitest do CI (`testes.yml:100`) o inclui pelo padrão `*.test.mjs` |
| 8 | O sidecar no Windows liga a porta com `SO_EXCLUSIVEADDRUSE` (socket criado antes, `Server.run(sockets=[sock])`), e porta ocupada sai com código 4 sem criar banco (SEC-12) | ✓ VERIFIED | **Windows real:** run 50734487868 (tag `v1.2.1-rc.1`, runner windows-latest, executável congelado), passo "Smoke do backend": `guarda ok: prova HMAC de porta:nonce confere, 2º bind recusado, 401 sem token e 200 com token` (log lido com `gh run view --log`). Código: `desktop.criar_socket` (`desktop.py:163-181`) usa `SO_EXCLUSIVEADDRUSE` quando `windows` (padrão `sys.platform == "win32"`) e `SO_REUSEADDR` nos demais; `main()` faz o bind antes de importar `app.db`/`inicializar()` (`:201-205`, nenhum import do app no topo do módulo) e entrega o socket a `uvicorn.Server(...).run(sockets=[sock])` (`:236-240`); `OSError` → `_falhar(..., 4)`. Testes que rodei: fábrica falsa registra `(SOL_SOCKET, -5, 1)` e `bind(("127.0.0.1", porta))` no ramo Windows; `test_porta_ocupada_sai_com_codigo_4` (sidecar real, exit 4, sem `fincontrol.db`); `test_segundo_bind_na_porta_do_sidecar_falha`. Mutantes em cópia /tmp: ramo Windows com `SO_REUSEADDR` → `test_desktop_modo` falha; criar o banco antes do bind → `test_porta_ocupada_sai_com_codigo_4` falha ("assert not True"). A semântica real do bind exclusivo no Windows, antes pendente, foi provada pelo smoke acima |
| 9 | A prova de `/api/health` amarra a porta ao nonce, `HMAC-SHA256(token, "{porta}:{nonce}")`, igual em Python, Rust, Kotlin e smoke, e a prova do protocolo antigo é recusada (SEC-12) | ✓ VERIFIED | Recalculei em Python os 4 vetores fixos de `sidecar.rs` (portas 52431, 49152, 1, 65535) e batem byte a byte; `PROVA_ANTIGA` == HMAC(token, nonce) e é recusada (`prova_valida` só aceita `format!("{porta}:{nonce}")`, `sidecar.rs:697-706`); o vetor do comentário do `RuntimeBackend.kt` bate com o Python e a fórmula Kotlin (`"$porta:$nonce"`, `MessageDigest.isEqual`) é a mesma; `desktop_guard.prova_de` usa `f"{porta}:{nonce}"` e o smoke do `release.yml` calcula `f'{sys.argv[4]}:{sys.argv[2]}'` (porta:nonce). CI run 50650919508 (pull_request `gsd/phase-6`, `1e1652b`; depois só mudaram comentários/docs): job `tauri` em `windows-latest`, `cargo test --locked` → `15 passed`, incl. `prova_confere_com_hmac_do_python`, `prova_do_protocolo_antigo_e_recusada`, `prova_de_outra_porta_e_recusada`, `prova_errada_e_recusada`. Local: 254 passed (test_desktop_modo/guard/boot, test_android_boot, test_prova_porta_nonce, test_deploy_scripts, test_cadeia_release, test_release_versao, test_versao). Mutante `prova_de` com msg só do nonce (cópia /tmp) → 24 falhas (guarda + deriva). Cargo e JVM não existem nesta máquina: Rust confirmado pelo log do CI, Kotlin por leitura (item humano) |

**Score:** 9/9 truths verified (0 present, behavior-unverified)

### Deferred Items

Nenhum item adiado: nada do que está aberto é coberto por uma fase posterior do marco (Fase 7 em diante não trata sidecar/deploy).

### Advisory (New Scope, Unevidenced)

Não se aplica (verificação inicial).

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `deploy/preflight.sh` | exige chave age válida e binário age | ✓ VERIFIED | 6 cenários executados (truth 1) |
| `deploy/deploy.sh` | `--require-hashes -r requirements.lock` | ✓ VERIFIED | linha 64; instalação real em venv 3.12 |
| `.github/dependabot.yml` | 4 ecossistemas, schema válido | ✓ VERIFIED | schema + testes |
| `.github/workflows/release.yml` | chave só no `tauri build`, `--locked` x3, guarda, smoke | ✓ VERIFIED | truths 4-6, 9 |
| `scripts/versao.sh` | Cargo.lock como 5º espelho | ✓ VERIFIED | reescreve e confere o lock |
| `frontend/scripts/latest-json.mjs` | falha em plataforma repetida | ✓ VERIFIED | execução real + vitest |
| `backend/app/desktop.py` | `criar_socket` + `Server.run(sockets)` | ✓ VERIFIED | usado em `main()` |
| `backend/app/desktop_guard.py` | `prova_de(token, nonce, porta)` | ✓ VERIFIED | usado pela guarda e pelos testes de vetor |
| `frontend/src-tauri/src/sidecar.rs` | `prova_valida`/`resposta_valida` com porta | ✓ VERIFIED | chamado por `saudavel(porta, token)` |
| `RuntimeBackend.kt` | verificador Kotlin com porta | ✓ VERIFIED (leitura) | sem teste automatizado; item humano |
| `backend/tests/test_*` (7 arquivos da fase) | travam o comportamento | ✓ VERIFIED | todos passam, mutantes derrubam |

### Key Link Verification

| From | To | Via | Status | Details |
| ---- | -- | --- | ------ | ------- |
| `deploy.sh` | `preflight.sh check` | execução antes do `git pull` | WIRED | linhas 45 e 48 |
| `release.yml` build | `guarda` | `needs: guarda` | WIRED | linha 61 |
| `release.yml` release | `build` | `needs: build` | WIRED | linha 208 |
| `guarda` | `versao.sh` (Cargo.toml + Cargo.lock) | `bash scripts/versao.sh` sem argumento | WIRED | executado, sai 1 |
| `release` | `latest-json.mjs` | passo "Montar o latest.json" | WIRED | linhas 223-232 |
| `desktop.main` | `criar_socket` → `Server.run(sockets=[sock])` | chamada direta | WIRED | `desktop.py:203,240` |
| `DesktopGuard` | `prova_de(token, nonce, self._porta)` | resposta do `/api/health` | WIRED | `desktop_guard.py` |
| `sidecar.rs::saudavel` | `resposta_valida(corpo, token, porta, nonce)` | porta usada no connect | WIRED | `sidecar.rs:606` |
| `RuntimeBackend.saudavel(porta)` | `/api/health` de `app.android` | HMAC com `$porta:$nonce` | WIRED (leitura) | ver item humano |

### Data-Flow Trace (Level 4)

Não há valor renderizado/dinâmico nesta fase (scripts, CI e protocolo de handshake). A "origem" relevante é a porta: o Rust escolhe `porta_livre()`, passa por `FINCONTROL_PORTA`, `ler_porta` valida, `criar_socket(porta)` liga, e a guarda recebe a mesma `porta` do ambiente — a prova usa o mesmo número nos dois lados (coberto por `test_desktop_boot`, que fala com o sidecar real).

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| preflight (6 cenários) | `bash tree/deploy/preflight.sh check` em /tmp | exit 1/1/1/0/0/1 + chave real exit 0 | ✓ PASS |
| `pip install --require-hashes` | venv novo 3.12 + `pip install --require-hashes -r requirements.lock` | Successfully installed | ✓ PASS |
| dependabot × schema | `jsonschema` + schemastore | 0 erros; controles negativos falham | ✓ PASS |
| SEC-10 + mutantes | `pytest test_cadeia_release.py` (cópia /tmp) | 22 passed; mutantes 15 e 14 falhas | ✓ PASS |
| guarda tag×versão | `run` real do YAML em /tmp | 0 em válidos; 1 nos 7 divergentes | ✓ PASS |
| latest-json duplicado | `node latest-json.mjs` com 2 MSI | exit 1, sem manifesto | ✓ PASS |
| vitest latest-json | `npx vitest run scripts/latest-json.test.mjs` | 7 passed | ✓ PASS |
| bateria desktop/android/fase | `pytest` dos 9 arquivos (venv 3.12 sem plugins) | 254 passed | ✓ PASS |
| vetores HMAC | Python x `sidecar.rs` x Kotlin | iguais; ANTIGA == HMAC(nonce) | ✓ PASS |
| `cargo test --locked` Rust | log do CI 50650919508 (windows-latest) | 15 passed | ✓ PASS (CI, não local) |
| testes de cadeia (re-verificação) | `python -m pytest tests/test_cadeia_release.py tests/test_desktop_modo.py -q -p no:randomly` | 68 passed | ✓ PASS |
| smoke sidecar Windows real | `gh run view 50734487868 --log --job 156555810640` | `guarda ok: ... 2º bind recusado ...`; `sidecar ok: ...` | ✓ PASS (CI) |
| Kotlin `saudavel()` | — | sem JVM aqui | ? SKIP → aceito como dívida |

### Probe Execution

Nenhuma probe `probe-*.sh` declarada ou convencional (`scripts/*/tests/probe-*.sh`) nesta fase: Step 7c não se aplica. As verificações equivalentes foram os scripts reais (preflight, guarda, latest-json) rodados acima.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ----------- | ----------- | ------ | -------- |
| SEC-05 | 06-01 | preflight falha sem `FINCONTROL_BACKUP_PUBKEY` | ✓ SATISFIED | truth 1 |
| SEC-08 | 06-01 | deploy instala com `--require-hashes -r requirements.lock` | ✓ SATISFIED | truth 2 |
| SEC-09 | 06-02 | `dependabot.yml` para actions, cargo, npm, pip | ✓ SATISFIED | truth 3 |
| SEC-10 | 06-02 | chave de assinatura só no passo `tauri build` | ✓ SATISFIED | truth 4 |
| SEC-11 | 06-03 | `--locked`, guarda tag×VERSION×Cargo.toml, latest.json estrito | ✓ SATISFIED | truths 5-7 |
| SEC-12 | 06-04, 06-05 | bind exclusivo no Windows + prova com porta | ✓ SATISFIED | truths 8-9; bind exclusivo e prova `{porta}:{nonce}` provados no Windows real (run 50734487868); APK no aparelho aceito como dívida |

Sem requisitos órfãos: REQUIREMENTS.md mapeia SEC-05, SEC-08..SEC-12 à Fase 6 e todos aparecem em planos. Observação de bookkeeping (não é lacuna de código): as caixas de REQUIREMENTS.md e o "Progress"/lista de planos do ROADMAP.md (`0/0 Not started`, `[ ]`) ainda não foram atualizados; isso é do orquestrador ao fechar a fase.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| — | — | `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` nos arquivos de código tocados pela fase | — | nenhum encontrado |

`git status`: só `.planning/state.json` não rastreado (fora do escopo desta fase); nenhum arquivo rastreado foi alterado pela verificação (mutantes só em /tmp).

### Human Verification Required

Nenhum item pendente para o status: o smoke do Windows real passou (run 50734487868) e os 3 itens abaixo foram **aceitos como dívida** pelo usuário em 2026-12-21, sem verificação (registrados em `TAREFAS_PENDENTES.md`, seção "Dívida aceita — fase 6"). Por decisão do usuário, o status final é `passed`.

### 1. APK `local` no aparelho — aceito como dívida

**Test:** Instalar a variante `local` e abrir o app
**Expected:** o backend embutido fica `pronto` (a prova `$porta:$nonce` confere em `RuntimeBackend.saudavel`)
**Why human:** o verificador Kotlin não tem teste automatizado nem JVM aqui

### 2. Deploy real numa VPS — aceito como dívida

**Test:** Instalar `age`, gerar a chave, pôr `FINCONTROL_BACKUP_PUBKEY=age1...` no `backend/.env`, testar backup + restore e rodar `deploy/deploy.sh`
**Expected:** preflight passa, instalação com `--require-hashes` em Python 3.12, backup cifrado; sem a chave o deploy aborta antes do `git pull`
**Why human:** `.env` e Python reais da VPS não são acessíveis daqui

### 3. Dependabot no GitHub — aceito como dívida

**Test:** Após o merge, abrir Insights > Dependency graph > Dependabot
**Expected:** 4 ecossistemas sem erro de configuração
**Why human:** só o serviço do GitHub confirma o parse/aceitação final

### Gaps Summary

Nenhuma lacuna. A meta da fase está atingida no que o código e a CI conseguem provar: o preflight barra deploy sem chave `age`/binário, o deploy instala o lock com hashes (instalação confirmada num venv 3.12 novo), o Dependabot cobre os 4 ecossistemas (schema válido), a chave de assinatura é travada ao passo `tauri build` por teste que reprova mutantes, `--locked` está nas 3 invocações, a guarda tag×VERSION×Cargo.toml×Cargo.lock sai 1 (executada), `latest-json.mjs` falha em plataforma repetida, o sidecar liga o socket antes do banco com bind exclusivo no ramo Windows e porta ocupada sai com 4, e a prova HMAC com `{porta}:{nonce}` é idêntica em Python/Rust/Kotlin/smoke com o protocolo antigo recusado. O bind exclusivo e a prova `{porta}:{nonce}` agora estão provados também no Windows real (run 50734487868). O status é `passed`; APK no aparelho, deploy real na VPS e Dependabot no GitHub ficam como dívida aceita pelo usuário (TAREFAS_PENDENTES.md). Fora da fase: o secret `RELEASES_PAT` precisa existir antes de uma release real.

---

_Verified: 2026-12-21T05:30:42Z_
_Verifier: Claude (gsd-verifier)_


## Resolução humana (2026-12-21)

- **Smoke Windows (SEC-12): PASSOU.** Tag `v1.2.1-rc.1` (run 50734487868): `guarda` e os builds `windows-latest` (inclui o passo "Smoke do backend", prova HMAC `{porta}:{nonce}`, 2º bind recusado) e macOS terminaram `success`. A tag foi apagada depois.
- **Publicação falhou, nada foi publicado:** `Parameter token or opts.auth is required` — o secret `RELEASES_PAT` não existe neste repo. Antes de qualquer release real, criar o secret (PAT com `contents:write` só em `fincontrol-releases`). Não afeta a fase 6.
- **Aceitos como dívida pelo usuário (sem verificação):** APK `local` em aparelho; deploy real na VPS (instalar `age` + `FINCONTROL_BACKUP_PUBKEY` antes); Dependabot nos 4 ecossistemas após merge na main.
