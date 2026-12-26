# Phase 6: Cadeia de Deploy, Release e Sidecar - Research

**Researched:** 2026-12-20
**Domain:** hardening de cadeia de suprimentos/deploy (bash, GitHub Actions, Dependabot), release Tauri e handshake sidecar (Python socket/uvicorn + Rust HMAC)
**Confidence:** HIGH (spikes reais no macOS; só a metade Windows de SEC-12 e o `cargo` não rodam localmente)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### SEC-05 (preflight)
- `deploy/preflight.sh check` falha sempre sem `FINCONTROL_BACKUP_PUBKEY` (hoje não lê a variável: `preflight.sh:32-64`; `backup.sh:14-18,30,52-86` só cifra com `age` quando a chave existe; `.env.example:59` a deixa de fora). `preflight.sh gen` passa a orientar a chave. `deploy/README.md` e `.env.example` ganham o passo de gerar/instalar a chave `age` pública e **testar backup + restore antes do deploy**, porque o preflight roda antes do `git pull` (`deploy.sh:44-45`) e bloqueia todo deploy até a VPS ter a chave. — **Reversibility:** easy no código, mas operacionalmente disruptivo até o `.env` da VPS ser corrigido (não dá para conferir o `.env` real daqui).

#### SEC-08 (deploy instala o lock)
- `deploy.sh:59-61` troca `pip install -r requirements.txt` por `pip install --require-hashes -r requirements.lock` (o lock de produção já existe, com hashes: `backend/requirements.lock:1-13`). Desktop/Android (`requirements-desktop.txt`, `requirements-android.txt`) ficam fora (SEC-08 cobre a VPS).

#### SEC-09 (dependabot)
- Criar `.github/dependabot.yml` com 4 ecossistemas: `github-actions` em `/`, `cargo` em `/frontend/src-tauri`, `npm` em `/frontend`, `pip` em `/backend`; semanal, grupos por ecossistema. Ações já são fixadas por SHA (AGENTS.md:231): preservar. Para pip, os `.txt` são a fonte e os dois locks com hash são regenerados/conferidos no CI (`testes.yml`): documentar que um PR do Dependabot em pip exige regenerar os locks. Os gates `pip-audit`/`npm audit`/`cargo audit` (security.yml) continuam como estão. O `min-release-age` do npm é ignorado pelo npm 10 (`frontend/.npmrc:7-11`): registrar em `TAREFAS_PENDENTES.md`, fora do escopo.

#### SEC-10 (chave de assinatura)
- Parece já atendido: `TAURI_SIGNING_PRIVATE_KEY` e a senha estão em `env` de passo apenas nos passos `tauri build` macOS e Windows (`release.yml:159-181`). Verificar linha a linha que `pip install` e PyInstaller do sidecar não herdam a chave (nível de job/workflow) e **travar com teste/verificação** (ex.: script que falha se a chave aparecer fora do passo `tauri build`), sem refatorar além disso.

#### SEC-11 (release)
- `tauri build` ganha `--locked`. A checagem de tag contra `VERSION`/espelhos já existe (`release.yml`; `scripts/versao.sh`): garantir que ela inclui `Cargo.toml` e falha antes de qualquer build/publicação. `frontend/scripts/latest-json.mjs:51-79` falha quando um segundo asset assinado cai numa plataforma já preenchida (hoje sobrescreve em silêncio); preferência MSI sobre NSIS vira explícita. Teste do script com fixtures. `VERSION` continua a fonte de verdade.

#### SEC-12 (sidecar Windows)
- Python liga a porta com `SO_EXCLUSIVEADDRUSE` no Windows, criando o socket antes e passando-o ao `uvicorn.Server.run(sockets=[sock])` (hoje `desktop.py:166,201` usa `uvicorn.run(host, port)`). A prova do `/api/health` passa a ser `HMAC-SHA256(token, "{porta}:{nonce}")` (hoje `HMAC(token, nonce)`: `sidecar.rs:375-396,569-615,691-704`, `desktop_guard.py:95-105`), com a mensagem canônica idêntica em Python e Rust e vetores de teste fixos nos dois lados; shell e sidecar são empacotados juntos, então a mudança é atômica. O intervalo entre Rust escolher a porta (`sidecar.rs:563-566`) e Python ligar permanece (risco residual documentado); o bind exclusivo + prova amarrada à porta o torna detectável. — **Reversibility:** moderate (protocolo muda nos dois componentes juntos). Só é testável por completo no Windows (job `windows-latest` de `testes.yml:107-136` roda os testes Rust); em macOS valem os vetores HMAC e o comportamento Python.

#### Decided autonomously
- [escopo] Só SEC-05, SEC-08..12. SEC-10 sem refatoração além da trava.
- [testes] Mudanças de CI/deploy são verificadas por testes onde possível (script Node do latest-json, vetores HMAC, shell com `bash -n` e testes de preflight em ambiente simulado) — reversible.

### Claude's Discretion
Forma da trava de SEC-10, agrupamento do dependabot, nome do teste de preflight, como expor o socket pré-ligado em `desktop.py`.

### Deferred Ideas (OUT OF SCOPE)
- Eliminar por completo a corrida escolha-de-porta/bind (transferir o socket do Rust); locks com hash para desktop/Android; `min-release-age` do npm no CI.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SEC-05 | `preflight.sh` falha sem `FINCONTROL_BACKUP_PUBKEY` | Bloco `validar()` lido linha a linha; protótipo do check rodado em árvore simulada (exit 1 sem chave, 1 com lixo, 0 com chave `age-keygen` real); formato da chave não pode fixar tamanho (age 1.4.0 gera `age1pq1…` de 1959 chars) |
| SEC-08 | `deploy.sh` instala com `--require-hashes -r requirements.lock` | Spike: venv 3.12 limpo + `pip --upgrade` + `pip install -q --require-hashes -r requirements.lock` → OK, `pip check` limpo, `import app.main` OK; sem `--no-deps` |
| SEC-09 | `dependabot.yml` para actions, cargo, npm, pip | YAML protótipo validado contra o schema oficial (`check-jsonschema --builtin-schema vendor.dependabot`), com teste negativo; riscos de pins exatos/Android mapeados |
| SEC-10 | chave de assinatura só no passo `tauri build` | Mapa completo de escopo da chave em `release.yml`; verificador YAML prototipado, passa no arquivo atual e falha num mutante (chave em `env` de job) |
| SEC-11 | `--locked`, gate tag↔VERSION↔Cargo.toml, `latest-json` sem plataforma repetida | Forma `tauri build … -- --locked` confirmada no código do tauri-cli; gate já cobre Cargo.toml (via `versao.sh`); **achado: `versao.sh` não sincroniza `Cargo.lock`, e `--locked` quebraria o próximo bump**; duplicata em `latest-json` reproduzida |
| SEC-12 | bind exclusivo no Windows + prova amarrada à porta | Socket pré-ligado + `Server.run(sockets=[…])` provado no macOS; código Rust/Python/Kotlin mapeados; vetores HMAC fixos calculados (Python + openssl); **achado: Android `local` compartilha guarda e prova**, então Kotlin muda junto |
</phase_requirements>

## Summary

A fase é majoritariamente mecânica e já está bem delimitada no CONTEXT. Três descobertas mudam o plano:

1. **A prova HMAC não é só do desktop.** `desktop_guard.py` também protege o backend do APK Android `local`, e `RuntimeBackend.kt:198-224` calcula `HMAC(token, nonce)` para marcar `pronto`. Mudar a mensagem para `{porta}:{nonce}` só em Python+Rust deixaria o Android `local` eternamente em `falhou`. A mudança tem de incluir Kotlin (uma linha) e `test_android_boot.py`; o `android.py` já usa o padrão "socket pré-ligado + `Server.run(sockets=[sock])`", que é o modelo a copiar no `desktop.py`.
2. **`--locked` no `tauri build` quebra o próximo bump de versão** se nada mudar: `scripts/versao.sh` reescreve `Cargo.toml` mas não o `Cargo.lock` (reproduzido: `versao.sh patch` deixou `Cargo.toml=1.2.2` e `Cargo.lock=1.2.1`; o histórico git mostra o lock defasado em 1.2.0 e 1.2.1). `versao.sh` e `test_versao.py` precisam sincronizar/conferir a entrada `fincontrol` do `Cargo.lock`.
3. **O gate tag↔VERSION↔Cargo.toml já existe e cobre o Cargo.toml**, mas está no job `guarda` (não no `release`): `build.needs: guarda`, `release.needs: build`. Basta travá-lo com teste estático e (opcional) um teste que roda `versao.sh` numa árvore temporária com `Cargo.toml` divergente.

**Primary recommendation:** implementar cada SEC em arquivos próprios e independentes (preflight/deploy · dependabot · release.yml+latest-json+versao.sh · sidecar), com testes pytest para shell/YAML em `backend/tests/` (padrão `test_versao.py`, roda no job `backend` de todo PR), vitest para `latest-json`, e os vetores HMAC (`52431` / token / nonce abaixo) idênticos em pytest, `sidecar.rs` e comentário do Kotlin.

## Project Constraints (from CLAUDE.md)

Não há `./CLAUDE.md` nem `.claude/`; as diretrizes vêm do `AGENTS.md` (autoridade equivalente):
- Mensagens, docs, nomes de função/variável em **português**; Python `snake_case` (`criar_socket`, `prova_de`).
- Ações do GitHub **fixadas por SHA com comentário de versão** — preservar (AGENTS.md:231). Dependabot atualiza esse formato (ver Pitfall 6).
- Locks regenerados com `uv pip compile --universal --python-version 3.12 --generate-hashes`; CI recompila e compara (`testes.yml:39-53`). **Não editar locks à mão** e não adicionar dependência de dev sem regenerar `requirements-dev.lock`.
- Ruff `E4,E7,E9,F` + `PLC0415` só em `app/main.py`; `import socket` no topo de `desktop.py` é livre.
- Segredos do sidecar só via stdin; asserção de ausência em saída/`os.environ` nos testes de boot (AGENTS.md:195) — o novo caminho de erro de bind não pode imprimir token/porta+segredo.
- `CHANGELOG.md` à mão sob `## [Não lançado]`; `scripts/versao.sh` é o único jeito de subir versão; `test_versao.py` guarda os espelhos.
- Quatro caminhos de execução do backend têm de continuar funcionando (VPS, desktop, **Android embutido**, Capacitor remoto).
- Shell validado com `bash -n`; frontend com `npx vitest run`; backend com venv 3.12 (`/tmp/fcvenv12`).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Chave `age` obrigatória no preflight | Ops/VPS (bash `deploy/`) | docs (README, `.env.example`) | O preflight lê o `backend/.env` da VPS antes do `git pull` |
| Instalação com hashes | Ops/VPS (`deploy.sh`) | CI (`testes.yml` já recompila os locks) | O lock é a fonte; a CI garante que não está defasado |
| Dependabot | Plataforma GitHub (`.github/dependabot.yml`) | CI (locks/audits) | Só abre PRs; os gates existentes validam |
| Escopo da chave de assinatura | CI (`release.yml`) | teste estático (pytest) | A garantia é estrutural no YAML; o teste a congela |
| `--locked` + gate de versão | CI (`release.yml`) | `scripts/versao.sh`, `Cargo.lock` | `--locked` exige lock sincronizado com `Cargo.toml` |
| Unicidade de plataforma no `latest.json` | Node script (`frontend/scripts/latest-json.mjs`) | CI `release` job | Falha antes de publicar |
| Bind exclusivo da porta | Processo sidecar (Python `desktop.py`) | Rust (só escolhe a porta) | Quem faz o `bind` é o Python; o Rust não passa o socket (deferido) |
| Prova de prontidão ligada à porta | Python `desktop_guard.py` + Rust `sidecar.rs` + Kotlin `RuntimeBackend.kt` | smoke do `release.yml` | Mensagem canônica compartilhada pelos 3 verificadores |

## Standard Stack

Nenhuma dependência nova de produção. Ferramentas já presentes:

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pytest (+pytest-randomly) | 9.2.0 / 5.1.0 (lock) | testes de shell/YAML/boot | padrão do repo; `test_versao.py` já testa arquivos fora de `backend/` via `parents[2]` |
| PyYAML | 6.0.4 [VERIFIED: backend/requirements.lock:1460 `pyyaml==6.0.4`; também em `requirements-dev.lock:1488`] | parsear `release.yml`/`dependabot.yml` nos testes | já instalado na CI (transitivo de `uvicorn[standard]`); sem custo de lock |
| vitest | 4.1.11 (lock) | teste do `latest-json.mjs` via `spawnSync(node)` | `frontend/vite.config.ts` não tem bloco `test`, então o include default (`**/*.{test,spec}.?(c|m)[jt]s?(x)`) já pega `frontend/scripts/latest-json.test.mjs` [ASSUMED: include default do vitest 4; confirmar rodando `npx vitest run scripts/` — o spike não escreveu o arquivo] |
| uvicorn | 0.55.0 (lock) | `Server(Config).run(sockets=[sock])` | API pública; o `android.py` já a usa |
| hmac 0.12 / sha2 0.10 (Rust) | já em `Cargo.toml` | prova HMAC | sem crate nova |

### Supporting (verificação local, não entram no repo)
| Tool | Version | Purpose | When to Use |
|------|---------|---------|-------------|
| shellcheck | 0.12.0 [VERIFIED: `shellcheck --version`] | lint de `preflight.sh`/`deploy.sh` | opcional local; baseline `-S warning`: `preflight.sh`, `csp-hash.sh`, `versao.sh` limpos; `backup.sh`/`deploy.sh` só têm SC1090 (source dinâmico, pré-existente) |
| actionlint | 1.7.12 [VERIFIED: `actionlint -version`] | lint dos workflows editados | passa limpo em `release.yml`/`testes.yml`/`security.yml` hoje (só um SC2035 info em `wheels-android.yml`) |
| check-jsonschema (uvx) | latest via uvx | validar `dependabot.yml` no schema oficial | `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` |
| age | 1.4.0 [VERIFIED: `age --version`] | gerar chave real para o teste manual de preflight | só manual |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| pytest para checar o YAML | script Node + `yaml` (existe como dep transitiva em `package-lock.json:9989`) | funciona, mas põe a checagem no job `frontend`; o gate de release é mais natural no `backend` (roda em todo PR, já tem PyYAML) |
| `uv pip compile` regenerado pelo Dependabot | `uv` ecosystem do Dependabot | o repo não tem `uv.lock`; `.lock` com hashes de `pip-compile` não é lido pelo Dependabot — fora de escopo |

**Installation:** nenhuma.

**Version verification:** `pip` instalou `fastapi 0.165.0`, `starlette 1.10.0`, `uvicorn 0.55.0`, `uvloop 0.23.0` a partir do lock (spike), batendo com `AGENTS.md`.

## Package Legitimacy Audit

Esta fase **não instala pacote externo novo** (PyYAML, pytest, vitest, hmac, sha2 já estão nos locks). Tabela omitida.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none (`check-jsonschema` via `uvx` é ferramenta efêmera de verificação local, não entra em lock nem em CI; se o planner quiser fixá-lo na CI, tratar como `checkpoint:human-verify` e fixar versão)

## Architecture Patterns

### System Architecture Diagram

```
 PUSH DE TAG v*  ──►  guarda (ubuntu)  ──fail──► nada compila/publica
                       │ ref_type==tag? regex vX.Y.Z[-sfx]? base==VERSION?
                       │ bash scripts/versao.sh  (package.json, Xcode, Cargo.toml == VERSION)
                       ▼
                     build (matrix macOS/Windows)         env do JOB/WORKFLOW: só RELEASES_REPO
                       npm ci → setup-python → pip install -r requirements-desktop.txt   (SEM chave)
                       pyinstaller desktop.spec                                         (SEM chave)
                       smoke do exe congelado (porta, nonce, prova `{porta}:{nonce}`, 401/200, EOF)
                       `tauri build … -- --locked`  ◄── ÚNICO passo com TAURI_SIGNING_* (env do passo)
                       upload-artifact
                       ▼
                     release (ubuntu): download → latest-json.mjs (falha se plataforma repetida) → publica

 HANDSHAKE DO SIDECAR (SEC-12)
 Rust: porta_livre() (listener solto) ─spawn(env FINCONTROL_PORTA)─► Python desktop.main()
                                                                      validar stdin/porta
                                                                      criar_socket(porta)  ◄── Windows: SO_EXCLUSIVEADDRUSE; senão SO_REUSEADDR
                                                                      (falha → exit 4 → Rust: nova tentativa com porta nova)
                                                                      inicializar() → uvicorn.Server.run(sockets=[sock])
 Rust: saudavel(porta,token): GET /api/health  X-FinControl-Nonce: <nonce>
 Guarda: prova = HMAC-SHA256(token, "{porta}:{nonce}") ──► Rust confere com a MESMA mensagem
 (mesma guarda + mesma mensagem no Android: RuntimeBackend.kt confere "$porta:$nonce")
```

### Recommended Project Structure
```
.github/dependabot.yml                      # novo (SEC-09)
backend/app/desktop.py                      # + criar_socket(), SAIDA_PORTA_OCUPADA, Server.run(sockets=[...])
backend/app/desktop_guard.py                # prova_de(token, nonce, porta)
backend/tests/test_deploy_scripts.py        # novo: preflight (env simulado), deploy.sh estático, bash -n
backend/tests/test_cadeia_release.py        # novo: release.yml (chave/--locked/needs), dependabot.yml, versao.sh
frontend/scripts/latest-json.test.mjs       # novo: spawnSync do script com fixtures
frontend/src-tauri/src/sidecar.rs           # prova_valida(token, porta, nonce, prova) + vetores
frontend/android/.../RuntimeBackend.kt      # "$porta:$nonce"
```

### Pattern 1: bind exclusivo + socket pré-ligado (SEC-12)
**What:** criar o socket antes de importar o app, passá-lo ao `Server.run`. O `android.py` já faz isso (bind sem `listen`; o asyncio chama `listen`).
**When to use:** `desktop.main()`, logo depois de validar stdin/porta e **antes** de `inicializar()`/migração (estreita a janela em que outro processo pode ocupar a porta e falha rápido sem tocar no banco).
```python
# Fonte: padrão anyio (sys.platform == "win32" → SO_EXCLUSIVEADDRUSE, senão SO_REUSEADDR);
# Server.run(sockets=...) provado no spike (uvicorn 0.55.0).
SAIDA_PORTA_OCUPADA = 4

def criar_socket(porta: int, *, windows: bool | None = None, fabrica=socket.socket) -> socket.socket:
    """Socket IPv4 em 127.0.0.1:<porta>, ligado e ainda sem listen (o asyncio faz o listen)."""
    sock = fabrica(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32" if windows is None else windows:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # paridade com o uvicorn
        sock.bind((HOST, porta))
    except BaseException:
        sock.close()
        raise
    return sock

# em main(), depois da validação:
try:
    sock = criar_socket(porta)
except OSError as e:
    _falhar(f"porta {porta} indisponível: {type(e).__name__}", SAIDA_PORTA_OCUPADA)
...
servidor = uvicorn.Server(uvicorn.Config(app, host=HOST, port=porta, workers=1, access_log=False,
                                         log_level="warning", proxy_headers=False))
servidor.run(sockets=[sock])
```
O `uvicorn.run(...)` roda no thread principal e instala handlers de sinal; `Server.run` no thread principal faz o mesmo (`capture_signals`). Manter `Config(host, port)` com os valores reais (só alimentam log/URL).

### Pattern 2: prova com mensagem canônica única
```python
def prova_de(token: str, nonce: str, porta: int) -> str:
    """HMAC-SHA256(chave = token, mensagem = "{porta}:{nonce}"), hex minúsculo."""
    return hmac.new(token.encode("utf-8"), f"{porta}:{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
```
A guarda já recebe `porta` no construtor (`DesktopGuard.__init__`, vinda de `snap.porta_desktop` em `main.py:243-250`); guardar `self._porta = porta` e usar em `_enviar(... prova_de(self._token_str, nonce, self._porta))`. Nenhum plumbing novo.

Rust (`sidecar.rs`): `prova_valida(token, porta, nonce, prova)` faz `mac.update(format!("{porta}:{nonce}").as_bytes())`; `resposta_valida(corpo, token, porta, nonce)`; `saudavel(porta, token)` já tem `porta`. Kotlin: `mac.doFinal("$porta:$nonce".toByteArray(Charsets.UTF_8))`.

### Pattern 3: travar o escopo da chave de assinatura (SEC-10)
Verificador estrutural (protótipo rodado contra o `release.yml` real: 0 erros; contra um mutante com `env:` no job `build`: erro apontando `('jobs','build','env',…)`):
```python
def varrer(no, caminho=()):
    if isinstance(no, dict):
        for k, v in no.items():
            if "TAURI_SIGNING" in str(k): yield caminho + (k,)
            yield from varrer(v, caminho + (k,))
    elif isinstance(no, list):
        for i, v in enumerate(no): yield from varrer(v, caminho + (i,))
    elif isinstance(no, str) and "TAURI_SIGNING" in no:
        yield caminho
# aceito: jobs.<j>.steps[<i>].env.<CHAVE> em passo cujo `run` contém "tauri build"
```
Complementos: (a) `toJSON(secrets)`/`secrets: inherit` não aparecem no arquivo; (b) o passo com `pip install`+`pyinstaller` e o passo do smoke existem (o teste não pode passar no vácuo) e não têm `env` com a chave; (c) `env` de workflow e de job não contêm `TAURI_`; (d) todo `tauri build` do `run` tem `-- --locked` e o `release` job não referencia a chave (já coberto pela varredura geral).

### Anti-Patterns to Avoid
- **Mudar só Python+Rust na prova:** quebra o Android `local` (ver Summary).
- **Chamar `uvicorn.run(sockets=…)`:** `uvicorn.run` não aceita `sockets`; usar `Server(Config).run(sockets=[…])` (e o `android.py` já usa `Server`).
- **Deixar o `uvicorn` ligar a porta no Windows:** `Config.bind_socket` faz `setsockopt(SO_REUSEADDR)` em qualquer SO (`uvicorn/config.py:600` [VERIFIED]); no Windows isso é o buraco de hijack (Microsoft: ligações com `SO_REUSEADDR` "sequestram" a porta).
- **Regex de chave `age` com tamanho fixo:** `age-keygen` 1.4.0 desta máquina emite `age1pq1…` de **1959** caracteres; a chave clássica tem 62.
- **`python -c` em shell para checar YAML no CI:** use o teste pytest; o `release.yml` não é lugar de lógica de verificação.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Parse de workflow/dependabot | regex sobre o texto | `yaml.safe_load` + varredura de árvore | regex erra comentários e blocos multi-linha (`run: \|`) |
| Validar `dependabot.yml` | checar chaves à mão | schema oficial (`vendor.dependabot`) + checagem pytest dos 4 pares ecossistema/diretório | o schema pega erros de chave/enum (provado com `rust` → erro) |
| HMAC/comparação constante | comparar strings | `hmac.compare_digest` / `verify_slice` (já usados) | mantido |
| Exclusividade de porta | lógica de retry/checagem de uso | `SO_EXCLUSIVEADDRUSE` | o SO é quem garante |
| Verificação de versão do release | segundo comparador no YAML | `scripts/versao.sh` (já chamado em `guarda`) | uma fonte de regra |

**Key insight:** todo o risco desta fase é de *deriva silenciosa* (arquivo muda, nada acusa). A defesa é teste estático barato rodando em todo PR, não lógica nova.

## Detalhes por requisito (o que o planner precisa saber)

### SEC-05 — preflight (comportamento atual → mudança)
- `validar()` (linhas 27-65): lê `backend/.env` via `get()` (`grep -E "^$1=" | tail -1 | cut -d= -f2-`), só da **arquivo**, não do ambiente do processo. Linha comentada (`# FINCONTROL_BACKUP_PUBKEY=…`) não casa com `^`. Acumula `erros` e sai 1 ao fim; `gen` só imprime segredos (não toca PUBKEY).
- `RAIZ` vem de `BASH_SOURCE`, então o teste **copia o script** para `tmp/deploy/preflight.sh` e cria `tmp/backend/.env` (não precisa de `openssl` para `check`). O Fernet é validado com `python3 -c "from cryptography.fernet…"`; em teste, pôr o `bin/` do venv na frente do `PATH` (`Path(sys.executable).parent`) ou usar uma Fernet válida gerada no teste. Sem `cryptography` o script só emite AVISO e segue (não falha).
- Protótipo validado em `/tmp/pf` (descartável): sem `FINCONTROL_BACKUP_PUBKEY` → `FALTA…` + exit 1; `notakey` → exit 1 (`^age1[0-9a-z]+$`); chave real de `age-keygen` → exit 0; `bash -n` e `shellcheck` limpos.
- Recomendado: ausente/vazia → erro; valor fora de `^age1[0-9a-z]+$` → erro (sem fixar tamanho). Valor com aspas (`"age1…"`) falsearia o formato porque o `get()` não remove aspas, enquanto o `backup.sh` as remove ao dar `source` — ou remover aspas na leitura da chave, ou documentar "sem aspas" (a decisão é do planner; o padrão atual dos outros segredos é "sem aspas").
- `gen` deve orientar: `age-keygen -o ~/.fincontrol-keys/backup.age` e copiar a linha `# public key:` para `FINCONTROL_BACKUP_PUBKEY=` (a privada **não** vai à VPS: só a pública cifra; restaurar exige a privada guardada fora).
- Docs: `deploy/.env.example` (linhas 56-59, hoje só `# FINCONTROL_BACKUP_REMOTE`) ganha `FINCONTROL_BACKUP_PUBKEY=age1…` **descomentado**; `deploy/README.md`: (i) pré-requisitos não listam `age` (só `sqlite3`, `rclone`) — `backup.sh` exige `age` quando há chave (`command -v age`), então adicionar `apt install age`; (ii) o passo 4 roda `preflight.sh check` **antes** do passo 9, onde a chave é descrita — mover a geração da chave para o passo 4; (iii) o passo 4 ainda usa `pip install -r requirements.txt` (README:68) → trocar para o lock por coerência com SEC-08; (iv) acrescentar "rodar `backup.sh` e restaurar numa pasta temporária (`age -d -i` + `sqlite3 … integrity_check`) antes do primeiro deploy".
- Opcional (discrição): AVISO (não erro) se `command -v age` falhar no preflight; manter exit 0 nesse caso para não ampliar o escopo.

### SEC-08 — `pip install --require-hashes`
- Spike (macOS arm64, py 3.12.14, pip 25.0.1 → `--upgrade` → 26.3.1): `pip install -q --require-hashes -r requirements.lock` instalou limpo (~8 s), `pip check` = "No broken requirements found", `import app.main` OK a partir de `backend/`. **Sem `--no-deps`** (o lock é completo e universal: 1916 hashes; o único marcador de plataforma é `uvloop` `sys_platform != 'win32'`).
- Mudança exata em `deploy.sh` (linha 61 do arquivo, `como_app .venv/bin/pip install -q -r requirements.txt`): `como_app .venv/bin/pip install -q --require-hashes -r requirements.lock`. O `cd "$RAIZ/backend"` anterior já resolve o caminho; o `--upgrade pip` anterior permanece.
- Teste: `bash -n deploy/deploy.sh`; asserção estática (regex) de que a linha de `pip install` contém `--require-hashes` e `requirements.lock` e **não** `requirements.txt`; (não dá para executar `deploy.sh`: exige root, `sudo -u`, systemd, Caddy).
- Risco operacional: a VPS precisa de Python 3.12 (o lock é `--python-version 3.12`); com 3.11 o `--require-hashes` falharia em pacotes só 3.12 — já documentado em `deploy/README.md`.

### SEC-09 — dependabot
- Protótipo (`/tmp/dbt/dependabot.yml`) passa no schema oficial; ver Code Examples. `directory` (singular) basta; `github-actions` usa `/` e o Dependabot varre `/.github/workflows` [CITED: docs.github.com dependabot-options-reference, `directories`/`directory`].
- `cooldown.default-days` é suportado por todos esses ecossistemas e o **default já é 3 dias** mesmo sem a chave [CITED: idem, seção `cooldown`]; usar `7` alinha com a intenção do `min-release-age=7` que o npm 10 ignora (isto *não* resolve o item do CONTEXT, que continua registrado em `TAREFAS_PENDENTES.md`; é opcional).
- Dependabot **lê** `requirements*.txt` (pip) mas **não** `requirements.lock` [ASSUMED: comportamento do dependabot-core, nome do arquivo termina em `.lock`]. Consequência: PR de pip altera o piso em `requirements.txt` e a CI "Locks em dia" falha até alguém rodar `uv pip compile --universal --python-version 3.12 --generate-hashes …` para os dois locks. Documentar isso num comentário no próprio `dependabot.yml` e em `TAREFAS_PENDENTES.md`.
- **Pins exatos que o Dependabot vai tentar subir:** `tauri-plugin-single-instance = "=2.4.5"` (2.5 exige tauri ^2.12; o CLI npm está em 2.11.4/2.11.x), `tauri-plugin-biometry = "=0.2.8"`; `backend/requirements-android.txt` (`==` + wheels próprias de `pydantic-core`/Chaquopy com `SHA256SUMS`) é um `requirements*.txt` e será varrido. Recomendado: `ignore` em cargo para `tauri-plugin-single-instance`, e em pip para `pydantic-core`/`cryptography` (cuja versão Android é fixada por wheel) — ou aceitar os PRs e fechar à mão. É escolha do planner (discrição de agrupamento).
- `dtolnay/rust-toolchain@<sha> # stable` (release.yml e testes.yml, com a nota "mesmo SHA do release.yml") não segue tags de versão; o comportamento do Dependabot com comentário `# stable` é incerto [ASSUMED] → recomendar `ignore` para esse `dependency-name` ou aceitar atualizar os dois arquivos no mesmo PR (agrupamento `github-actions` já faz isso).
- Teste: pytest carrega o YAML e exige exatamente os 4 pares `(github-actions,/)`, `(cargo,/frontend/src-tauri)`, `(npm,/frontend)`, `(pip,/backend)`, `schedule.interval == "weekly"` e um grupo por entrada; validação de schema só manual/uvx (não entra na CI sem fixar a ferramenta).

### SEC-10 — mapa linha a linha do `release.yml` (estado atual)
- `env` de **workflow**: só `RELEASES_REPO`. `env` de **job**: nenhum (jobs `guarda`, `build`, `release`).
- `TAURI_SIGNING_PRIVATE_KEY` e `_PASSWORD` aparecem **somente** em `jobs.build.steps[8].env` ("Build (macOS)") e `steps[9].env` ("Build (Windows…)"), ambos com `run` contendo `tauri build`. `pip install` (`steps[6]`, "Build do backend (PyInstaller)", que também roda `pyinstaller`) e o smoke (`steps[7]`) não têm `env`. O job `release` e `guarda` não citam a chave. **SEC-10 já vale; falta só a trava** (Pattern 3).
- Ressalva documental (já escrita nos comentários do arquivo): dentro do `tauri build` o env é herdado pelo `beforeBuildCommand` e pelos `build.rs` do cargo — fora do escopo.
- Passos em Windows usam `shell: bash` e `||` para cair no NSIS; ambos os `tauri build` do passo Windows precisam do `--locked` (Pattern abaixo).

### SEC-11 — `--locked`, gate de versão, `latest-json`
- **Forma da flag:** `npx tauri build --target X --bundles msi -- --locked`. `tauri build` documenta `[ARGS]... Command line arguments passed to the runner. Use "--" to explicitly mark the start of the arguments` [VERIFIED: `npx tauri build --help`, tauri-cli 2.11.4] e o código monta `cargo build <options.args> [--features] --release --target X` [CITED: github.com/tauri-apps/tauri `crates/tauri-cli/src/interface/rust/desktop.rs` `cargo_command`, `build_cmd.args(&options.args)`]. Aplicar nas **três** invocações (`release.yml` macOS, e as duas do passo Windows: msi e o fallback nsis). Os scripts locais `npm run macos/windows` (`package.json`) são fora do gate de release; opcional.
- **`--locked` × bump de versão (achado):** `cargo --locked` recusa quando o `Cargo.lock` precisa mudar; a entrada `[[package]] name = "fincontrol"` carrega a versão do `Cargo.toml`. `versao.sh sincronizar|patch|minor|major|X.Y.Z` reescreve `Cargo.toml` mas **não** o `Cargo.lock` [VERIFIED: spike em árvore temporária: depois de `versao.sh patch`, `Cargo.toml=1.2.2`, `Cargo.lock=1.2.1`; histórico: em `f197274` e `d35a2cf` o toml já era 1.2.0/1.2.1 com lock 1.1.0, só corrigido em `ae31015`]. Sem correção, o primeiro release depois deste PR falharia em `cargo test --locked` (testes.yml) e `tauri build -- --locked`. **Recomendado dentro do escopo (`scripts/versao.sh` está no limite da fase):** estender `escrever()`/modo conferência de `versao.sh` para a entrada `fincontrol` do `Cargo.lock` (regex `(name = "fincontrol"\nversion = ")[^"]*(")`) e `test_versao.py` ganhar `test_cargo_lock_espelha_o_version`.
- **Gate tag↔VERSION↔Cargo.toml:** `guarda` (`release.yml:27-52`) exige `ref_type==tag`, regex `^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$`, base == `VERSION`, e chama `bash scripts/versao.sh` (sem argumento = só conferir `package.json`, Xcode `MARKETING_VERSION` e `Cargo.toml`; sai 1 se divergir [VERIFIED: spike com `Cargo.toml=1.2.0` → exit 1]). `build.needs: guarda`; `release.needs: build`. Já falha antes de qualquer build/publicação. Trava: teste estático das `needs` + passo de `guarda` contendo `versao.sh`; teste comportamental de `versao.sh` numa árvore temporária (copiar `scripts/versao.sh`, `VERSION`, `package.json`, `Cargo.toml`, `project.pbxproj`) com `Cargo.toml` divergente → exit 1. Não é preciso um segundo comparador no YAML; se o planner quiser texto explícito "tag vs Cargo.toml", ler a versão do `Cargo.toml` com `grep -m1 '^version = '` dentro do passo existente.
- **`latest-json.mjs` (código atual):** `plataforma()` mapeia `*.app.tar.gz` com `aarch64` no **caminho** → `darwin-aarch64`; `*.msi` → `windows-x86_64`; `*-setup.exe` → `windows-x86_64` só se `!temMsi` (preferência MSI implícita); o laço sobrescreve `plataformas[chave]` em silêncio (último vence) [VERIFIED: spike com dois `.msi` assinados em pastas diferentes → exit 0, ganhou o segundo]. Sem `.sig` vira AVISO e `continue`. Escreve `latest.json` só depois da checagem de plataformas faltando.
  - Semântica recomendada: ranquear candidatos assinados por plataforma (`msi` > `nsis`); preferência MSI explícita (se há MSI assinado e NSIS assinado, usa o MSI; log do descarte); **dois assinados do mesmo tipo na mesma plataforma → `console.error` + `process.exit(1)` antes de escrever o arquivo**; assets sem assinatura continuam só AVISO e não contam como "preenchidos".
  - Teste (vitest, `frontend/scripts/latest-json.test.mjs`, `spawnSync(process.execPath, [script, …], {cwd: tmp})` com fixtures em `mkdtempSync`): ver Validation Architecture. O script não é importável (usa `process.argv`/`process.exit` no topo) — testar como CLI.
  - Armadilha: o `arquivos(dir)` inclui um `latest.json` pré-existente no `--dir`; os fixtures não devem tê-lo.

### SEC-12 — sidecar
- **Hoje:** `desktop.py:201` `uvicorn.run(app, host=HOST, port=porta, workers=1, access_log=False, log_level="warning", proxy_headers=False)`; o `uvicorn` liga com `SO_REUSEADDR` (`config.py:600`). O vigia de stdin (`_vigiar_stdin` → `os._exit(0)`) é uma thread daemon iniciada antes (linha 172) e independe do servidor: continua igual.
- **Onde ligar:** logo após a validação de `segredos/porta/FINCONTROL_DATA` (linhas 164-170), antes do thread do vigia e de `inicializar()`. Falha (`OSError`) → `_falhar(..., SAIDA_PORTA_OCUPADA=4)`; a casca só distingue zero de não-zero e o `ciclo()` reinicia com **porta e token novos** (até `MAX_REINICIOS=3`) [VERIFIED: `sidecar.rs` `ciclo`/`tentativa`], então perder a corrida vira retry, não falha fatal.
- **Provado no spike (macOS, uvicorn 0.55.0):** socket com `SO_REUSEADDR`, `bind` sem `listen`, `Server(Config(...)).run(sockets=[sock])` numa thread → `GET /` 200; um 2º `bind` à mesma porta com `SO_REUSEADDR` falha (`errno 48`) enquanto o servidor roda; `should_exit=True` encerra. No macOS `SO_REUSEADDR` já não permite hijack, então o teste real de "2º bind falha" vale para regressão de comportamento, e o ramo `SO_EXCLUSIVEADDRUSE` só pode ser provado com um `fabrica` falso (ou no `windows-latest`).
- **Windows (não executável aqui):** tabela da Microsoft (mesmo usuário, 2003+): primeiro `SO_EXCLUSIVEADDRUSE` em endereço específico → segundo `SO_REUSEADDR` específico = `ACCESS` (bloqueado); primeiro `SO_REUSEADDR` → segundo `SO_REUSEADDR` = `Success` (hijack) [CITED: learn.microsoft.com/windows/win32/winsock/using-so-reuseaddr-and-so-exclusiveaddruse]. Python expõe `socket.SO_EXCLUSIVEADDRUSE` só no Windows (o anyio usa `sys.platform == "win32"` para escolher entre as duas opções) [VERIFIED: `anyio/_core/_sockets.py:343-347` instalado localmente]. Loop do uvicorn no Windows é `ProactorEventLoop` (`uvicorn/loops/asyncio.py:9-10`) com `create_server(sock=…)` [ASSUMED: suportado pelo Proactor; o smoke do `release.yml` em `windows-latest` é a prova real].
- **Prova Windows na CI:** adicionar ao smoke do `release.yml` (já roda o exe congelado nos dois SO): depois de `/api/health` ok, tentar `bind('127.0.0.1', porta)` com `SO_REUSEADDR` em Python e **exigir `OSError`** (macOS: `EADDRINUSE`; Windows: `WSAEACCES`/10013). Atualizar também a linha 147 (HMAC com `"{porta}:{nonce}"`, `porta` como `argv[4]`).
- **Compatibilidade Android:** `android.py:149-154` já constrói `uvicorn.Server(Config(app, loop="asyncio", http="h11", ws="none", …))` e `servidor.run(sockets=[sock])` em thread; ele liga em `:0` e só então conhece a porta (guarda usa `FINCONTROL_PORTA`). Nada muda ali exceto o docstring (linha 9: "HMAC do nonce"). Continua com `SO_REUSEADDR` no Android? **Não** (o `android.py` cria o socket sem opção alguma e é POSIX): não mexer.
- **Vetores fixos** (Python `hmac` e `openssl dgst -sha256 -hmac` conferem para o primeiro):
  - `TOKEN = 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`, `NONCE = 00112233445566778899aabbccddeeff`
  - porta `52431` → `be025e558651c4f9c94463ee9b219f1a056f6756fbd65d32889c8af80dfb9a5e`
  - porta `49152` → `4bbac0bd21431d4f54a173f628c3028b96e5ecc6505d3059cb73ae97ad703ed4`
  - porta `1` → `3e864450df0350042ddc96ace6ee02affc68b32ecadb3ca37d236bd618c8b229`; porta `65535` → `d4e61ec05120ddda6212567110d982866fc40089df6e99ac338e932a8b25a7f9`
  - protocolo antigo (`HMAC(token, nonce)`), que **deve ser recusado** pelos verificadores novos: `030ffc11ec49be148af4e692ad06ac01633f5fcae141bab99873e78ab06db975` (é a atual constante `PROVA` do `sidecar.rs`).
- **`cargo test` local:** `cargo`/`rustup` **ausentes** nesta máquina (`~/.cargo` só tem `advisory-db`). Os testes Rust rodam só em `windows-latest` (`testes.yml:106-136`); os vetores HMAC não são `#[cfg(windows)]`, então qualquer runner os rodaria, e a equivalência Python↔Rust já é provada pela constante atual. Verificação local possível: recalcular os vetores com `openssl` (feito) e `bash -n`/`actionlint`.

## Common Pitfalls

### Pitfall 1: Android `local` fica em `falhou`
**What goes wrong:** `RuntimeBackend.saudavel()` compara `HMAC(token, nonce)`; a guarda passa a responder `HMAC(token, "{porta}:{nonce}")`.
**Why:** `desktop_guard` serve `FINCONTROL_MODO=desktop` e `android`.
**How to avoid:** alterar `RuntimeBackend.kt:218-220` junto (`"$porta:$nonce"`), `test_android_boot.py:185-190`, docstrings (`android.py:9`, `desktop_guard.py:17-18,41`). Não há harness JVM; a prova é manual no aparelho/emulador (checkpoint humano), mais o teste Python do boot Android que usa o mesmo `iniciar()`.
**Warning signs:** `test_android_boot::test_health_prova_o_token_da_casca` vermelho; APK mostrando `falhou` só no sabor `local`.

### Pitfall 2: `--locked` + bump de versão
Ver SEC-11. Corrigir `versao.sh` + teste antes de ligar `--locked`, senão o próximo release quebra.

### Pitfall 3: preflight bloqueia todo deploy até a VPS ter a chave
O preflight roda antes do `git pull` (`deploy.sh:44-45`), então a *primeira* `deploy.sh` depois de atualizar o repositório já falha. Mitigação é documental (README/`.env.example`/`gen`) e deve ser dita em CHANGELOG ("exige `FINCONTROL_BACKUP_PUBKEY` no `backend/.env`; instale `age`").

### Pitfall 4: PyYAML lê a chave `on:` como `True`
`yaml.safe_load` (YAML 1.1) transforma `on` em booleano `True` [VERIFIED: spike — chave do workflow aparece como `True`]. Os testes só acessam `jobs`/`env`; se precisarem de `on`, usar `wf.get("on", wf.get(True))`.

### Pitfall 5: o teste de preflight depende do `python3`/`cryptography` do `PATH`
Sem `cryptography` só aparece AVISO e o teste de "tudo válido" ainda dá exit 0; com `cryptography` precisa de Fernet válida. Gere a Fernet no teste (`Fernet.generate_key()`) e ponha o `bin` do venv no `PATH`. Pular o teste se `bash` não existir (devs em Windows).

### Pitfall 6: Dependabot × ações SHA-pinadas
Dependabot atualiza `uses: owner/repo@<sha> # vX` trocando o SHA e o comentário [ASSUMED: comportamento documentado do Dependabot para ações fixadas por SHA com comentário de versão; o doc de opções consultado não detalha isso]. O pin `dtolnay/rust-toolchain … # stable` é o caso duvidoso (Open Question 2).

### Pitfall 7: `desktop_modo` mocka `uvicorn.run`
`tests/test_desktop_modo.py` (`FILHO_BOOT`, ~linhas 239-285) troca `uvicorn.run` por um gravador e afirma `kw["proxy_headers"] is False`, `host`, `port`, `workers`. Com `Server.run`, esse teste **precisa ser reescrito**: trocar `uvicorn.Server.run` por um gravador que lê `self.config.{proxy_headers,host,port,workers}` e `sockets[0].getsockname()`; ordem esperada `["inicializar", "Server.run"]` e `segredos_no_ambiente()==[]` no momento do run continuam valendo.

### Pitfall 8: janela entre `porta_livre()` e o `bind`
Permanece (decisão do CONTEXT). Com o bind exclusivo, um hijack antes do bind vira `OSError` → exit 4 → retry com porta nova; um hijack *depois* é impedido pelo SO; um servidor impostor na porta falha a prova (não tem o token). Documentar em `desktop.py`/CHANGELOG.

## Code Examples

### `.github/dependabot.yml` (validado no schema oficial)
```yaml
# Fonte: docs.github.com dependabot-options-reference; validado com
# `uvx check-jsonschema --builtin-schema vendor.dependabot`.
version: 2
updates:
  - package-ecosystem: "github-actions"   # ações fixadas por SHA + comentário de versão: manter o formato
    directory: "/"
    schedule: { interval: "weekly" }
    cooldown: { default-days: 7 }
    groups:
      github-actions: { patterns: ["*"] }
  - package-ecosystem: "cargo"
    directory: "/frontend/src-tauri"
    schedule: { interval: "weekly" }
    cooldown: { default-days: 7 }
    groups:
      cargo: { patterns: ["*"] }
  - package-ecosystem: "npm"
    directory: "/frontend"
    schedule: { interval: "weekly" }
    cooldown: { default-days: 7 }
    groups:
      npm: { patterns: ["*"] }
  - package-ecosystem: "pip"                # lê backend/requirements*.txt; os .lock NÃO — regenerar (testes.yml)
    directory: "/backend"
    schedule: { interval: "weekly" }
    cooldown: { default-days: 7 }
    groups:
      pip: { patterns: ["*"] }
```
(O protótipo usa a forma em bloco; a forma de fluxo acima é equivalente. Se adicionar `ignore`, repetir a validação de schema.)

### Teste do `latest-json` (esqueleto)
```js
// frontend/scripts/latest-json.test.mjs — roda no `npx vitest run` do job frontend.
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync, existsSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os"; import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url"; import { describe, expect, it } from "vitest";
const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), "latest-json.mjs");
function fixture(arquivos) { // { "a/b.msi": "assinatura-ou-null" }
  const dir = mkdtempSync(join(tmpdir(), "lj-"));
  for (const [rel, sig] of Object.entries(arquivos)) {
    mkdirSync(dirname(join(dir, rel)), { recursive: true });
    writeFileSync(join(dir, rel), "bin"); if (sig) writeFileSync(join(dir, `${rel}.sig`), `${sig}\n`);
  } return dir;
}
const rodar = (dir) => spawnSync(process.execPath, [SCRIPT, "--versao", "1.2.1", "--tag", "v1.2.1", "--repo", "o/r", "--dir", dir], { encoding: "utf8" });
```

### Atualização do smoke (`release.yml`, linha 147)
```bash
python -c "import hashlib, hmac, json, sys; corpo = json.load(open(sys.argv[3])); esperado = hmac.new(sys.argv[1].encode(), f'{sys.argv[4]}:{sys.argv[2]}'.encode(), hashlib.sha256).hexdigest(); sys.exit(0 if corpo == {'ok': True, 'prova': esperado} else 'a prova do /api/health não confere')" "$token" "$nonce" "$dados/prova" "$porta"
# e, depois do health:
python -c "import socket, sys; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try: s.bind(('127.0.0.1', int(sys.argv[1])))
except OSError: sys.exit(0)
sys.exit('a porta do sidecar aceitou um 2º bind (SO_REUSEADDR)')" "$porta"
```
(No YAML, manter cada `python -c` em linha única, como o smoke atual.)

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `uvicorn.run(host, port)` (REUSEADDR sempre) | socket próprio + `Server.run(sockets=[…])`, `EXCLUSIVEADDRUSE` no Windows | esta fase | fecha hijack de porta no Windows |
| Prova `HMAC(token, nonce)` | `HMAC(token, "{porta}:{nonce}")` | esta fase | amarra a prova à porta (MELHORIAS.md:219) |
| Dependabot sem `cooldown` explícito | `cooldown.default-days` (default 3 dias) | recurso atual do Dependabot | opcional: 7 dias |
| `age-keygen` clássico (`age1` + 58) | `age-keygen` 1.4.0 emite `age1pq1…` (1959 chars) | age ≥ 1.3 | regex sem tamanho fixo; `age` precisa estar atual para cifrar com essas chaves |

**Deprecated/outdated:** nada na fase.

## Runtime State Inventory

Não é fase de rename/refactor/migração de nomes; porém a mudança de protocolo tem estado vivo:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | nenhum dado persistente muda (banco/segredos intactos) | none |
| Live service config | `backend/.env` da VPS **sem** `FINCONTROL_BACKUP_PUBKEY` (não verificável daqui) | operador adiciona a chave antes do próximo `deploy.sh` (docs + CHANGELOG) |
| OS-registered state | sidecar e shell são empacotados juntos; um app instalado com Rust antigo + sidecar novo não existe (mesmo bundle). Updater entrega bundle inteiro | none |
| Secrets/env vars | `TAURI_SIGNING_*` e `FINCONTROL_*`: nomes inalterados | none |
| Build artifacts | `frontend/src-tauri/sidecar-dist/` e `backend/build/` regenerados por build; APK `local` embute Kotlin + `backend/app` juntos | rebuild; APK local precisa ser regerado (`apk-local.sh`) para o novo handshake |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `uvicorn`/asyncio `ProactorEventLoop.create_server(sock=…)` aceita o socket pré-ligado com `SO_EXCLUSIVEADDRUSE` | SEC-12 | sidecar não sobe no Windows; capturado só no smoke do release (tag) — considerar rodar o smoke antes da tag (workflow_dispatch numa tag de teste) |
| A2 | Dependabot não lê `requirements.lock` e varre `requirements*.txt` (inclui `-android`) | SEC-09 | PRs inesperados em `requirements-android.txt`; ajustar `ignore` |
| A3 | Dependabot atualiza `uses: x@<sha> # vN` trocando SHA+comentário, e trata mal `# stable` do `dtolnay/rust-toolchain` | SEC-09 | PR ruim/ignorado em ação específica |
| A4 | vitest 4 sem bloco `test` pega `frontend/scripts/*.test.mjs` pelo include default | SEC-11 | arquivo não roda no CI; mover para `src/` ou configurar `test.include` |
| A5 | `cargo build --locked` falha quando só a versão do pacote raiz diverge do `Cargo.lock` | SEC-11 | se não falhar, o ajuste do `versao.sh` é só higiene; custo baixo de fazê-lo mesmo assim |
| A6 | Em Windows, a janela de 2º bind com `SO_REUSEADDR` retorna erro (ACCESS) com EXCLUSIVE no 1º | SEC-12 | asserção do smoke falharia indevidamente → relaxar para só o comportamento documentado |

## Open Questions (RESOLVED)

1. **Android `local`: atualizar Kotlin junto ou manter prova antiga só nele?** — **RESOLVED:** o Kotlin muda no MESMO conjunto atômico do protocolo (plano 06-05, Task 2: `mac.doFinal("$porta:$nonce"...)`); um teste pytest (`test_prova_porta_nonce.py`) trava a deriva textual entre guarda Python, `sidecar.rs`, `RuntimeBackend.kt` e smoke; a prova no aparelho é `<human-check>` no `<verify>` da mesma task, coletada no fim da fase (`human_verify_mode=end-of-phase`, sem checkpoint bloqueante). O APK `local` precisa ser regerado (`apk-local.sh`), nota no CHANGELOG (plano 06-06).
2. **`ignore` no Dependabot** — **RESOLVED:** entram `ignore` para `tauri-plugin-single-instance` e `tauri-plugin-biometry` (pins exatos, cargo), `pydantic-core` e `cryptography` (pip, versões do Android fixadas por wheel) e `dtolnay/rust-toolchain` (actions, comentário `# stable`); `requirements-android.txt` fica em `exclude-paths` (suportado pelo schema oficial; validado com `check-jsonschema` no plano). O `ignore` pip é redundância deliberada, pois `exclude-paths` tem bugs abertos no Dependabot (plano 06-02).
3. **Smoke Windows só roda em tag.** — **RESOLVED:** o fluxo do release não muda; a validação do handshake novo e do bind exclusivo no windows-latest é feita com uma tag de pré-release `vX.Y.Z-rc.N` (a `guarda` já aceita sufixo e publica como pré-release); a nota fica no README (plano 06-06) e o smoke ganha o teste executável dos payloads em pytest (plano 06-05).
4. **Aspas na `FINCONTROL_BACKUP_PUBKEY`** — **RESOLVED:** os dois lados: o preflight REMOVE aspas simples/duplas ao redor do valor ao ler (como o `source` do `backup.sh` faz) e a documentação (`.env.example`, README) manda escrever SEM aspas (plano 06-01).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| bash | testes de shell | ✓ | 5.3.0 | — |
| shellcheck | lint local de shell | ✓ | 0.12.0 | só `bash -n` |
| actionlint | lint local de workflows | ✓ | 1.7.12 | revisão visual |
| age / age-keygen | teste manual de chave | ✓ | 1.4.0 | gerar chave de exemplo fixa (`age1` + 58 chars) em teste |
| Python 3.12 + pytest + PyYAML | testes backend | ✓ | 3.12.14 em `/tmp/fcvenv12` (PyYAML 6.0.4) | — |
| Node / vitest | `latest-json.test.mjs` | ✓ | Node 22.22.3; `frontend/node_modules/.bin/vitest` | — |
| uv / uvx | validar dependabot (schema) | ✓ | presente em `/opt/homebrew/bin/uv` | revisão manual |
| cargo / rustc / rustup | `cargo test --locked` | ✗ | — | CI `windows-latest`; vetores conferidos via Python+openssl |
| Windows | SEC-12 bind exclusivo | ✗ | — | smoke do `release.yml` + `cargo test` no CI; Python com fábrica falsa |
| JVM/Android | Kotlin | ✗ (sem harness) | — | verificação humana no aparelho/emulador |
| Rede (PyPI) | spike pip | ✓ | — | — |

**Missing dependencies with no fallback:** nenhuma que bloqueie a execução; as metades Windows/Android/cargo são verificadas na CI ou manualmente.
**Missing dependencies with fallback:** cargo (CI), Windows (CI), JVM (humano).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (backend), vitest 4.1.11 (frontend), `cargo test --locked` (Rust, só CI Windows) |
| Config file | `backend/ruff.toml`, `frontend/vite.config.ts` (sem bloco `test`), `testes.yml` |
| Quick run command | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py tests/test_cadeia_release.py tests/test_versao.py tests/test_desktop_guard.py -q -p no:randomly` |
| Full suite command | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests -q` e `cd frontend && npx vitest run` (o `main agent` roda uma vez no fim) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SEC-05 | `check` sem `FINCONTROL_BACKUP_PUBKEY` → exit 1 com mensagem `FINCONTROL_BACKUP_PUBKEY` | integration (bash em árvore temp) | `pytest tests/test_deploy_scripts.py -k preflight -x` | ❌ Wave 0 |
| SEC-05 | chave vazia / `notakey` / `age1pq1…` longa: exit 1, 1, 0 (com demais campos válidos) | integration | idem | ❌ Wave 0 |
| SEC-05 | `.env` válido + chave → exit 0; linha comentada não vale | integration | idem | ❌ Wave 0 |
| SEC-05 | `gen` imprime orientação `age-keygen` e exit 0 (precisa `openssl`) | integration | `-k preflight_gen` | ❌ Wave 0 |
| SEC-05 | `bash -n` em `deploy/*.sh` e `scripts/versao.sh` | smoke | `pytest tests/test_deploy_scripts.py -k sintaxe` | ❌ Wave 0 |
| SEC-08 | linha do `pip install` em `deploy.sh` tem `--require-hashes -r requirements.lock`, sem `requirements.txt` | static | `pytest tests/test_deploy_scripts.py -k deploy_lock` | ❌ Wave 0 |
| SEC-08 | (manual, uma vez) venv limpo instala o lock | manual | `python -m venv /tmp/x && /tmp/x/bin/pip install -q --require-hashes -r backend/requirements.lock && /tmp/x/bin/pip check` | spike já feito |
| SEC-09 | `dependabot.yml` tem exatamente os 4 pares ecossistema/diretório, `weekly`, 1 grupo cada | static | `pytest tests/test_cadeia_release.py -k dependabot` | ❌ Wave 0 |
| SEC-09 | schema oficial | manual/uvx | `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` | — |
| SEC-10 | `TAURI_SIGNING_*` só em `jobs.*.steps[i].env` de passo com `tauri build`; nenhum env de workflow/job; sem `toJSON(secrets)`; passos pip/pyinstaller existem e sem chave | static | `pytest tests/test_cadeia_release.py -k assinatura` | ❌ Wave 0 |
| SEC-10 | mutantes: chave em `env` de job / de workflow / em passo `pip install` → o verificador reprova | unit (texto sintético) | idem | ❌ Wave 0 |
| SEC-11 | todo `tauri build` do `run` tem `-- --locked` (macOS + msi + nsis) | static | `pytest … -k locked` | ❌ Wave 0 |
| SEC-11 | `build.needs` contém `guarda`; `release.needs` contém `build`; `guarda` roda `versao.sh` | static | `pytest … -k portao` | ❌ Wave 0 |
| SEC-11 | `versao.sh` com `Cargo.toml` divergente → exit 1; `Cargo.lock` espelha `VERSION`; `versao.sh patch` atualiza o lock | integration (árvore temp) + unit | `pytest tests/test_versao.py tests/test_cadeia_release.py -k "cargo or portao"` | parcial (`test_versao.py` existe; lock ❌) |
| SEC-11 | `latest-json`: ok (mac+msi) → exit 0 e 2 plataformas | integration (Node CLI) | `cd frontend && npx vitest run scripts/latest-json.test.mjs` | ❌ Wave 0 |
| SEC-11 | msi+nsis assinados → usa msi (url `.msi`) | idem | idem | ❌ Wave 0 |
| SEC-11 | nsis sozinho → `windows-x86_64` com `-setup.exe` | idem | idem | ❌ Wave 0 |
| SEC-11 | dois `.msi` assinados → exit 1, mensagem cita a plataforma, `latest.json` **não** escrito | idem | idem | ❌ Wave 0 |
| SEC-11 | dois `.app.tar.gz` aarch64 assinados → exit 1 | idem | idem | ❌ Wave 0 |
| SEC-11 | msi sem `.sig` + msi com `.sig` → exit 0 (AVISO) | idem | idem | ❌ Wave 0 |
| SEC-11 | falta plataforma → exit 1 (regressão) | idem | idem | ❌ Wave 0 |
| SEC-12 | `prova_de(TOKEN, NONCE, 52431) == be025e55…` (e 49152/1/65535) | unit | `pytest tests/test_desktop_guard.py -k prova` | atualizar existente |
| SEC-12 | prova do protocolo antigo (`030ffc11…`) ≠ resposta nova; porta diferente → prova diferente | unit | idem | atualizar existente |
| SEC-12 | guarda responde com a porta da construção; `Host` errado não entrega prova | unit | idem | existente |
| SEC-12 | `criar_socket`: bind em 127.0.0.1, porta pedida, `getsockname`; 2º bind com `SO_REUSEADDR` falha | integration (macOS/Linux) | `pytest tests/test_desktop_modo.py -k socket` | ❌ Wave 0 |
| SEC-12 | `criar_socket(windows=True, fabrica=Falso)` seta `SO_EXCLUSIVEADDRUSE` e **não** `SO_REUSEADDR`; `windows=False` o inverso | unit | idem | ❌ Wave 0 |
| SEC-12 | `desktop.main()` com `Server.run` gravado: `sockets[0]` ligado em `("127.0.0.1", porta)`, `proxy_headers False`, `workers 1`, ordem `["inicializar","Server.run"]`, ambiente sem segredos | integration (filho) | `pytest tests/test_desktop_modo.py -k inicializa_antes` | **reescrever** `FILHO_BOOT` |
| SEC-12 | porta ocupada → saída 4, sem banco criado, sem segredos na saída | integration (processo real) | `pytest tests/test_desktop_boot.py -k porta_ocupada` | ❌ Wave 0 |
| SEC-12 | boot real: `/api/health` com nonce devolve prova `{porta}:{nonce}`; EOF encerra em ≤3 s | integration | `pytest tests/test_desktop_boot.py tests/test_android_boot.py -x` | atualizar existentes |
| SEC-12 | Rust: vetores 52431 (+ recusa do vetor antigo, porta errada, nonce errado) | unit Rust | `cd frontend/src-tauri && cargo test --locked` (CI windows-latest) | atualizar `sidecar.rs` |
| SEC-12 | smoke do exe congelado (prova nova + 2º bind falha) em macOS e Windows | CI release | `release.yml` | atualizar |
| SEC-12 | Android `local`: sobe e fica `pronto` | manual | aparelho/emulador (`apk-local.sh`) | humano |

### Sampling Rate
- **Per task commit:** o arquivo de teste tocado (`-k` do requisito), < 30 s cada.
- **Per wave merge:** `pytest tests/test_deploy_scripts.py tests/test_cadeia_release.py tests/test_versao.py tests/test_desktop_guard.py tests/test_desktop_modo.py tests/test_desktop_boot.py tests/test_android_boot.py -q` + `npx vitest run scripts/latest-json.test.mjs`.
- **Phase gate:** suíte completa (backend + frontend) verde, `actionlint .github/workflows/*.yml` e `shellcheck -S warning deploy/*.sh` sem achado novo, antes de `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `backend/tests/test_deploy_scripts.py` — SEC-05, SEC-08 (`bash -n` de `deploy/*.sh` + `scripts/versao.sh`)
- [ ] `backend/tests/test_cadeia_release.py` — SEC-09, SEC-10, SEC-11 (YAML/versao/lock)
- [ ] `frontend/scripts/latest-json.test.mjs` — SEC-11
- [ ] `criar_socket` + testes em `test_desktop_modo.py`/`test_desktop_boot.py` — SEC-12
- Framework: nenhum a instalar.

## Testes e arquivos existentes que **precisam mudar**

| Arquivo | Onde | Mudança |
|---------|------|---------|
| `backend/app/desktop_guard.py` | `prova_de` (l.40-42), chamada (l.104), docstring (l.17-18) | assinatura `prova_de(token, nonce, porta)`; `self._porta` |
| `backend/app/desktop.py` | `main()` l.160-202; docstring l.16-18 | `criar_socket`, `SAIDA_PORTA_OCUPADA`, `Server.run(sockets=[…])` |
| `backend/app/android.py` | docstring l.9 | só texto ("HMAC de `{porta}:{nonce}`") |
| `frontend/src-tauri/src/sidecar.rs` | `prova_valida` (l.691-704), `resposta_valida` (l.~605-615), `saudavel` (l.~572-597), comentários (l.1-12, l.569-571), testes `prova_confere_com_hmac_do_python`/`prova_errada_e_recusada` (l.834-851), constantes (l.~780-785) | mensagem `"{porta}:{nonce}"`, novo `PROVA`, novo `PROVA_ANTIGA` recusado |
| `frontend/android/app/src/local/.../RuntimeBackend.kt` | l.198, l.218-220 | `"$porta:$nonce"` |
| `backend/tests/test_desktop_guard.py` | `test_health_com_nonce_devolve_a_prova_hmac` (l.222-228), `test_prova_muda_com_o_nonce_e_com_o_token` (l.231-239) | fórmula com porta; + vetor fixo; + prova antiga recusada |
| `backend/tests/test_desktop_boot.py` | `test_health_prova_o_token_sem_entrega_lo` (l.163-168) | `esperado` com `f"{no_ar.porta}:{nonce}"` |
| `backend/tests/test_android_boot.py` | `test_health_prova_o_token_da_casca` (l.185-190) | idem com `no_ar["porta"]` |
| `backend/tests/test_desktop_modo.py` | `FILHO_BOOT` + `test_desktop_inicializa_antes_de_limpar_o_ambiente_e_sobe_sem_proxy_headers` (~l.239-285) | gravar `uvicorn.Server.run` em vez de `uvicorn.run` |
| `.github/workflows/release.yml` | l.159-181 (`tauri build`), smoke l.145-147, comentário l.117 | `-- --locked` ×3, prova nova, 2º bind falha |
| `scripts/versao.sh` | `escrever()` e bloco de conferência | sincronizar/conferir `Cargo.lock` |
| `backend/tests/test_versao.py` | — | `test_cargo_lock_espelha_o_version` |
| `deploy/preflight.sh`, `deploy/deploy.sh`, `deploy/.env.example`, `deploy/README.md` | ver SEC-05/08 | |
| `CHANGELOG.md` (`[Não lançado]`), `TAREFAS_PENDENTES.md` (min-release-age + regenerar locks em PR do Dependabot), `.planning/codebase/CONCERNS.md:162` (risco SO_REUSEADDR/health) | docs | só onde há comportamento visível/dívida registrada |

## Security Domain

### Applicable ASVS Categories (nível 1; `security_enforcement: true`, bloqueia em `high`)
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V1 Architecture / V14 Config & Build | yes | cadeia de suprimentos: `--require-hashes`, `--locked`, Dependabot, escopo mínimo de segredo de CI |
| V2 Authentication | no (nenhuma rota de auth muda) | — |
| V3 Session Management | no | — |
| V4 Access Control | parcial | token local + Host/Origin do `DesktopGuard` (inalterados) |
| V5 Input Validation | yes | nonce `[0-9a-f]{32}`, porta 1–65535 (já validados), formato da `age1…` |
| V6 Cryptography | yes | HMAC-SHA256 stdlib/`hmac` crate; comparação em tempo constante; sem criptografia caseira. Backup cifrado com `age` |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Sequestro de porta loopback no Windows (`SO_REUSEADDR`) | Spoofing/Tampering | `SO_EXCLUSIVEADDRUSE` + prova HMAC amarrada à porta |
| Replay da prova em outra porta/instância | Spoofing | mensagem `{porta}:{nonce}` com nonce novo por sonda |
| Dependência adulterada no deploy | Tampering | `pip install --require-hashes` |
| Vazamento da chave de assinatura via passos de terceiros | Information disclosure | `env` só no passo `tauri build` + teste estrutural |
| Release com versão/lock incoerente ou plataforma duplicada no `latest.json` | Tampering | `guarda` + `--locked` + `latest-json` estrito |
| Backup em claro | Information disclosure | `FINCONTROL_BACKUP_PUBKEY` obrigatória no preflight |
| Ação de terceiros comprometida | Supply chain | SHA fixado + Dependabot semanal com cooldown |

## Sources

### Primary (HIGH confidence)
- Código do repo lido nesta sessão: `deploy/{preflight,deploy,backup}.sh`, `scripts/versao.sh`, `.github/workflows/{release,testes,security}.yml`, `frontend/scripts/latest-json.mjs`, `backend/app/{desktop,desktop_guard,android,main}.py`, `frontend/src-tauri/src/sidecar.rs`, `RuntimeBackend.kt`, testes `test_desktop_*`, `test_android_boot`, `test_versao`
- Spikes executados: venv 3.12 + `pip install --require-hashes -r requirements.lock`; bind/uvicorn `sockets=[…]` (`/tmp/p6spike.py`); preflight protótipo em árvore temporária; `versao.sh` em árvore temporária; `latest-json.mjs` com duplicata; verificador YAML de `release.yml`; `check-jsonschema` no `dependabot.yml`; HMAC com Python e `openssl`
- https://github.com/tauri-apps/tauri/blob/dev/crates/tauri-cli/src/interface/rust/desktop.rs — `cargo_command`
- `npx tauri build --help` (tauri-cli 2.11.4)
- https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference — `directory`, `groups`, `cooldown`, `labels`
- https://learn.microsoft.com/en-us/windows/win32/winsock/using-so-reuseaddr-and-so-exclusiveaddruse

### Secondary (MEDIUM confidence)
- `anyio/_core/_sockets.py:343-347` (padrão win32→EXCLUSIVEADDRUSE) instalado localmente
- tauri issue #5079 (args após o 1º `--` vão ao `cargo build`)

### Tertiary (LOW confidence)
- comportamento do Dependabot com ações SHA-pinadas e `# stable` (A3), Proactor com socket pré-ligado (A1)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — nada novo; tudo já no lock/CI
- Architecture: HIGH — padrão já usado no `android.py`; fluxo Rust lido de ponta a ponta
- Pitfalls: HIGH — Android/Cargo.lock/`FILHO_BOOT` verificados por leitura e spike; Windows/Dependabot parcialmente `[ASSUMED]`

**Research date:** 2026-12-20
**Valid until:** 30 dias (o schema/limites do Dependabot e o tauri-cli mudam devagar; revisar se subirem o CLI do Tauri)
