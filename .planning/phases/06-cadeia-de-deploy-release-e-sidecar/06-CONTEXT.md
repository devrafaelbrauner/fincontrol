# Phase 6: Cadeia de Deploy, Release e Sidecar - Context

**Gathered:** 2026-12-20
**Status:** Ready for planning

<domain>
## Phase Boundary

Nenhum deploy, build de release ou sidecar desktop consegue sair inseguro, adulterado ou com versão inconsistente. Requisitos: SEC-05, SEC-08, SEC-09, SEC-10, SEC-11, SEC-12. Escopo: `deploy/`, `.github/`, `frontend/src-tauri`, `frontend/scripts/latest-json.mjs`, `backend/app/desktop.py`/`desktop_guard.py`, `scripts/versao.sh`.

Critérios de sucesso do ROADMAP:
1. `deploy/preflight.sh` falha sem `FINCONTROL_BACKUP_PUBKEY` e `deploy/deploy.sh` instala com `pip install --require-hashes -r requirements.lock`.
2. O repositório tem `dependabot.yml` cobrindo actions, cargo, npm e pip.
3. `TAURI_SIGNING_PRIVATE_KEY` só está no ambiente do passo do `tauri build`; `pip install` e PyInstaller do sidecar rodam sem a chave.
4. `tauri build` usa `--locked`, o job `release` falha quando a tag difere de `VERSION` ou `Cargo.toml`, e `latest-json.mjs` falha quando uma plataforma se repete.
5. O sidecar no Windows liga a porta com `SO_EXCLUSIVEADDRUSE` e a prova de `/api/health` amarra a porta ao nonce.

</domain>

<decisions>
## Implementation Decisions

### SEC-05 (preflight)
- `deploy/preflight.sh check` falha sempre sem `FINCONTROL_BACKUP_PUBKEY` (hoje não lê a variável: `preflight.sh:32-64`; `backup.sh:14-18,30,52-86` só cifra com `age` quando a chave existe; `.env.example:59` a deixa de fora). `preflight.sh gen` passa a orientar a chave. `deploy/README.md` e `.env.example` ganham o passo de gerar/instalar a chave `age` pública e **testar backup + restore antes do deploy**, porque o preflight roda antes do `git pull` (`deploy.sh:44-45`) e bloqueia todo deploy até a VPS ter a chave. — **Reversibility:** easy no código, mas operacionalmente disruptivo até o `.env` da VPS ser corrigido (não dá para conferir o `.env` real daqui).

### SEC-08 (deploy instala o lock)
- `deploy.sh:59-61` troca `pip install -r requirements.txt` por `pip install --require-hashes -r requirements.lock` (o lock de produção já existe, com hashes: `backend/requirements.lock:1-13`). Desktop/Android (`requirements-desktop.txt`, `requirements-android.txt`) ficam fora (SEC-08 cobre a VPS).

### SEC-09 (dependabot)
- Criar `.github/dependabot.yml` com 4 ecossistemas: `github-actions` em `/`, `cargo` em `/frontend/src-tauri`, `npm` em `/frontend`, `pip` em `/backend`; semanal, grupos por ecossistema. Ações já são fixadas por SHA (AGENTS.md:231): preservar. Para pip, os `.txt` são a fonte e os dois locks com hash são regenerados/conferidos no CI (`testes.yml`): documentar que um PR do Dependabot em pip exige regenerar os locks. Os gates `pip-audit`/`npm audit`/`cargo audit` (security.yml) continuam como estão. O `min-release-age` do npm é ignorado pelo npm 10 (`frontend/.npmrc:7-11`): registrar em `TAREFAS_PENDENTES.md`, fora do escopo.

### SEC-10 (chave de assinatura)
- Parece já atendido: `TAURI_SIGNING_PRIVATE_KEY` e a senha estão em `env` de passo apenas nos passos `tauri build` macOS e Windows (`release.yml:159-181`). Verificar linha a linha que `pip install` e PyInstaller do sidecar não herdam a chave (nível de job/workflow) e **travar com teste/verificação** (ex.: script que falha se a chave aparecer fora do passo `tauri build`), sem refatorar além disso.

### SEC-11 (release)
- `tauri build` ganha `--locked`. A checagem de tag contra `VERSION`/espelhos já existe (`release.yml`; `scripts/versao.sh`): garantir que ela inclui `Cargo.toml` e falha antes de qualquer build/publicação. `frontend/scripts/latest-json.mjs:51-79` falha quando um segundo asset assinado cai numa plataforma já preenchida (hoje sobrescreve em silêncio); preferência MSI sobre NSIS vira explícita. Teste do script com fixtures. `VERSION` continua a fonte de verdade.

### SEC-12 (sidecar Windows)
- Python liga a porta com `SO_EXCLUSIVEADDRUSE` no Windows, criando o socket antes e passando-o ao `uvicorn.Server.run(sockets=[sock])` (hoje `desktop.py:166,201` usa `uvicorn.run(host, port)`). A prova do `/api/health` passa a ser `HMAC-SHA256(token, "{porta}:{nonce}")` (hoje `HMAC(token, nonce)`: `sidecar.rs:375-396,569-615,691-704`, `desktop_guard.py:95-105`), com a mensagem canônica idêntica em Python e Rust e vetores de teste fixos nos dois lados; shell e sidecar são empacotados juntos, então a mudança é atômica. O intervalo entre Rust escolher a porta (`sidecar.rs:563-566`) e Python ligar permanece (risco residual documentado); o bind exclusivo + prova amarrada à porta o torna detectável. — **Reversibility:** moderate (protocolo muda nos dois componentes juntos). Só é testável por completo no Windows (job `windows-latest` de `testes.yml:107-136` roda os testes Rust); em macOS valem os vetores HMAC e o comportamento Python.

### Decided autonomously
- [escopo] Só SEC-05, SEC-08..12. SEC-10 sem refatoração além da trava.
- [testes] Mudanças de CI/deploy são verificadas por testes onde possível (script Node do latest-json, vetores HMAC, shell com `bash -n` e testes de preflight em ambiente simulado) — reversible.

### Claude's Discretion
Forma da trava de SEC-10, agrupamento do dependabot, nome do teste de preflight, como expor o socket pré-ligado em `desktop.py`.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `backend/requirements.lock` (hash, py3.12), `deploy/preflight.sh gen`, `scripts/versao.sh`, `release.yml` (smoke do sidecar nos dois SO), `testes.yml` job tauri `windows-latest`, testes `test_desktop_boot.py`/`test_desktop_guard.py`, testes Rust em `sidecar.rs:834-850`.

### Established Patterns
- Actions fixadas por SHA; locks com `uv pip compile`; `FINCONTROL_ENV` agora obrigatório (fase 5); mensagens e docs em português; backend em venv 3.12 (`/tmp/fcvenv12`); frontend `npx vitest`; shell validado com `bash -n`.

### Integration Points
- `desktop.py` ↔ `sidecar.rs` (porta, nonce, token por stdin); `release.yml` ↔ `VERSION`/`Cargo.toml`.

</code_context>

<specifics>
## Specific Ideas

Nada além dos critérios.

</specifics>

<deferred>
## Deferred Ideas

- Eliminar por completo a corrida escolha-de-porta/bind (transferir o socket do Rust); locks com hash para desktop/Android; `min-release-age` do npm no CI.

</deferred>
