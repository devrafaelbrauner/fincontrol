# Phase 5: Endurecimento de Autenticação e API - Research

**Researched:** 2026-12-20
**Domain:** FastAPI 0.165.0 / SQLite auth hardening (TOTP-at-rest, SlowAPI limits, boot-time env policy, status-endpoint opacity, provider-error opacity) + minimal React/TS contract changes
**Confidence:** HIGH — every central design below was reproduced by running code in this session (spikes in `/tmp/spike`, outside the repo, deleted afterwards); the few `[ASSUMED]` items are in the Assumptions Log.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**SEC-07: status sem revelar conta/passkey**
- `/api/auth/status` e `/api/auth/webauthn/status` devolvem resposta idêntica com ou sem conta/passkey. O login do app passa a não depender desses booleanos: sempre mostra o formulário de senha e tenta passkey sem usar o booleano. Criar conta pela UI só em dev/local (produção usa `setup_user`). `POST /auth/webauthn/login/begin` deixa de devolver o 404 que revela ausência de passkey. Consumidores: `api.ts:186-198` (`contaConfigurada`), `passkeys.ts:110-116` (`temPasskey`), `Login.tsx:123-130,257-276`, e os testes que fixam os booleanos (`api.test.ts`, `Login.test.tsx`, `test_webauthn.py`). Desktop/Android locais usam `/auth/status` com o token do guard no boot; os boot tests precisam continuar passando. — **Reversibility:** medium — contrato de …

**SEC-04: totp_secret cifrado em repouso**
- `config` é tabela chave/valor (`001_inicial.sql:91-94`); `totp_secret` e `totp_secret_pendente` ficam em texto plano e são lidos/escritos em `auth.py:397-407,539-548,578-583,622-656` e `setup_user.py:45-55`. Migration SQL aditiva `024` (nova chave/slot cifrado) + backfill Python idempotente no boot (`inicializar()`) que cifra com `cripto.criptografar`, confere a leitura (`descriptografar`) e só então apaga o texto plano; se a chave/validação falhar, não apaga nada e falha alto. O texto plano nunca é lido depois do backfill. Teste de migração usa **cópia de um banco** pré-024 com TOTP existente e prova que o login com MFA continua funcionando. — **Reversibility:** hard — depois de remover o texto plano a chave Fernet precisa continuar est…

**SEC-01: desativar MFA**
- `POST /api/auth/mfa/desativar` (`auth.py:643-656`) exige a senha atual **e** o TOTP vigente (o corpo já tem `senha` opcional em `CodigoBody`; UI em `Config.tsx:137-142,323-327` passa a pedir a senha). Testes do fluxo `/auth/mfa/*` (hoje `test_access_revogavel.py:144-238` cobre sessões, não a política). — **Reversibility:** medium (contrato de endpoint/UI).

**SEC-02: limite de login**
- Remover o teto global `30/minute` de chave constante `"login"` (`auth.py:383-385`); manter `5/minute` por IP. 429 continua com `Retry-After` (handler `main.py:38-58`). Teste multi-IP (IP A esgota; IP B ainda entra) usando `limiter_ligado` da fase 2 (precisa de forma de simular IPs distintos, p.ex. `X-Forwarded-For`/client host do TestClient). — **Reversibility:** medium (limiar ajustável).

**SEC-03: FINCONTROL_ENV**
- Ausente = recusa subir com mensagem clara (modos embutidos desktop/android já são estritos); desenvolvimento exige `FINCONTROL_ENV=dev` explícito (conftest/CI/dev docs passam a defini-lo). Hoje o default `"dev"` está em `auth.py:23` e `segredos.py:43`. VPS já define `production` (`deploy/.env.example:7`, `preflight.sh:34-55`). — **Reversibility:** medium.

**Decided autonomously**
- [SEC-07 feed] `/calendar/{token}.ics`: limite 10/minuto por IP com o `limiter` compartilhado e o handler de 429 comum, teste de 429 + `Retry-After` — reversible: limiar ajustável.
- [SEC-06] `OpenRouterError`: detalhe só no log do servidor (`logging`, sem segredos nem corpo do prompt), cliente recebe mensagem fixa por rota; as 12 rotas de `ia.py` + `openrouter.py` (`texto[:300]`, exceção de rede, JSON, `resp.text[:300]`). Teste: provedor falho com texto sentinela não aparece na resposta e aparece no log — reversible.
- [escopo] Só SEC-01..04, 06, 07. SEC-05 e SEC-08..12 ficam para a fase 6. Sem UI-SPEC: mudanças de frontend são mínimas (um campo de senha e remoção de dependência de booleanos), reaproveitando componentes existentes.

### Claude's Discretion
Textos das mensagens fixas, forma de simular IPs nos testes, nome do slot cifrado e do backfill, como o frontend sinaliza "criar conta" em dev/local.

### Deferred Ideas (OUT OF SCOPE)
- SEC-05, SEC-08..12 (fase 6); códigos de recuperação/WebAuthn como fator de desativar MFA; contador global só de falhas; rate limit persistente/multi-worker.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SEC-01 | Desativar o MFA exige a senha (decisão: senha **e** TOTP), e `/auth/mfa/*` tem teste do fluxo | §SEC-01 (ordering password-first, 403 vs 401 trap, 7 existing call sites to update, new policy tests) |
| SEC-02 | Teto de login separa IP de global; teste do 429 com `Retry-After` | §SEC-02 (spike: `TestClient(app, client=(ip, port))`; XFF is ignored by the app; global bucket measured at 30) |
| SEC-03 | Backend recusa subir inseguro com `FINCONTROL_ENV` ausente | §SEC-03 (all 3 readers, embedded modes don't set ENV, exact error text, tests/docs/scripts to flip) |
| SEC-04 | `totp_secret` cifrado em repouso com migração sem perda | §SEC-04 (spiked: trigger-based 024, atomic backfill, wrong-key behavior, copy-DB test recipe, fail-closed reader) |
| SEC-06 | Erros do provedor de IA como mensagens fixas; detalhe só no log | §SEC-06 (12 sites verified, single helper, sanitizer, caplog test) |
| SEC-07 | Status sem revelar conta/passkey; feed `.ics` com rate limit | §SEC-07 (prod-constant / non-prod honest design; webauthn decoy spiked; feed limiter; frontend + test list) |
</phase_requirements>

## Summary

Phase 5 touches six independent seams in code that is already well-factored: `auth.py` (login limiter, MFA, status), a new tiny secret-at-rest module plus migration `024`, `segredos.py`/`inicializacao.py` (env policy), `webauthn_routes.py` (decoy begin, constant status), `calendario.py` (feed limiter), and `ia.py`/`openrouter.py` (opaque errors). No new third-party package is needed (SlowAPI 0.1.10, cryptography 50.0.2, pyotp 2.12.2, webauthn 3.0.1, FastAPI 0.165.0 are already locked). The frontend change is small: one password field in `Config.tsx`, `mfaAlterar(acao, codigo, senha?)`, and `Login.tsx` no longer reads `/auth/status`/`/auth/webauthn/status` booleans except to offer "Criar conta" outside production.

The two things that decide whether the phase is safe are (1) **fail-closed behavior around the encrypted TOTP**: if the encrypted slot exists but cannot be decrypted (wrong/rotated key), login must refuse (503), never skip MFA, because `config_get(...)` truthiness currently drives "MFA required"; and (2) the **status-endpoint design for desktop/Android first run**: `/auth/status` cannot be constant everywhere, because the desktop/Android boot tests (`test_desktop_boot.py:178`, `test_android_boot.py:199,211`, `test_desktop_modo.py:116`) and the first-run UI depend on the honest value behind the loopback guard. Production is the only network-exposed mode, so the status is a constant there and honest in dev/embedded modes.

**Primary recommendation:** Implement in this order — SEC-03 (env policy + flip conftest/docs first so everything else runs under an explicit env), SEC-04 (new leaf module `totp_segredo.py`, migration `024` with triggers, backfill in `inicializar()` right after `migrate()`, move every reader/writer/test to the helper), SEC-01, SEC-02, SEC-07, SEC-06. All use existing patterns; no new dependency.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| TOTP secret at rest | Database / Storage (`config` rows) + API/Backend (`cripto`, `totp_segredo`) | — | Key lives in the secrets snapshot (`segredos`), never in the DB; ciphertext in `config` |
| Backfill of legacy plaintext | API / Backend boot (`inicializar()`) | Database (migration 024 guard triggers) | Needs the Fernet key → Python only; SQL can only add guards |
| MFA-disable policy (password + TOTP) | API / Backend | Browser / Client (password field) | Policy enforced server-side; UI only collects the field |
| Per-IP login limit | API / Backend (SlowAPI key = remote address) | Reverse proxy (Caddy + uvicorn `--proxy-headers`) | IP truth comes from uvicorn's proxy-header handling, not the app |
| Env policy (`FINCONTROL_ENV`) | API / Backend boot (`inicializar`/`segredos`) | Deploy scripts/docs/CI/conftest | Boot refuses; dev tooling must opt in explicitly |
| Status opacity (`/auth/status`, `/webauthn/status`, `login/begin`) | API / Backend | Browser (Login no longer branches on booleans) | The leak is server-side; client must not depend on it |
| "Criar conta" affordance in dev/local | Browser / Client (Login) | API (`/auth/status` honest outside prod) | First-run needs a signal only in non-exposed modes |
| Calendar feed throttle | API / Backend (SlowAPI on public route) | Reverse proxy | Public capability URL; same limiter singleton |
| Provider-error opacity | API / Backend (`ia.py` helper + `openrouter.py` logging) | — | Client gets fixed text; detail to server log only |

## Standard Stack

No new libraries. All versions read from `backend/requirements.lock` this session (`[VERIFIED: backend/requirements.lock:606,681,952,1444,1541,1680]`).

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| cryptography (Fernet) | 50.0.2 | Encrypt `totp_secret` at rest via existing `app/cripto.py` | Already the project's at-rest cipher (OpenRouter key) |
| pyotp | 2.12.2 | TOTP verify (unchanged) | Existing |
| slowapi | 0.1.10 | Per-IP limits incl. the new feed limit | Existing `auth.limiter` singleton |
| webauthn (py_webauthn) | 3.0.1 | Decoy `generate_authentication_options` | Existing |
| FastAPI / Starlette TestClient | 0.165.0 / 1.10.0 | `TestClient(app, client=(ip, port))` to simulate IPs | Existing |
| pytest / pytest-randomly | 9.2.0 / 5.1.0 | Random-order-safe tests | Existing (`requirements-dev.lock:1466,1472`) |
| Vitest | 4.1.x | Frontend tests | Existing |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New slot key `totp_secret_enc` (recommended) | `ALTER TABLE config ADD COLUMN cifrado` flag on the same key | A same-key flag breaks the downgrade→re-enroll→upgrade round trip (old code upserts plaintext into a row flagged encrypted → decrypt fails → lockout). Separate slot name + trigger is simpler and precedent exists (`openrouter_api_key_enc`) |
| Triggers as the SQL of 024 | A marker row `INSERT OR IGNORE ... ('totp_cifra_versao','1')` | Marker is purely decorative; triggers actually enforce "plaintext is never written again" and make any un-migrated test fixture fail loudly. Marker is an acceptable fallback if the planner dislikes triggers |

**Installation:** none (`pip`/`npm` unchanged).

**Version verification:** versions above are the hash-pinned lock entries; nothing is added to `requirements*.txt`, so the CI "locks em dia" step is unaffected.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| — (no new packages) | — | — | — | — | n/a | Phase adds no dependency; `gsd_run query package-legitimacy check` not needed |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 boot (VPS lifespan | desktop.main | android.iniciar | setup_user | tests/conftest)
   └─► inicializar()
        1. segredos.carregar()                      # snapshot env → retrato
        2. _validar_ambiente(snap)                  # SEC-03: FINCONTROL_ENV ausente (sem modo embutido) → RuntimeError
        3. migrate()                                # applies 024: guard triggers on config
        4. totp_segredo.cifrar_legado(conn)         # SEC-04: plaintext → Fernet slot, one txn, verify-then-delete
        5. _avisar_se_sem_conta()

 request path (login with MFA)
   POST /auth/login ─► limiter 5/min per IP (SEC-02: no global bucket)
      └─► argon2 verify ─► totp_segredo.ler(db)  ──► row absent → no MFA
                                                 ──► row present + decrypts → verify code + anti-replay
                                                 ──► row present + undecryptable → 503 (fail closed) + log

 POST /auth/mfa/desativar ─► require_auth ─► [senha ok?]─no→403 ─► [TOTP ok & not replayed?]─no→400 ─► delete slot, revoke sessions

 GET /auth/status ─► IS_PROD ? {"configurado": true} : honest        (SEC-07)
 GET /auth/webauthn/status ─► {"cadastrado": true} always
 POST /auth/webauthn/login/begin ─► real creds | HMAC-derived decoy id  → same JSON shape, 200

 GET /calendar/{token}.ics ─► limiter 10/min per IP ─► 404 or feed        (SEC-07)

 /api/ia/* ─► except OpenRouterError ─► _log.warning(detalhe sanitizado) + HTTPException(502, fixed text)   (SEC-06)
```

### Recommended Project Structure
```
backend/app/
├── totp_segredo.py          # NEW leaf module: existe/ler/gravar/promover/apagar/cifrar_legado (imports cripto only)
├── migrations/024_totp_cifrado.sql   # NEW: guard triggers (additive)
├── auth.py                  # readers/writers → totp_segredo; limiter; mfa_desativar; status
├── segredos.py              # ambiente() helper; modo_estrito treats absent env as strict
├── inicializacao.py         # env check; backfill after migrate()
├── setup_user.py            # inicializar() instead of migrate(); writes via totp_segredo
├── webauthn_routes.py       # constant status; decoy login/begin; no 503/404 leaks on login path
├── routers/calendario.py    # limiter on feed
├── routers/ia.py            # _falha_ia helper replaces 12 `str(e)` sites
└── openrouter.py            # sanitized detail logged at raise point
```

### Pattern 1: Encrypted TOTP slot (SEC-04)

**What:** `totp_secret_enc` / `totp_secret_pendente_enc` rows in `config` hold Fernet tokens. Legacy keys `totp_secret` / `totp_secret_pendente` are plaintext-only-before-backfill and are *never read* by app code after this phase.
**Key facts verified this session:**
- Current plaintext keys and their sites `[VERIFIED: backend/app/auth.py:397,539,547,578,622,630,632,633,646,655; backend/app/setup_user.py:49,55]` — quotes: `config_get(db, "totp_secret")`, `_config_set(db, "totp_secret_pendente", secret)`, `db.execute("DELETE FROM config WHERE chave = 'totp_secret'")`, `conn.execute(upsert, ("totp_secret", secret))`.
- `config` schema `[VERIFIED: backend/app/migrations/001_inicial.sql:91-94]`: `CREATE TABLE config (\n  chave TEXT PRIMARY KEY,\n  valor TEXT NOT NULL\n);`
- Precedent for `_enc` keys in `config`: `openrouter_api_key_enc` `[VERIFIED: backend/app/routers/ia.py:164,172]`.
- `cripto.descriptografar` returns `None` on `InvalidToken`, but `Fernet(key)` raises `ValueError("Fernet key must be 32 url-safe base64-encoded bytes.")` for a malformed key `[VERIFIED: spike output]`. `_validar_ambiente`/`_validar_desktop` only check Fernet-key *presence*, not shape `[VERIFIED: backend/app/inicializacao.py:34-67]`.

**Migration `024_totp_cifrado.sql` (spiked — runs through `db.migrate()`'s `executescript("BEGIN IMMEDIATE;\n"+script)` unchanged, and re-running is a no-op via `schema_migrations`):**
```sql
-- Aditiva: nenhuma coluna/linha é alterada. Depois da 024 o TOTP só entra em `config`
-- cifrado (totp_secret_enc / totp_secret_pendente_enc); o backfill em Python
-- (app/totp_segredo.py, chamado por inicializar()) cifra o que já existia.
-- Os gatilhos fazem qualquer escrita nova em texto plano falhar alto (código antigo
-- depois de um rollback, fixture de teste esquecida) em vez de recriar o segredo exposto.
CREATE TRIGGER totp_sem_texto_plano_ins BEFORE INSERT ON config
WHEN NEW.chave IN ('totp_secret', 'totp_secret_pendente')
BEGIN
  SELECT RAISE(ABORT, 'TOTP em texto plano não é mais gravado: use totp_secret_enc');
END;

CREATE TRIGGER totp_sem_texto_plano_upd BEFORE UPDATE OF chave, valor ON config
WHEN NEW.chave IN ('totp_secret', 'totp_secret_pendente')
BEGIN
  SELECT RAISE(ABORT, 'TOTP em texto plano não é mais gravado: use totp_secret_enc');
END;
```
Spike results `[VERIFIED: ran in /tmp/spike]`: after the triggers, `INSERT INTO config VALUES('totp_secret','X')`, the `INSERT … ON CONFLICT(chave) DO UPDATE` upsert (what `auth._config_set` emits), the same for `totp_secret_pendente`, and `UPDATE config SET valor='Y' WHERE chave='totp_secret'` all **fail**; inserting other keys and `DELETE FROM config WHERE chave='totp_secret'` **succeed** (so the backfill's delete and `conftest.banco_limpo`'s `DELETE FROM config` keep working). A pre-existing plaintext row survives trigger creation untouched.

**Backfill (`cifrar_legado(conn)`), one transaction, verify-then-delete:**
```python
# Source: spiked in /tmp/spike/test_totp.py (prototype; production version must also wrap errors, see Pitfall 3)
_PARES = (("totp_secret", "totp_secret_enc"), ("totp_secret_pendente", "totp_secret_pendente_enc"))

def cifrar_legado(conn) -> int:
    """Cifra o TOTP em texto plano que ainda restar em `config`. Idempotente; sem texto plano não toca na chave."""
    feitos = 0
    conn.execute("BEGIN IMMEDIATE")            # serializa; legacy isolation_level não abre sozinho antes de DML
    try:
        for plano, enc in _PARES:
            linha = conn.execute("SELECT valor FROM config WHERE chave = ?", (plano,)).fetchone()
            if linha is None:
                continue
            token = cripto.criptografar(linha["valor"])      # ValueError se FERNET_KEY malformada → nada foi apagado
            conn.execute(UPSERT, (enc, token))
            gravado = conn.execute("SELECT valor FROM config WHERE chave = ?", (enc,)).fetchone()["valor"]
            if cripto.descriptografar(gravado) != linha["valor"]:   # relê DO BANCO, não da memória
                raise RuntimeError("Falha ao conferir o TOTP cifrado; o texto plano foi mantido.")
            conn.execute("DELETE FROM config WHERE chave = ?", (plano,))
            feitos += 1
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return feitos
```
- **Marker plaintext vs ciphertext = the key name** (`totp_secret` is plaintext-only, `*_enc` is Fernet-only). No heuristic on `gAAAA`.
- **Idempotent:** second run finds no plaintext row → returns 0 without touching `cripto` (so a dev DB with no TOTP and no Fernet key boots as before).
- **Both present** (only reachable by manual edit once triggers exist): plaintext wins and overwrites the slot — plaintext can only have been written by the legacy path.
- **Ordering:** `migrate()` first (024 guards; also creates `config` on a brand-new DB), then `cifrar_legado` inside the same `try` that discards the snapshot on failure (`inicializacao.py:111-117`), before `_avisar_se_sem_conta()`. `inicializar()` already runs after the pre-migration DB copy in desktop (`desktop.py:187`) and Android (`android.py:88`) and after `deploy/backup.sh` on the VPS (`deploy.sh:73`), so the destructive step always has a rollback copy.
- **Key missing / wrong / malformed:** malformed key → `ValueError` from `Fernet()` → boot fails loud, plaintext intact `[VERIFIED: spike "chave invalida: ValueError … plaintext still ABC"]`. Wrap it in a message that names `FINCONTROL_FERNET_KEY` (never the value). Wrong-but-valid key at backfill time cannot be detected (round-trip uses the same key) — that is inherent; after backfill, a *different* key makes `descriptografar` return `None` `[VERIFIED: spike "chave errada -> None"]`.
- **Modes:** the snapshot (`segredos.atual()`) is loaded by `carregar()` at the top of `inicializar()`, before env cleanup, so desktop/Android work; dev derives the Fernet key from `SECRET_KEY` (`cripto._master_key`) `[VERIFIED: backend/app/cripto.py:21-26]`.

**Fail-closed reader (critical):**
```python
class TotpIndisponivel(Exception): ...   # slot existe mas não decifra

def ler(db, pendente=False) -> str | None:
    enc = config_get(db, SLOT_PENDENTE if pendente else SLOT)
    if enc is None:
        return None                       # MFA realmente não configurado
    segredo = cripto.descriptografar(enc)
    if segredo is None:
        raise TotpIndisponivel()          # chave trocada: NUNCA tratar como "sem MFA"
    return segredo
```
In `login()`: `existe()` true + `TotpIndisponivel` → `_log.error(...)` + `HTTPException(503, "MFA indisponível: a chave de criptografia do servidor não confere. Redefina com: python -m app.setup_user")`, raised only **after** the password check (no pre-auth signal). `mfa_status` uses `existe()` (no decrypt needed). Recovery for a lost key = `setup_user` (it only writes; must delete both `_enc` slots when answering "n" to 2FA).

**Call-site map (all must move to the helper):** `auth.login` (397-407), `mfa_status` (539), `_exigir_fator_vigente` (547), `mfa_iniciar` (578 writes pending), `mfa_confirmar` (622-633 reads pending, writes active, deletes pending), `mfa_desativar` (646-655), `setup_user.main` (49, 55). `mfa_confirmar` can copy the pending *token* to the active slot (no decrypt/re-encrypt) after verifying the code. `setup_user.main()` must call `inicializar()` instead of `migrate()`: it now needs the Fernet key and, in production, `segredos.atual()` raises unless the snapshot was loaded (`segredos.py:73-79`); `deploy/README.md:69` already loads `.env` before running it.

### Pattern 2: Login limiter (SEC-02)
- Current decorators `[VERIFIED: backend/app/auth.py:383-384]`:
  `@limiter.limit("5/minute")                                    # por IP` and `@limiter.limit("30/minute", key_func=lambda *_: "login")      # teto global: Argon2 custa 64 MiB/tentativa`. Delete the second line (and fix the comment/docstring). Nothing else is required: the 429 handler already emits `Retry-After` (`main.py:50-63`, value `60` for "/minute") and `test_login_429.py` already asserts `Retry-After == "60"`.
- Spike `[VERIFIED: ran]`: with `limiter_ligado`, `TestClient(app, client=("10.0.0.1", 50000))` exhausts at 5 (6th → 429, `Retry-After: 60`), while `TestClient(app, client=("10.0.0.2", 50000))` logs in 200. **`X-Forwarded-For` is ignored by the app** (a request from the exhausted IP with `X-Forwarded-For: 9.9.9.9` still got 429) — proxy-header parsing is uvicorn's `--proxy-headers` job (`deploy/fincontrol.service`), so tests must use the `client=` tuple, not XFF. The existing global bucket measured: 7 distinct IPs × 5 attempts → 5 requests got 429 (cap of 30 reached) — i.e. 6 IPs lock out the owner today.
- Residual risk to document (not fix): without the global bucket, N rotating IPs (e.g. an IPv6 /64) can run N×5 Argon2 verifications/min; the deferred "contador global só de falhas" covers it.

### Pattern 3: Env policy (SEC-03)
Readers of `FINCONTROL_ENV`, all verified:
| Reader | Code (verbatim) | Change |
|--------|-----------------|--------|
| `auth.py:23` | `ENV = os.environ.get("FINCONTROL_ENV", "dev").strip().lower()` | read raw (no default); `IS_PROD = ENV in segredos.ENV_PRODUCAO` unchanged |
| `segredos.py:43` | `env = os.environ.get("FINCONTROL_ENV", "dev").strip().lower()` | route through a new `segredos.ambiente() -> str | None` (None when unset/blank); `modo_estrito()` returns True when `ambiente() is None` |
| `webauthn_routes.py:74` | `return os.environ.get("FINCONTROL_ENV", "dev").strip().lower() in ("production", "prod")` | `segredos.ambiente() in segredos.ENV_PRODUCAO` (call-time read stays: `test_webauthn.py:287` sets env at runtime) |

- **Where to fail:** `_validar_ambiente(snap)` in `inicializacao.py` (runs before `migrate()`, so no DB/dir is touched; uvicorn exits 3 with "Application startup failed"; `test_boot_real_em_producao_sem_segredos_sai_com_3_e_sem_banco` is the template). **Not at import** — `test_import_nao_le_segredo_nem_cria_diretorio_ou_banco` and `test_anexos.py:166` (`("", [])` server mode, import-only) require a pure import. Reading `FINCONTROL_ENV` at import is allowed (it is not in `SEGREDOS_PROIBIDOS`).
- **Embedded modes never set ENV:** `sidecar.rs:508-511` sets only `FINCONTROL_DATA/PORTA/AGENDADOR/MODO=desktop`; `android.py:122-124` sets `FINCONTROL_DATA/PORTA/MODO="android"`; `release.yml:134` smoke-runs the frozen exe with `FINCONTROL_MODO=desktop` only. So the check is `if not MODO_DESKTOP and segredos.ambiente() is None: raise` — absent ENV is fine **only** with an embedded mode (already strict).
- **Exact message (pt-BR, names variable and both valid values, no secrets):** `"FINCONTROL_ENV ausente: defina FINCONTROL_ENV=production no servidor (backend/.env) ou FINCONTROL_ENV=dev para desenvolvimento local. Recusando subir sem saber o ambiente."` Recommend also rejecting any value outside `{dev, production, prod}` with the same style (`"FINCONTROL_ENV inválido ('<valor>'): use production ou dev"`) — a typo like `producton` currently silently becomes dev, the same bug class. (`[ASSUMED]` that rejecting unknown values is wanted; it is outside the literal requirement.)
- **Flip list (must set `FINCONTROL_ENV=dev` explicitly):**
  - `backend/tests/conftest.py:15` `os.environ.pop("FINCONTROL_ENV", None)  # os testes rodam no modo dev` → `os.environ["FINCONTROL_ENV"] = "dev"`. This also covers CI (`testes.yml` runs `python -m pytest tests` ×3 variants through the same conftest) — no workflow edit needed.
  - `test_boot_sem_efeitos.py:220` `_env_limpo(tmp_path, FINCONTROL_SECRET_KEY=CHAVE_VPS, FINCONTROL_AGENDADOR="0")` (real uvicorn boot, no ENV) → add `FINCONTROL_ENV="dev"`; `_ambiente_dev` (import-only) works either way but should set `FINCONTROL_ENV="dev"` to stay honest.
  - `test_segredos.py` lines 74, 84, 127, 147 (`monkeypatch.delenv("FINCONTROL_ENV", raising=False)` then expecting dev behavior) → `setenv("FINCONTROL_ENV","dev")`; parametrized `test_modo_estrito` rows `("", "", False)` → `True` (blank = absent = strict); `("staging", "", False)` follows the unknown-value decision.
  - Dev docs/scripts: `README.md:35-36` (`.venv/bin/python -m app.setup_user`, `.venv/bin/uvicorn app.main:app --reload`) → prefix `FINCONTROL_ENV=dev`; `deploy/.env.example:5-6` comment (`deixe vazio/"dev" localmente`) → "dev exige FINCONTROL_ENV=dev explícito"; `frontend/scripts/apk-teste.sh:131-134` (heredoc prints `FINCONTROL_SECRET_KEY=$CHAVE ${FERNET_ENV}\ .venv/bin/uvicorn …`) → add `FINCONTROL_ENV=dev`; `macos/Sources/main.swift:139-141` (legacy wrapper launches `.venv/bin/uvicorn` with inherited env + `FINCONTROL_CORS_ORIGINS`) → `ambiente["FINCONTROL_ENV"] = ambiente["FINCONTROL_ENV"] ?? "dev"` `[ASSUMED]` low priority, cannot be compile-checked here; `AGENTS.md` and `CHANGELOG.md` mentions.
  - Unchanged and verified: `deploy/preflight.sh:38-45` already requires `production`; `deploy/fincontrol.service` loads `.env`; frontend Vite flow has no backend launch (`vite.config.ts` only proxies `/api`).

### Pattern 4: SEC-07 status opacity
**Design (recommended):** `GET /api/auth/status` returns `{"configurado": True}` when `IS_PROD`, honest otherwise. `GET /api/auth/webauthn/status` returns `{"cadastrado": True}` always.
**Why not constant everywhere:** (a) desktop/Android first run *is* "create the account in the UI" and the boot tests assert the honest value behind the loopback guard — `test_desktop_boot.py:178` (`{"configurado": False}`), `test_android_boot.py:199,211`, `test_desktop_modo.py:116` (`set(_json(corpo)) == {"configurado"}`) and `:157`; (b) `test_cadastro.py:22-24` (dev) asserts true/false. Production is the only network-exposed mode (embedded modes are behind token/Host/Origin guard; `cadastro` is 403 in prod `[VERIFIED: auth.py:353-354]`). The response **shape stays `{"configurado": bool}`**.
- Test seam: `auth.IS_PROD` is read at call time inside handlers, so `monkeypatch.setattr(auth, "IS_PROD", True)` works (the `cadastro` handler reads the same global).
- `webauthn_status` constant `True`: new `Login.tsx` ignores it; stale cached bundles keep the passkey button (they then fall into the decoy flow and can use "Outra forma: senha + código"). `[ASSUMED]` constant `True` vs `False` is a UX judgment; both satisfy the requirement.
- **`login/begin` (`webauthn_routes.py:218-232`) today leaks three ways:** 503 from `_exigir_configurado` (no account), 404 `"Nenhuma passkey cadastrada"`, and 200 (real). Replace with: no `_exigir_configurado`, no 404; when there are no credentials, return options for a **decoy credential id derived deterministically** — `hmac.new(segredos.secret_key().encode(), b"fincontrol:passkey-isca", hashlib.sha256).digest()` (32 bytes) — and store a challenge exactly like the real path. Deterministic (not random) is essential: a random id per call would differ between calls while a real id is stable, which would itself reveal the difference. Spike `[VERIFIED: ran]`: real vs decoy `generate_authentication_options` JSON have identical key sets (`allowCredentials, challenge, rpId, timeout, userVerification`) and identical `allowCredentials[0]` shape/length (43-char id). Residual (document): a multi-passkey owner returns >1 entries vs. 1 for the decoy.
- `login_finish` (`webauthn_routes.py:237`) must drop `_exigir_configurado(db)` so a decoy token on a no-account instance ends in the existing `401 "Passkey desconhecida"` (row lookup finds nothing) instead of a 503 oracle.
- **Same-class leak to decide (Open Question 1):** `auth.login` 503 `"Usuário não configurado — rode: python -m app.setup_user"` (`auth.py:387-388`) reveals "no account" in production. Recommended: in `IS_PROD` return the generic `401 "E-mail ou senha incorretos"` (after a dummy Argon2 verify against a module-level throwaway hash to avoid a timing oracle) and keep the 503 text in non-prod. No existing test pins the 503 (`grep` of tests found none).
- **Feed limiter:** `feed(token, db)` has no `request` parameter, and SlowAPI refuses to decorate such a function — it raises at *import* time: `Exception: No "request" or "websocket" argument on function "<function sem …>"` `[VERIFIED: ran mini app]`. Add `request: Request` (already imported in `calendario.py`) and `@limiter.limit("10/minute")` (import `limiter` from `..auth`, like `ia.py` does). 404 token misses count toward the limit (decorator counts every call), which is desired. The feed is only mounted outside desktop (`main.py` `if not MODO_DESKTOP: app.include_router(calendario.feed_router)`).

**Frontend (minimal):**
- `Login.tsx`: drop `comPasskey` state, the `temPasskey()` call (line 129), the `login-senha` mode and the final fallback render; mode `"login"` always renders `<form onSubmit={entrar}>{formaSenha()}</form>`; for `!local` add a secondary button `Entrar com passkey` calling `entrarPasskey()` (failure shows `erro`). Keep `contaConfigurada()` solely for `setJaTemConta(tem === true)` and `setModo(tem === false ? "cadastro" : "login")` — in production it is now always `true` (link hidden, which is the intended "criar conta só em dev/local"); in dev/embedded it stays honest. Mirrors: `// mexeu aqui, mexa lá` — no mirror constants change.
- `passkeys.ts`: delete `temPasskey` and its comment; update its docstring on `entrarComPasskey` ("Sem passkey cadastrada (404) lança…" no longer true: the failure now surfaces as the browser's `NotAllowedError`/401 "Passkey desconhecida").
- Do **not** change `contaConfigurada`'s `null` semantics (`api.test.ts:58-80`).

### Pattern 5: Opaque provider errors (SEC-06)
- The 12 exposure sites `[VERIFIED: grep]`: `routers/ia.py` lines 191-192, 212-213, 247-248, 271-272, 290-291, 330-331, 379-380, 408-409, 491-495, 566-567, 597-598, 625-626, each `except OpenRouterError as e:` → `raise HTTPException(502, str(e))`. Other `str(e)` 400s in `ia.py:234,244` are `ValueError` from `validar_competencia` (safe).
- Exception text sources in `openrouter.py` `[VERIFIED: openrouter.py:62,69,88,95,100-101]`: `f"Modelo não retornou JSON válido: {texto[:300]}"` (model output), `"Chave de IA não configurada (OpenRouter ou OpenAI)"`, `f"Falha de rede ao chamar {provedor}: {e}"`, `f"Resposta inesperada do {provedor}: {dados}"` (the **whole provider response dict**), `f"{provedor} retornou {resp.status_code}: {resp.text[:300]}"` (provider error body — OpenAI's 401 body echoes a masked key fragment, `[ASSUMED]` from OpenAI behavior).
- **Design:** one helper in `ia.py`:
  ```python
  _MENSAGENS_IA = {  # fixas, por rota; nunca derivam da exceção
      "extrair": "Não foi possível ler o anexo com a IA agora. Tente de novo em instantes.", ...}
  def _falha_ia(rota: str, erro: OpenRouterError) -> HTTPException:
      _log.warning("IA (%s) falhou: %s", rota, erro)      # detalhe só no log; _log = logging.getLogger("uvicorn.error")
      return HTTPException(502, _MENSAGENS_IA[rota])
  ```
  replacing the 12 `raise HTTPException(502, str(e))` with `raise _falha_ia("…", e)` (keep `from None`/no chaining requirement irrelevant). Keep status 502. Add `OpenRouterNaoConfigurado(OpenRouterError)` (subclass) for the "chave não configurada" case so the helper can return an actionable fixed text ("Configure a chave de IA em Configurações.") — `Importar.tsx:254` already shows a static equivalent, and no test/frontend code matches the old text `[VERIFIED: grep]`.
- **Log hygiene:** logger convention `_log = logging.getLogger("uvicorn.error")` + `%`-style lazy args `[VERIFIED: AGENTS.md Logging; inicializacao.py:25]`; there is **no logging config** in the repo (uvicorn installs the `uvicorn.error` handler at runtime; under pytest it propagates so `caplog.at_level(logging.WARNING, logger="uvicorn.error")` captures). Never log request `mensagens`/`corpo`/headers. Sanitize the detail at the raise sites in `openrouter.py`: replace `{dados}` with the provider's `error.message`/status only (not the full completion), and pass the detail through `re.sub(r"sk-[A-Za-z0-9_\-*]+", "sk-***", texto)` before it is stored in the exception (also redact the exact `chave` if it appears). `lembretes.py:213` already logs `str(e)` server-side and needs no change.
- Tests that construct `OpenRouterError("…")` with a bare message keep working (`test_conversa_assistente.py:152`, `test_ia_limite.py:31`, `test_limite_429.py:18`, `test_lembretes.py:313`); they assert status 502/429 only.

### Pattern 6: SEC-01 desativar MFA
- Handler `[VERIFIED: auth.py:641-658]`: currently reads `totp_secret`, verifies `body.codigo` (400 `"Código incorreto"`), anti-replay `_totp_ja_usado` (400), then deletes the secret and `_revogar_e_reemitir`.
- New policy (locked: senha **e** TOTP): verify the **password first** (no side effects), then the TOTP. Order matters: `_totp_ja_usado()` *records* the code as used (`auth.py:282-302`, writes `totp_usados`), so checking TOTP first would burn the owner's code on a typo'd password. Reuse the Argon2 verify already used by `_exigir_fator_vigente` (`auth.py:557-565`). Status codes: wrong/missing password → **403** (same as `_exigir_fator_vigente`), bad/replayed code stays **400**. **Never 401:** `api()` treats 401 on session routes as an expired session (renew once, then `irParaLogin()`) `[VERIFIED: api.ts:254-262]` — a wrong password would log the owner out.
- `CodigoBody` already has `senha: str | None` (`auth.py:57-60`); no schema change. The early `if not secret: return {"ativo": False}` can stay (nothing to disable).
- Frontend: `mfaAlterar(acao, codigo, senha?)` (`api.ts:159`) sends `{ codigo, senha }` when given; `Config.tsx:322-327` desativar form gets a `type="password"` field `autoComplete="current-password"` labelled "Senha atual (para desativar)", state `mfaSenha`, cleared on success/cancel. No `Config` test file exists (`ls pages/*.test.tsx` has none) — cover via `api.test.ts` body assertion.
- Also fixed by the helper: after SEC-04 `mfa_desativar` deletes `totp_secret_enc`.

### Anti-Patterns to Avoid
- **Treating "can't decrypt" as "no MFA"** — silently disables the second factor on a key change.
- **Verifying the TOTP before the password** in `mfa_desativar` — burns the anti-replay slot.
- **401 for wrong password on authenticated routes** — frontend interprets it as a dead session.
- **Constant `/auth/status` in desktop/Android** — breaks first-run and the boot tests.
- **Random decoy credential id** — distinguishable from the stable real one.
- **Using `X-Forwarded-For` to fake IPs in tests** — the app ignores it; use `TestClient(app, client=(ip, port))`.
- **Failing the env check at import time** — breaks the pure-import contract and `test_anexos`/`test_boot_sem_efeitos`.
- **Logging `mensagens`/headers/full provider response** — leaks prompts (financial data) and possibly key fragments.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| At-rest cipher | custom XOR/AES | `cripto.criptografar/descriptografar` (Fernet) | Already audited path, same key lifecycle as the OpenRouter key |
| Per-IP throttling | dict + timestamps | `auth.limiter` (SlowAPI) + shared 429 handler | Handler already yields `detail` + `Retry-After` |
| Decoy randomness | `secrets.token_bytes` per call | `hmac.new(secret_key, label, sha256)` | Must be stable across calls to be indistinguishable |
| Migration application | manual `ALTER`/script | numbered `024_*.sql` through `db.migrate()` | Transactional, recorded in `schema_migrations` |
| Test DB copy | file copy of a live WAL DB | `sqlite3.Connection.backup()` (as `desktop.copiar_antes_de_migrar` does) | Consistent under WAL |
| Password check | new hasher | `auth.ph.verify` (Argon2) | Single policy |

**Key insight:** every piece already exists; the risk is in orderings and failure semantics (fail-open vs fail-closed, side-effectful anti-replay, 401 vs 403), not in missing machinery.

## Runtime State Inventory

(SEC-04 is a data migration; SEC-03 changes how runtimes are launched.)

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `config.totp_secret` and `config.totp_secret_pendente` plaintext rows in every existing DB (VPS, desktop app-data, Android files); `config.totp_usados` (recent codes, not secrets) | **Data migration** by `cifrar_legado` at boot (code edit alone is insufficient); copy-DB test proves it |
| Live service config | None — verified: no external service stores the TOTP secret | None |
| OS-registered state | systemd `fincontrol.service` loads `backend/.env` (already `FINCONTROL_ENV=production`, preflight enforces); Tauri sidecar launches with `FINCONTROL_MODO=desktop` | None for prod/desktop; legacy macOS wrapper (`macos/Sources/main.swift`) launches uvicorn without ENV → needs `FINCONTROL_ENV` default (SEC-03) |
| Secrets/env vars | `FINCONTROL_FERNET_KEY` becomes load-bearing for login: losing/rotating it makes `totp_secret_enc` unreadable → login 503 until `setup_user` re-enrolls. `deploy/preflight.sh` and `.env.example` already say the key must be stable; add the TOTP consequence to `deploy/README.md` and CHANGELOG | Doc edit; no key rename |
| Build artifacts / installed packages | `desktop.spec` collects `app/migrations/*.sql` and follows static imports (new module imported from `auth.py` is frozen automatically); Android build copies `**/*.py` + `migrations/*.sql` (`build.gradle:159`) | None, verify by reading — no list of modules to edit |

**Rollback caveat (document in CHANGELOG/README):** after 024 + backfill, an older app build reads no `totp_secret` and would treat MFA as *disabled*. Rollback must restore the pre-deploy backup (VPS `backup.sh`, desktop/Android `pre-migracao-*.db`); the triggers make an old build's re-enrollment fail loudly instead of re-creating plaintext.

## Common Pitfalls

### Pitfall 1: Wrong key ⇒ MFA silently off
**What goes wrong:** `descriptografar` returns `None`; code written as `if secret:` skips MFA.
**Why:** current truthiness pattern `totp_secret = config_get(...); if totp_secret:` (`auth.py:397-398`).
**How to avoid:** `existe()` (row present) separate from `ler()` (decrypt, raises `TotpIndisponivel`).
**Warning signs:** a test that rotates the key and still logs in without a code.

### Pitfall 2: Test fixtures still write plaintext
**What goes wrong:** `auth._config_set(db, "totp_secret", segredo)` now hits the trigger → `sqlite3.IntegrityError` (good, loud), or, without triggers, writes an unread row and "MFA" silently isn't required.
**How to avoid:** migrate the 3 fixtures to `totp_segredo.gravar` (see test table); triggers guarantee none survive.

### Pitfall 3: Backfill error messages leaking the secret
**What goes wrong:** `cripto.criptografar` or an f-string in the exception includes the TOTP secret.
**How to avoid:** messages name the variable (`FINCONTROL_FERNET_KEY`), never values (project rule `segredos.py` docstring: "As mensagens de erro nomeiam as variáveis, nunca os valores"); catch `ValueError` from `Fernet()` and re-raise `RuntimeError("FINCONTROL_FERNET_KEY inválida: o 2FA não foi cifrado; corrija a chave e reinicie.") from None`.

### Pitfall 4: `setup_user` in production without a snapshot
**What goes wrong:** after SEC-04 it calls `cripto`; `segredos.atual()` raises in strict mode if `inicializar()` wasn't run.
**How to avoid:** call `inicializar()` (not `migrate()`); under pytest it is already `_feito`.

### Pitfall 5: Boot-test copy of "old DB" semantics
`test_desktop_boot.py:258`/`test_android_boot.py:303` apply `MIGRATIONS[:len-1]` then boot expecting the **last** migration to be applied at boot with a backup. With 024 last this still holds (no data in that DB, trigger creation + empty backfill) — no change needed, but they will now execute 024 for real.

### Pitfall 6: `limiter.enabled` leakage
Multi-IP tests must use `limiter_ligado` (zeroes before/after) and build clients with `with TestClient(app, client=(ip, port)) as c`. Never leave `auth.limiter.enabled = True` (the `banco_limpo` teardown re-enables it for the next test by design).

### Pitfall 7: `IS_PROD` is an import-time constant
Patch `auth.IS_PROD` (not the env) in status tests; `FINCONTROL_COOKIE_SECURE` default also derives from it at import, so don't `importlib.reload`.

### Pitfall 8: SlowAPI needs `request: Request`
Decorating `feed` without it raises at import (spiked) → whole suite fails to collect.

## Code Examples

### Multi-IP login test (verified shape)
```python
# Source: spiked in /tmp/spike/test_ip.py against the real app
def test_ip_esgotado_nao_tranca_o_dono_em_outro_ip(limiter_ligado):
    errada = {"senha": "errada-12345!"}
    with TestClient(app, client=("10.0.0.1", 50000)) as atacante, \
         TestClient(app, client=("10.0.0.2", 50000)) as dono:
        assert [atacante.post("/api/auth/login", json=errada).status_code for _ in range(5)] == [401] * 5
        r = atacante.post("/api/auth/login", json=errada)
        assert r.status_code == 429 and r.headers["Retry-After"] == "60"
        assert dono.post("/api/auth/login", json={"senha": SENHA}).status_code == 200
```

### Copy-of-a-pre-024-DB migration test (recipe; molde `test_contas_estrutura.py:49-113`)
```python
def test_024_cifra_totp_existente_e_login_com_mfa_continua(tmp_path, monkeypatch):
    reais_dir = db_mod.MIGRATIONS_DIR
    velhas = [p for p in sorted(reais_dir.glob("*.sql")) if p.name < "024_totp_cifrado.sql"]
    assert len(velhas) == 23                      # a 024 é a única nova
    migrations = tmp_path / "migrations"; migrations.mkdir()
    for p in velhas: (migrations / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    origem = tmp_path / "origem"; origem.mkdir()
    monkeypatch.setattr(db_mod, "DATA_DIR", origem); monkeypatch.setattr(db_mod, "DB_PATH", origem / "fincontrol.db")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", migrations)
    db_mod.migrate()                              # banco "de antes": 001-023
    conn = db_mod.connect()
    conn.execute("INSERT INTO config (chave, valor) VALUES ('senha_hash', ?)", (auth.ph.hash(SENHA),))
    conn.execute("INSERT INTO config (chave, valor) VALUES ('totp_secret', ?)", (SEGREDO,))
    conn.execute("INSERT INTO config (chave, valor) VALUES ('totp_secret_pendente', ?)", ("PENDENTEPENDENTE",))
    conn.commit(); conn.close()
    copia = tmp_path / "copia"; copia.mkdir()    # a CÓPIA é o que o teste usa (API de backup, como o desktop)
    src = sqlite3.connect(origem / "fincontrol.db"); dst = sqlite3.connect(copia / "fincontrol.db")
    src.backup(dst); src.close(); dst.close()
    monkeypatch.setattr(db_mod, "DATA_DIR", copia); monkeypatch.setattr(db_mod, "DB_PATH", copia / "fincontrol.db")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", reais_dir)
    monkeypatch.setattr(inicializacao, "_feito", False)
    monkeypatch.setattr(segredos, "_cache", segredos._cache)   # restaura o retrato real ao fim
    inicializacao.inicializar(); inicializacao.inicializar()   # idempotente
    # estado: sem texto plano, slots cifrados que decifram para o valor original
    ...
    with TestClient(app) as c:                    # login real, MFA exigido e aceito
        assert c.post("/api/auth/login", json={"senha": SENHA}).json()["detail"] == "codigo_totp_necessario"
        assert c.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": pyotp.TOTP(SEGREDO).now()}).status_code == 200
```
Spike confirmed every step except the final login goes through the *new* reader (prototype emulated it by patching `auth.config_get`); that final assertion is exactly the plan's acceptance test. `inicializar()` patching of `db_mod` paths works because `connect()`/`migrate()` read module globals at call time.

### `mfa_desativar` ordering
```python
senha_hash = config_get(db, "senha_hash")
if not body.senha or not senha_hash:
    raise HTTPException(403, "Confirme com a senha atual para desativar o MFA")
try:
    ph.verify(senha_hash, body.senha)
except VerificationError:
    raise HTTPException(403, "Confirme com a senha atual para desativar o MFA")
# só agora o TOTP (com efeito colateral anti-replay)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Implicit `FINCONTROL_ENV` default `dev` | Explicit env required; embedded modes self-identify | This phase | Scripts/docs/conftest must opt in |
| Constant-key global login bucket | Per-IP only | This phase | Owner not lockable by 6 IPs |
| Plaintext TOTP in `config` | Fernet slot + guard triggers | This phase | DB/backup leak no longer yields TOTP seed |

**Deprecated/outdated after this phase:** `webauthn_routes.login_begin` 404-for-no-passkey contract and its docstring/test (`test_login_sem_credencial_e_404_para_cair_no_totp`); frontend `temPasskey`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Rejecting unknown `FINCONTROL_ENV` values (typos) at boot is wanted | Pattern 3 | Low: extra strictness; drop the extra check if unwanted |
| A2 | Constant `{"cadastrado": true}` (not `false`) for `/auth/webauthn/status` | Pattern 4 | Low UX difference for stale bundles only |
| A3 | OpenAI's 401 body echoes a masked key fragment, motivating the `sk-***` redaction | Pattern 5 | None if wrong — redaction is harmless |
| A4 | The legacy macOS Swift wrapper needs `FINCONTROL_ENV` defaulting (cannot be compiled/tested here) | Pattern 3 | Wrapper would fail to start the backend; it is documented as experimental |
| A5 | Production `/auth/login` should return generic 401 instead of 503 when unconfigured (Open Question 1) | Pattern 4 | UX: owner sees "senha incorreta" before running `setup_user`; startup log + README already instruct setup |
| A6 | Google/Apple calendar fetchers stay under 10 req/min/IP for one subscribed feed | SEC-07 feed | A shared-IP fetcher could 429 sporadically; threshold is adjustable (locked at 10/min) |

## Open Questions (RESOLVED)

1. **Should production `/auth/login` stop returning 503 when no account exists?** — RESOLVED: **yes** (decided with the owner's goal for SEC-07). In `IS_PROD` the login returns the generic `401 "E-mail ou senha incorretos"` after one dummy Argon2 verify against a lazily cached throwaway hash (no timing oracle); outside production (dev, desktop, Android) the informative 503 stays. Planned in `05-05-PLAN.md` Task 4.
2. **`/auth/status` honest in non-prod.** — RESOLVED: "identical" means identical **in production** (the only network-exposed mode): constant `{"configurado": true}`. In dev/local the honest value is kept so first-run account creation and the desktop/Android boot tests (`test_desktop_boot.py:178`, `test_android_boot.py:199,211`, `test_desktop_modo.py:116`) keep working. The response shape stays `{"configurado": bool}`. Planned in `05-05-PLAN.md` Task 4; passkey side in `05-04-PLAN.md`.
3. **Trigger vs marker for 024.** — RESOLVED: **triggers** (`totp_sem_texto_plano_ins`/`_upd`), plus the Python backfill. Planned in `05-03-PLAN.md` Task 2.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 venv `/tmp/fcvenv12` | backend tests | ✓ | 3.12 | — |
| Random-order venv `/tmp/fcvenv12r` | `pytest-randomly` runs | ✓ (per context) | — | `-p randomly --randomly-seed=N` in fcvenv12r |
| Node | frontend tests | ✓ | v22.22.3 | — |
| vitest | frontend | ✓ | `npx vitest run` ran: 49 passed | — |
| SQLite (stdlib) with triggers/`RAISE` | migration 024 | ✓ | stdlib; Android Chaquopy sqlite also supports triggers `[ASSUMED]` | marker row instead of triggers |

**Missing dependencies with no fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (+ pytest-randomly 5.1.0), Vitest 4.1.x |
| Config file | none for pytest (`backend/tests/conftest.py`); `frontend/vitest` via `vite.config.ts` |
| Quick run command | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_login_mfa.py tests/test_segredos.py tests/test_webauthn.py tests/test_login_429.py tests/test_setup_user.py tests/test_cadastro.py -q -p no:randomly` (66 passed in 3.2 s today) |
| Frontend quick | `cd frontend && npx vitest run src/pages/Login.test.tsx src/api.test.ts` (49 passed in 1.8 s today) |
| Full suite command | `cd backend && /tmp/fcvenv12/bin/python -m pytest tests` and `-p no:randomly`, `-k desktop`; `cd frontend && npx tsc --noEmit && npx vitest run`; `ruff check .` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SEC-01 | desativar sem senha → 403 e MFA segue ativo; senha errada → 403; senha ok + TOTP errado → 400; senha ok + TOTP ok → 200 e slot apagado; TOTP não é consumido quando a senha falha (mesmo código funciona depois); 6ª tentativa → 429 | integration | `pytest tests/test_mfa_politica.py -x` | ❌ Wave 0 (new; flow of `/auth/mfa/*` has no policy test today) |
| SEC-01 | `mfaAlterar("desativar", codigo, senha)` envia `{codigo, senha}` | unit (vitest) | `npx vitest run src/api.test.ts` | ✅ edit |
| SEC-02 | IP A esgota (5×401, 6º 429 + `Retry-After: 60`), IP B ainda entra | integration | `pytest tests/test_login_429.py -x` | ✅ add test |
| SEC-02 | 7 IPs × 5 tentativas → nenhum 429 (teto global removido) | integration | same file | ✅ add test |
| SEC-03 | `inicializar()` sem `FINCONTROL_ENV` e sem modo embutido → `RuntimeError` com "FINCONTROL_ENV ausente" antes de tocar o banco; uvicorn real sai com 3 e sem banco | subprocess | `pytest tests/test_boot_sem_efeitos.py -k env` | ✅ add (template `test_boot_real_em_producao_sem_segredos_sai_com_3_e_sem_banco`) |
| SEC-03 | `FINCONTROL_MODO=desktop`/`android` sem `FINCONTROL_ENV` continua subindo; `FINCONTROL_ENV=dev` explícito sobe; valor desconhecido (se A1) recusa | subprocess/unit | `pytest tests/test_boot_sem_efeitos.py tests/test_segredos.py` | ✅ edit/add |
| SEC-04 | migração de **cópia** de DB 001–023 com TOTP + pendente em texto plano: sem plaintext, slots decifram para o original, 2ª execução é no-op, login exige e aceita o TOTP | integration | `pytest tests/test_totp_cifrado.py -x` | ❌ Wave 0 |
| SEC-04 | FERNET_KEY malformada: boot falha e o texto plano permanece | integration | same | ❌ Wave 0 |
| SEC-04 | slot cifrado + chave trocada: login com senha certa → 503 (nunca 200 sem código), `mfa_status.ativo` continua `true`; log de erro | integration | same | ❌ Wave 0 |
| SEC-04 | gatilho 024: `INSERT/UPSERT/UPDATE` de `totp_secret`/`totp_secret_pendente` falham; `DELETE` e outras chaves passam | unit (sqlite) | same | ❌ Wave 0 |
| SEC-04 | `setup_user`: 2FA "S" grava só o slot cifrado e decifra para o segredo impresso; "n" apaga ativo e pendente | unit | `pytest tests/test_setup_user.py` | ✅ edit |
| SEC-06 | provedor falho com texto sentinela: corpo 502 == mensagem fixa (sem sentinela), `caplog` (logger `uvicorn.error`) contém a sentinela; parametrizado nas 12 rotas; segredo `sk-…` redigido no log | integration | `pytest tests/test_ia_erros.py -x` | ❌ Wave 0 |
| SEC-07 | `IS_PROD=True`: `/auth/status` idêntico com e sem conta; não-prod continua honesto (`test_cadastro.py:22-24`, boot tests) | integration | `pytest tests/test_cadastro.py tests/test_status_publico.py` | ❌ Wave 0 (prod case) |
| SEC-07 | `/auth/webauthn/status` constante com/sem passkey e sem criar desafio | integration | `pytest tests/test_webauthn.py -k status` | ✅ edit |
| SEC-07 | `login/begin` 200 e mesmas chaves JSON com passkey real, sem passkey e sem conta; id isca estável entre chamadas; `login/finish` com token isca → 401 (nunca 503) | integration | `pytest tests/test_webauthn.py -k "begin or isca"` | ✅ edit/add |
| SEC-07 | feed `.ics`: 11ª requisição/min → 429 `{"detail": MENSAGEM}` + `Retry-After: 60`; antes disso 200/404 normais | integration | `pytest tests/test_ics.py -k limite` | ✅ add |
| SEC-07 | Login.tsx: servidor com `contaConfigurada=true` mostra formulário de senha e botão de passkey sem chamar `temPasskey`; `false` (dev) abre cadastro; `null` mantém link "Criar conta" | component | `npx vitest run src/pages/Login.test.tsx` | ✅ edit/add |

### Existing tests that must change
| File | Why |
|------|-----|
| `backend/tests/conftest.py:15` | `pop("FINCONTROL_ENV")` → set `"dev"` (SEC-03); docstring of `banco_limpo` table mentions `test_login_429`/`test_access_revogavel` rows — add new files |
| `backend/tests/test_segredos.py` (`:74,84,127,147`, `test_modo_estrito` rows `("", "", False)`, `("staging","",False)`) | env default removed |
| `backend/tests/test_boot_sem_efeitos.py` (`:220` boot real, `_ambiente_dev`) | add `FINCONTROL_ENV="dev"` |
| `backend/tests/test_login_mfa.py:13` (`_com_mfa`) | plaintext write → `totp_segredo.gravar` |
| `backend/tests/test_auth_sessoes.py:287` | same |
| `backend/tests/test_setup_user.py:73,82,89` | read/write via helper; `_config("totp_secret")` → decrypt helper |
| `backend/tests/test_access_revogavel.py` calls at `154,177,195,211,225,241,260` | `mfa/desativar` bodies must carry `"senha": SENHA`; `:225` expects `[400]*5+[429]` — keep with password present (else 403s); `_ativar` helper (`:95,122`) fine |
| `backend/tests/test_webauthn.py:172-174` (404 contract) and `:270-278` (status booleans) | new contract |
| `backend/tests/test_login_429.py` docstring | "o SEC-02 (Fase 5) cuida de separá-las" → now separated; add multi-IP tests |
| `frontend/src/pages/Login.test.tsx:24` | mock exports `temPasskey` — remove; add passkey-button/no-status tests |
| `frontend/src/api.test.ts:113,142,317` | `mfaAlterar` signature gains `senha`; add body assertion |
| Unchanged on purpose | `test_desktop_boot.py:178`, `test_android_boot.py:199,211`, `test_desktop_modo.py:116`, `test_cadastro.py:22-24` (honest outside prod); `api.test.ts:58-80,244,460` (`contaConfigurada` semantics unchanged) |

### Sampling Rate
- **Per task commit:** the quick command(s) above for the touched files (< 10 s).
- **Per wave merge:** full backend suite in `/tmp/fcvenv12` and `-p no:randomly`; full vitest + `tsc --noEmit`; `ruff check .`.
- **Phase gate:** full suite green under `/tmp/fcvenv12r` (random order) with 2–3 distinct seeds, plus `-k desktop`, before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `backend/tests/test_totp_cifrado.py` — SEC-04 (copy-DB migration, trigger, wrong key, malformed key). Random-order safety: use `monkeypatch.setattr(db_mod, "DATA_DIR"/"DB_PATH"/"MIGRATIONS_DIR", …)`, `monkeypatch.setattr(inicializacao, "_feito", False)` and `monkeypatch.setattr(segredos, "_cache", segredos._cache)` so the real snapshot/paths are restored; never touch the shared DB for the migration case.
- [ ] `backend/tests/test_mfa_politica.py` — SEC-01 policy.
- [ ] `backend/tests/test_ia_erros.py` — SEC-06 (monkeypatch `openrouter.chamar`/`chamar_json` with sentinel; `caplog.at_level(logging.WARNING, logger="uvicorn.error")`).
- [ ] `backend/tests/test_status_publico.py` — SEC-07 prod/non-prod (patch `auth.IS_PROD`).
- [ ] Framework install: none.

## Security Domain

### Applicable ASVS Categories (level 1, `security_enforcement: true`)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | Argon2 + TOTP (unchanged); password re-auth to remove MFA; fail-closed on undecryptable TOTP |
| V3 Session Management | yes | `_revogar_e_reemitir` after MFA change (unchanged) |
| V4 Access Control | yes | `require_auth` on `/auth/mfa/*`; public feed stays capability-URL + now throttled |
| V5 Input Validation | yes | Pydantic bodies; fixed server-side messages instead of echoing provider text |
| V6 Cryptography | yes | Fernet via `cripto.py` — never hand-rolled; key from `segredos` snapshot |
| V7 Error Handling & Logging | yes | Fixed client messages; detail to `uvicorn.error` log with key-fragment redaction, no prompt bodies |
| V8 Data Protection | yes | TOTP seed encrypted at rest; plaintext removed only after verified round trip |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Stolen session/access token disables MFA | Elevation of Privilege | Require current password **and** TOTP (SEC-01) |
| One attacker exhausts a global bucket to lock out the owner | Denial of Service | Per-IP-only key (SEC-02); residual Argon2 DoS via IP rotation documented |
| DB/backup leak exposes TOTP seed | Information Disclosure | Fernet at rest (SEC-04); key kept outside DB |
| Undecryptable seed treated as "no MFA" | Elevation of Privilege | `existe()`/`ler()` split + 503 (Pitfall 1) |
| Implicit dev env on a public host | Spoofing/Tampering | Boot refuses without explicit env (SEC-03) |
| Account/passkey enumeration via status, begin, login 503 | Information Disclosure | Constant prod status, stable decoy, generic prod 401 |
| Provider/prompt/key fragment echo to client | Information Disclosure | Fixed messages + sanitized server log (SEC-06) |
| Feed URL hammering | Denial of Service | 10/min/IP on `/calendar/{token}.ics` |

## Sources

### Primary (HIGH confidence — read or executed this session)
- Repository files read in full or in the cited ranges: `backend/app/{auth,segredos,cripto,inicializacao,setup_user,main,db,webauthn_routes,openrouter}.py`, `backend/app/routers/{calendario,ia}.py`, `backend/tests/{conftest,test_login_mfa,test_login_429,test_limite_429,test_segredos,test_boot_sem_efeitos,test_setup_user,test_webauthn,test_cadastro,test_access_revogavel,test_contas_estrutura}.py`, `frontend/src/{api,passkeys}.ts`, `frontend/src/pages/{Login,Config}.tsx`, `deploy/{preflight.sh,deploy.sh,fincontrol.service,.env.example}`, `.github/workflows/testes.yml`, `backend/ruff.toml`, `AGENTS.md`.
- Executed spikes (in `/tmp/spike`, removed): multi-IP limiter and XFF ignorance; global bucket measurement; SlowAPI `request` requirement; trigger semantics; backfill + copy-DB + login proof; malformed/wrong Fernet key; WebAuthn decoy JSON shape.
- `backend/requirements.lock` / `requirements-dev.lock` for versions.

### Secondary / Tertiary
- None; no web sources were needed (all behavior is in-repo or reproduced locally).

## Project Constraints (from AGENTS.md)
- Domain/API messages in **pt-BR with accents**; identifiers without accents; private helpers `_nome`; new module names Portuguese snake_case.
- Logging: `_log = logging.getLogger("uvicorn.error")`, `%`-lazy args; **never log secrets, tokens, passwords or Fernet keys**; `print` only in CLI scripts.
- Startup misconfiguration fails closed with `RuntimeError("... inválida ...")`; backend `get_db` commits before response — do not `commit()` in handlers.
- Migrations: `NNN_descricao_em_snake_case.sql`, additive only, long header comment documenting decisions; no `BEGIN/COMMIT` inside.
- Ruff `E4,E7,E9,F` + `PLC0415` only in `main.py`; Semgrep requires a `# nosemgrep: <rule> — <reason>` for any f-string SQL; relative imports inside `backend/app/`.
- Frontend: strict TS with `noUnusedLocals` (remove `temPasskey`, `comPasskey`), all HTTP via `api()`, ESLint `--max-warnings 0`, no `console.log`.
- Cross-file mirrors: `SENHA_MINIMA` ↔ `Login.tsx REGRAS` untouched; CHANGELOG is edited by hand for user-visible changes (MFA disable needs password, `FINCONTROL_ENV` mandatory, TOTP encrypted, rollback caveat).
- Tests: random-order safe (CI runs shuffled, `-p no:randomly`, and `-k desktop`); no full suite per task.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; versions from lock files.
- Architecture: HIGH — each design element was prototyped against the real app/DB.
- Pitfalls: HIGH — fail-open, 401-vs-403, burn-the-code and SlowAPI-import failure were each observed or traced in code.

**Research date:** 2026-12-20
**Valid until:** 30 days (stable libraries; lock files pin versions)
