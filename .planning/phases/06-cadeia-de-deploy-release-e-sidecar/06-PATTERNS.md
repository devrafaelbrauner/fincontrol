# Phase 6: Cadeia de Deploy, Release e Sidecar - Pattern Map

**Mapped:** 2026-12-20
**Files analyzed:** 27 (novos + modificados)
**Analogs found:** 25 / 27 (os 2 sem analog direto: `dependabot.yml` e o teste estático de YAML; ambos têm analog parcial)

Todos os analogs abaixo são arquivos **rastreados** pelo git (verificado com `git ls-files`: `.github/workflows/*`, `deploy/*`, `scripts/versao.sh`, `frontend/scripts/*`, `frontend/src-tauri/Cargo.lock`, `backend/tests/test_versao.py`). Nenhum espelho gitignored (`.gsd/capabilities/...`) é citado.

Números de linha são do estado atual do repositório (HEAD + `.planning/state.json` não rastreado).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `deploy/preflight.sh` (M, SEC-05) | script de validação | request-response (lê `.env`, sai 0/1) | ele mesmo, bloco `validar()` l.27-65 (acumula `erros`) | exact (extensão) |
| `deploy/deploy.sh` (M, SEC-08) | script de deploy | batch | ele mesmo, l.59-61 | exact (1 linha) |
| `deploy/README.md` (M, SEC-05/08) | doc | — | ele mesmo (passos 4 e 9, l.45-70, l.125-135) | exact |
| `deploy/.env.example` (M, SEC-05) | config | — | ele mesmo, bloco "Backup" l.54-59 | exact |
| `.github/dependabot.yml` (N, SEC-09) | config de plataforma | — | **nenhum no repo**; forma dada em 06-RESEARCH "Code Examples"; estilo de comentário de `testes.yml` | partial |
| `.github/workflows/release.yml` (M, SEC-10/11/12) | CI/release | batch | ele mesmo (passos `Build (macOS)` l.158-169, `Build (Windows…)` l.171-181, smoke l.116-156) | exact |
| `.github/workflows/testes.yml` (M?, SEC-09 doc/locks) | CI | batch | ele mesmo, passo `Locks em dia…` l.35-53 | exact |
| `frontend/scripts/latest-json.mjs` (M, SEC-11) | utilitário Node CLI | transform | ele mesmo, l.48-81 | exact |
| `frontend/scripts/latest-json.test.mjs` (N, SEC-11) | teste (CLI via `spawnSync`) | file-I/O | `frontend/src/servidor.test.ts` (estilo vitest) + esqueleto em 06-RESEARCH | role-match |
| `scripts/versao.sh` (M, SEC-11) | script | transform | ele mesmo, `escrever()` l.43-98 + bloco de conferência l.103-148 | exact |
| `backend/tests/test_versao.py` (M, SEC-11) | teste | file-I/O | ele mesmo, `test_tauri_espelha_o_version` l.74-83 | exact |
| `frontend/src-tauri/Cargo.lock` (M, sincronizado por `versao.sh`) | lock | — | entrada `[[package]] name = "fincontrol"` l.1098-1099 (`version = "1.2.1"`) | exact |
| `backend/app/desktop.py` (M, SEC-12) | entry-point sidecar | event-driven (servidor) | `backend/app/android.py` l.114-155 (socket pré-ligado + `Server.run(sockets=[...])`) | exact |
| `backend/app/desktop_guard.py` (M, SEC-12) | middleware ASGI | request-response | ele mesmo, `prova_de` l.40-42 + `__call__` l.95-105 | exact |
| `backend/app/android.py` (M, só docstring l.9) | entry-point | — | ele mesmo | exact |
| `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt` (M, SEC-12) | service Kotlin | request-response | ele mesmo, `saudavel()` l.198-227 | exact |
| `frontend/src-tauri/src/sidecar.rs` (M, SEC-12) | service Rust | request-response | ele mesmo, `saudavel` l.572-603, `resposta_valida` l.607, `prova_valida` l.693, testes l.786-852 | exact |
| `backend/tests/test_desktop_guard.py` (M, SEC-12) | teste | request-response | ele mesmo, l.222-239 | exact |
| `backend/tests/test_desktop_boot.py` (M + novo teste porta ocupada) | teste de integração (processo real) | event-driven | ele mesmo, `Sidecar`, `test_stdin_invalido_sai_com_erro_rapido` | exact |
| `backend/tests/test_desktop_modo.py` (M, reescrever `FILHO_BOOT`) | teste (filho com gravadores) | event-driven | `FILHO_FALHA` em `test_android_boot.py` l.68-117 (classe `Servidor` falsa) | exact |
| `backend/tests/test_android_boot.py` (M, SEC-12) | teste | request-response | ele mesmo, l.185-190 | exact |
| `backend/tests/test_deploy_scripts.py` (N, SEC-05/08) | teste de shell | file-I/O + subprocess | `backend/tests/test_versao.py` (testa arquivos fora de `backend/` via `parents[2]`) + `test_desktop_boot.py` (subprocess) | role-match |
| `backend/tests/test_cadeia_release.py` (N, SEC-09/10/11) | teste estático de YAML | file-I/O | `backend/tests/test_versao.py` (RAIZ_REPO, asserções sobre texto/arquivo) | role-match |
| Verificação estática SEC-10 (dentro do `test_cadeia_release.py`) | teste/verificador | transform (varre árvore YAML) | Pattern 3 da 06-RESEARCH (protótipo rodado) | no analog in repo |
| `CHANGELOG.md` (M), `TAREFAS_PENDENTES.md` (M), `.planning/codebase/CONCERNS.md:162` (M) | docs | — | seção `## [Não lançado]` existente | exact |

## Pattern Assignments

### `deploy/preflight.sh` (script de validação, request-response) — SEC-05

**Analog:** o próprio `validar()` (l.27-65).

**Leitura de valores** (l.35): só do arquivo, nunca do ambiente; linha comentada não casa com `^`:
```bash
get() { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- || true; }
```

**Acumulação de erros** (l.37-58) — copiar o formato exato `FALTA:`/`AVISO:` em stderr, `erros=$((erros+1))`, saída 1 só ao fim (l.60-63):
```bash
local env secret fernet secure erros=0
...
if [ -z "$fernet" ]; then
	echo "   FALTA: FINCONTROL_FERNET_KEY (obrigatória em produção). Rode: $0 gen" >&2; erros=$((erros+1))
...
if [ "$erros" -gt 0 ]; then
	echo "==> $erros problema(s) — corrija antes do deploy." >&2
	exit 1
fi
```
Novo bloco: `pubkey="$(get FINCONTROL_BACKUP_PUBKEY)"`; ausente/vazia → `FALTA: FINCONTROL_BACKUP_PUBKEY ... Rode: $0 gen`; valor fora de `^age1[0-9a-z]+$` → erro (sem fixar tamanho: `age1pq1…` tem 1959 chars). Aspas: `get()` não as remove → ou `${pubkey//\"/}` ou documentar "sem aspas" (padrão dos demais segredos; escolha do planner).
**`gen`** (l.16-25): acrescentar ao fim as linhas orientando `age-keygen -o ~/.fincontrol-keys/backup.age` e copiar a linha `# public key:` para `FINCONTROL_BACKUP_PUBKEY=` (privada **fora** da VPS). Estilo do texto: `echo "   (...)"` indentado com 3 espaços, português.
**Convenções:** indentação por **TAB**, `set -euo pipefail`, `bash -n` + `shellcheck -S warning` limpos. `RAIZ` vem de `BASH_SOURCE` (l.13) → teste copia o script para `tmp/deploy/` e cria `tmp/backend/.env`.

---

### `deploy/deploy.sh` (SEC-08)

**Analog:** o próprio arquivo, l.59-61 (excerpt do `sed 35,75p`: l.57-61):
```bash
echo "==> Backend: venv + dependências"
cd "$RAIZ/backend"
[ -d .venv ] || como_app python3 -m venv .venv
como_app .venv/bin/pip install -q --upgrade pip
como_app .venv/bin/pip install -q -r requirements.txt     # ← l.61: trocar
```
Troca exata: `como_app .venv/bin/pip install -q --require-hashes -r requirements.lock` (sem `--no-deps`; o `--upgrade pip` anterior fica). Contexto: o `preflight.sh check` já roda em l.45 (`"$RAIZ/deploy/preflight.sh" check`) **antes** do `git pull` (l.47) — é por isso que o README/`.env.example` precisam mandar instalar a chave antes do primeiro deploy.

---

### `deploy/README.md` e `deploy/.env.example` (SEC-05/08)

**Analog:** o próprio texto.
- README passo 4 (l.53-70): `preflight.sh gen` → `nano .env` → `pip install -r requirements.txt` (**l.68**, trocar por `--require-hashes -r requirements.lock`) → `preflight.sh check` (l.70). Mover/duplicar a geração da chave `age` para este passo (hoje só aparece no passo 9, l.131: `#   FINCONTROL_BACKUP_PUBKEY=age1...   # obrigatória com remoto: gere com age-keygen`). Pré-requisitos (l.9) não listam `age`: acrescentar `apt install age`. Acrescentar "rodar `backup.sh` e restaurar numa pasta temporária (`age -d -i` + `sqlite3 … integrity_check`) antes do primeiro deploy".
- `.env.example` l.54-59 (bloco `# Backup (...)`): hoje só `# FINCONTROL_BACKUP_REMOTE=...` comentado. Adicionar `FINCONTROL_BACKUP_PUBKEY=age1…` **descomentado** com comentário em PT no mesmo estilo (`# Gere com: age-keygen -o ~/.fincontrol-keys/backup.age ...`).

---

### `.github/dependabot.yml` (config, novo) — SEC-09

**Analog:** nenhum Dependabot no repo. Forma validada no schema oficial (06-RESEARCH "Code Examples"): `version: 2`, 4 entradas `(github-actions,/)`, `(cargo,/frontend/src-tauri)`, `(npm,/frontend)`, `(pip,/backend)`, `schedule.interval: weekly`, `cooldown.default-days: 7` (opcional), 1 grupo `patterns: ["*"]` por ecossistema. **Estilo de comentário a copiar** (cabeçalhos explicativos em PT, como em `testes.yml` l.3-5 e l.35-38): comentar que `pip` lê `requirements*.txt` mas NÃO os `.lock`, então PR do Dependabot em pip exige regenerar os dois locks (`uv pip compile --universal --python-version 3.12 --generate-hashes`, ver `testes.yml:47`) e que ações são SHA-pinadas com `# vN` (formato a preservar, AGENTS.md:231).
**`ignore` recomendado (discrição do planner):** cargo `tauri-plugin-single-instance` (pin `=2.4.5`), pip `pydantic-core`/`cryptography` (Android wheels), actions `dtolnay/rust-toolchain` (comentário `# stable`, não é tag). Revalidar com `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml` se adicionar `ignore`.

---

### `.github/workflows/release.yml` (CI, batch) — SEC-10 / SEC-11 / SEC-12

**Analog:** ele mesmo.

**SEC-11 `--locked`** — três invocações, forma `tauri build … -- --locked`:
- l.169 (macOS): `run: npx tauri build --target ${{ matrix.target }} --bundles ${{ matrix.bundles }}` → acrescentar ` -- --locked`.
- l.179-181 (Windows, msi + fallback nsis):
```yaml
        run: |
          npx tauri build --target ${{ matrix.target }} --bundles msi \
            || npx tauri build --target ${{ matrix.target }} --bundles nsis
```
→ `-- --locked` nas **duas**.

**SEC-10 (nada a refatorar):** o padrão atual é o modelo — `TAURI_SIGNING_PRIVATE_KEY`/`_PASSWORD` só em `env:` de passo (l.161-168 e l.175-178), com o comentário-contrato em l.72-76 (`env` de workflow = só `RELEASES_REPO` l.23-24; jobs sem `env`). Não mover. Se mexer nos comentários, manter o texto "SÓ nos dois passos `tauri build`".

**SEC-11 gate:** `guarda` (l.28-56) já faz `ref_type==tag`, regex, base==VERSION e `bash scripts/versao.sh` (l.56); `build.needs: guarda` (l.59), `release.needs: build` (l.192). Nenhuma mudança de lógica; travar por teste estático (`test_cadeia_release.py`).

**SEC-12 smoke** (l.143-147) — padrão de prova atual, a atualizar para `"{porta}:{nonce}"` (`porta` vira `argv[4]`); manter cada `python -c` em **linha única** e `end=''` nas capturas (comentário l.143):
```bash
nonce=$(python -c "import secrets; print(secrets.token_hex(16), end='')")
curl -fs -H "X-FinControl-Nonce: $nonce" "http://127.0.0.1:$porta/api/health" > "$dados/prova"
python -c "import hashlib, hmac, json, sys; corpo = json.load(open(sys.argv[3])); esperado = hmac.new(sys.argv[1].encode(), sys.argv[2].encode(), hashlib.sha256).hexdigest(); sys.exit(0 if corpo == {'ok': True, 'prova': esperado} else 'a prova do /api/health não confere')" "$token" "$nonce" "$dados/prova"
```
Novo: `f'{sys.argv[4]}:{sys.argv[2]}'.encode()` + `... "$dados/prova" "$porta"`; e, logo depois, um passo `python -c` que tenta `bind(('127.0.0.1', porta))` com `SO_REUSEADDR` e **exige `OSError`**. Estilo de falha: `{ echo "..."; exit 1; }` (l.137,149,151). Atualizar também o comentário l.117 ("prova HMAC do nonce" → porta+nonce).
**Validação:** `actionlint .github/workflows/release.yml`.

---

### `.github/workflows/testes.yml` — SEC-09 (somente se documentar)
**Analog:** passo `Locks em dia com os requirements*.txt` (l.39-53). Já falha PR de pip com lock defasado (mensagem l.49 já explica o `uv pip compile`); não precisa mudar. Se o planner quiser, referenciar este passo no comentário do `dependabot.yml`. O job `backend` (l.20-73) roda `pytest tests` inteiro — é onde `test_deploy_scripts.py`/`test_cadeia_release.py` rodam sem alterar o workflow. Job `frontend` (l.100-101) roda `npx vitest run` — pega `scripts/latest-json.test.mjs` pelo include default (A4: **confirmar** rodando `npx vitest run scripts/`; `vite.config.ts` não tem bloco `test`; testes existentes ficam em `src/`).

---

### `frontend/scripts/latest-json.mjs` (utilitário Node CLI, transform) — SEC-11

**Analog:** ele mesmo, l.48-81.

Estado atual a corrigir (l.51-75):
```js
const temMsi = assets.some((f) => f.toLowerCase().endsWith(".msi"));

function plataforma(arquivo) {
  const nome = arquivo.toLowerCase();
  if (nome.endsWith(".app.tar.gz")) return nome.includes("aarch64") ? "darwin-aarch64" : null;
  if (nome.endsWith(".msi")) return "windows-x86_64";
  if (nome.endsWith("-setup.exe") && !temMsi) return "windows-x86_64";
  return null;
}

const plataformas = {};
for (const arquivo of assets) {
  const chave = plataforma(arquivo);
  if (!chave) continue;
  const sig = `${arquivo}.sig`;
  if (!todos.includes(sig)) {
    console.error(`AVISO: ${arquivo} sem assinatura (${sig}); a plataforma ${chave} ficou de fora.`);
    continue;
  }
  const nome = basename(arquivo);
  plataformas[chave] = {            // ← sobrescreve em silêncio (último vence)
    signature: readFileSync(sig, "utf8").trim(),
    url: `https://github.com/${repo}/releases/download/${tag}/${encodeURIComponent(nome)}`,
  };
}
```
**Padrão de erro a copiar** (l.78-80): `console.error(\`... — latest.json não publicado.\`); process.exit(1);` antes do `writeFileSync` (l.91). Mudança: ranquear candidatos **assinados** por plataforma (msi > nsis), log do descarte; dois assinados do mesmo tipo/plataforma → `console.error` citando a plataforma + `process.exit(1)` sem escrever `latest.json`; sem `.sig` continua só `AVISO:` + `continue` e **não** ocupa a plataforma. Manter mensagens em PT e o comentário-cabeçalho (l.1-16) atualizado com a regra ("plataforma repetida falha"). O script usa `process.argv`/`process.exit` no topo (não importável): testar como CLI.

---

### `frontend/scripts/latest-json.test.mjs` (teste CLI, file-I/O, novo) — SEC-11

**Analog:** `frontend/src/servidor.test.ts` para o cabeçalho de vitest (`import { afterEach, describe, expect, it, vi } from "vitest";`, descrições em PT). Esqueleto completo e fixtures em 06-RESEARCH "Teste do `latest-json`": `spawnSync(process.execPath, [SCRIPT, "--versao","1.2.1","--tag","v1.2.1","--repo","o/r","--dir",dir], {encoding:"utf8"})`, fixtures em `mkdtempSync(join(tmpdir(),"lj-"))` com `.sig` opcional; **não** colocar `latest.json` pré-existente no `--dir` (o `arquivos()` o listaria). Casos: ok mac+msi (exit 0, 2 plataformas); msi+nsis assinados → msi; nsis sozinho; dois `.msi` assinados → exit 1 e `latest.json` não escrito; dois `.app.tar.gz` aarch64 → exit 1; msi sem `.sig` + msi com `.sig` → exit 0; falta plataforma → exit 1.

---

### `scripts/versao.sh` + `backend/tests/test_versao.py` + `frontend/src-tauri/Cargo.lock` — SEC-11 (achado `--locked` × bump)

**Analog:** o próprio `versao.sh`; o `Cargo.toml` é o modelo de espelho (já tratado), `Cargo.lock` vira o 5º espelho.

**Escrita** — bloco do Cargo.toml (l.80-96) dentro do heredoc Python de `escrever()`; copiar a estrutura (existe? → regex → só grava se mudou → `print`):
```python
if os.path.exists(cargo_path):
    with open(cargo_path, encoding="utf-8") as f:
        bruto = f.read()
    novo, n = re.subn(r'^version = "[^"]*"', f'version = "{nova}"', bruto, count=1, flags=re.M)
    if n != 1:
        sys.exit("não achei version no Cargo.toml do Tauri")
    if novo != bruto:
        with open(cargo_path, "w", encoding="utf-8") as f:
            f.write(novo)
        print(f"  Tauri Cargo.toml  -> {nova}")
    else:
        print(f"  Tauri Cargo.toml  {nova}")
else:
    print("  Tauri Cargo.toml  (ausente, ignorado)")
```
Para o lock: regex ancorada na entrada `fincontrol` (**não** a primeira `version =` do arquivo): `r'(\[\[package\]\]\nname = "fincontrol"\nversion = ")[^"]*(")'` (l.1098-1099 do `Cargo.lock`: `name = "fincontrol"` / `version = "1.2.1"`). Passar `CARGO_LOCK="$RAIZ/frontend/src-tauri/Cargo.lock"` como 4º `sys.argv` nos **dois** heredocs (l.44 e l.108) e ao `printf` do modo conferência.

**Conferência** (l.130-138, imprime `Tauri Cargo    {VERDE|AMARELO}...`, `divergiu |= not ok`): replicar para `Cargo.lock` com rótulo próprio (`Tauri Cargo.lock`); `sys.exit(1 if divergiu else 0)` já propaga ao `guarda` do release.

**Teste** — copiar `test_tauri_espelha_o_version` (test_versao.py l.74-83):
```python
def test_tauri_espelha_o_version():
    """O bundle .app/.dmg carrega a versão do Cargo.toml, não do package.json."""
    if not CARGO_TOML.is_file():  # pragma: no cover - checkout sem o alvo Tauri
        pytest.skip("Cargo.toml do Tauri ausente")
    m = re.search(r'^version = "([^"]*)"', CARGO_TOML.read_text(encoding="utf-8"), flags=re.M)
    assert m, "version não encontrado no Cargo.toml do Tauri"
    assert m.group(1) == VERSAO, (
        f"src-tauri/Cargo.toml diz {m.group(1)!r} e VERSION diz {VERSAO!r} — "
        "rodar ./scripts/versao.sh sincronizar"
    )
```
→ `test_cargo_lock_espelha_o_version` com `CARGO_LOCK = RAIZ_REPO/"frontend"/"src-tauri"/"Cargo.lock"` e regex `r'name = "fincontrol"\nversion = "([^"]*)"'`. Constantes de caminho seguem o bloco l.25-31 (`RAIZ_REPO = Path(__file__).resolve().parents[2]`). Teste comportamental em árvore temporária (em `test_cadeia_release.py`, ver abaixo): copiar `scripts/versao.sh`, `VERSION`, `package.json`, `Cargo.toml`, `Cargo.lock`, `project.pbxproj` e conferir exit 1 com `Cargo.toml` divergente e que `versao.sh patch` atualiza o lock. **Estado atual:** `Cargo.lock` = 1.2.1; conferir que o `VERSION` real bate antes de ligar `--locked` (sincronizar no mesmo commit).

---

### `backend/app/desktop.py` (entry-point sidecar, event-driven) — SEC-12

**Analog:** `backend/app/android.py` l.114-155 (excerpt `sed 100,167p` l.18-20, 44-46, 51-56) — socket pré-ligado em thread + `Server.run(sockets=[sock])`:
```python
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    sock.bind((desktop.HOST, 0))
    ...
except BaseException:
    sock.close()
    raise
...
servidor = uvicorn.Server(uvicorn.Config(
    app, loop="asyncio", http="h11", ws="none", lifespan="on",
    access_log=False, log_level="warning", proxy_headers=False,
))
thread = threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, name="fincontrol-backend", daemon=True)
```
(No desktop **não** há thread: `Server.run` roda no thread principal, como hoje o `uvicorn.run`.)

**Pontos de mudança em `desktop.py`:**
- Constantes de saída (l.43-45): `SAIDA_ENTRADA_INVALIDA = 2`, `SAIDA_BACKUP_FALHOU = 3` → acrescentar `SAIDA_PORTA_OCUPADA = 4` com o mesmo comentário "(a casca só distingue zero de não zero)". `import socket` no topo (l.26-33 são imports alfabéticos; `PLC0415` só vale em `app/main.py`).
- Falha padronizada (l.155-157): usar `_falhar(f"porta {porta} indisponível: {type(e).__name__}", SAIDA_PORTA_OCUPADA)` — **nunca** imprimir token/segredo (AGENTS.md:195), no estilo de l.190: `_falhar(f"cópia do banco antes da migração falhou: {type(e).__name__}", SAIDA_BACKUP_FALHOU)`.
- Ponto de inserção do bind: logo após a validação de `segredos/porta/FINCONTROL_DATA` (l.164-170, bloco `try/except EntradaInvalida`), **antes** de `threading.Thread(... _vigiar_stdin ...)` (l.172) e de `inicializar()`.
- Servidor (l.192-202), hoje:
```python
import uvicorn
...
inicializar()
remover_segredos_do_ambiente()
# Sem proxy na frente: X-Forwarded-For/Proto de um cliente local não valem nada
# (furariam o rate limit por IP).
uvicorn.run(app, host=HOST, port=porta, workers=1, access_log=False, log_level="warning",
            proxy_headers=False)
```
→ `uvicorn.Server(uvicorn.Config(app, host=HOST, port=porta, workers=1, access_log=False, log_level="warning", proxy_headers=False)).run(sockets=[sock])`. Manter o comentário do proxy.
- `criar_socket(porta, *, windows=None, fabrica=socket.socket)` — código completo em 06-RESEARCH "Pattern 1": `SO_EXCLUSIVEADDRUSE` se `sys.platform == "win32"`, senão `SO_REUSEADDR`; `bind((HOST, porta))`; `except BaseException: sock.close(); raise`. Parâmetros `windows`/`fabrica` existem para testar o ramo Windows sem Windows.
- Docstring (l.15-18) ganha: "A porta é ligada aqui (bind exclusivo no Windows) e passada ao servidor; risco residual: janela entre o Rust escolher a porta e o bind (detectável pela prova amarrada à porta)."

---

### `backend/app/desktop_guard.py` (middleware ASGI) — SEC-12

**Analog:** ele mesmo.
- `prova_de` (l.40-42), hoje:
```python
def prova_de(token: str, nonce: str) -> str:
    """HMAC-SHA256(chave = token, mensagem = nonce), em hex minúsculo."""
    return hmac.new(token.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256).hexdigest()
```
→ `prova_de(token, nonce, porta)`; mensagem `f"{porta}:{nonce}"` (idêntica em Rust e Kotlin).
- `DesktopGuard.__init__` (l.75-84) já valida `porta` (l.78) e monta `self._host` (l.83): acrescentar `self._porta = porta`.
- Chamada (l.104): `{"ok": True, "prova": prova_de(self._token_str, nonce)}` → `prova_de(self._token_str, nonce, self._porta)`.
- Docstrings (l.16-18 e o texto do módulo): "HMAC-SHA256(token, `{porta}:{nonce}`)".
Nenhum plumbing novo: `main.py` já injeta `porta` (via `snap.porta_desktop`).

---

### `frontend/src-tauri/src/sidecar.rs` (service Rust, request-response) — SEC-12

**Analog:** ele mesmo. Mapa (linhas reais do arquivo):
- `saudavel(porta, token)` l.572-603: já tem `porta`; o final `status_ok && resposta_valida(corpo, token, &nonce)` (l.603) → passar `porta`.
- `resposta_valida(corpo, token, nonce)` l.607-616 → `resposta_valida(corpo, token, porta, nonce)`; interno `prova_valida(token, nonce, prova)` → incluir `porta`.
- `prova_valida` l.693-702, hoje:
```rust
fn prova_valida(token: &str, nonce: &str, prova: &str) -> bool {
    let Some(recebida) = de_hex(prova) else { return false; };
    let Ok(mut mac) = Hmac::<Sha256>::new_from_slice(token.as_bytes()) else { return false; };
    mac.update(nonce.as_bytes());
    mac.verify_slice(&recebida).is_ok()
}
```
→ `prova_valida(token, porta, nonce, prova)` com `mac.update(format!("{porta}:{nonce}").as_bytes());` (mantém `verify_slice`, tempo constante). Doc-comments l.25-27, l.147-148 e cabeçalho do módulo: "HMAC-SHA256(token, `{porta}:{nonce}`)".
- Testes (módulo `testes`, constantes l.786-792; `prova_confere_com_hmac_do_python` ~l.832, `prova_errada_e_recusada` ~l.840): trocar `PROVA` pelos vetores novos; copiar o formato da constante atual:
```rust
const TOKEN: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
const NONCE: &str = "00112233445566778899aabbccddeeff";
// hmac.new(TOKEN.encode(), NONCE.encode(), "sha256").hexdigest() no Python.
const PROVA: &str = "030ffc11ec49be148af4e692ad06ac01633f5fcae141bab99873e78ab06db975";
```
Novos (porta 52431): `PROVA = "be025e558651c4f9c94463ee9b219f1a056f6756fbd65d32889c8af80dfb9a5e"`; `PROVA_ANTIGA = "030ffc11…db975"` deve ser **recusada**; testar também porta errada (ex. 49152 → `4bbac0bd21431d4f54a173f628c3028b96e5ecc6505d3059cb73ae97ad703ed4`, 1 → `3e864450…b229`, 65535 → `d4e61ec0…a7f9`). Estrutura dos asserts de recusa: `assert!(!prova_valida(TOKEN, NONCE, &trocada))`, uppercase, truncada, vazia, nonce errado, token errado (l.840-852).
- Retry: perder a corrida do bind → Python sai 4 → `Vigia::Saiu` → `Falha::Tentativa` (l.~378-380 / `ciclo`, `MAX_REINICIOS=3`) com porta/token novos — **sem mudança** em Rust além da prova. `porta_livre()` (l.564-567) permanece (risco residual documentado).
- `cargo` não existe localmente: rodar só no CI `windows-latest` (`testes.yml:135` `cargo test --locked`); vetores já conferidos por Python+openssl.

---

### `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt` — SEC-12

**Analog:** ele mesmo, `saudavel(porta)` l.198-227; única linha de lógica (l.220):
```kotlin
val mac = Mac.getInstance("HmacSHA256")
mac.init(SecretKeySpec(token.toByteArray(Charsets.UTF_8), "HmacSHA256"))
val esperada = hex(mac.doFinal(nonce.toByteArray(Charsets.UTF_8)))      // ← l.220
return MessageDigest.isEqual(corpo.optString("prova", "").toByteArray(Charsets.UTF_8), esperada.toByteArray(Charsets.UTF_8))
```
→ `mac.doFinal("$porta:$nonce".toByteArray(Charsets.UTF_8))`. KDoc l.198 e cabeçalho l.35-36 ("prova HMAC do nonce") atualizados. Mantém `MessageDigest.isEqual` (tempo constante) e o `// nosemgrep` de l.201. Sem harness JVM: marcar `checkpoint:human-verify` (APK `local` abre e fica `pronto`; regerar com `apk-local.sh`).
`backend/app/android.py` l.9: só docstring ("HMAC do nonce" → "HMAC de `{porta}:{nonce}`"); lógica do socket **não muda** (já usa `Server.run(sockets=[sock])`, sem `SO_REUSEADDR`, POSIX).

---

### `backend/tests/test_desktop_guard.py` — SEC-12

**Analog:** ele mesmo (l.222-239).
```python
def test_health_com_nonce_devolve_a_prova_hmac(cliente):
    nonce = secrets.token_hex(16)
    r = cliente.get("/api/health", headers={"X-FinControl-Nonce": nonce, "Origin": "tauri://localhost"})
    assert r.status_code == 200
    esperado = hmac.new(TOKEN.encode(), nonce.encode(), hashlib.sha256).hexdigest()   # ← muda
    assert r.json() == {"ok": True, "prova": esperado}
    assert TOKEN not in r.text
```
→ `hmac.new(TOKEN.encode(), f"{PORTA}:{nonce}".encode(), ...)`. `PORTA = 48123` (l.~25), `_cliente(token, porta, dev)` (l.~46) parametriza a porta → novo teste "mesma prova não vale em outra porta" usando `_cliente(porta=...)` e `test_prova_muda_com_o_nonce_e_com_o_token` ganha o 4º caso (porta). Adicionar teste de **vetor fixo** (`from app.desktop_guard import prova_de`; `TOKEN_FIXO`/`NONCE_FIXO`/porta 52431 → `be025e55…`; 49152/1/65535) e que o vetor antigo (`030ffc11…`) ≠ resposta nova. Atualizar docstring do módulo (l.4-5).

### `backend/tests/test_desktop_boot.py` e `test_android_boot.py` — SEC-12

**Analog:** eles mesmos.
- `test_health_prova_o_token_sem_entrega_lo` (boot l.163-168): `esperado = hmac.new(no_ar.segredos["token"].encode(), nonce.encode(), ...)` → `f"{no_ar.porta}:{nonce}".encode()`.
- `test_health_prova_o_token_da_casca` (android l.185-190): `no_ar["token"]`, nonce → `f"{no_ar['porta']}:{nonce}"`.
- **Novo** `test_porta_ocupada_sai_com_codigo_4` em `test_desktop_boot.py`: padrão de `test_stdin_invalido_sai_com_erro_rapido` (l.~200-222): criar `Sidecar(tmp_path/"app-data", _linha(segredos), porta=<porta já ligada por um socket do teste>)`, `s.proc.wait(timeout=15)`, `assert s.proc.returncode == 4`, `"fincontrol-backend:" in s.texto_saida()`, nenhum valor de `segredos` na saída, `not (tmp_path/"app-data"/"fincontrol.db").exists()`; `finally: s.encerrar()`. O socket ocupante do teste deve fazer `bind` **e `listen()`** (sem isso o 2º bind pode não falhar com EADDRINUSE no macOS/Linux) e ficar aberto até o fim do teste.
- Helpers reutilizáveis: `_porta_livre()` (l.~42), `pedir()` (l.~48-57), `_segredos()`, `_linha()`, `class Sidecar(data, linha, porta=None)`.

### `backend/tests/test_desktop_modo.py` — SEC-12 (reescrever `FILHO_BOOT`)

**Analog:** `FILHO_FALHA` em `test_android_boot.py` l.68-117 (substitui `uvicorn.Server` por classe falsa cujo `run(self, sockets)` grava `sockets[0].getsockname()`); `_filho` (l.125-158) é o runner (importado em `test_desktop_modo.py` l.25: `from tests.test_android_boot import _filho`). Padrão atual a trocar (`test_desktop_modo.py` ~l.239-285):
```python
def run_gravado(app, **kw):
    rec["ordem"].append("uvicorn.run")
    rec["no_run"] = segredos_no_ambiente()
    rec["kw"] = kw
...
uvicorn.run = run_gravado
```
→ gravar `uvicorn.Server.run`:
```python
real_run = uvicorn.Server.run
def run_gravado(self, sockets=None):
    rec["ordem"].append("Server.run")
    rec["no_run"] = segredos_no_ambiente()
    rec["kw"] = {"proxy_headers": self.config.proxy_headers, "host": self.config.host,
                 "port": self.config.port, "workers": self.config.workers,
                 "bind": list(sockets[0].getsockname())}
uvicorn.Server.run = run_gravado
```
Asserts: `rec["ordem"] == ["inicializar", "Server.run"]`; `no_init == sorted(desktop.SEGREDOS_ENV)`; `no_run == []`; `proxy_headers is False`; `host == "127.0.0.1"`; `port == porta`; `workers == 1`; `bind == ["127.0.0.1", porta]`; `banco is True`. Novos testes unitários em processo para `criar_socket`: bind real em `127.0.0.1:<porta>` + 2º bind falha (`pytest.raises(OSError)` com `SO_REUSEADDR`, enquanto o 1º está ligado e com `listen`); `criar_socket(porta, windows=True, fabrica=Falso)` seta `SO_EXCLUSIVEADDRUSE` e **não** `SO_REUSEADDR`; `windows=False` o inverso (`Falso` registra `setsockopt`; `socket.SO_EXCLUSIVEADDRUSE` só existe no Windows → usar `getattr(socket, "SO_EXCLUSIVEADDRUSE", 0x...)`/constante patchada com `monkeypatch.setattr(socket, "SO_EXCLUSIVEADDRUSE", -5, raising=False)`).

---

### `backend/tests/test_deploy_scripts.py` (teste de shell, novo) — SEC-05 / SEC-08

**Analog:** `test_versao.py` (cabeçalho: docstring em PT, `RAIZ_REPO = Path(__file__).resolve().parents[2]`, constantes de caminho; roda "sem rede e sem build") + `test_desktop_boot.py` (`subprocess.Popen`/`env` limpo, `pytest.skip`/`fail`).
Esqueleto:
```python
RAIZ_REPO = Path(__file__).resolve().parents[2]
PREFLIGHT = RAIZ_REPO / "deploy" / "preflight.sh"
DEPLOY = RAIZ_REPO / "deploy" / "deploy.sh"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="sem bash")

def _arvore(tmp_path, env_texto):          # RAIZ vem de BASH_SOURCE → copiar o script
    (tmp_path/"deploy").mkdir(); shutil.copy(PREFLIGHT, tmp_path/"deploy"/"preflight.sh")
    (tmp_path/"backend").mkdir(); (tmp_path/"backend"/".env").write_text(env_texto)
    return tmp_path/"deploy"/"preflight.sh"
```
Casos (06-RESEARCH tabela): sem `FINCONTROL_BACKUP_PUBKEY` → exit 1 e stderr contém o nome; vazia → 1; `notakey` → 1; linha comentada `# FINCONTROL_BACKUP_PUBKEY=age1…` → 1; chave `age1`+58 e `age1pq1`+longa → 0 (demais campos válidos: `FINCONTROL_ENV=production`, `SECRET_KEY` ≥32, Fernet de `Fernet.generate_key()`; pôr `Path(sys.executable).parent` na frente do `PATH` — Pitfall 5); `gen` exit 0 e imprime `age-keygen` (precisa `openssl`: `skipif`); `bash -n` em `deploy/*.sh` e `scripts/versao.sh` (parametrizado); estático: a linha de `pip install` em `deploy.sh` contém `--require-hashes` e `requirements.lock` e **não** `requirements.txt`. Ambiente do subprocess limpo de `FINCONTROL_*` (mesmo `env = {k: v ... if not k.startswith("FINCONTROL_")}` de `test_desktop_boot.py` l.~67).

### `backend/tests/test_cadeia_release.py` (teste estático de YAML, novo) — SEC-09 / SEC-10 / SEC-11

**Analog:** `test_versao.py` (leitura de arquivos do repo + mensagens de falha em PT com o comando de correção). Usar `yaml.safe_load` (PyYAML 6.0.4 já no lock; Pitfall 4: chave `on` vira `True`; só acessar `jobs`/`env`).
- **dependabot:** exatamente os 4 pares `(github-actions,/)`, `(cargo,/frontend/src-tauri)`, `(npm,/frontend)`, `(pip,/backend)`; `schedule.interval == "weekly"`; 1 grupo por entrada.
- **SEC-10 (trava, sem analog — usar Pattern 3 da 06-RESEARCH):** `varrer(no, caminho)` gera caminhos de qualquer chave/string contendo `TAURI_SIGNING`; aceito apenas `("jobs", j, "steps", i, "env", CHAVE)` em passo cujo `run` contém `tauri build`; falha em `env` de workflow/job, em `jobs.release`, em passo `pip install`/`pyinstaller`; `toJSON(secrets)`/`secrets: inherit` ausentes; o teste **não pode passar no vácuo**: afirma que existem o passo com `pip install -r backend/requirements-desktop.txt`+`pyinstaller`, o passo do smoke e ≥2 passos `tauri build` com a chave. Mutantes (texto sintético: chave em `env` de job / de workflow / em passo `pip install`) → o verificador reprova (função pura `violacoes(wf: dict) -> list`).
- **SEC-11:** todo `tauri build` em `run` tem ` -- --locked` (macOS + msi + nsis); `build.needs` contém `guarda`, `release.needs` contém `build`; passo de `guarda` contém `scripts/versao.sh`. Comportamental: árvore temporária (copiar `scripts/versao.sh`, `VERSION`, `frontend/package.json`, `Cargo.toml`, `Cargo.lock`, `project.pbxproj`) com `Cargo.toml` divergente → `bash scripts/versao.sh` exit 1; `versao.sh patch` atualiza `Cargo.toml` **e** `Cargo.lock`.
- Caminho do repo: `RAIZ_REPO = Path(__file__).resolve().parents[2]`; skip se `bash` ausente nos testes comportamentais.

---

## Shared Patterns

### Mensagem canônica da prova (cross-cutting, SEC-12)
**Fonte única:** `HMAC-SHA256(chave = token, msg = "{porta}:{nonce}")`, hex minúsculo, em quatro verificadores/geradores — manter literalmente idênticos:
| Lugar | Arquivo | Trecho |
|---|---|---|
| gerador | `backend/app/desktop_guard.py:40-42,104` | `prova_de(token, nonce, porta)` |
| verificador Rust | `frontend/src-tauri/src/sidecar.rs:693-702` | `format!("{porta}:{nonce}")` |
| verificador Kotlin | `RuntimeBackend.kt:220` | `"$porta:$nonce"` |
| verificador CI | `release.yml:147` | `f'{sys.argv[4]}:{sys.argv[2]}'` |
**Vetores fixos** (TOKEN `0123…cdef` ×4, NONCE `00112233445566778899aabbccddeeff`): 52431→`be025e558651c4f9c94463ee9b219f1a056f6756fbd65d32889c8af80dfb9a5e`; 49152→`4bbac0bd21431d4f54a173f628c3028b96e5ecc6505d3059cb73ae97ad703ed4`; 1→`3e864450df0350042ddc96ace6ee02affc68b32ecadb3ca37d236bd618c8b229`; 65535→`d4e61ec05120ddda6212567110d982866fc40089df6e99ac338e932a8b25a7f9`; protocolo antigo (deve ser recusado)→`030ffc11ec49be148af4e692ad06ac01633f5fcae141bab99873e78ab06db975`. Usar em `test_desktop_guard.py` (pytest) e `sidecar.rs` (cargo); citar em comentário no Kotlin.

### Mensagens e estilo (todas as áreas)
- Texto de usuário, erros, docs e nomes em **português**; `snake_case` em Python; shell com **TAB**; falhas no estilo `FALTA:`/`ERRO:`/`AVISO:` (shell) e `_falhar("...", CODIGO)` (Python) — nunca com valores de segredo.
- Segredos só pelo stdin do sidecar; teste de boot assevera ausência em saída/`os.environ`/arquivos (AGENTS.md:195; ver `test_segredos_fora_da_saida_e_do_app_data`, `test_desktop_boot.py`) — o novo caminho de erro de bind precisa continuar passando por esse padrão.
- Ações do GitHub **fixadas por SHA + `# vN`** — não alterar ao editar `release.yml`/`testes.yml`.
- Locks nunca editados à mão (`uv pip compile --universal --python-version 3.12 --generate-hashes`, `testes.yml:39-53`); `Cargo.lock` só muda via `versao.sh` (nesta fase) ou `cargo`.
- Ruff `E4,E7,E9,F` (+`PLC0415` só em `app/main.py`): imports no topo dos novos testes; `import socket`/`sys` livres em `desktop.py`.
- `CHANGELOG.md` à mão sob `## [Não lançado]`: entradas para preflight exigindo chave (disruptivo: "instale `age` e defina `FINCONTROL_BACKUP_PUBKEY` antes do próximo `deploy.sh`"), deploy com hashes, `--locked`, handshake do sidecar (APK `local` precisa ser regerado). `TAREFAS_PENDENTES.md`: `min-release-age` do npm 10 ignorado + "PR do Dependabot em pip exige regenerar os locks". `.planning/codebase/CONCERNS.md:162` (SO_REUSEADDR/health) marcar mitigado.

### Verificação por requisito (comandos rápidos, escopo mínimo)
- `bash -n deploy/*.sh scripts/versao.sh`; `shellcheck -S warning deploy/preflight.sh scripts/versao.sh`
- `actionlint .github/workflows/release.yml`
- `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/test_deploy_scripts.py tests/test_cadeia_release.py tests/test_versao.py tests/test_desktop_guard.py tests/test_desktop_modo.py tests/test_desktop_boot.py tests/test_android_boot.py -q -p no:randomly`
- `cd frontend && npx vitest run scripts/latest-json.test.mjs`
- Rust: só no CI `windows-latest` (`cargo test --locked`); Kotlin/Windows real: checkpoint humano / smoke do release em tag `-rc`.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `.github/dependabot.yml` | config de plataforma | — | Repo não tem Dependabot; usar o YAML validado de 06-RESEARCH e o estilo de comentário de `testes.yml` |
| Verificador estático SEC-10 (dentro de `test_cadeia_release.py`) | teste de estrutura YAML | transform | Nenhum teste existente lê workflows; usar o protótipo (Pattern 3, 06-RESEARCH), que passou no `release.yml` real e reprovou o mutante |

## Metadata

**Analog search scope:** `deploy/`, `scripts/`, `.github/workflows/`, `frontend/scripts/`, `frontend/src-tauri/` (`Cargo.lock`, `src/sidecar.rs`), `frontend/android/app/src/local/`, `backend/app/{desktop,desktop_guard,android}.py`, `backend/tests/{test_versao,test_desktop_*,test_android_boot}.py`, `frontend/src/*.test.ts`
**Files scanned:** ~30 (lidos integralmente ou por faixa; `sidecar.rs` e `test_desktop_boot.py` por faixas)
**Pattern extraction date:** 2026-12-20
