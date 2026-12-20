---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# External Integrations

**Analysis Date:** 2026-12-19

## APIs & External Services

**AI / LLM (optional; user-supplied key):**
- OpenRouter (`https://openrouter.ai/api/v1/chat/completions`) - default provider; used for monthly insights, receipt/PDF reading (multimodal), assistant chat and commitments extraction.
  - SDK/Client: `httpx` (no vendor SDK), `backend/app/openrouter.py`; 60 s timeout, 3 attempts with backoff on 429/5xx. Router: `backend/app/routers/ia.py`.
  - Auth: user pastes the key in the app's "IA" tab; stored Fernet-encrypted in the `config` table (`openrouter_api_key_enc`), decrypted by `backend/app/cripto.py`. Not an env var. Default model `anthropic/claude-sonnet-4.5`, overridable via `modelo_preferido` config.
- OpenAI (`https://api.openai.com/v1/chat/completions`) - selected automatically when the key does not start with `sk-or-`; default model `gpt-4o` (`backend/app/openrouter.py`).
- Only the backend talks to these providers; keys never reach the frontend.

**Web Push (optional):**
- Browser push services (FCM / Mozilla autopush / Apple Web Push), reached through `pywebpush` with VAPID.
  - SDK/Client: `pywebpush` in `backend/app/routers/push.py`; subscription endpoints are validated against an allowlist (`backend/tests/test_push_allowlist.py`).
  - Auth: `FINCONTROL_VAPID_PUBLIC`, `FINCONTROL_VAPID_PRIVATE`, `FINCONTROL_VAPID_SUBJECT` (must be a real `mailto:` — Apple rejects invalid subjects). Generate with `python -m app.gerar_vapid` (`backend/app/gerar_vapid.py`).
  - Disabled when keys are absent. Daily scheduler `backend/app/lembretes.py` (asyncio task, 08:00 America/Sao_Paulo by default; `FINCONTROL_LEMBRETE_HORA`, `FINCONTROL_AGENDADOR=0` to disable). Receiver: `frontend/src/sw.ts` (`push` event).

**Calendar:**
- Signed `.ics` calendar feed served by the backend (`/calendar/*`, `backend/app/routers/calendario.py`, `backend/app/ics.py`); consumed by external calendar apps via `webcal://`. Outbound-free (clients subscribe).

**Bank statement import (file upload, no live bank API):**
- OFX 1.x/2.x and CSV uploads parsed locally (`backend/app/routers/importador.py`, migration `backend/app/migrations/023_importacoes.sql`); OFX XML parsed with `defusedxml`.

**Desktop auto-update:**
- GitHub Releases of `devrafaelbrauner/fincontrol-releases` - `https://github.com/devrafaelbrauner/fincontrol-releases/releases/latest/download/latest.json` (`frontend/src-tauri/tauri.conf.json` `plugins.updater.endpoints`).
  - Client: `tauri-plugin-updater` + `frontend/src/atualizacao.ts`; packages verified against the minisign `pubkey` in `tauri.conf.json`.
  - Auth: private signing key exists only in CI (`TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`).

## Data Storage

**Databases:**
- SQLite (single file `fincontrol.db`)
  - Connection: `FINCONTROL_DATA` directory (default `backend/data/`); path computed in `backend/app/db.py`.
  - Client: stdlib `sqlite3`, raw SQL, WAL mode. Schema via numbered SQL migrations `backend/app/migrations/NNN_*.sql`, run on import by `backend/app/db.py` `migrate()` (each in a transaction; desktop/Android take a pre-migration backup copy and `PRAGMA quick_check` first).
- IndexedDB (client-side offline cache and mutation queue): `frontend/src/offline/banco.ts`, `fila.ts`, `cache.ts`.

**File Storage:**
- Local filesystem only: attachments under `<FINCONTROL_DATA>/uploads/` (`backend/app/routers/anexos.py`); request body capped at 25 MB by Caddy and by backend (`backend/tests/test_limite_corpo.py`).
- Backups: `deploy/backup.sh` → `/var/backups/fincontrol` (default, 14-day retention) + optional offsite via `rclone` (e.g. `b2:bucket/fincontrol`), snapshot encrypted with `age` (`FINCONTROL_BACKUP_PUBKEY`, mandatory with a remote). Scheduled daily 03:30 by `deploy/fincontrol-backup.timer`.

**Caching:**
- None server-side. Client: Workbox precache (`frontend/src/sw.ts`), AI-insight cache stored in SQLite (`backend/app/migrations/003_insights.sql`).

## Authentication & Identity

**Auth Provider:**
- Custom, single-user (no third-party IdP).
  - Implementation: password (argon2) + TOTP (`pyotp`, anti-replay) → 30-min JWT access token (`Authorization: Bearer`) + 30-day rotating refresh token in an httpOnly cookie on `/api/auth/refresh` with a 30 s grace window (`backend/app/auth.py`, migrations `005_refresh_tokens.sql`, `011_refresh_janela_graca.sql`). Login rate-limited 5/min per IP (slowapi).
  - Passkeys (WebAuthn) alternative: `backend/app/webauthn_routes.py`, migration `017_webauthn.sql`. Production must pin `FINCONTROL_WEBAUTHN_RP_ID` and `FINCONTROL_WEBAUTHN_ORIGIN`. Caddy serves placeholder `/.well-known/apple-app-site-association` and `/.well-known/assetlinks.json` (`deploy/Caddyfile`; real Apple Team ID / APK fingerprint still to be filled).
  - Device secrets: Tauri `keyring` vault commands (`cofre_gravar`/`cofre_apagar`, `frontend/src/nativo/cofre.ts`, `frontend/src-tauri/src/lib.rs`); Capacitor `@aparajita/capacitor-secure-storage`; Android AndroidKeyStore for the embedded backend (`CofreBackend.kt`).
  - Biometric unlock: `tauri-plugin-biometry` (Touch ID / Windows Hello), `@aparajita/capacitor-biometric-auth` (`frontend/src/nativo/biometria.ts`, `frontend/src/bloqueio.ts`).
  - Embedded backends (desktop sidecar, Android `local`): loopback-only bind plus per-process 64-hex token (`X-FinControl-Token`), Host/Origin guard, HMAC nonce proof on `/api/health` (`backend/app/desktop_guard.py`, `backend/app/desktop.py`, `backend/app/android.py`, `frontend/src-tauri/src/sidecar.rs`).

## Monitoring & Observability

**Error Tracking:**
- None detected (no Sentry or equivalent).

**Logs:**
- Python `logging` via the `uvicorn.error` logger (`backend/app/main.py`); systemd journal on the VPS; Android `python.stderr` in logcat; Capacitor logging disabled (`loggingBehavior: 'none'` in `frontend/capacitor.config.ts`) to avoid leaking tokens.
- Health endpoint `GET /api/health` (used by the desktop smoke test in `.github/workflows/release.yml`).

## CI/CD & Deployment

**Hosting:**
- Self-managed Linux VPS: Caddy (auto-HTTPS via Let's Encrypt/ACME, contact `FINCONTROL_ACME_EMAIL`) → uvicorn → SQLite. Config `deploy/Caddyfile`, `deploy/fincontrol.service`; update with `deploy/deploy.sh` (preflight → `git pull --ff-only` → pip install → frontend build → CSP hash check → Caddy validate/reload → restart). Repo is private; VPS pulls via a deploy key.
- Desktop/native binaries hosted on the public GitHub repo `devrafaelbrauner/fincontrol-releases`.

**CI Pipeline:**
- GitHub Actions (all actions pinned by commit SHA), `.github/workflows/`:
  - `testes.yml` - on push to `main` and PRs: backend pytest (Ubuntu, Python 3.12, hash-locked deps, lock-freshness check with `uv==0.13.10`), frontend `tsc` + `vitest` + `vite build` (Node 22), Tauri `cargo test --locked` (Windows).
  - `security.yml` - `pip-audit --strict` (2.10.1), `semgrep` (1.187.0, `p/owasp-top-ten`), `npm audit --omit=dev --audit-level=high`, gitleaks (`.gitleaks.toml`), `cargo audit` (0.22.2, non-blocking).
  - `release.yml` - on `v*` tags: guard (tag == `VERSION` == mirrors) → PyInstaller sidecar build + smoke test → `tauri build` (macOS `aarch64-apple-darwin` app+dmg; Windows msi, NSIS fallback) → `latest.json` via `frontend/scripts/latest-json.mjs` → publish with `softprops/action-gh-release` to `fincontrol-releases` using `RELEASES_PAT`.
  - `wheels-android.yml` - manual; cibuildwheel builds `pydantic-core` Android wheels (arm64_v8a, x86_64) for Python 3.13 from a hash-checked sdist.
- Android APKs are built locally (`frontend/scripts/apk-release.sh`, `apk-teste.sh`, `apk-local.sh`), not in CI.

## Environment Configuration

**Required env vars (production backend `.env`):**
- `FINCONTROL_ENV`, `FINCONTROL_SECRET_KEY`, `FINCONTROL_FERNET_KEY`, `FINCONTROL_COOKIE_SECURE`, `FINCONTROL_DATA`
- Optional groups: CORS (`FINCONTROL_CORS_ORIGINS`), passkeys (`FINCONTROL_WEBAUTHN_*`), push (`FINCONTROL_VAPID_*`), scheduler, backup (`FINCONTROL_BACKUP_*`). Full list in `STACK.md` and `deploy/.env.example`.
- Build-time: `VITE_API_BASE` (native builds).

**Secrets location:**
- VPS: `backend/.env` (loaded by systemd `EnvironmentFile=`; gitignored) and `/etc/fincontrol/caddy.env` for Caddy; validated by `deploy/preflight.sh check`.
- AI provider key: encrypted in the SQLite `config` table.
- CI: GitHub Actions secrets (`VITE_API_BASE`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `RELEASES_PAT`).
- Android release signing: `~/.fincontrol-keys/keystore.properties` + keystore outside the repo. Backup age private key: `~/.fincontrol-keys/backup.age` (outside the repo).
- Device-level: OS keychains/keystores (see Authentication).

## Webhooks & Callbacks

**Incoming:**
- None (no third-party webhooks). Inbound surfaces are only the app's own `/api/*` and `/calendar/*` routes, plus the static `.well-known` association files in `deploy/Caddyfile`.

**Outgoing:**
- Web Push messages to browser push-service endpoints supplied by the client subscription (`backend/app/routers/push.py`).
- HTTPS calls to OpenRouter / OpenAI (`backend/app/openrouter.py`).
- Desktop updater polls the GitHub `latest.json` endpoint (client-side).
- CORS: Capacitor (`capacitor://localhost`, `https://localhost`) and Tauri (`tauri://localhost`, `http://tauri.localhost`) origins are always allowed; extras via `FINCONTROL_CORS_ORIGINS` (`backend/app/main.py`).

---

*Integration audit: 2026-12-19*
