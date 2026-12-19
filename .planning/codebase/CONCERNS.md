---
last_mapped_commit: 9c04179dffdd19539049f70090b822c8372a433e
last_mapped_at: 2026-12-19
---
# Codebase Concerns

**Analysis Date:** 2026-12-19

Contexto: app pessoal de finanças (single-user), versão `1.2.1` (`VERSION`), backend FastAPI + SQLite (`backend/app/`), frontend React/Vite (`frontend/src/`), casca desktop Tauri 2 (`frontend/src-tauri/`), Capacitor Android/iOS (`frontend/android/`, `frontend/ios/`), deploy em VPS (`deploy/`). O mesmo backend roda em três modos: VPS (`FINCONTROL_ENV=production`), desktop (`FINCONTROL_MODO=desktop`, sidecar PyInstaller) e Android local (`FINCONTROL_MODO=android`, Chaquopy). Quase todo item abaixo precisa ser lido contra esses três modos.

Itens "Pendentes conhecidos" repetem o que já está registrado em `MELHORIAS.md` / `TAREFAS_PENDENTES.md`; foram conferidos contra o código quando possível. Itens marcados **[NOVO]** são observações desta análise que não constam nesses arquivos.

## Tech Debt

**Efeitos colaterais no import de `app.main` (migrate + validação de ambiente):**
- Issue: `backend/app/main.py` chama `_validar_ambiente()`, `migrate()` e `_avisar_se_sem_conta()` no nível do módulo. Ler segredos e abrir o banco acontece no `import`, não em `lifespan`. `app/desktop.py`, `app/android.py` e `backend/tests/conftest.py` dependem de ordem exata (setar `os.environ` → importar `app.main` → apagar segredos). `cripto.py` e `desktop_guard.py` também resolvem segredos no import.
- Files: `backend/app/main.py`, `backend/app/desktop.py`, `backend/app/android.py`, `backend/app/cripto.py`, `backend/tests/conftest.py`, `backend/tests/test_desktop_modo.py`
- Impact: um import indevido (ex.: tooling, `from app.main import app` num REPL) migra o banco real; a ordem é protegida por `inspect.getsource` em `test_desktop_modo.py` (teste frágil que lê texto do fonte).
- Fix approach: mover `migrate()` e validações para `lifespan` (ou uma função `criar_app()`), mantendo `desktop.py` chamando-a explicitamente; trocar o teste por `getsource` por teste de comportamento.

**Quatro caminhos de execução do mesmo backend sem harness comum:**
- Issue: `FINCONTROL_MODO` (`desktop`/`android`) é lido em `backend/app/auth.py` (`MODO_DESKTOP`), `backend/app/desktop_guard.py` (`modo_android()`), `backend/app/main.py`, `backend/app/routers/anexos.py`. `MODO_DESKTOP` é verdadeiro também no Android, então o nome engana (comentário em `auth.py` linhas ~20-22).
- Files: `backend/app/auth.py`, `backend/app/desktop_guard.py`, `backend/app/main.py`, `backend/app/routers/anexos.py`, `backend/app/android.py`
- Impact: lógica nova com `if MODO_DESKTOP` pode quebrar o Android sem aparecer na CI (Chaquopy/Android não roda na CI; só `test_android_boot.py` em Python host).
- Fix approach: renomear para `MODO_EMBUTIDO` ou expor `modo()` enum; adicionar testes parametrizados por modo.

**SQL montado com f-string para `UPDATE ... SET {sets}` em 10 routers:**
- Issue: PATCH de `categorias`, `contas_bancarias`, `contas_fixas`, `metas`, `metas_itens`, `regras`, `transferencias`, `variaveis`, `lote` montam o nome das colunas a partir das chaves de `*Patch` e dependem do Pydantic descartar chaves extras. Só `compromissos` usa allowlist explícita (`COLUNAS_EDITAVEIS`). Os 26 comentários `# nosemgrep` em `backend/app/` mascaram o aviso do semgrep para essas linhas.
- Files: `backend/app/routers/categorias.py:68`, `backend/app/routers/contas_bancarias.py:478`, `backend/app/routers/contas_fixas.py:74`, `backend/app/routers/metas.py:107,165`, `backend/app/routers/regras.py:114`, `backend/app/routers/transferencias.py:170`, `backend/app/routers/variaveis.py:277`, `backend/app/routers/lote.py:179`, `backend/app/util.py:183`
- Impact: um `model_config = ConfigDict(extra="allow")` futuro viraria injeção de nome de coluna e o `nosemgrep` esconderia o alerta.
- Fix approach: usar `COLUNAS_EDITAVEIS` (como `backend/app/routers/compromissos.py`) em todos, ou um helper único `montar_update(tabela, campos, permitidas)` em `backend/app/util.py`; teste com chave injetada.

**Repetição do padrão If-Match / versão de linha:**
- Issue: `conferir_versao` e `TABELAS_VERSIONADAS` (`backend/app/util.py`) são chamados à mão em cada PATCH/DELETE; o UPDATE com `versao = versao + 1` é replicado em cada router.
- Files: `backend/app/util.py`, `backend/app/routers/*.py`
- Impact: um router novo que esquece `conferir_versao` perde a proteção de conflito silenciosamente (`test_concorrencia.py` cobre só as tabelas listadas).
- Fix approach: helper que combine conferência + UPDATE; teste que varre `app.routes` e exige `If-Match` em toda rota mutável de tabela versionada.

**Arquivos grandes de UI sem decomposição:**
- Files: `frontend/src/pages/Recursos.tsx` (776 linhas), `frontend/src/pages/Importar.tsx` (774), `frontend/src/pages/Compromissos.tsx` (513), `frontend/src/api.ts` (493), `frontend/src/pages/Analises.tsx` (477), `frontend/src/pages/Config.tsx` (467), `frontend/src/pages/Login.tsx` (443)
- Impact: `useState` em excesso por página (Recursos 31, Metas 25, Compromissos 25, Config 23, Importar 22), difícil de testar; só `Login.tsx` tem teste de página (`frontend/src/pages/Login.test.tsx`).
- Fix approach: extrair hooks/componentes por seção ao tocar nessas telas.

**Sem lint nem formatter no repo:**
- Issue: nenhum `eslint.config.*`, `.prettierrc*`, `ruff`/`pyproject.toml` em `frontend/` ou `backend/`. Só `tsc --noEmit` (strict, `noUnusedLocals`) e semgrep (`.github/workflows/security.yml`).
- Impact: convenções (aspas, imports, ordem) só por hábito; `noqa: S603/S606` em `backend/app/routers/anexos.py` referenciam ruff/bandit que não rodam.
- Fix approach: adicionar `ruff` (backend) e ESLint/biome (frontend) na CI `testes.yml`.

**Imports duplicados em `main.py`:**
- Issue: `from fastapi.responses import JSONResponse` é importado dentro de cada handler (`_limite_excedido`, `_conflito`), além do `FileResponse` do topo.
- Files: `backend/app/main.py`
- Fix approach: um import no topo.

**Docs de planejamento defasadas em relação ao git:**
- Issue: `TAREFAS_PENDENTES.md` (seção "onda 3") ainda lista os PRs #99–#104 como abertos e "Nenhum foi mesclado", mas `git log` mostra os commits de #99, #100, #101, #102, #103 e #104 na `main` (ex.: `e800ac2`, `bc8a3ca`, `63534b1`, `46967c6`, `9991d4e`, `f91d2db`). `pipeline/STATE.json` fala em "WIP … uncommitted em revisao-pos-1.2.1" e `pipeline/gates.json` está `configured=false`. `PLANO.md` descreve a arquitetura v2 de julho de 2026 (PWA only).
- Files: `TAREFAS_PENDENTES.md`, `MELHORIAS.md`, `pipeline/STATE.json`, `pipeline/gates.json`, `PLANO.md`
- Impact: fase de planejamento pode re-trabalhar o que já está mesclado ou ignorar o que ainda está aberto (#96, #97, #92 seguem drafts não presentes no código).
- Fix approach: reconciliar checkboxes com `git log` antes de planejar; arquivar `pipeline/` se não for mais usado.

**App AppKit legado mantido sem uso:**
- Files: `macos/` (`macos/Sources/main.swift`, `macos/project.yml`, `macos/README.md`)
- Impact: código obsoleto ("rollback only", README próprio); manutenção zero, mas ruído e risco de confusão com a casca Tauri.
- Fix approach: remover quando o desktop Tauri tiver release distribuível validada.

## Known Bugs

**Conta fixa criada hoje aparece em meses passados e "atrasada" no mesmo dia:**
- Symptoms: conta fixa nova entra em mai–set nas Análises e fica "atrasado" no dia da criação.
- Files: `backend/app/routers/analises.py`, `backend/app/routers/contas_fixas.py`, `backend/app/lembretes.py`
- Trigger: criar uma conta fixa com vencimento anterior a hoje.
- Workaround: nenhum; decisão de produto pendente (`MELHORIAS.md`, "Achados antigos vistos na matriz visual da r11").

**Fila offline com IDs colidindo entre abas:**
- Symptoms: duas abas enfileirando ao mesmo tempo podem calcular o mesmo `id` e uma sobrescreve a outra.
- Files: `frontend/src/offline/fila.ts` (`proximoId()` lê a loja inteira e soma 1; `enfileirar` grava fora de transação única)
- Trigger: duas escritas offline concorrentes (PWA com múltiplas abas).
- Workaround: nenhum. Fix: `autoIncrement` na loja IndexedDB (`frontend/src/offline/banco.ts`) ou id com `crypto.randomUUID()`.

**Itens `permanente` da fila (400/422/429) ficam presos e invisíveis:**
- Symptoms: escrita inválida fica no IndexedDB para sempre; a `OfflineBar` só lista conflitos. 429 também vira `permanente` (não retenta).
- Files: `frontend/src/offline/fila.ts`, `frontend/src/offline/sincronizador.ts`, `frontend/src/components/OfflineBar.tsx`
- Fix approach: listar `permanente` na barra com "Descartar"; tratar 429 como `erro` (retentável) respeitando `Retry-After`.

**Validação de formulário em inglês e outros acabamentos de UI:**
- Symptoms: balões do navegador em inglês (cadastro, Prazo da meta); percentuais com ponto ("327.5%"); diálogo "Adicionar transação" cortado em 1280x800; FAB cobre barra "Sem categoria"; Tab passa por "Esqueci a senha" antes da senha.
- Files: `frontend/src/pages/Login.tsx`, `frontend/src/pages/Metas.tsx`, `frontend/src/components/AddTransacaoModal.tsx`, `frontend/src/components/graficos.tsx`, `frontend/src/app.css`
- Fix approach: `noValidate` + validação própria em PT-BR; formatador único de percentual (`frontend/src/components/graficos.tsx`).

**Texto da visão geral com zero:**
- Symptoms: "Você recebeu R$ 0,00… fecha o mês com economia" sem sentido.
- Files: `frontend/src/pages/Dashboard.tsx`, `backend/app/routers/dashboard.py`

**Lacunas reconhecidas no desfazer de sessão (UX):**
- Symptoms: depois do bloqueio de resume na tela de MFA, o desbloqueio volta ao Login e perde o passo do QR; login por passkey no nativo recarrega sem a marca de login e cai no bloqueio.
- Files: `frontend/src/App.tsx:107`, `frontend/src/bloqueio.ts`, `frontend/src/main.tsx`

## Security Considerations

**Dados financeiros e TOTP em claro no SQLite e nos backups locais:**
- Risk: `senha_hash`, `totp_secret`, `ics_feed_token`, saldos, lançamentos e `uploads/` ficam sem cifra em repouso (`backend/data/`, `app_data_dir` no desktop, `files/fincontrol/` no Android). O backup local de `deploy/backup.sh` é em claro quando `FINCONTROL_BACKUP_PUBKEY` não está definida. O `totp_secret` é gravado em texto em `config` (`backend/app/auth.py`).
- Files: `backend/app/auth.py`, `backend/app/db.py`, `deploy/backup.sh`, `backend/app/routers/anexos.py`
- Current mitigation: offsite só cifrado (`age`, exit 1 sem chave); `systemd` com `ProtectSystem=strict` (`deploy/fincontrol.service`); senha mínima de 12 com Argon2 (`backend/app/auth.py`).
- Recommendations: decidir FileVault/BitLocker × SQLCipher; cifrar `totp_secret` com a chave Fernet (como `openrouter_api_key_enc`); tornar `FINCONTROL_BACKUP_PUBKEY` obrigatória no `deploy/preflight.sh`.

**`SECRET_KEY` fixa em dev e Fernet derivada dela:**
- Risk: `SECRET_KEY_DEFAULT = "dev-insecure-troque-em-producao"` (`backend/app/auth.py`) é público; `backend/app/cripto.py` deriva a chave Fernet do `FINCONTROL_SECRET_KEY` quando `FINCONTROL_FERNET_KEY` não existe (acopla rotação). `cripto.py` lê `os.environ["FINCONTROL_SECRET_KEY"]` com o mesmo default.
- Files: `backend/app/auth.py`, `backend/app/cripto.py`, `backend/app/main.py` (`_validar_ambiente`)
- Current mitigation: em `IS_PROD` e no modo desktop/android o app recusa subir com default, chave < 32 ou sem Fernet.
- Recommendations: `FINCONTROL_ENV` ausente = "dev" é o padrão: um deploy sem `FINCONTROL_ENV=production` sobe inseguro com apenas um aviso de log. Considerar inverter o padrão (exigir `FINCONTROL_ENV=dev` explícito) ou checar também `deploy/preflight.sh` no `ExecStartPre` de `deploy/fincontrol.service`.

**Teto global de login `30/minute` com chave única (lockout do dono):**
- Risk: `@limiter.limit("30/minute", key_func=lambda *_: "login")` em `backend/app/auth.py` — um atacante esgota a cota e tranca o dono do próprio app. Decisão consciente (`docs/runs/onda-1-2026-12/DECISIONS.md` #6).
- Files: `backend/app/auth.py`
- Recommendations: reavaliar teto por IP + global separado; passkey (`/api/auth/webauthn/login/*`) fica fora do teto global e serve de caminho alternativo.

**`mfa_desativar` aceita só um TOTP válido (sem senha):**
- Risk: quem tem um access token roubado e um código TOTP (janela de ±1 passo, `valid_window=1`) desativa o 2FA. Os endpoints `/auth/mfa/*` têm 5/min por IP.
- Files: `backend/app/auth.py` (`mfa_desativar`, `_exigir_fator_vigente`)
- Recommendations: exigir senha ou fator vigente também na desativação; teto global como o do login.

**Rotas públicas com informação de estado:**
- Risk: `GET /api/auth/webauthn/status` é público e devolve `cadastrado`; `GET /api/auth/status` idem; `login/begin` de passkey responde 404 sem credenciais (revela se há passkey). O feed `/calendar/{token}.ics` (`backend/app/routers/calendario.py`) não tem rate limit; o token (`secrets.token_urlsafe(32)`) é a única credencial e o comparador é `compare_digest`.
- Files: `backend/app/webauthn_routes.py:154`, `backend/app/auth.py` (`/status`), `backend/app/routers/calendario.py`
- Current mitigation: entropia de 256 bits no feed; decisão registrada de manter (#25 de `DECISIONS.md`).
- Recommendations: `@limiter.limit` no `feed`; tirar `cadastrado` de `status` quando a tela de login for ajustada.

**CORS e CSP largos para suportar servidor configurável em runtime:**
- Risk: o CSP do Tauri (`frontend/src-tauri/tauri.conf.json`) tem `connect-src 'self' ipc: http://ipc.localhost https: http://localhost:* http://127.0.0.1:*` — qualquer `https:` e portas locais abertas. O mesmo CSP carrega `style-src 'unsafe-inline'`. No backend, `ORIGENS_NATIVAS` inclui `https://localhost` (origem de QUALQUER app Capacitor no aparelho) e `http://tauri.localhost`.
- Files: `frontend/src-tauri/tauri.conf.json`, `backend/app/main.py` (`ORIGENS_NATIVAS`, `CorsPorOrigem`), `deploy/Caddyfile` (`style-src 'unsafe-inline'`)
- Current mitigation: `CorsPorOrigem` não manda `Allow-Credentials` para as origens nativas; no desktop/android o `DesktopGuard` exige Host exato, Origin da lista e `X-FinControl-Token` comparado com `hmac.compare_digest` (`backend/app/desktop_guard.py`).
- Recommendations: a CSP estrita do Tauri está no PR #92 (draft, não testado em app aberto); `useHttpsScheme: true` no Windows tiraria `http://tauri.localhost` do CORS (só vale antes de haver instalação real).

**Android: superfície ainda ampla no sabor `nuvem`/main:**
- Risk: `frontend/android/app/build.gradle:118` tem `minifyEnabled false`; o `file_paths.xml` do `main` (usado pelo sabor `nuvem`) expõe raiz de armazenamento externo e cache por `FileProvider`; manifest do `main` tem `intent-filter autoVerify` com host placeholder `FINCONTROL_DOMAIN_PLACEHOLDER` (`frontend/android/app/src/main/AndroidManifest.xml`); `dataExtractionRules` pendente na troca de aparelho. O sabor `local` já restringe o `FileProvider` a `uploads/` e `exportacoes/` (`frontend/android/app/src/local/res/xml/file_paths.xml`) e limita cleartext a `127.0.0.1` (`network_security_config.xml`).
- Files: `frontend/android/app/build.gradle`, `frontend/android/app/src/main/AndroidManifest.xml`, `frontend/android/app/src/main/res/xml/file_paths.xml`, `frontend/android/app/src/local/**`
- Recommendations: PR #96 (draft, não compila neste host) e S3a restante em `TAREFAS_PENDENTES.md`; o nome da tarefa do Chaquopy usado no regex `conferirWheelsLocal` (`build.gradle` ~l.243) pode nunca casar e a conferência de `SHA256SUMS` não rodar silenciosamente.

**Biometria só trava a UI:**
- Risk: o cofre do aparelho (Keychain/Credential Manager/Keystore via `frontend/src/nativo/cofre.ts` e `frontend/src-tauri/src/lib.rs`) não tem controle de acesso biométrico; é só um gate de interface (`frontend/src/bloqueio.ts`, `frontend/src/components/Bloqueio.tsx`).
- Recommendations: ACL biométrica no Keystore (Android) e Keychain (iOS/macOS); no Windows exige código nativo.

**Dados enviados a terceiros (OpenRouter/OpenAI) e mensagens de erro vazando resposta do provedor:**
- Risk: `backend/app/openrouter.py` manda resumos financeiros e anexos (PDF/imagem de comprovantes) ao provedor da chave configurada. Erros do provedor e trechos da resposta do modelo (`texto[:300]`, `resp.text[:300]`, e `dados` inteiro em "Resposta inesperada") são devolvidos ao cliente em `HTTPException(502, str(e))` em `backend/app/routers/ia.py`. Sem política de privacidade/LGPD (decisão do dono: sem LGPD formal).
- Files: `backend/app/openrouter.py`, `backend/app/routers/ia.py`
- Current mitigation: limite `10/minute` nos endpoints pagos de `backend/app/routers/ia.py` (12 decorators); chave guardada cifrada (`openrouter_api_key_enc`).
- Recommendations: mapear erros do provedor para mensagens fixas; logar o detalhe só no servidor.

**Cadeia de suprimentos incompleta:**
- Risk: o deploy da VPS roda `pip install -r requirements.txt` com faixas `>=` sem pin/hash (`deploy/deploy.sh`); `requirements-android.txt` e `requirements-desktop.txt` sem hash; `chaquopy-libffi` e wheels do Android fora do `--require-hashes`; `wheels-android.yml` com gatilho `push` (restrito ao próprio arquivo, `paths`); 8 exceções de `cargo audit` em `frontend/src-tauri/.cargo/audit.toml` (2 saem com `cargo update -p cookie -p url`; 6 de `zip` dependem do `tauri-plugin-updater`); o npm 10 da CI ignora `min-release-age` do `frontend/.npmrc` (só o lockfile segura); sem Dependabot para os SHAs das actions.
- Files: `deploy/deploy.sh`, `backend/requirements*.txt`, `backend/requirements*.lock`, `.github/workflows/wheels-android.yml`, `frontend/src-tauri/.cargo/audit.toml`
- Recommendations: `pip install --require-hashes -r requirements.lock` no `deploy/deploy.sh`; `dependabot.yml` para actions/cargo/npm/pip.

**Release: assinatura e chaves:**
- Risk: sem Authenticode (Windows) e Developer ID/notarização (Mac); `signingIdentity: "-"` (ad-hoc) em `tauri.conf.json`; `RELEASES_PAT` e `VITE_API_BASE` ausentes dos secrets (só `TAURI_SIGNING_PRIVATE_KEY`); tags `v1.1.0`/`v1.2.1` sem release publicado; a `main` não tem check obrigatório marcado (ação manual — ver `docs/runs/onda-1-2026-12/DECISIONS.md` #29). A pubkey do updater está em `tauri.conf.json` e tem exceção no `.gitleaks.toml`.
- Files: `.github/workflows/release.yml`, `frontend/src-tauri/tauri.conf.json`, `.gitleaks.toml`
- Recommendations: fechar H1/H7 de `TAREFAS_PENDENTES.md` antes de tag pública; `--locked` no `tauri build`; CI conferir tag × `VERSION` além do guard atual.

**Backup em zip / importação (PR #97, ainda draft, não está no código):**
- Risk: 2 MÉDIOs abertos da 3ª revisão appsec (comparação de schema que normaliza espaços e engole comentário `--`; `perfil_*` só do zip fica no banco vivo e pode trancar o login), mais BAIXOs (`sqlite_sequence`, `user_version`, tipos em `*_cents`). 503 de escrita durante a troca inclui `/api/auth/refresh` e o front trata qualquer não-ok do refresh como fim de sessão.
- Files: PR #97 (não presente em `backend/app/routers/`); referências em `MELHORIAS.md`
- Recommendations: não expor na UI (S4b) antes de fechar os MÉDIOs e importar uma cópia real do banco da VPS/Android em ambiente descartável.

**Rate limit do desktop é global:**
- Risk: todo pedido vem de `127.0.0.1`, então os tetos por IP (`slowapi`, `get_remote_address` em `backend/app/auth.py`) valem para o app inteiro. `proxy_headers=False` em `backend/app/desktop.py` evita spoof por `X-Forwarded-For`.
- Recommendations: aceitável hoje (um usuário); rever se algum teto atrapalhar o uso normal.

**Windows: porta do sidecar sem `SO_EXCLUSIVEADDRUSE`:**
- Risk: um processo do mesmo usuário poderia sequestrar a porta com `SO_REUSEADDR`; a prova HMAC do `/api/health` não amarra a porta; o health sem nonce responde 200 sem token.
- Files: `backend/app/desktop.py` (`uvicorn.run`), `backend/app/desktop_guard.py`, `frontend/src-tauri/src/sidecar.rs`
- Recommendations: socket pré-ligado e exclusivo passado a `Server.run(sockets=[s])`; mensagem da prova = `"{porta}:{nonce}"`.

## Performance Bottlenecks

**Listagens sem paginação:**
- Problem: `GET /variaveis`, `/entradas` e similares devolvem todas as linhas do período (`ORDER BY data DESC` sem `LIMIT`); `SELECT *` em 22 pontos dos routers; busca global usa `norm(col) LIKE ?` (função Python registrada, `backend/app/db.py`) em várias tabelas.
- Files: `backend/app/routers/variaveis.py`, `backend/app/routers/entradas.py`, `backend/app/routers/busca.py`, `backend/app/db.py`
- Cause: função Python em cada linha impede índice; a busca varre as tabelas inteiras (aceitável no tamanho pessoal, mas cresce linear com anos de lançamentos).
- Improvement path: coluna `descricao_norm` mantida por trigger/regra com índice, ou FTS5; limite/cursor nas listagens e na busca.

**Índices escassos:**
- Problem: só 18 `CREATE INDEX` em 23 migrations; filtros frequentes por `l.data`, `categoria_id`, `conta_id`, `competencia` dependem dos índices de `001_inicial.sql`, `012`, `021`, `022`, `023`.
- Files: `backend/app/migrations/*.sql`
- Improvement path: `EXPLAIN QUERY PLAN` das consultas de `backend/app/routers/dashboard.py` e `backend/app/routers/analises.py` (agregações por 12–24 meses) antes de decidir novos índices.

**Operações de rede síncronas segurando conexão SQLite:**
- Problem: handlers `def` (threadpool) chamam `httpx.post` com retry/backoff de até ~1,8 s (`backend/app/openrouter.py`, `time.sleep`) com a transação do `get_db` aberta; o `lembretes.enviar_lembretes`/`push.enviar` faz `webpush` em loop com a conexão aberta (commit parcial mitigado em `push.py`).
- Files: `backend/app/openrouter.py`, `backend/app/routers/ia.py`, `backend/app/lembretes.py`, `backend/app/routers/push.py`
- Cause: WAL + `busy_timeout=5000` toleram, mas uma chamada de IA lenta mantém a leitura/transação da request; escritas concorrentes esperam até 5 s.
- Improvement path: terminar a transação antes de chamar o provedor (ler contexto → fechar → chamar → reabrir para gravar o cache de insights).

**Sidecar pesado:**
- Problem: onedir PyInstaller ~53 MB / 768 arquivos (`uvicorn[standard]` traz `uvloop`/`watchfiles` sem uso no desktop).
- Files: `backend/desktop.spec`, `backend/requirements-desktop.txt`

## Fragile Areas

**Migrations (runner próprio em `db.py`):**
- Files: `backend/app/db.py`, `backend/app/migrations/*.sql`, `backend/tests/test_migracoes.py`
- Why fragile: `migrate()` roda `executescript("BEGIN IMMEDIATE;\n" + script)`; scripts com FKs desligadas (`PRAGMA foreign_keys=OFF`, rebuilds como a 016) são detectados por regex (`_FK_OFF`) e a conferência de órfãos extrai nomes de tabela por regex (`_TABELAS_DO_SCRIPT`); `/*` dentro de literal não é tratado; órfão antigo em tabela mexida ainda derruba o boot. Nenhuma migration pode abrir/fechar a própria transação (BEGIN/COMMIT/SAVEPOINT/VACUUM).
- Safe modification: novas migrations só `NNN_nome.sql` sequenciais (próxima: `024_*.sql`); nunca editar uma já aplicada; rebuild de tabela-pai exige `PRAGMA foreign_keys=OFF` no início da linha; rode `backend/tests/test_migracoes.py`.
- Test coverage: bom (`test_migracoes.py`), mas sem teste com cópia real de banco de produção.

**Sessões / refresh token (rotação com janela de graça):**
- Files: `backend/app/auth.py` (`_registrar_jti`, `_estado_jti`, `JANELA_GRACA_SEGUNDOS = 30`, `MAX_SESSOES = 10`), `backend/app/migrations/005_refresh_tokens.sql`, `011_refresh_janela_graca.sql`, `backend/tests/test_auth_sessoes.py`, `test_access_revogavel.py`, `test_login_mfa.py`
- Why fragile: compare-and-swap em SQL, revogação via `refresh_version` + `ver` no access JWT; despejo por teto marca `vigente=0` em vez de apagar; a semântica distingue reuso (revoga tudo) de despejo/rotação. Mudança em qualquer ponto reabre perda de sessões ou vazamento.
- Safe modification: ler os comentários do topo de `auth.py`; rodar os 3 arquivos de teste de sessão; o front depende do single-flight em `frontend/src/api.ts` (`renovar`).

**Cliente HTTP único com cache/fila/refresh/modo local:**
- Files: `frontend/src/api.ts`, `frontend/src/offline/*.ts`, `frontend/src/sessao.ts`, `frontend/src/backendLocal.ts`, `frontend/src/servidor.ts`
- Why fragile: `api.ts` combina: troca de base em runtime (cofre > `VITE_API_BASE` > same-origin), token local do sidecar com reintento, refresh single-flight, cache de GET, fila de escrita com `If-Match`, otimista por forma conhecida (`frontend/src/offline/otimista.ts`). Falha de rede é detectada por `instanceof TypeError` (`ehFalhaDeRede`), então qualquer `TypeError` de programação vira "offline".
- Safe modification: rodar `vitest` em `frontend/src/api.test.ts`, `offline/offline.test.ts`, `offline/banco.idb.test.ts`, `sessao*.test.ts`; mudar sempre em conjunto com `sincronizador.ts`.
- Test coverage: boa na camada; nenhum teste de render das páginas (exceto `Login.test.tsx`) nem do modo desktop em `Config`/`Calendario`.

**Cache e fila offline não chaveados por servidor + usuário:**
- Files: `frontend/src/offline/banco.ts`, `frontend/src/offline/cache.ts`, `frontend/src/offline/fila.ts`, `frontend/src/sessao.ts`
- Why fragile: itens da fila não guardam o usuário; com "Criar conta" aberta outro usuário no mesmo servidor poderia reenviar a fila de quem expirou; `Login` não limpa o offline quando o usuário do token muda; sem contador de geração para gravação em voo depois da limpeza; cache de GET em claro no IndexedDB (não cifrado com o cofre no nativo).
- Safe modification: gravar `usuarioId` e servidor em cada item/entrada e só reenviar quando baterem (`MELHORIAS.md`, onda 3).

**Casca Rust do sidecar (`sidecar.rs`, 938 linhas):**
- Files: `frontend/src-tauri/src/sidecar.rs`, `frontend/src-tauri/src/lib.rs`
- Why fragile: gerência de processo filho, Job Object do Windows (obrigatório; falha fatal sem reinício em rajada), porta/token por geração, reinício sem dois backends, prova HMAC, limpeza de `Service Worker` do WebView2 a cada abertura. Pontos abertos: pânico entre `reservar` e guardar o filho deixa a vaga presa 5 s por tentativa; evento `backend-estado` pode chegar fora de ordem; sem panic hook em release sem console; `unsafe impl Send/Sync for Job`; `remove_dir_all` do SW para no primeiro erro.
- Safe modification: `cargo test --locked` em `frontend/src-tauri` (job `tauri` do `.github/workflows/testes.yml`, `windows-latest`); a política "Job Object obrigatório" (PR #94) ainda não foi validada com `taskkill /F` real.
- Test coverage: testes de unidade Rust só em `sidecar.rs` e `lib.rs`; nenhuma prova automática em macOS/Windows com app aberto.

**Casca Kotlin do Android local:**
- Files: `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt`, `CofreBackend.kt`, `BackendLocalPlugin.kt`, `FinControlApp.kt`, `backend/app/android.py`
- Why fragile: sem harness de teste JVM — prova só em aparelho/emulador; `RuntimeBackend` avisa ouvintes fora do lock (eventos fora de ordem ≤ 300 ms antes do `exitProcess`); `android.py` fecha o socket de outra thread no timeout; segredos em `String` na JVM até o GC; nível de segurança do KeyStore não registrado em aparelho real.
- Safe modification: mudar só com emulador arm64 (AVD `fc-arm64-16k` citado em `TAREFAS_PENDENTES.md`); o PR #96 (draft) mexe aqui e é NOT_TESTED.

**Agendador de lembretes assume processo único:**
- Files: `backend/app/lembretes.py` (`agendador`, comentário "uma tarefa asyncio; o processo é único, sem workers"), `backend/app/main.py` (`lifespan`), `deploy/fincontrol.service`
- Why fragile: rodar `uvicorn --workers N` dispararia o job N vezes por dia (a deduplicação por `lembretes_enviados` mitiga mas não elimina a corrida). **[NOVO]** Nenhuma trava no código impede `--workers > 1`; só a unidade systemd fixa um processo.
- Safe modification: manter `workers=1` (`desktop.py` já fixa); se escalar, mover o job para `systemd timer` ou usar lock em SQLite.

**Detecção de plataforma espalhada:**
- Files: `frontend/src/plataforma.ts`, `frontend/vite.config.ts` (modos `desktop` e `.local`), `frontend/capacitor.config.ts`
- Why fragile: `isNativo()`, `isTauri()`, `isBackendLocal()`, `isAndroidLocal()` em tempo de execução + modos de build (`--mode desktop`) devem concordar; o comentário de `vite.config.ts:61-67` está truncado ("o registra), mas NÃO") e contradiz o código. **[NOVO]** `_definirBackendParaTeste` é exportado no código de produção (`frontend/src/backendLocal.ts`).

## Scaling Limits

**SQLite single-writer em arquivo único:**
- Current capacity: uso pessoal (1 conta, `MAX_SESSOES = 10`), WAL + `busy_timeout=5000`.
- Limit: qualquer multiusuário real (o modelo é single-user: `config` com `senha_hash` única, sem coluna de dono nas tabelas) ou sync multi-dispositivo (S5/S6 planejados, ainda não implementados).
- Scaling path: o roadmap de sync (migration "019/gid + tombstones" em `TAREFAS_PENDENTES.md`) colide com a numeração atual (já existe `019_regras.sql`); renumerar para `024+` ao implementar.

**Uploads em disco local sem quota:**
- Current capacity: 15 MB por anexo (`TAMANHO_MAXIMO_BYTES` em `backend/app/routers/anexos.py`), 25 MB por requisição (Caddy + `LimiteCorpo`), 10 uploads/min.
- Limit: sem teto total de `uploads/`; sem coleta de anexos órfãos além de `DELETE` manual; `exportar` do backup sem checagem de espaço.
- Scaling path: job de limpeza de órfãos e métrica de uso no `/api/health` autenticado.

## Dependencies at Risk

**Python 3.12 na CI × runtimes reais:**
- Risk: CI roda Python 3.12 (`.github/workflows/testes.yml`); a VPS usa `python3` do sistema (versão não fixada); o Android usa 3.13 (Chaquopy), o sidecar usa o Python do job de release. Comentário em `TAREFAS_PENDENTES.md` cita comportamento de Python 3.14 (`isolation_level`/`in_transaction`).
- Impact: divergência de comportamento do módulo `sqlite3` entre ambientes.
- Migration plan: fixar a versão do Python no `deploy/preflight.sh` e testar o `pytest` em uma matriz 3.12/3.13.

**`cryptography` 42.0.8 no Android × `>=42` no resto:**
- Risk: `webauthn` pede `cryptography>=49`; no Android o Chaquopy só tem a 42.0.8, por isso `webauthn_routes` não é importado no modo embutido (`backend/app/main.py`). Reauditoria da 42.0.8 pendente (S3a).
- Files: `backend/requirements-android.txt`, `backend/app/main.py`

**`tauri-plugin-updater` ↔ crate `zip` vulnerável:**
- Risk: 6 advisories de `zip` ignorados em `frontend/src-tauri/.cargo/audit.toml` até o plugin subir.

**`@capacitor/core` e `@capacitor/cli` em 8.4.2 × plataformas em 8.4.3; 3 alertas `deepmerge` dev:**
- Files: `frontend/package.json`

**`slowapi` / `limits`:** o limiter usa armazenamento em memória padrão (`Limiter(key_func=get_remote_address)` em `backend/app/auth.py`); os contadores zeram a cada restart do processo e não são compartilhados entre workers.

## Missing Critical Features

**Backup/restauração dentro do app (desktop e Android):**
- Problem: etapa 5 do desktop local e S4a/S4b do Android não existem (`TAREFAS_PENDENTES.md`); backup do app desktop é só a cópia pré-migração (5 mais novas em `<dados>/backups/`, `backend/app/desktop.py`).
- Blocks: o desktop/Android local como fonte única dos dados; corte da VPS (S10).

**Sincronização entre aparelhos:**
- Problem: S5–S9 pendentes (modelo de sync, motor cifrado, canal, pareamento).
- Blocks: usar celular + PC sem VPS.

**Release distribuível e validação em aparelhos limpos:**
- Problem: sem `RELEASES_PAT`/`VITE_API_BASE`, sem smoke em Windows 11 e Mac limpos (H6), sem validação do updater vN→vN+1.
- Blocks: publicar o desktop.

**Passkeys nativas:**
- Problem: dependem de domínio real e AASA/`assetlinks` com Team ID/fingerprint (placeholders em `deploy/Caddyfile` e `frontend/android/app/src/main/AndroidManifest.xml`); hoje o login nativo é senha.

**Observabilidade:**
- Problem: **[NOVO]** sem rastreador de erros nem métricas; logs via `uvicorn.error`/`logging` simples; `access_log=False` no desktop; sem alerta de falha do `fincontrol-backup.timer` além de `systemd`. `main.tsx` mostra `erro.message` cru do boot ao usuário (também ErrorBoundary).
- Files: `frontend/src/main.tsx:210`, `deploy/fincontrol-backup.service`, `backend/app/main.py`

## Test Coverage Gaps

**Páginas e fluxos de UI:**
- What's not tested: `frontend/src/pages/*.tsx` (exceto `Login.tsx`), `frontend/src/components/AddTransacaoModal.tsx`, `BuscaGlobal.tsx`, `Atalhos.tsx`; render do modo desktop em Config/Login/Calendário; boot de `main.tsx` (testes dele moram em `pages/Login.test.tsx`).
- Files: `frontend/src/pages/`, `frontend/src/main.tsx`
- Risk: regressões visuais/de fluxo só aparecem em QA manual (matriz r11).
- Priority: Medium

**Rate limit de login e 429:**
- What's not tested: `/auth/login` (5/min por IP e 30/min global) com `Retry-After`; `backend/tests/conftest.py` desliga o limiter em todos os testes (`auth.limiter.enabled = False`), então só `test_limite_429.py` e `test_ia_limite.py` o exercitam.
- Files: `backend/tests/conftest.py`, `backend/tests/test_limite_429.py`
- Priority: Medium

**Casca nativa em aparelho:**
- What's not tested: Tauri com app aberto (CSP, updater, biometria, cofre), Android `local` (CI não compila), iOS (sem teste algum; `frontend/ios/` não é compilado na CI), `RuntimeBackend.kt`.
- Risk: PR #92, #94 e #96 dependem de validação manual.
- Priority: High para release

**Backend: módulos sem teste direto:**
- What's not tested: `backend/app/gerar_vapid.py` (nenhum teste), `backend/app/setup_user.py` e `backend/app/cripto.py` (1 teste cada, indireto); `backend/app/routers/dashboard.py` e `backend/app/ics.py` só têm cobertura indireta por testes de outros temas; `deploy/*.sh` sem teste automatizado (`deploy.sh`, `backup.sh`, `preflight.sh`, `csp-hash.sh`).
- Priority: Low a Medium

**Testes dependentes de ordem/implementação:**
- What's not tested: `backend/tests/test_desktop_modo.py` (cadastro 201 depende da ordem do módulo; ordem do import checada por `inspect.getsource`); porta fora do loopback depende da ordem dos testes (`test_desktop_boot.py`); testes `limpeza_sw_*` em `frontend/src-tauri/src/lib.rs` deixam pasta temporária se um assert falhar.
- Priority: Low

**Importador com arquivos reais:**
- What's not tested: OFX/CSV de bancos reais (só fixtures sintéticas em `backend/tests/test_importador.py`); limites `MAX_LINHAS = 2000` e `LIMITE_ARQUIVO_BYTES` em `backend/app/routers/importador.py`; decodificação `utf-8-sig` → `latin-1` aceita qualquer byte (binário renomeado vira lixo antes de falhar o parse).
- Priority: Medium

---

*Concerns audit: 2026-12-19*
