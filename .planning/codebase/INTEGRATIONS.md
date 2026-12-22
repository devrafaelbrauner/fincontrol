---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# External Integrations

**Analysis Date:** 2026-12-22

## APIs & External Services

**IA / LLM (opcional; chave fornecida pelo usuário):**
- OpenRouter (`https://openrouter.ai/api/v1/chat/completions`) - provedor padrão; usado em insights mensais, leitura de recibo/PDF (multimodal), chat do assistente e extração de compromissos.
  - Cliente: `httpx` (sem SDK de fornecedor), `backend/app/openrouter.py`; timeout 60 s, 3 tentativas com backoff em 429/500/502/503/504. Router: `backend/app/routers/ia.py`.
  - Auth: o usuário cola a chave na aba "IA"; fica cifrada com Fernet na tabela `config` (`openrouter_api_key_enc`) e é decifrada por `backend/app/cripto.py`. Não é variável de ambiente. Modelo padrão `anthropic/claude-sonnet-4.5`, sobrescrito pela config `modelo_preferido`.
  - Erros: `_sanitizar()` remove a chave exata e qualquer fragmento `sk-...` do texto antes de logar/propagar.
- OpenAI (`https://api.openai.com/v1/chat/completions`) - escolhido automaticamente quando a chave não começa com `sk-or-`; modelo padrão `gpt-4o` (`backend/app/openrouter.py`).
- Só o backend fala com esses provedores; a chave nunca chega ao frontend.

**Web Push (opcional):**
- Serviços de push dos navegadores (FCM / Mozilla autopush / Apple Web Push) via `pywebpush` com VAPID.
  - Cliente: `backend/app/routers/push.py`; endpoints de subscription validados por allowlist (`backend/tests/test_push_allowlist.py`).
  - Auth: `FINCONTROL_VAPID_PUBLIC`, `FINCONTROL_VAPID_PRIVATE`, `FINCONTROL_VAPID_SUBJECT` (precisa ser `mailto:` real; a Apple rejeita subject inválido). Gerar com `python -m app.gerar_vapid` (`backend/app/gerar_vapid.py`). A chave privada entra no retrato de `backend/app/segredos.py`.
  - Desligado sem as chaves. Agendador diário `backend/app/lembretes.py` (task asyncio, 08:00 America/Sao_Paulo; `FINCONTROL_LEMBRETE_HORA`, `FINCONTROL_AGENDADOR=0` desliga). Receptor: evento `push` em `frontend/src/sw.ts`. Não existe no Android `local` (sem `pywebpush`).

**Calendário:**
- Feed `.ics` assinado servido pelo backend (`/calendar/*`, `backend/app/routers/calendario.py`, `backend/app/ics.py`), assinado por apps externos via `webcal://`. Sem chamada de saída.

**Importação de extratos (upload de arquivo, sem API bancária):**
- OFX 1.x/2.x e CSV parseados localmente (`backend/app/routers/importador.py`, migração `backend/app/migrations/023_importacoes.sql`); XML do OFX via `defusedxml`.

**Atualização automática do desktop (Tauri updater):**
- Endpoint: `https://github.com/devrafaelbrauner/fincontrol-releases/releases/latest/download/latest.json` (`frontend/src-tauri/tauri.conf.json` → `plugins.updater.endpoints`).
  - Cliente: `tauri-plugin-updater` 2.11.0 + `frontend/src/atualizacao.ts`; pacotes verificados contra a `pubkey` minisign em `tauri.conf.json` (`createUpdaterArtifacts: true`).
  - Auth: a chave privada de assinatura só existe nos secrets do CI (`TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`) e entra só nos dois passos `tauri build` de `.github/workflows/release.yml`; o job `release` que publica nunca a vê (coberto por `backend/tests/test_cadeia_release.py`).
  - Dívida do updater: `cargo audit` ignora 6 RUSTSEC da crate `zip 4.6.1` (vinda do plugin) com justificativa em `frontend/src-tauri/.cargo/audit.toml`.

**Repositório de releases (público):**
- `devrafaelbrauner/fincontrol-releases` (`env.RELEASES_REPO` em `.github/workflows/release.yml`) recebe `.dmg`, `.msi`, `*-setup.exe`, `*.app.tar.gz`, `*.sig` e `latest.json` via `softprops/action-gh-release` (fixada por SHA) com `RELEASES_PAT` (token com `contents:write` SOMENTE nesse repo; nunca reutilizar token com acesso ao repo do código). Tags com `-` (ex. `v1.2.2-rc.1`) saem como pré-release.
- `latest.json` é montado por `frontend/scripts/latest-json.mjs` (falha se houver plataforma duplicada; prefere MSI a NSIS; testado em `frontend/scripts/latest-json.test.mjs`).
- O repo do código é privado; a VPS o puxa por deploy key.

## Data Storage

**Banco:**
- SQLite (arquivo único `fincontrol.db`)
  - Caminho: diretório `FINCONTROL_DATA` (default `backend/data/`), calculado em `backend/app/db.py`. Nunca ler `backend/data/*.db`.
  - Cliente: `sqlite3` da stdlib, SQL cru, WAL. Esquema por migrações numeradas `backend/app/migrations/NNN_*.sql` (001–024), executadas por `migrate()` de `backend/app/db.py` dentro de `inicializar()` (`backend/app/inicializacao.py`), cada uma em transação; desktop/Android fazem cópia `pre-migracao-*.db` e `PRAGMA quick_check` antes.
- IndexedDB (cache offline e fila de mutações no cliente): `frontend/src/offline/banco.ts`, `fila.ts`, `cache.ts`.

**Armazenamento de arquivos:**
- Só sistema de arquivos local: anexos em `<FINCONTROL_DATA>/uploads/` (`backend/app/routers/anexos.py`); corpo limitado a 25 MB no Caddy e no backend (`backend/tests/test_limite_corpo.py`).

**Backup (age + rclone):**
- `deploy/backup.sh` → `/var/backups/fincontrol` (default `FINCONTROL_BACKUP_DIR`, retenção `FINCONTROL_BACKUP_DIAS`=14) com snapshot consistente `sqlite3 .backup`, `PRAGMA integrity_check` e `uploads.tar.gz`.
- Criptografia `age`: com `FINCONTROL_BACKUP_PUBKEY` (chave pública `age1...`) gera `fincontrol.db.age` e `uploads.tar.gz.age`; só os `.age` vão ao offsite. A chave pública é OBRIGATÓRIA quando há `FINCONTROL_BACKUP_REMOTE` (o script recusa enviar SQLite em claro; o backup local já feito permanece). Sem remoto, a cifragem é opcional e o backup local fica em claro (o banco contém finanças, `token .ics` e segredos).
- Offsite opcional via `rclone` (ex. `b2:bucket/fincontrol`, `FINCONTROL_BACKUP_REMOTE`).
- Agendamento diário às 03:30: `deploy/fincontrol-backup.timer` → `deploy/fincontrol-backup.service`.
- Chave privada age: `~/.fincontrol-keys/backup.age` (fora do repo; gerar com `age-keygen -o`). Um backup anterior à migração `024_totp_cifrado.sql` ainda guarda a semente TOTP em texto plano (`backend/app/totp_segredo.py`): tratar como segredo.

**Cache:**
- Nenhum no servidor. No cliente: precache do Workbox (`frontend/src/sw.ts`); o cache de insights de IA fica no SQLite (`backend/app/migrations/003_insights.sql`).

## Authentication & Identity

**Provedor:**
- Próprio, single-user (sem IdP de terceiros).
  - Senha (argon2) + TOTP opcional (`pyotp`, `valid_window=1`, anti-replay por 95 s em `_totp_ja_usado`) → JWT de acesso de 30 min (`Authorization: Bearer`) + refresh token de 30 dias rotativo em cookie httpOnly em `/api/auth/refresh`, com janela de graça de 30 s e teto de sessões simultâneas (`backend/app/auth.py`, migrações `005_refresh_tokens.sql`, `011_refresh_janela_graca.sql`). Rate limit por IP via slowapi (`5/minute` em login, cadastro e MFA).
  - Semente do TOTP: sempre cifrada com Fernet em `config` (`totp_secret_enc` e `totp_secret_pendente_enc`; `backend/app/totp_segredo.py`). Chave Fernet que não decifra → `TotpIndisponivel` → HTTP 503 (nunca "conta sem MFA"). Ativação em duas etapas (`/api/auth/mfa*`); desativar/iniciar exige prova de fator vigente (`_exigir_fator_vigente`).
  - Passkeys (WebAuthn, lib `webauthn 3.0.1`): `backend/app/webauthn_routes.py`, migração `017_webauthn.sql`; `require_user_verification=True`; `rp_id` e `origin` vêm só de `FINCONTROL_WEBAUTHN_RP_ID` / `FINCONTROL_WEBAUTHN_ORIGIN` (nunca de header), obrigatórios em produção, e `localhost`/`127.0.0.1` são rejeitados em produção. Rotas limitadas a `10/minute`. Só na VPS (fora do Android `local`). O Caddy serve placeholders de `/.well-known/apple-app-site-association` e `/.well-known/assetlinks.json` (`deploy/Caddyfile`; Team ID da Apple e fingerprint do APK reais ainda por preencher).
  - Segredos de dispositivo: cofre `keyring` do Tauri (`cofre_gravar`/`cofre_apagar`, `frontend/src/nativo/cofre.ts`, `frontend/src-tauri/src/lib.rs`); `@aparajita/capacitor-secure-storage`; AndroidKeyStore para o backend embutido (`CofreBackend.kt`).
  - Desbloqueio biométrico: `tauri-plugin-biometry` (Touch ID / Windows Hello), `@aparajita/capacitor-biometric-auth` (`frontend/src/nativo/biometria.ts`, `frontend/src/bloqueio.ts`).
  - Backends embutidos (sidecar desktop, Android `local`): bind apenas em loopback, token de 64 hex por processo (`X-FinControl-Token`), guarda de Host/Origin e prova HMAC no `/api/health`: resposta `{"ok": true, "prova": HMAC-SHA256(token, "{porta}:{nonce}")}` para o header `X-FinControl-Nonce` (o health nunca recebe o token). A mesma mensagem é calculada em `backend/app/desktop_guard.py` (`prova_de`), `frontend/src-tauri/src/sidecar.rs` e `RuntimeBackend.kt`, e conferida em `backend/tests/test_prova_porta_nonce.py` e no smoke do `release.yml`. No Windows o socket usa `SO_EXCLUSIVEADDRUSE` (`backend/app/desktop.py`); um 2º bind com `SO_REUSEADDR` na porta do sidecar tem de falhar. O sidecar encerra quando o stdin recebe EOF (a casca Tauri mantém o pipe aberto; Job Object no Windows).

## Monitoring & Observability

**Rastreio de erros:**
- Nenhum (sem Sentry ou equivalente).

**Logs:**
- `logging` do Python via logger `uvicorn.error` (`backend/app/inicializacao.py`, `backend/app/main.py`); journal do systemd na VPS; `python.stderr` no logcat do Android; log do Capacitor desligado (`loggingBehavior: 'none'` em `frontend/capacitor.config.ts`) para não vazar tokens. Erros de IA são sanitizados (`backend/app/openrouter.py`).
- Health: `GET /api/health` (smoke do desktop em `.github/workflows/release.yml`).

## CI/CD & Deployment

**Hospedagem:**
- VPS Linux própria: Caddy (HTTPS automático Let's Encrypt/ACME, contato `FINCONTROL_ACME_EMAIL`) → uvicorn → SQLite. Config em `deploy/Caddyfile`, `deploy/fincontrol.service`. Atualização com `deploy/deploy.sh` (preflight `deploy/preflight.sh` → `git pull --ff-only` → `pip install --require-hashes -r requirements.lock` → build do frontend → checagem do hash CSP → validar/recarregar Caddy → reiniciar serviço, com trava contra execução concorrente; testado em `backend/tests/test_deploy_scripts.py`). Guia em `deploy/README.md`.
- Binários desktop no repo público `devrafaelbrauner/fincontrol-releases`.

**Pipeline de CI (GitHub Actions, `.github/workflows/`; detalhes em `STACK.md`):**
- `testes.yml` - ruff, pytest (aleatório, ordem fixa e `-k desktop`), eslint + tsc + vitest + vite build, `cargo test --locked`.
- `security.yml` - pip-audit 2.10.1, semgrep 1.187.0 (`p/owasp-top-ten`, não pinado), `npm audit --omit=dev --audit-level=high`, gitleaks (`.gitleaks.toml`), `cargo audit` 0.22.2 (não obrigatório).
- `release.yml` - em tag `v*`: `guarda` (tag `vMAJOR.MINOR.PATCH[-sufixo]` == `VERSION` == espelhos via `scripts/versao.sh`) → `build` por matriz (PyInstaller do sidecar, smoke com HMAC `porta:nonce`, bind exclusivo, 401/200 do token, saída por EOF; depois `tauri build ... -- --locked`) → `release` (`latest.json`, publicação em `fincontrol-releases`). Concorrência serializada por ref.
- `wheels-android.yml` - manual, cibuildwheel de `pydantic-core` Android (`PYDANTIC_CORE_VERSION=2.50.2`, sdist com SHA-256 fixo); artefatos commitados à mão em `frontend/android/app/wheels/`.
- `.github/dependabot.yml` - semanal e agrupado (github-actions, cargo, npm, pip), cooldown de 7 dias.
- APKs Android: build local (`frontend/scripts/apk-release.sh`, `apk-teste.sh`, `apk-local.sh`), fora do CI.

## Environment Configuration

**Variáveis obrigatórias (`backend/.env` de produção; ler só `deploy/.env.example`):**
- `FINCONTROL_ENV`, `FINCONTROL_SECRET_KEY`, `FINCONTROL_FERNET_KEY`, `FINCONTROL_COOKIE_SECURE`, `FINCONTROL_DATA`.
- Grupos opcionais: CORS (`FINCONTROL_CORS_ORIGINS`), passkeys (`FINCONTROL_WEBAUTHN_*`), push (`FINCONTROL_VAPID_*`), agendador, backup (`FINCONTROL_BACKUP_*`). Lista completa em `STACK.md`.
- Build: `VITE_API_BASE` (builds nativos).

**Onde ficam os segredos:**
- VPS: `backend/.env` (carregado por `EnvironmentFile=` do systemd; gitignored) e `/etc/fincontrol/caddy.env` para o Caddy; validados por `deploy/preflight.sh check`.
- Chave de IA: cifrada na tabela `config` do SQLite. Semente TOTP: cifrada na mesma tabela.
- CI: GitHub Actions secrets (`VITE_API_BASE`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `RELEASES_PAT`).
- Assinatura Android: `~/.fincontrol-keys/keystore.properties` + keystore fora do repo. Chave privada age de backup: `~/.fincontrol-keys/backup.age` (fora do repo).
- Em dispositivo: keychains/keystores do SO (ver Authentication).

## Webhooks & Callbacks

**Entrada:**
- Nenhum webhook de terceiros. Superfície de entrada: rotas próprias `/api/*` e `/calendar/*` e os arquivos estáticos `.well-known` do `deploy/Caddyfile`.

**Saída:**
- Mensagens Web Push para endpoints de subscription fornecidos pelo cliente (`backend/app/routers/push.py`).
- HTTPS para OpenRouter / OpenAI (`backend/app/openrouter.py`).
- Updater do desktop consulta o `latest.json` no GitHub (lado cliente).
- CORS: origens do Capacitor (`capacitor://localhost`, `https://localhost`) e do Tauri (`tauri://localhost`, `http://tauri.localhost`) sempre permitidas; extras por `FINCONTROL_CORS_ORIGINS` (`origens_cors()` em `backend/app/main.py`).

---

*Integration audit: 2026-12-22*
