# Phase 5: Endurecimento de Autenticação e API - Pattern Map

**Mapped:** 2026-12-20
**Files analyzed:** 41 (new + modified, source + tests + docs/CI)
**Analogs found:** 41 / 41 (new files all have an in-repo analog; 3 have only a role-match)

All analog paths verified git-TRACKED (`git ls-files`): no gitignored mirror paths. Line numbers are from the working tree on 2026-12-20 (pre-phase code). Code/messages in pt-BR with accents; identifiers without accents; private helpers `_nome`; relative imports inside `backend/app/`; no `commit()` in handlers (`get_db` commits before the response); `_log = logging.getLogger("uvicorn.error")` with `%`-lazy args (AGENTS.md).

## File Classification

### Backend (`backend/app/`)

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `totp_segredo.py` (NEW) | utility (leaf, secret-at-rest helper + backfill) | CRUD + transform (encrypt/decrypt) | `cripto.py` (leaf module) + `routers/ia.py:150-172` (`*_enc` key in `config`) + `desktop.py` pre-migration backup idiom | role-match |
| `migrations/024_totp_cifrado.sql` (NEW) | migration | batch (DDL, additive) | `migrations/023_importacoes.sql` (long header-comment convention) + `021_contas_estrutura.sql`; trigger DDL has no in-repo analog (see "No Analog") | role-match |
| `auth.py` (MOD: login limiter, TOTP readers/writers, `mfa_desativar`, `status`, `ENV` read) | controller | request-response | itself — `_exigir_fator_vigente` (542-566) is the in-file analog for the password check | exact |
| `webauthn_routes.py` (MOD: constant status, decoy `login_begin`, drop `_exigir_configurado` on login path, env read) | controller | request-response | itself — `login_begin` (216-232) real path is the template for the decoy | exact |
| `segredos.py` (MOD: `ambiente()`, `modo_estrito()`) | utility (leaf) | request-response (pure read) | itself — `modo_estrito` (41-45) | exact |
| `inicializacao.py` (MOD: `_validar_ambiente` env check, backfill after `migrate()`) | service (boot) | batch | itself — `_validar_desktop` (29-42) message style + `inicializar` (93-118) try/except-descartar | exact |
| `setup_user.py` (MOD: `inicializar()` not `migrate()`, writes via `totp_segredo`) | utility (CLI) | CRUD | itself (45-55) | exact |
| `routers/calendario.py` (MOD: `@limiter.limit("10/minute")` + `request: Request` on `feed`) | controller | request-response (public) | `routers/ia.py:176-181` (limiter import + decorator + `request` arg) and `webauthn_routes.py:216-218` (public limited route) | exact |
| `routers/ia.py` (MOD: 12 `except OpenRouterError` sites → `_falha_ia`) | controller | request-response | itself (`:189-192` pattern repeated 12×) + `lembretes.py:213-214` (server-side `_log.warning` of provider failure) | exact |
| `openrouter.py` (MOD: sanitize detail, add `OpenRouterNaoConfigurado`) | service (HTTP client) | request-response | itself (`:26-27`, `:62`, `:69`, `:88`, `:95`, `:96`) | exact |
| `main.py` (MOD only if needed — 429 handler `:38-58` is reused unchanged; `lifespan` already calls `inicializar()` at `:28`) | config/middleware | request-response | itself | exact |

### Backend tests (`backend/tests/`)

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `test_totp_cifrado.py` (NEW) | test (migration on DB **copy**, trigger, wrong/malformed key, fail-closed login) | batch + request-response | `test_contas_estrutura.py:49-113` (migration on old DB) + `test_cripto.py:43-45` (wrong-key monkeypatch) | exact (structure) |
| `test_mfa_politica.py` (NEW) | test (`/auth/mfa/*` policy) | request-response | `test_access_revogavel.py:95-102` (`_ativar`), `:144-170` (`desativar` w/ `_com_sessao`), `:225-238` (429 inline limiter) | exact |
| `test_ia_erros.py` (NEW) | test (opaque provider errors, 12 routes, caplog) | request-response | `test_ia_limite.py:1-44` (`ENDPOINTS` parametrize + `ia_sem_rede` monkeypatch) | role-match (caplog has NO in-repo precedent) |
| `test_status_publico.py` (NEW) | test (prod/non-prod status, decoy begin) | request-response | `test_cadastro.py:15-24` (status honest) + `test_webauthn.py:270-286` (status + `monkeypatch.setenv`) | role-match |
| `test_login_429.py` (MOD: multi-IP, global cap removed; update docstring) | test | request-response | itself (`:20-50`) + RESEARCH "Multi-IP login test" | exact |
| `test_ics.py` (MOD: add `-k limite` feed test) | test | request-response | `test_ics.py:38-47` (`publico` fixture) + `test_limite_429.py:24-33` (429 + `Retry-After`) | exact |
| `conftest.py` (MOD: `FINCONTROL_ENV="dev"`, docstring table rows) | test config | — | itself (`:15`, `:33-48`) | exact |
| `test_segredos.py` (MOD `:74,84,127,147`, `test_modo_estrito` rows) | test | — | itself | exact |
| `test_boot_sem_efeitos.py` (MOD `_ambiente_dev`, `:220` real boot; ADD env tests) | test | subprocess | itself — `test_boot_real_em_producao_sem_segredos_sai_com_3_e_sem_banco` (`:244-262`) & `test_inicializar_em_producao_sem_segredos_falha_antes_de_tocar_no_banco` (`:160-183`) | exact |
| `test_login_mfa.py` (MOD `_com_mfa`), `test_auth_sessoes.py:287`, `test_setup_user.py:73,82,89`, `test_access_revogavel.py` (7 `desativar` calls + `:225`) | test | — | themselves | exact |
| `test_webauthn.py` (MOD `:172-174`, `:270-278`; ADD decoy tests) | test | request-response | itself | exact |

### Frontend (`frontend/src/`)

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `api.ts` (MOD: `mfaAlterar(acao, codigo, senha?)`) | service (HTTP client) | request-response | itself (`:159-170`) | exact |
| `passkeys.ts` (MOD: delete `temPasskey`, fix `entrarComPasskey` docstring) | service | request-response | itself (`:90-117`) | exact |
| `pages/Login.tsx` (MOD: drop `comPasskey`/`temPasskey`/`login-senha`; always-form + passkey button) | component | request-response | itself (`:123-130`, `:257-276`) | exact |
| `pages/Config.tsx` (MOD: password field in disable-MFA form, `mfaSenha` state) | component | request-response | itself (`:137-142`, `:322-327`) — mirror the `cfg-mfa-off` `.campo` block | exact |
| `pages/Login.test.tsx` (MOD mock `:24`, add passkey tests), `api.test.ts` (`:113,142,317` + body assertion) | test | — | themselves | exact |

### Config / CI / docs

| File | Role | Closest Analog |
|------|------|----------------|
| `README.md:35-36`, `deploy/.env.example:5-6`, `deploy/README.md` (~`:54,:69`), `frontend/scripts/apk-teste.sh:131-134`, `macos/Sources/main.swift:139-141`, `AGENTS.md`, `CHANGELOG.md` (`## [Não lançado]` → `### Alterado`/`### Segurança`) | docs/dev scripts | `deploy/preflight.sh:38-45` (already enforces `production`); CHANGELOG sections at `CHANGELOG.md:8,36,41` |
| `.github/workflows/testes.yml` | CI | No edit needed: all variants run `pytest tests` through `conftest.py`, which now sets `FINCONTROL_ENV=dev` |

---

## Pattern Assignments

### `backend/app/totp_segredo.py` (NEW — utility, CRUD + encrypt/decrypt)

**Analogs:** `backend/app/cripto.py` (leaf module that imports only `segredos`), `backend/app/routers/ia.py:150-172` (`*_enc` key lives in `config`), `backend/app/auth.py:92-106` (`config_get`/`_config_set` — copy the upsert verbatim; do NOT import `auth` from this module: `auth` will import `totp_segredo`, so keep it a leaf that imports `cripto` only and does its own `SELECT`/upsert).

**Leaf-module header style** (`cripto.py:1-18`): module docstring explaining the key lifecycle in pt-BR, then imports:
```python
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from . import segredos
```
→ new module imports `from . import cripto` only (+ `logging`).

**`*_enc` slot precedent** (`routers/ia.py:164,172`, `openrouter.py:35-37`):
```python
_set_config(db, "openrouter_api_key_enc", criptografar(body.api_key.strip()))   # write
...
def api_key(db):
    enc = _config(db, "openrouter_api_key_enc")
    return descriptografar(enc) if enc else None                                 # read
```
**Upsert SQL to reuse** (`auth.py:101-106` and `setup_user.py:44`):
```python
db.execute(
    "INSERT INTO config (chave, valor) VALUES (?, ?) "
    "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
    (chave, valor),
)
```
**Decrypt contract** (`cripto.py:42-46`): `descriptografar` returns `None` on `InvalidToken` but `Fernet(key)` raises `ValueError` for a malformed key (RESEARCH, spiked). So the helper must split `existe()` (row present) from `ler()` (decrypt; raises `TotpIndisponivel` on `None`) — never use truthiness of the decrypted value to decide "MFA on" (RESEARCH Pitfall 1):
```python
SLOT, SLOT_PENDENTE = "totp_secret_enc", "totp_secret_pendente_enc"

class TotpIndisponivel(Exception): ...   # slot existe mas não decifra

def existe(db, pendente=False) -> bool: ...        # SELECT 1 FROM config WHERE chave = ?
def ler(db, pendente=False) -> str | None:        # None só se a linha não existe
    ...
    if segredo is None: raise TotpIndisponivel()
def gravar(db, segredo, pendente=False) -> None   # cripto.criptografar + upsert
def promover_pendente(db) -> None                 # copia o TOKEN do slot pendente p/ o ativo (sem decifrar/recifrar), apaga o pendente
def apagar(db, pendente=False) -> None            # DELETE FROM config WHERE chave = ?
def cifrar_legado(conn) -> int                    # backfill (ver RESEARCH "Backfill"): BEGIN IMMEDIATE; por par: SELECT plano → criptografar → upsert enc → RELER do banco e descriptografar == plano → DELETE plano; commit; except BaseException: rollback; raise
```
**Error-message rule** (`segredos.py:15`, "As mensagens de erro nomeiam as variáveis, nunca os valores"): wrap `ValueError` from `Fernet()` as `RuntimeError("FINCONTROL_FERNET_KEY inválida: o 2FA não foi cifrado; corrija a chave e reinicie.") from None` — never put the TOTP secret or key in a message/log (Pitfall 3).

**Transaction idiom in this codebase:** migrations run `executescript("BEGIN IMMEDIATE;\n"+script)` in `db.py`; handlers never `commit()`. `cifrar_legado` runs on its own `connect()` connection from `inicializar()`, so it owns `commit()/rollback()` (same as `setup_user.main()` lines 43-62: `conn = connect() … conn.commit(); conn.close()`).

---

### `backend/app/migrations/024_totp_cifrado.sql` (NEW — migration, additive)

**Analog:** `migrations/023_importacoes.sql:1-20` (long `--` header documenting decisions; no `BEGIN/COMMIT` inside — `db.migrate()` wraps it). Header convention to copy:
```sql
-- Importador OFX/CSV determinístico: dedupe por origem_hash e histórico de lotes.
--
-- `origem_hash` é a impressão digital da linha COMO ELA VEIO DO ARQUIVO, e é o
-- que impõe a única coisa que um extrato não pode fazer duas vezes: ...
```
**Body** (from RESEARCH, spiked): two triggers on `config` — `totp_sem_texto_plano_ins BEFORE INSERT … WHEN NEW.chave IN ('totp_secret','totp_secret_pendente')` and `totp_sem_texto_plano_upd BEFORE UPDATE OF chave, valor …`, each `SELECT RAISE(ABORT, 'TOTP em texto plano não é mais gravado: use totp_secret_enc');`. `DELETE` and other keys stay allowed (so the backfill delete and `conftest.banco_limpo`'s `DELETE FROM config` keep working). Filename rule: `NNN_descricao_em_snake_case.sql`, additive only. `desktop.spec` / Android build copy `migrations/*.sql` automatically — no list to edit.

---

### `backend/app/auth.py` (MOD — controller, request-response)

**Analog:** itself. Four edit clusters; each has an in-file template.

**(a) SEC-02 limiter — delete one decorator line** (`auth.py:382-385`):
```python
@router.post("/login")
@limiter.limit("5/minute")                                    # por IP
@limiter.limit("30/minute", key_func=lambda *_: "login")      # teto global: Argon2 custa 64 MiB/tentativa   ← DELETE
def login(request: Request, response: Response, body: LoginBody, db: ... = Depends(get_db, scope="function")):
```
Keep the `5/minute` per-IP line and fix its comment. 429 body/`Retry-After` comes from the existing handler `main.py:38-58` (unchanged).

**(b) SEC-04 — replace each plaintext site with `totp_segredo`** (sites: `auth.py:397-407`, `539`, `547`, `578`, `622-633`, `646-655`). Login fail-closed shape (copy the existing 401-after-password structure at `:389-405`; the 503 must come only AFTER `ph.verify` succeeded so it is not a pre-auth signal):
```python
if totp_segredo.existe(db):
    try:
        totp_secret = totp_segredo.ler(db)
    except totp_segredo.TotpIndisponivel:
        _log.error("TOTP cifrado ilegível: FINCONTROL_FERNET_KEY não confere com a do cadastro do 2FA.")
        raise HTTPException(503, "MFA indisponível: a chave de criptografia do servidor não confere. Redefina com: python -m app.setup_user")
    if not body.codigo_totp:
        raise HTTPException(401, "codigo_totp_necessario")
    if not pyotp.TOTP(totp_secret).verify(body.codigo_totp, valid_window=1): ...
```
`mfa_status` (`:539`) → `{"ativo": totp_segredo.existe(db)}` (no decrypt). `mfa_iniciar` (`:578`) → `totp_segredo.gravar(db, secret, pendente=True)`. `mfa_confirmar` (`:622-633`) → read pending via `ler(db, pendente=True)`, then `promover_pendente(db)`. `auth.py` has no `_log` yet — add `_log = logging.getLogger("uvicorn.error")` (+ `import logging`) following `inicializacao.py:22`.

**(c) SEC-01 — `mfa_desativar` ordering: password FIRST (no side effects), TOTP second** (the `_totp_ja_usado` call *records* the code as used, `auth.py:282-302`). Template for the password check is `_exigir_fator_vigente` (`:557-566`):
```python
if senha:
    senha_hash = config_get(db, "senha_hash")
    if not senha_hash:
        raise HTTPException(403, "Confirme com o código atual do autenticador ou com a senha")
    try:
        ph.verify(senha_hash, senha)
        return
    except VerificationError:
        raise HTTPException(403, "Confirme com o código atual do autenticador ou com a senha")
```
New `mfa_desativar` (handler currently `:641-658`): keep early `if not totp_segredo.existe(db): return {"ativo": False}`; then password 403 (missing/wrong, **never 401** — `api.ts:254-262` treats 401 on session routes as an expired session and logs the owner out); then TOTP verify (400 `"Código incorreto"`) and `_totp_ja_usado` (400); then `totp_segredo.apagar(db)` and the unchanged `_revogar_e_reemitir(request, response, db, {"ativo": False}, mantem)`. `CodigoBody` (`:57-60`) already has `senha: str | None` — no schema change. Rate limit stays `@limiter.limit("5/minute")` (`:642`).

**(d) SEC-03 / SEC-07 — env and status:**
- `auth.py:23`: `ENV = os.environ.get("FINCONTROL_ENV", "dev").strip().lower()` → read through the new `segredos.ambiente()` (no default). `IS_PROD = ENV in segredos.ENV_PRODUCAO` (`:24`) stays. Module-level import stays pure (`test_boot_sem_efeitos` import-purity test; `FINCONTROL_ENV` is not in `SEGREDOS_PROIBIDOS`).
- `status` (`:338-341`): currently `return {"configurado": config_get(db, "senha_hash") is not None}`. New: `if IS_PROD: return {"configurado": True}` else honest. **Shape stays `{"configurado": bool}`** (boot tests `test_desktop_modo.py:116` assert `set(...) == {"configurado"}`).
- Open Question 1 (RESEARCH, recommended): `login` 503 `"Usuário não configurado — rode: python -m app.setup_user"` (`:387-388`) → in `IS_PROD` return generic `401 "E-mail ou senha incorretos"` after a dummy `ph.verify` against a module-level throwaway hash (avoid timing oracle); keep the 503 text in non-prod.
- `IS_PROD` is an import-time constant: tests patch `auth.IS_PROD` (`monkeypatch.setattr(auth, "IS_PROD", True)`), never `importlib.reload` (Pitfall 7). `cadastro` already reads the same global at call time (`:353`).

---

### `backend/app/segredos.py` (MOD — utility, pure read)

**Analog:** `segredos.py:41-45`:
```python
def modo_estrito() -> bool:
    """Produção ou modo embutido. Lê o ambiente na hora: são seletores de modo, não segredos."""
    env = os.environ.get("FINCONTROL_ENV", "dev").strip().lower()
    modo = os.environ.get("FINCONTROL_MODO", "").strip().lower()
    return env in ENV_PRODUCAO or modo in MODOS_EMBUTIDOS
```
New: `def ambiente() -> str | None:` returning `os.environ.get("FINCONTROL_ENV", "").strip().lower() or None` (call-time read: `test_webauthn.py:287` sets env at runtime). `modo_estrito()` returns `True` when `ambiente() is None` (absent = strict, so the boot refuses before anything falls back to the public dev key). Keep module a **leaf** (no `app` imports; `segredos.py:14`). Constants `ENV_PRODUCAO = ("production", "prod")` and `MODOS_EMBUTIDOS` (`:23-24`) stay.

---

### `backend/app/inicializacao.py` (MOD — boot service, batch)

**Analog:** itself.

**Message style to copy** (`_validar_desktop`, `:29-42`) — collect problems, one `RuntimeError`, name variables never values:
```python
problemas = []
...
if problemas:
    raise RuntimeError("Configuração do modo desktop inválida: " + "; ".join(problemas))
```
**SEC-03 check goes at the top of `_validar_ambiente` (`:45`)**, before `MODO_DESKTOP`/`IS_PROD` branches, NOT at import time (`test_boot_sem_efeitos.py` import-purity + `test_anexos.py:166`):
```python
if not MODO_DESKTOP and segredos.ambiente() is None:
    raise RuntimeError(
        "FINCONTROL_ENV ausente: defina FINCONTROL_ENV=production no servidor (backend/.env) "
        "ou FINCONTROL_ENV=dev para desenvolvimento local. Recusando subir sem saber o ambiente."
    )
```
(Embedded modes never set `FINCONTROL_ENV`: `sidecar.rs:508-511`, `android.py:122-124`; `MODO_DESKTOP` is true for both desktop and android per `auth.py:28`.) Optional A1: also reject values outside `{dev, production, prod}` (`"FINCONTROL_ENV inválido ('<valor>'): use production ou dev"`). Update the dev warning text at `:67-71` ("em produção defina…") if wording changes.

**SEC-04 backfill hook** — inside the existing `try` of `inicializar()` (`:111-117`), right after `migrate()`:
```python
try:
    _validar_ambiente(snap)
    migrate()
    _cifrar_totp_legado()        # NEW: conn = connect(); try: totp_segredo.cifrar_legado(conn) finally: conn.close()
    _avisar_se_sem_conta()
except BaseException:
    segredos.descartar()          # retrato descartado se o backfill falhar → boot falha alto
    raise
```
Add helper `_cifrar_totp_legado()` with the same `connect()/finally close` shape as `_avisar_se_sem_conta` (`:81-85`). Idempotent: no plaintext row ⇒ returns 0 without touching `cripto`, so a dev DB with no TOTP and no Fernet key boots as before. `inicializar()` already runs after the pre-migration DB copy in desktop/Android and after `deploy/backup.sh` on the VPS (`deploy.sh:73`), so the destructive step always has a rollback copy.

---

### `backend/app/setup_user.py` (MOD — CLI utility, CRUD)

**Analog:** itself (`:36-63`). Changes: `from .inicializacao import inicializar` and call `inicializar()` instead of `migrate()` at `:37` (needs the Fernet key; in production `segredos.atual()` raises without a snapshot — Pitfall 4; `deploy/README.md` already loads `.env` before running). Replace the plaintext writes:
```python
conn.execute(upsert, ("totp_secret", secret))                       # :49  → totp_segredo.gravar(conn, secret)
conn.execute("DELETE FROM config WHERE chave = 'totp_secret'")      # :55  → totp_segredo.apagar(conn) AND apagar(conn, pendente=True)
```
Keep `print` (CLI script — the only place `print` is allowed), keep `_bump_refresh_version(conn)` before `conn.commit()` (`:60-61`). `"n"` answer must delete **both** `_enc` slots (RESEARCH). This is also the recovery path for a lost Fernet key (503 message points here).

---

### `backend/app/webauthn_routes.py` (MOD — controller, request-response)

**Analog:** itself. **Real `login_begin` is the template for the decoy** (`:216-232`):
```python
@router.post("/login/begin")
@limiter.limit("10/minute")
def login_begin(request: Request, db: sqlite3.Connection = Depends(get_db, scope="function")):
    _exigir_configurado(db)                     # ← remove (503 oracle)
    creds = _credenciais(db)
    if not creds:
        raise HTTPException(404, "Nenhuma passkey cadastrada")   # ← remove (404 oracle)
    rp_id, origin = _rp_id(request), _origin(request)
    _rejeitar_localhost_em_prod(rp_id, origin)
    permitir = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"])) for r in creds]
    opcoes = generate_authentication_options(
        rp_id=rp_id, allow_credentials=permitir,
        user_verification=UserVerificationRequirement.REQUIRED)
    token = _guardar_desafio(db, "login", opcoes.challenge)
    return {"token": token, "opcoes": json.loads(options_to_json(opcoes))}
```
New: when `creds` is empty, build `permitir` from ONE decoy `PublicKeyCredentialDescriptor` whose id is **deterministic**, `hmac.new(segredos.secret_key().encode(), b"fincontrol:passkey-isca", hashlib.sha256).digest()` (random-per-call would differ from the stable real id and itself leak — RESEARCH anti-pattern), then the same `generate_authentication_options` + `_guardar_desafio` + identical JSON shape. Update docstring (drop "404 … cai para senha").

**`login_finish` (`:237-251`):** drop `_exigir_configurado(db)` at `:238` so a decoy token on a no-account instance falls through to the existing `raise HTTPException(401, "Passkey desconhecida")` (`:250-251`) rather than a 503 oracle. Keep `_exigir_configurado` on `register/begin` and `register/finish` (authenticated routes — no leak).

**`webauthn_status` (`:152-155`):** `return {"cadastrado": bool(_credenciais(db))}` → `return {"cadastrado": True}` (constant, no DB read; A2). Update docstring.

**Env read (`:73-74`):** `os.environ.get("FINCONTROL_ENV", "dev")…in ("production","prod")` → `segredos.ambiente() in segredos.ENV_PRODUCAO` (add `from . import segredos`; call-time read must stay — `test_webauthn.py:287`).

---

### `backend/app/routers/calendario.py` (MOD — controller, public request-response)

**Analog:** `routers/ia.py:14,176-181` (how routers import and use the shared limiter) and `webauthn_routes.py:216-218`. Today the route has no `request` param (`:65-66`) and SlowAPI raises **at import** without one (Pitfall 8). Template:
```python
from ..auth import limiter                       # ia.py:15 uses `from ..auth import limiter`

@feed_router.get("/calendar/{token}.ics")
@limiter.limit("10/minute")
def feed(request: Request, token: str, db: sqlite3.Connection = Depends(get_db, scope="function")):
```
`Request` is already imported (`calendario.py:12`). Decorator order matches `ia.py` (`@router.post(...)` then `@limiter.limit(...)`). 404 token misses count toward the limit (desired). 429 body/`Retry-After` via the shared handler.

---

### `backend/app/routers/ia.py` (MOD — 12 sites → one helper)

**Analog:** the repeated site (`ia.py:189-192`; same at 212-213, 247-248, 271-272, 290-291, 330-331, 379-380, 408-409, 491-495, 566-567, 597-598, 625-626):
```python
    try:
        dados = openrouter.extrair_de_anexo(db, caminho.read_bytes(), mime, row["tipo"], cats)
    except OpenRouterError as e:
        raise HTTPException(502, str(e))
```
New helper (module-level, near the imports at `:11-22`; `_log` convention from `inicializacao.py:22`/`lembretes.py:27`):
```python
_log = logging.getLogger("uvicorn.error")
_MENSAGENS_IA = {...}   # uma mensagem FIXA por rota; nunca deriva da exceção

def _falha_ia(rota: str, erro: OpenRouterError) -> HTTPException:
    _log.warning("IA (%s) falhou: %s", rota, erro)     # detalhe só no log; já sanitizado em openrouter.py
    return HTTPException(502, _MENSAGENS_IA[rota])
```
Each site becomes `except OpenRouterError as e: raise _falha_ia("extrair", e)`. Keep 502. Distinguish `OpenRouterNaoConfigurado` → "Configure a chave de IA em Configurações." Server-side-logging precedent for a provider failure: `lembretes.py:213-214` (`_log.warning("Resumo mensal: insights de IA falharam (%s). Enviando só os números.", e)`). Safe `str(e)` 400s at `ia.py:234,244` (`ValueError` from `validar_competencia`) are NOT touched. Never log `mensagens`/`corpo`/headers.

---

### `backend/app/openrouter.py` (MOD — HTTP client service)

**Analog:** itself. Exception text sources to sanitize: `:62` (`f"Modelo não retornou JSON válido: {texto[:300]}"`), `:69` (`"Chave de IA não configurada…"`), `:88` (`f"Falha de rede ao chamar {provedor}: {e}"`), `:95` (`f"Resposta inesperada do {provedor}: {dados}"` — whole completion dict), `:96` (`f"{provedor} retornou {resp.status_code}: {resp.text[:300]}"`). Keep `class OpenRouterError(Exception)` at `:26-27` and add `class OpenRouterNaoConfigurado(OpenRouterError)` for `:69`. Redact via one small `_sanitizar(texto: str, chave: str | None) -> str` (regex `sk-[A-Za-z0-9_\-*]+` → `sk-***`, plus the exact `chave` if present) applied where the detail is built; replace `{dados}` with provider `error.message`/status only. Bare `OpenRouterError("…")` constructions in tests (`test_limite_429.py:18`, `test_ia_limite.py:31`, `test_conversa_assistente.py:152`, `test_lembretes.py:313`) must keep working — don't add required constructor args.

---

### Tests — `backend/tests/test_totp_cifrado.py` (NEW)

**Analog:** `test_contas_estrutura.py:49-113` (old-DB migration test) — structure to copy:
```python
reais_dir = db_mod.MIGRATIONS_DIR
reais = sorted(reais_dir.glob("*.sql"))
velhas = [p for p in reais if p.name < "021_contas_estrutura.sql"]
assert len(velhas) == 20, "a 021 deve ser a única migration nova deste bloco"
migrations = tmp_path / "migrations"; migrations.mkdir()
for p in velhas:
    (migrations / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
monkeypatch.setattr(db_mod, "DATA_DIR", tmp_path)
monkeypatch.setattr(db_mod, "DB_PATH", tmp_path / "fincontrol.db")
monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", migrations)
db_mod.migrate()
...insert legacy data...
monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", reais_dir)
db_mod.migrate(); db_mod.migrate()      # idempotência
```
Adapt: `"024_totp_cifrado.sql"`, `len(velhas) == 23`. **Success criterion 4 requires a COPY of the DB**: after building the pre-024 DB in `origem/`, copy with `sqlite3.Connection.backup()` (as `desktop.copiar_antes_de_migrar` does — RESEARCH "Don't Hand-Roll") into `copia/`, repoint `DATA_DIR`/`DB_PATH` at the copy, then `monkeypatch.setattr(inicializacao, "_feito", False)` + `monkeypatch.setattr(segredos, "_cache", segredos._cache)` (restores the real snapshot) and call `inicializacao.inicializar()` twice. Assertions: no `totp_secret`/`totp_secret_pendente` rows, `*_enc` rows decrypt to originals, second run is a no-op, then a real `TestClient(app)` login returns `"codigo_totp_necessario"` and accepts `pyotp.TOTP(SEGREDO).now()`. Wrong-key case copies `test_cripto.py:43-45`:
```python
monkeypatch.setattr(cripto, "chave_mestra", lambda: Fernet.generate_key())
```
→ login with right password returns **503** (never 200), `/auth/mfa` still `{"ativo": true}`. Malformed-key case: `FERNET_KEY` garbage → `inicializar()` raises, plaintext row still there. Trigger case: raw `sqlite3` `INSERT`/upsert/`UPDATE` of `totp_secret`/`totp_secret_pendente` → `sqlite3.IntegrityError`; `DELETE` and other keys pass. Random-order safe: never touch the shared DB for the migration case; fixtures from `conftest` (`SENHA`, `cliente`).

### `backend/tests/test_mfa_politica.py` (NEW)

**Analog:** `test_access_revogavel.py` helpers (`_login`, `_ativar` at `:93-100`, `_com_sessao` at `:134-137`, desativar call at `:144-170`, inline-limiter 429 at `:225-238`):
```python
def _ativar(cliente, H):
    secret = cliente.post("/api/auth/mfa/iniciar", json={}, headers=H).json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now()}, headers=H)
    assert r.status_code == 200, r.text
    return secret, r.json()
```
Cases (RESEARCH test map): no senha → 403 and MFA still on; wrong senha → 403; senha ok + wrong TOTP → 400; senha ok + TOTP ok → 200 and slot gone; **TOTP not consumed when senha fails** (same code works afterwards); replayed code → 400; 6th attempt → 429 (use the inline `auth.limiter.reset(); enabled = True; try/finally` shape at `:231-237`, or `limiter_ligado`). Use `pyotp.TOTP(secret).at(time.time() + 30)` for a fresh code distinct from the one consumed by `_ativar` (`:154`).

### `backend/tests/test_ia_erros.py` (NEW)

**Analog:** `test_ia_limite.py:15-44` — copy `ENDPOINTS`/`CORPOS` parametrization and the `ia_sem_rede` monkeypatch shape (`monkeypatch.setattr(openrouter, "chamar", ...)`, `"chamar_json"`), but raise `openrouter.OpenRouterError("SENTINELA-sk-or-v1-abc123 …")`. Cover all 12 routes (the 8 in `ENDPOINTS` + `extrair`, `extrair-itens`, chat/`assistente`, insights/estrategia — enumerate from `ia.py` `except OpenRouterError` sites). **caplog has no precedent in this repo** (grep found none): use `caplog.at_level(logging.WARNING, logger="uvicorn.error")` (propagates under pytest). Assertions: response 502 body == fixed message and sentinel ∉ body; sentinel ∈ `caplog.text`; a `sk-…` fragment is redacted to `sk-***` in the log. Do NOT depend on `limiter_ligado` here (limiter is off by default in `banco_limpo`).

### `backend/tests/test_status_publico.py` (NEW)

**Analogs:** `test_cadastro.py:15-24` (`_sem_conta()` helper deleting `senha_hash`; status honest in dev) and `test_webauthn.py:270-286` (`monkeypatch.setenv` + `monkeypatch.setattr`). Patch `auth.IS_PROD` via `monkeypatch.setattr(auth, "IS_PROD", True)`; assert `/api/auth/status` identical (`{"configurado": True}`) with and without account; non-prod stays honest; `/api/auth/webauthn/status` constant with/without passkey and creates no `webauthn_desafios` row (reuse the count query at `test_webauthn.py:281-285`); `login/begin` returns 200 with identical key sets for real passkey / no passkey / no account; decoy id stable across two calls; `login/finish` with a decoy token → 401 (never 503). The `webauthn_limpo` autouse fixture at `test_webauthn.py:31-43` (delete from `webauthn_credenciais`, `webauthn_desafios`) must be copied.

### `backend/tests/test_login_429.py` (MOD)

**Analog:** itself (`:20-50`). Add the two tests from RESEARCH "Multi-IP login test": simulate IPs with `TestClient(app, client=("10.0.0.1", 50000))` (**NOT** `X-Forwarded-For` — the app ignores it; uvicorn `--proxy-headers` owns that), IP A: 5×401 then 429 with `Retry-After == "60"`; IP B logs in 200; and 7 IPs × 5 attempts → no 429 (global cap removed). Use `limiter_ligado`. Update the module docstring sentence "o SEC-02 (Fase 5) cuida de separá-las" (`:6-7`) — the layers are now separated.

### `backend/tests/test_ics.py` (MOD — add feed 429 test)

**Analogs:** `publico` fixture (`:38-47`, a fresh anonymous `TestClient`) + 429 assertion shape `test_limite_429.py:24-33` (`r.json() == {"detail": MENSAGEM}`, `r.headers["Retry-After"] == "60"`). Name it `test_feed_..._limite` so `-k limite` selects it; request `/calendar/token-inexistente.ics` 10× (≠429), 11th → 429. Use `limiter_ligado`.

### `conftest.py`, `test_segredos.py`, `test_boot_sem_efeitos.py` (MOD — SEC-03 flip)

- `conftest.py:15`: `os.environ.pop("FINCONTROL_ENV", None)  # os testes rodam no modo dev` → `os.environ["FINCONTROL_ENV"] = "dev"  # dev explícito: sem ele o boot recusa subir`. Also add the new test files' rows to the limiter table in `banco_limpo`'s docstring (`:33-45`). This single edit covers CI (`testes.yml` runs `pytest tests` ×3 through this conftest).
- `test_segredos.py`: `delenv("FINCONTROL_ENV")`→`setenv("FINCONTROL_ENV","dev")` at `:74,84,127,147`; parametrize rows `("", "", False)` → `True` and `("staging","",False)` per the A1 decision (`:140-145`).
- `test_boot_sem_efeitos.py`: `_ambiente_dev` (`:77-78`, `return _env_limpo(tmp_path)`) → `_env_limpo(tmp_path, FINCONTROL_ENV="dev")`; real uvicorn boot at `:220` `_env_limpo(tmp_path, FINCONTROL_SECRET_KEY=CHAVE_VPS, FINCONTROL_AGENDADOR="0")` → add `FINCONTROL_ENV="dev"`. **New env tests copy** `test_boot_real_em_producao_sem_segredos_sai_com_3_e_sem_banco` (`:244-262`) — `_uvicorn(...)`, `proc.wait(timeout=PRAZO_BOOT)`, assert `codigo == 3`, `"Application startup failed" in texto`, `"FINCONTROL_ENV ausente" in texto`, `not (tmp_path / "dados").exists()` — and the in-process variant `test_inicializar_em_producao_sem_segredos_falha_antes_de_tocar_no_banco` (`:160-183`, `SCRIPT_PRODUCAO_SEM_SEGREDOS` + `_rodar`). Also add: `FINCONTROL_MODO=desktop` without ENV still boots (`_ambiente_desktop`, `:96-100`) and explicit `FINCONTROL_ENV=dev` boots.

### Other test edits (migrate fixtures off plaintext)

| File:line | Edit |
|-----------|------|
| `test_login_mfa.py:10-17` `_com_mfa()` | `auth._config_set(db, "totp_secret", segredo)` → `totp_segredo.gravar(db, segredo)` (trigger makes the old form raise `IntegrityError`, loudly) |
| `test_auth_sessoes.py:287` | same replacement |
| `test_setup_user.py:73,82,89` | `_config("totp_secret")` → read via `totp_segredo` (decrypt); the "2FA desativado" test seeds with `totp_segredo.gravar`; assert both `_enc` slots absent after `"n"`; URI regex at `:77-80` unchanged |
| `test_access_revogavel.py` desativar calls `:154,177,195,211,225,241,260` | add `"senha": SENHA` to each body (without it → 403); `:225` expected `[400]*5 + [429]` still holds **only** with the password present |
| `test_webauthn.py:172-174` | `test_login_sem_credencial_e_404_para_cair_no_totp` → new contract (200 + decoy); `:270-278` `test_status_publico_nao_cria_desafio` → constant `{"cadastrado": True}` |

---

### Frontend

#### `frontend/src/api.ts` (MOD — `mfaAlterar`)

**Analog:** itself, `:159-170`:
```typescript
export async function mfaAlterar(acao: "confirmar" | "desativar", codigo: string): Promise<ResultadoMfa> {
  const r = await api<{ ativo: boolean; token?: string; refresh_token?: string; sessoes_encerradas?: boolean }>(
    `/auth/mfa/${acao}`,
    { method: "POST", body: JSON.stringify({ codigo }), headers: headersNativos(true) },
  );
```
→ `(acao, codigo, senha?: string)` and `body: JSON.stringify(senha ? { codigo, senha } : { codigo })`. Update the doc-comment above it. Do **not** change `contaConfigurada`'s `null` semantics (`:186-194`, `api.test.ts:58-80`). All HTTP stays via `api()`; strict TS (`noUnusedLocals`), ESLint `--max-warnings 0`, no `console.log`.

#### `frontend/src/pages/Config.tsx` (MOD)

**Analog:** the existing `cfg-mfa-off` field block (`:323-326`) — copy the `.campo` markup for a sibling field; state next to `mfaCodigo` (`Config.tsx:44`):
```tsx
<div className="campo"><label htmlFor="cfg-mfa-off">Código atual (para desativar)</label>
  <input id="cfg-mfa-off" inputMode="numeric" autoComplete="one-time-code" value={mfaCodigo} onChange={(e) => setMfaCodigo(e.target.value)} required /></div>
```
New field: `<label htmlFor="cfg-mfa-senha">Senha atual (para desativar)</label><input id="cfg-mfa-senha" type="password" autoComplete="current-password" value={mfaSenha} … required />`. In `desativarMfa` (`:137-146`) call `mfaAlterar("desativar", mfaCodigo, mfaSenha)` and clear `mfaSenha` on success and on error-recovery. Error display reuses `setMfaMsg((e as Error).message)` (the 403 text arrives via `api()` error → shown as-is). No Config test file exists — coverage is the `api.test.ts` body assertion.

#### `frontend/src/passkeys.ts` + `pages/Login.tsx` (MOD — SEC-07)

**Analogs:** themselves. `passkeys.ts`: delete `temPasskey` (`:108-117`) and its doc-comment; fix `entrarComPasskey` docstring `:90` ("Sem passkey cadastrada (404) lança…" no longer true — failure now surfaces as browser `NotAllowedError` or 401 "Passkey desconhecida").

`Login.tsx` current logic to rewrite (`:123-130`):
```tsx
contaConfigurada().then((tem) => {
  setJaTemConta(tem === true);
  setModo(tem === false ? "cadastro" : "login");
  if (tem !== false && !local) temPasskey().then(setComPasskey).catch(() => setComPasskey(false));
  else setComPasskey(false);
});
```
→ keep the first two lines only; remove `comPasskey` state (`:118`), the `temPasskey` import (`:7`), `Modo` member `"login-senha"` (`:10`) and its render block (`:284-296`), and the final-fallback `{comPasskey && (<button … Entrar com passkey>)}` at `:435-439` (that fallback form is the last render at `:428-441`; with `comPasskey` gone it collapses into the always-form `"login"` mode). Mode `"login"` (`:257-282`) always renders `<form onSubmit={entrar}>{formaSenha()}</form>`; for `!local` add a secondary button reusing the exact existing markup/handler:
```tsx
<button className="auth-secundario" type="button" onClick={entrarPasskey} disabled={ocupado}>
  {ocupado ? "Verificando…" : "Entrar com passkey"}
</button>
```
(`entrarPasskey` already sets `erro`, `:132-141`). "Criar conta" link stays gated by `!jaTemConta` (`:276`); in production `contaConfigurada()` is now constant `true`, so the link is hidden — the intended "criar conta só em dev/local".
Tests: `Login.test.tsx:24` mock `vi.mock("../passkeys", () => ({ entrarComPasskey…, cadastrarPasskey…, temPasskey: async () => false }))` → drop `temPasskey`; add cases following the `describe.each` + `emPlataforma(...)` + `m.contaConfigurada.mockResolvedValue(...)` idiom (`:57-62`, `:94-112`): `true` shows the password form and (servidor) a passkey button without calling any status; `false` opens signup; `null` keeps the "Criar conta" link. `api.test.ts:113,142,317`: pass the new arg where relevant and add a body assertion on `fetchMock.mock.calls[0][1].body` containing `senha`, mirroring the `fetchMock.mock.calls[0][0]` URL assertion at `:123`.

---

### Config / docs / scripts (SEC-03 dev opt-in)

| File | Edit |
|------|------|
| `README.md:35-36` | prefix `FINCONTROL_ENV=dev` on `.venv/bin/python -m app.setup_user` and `.venv/bin/uvicorn app.main:app --reload` |
| `deploy/.env.example:5-6` | comment `deixe vazio/"dev" localmente` → `em desenvolvimento use FINCONTROL_ENV=dev explícito (vazio/ausente recusa subir)`; line 7 `FINCONTROL_ENV=production` unchanged |
| `deploy/README.md` | add TOTP-at-rest consequence next to the Fernet-key guidance (`FINCONTROL_FERNET_KEY` becomes load-bearing for login; lost key ⇒ login 503 until `setup_user`); step-5 `setup_user` invocation (`:69`, already sources `.env`) unchanged; rollback caveat |
| `deploy/preflight.sh:38-45` | **unchanged** (already requires `production`; the template for the check semantics) |
| `frontend/scripts/apk-teste.sh:131-134` | heredoc command `cd backend && FINCONTROL_SECRET_KEY=$CHAVE ${FERNET_ENV}\\ .venv/bin/uvicorn …` → add `FINCONTROL_ENV=dev` |
| `macos/Sources/main.swift:139-141` | `ambiente["FINCONTROL_ENV"] = ambiente["FINCONTROL_ENV"] ?? "dev"` (A4, low priority, can't be compile-checked) |
| `AGENTS.md` | note: dev needs explicit `FINCONTROL_ENV=dev`; TOTP in `config` as `totp_secret_enc` |
| `CHANGELOG.md` `## [Não lançado]` (`:8`) | `### Alterado`: desativar MFA exige senha; `FINCONTROL_ENV` obrigatório; `### Segurança`: TOTP cifrado em repouso, teto de login por IP, status opaco, erros de IA opacos, feed `.ics` com limite; rollback caveat (restore pre-deploy backup; old build would see MFA as off) |

---

## Shared Patterns

### Per-IP rate limit + shared 429
**Source:** `backend/app/auth.py:39` (`limiter = Limiter(key_func=get_remote_address)`), 429 handler `backend/app/main.py:38-58`.
**Apply to:** `calendario.feed` (new), `login` (de-globalized), `mfa_desativar` (unchanged).
Routes import the singleton (`from ..auth import limiter`, `ia.py:15`; `from .auth import … limiter`, `webauthn_routes.py:51-58`) and decorate with `@limiter.limit("N/minute")`; the function **must** take `request: Request`. Handler body (reuse, don't duplicate):
```python
return JSONResponse(status_code=429,
    content={"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."},
    headers={"Retry-After": str(espera)})
```
Tests: `limiter_ligado` fixture (`conftest.py:106`, resets counters entry+exit; `banco_limpo` re-enables on teardown — Pitfall 6).

### Fixed client message + server-side detail
**Source:** `routers/ia.py` new `_falha_ia`; logging convention `inicializacao.py:22` (`_log = logging.getLogger("uvicorn.error")`), `lembretes.py:213-214`.
**Apply to:** all 12 `ia.py` sites; the new 503 in `auth.login`.
Rule: `HTTPException(status, <constante>)`; detail via `_log.warning("…(%s)…", x)` lazy args; never secrets/prompts/headers/Fernet keys.

### Boot-time fail-closed config check
**Source:** `inicializacao.py:29-42,45-71` (collect → `RuntimeError`, variables named, never values); failure path `inicializar():115-117` (`segredos.descartar(); raise`).
**Apply to:** SEC-03 env check, SEC-04 backfill failure wrapper.

### Secret at rest (Fernet) in `config`
**Source:** `cripto.criptografar/descriptografar` (`cripto.py:38-46`), `*_enc` key convention (`routers/ia.py:164`).
**Apply to:** `totp_segredo.py`, `setup_user.py`, `auth.py` MFA handlers, `test_totp_cifrado.py`. `descriptografar` → `None` is NEVER "no MFA".

### Test-DB conventions
**Source:** `conftest.py` (`banco_limpo` autouse deletes all `config` rows and re-seeds only `senha_hash` → TOTP tests must set their own slot via `totp_segredo.gravar`; `cliente`, `autenticado`, `limiter_ligado`, `SENHA`). Random-order safe: no shared global state left behind; monkeypatch every module global (`db_mod.DATA_DIR/DB_PATH/MIGRATIONS_DIR`, `inicializacao._feito`, `segredos._cache`).

### 401 vs 403 on authenticated routes
**Source:** `auth.py:542-566` (`_exigir_fator_vigente` → 403) vs `api.ts:254-262` (401 ⇒ session expired ⇒ renew ⇒ `irParaLogin()`).
**Apply to:** `mfa_desativar` password failure — always 403.

---

## No Analog Found

| File / Aspect | Role | Data Flow | Reason |
|---------------|------|-----------|--------|
| SQL `CREATE TRIGGER … RAISE(ABORT)` in `024` | migration | DDL | No existing migration defines a trigger (`grep` of `migrations/*.sql`); follow RESEARCH's spiked SQL verbatim. Fallback if rejected (Open Question 3): marker row `INSERT OR IGNORE` + the same Python backfill. |
| `caplog` log-assertion in `test_ia_erros.py` | test | — | No test in `backend/tests/` uses `caplog`. Use `caplog.at_level(logging.WARNING, logger="uvicorn.error")` (RESEARCH, verified propagates under pytest). |
| HMAC-derived deterministic decoy credential id (`login/begin`) | controller | request-response | No existing decoy/enumeration-resistance code; build from `hmac`+`hashlib` per RESEARCH (spiked: real vs decoy `generate_authentication_options` JSON have identical key sets). |
| Copy-of-DB via `sqlite3.Connection.backup()` inside a test | test | batch | `test_contas_estrutura.py:49-113` migrates in place (no copy); the backup API precedent is production code `desktop.copiar_antes_de_migrar` (`desktop.py:96-112`, called at `:187`) — use RESEARCH recipe. |
| `TestClient(app, client=(ip, port))` multi-IP | test | request-response | No test currently simulates distinct client IPs; use RESEARCH-verified shape (XFF is ignored by the app). |

## Metadata

**Analog search scope:** `backend/app/**`, `backend/app/routers/**`, `backend/app/migrations/**`, `backend/tests/**`, `frontend/src/**`, `deploy/`, `README.md`, `CHANGELOG.md`, `AGENTS.md`, `macos/Sources/`, `frontend/scripts/`
**Files scanned:** ~45 read in whole or in cited ranges; all analog paths confirmed tracked via `git ls-files`
**Pattern extraction date:** 2026-12-20
