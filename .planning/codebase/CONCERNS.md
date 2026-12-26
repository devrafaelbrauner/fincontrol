---
last_mapped_commit: a46127c6e5902773d0b087983d500fefdca59838
last_mapped_at: 2026-12-22
---
# Codebase Concerns

**Analysis Date:** 2026-12-22

Contexto: app pessoal de finanças (single-user), versão `1.2.1` (`VERSION`), backend FastAPI + SQLite (`backend/app/`), frontend React/Vite (`frontend/src/`), casca desktop Tauri 2 (`frontend/src-tauri/`), Capacitor Android/iOS (`frontend/android/`, `frontend/ios/`), deploy em VPS (`deploy/`). O mesmo backend roda em três modos: VPS (`FINCONTROL_ENV=production`), desktop (`FINCONTROL_MODO=desktop`, sidecar PyInstaller) e Android local (`FINCONTROL_MODO=android`, Chaquopy). Quase todo item abaixo precisa ser lido contra esses três modos.

Estado: o milestone v1 "Endurecimento" (6 fases) está `passed` em `.planning/v1-MILESTONE-AUDIT.md` (29/29 requisitos). Os itens dele já resolvidos estão na seção **Resolvido no milestone v1**; o restante vem de `.planning/v1-MILESTONE-AUDIT.md` (`tech_debt`), `TAREFAS_PENDENTES.md`, `MELHORIAS.md` e da releitura do código. **Entrega pendente:** nada das 6 fases está em `origin/main`; mesclar só o PR #112 (contém as fases 1–6) e fechar #106–#110 (cumulativos; squash em ordem conflita).

## Resolvido no milestone v1 (não reabrir)

| Item antigo | Como está agora | Onde |
|---|---|---|
| Efeitos colaterais no import de `app.main` (`migrate()`, validação) | `inicializar()` é a fronteira única de boot: retrata segredos → valida ambiente → `migrate()` → cifra TOTP legado → avisa sem conta. Idempotente, chamada por `lifespan`, `desktop.main()`, `android.iniciar()` e `conftest.py`. Importar `app.main` não toca banco nem lê segredo. | `backend/app/inicializacao.py`, `backend/app/segredos.py`, `backend/app/main.py` |
| `UPDATE ... SET {sets}` sem allowlist em 10 routers | `montar_set(campos, permitidas)` recusa (`ColunaNaoPermitida`) qualquer chave fora de `COLUNAS_EDITAVEIS*` em todos os PATCH, inclusive `lote` (lista por tabela). O `# nosemgrep` agora só marca linhas já protegidas. | `backend/app/util.py`, `backend/app/routers/*.py` |
| Teste frágil `inspect.getsource` da ordem de import | Removido do fonte de `backend/tests/test_desktop_modo.py` (teste de comportamento). | `backend/tests/test_desktop_modo.py` |
| Sem lint/formatter | `ruff` (`backend/ruff.toml`: E4/E7/E9/F + `PLC0415`) e ESLint (`frontend/eslint.config.js`, `--max-warnings 0`) na CI; `pytest-randomly` em job com seed impressa. | `.github/workflows/testes.yml`, `backend/ruff.toml`, `frontend/eslint.config.js` |
| Imports de `JSONResponse` dentro de handlers em `main.py` | Import único no topo; `PLC0415` é erro em `app/main.py`. | `backend/app/main.py`, `backend/ruff.toml` |
| Fila offline com ids colidindo entre abas | Loja `fila` com `autoIncrement` (id nasce na transação de escrita) e trava entre abas via Web Locks (`ifAvailable`); único chamador de `drenarFila` é `sincronizar()`. | `frontend/src/offline/banco.ts`, `frontend/src/offline/fila.ts`, `frontend/src/offline/travaEntreAbas.ts`, `frontend/src/api.ts` |
| Itens `permanente` presos/invisíveis; 429 virava `permanente` | `OfflineBar` lista as recusadas; 429 volta como `erro` retentável e o replay para respeitando `Retry-After`. | `frontend/src/components/OfflineBar.tsx`, `frontend/src/offline/sincronizador.ts` |
| `totp_secret` em claro; `mfa_desativar` só com TOTP | Migration `024_totp_cifrado.sql` + `totp_segredo.py` (Fernet); `_cifrar_totp_legado()` no boot; desativar MFA exige senha E TOTP vigente (senha errada = 403, código = 400, anti-replay). | `backend/app/totp_segredo.py`, `backend/app/auth.py:698`, `backend/app/migrations/024_totp_cifrado.sql` |
| Teto global de login 30/min com chave única (lockout do dono) | Só `5/minute` por IP em `/auth/login`; risco de IPs rotativos aceito (ver abaixo). | `backend/app/auth.py:411` |
| Feed `.ics` sem rate limit | `@limiter.limit("10/minute")` em `feed`. | `backend/app/routers/calendario.py:68` |
| 502 da IA vazando texto do provedor | Mensagem fixa por rota; detalhe só no log. | `backend/app/routers/ia.py:27-51` |
| `FINCONTROL_ENV` ausente = dev silencioso | `inicializar()` recusa subir sem `FINCONTROL_ENV` (fora do modo embutido); `deploy/preflight.sh` exige `FINCONTROL_ENV=production` e `FINCONTROL_BACKUP_PUBKEY`. | `backend/app/inicializacao.py:51`, `deploy/preflight.sh` |
| Deploy da VPS sem pin/hash | `deploy/deploy.sh` usa `pip install --require-hashes -r requirements.lock`; locks `uv` com hash (`backend/requirements.lock`, `requirements-dev.lock`) conferidos no passo "Locks em dia". | `deploy/deploy.sh:64`, `.github/workflows/testes.yml` |
| Sem Dependabot | `.github/dependabot.yml` (actions, cargo, npm, pip; cooldown 7 dias). | `.github/dependabot.yml` |
| Porta do sidecar sem `SO_EXCLUSIVEADDRUSE` | `criar_socket` liga a porta exclusiva no Windows e entrega o socket a `Server.run(sockets=[...])`; prova `HMAC-SHA256(token, "{porta}:{nonce}")` verificada por `sidecar.rs`, `RuntimeBackend.kt` e smoke do `release.yml`; provado no Windows real (run 50734487868). | `backend/app/desktop.py`, `frontend/src-tauri/src/sidecar.rs`, `.github/workflows/release.yml` |
| Retry/limite de 429 em português | Handler `_limite_excedido` devolve `detail` + `Retry-After`. | `backend/app/main.py:54` |

## Tech Debt

**Quatro caminhos de execução do mesmo backend sem harness comum:**
- Issue: `FINCONTROL_MODO` é lido em `backend/app/auth.py:31` (`MODO_DESKTOP`, verdadeiro também no Android via `segredos.MODOS_EMBUTIDOS`), `backend/app/desktop_guard.py`, `backend/app/main.py`, `backend/app/inicializacao.py` e `backend/app/routers/anexos.py`. O nome `MODO_DESKTOP` engana.
- Files: `backend/app/auth.py`, `backend/app/segredos.py`, `backend/app/desktop_guard.py`, `backend/app/main.py`, `backend/app/android.py`
- Impact: lógica nova com `if MODO_DESKTOP` pode quebrar o Android sem aparecer na CI (Chaquopy não roda na CI; só `backend/tests/test_android_boot.py` em Python host).
- Fix approach: renomear para `MODO_EMBUTIDO` ou expor enum `modo()`; testes parametrizados por modo.

**`If-Match` / versão de linha ainda replicado à mão:**
- Issue: `conferir_versao` e `TABELAS_VERSIONADAS` (`backend/app/util.py`) são chamados em cada PATCH/DELETE; `test_if_match_rotas.py` varre as rotas, mas só classifica POST com parâmetro de caminho. O header continua opcional por contrato (`test_concorrencia.py::test_sem_cabecalho_continua_passando`).
- Pendente (`TAREFAS_PENDENTES.md`, fase 4): **IA-VERSAO** (`POST /api/ia/categorizar-lote`, `/ia/estrategia-meta/{id}`, `/ia/orientacao-compromisso/{id}` e `POST /api/lote` atualizam linha versionada sem `If-Match`; exceções `ia_adiado`/`lote_versao_no_corpo` em `backend/tests/test_if_match_rotas.py`), **IF-MATCH-428** (tornar obrigatório) e **ROTAS-COLECAO** (POST de coleção que atualiza linha versionada precisa entrar à mão em `EXCECOES`).
- Files: `backend/app/util.py`, `backend/app/routers/ia.py`, `backend/app/routers/lote.py`, `backend/tests/test_if_match_rotas.py`, `backend/tests/test_concorrencia.py`
- Fix approach: conferir versão nesses endpoints, remover as exceções e depois exigir `If-Match` (428) tela a tela.

**Arquivos grandes de UI sem decomposição:**
- Files: `frontend/src/pages/Recursos.tsx` (778 linhas), `Importar.tsx` (774), `Compromissos.tsx` (515), `Analises.tsx` (479), `Config.tsx` (470), `Login.tsx` (411), `frontend/src/api.ts` (545)
- Impact: `useState` em excesso por página; só `Login.tsx` tem teste de página (`frontend/src/pages/Login.test.tsx`).
- Fix approach: extrair hooks/componentes por seção ao tocar nas telas.

**Arquivos grandes de backend:** `backend/app/auth.py` (730 linhas; senha, sessões, MFA, cadastro), `backend/app/routers/ia.py` (676), `backend/app/routers/contas_bancarias.py` (583). Separar `auth.py` por responsabilidade (sessões × MFA) ao tocar.

**App AppKit legado mantido sem uso:**
- Files: `macos/` (`macos/Sources/main.swift`, `macos/project.yml`, `macos/README.md`)
- Impact: código obsoleto ("rollback only"); ruído e risco de confusão com a casca Tauri.
- Fix approach: remover quando o desktop Tauri tiver release distribuível validada.

**Sidecar instalado sem lock/hash no release (cadeia do binário assinado):**
- Issue: `.github/workflows/release.yml` roda `python -m pip install -r backend/requirements-desktop.txt` (`pyinstaller>=6,<7`, `-r requirements.txt` em faixas), fora do `--require-hashes` usado pelo deploy e pela CI.
- Files: `.github/workflows/release.yml:115`, `backend/requirements-desktop.txt`
- Fix approach: `requirements-desktop.lock` gerado por `uv pip compile --generate-hashes` e instalado com `--require-hashes`.

**`/importador/analisar` sem teto de linhas:**
- Issue: só `/confirmar` limita (`MAX_LINHAS = 2000`, `backend/app/routers/importador.py:57,477`); `analisar` parseia o arquivo inteiro (limite só em bytes). Item **FASE2-ACHADOS** de `TAREFAS_PENDENTES.md` (também `DTSTAMP` e OFX).
- Files: `backend/app/routers/importador.py`
- Fix approach: aplicar `MAX_LINHAS` também em `analisar`.

**Python/ambiente divergente entre execuções:** a CI e os locks são 3.12; a VPS usa o `python3` do sistema (`deploy/deploy.sh` documenta 3.12 como requisito, sem enforcement); Android usa 3.13 (Chaquopy); `TAREFAS_PENDENTES.md` cita comportamento de `sqlite3` do 3.14. Fixar a versão no `deploy/preflight.sh` e testar matriz 3.12/3.13.

**Exceções de lint/shell conhecidas:** `.github/workflows/wheels-android.yml:93` SC2035 (info, pré-existente; `actionlint` roda só em `release.yml`, `testes.yml`, `security.yml`); `min-release-age=7` de `frontend/.npmrc` ignorado pelo npm 10 da CI (só o lockfile segura; subir npm ≥ 11.10 ou aceitar).

**Pequenos resíduos de código:** `_definirBackendParaTeste` exportado em código de produção (`frontend/src/backendLocal.ts:201`); comentário truncado em `frontend/vite.config.ts` (~l.61-67) que contradiz o código; `frontend/tsconfig.tsbuildinfo` pode ser gerado por `tsc -b`.

## Known Bugs

**Conta fixa criada hoje aparece em meses passados e "atrasada" no mesmo dia:**
- Symptoms: conta fixa nova entra em mai–set nas Análises e fica "atrasado" no dia da criação.
- Files: `backend/app/routers/analises.py`, `backend/app/routers/contas_fixas.py`, `backend/app/lembretes.py`
- Trigger: criar conta fixa com vencimento anterior a hoje.
- Workaround: nenhum; decisão de produto pendente (`MELHORIAS.md`).

**`Retry-After` do 429 não legível cross-origin:**
- Symptoms: apps nativos (Capacitor, modo local) usam o padrão de 60 s (`esperaDoRetryAfter`) porque `CORSMiddleware`/`CorsPorOrigem` não declaram `expose_headers=["Retry-After"]` (nenhuma ocorrência de `expose_headers` em `backend/app/`). Vale também para o 429 de `/auth/login`.
- Files: `backend/app/main.py` (`CorsPorOrigem`), `frontend/src/api.ts` (`esperaDoRetryAfter`)
- Fix approach: **BUG-02 backend** em `TAREFAS_PENDENTES.md`; expor o header e cobrir em `backend/tests/test_cors_nativo.py`.

**`AvisoSair` com a trava de abas ocupada mostra texto enganoso:**
- Symptoms: se a outra aba segura a trava e a fila ainda tem itens, `sincronizar()` devolve `RESULTADO_OUTRA_ABA` e o modal diz "o servidor devolveu erro". Sem perda de dados nem logout (só sai com fila vazia).
- Files: `frontend/src/components/AvisoSair.tsx:117`, `frontend/src/api.ts` (`sincronizar`), `frontend/src/offline/travaEntreAbas.ts`
- Fix approach: tratar o resultado neutro com mensagem própria ("outra aba está sincronizando").

**Risco residual da fila: `atualizarItem` lê-depois-escreve o status:** documentado em `frontend/src/offline/fila.ts` como risco residual (duas abas só se cruzam fora da trava).

**Validação de formulário em inglês e outros acabamentos de UI:**
- Symptoms: balões do navegador em inglês (cadastro, Prazo da meta); percentuais com ponto ("327.5%"); diálogo "Adicionar transação" cortado em 1280x800; FAB cobre barra "Sem categoria"; Tab passa por "Esqueci a senha" antes da senha.
- Files: `frontend/src/pages/Login.tsx`, `frontend/src/pages/Metas.tsx`, `frontend/src/components/AddTransacaoModal.tsx`, `frontend/src/components/graficos.tsx`, `frontend/src/app.css`
- Fix approach: `noValidate` + validação própria em PT-BR; formatador único de percentual.

**Texto da visão geral com zero ("Você recebeu R$ 0,00… fecha o mês com economia"):** `frontend/src/pages/Dashboard.tsx`, `backend/app/routers/dashboard.py`.

**Lacunas no desfazer de sessão (UX):** após o bloqueio de resume na tela de MFA, o desbloqueio volta ao Login e perde o passo do QR; login por passkey no nativo recarrega sem a marca de login e cai no bloqueio. Files: `frontend/src/App.tsx`, `frontend/src/bloqueio.ts`, `frontend/src/main.tsx`.

**`login/begin` de passkey devolve 500 em produção sem `FINCONTROL_WEBAUTHN_RP_ID`** (`backend/app/webauthn_routes.py:91-94`); anterior ao milestone. `deploy/preflight.sh` deveria exigir a variável.

## Security Considerations

**Dados financeiros em claro no SQLite e nos backups locais (TOTP já cifrado):**
- Risk: saldos, lançamentos, `senha_hash` (Argon2), `ics_feed_token` e `uploads/` ficam sem cifra em repouso (`backend/data/`, `app_data_dir` no desktop, `files/fincontrol/` no Android). Backups anteriores à migration 024 mantêm o TOTP em texto plano (documentado). Backup local do `deploy/backup.sh` é em claro se a chave pública não estiver definida (offsite só cifrado com `age`; `preflight.sh` agora exige `FINCONTROL_BACKUP_PUBKEY`).
- Files: `backend/app/db.py`, `deploy/backup.sh`, `backend/app/routers/anexos.py`, `backend/app/totp_segredo.py`
- Current mitigation: TOTP cifrado com Fernet; `ProtectSystem=strict` (`deploy/fincontrol.service`); senha mínima 12 com Argon2.
- Recommendations: decidir FileVault/BitLocker × SQLCipher.

**Sem balde global de login (risco aceito):** IPs rotativos geram N × 5 verificações Argon2/min; contador global só de falhas ficou adiado (comentário em `backend/app/auth.py:406-410`). Passkey (`/api/auth/webauthn/login/*`) fica fora do teto e serve de caminho alternativo.

**`SECRET_KEY` fixa em dev e Fernet derivável dela:**
- Risk: `SECRET_KEY_DEFAULT` em `backend/app/segredos.py` é público; sem `FINCONTROL_FERNET_KEY` a derivação acopla rotação.
- Current mitigation: `inicializar()` recusa default/curta/sem Fernet em produção e no modo embutido; recusa subir sem `FINCONTROL_ENV`.
- Recommendations: exigir `FINCONTROL_FERNET_KEY` também em dev público.

**Rotas públicas com informação de estado:** `GET /api/auth/status` e `GET /api/auth/webauthn/status` (devolve `cadastrado: true`, `backend/app/webauthn_routes.py:172`); `login/begin` de passkey responde 404 sem credenciais. Feed `/calendar/{token}.ics` tem 10/min e token de 256 bits. Decisão registrada de manter (#25 de `docs/runs/onda-1-2026-12/DECISIONS.md`).

**CORS e CSP largos para suportar servidor configurável em runtime:**
- Risk: CSP do Tauri (`frontend/src-tauri/tauri.conf.json`) tem `connect-src` com qualquer `https:` e portas locais e `style-src 'unsafe-inline'`; `deploy/Caddyfile` mantém `style-src 'unsafe-inline'`. `ORIGENS_NATIVAS` (`backend/app/main.py:164`) inclui `https://localhost` (origem de qualquer app Capacitor no aparelho) e `http://tauri.localhost`.
- Current mitigation: `CorsPorOrigem` não manda `Allow-Credentials` para origens nativas; no desktop/Android o `DesktopGuard` exige Host exato, Origin da lista e `X-FinControl-Token` com `hmac.compare_digest`.
- Recommendations: CSP estrita do Tauri no PR #92 (draft, NOT_TESTED com app aberto); `useHttpsScheme: true` no Windows tiraria `http://tauri.localhost` do CORS.

**Android: superfície ainda ampla no sabor `nuvem`/main:**
- Risk: `frontend/android/app/build.gradle:118` `minifyEnabled false`; `file_paths.xml` do `main` expõe raiz externa e cache; `intent-filter autoVerify` com host placeholder `FINCONTROL_DOMAIN_PLACEHOLDER`; `dataExtractionRules` pendente. O sabor `local` restringe `FileProvider` e cleartext a `127.0.0.1`. O regex da tarefa `conferirWheelsLocal` (`build.gradle:171`) pode nunca casar e a conferência de `SHA256SUMS` não rodar.
- Files: `frontend/android/app/build.gradle`, `frontend/android/app/src/main/AndroidManifest.xml`, `frontend/android/app/src/main/res/xml/file_paths.xml`, `frontend/android/app/src/local/**`
- Recommendations: PR #96 (draft, não compila neste host) e S3a restante.

**Biometria só trava a UI:** cofre (`frontend/src/nativo/cofre.ts`, `frontend/src-tauri/src/lib.rs`) sem ACL biométrica; gate de interface em `frontend/src/bloqueio.ts`/`components/Bloqueio.tsx`.

**Dados enviados a terceiros (OpenRouter/OpenAI):** `backend/app/openrouter.py` manda resumos e anexos ao provedor da chave; sem política de privacidade/LGPD (decisão do dono). Limite `10/minute` nos endpoints de `backend/app/routers/ia.py`.

**Cadeia de suprimentos incompleta:** `requirements-android.txt` e `requirements-desktop.txt` sem hash; `chaquopy-libffi` e wheels do Android fora do `--require-hashes`; `wheels-android.yml` com gatilho `push` (restrito por `paths`); 8 exceções de `cargo audit` em `frontend/src-tauri/.cargo/audit.toml` (6 de `zip` dependem do `tauri-plugin-updater`). PR de pip do Dependabot reprova "Locks em dia" até regenerar locks (**DEPENDABOT-PIP-LOCKS**).

**Release: assinatura e chaves:** sem Authenticode/Developer ID/notarização; `signingIdentity: "-"` ad-hoc; secrets `RELEASES_PAT` e `VITE_API_BASE` ausentes (o job `release` do run 50734487868 falhou só em "Publicar no repositório público de releases"); tags `v1.1.0`/`v1.2.1` sem release; `main` sem check obrigatório (H7). Para release novo: `scripts/versao.sh patch|minor` antes da tag (guarda exige tag == `VERSION` == espelhos).

**Backup em zip / importação (PR #97, draft, fora do código):** 2 MÉDIOs abertos (comparação de schema que normaliza espaços/comentário `--`; `perfil_*` só do zip pode trancar o login) e BAIXOs. 503 de escrita durante a troca inclui `/api/auth/refresh`. Não expor na UI (S4b) antes de fechar e testar com cópia real do banco.

**Rate limit do desktop é global:** todo pedido vem de `127.0.0.1`; `proxy_headers=False` em `backend/app/desktop.py` evita spoof por `X-Forwarded-For`. Aceitável (um usuário).

**Janela residual no bind do sidecar:** entre a porta escolhida pelo Rust e o bind do Python outro processo pode ocupá-la; o sidecar sai com código 4 e a casca tenta de novo. Transferir o socket já ligado fica deferido. Files: `backend/app/desktop.py`, `frontend/src-tauri/src/sidecar.rs`.

## Performance Bottlenecks

**Listagens sem paginação:** `GET /variaveis`, `/entradas` devolvem todas as linhas do período; `SELECT *` em vários pontos; busca global usa `norm(col) LIKE ?` (função Python em `backend/app/db.py`) sem índice. Files: `backend/app/routers/variaveis.py`, `entradas.py`, `busca.py`. Caminho: coluna `descricao_norm` ou FTS5; limite/cursor.

**Índices escassos:** migrations em `backend/app/migrations/` (001–024); medir com `EXPLAIN QUERY PLAN` as agregações de `backend/app/routers/dashboard.py` e `analises.py` antes de criar índices.

**Rede síncrona segurando conexão SQLite:** `httpx.post` com retry/backoff (`time.sleep` até ~1,8 s) em `backend/app/openrouter.py` com a transação do `get_db` aberta (`ia.py`); `lembretes.enviar_lembretes`/`push` fazem `webpush` em loop. WAL + `busy_timeout=5000` toleram. Caminho: ler contexto → fechar → chamar → reabrir para gravar.

**Sidecar pesado:** onedir PyInstaller ~53 MB / 768 arquivos; `uvicorn[standard]` traz `uvloop`/`watchfiles` sem uso. Files: `backend/desktop.spec`, `backend/requirements-desktop.txt`.

## Fragile Areas

**Migrations (runner próprio em `db.py`):**
- Files: `backend/app/db.py`, `backend/app/migrations/*.sql`, `backend/tests/test_migracoes.py`
- Why fragile: `migrate()` roda `executescript("BEGIN IMMEDIATE;\n" + script)`; FKs desligadas detectadas por regex (`_FK_OFF`), tabelas por regex (`_TABELAS_DO_SCRIPT`); `/*` em literal não tratado; órfão antigo em tabela mexida derruba o boot. Migration não pode abrir/fechar transação.
- Safe modification: próxima é `025_*.sql`; nunca editar migration aplicada; rebuild de tabela-pai exige `PRAGMA foreign_keys=OFF` no início da linha; rodar `backend/tests/test_migracoes.py`.
- Test coverage: bom, sem teste com cópia real de banco de produção.

**Boot (`inicializar()`):**
- Files: `backend/app/inicializacao.py`, `backend/app/segredos.py`, `backend/app/desktop.py`, `backend/app/android.py`, `backend/tests/conftest.py`
- Why fragile: a ordem "retrato dos segredos → validar → migrar → cifrar TOTP" e "inicializar antes de apagar `os.environ`" é contrato; falha descarta o retrato (acessores estritos passam a levantar). `_feito` global e `_trava` fazem `migrate` rodar uma vez por processo.
- Safe modification: novo passo de boot entra em `inicializar()`, nunca no import; rodar `backend/tests/test_desktop_modo.py`, `test_desktop_boot.py`, `test_android_boot.py`.

**Sessões / refresh token:** `backend/app/auth.py` (`_registrar_jti`, `_estado_jti`, `JANELA_GRACA_SEGUNDOS = 30`, `MAX_SESSOES = 10`), migrations `005`, `011`; testes `test_auth_sessoes.py`, `test_access_revogavel.py`, `test_login_mfa.py`. Compare-and-swap em SQL, revogação por `refresh_version`; mudar um ponto reabre perda de sessão ou vazamento. O front depende do single-flight `renovar` em `frontend/src/api.ts`.

**Cliente HTTP único com cache/fila/refresh/modo local/trava entre abas:**
- Files: `frontend/src/api.ts`, `frontend/src/offline/*.ts`, `frontend/src/sessao.ts`, `frontend/src/backendLocal.ts`, `frontend/src/servidor.ts`
- Why fragile: base em runtime, token local do sidecar, refresh single-flight, cache de GET, fila com `If-Match`, otimista por forma conhecida, `drenarEntreAbas`; falha de rede é `instanceof TypeError` (`ehFalhaDeRede`), então `TypeError` de programação vira "offline". O guarda `RESULTADO_OUTRA_ABA` em `sincronizar()` não tem teste dedicado (mutar `r !== RESULTADO_OUTRA_ABA` não derruba nenhum teste; **BUG-02 teste** em `TAREFAS_PENDENTES.md`).
- Safe modification: rodar `frontend/src/api.test.ts`, `offline/offline.test.ts`, `offline/banco.idb.test.ts`, `offline/travaEntreAbas.test.ts`, `sessao*.test.ts`; mudar junto com `sincronizador.ts`.

**Cache e fila offline não chaveados por servidor + usuário:** itens da fila não guardam `usuarioId`/servidor; `Login` não limpa o offline quando o usuário do token muda; cache de GET em claro no IndexedDB. Files: `frontend/src/offline/banco.ts`, `cache.ts`, `fila.ts`, `frontend/src/sessao.ts`.

**Casca Rust do sidecar (`frontend/src-tauri/src/sidecar.rs`, 969 linhas):** processo filho, Job Object obrigatório (PR #94 ainda não validado com `taskkill /F` real), porta/token por geração, reinício, prova HMAC, limpeza de `Service Worker` do WebView2. Abertos: pânico entre `reservar` e guardar o filho prende a vaga 5 s; evento `backend-estado` fora de ordem; sem panic hook em release; `unsafe impl Send/Sync for Job`; `remove_dir_all` do SW para no primeiro erro. Teste: `cargo test --locked` em `frontend/src-tauri` (job `tauri`, `windows-latest`); sem prova automática com app aberto.

**Casca Kotlin do Android local:** `frontend/android/app/src/local/java/com/rafaelbrauner/fincontrol/RuntimeBackend.kt`, `CofreBackend.kt`, `BackendLocalPlugin.kt`, `FinControlApp.kt`, `backend/app/android.py`. **`RuntimeBackend.kt` sem teste automatizado** (`saudavel` confere o HMAC `$porta:$nonce` só por leitura e vetor de referência; aceito como dívida); eventos fora do lock; `android.py` fecha socket de outra thread no timeout; segredos em `String` até o GC. Mudar só com emulador arm64 (AVD `fc-arm64-16k`).

**Agendador de lembretes assume processo único:** `backend/app/lembretes.py` (`agendador`), `backend/app/main.py` (`lifespan`), `deploy/fincontrol.service`. Nenhuma trava impede `--workers > 1` (só o systemd; `desktop.py` fixa `workers=1`). Dedup por `lembretes_enviados` mitiga a corrida.

**Detecção de plataforma espalhada:** `frontend/src/plataforma.ts` (`isNativo`, `isTauri`, `isBackendLocal`, `isAndroidLocal`), `frontend/vite.config.ts` (modos `desktop`/`.local`), `frontend/capacitor.config.ts` devem concordar.

**Dependabot × pins:** `ignore` em `.github/dependabot.yml` protege pins exatos (`tauri-plugin-single-instance =2.4.5`, `tauri-plugin-biometry`, `dtolnay/rust-toolchain`); atualização manual nesses casos.

## Scaling Limits

**SQLite single-writer em arquivo único:** uso pessoal (1 conta, `MAX_SESSOES = 10`), WAL + `busy_timeout=5000`; modelo single-user (sem coluna de dono). O roadmap de sync (S5, "migration 019/gid + tombstones" em `TAREFAS_PENDENTES.md`) colide com a numeração: `019_regras.sql` já existe e a próxima livre é `025`.

**Uploads sem quota:** 15 MB/anexo (`TAMANHO_MAXIMO_BYTES` em `backend/app/routers/anexos.py`), 25 MB/requisição (Caddy + `LimiteCorpo`), 10 uploads/min; sem teto total de `uploads/` nem coleta de órfãos.

**`slowapi`/`limits` em memória:** contadores zeram no restart e não são compartilhados entre workers (`backend/app/auth.py:44`).

## Dependencies at Risk

**`cryptography` 42.0.8 no Android × `>=42` no resto:** `webauthn` exige `cryptography>=49`; no Android `webauthn_routes` não é importado no modo embutido (`backend/app/main.py:283`). Reauditoria da 42.0.8 pendente (S3a). Files: `backend/requirements-android.txt`.

**`tauri-plugin-updater` ↔ crate `zip` vulnerável:** 6 advisories ignorados em `frontend/src-tauri/.cargo/audit.toml` até o plugin subir.

**`@capacitor/core`/`cli` 8.4.2 × plataformas 8.4.3; 3 alertas `deepmerge` dev:** `frontend/package.json`.

## Missing Critical Features

- **Backup/restauração dentro do app (desktop e Android):** etapa 5 do desktop local e S4a/S4b do Android; backup do desktop é só a cópia pré-migração (5 mais novas em `<dados>/backups/`, `backend/app/desktop.py`).
- **Sincronização entre aparelhos:** S5–S9.
- **Release distribuível validada em aparelhos limpos:** `RELEASES_PAT`/`VITE_API_BASE`, smoke em Windows 11 e Mac limpos (H6), updater vN→vN+1 (etapa 6, H1, H3, H5, H6).
- **Passkeys nativas:** dependem de domínio real e AASA/`assetlinks` (placeholders em `deploy/Caddyfile`, `frontend/android/app/src/main/AndroidManifest.xml`).
- **Observabilidade:** sem rastreador de erros nem métricas; `access_log=False` no desktop; sem alerta de falha do `fincontrol-backup.timer`; `frontend/src/main.tsx` mostra `erro.message` cru do boot.
- **Primeiro deploy na VPS (humano):** instalar `age` e `FINCONTROL_BACKUP_PUBKEY` (sem aspas) em `backend/.env`; o preflight bloqueia deploy até lá; backend recusa subir sem `FINCONTROL_ENV`. Desktop e APK `local` precisam ser regerados juntos (protocolo de prova mudou). Item SEC-12 humano: APK `local` regerado (`bash frontend/scripts/apk-local.sh debug`) deve chegar a `pronto`.

## Test Coverage Gaps

**Casca nativa em aparelho (Priority: High para release):** Tauri com app aberto (CSP, updater, biometria, cofre), Android `local` (CI não compila; `RuntimeBackend.kt`), iOS (`frontend/ios/` não compilado na CI). PRs #92, #94, #96 dependem de validação manual.

**Deploy real:** `deploy/*.sh` (`deploy.sh`, `backup.sh`, `preflight.sh`, `csp-hash.sh`) só cobertos por replays em `scripts/`, não por VPS real; Dependabot não observado em execução nos 4 ecossistemas (checar Insights › Dependency graph após o merge).

**Páginas e fluxos de UI (Medium):** `frontend/src/pages/*.tsx` (exceto `Login.tsx`), `components/AddTransacaoModal.tsx`, `BuscaGlobal.tsx`, `Atalhos.tsx`; modo desktop em Config/Login/Calendário; boot de `frontend/src/main.tsx`.

**Rate limit de login (Medium):** `backend/tests/conftest.py` desliga `auth.limiter` em todos os testes; só `test_limite_429.py` e `test_ia_limite.py` o exercitam.

**Guarda `RESULTADO_OUTRA_ABA`:** sem teste em `frontend/src/api.test.ts` (ver Fragile Areas).

**Importador com arquivos reais (Medium):** OFX/CSV só com fixtures sintéticas em `backend/tests/test_importador.py`; decodificação `utf-8-sig` → `latin-1` aceita qualquer byte.

**Backend sem teste direto (Low–Medium):** `backend/app/gerar_vapid.py`, `backend/app/setup_user.py`, `backend/app/ics.py` e `routers/dashboard.py` só por cobertura indireta.

**Testes dependentes de ordem (Low):** porta fora do loopback em `test_desktop_boot.py`; `limpeza_sw_*` em `frontend/src-tauri/src/lib.rs` deixam pasta temporária se um assert falhar. A ordem aleatória (`pytest-randomly`) está na CI.

**Validação Nyquist em rascunho:** `01-VALIDATION.md` a `05-VALIDATION.md` em `.planning/phases/*/` com status `draft` (fase 6 `validated`); resolver com `/gsd:validate-phase N`.

## Bookkeeping do milestone

- `.planning/state.json` não rastreado; `STATE.md`/`ROADMAP.md` podem ser fechados por `/gsd:complete-milestone`.
- Entrega: merge só do #112, fechar #106–#110; configurar `RELEASES_PAT`, rodar `scripts/versao.sh` e tagear; `age` + chave pública antes do primeiro deploy.

---

*Concerns audit: 2026-12-22*
