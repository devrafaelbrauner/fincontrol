# Roadmap: FinControl

## Overview

Marco de endurecimento (sem features novas) sobre o FinControl 1.2.1. A ordem segue o risco: primeiro o que é seguro e habilita o resto (docs de planejamento reconciliadas, lint/formatter na CI), depois a rede de testes que protege os refactors, depois os bugs do cliente e o refactor do backend (efeitos colaterais no import, SQL de `UPDATE`, `If-Match`), e só então as mudanças de segurança que dependem dessa base (MFA, teto de login, `totp_secret` cifrado com migration `024`) e, por último, a cadeia de deploy/release/sidecar, que a CI não cobre de ponta a ponta. Todas as mudanças preservam os quatro caminhos de execução do backend (VPS, desktop sidecar, Android embutido, Capacitor remoto) e só usam migrations aditivas.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Higiene de Planejamento e Gates de Qualidade** - Docs de planejamento batem com o `git log` e a CI passa a rodar lint/formatter (completed 2026-12-19)
- [x] **Phase 2: Rede de Testes** - Testes de boot, fluxos críticos de UI, rate limit, módulos sem teste direto e importador real antes de qualquer refactor (completed 2026-12-19)
- [ ] **Phase 3: Bugs Conhecidos do Cliente** - Fila offline sem colisão de IDs e sem itens presos, texto da Visão geral coerente com valores zerados (executada, verificação humana adiada)
- [x] **Phase 4: Refatoração do Backend** - Import de `app.main` sem efeitos colaterais, `UPDATE` com colunas permitidas e `If-Match` garantido por teste (completed 2026-12-20)
- [x] **Phase 5: Endurecimento de Autenticação e API** - MFA, teto de login, ambiente de produção, `totp_secret` cifrado, erros da IA e rotas públicas (completed 2026-12-20)
- [ ] **Phase 6: Cadeia de Deploy, Release e Sidecar** - Preflight, dependências com hash, Dependabot, chaves do updater, tag × versão e porta exclusiva do sidecar (executada, verificação humana adiada)

## Phase Details

### Phase 1: Higiene de Planejamento e Gates de Qualidade
**Goal**: O planejamento reflete o que está mesclado na `main` e a CI barra regressões de estilo e imports antes de qualquer outra mudança
**Depends on**: Nothing (first phase)
**Requirements**: PLAN-01, PLAN-02, DEBT-05, DEBT-06
**Success Criteria** (what must be TRUE):
  1. `TAREFAS_PENDENTES.md` e `MELHORIAS.md` mostram #99–#104 como feitos e #92, #96 e #97 como drafts fora do código, conferidos contra o `git log`
  2. `pipeline/` não existe mais na raiz (ou está arquivado) e `PLANO.md` não aponta para caminhos inexistentes
  3. O workflow `testes.yml` roda `ruff` no backend e um linter/formatter no frontend, e ambos passam na `main`
  4. `main.py` não tem imports de `JSONResponse` (ou outros) dentro de handlers
**Plans**: 3/3 plans complete

Plans:
- [x] 01-01-PLAN.md — Reconciliar TAREFAS_PENDENTES/MELHORIAS/CHANGELOG com o git log, remover pipeline/ e corrigir PLANO.md (PLAN-01, PLAN-02)
- [x] 01-02-PLAN.md — Backend: ruff.toml, ruff no lock com hash, correções F, imports de main.py no topo e passo ruff na CI (DEBT-05, DEBT-06)
- [x] 01-03-PLAN.md — Frontend: ESLint flat config lint-only, correção do bug de hooks em Sparkline, passo eslint na CI e docs de Node (DEBT-05)

### Phase 2: Rede de Testes
**Goal**: Os pontos que os refactors e as correções seguintes vão tocar têm teste que falha quando o comportamento muda
**Depends on**: Phase 1
**Requirements**: TEST-01, TEST-02, TEST-03, TEST-04, TEST-06
**Success Criteria** (what must be TRUE):
  1. Os testes de boot e de resume do `main.tsx` vivem em `main.test.tsx` e `Login.test.tsx` só testa o Login
  2. Há testes das páginas principais e do `AddTransacaoModal` cobrindo criar, editar e excluir
  3. `/auth/login` é testado com o limiter ligado (429 com `Retry-After`) e o `conftest.py` documenta quais testes desligam o limiter
  4. `cripto.py`, `setup_user.py`, `gerar_vapid.py`, `dashboard.py` e `ics.py` têm teste direto no backend
  5. O importador passa com OFX/CSV realistas, respeita `MAX_LINHAS` e `LIMITE_ARQUIVO_BYTES` e rejeita binário renomeado
**Plans**: 8/8 plans complete

Plans:
- [x] 02-01-PLAN.md — Mover boot e resume do `main.tsx` para `main.test.tsx` e deixar `Login.test.tsx` só com o Login (TEST-01)
- [x] 02-02-PLAN.md — Harness de página + testes de Entradas e do `AddTransacaoModal` (criar x4, validação, erro) (TEST-02)
- [x] 02-03-PLAN.md — Testes de Variaveis: três exclusões, PATCH de categoria/conta, 409 e desdobramento (TEST-02)
- [x] 02-04-PLAN.md — Testes de ContasFixas (pagar/editar/excluir com `conta_versao`) e da Visão geral/Dashboard (TEST-02)
- [x] 02-05-PLAN.md — Fixture única `limiter_ligado`, tabela do limiter no `conftest.py` e `/auth/login` com 429 + `Retry-After` (TEST-03)
- [x] 02-06-PLAN.md — Testes diretos de `cripto.py`, `setup_user.py` e `gerar_vapid.py` (TEST-04)
- [x] 02-07-PLAN.md — Testes diretos de `routers/dashboard.py` e `ics.py` com a rota pública do feed (TEST-04)
- [x] 02-08-PLAN.md — Importador com OFX/CSV reais em `fixtures/`, fronteiras de `LIMITE_ARQUIVO_BYTES` e `MAX_LINHAS`, binário renomeado (TEST-06)

### Phase 3: Bugs Conhecidos do Cliente
**Goal**: A fila offline não perde nem esconde escritas e a Visão geral não diz coisas sem sentido com dados zerados
**Depends on**: Phase 2
**Requirements**: BUG-01, BUG-02, BUG-03
**Success Criteria** (what must be TRUE):
  1. Duas abas enfileirando escritas offline ao mesmo tempo nunca geram o mesmo `id`, provado por teste de concorrência
  2. Um item `permanente` aparece na `OfflineBar` e o usuário consegue descartá-lo
  3. Uma resposta 429 durante a sincronização vira erro retentável e a nova tentativa respeita `Retry-After`
  4. Com todos os valores em R$ 0,00 a Visão geral não exibe "fecha o mês com economia"
**Plans**: 4/4 plans executed (verification deferred)
Plans:
- [x] 03-01-PLAN.md — Id atômico da fila: teste de concorrência vermelho, `autoIncrement` e banco IndexedDB v3 com migração (BUG-01)
- [x] 03-02-PLAN.md — 429 vira erro retentável e `sincronizar()` respeita `Retry-After` (BUG-02, depende de 03-01)
- [x] 03-03-PLAN.md — `OfflineBar` mostra e descarta itens `permanente` (BUG-02)
- [x] 03-04-PLAN.md — Visão geral com mês todo zerado sem "fecha o mês com economia" (BUG-03)
**UI hint**: yes

### Phase 4: Refatoração do Backend
**Goal**: O backend sobe de forma explícita e previsível, e nenhum PATCH ou rota versionada depende de convenção silenciosa
**Depends on**: Phase 2
**Requirements**: DEBT-01, DEBT-02, DEBT-03, DEBT-04, TEST-05
**Success Criteria** (what must be TRUE):
  1. `import app.main` num REPL não migra o banco nem lê segredos; `desktop.py` e `android.py` chamam a inicialização explicitamente e os quatro modos continuam subindo
  2. `test_desktop_modo.py` verifica comportamento (sem `inspect.getsource`) e `test_desktop_boot.py` também passa isolado
  3. A suíte do backend passa em ordem aleatória, com `-p no:randomly` e com `-k` isolando os testes de desktop
  4. Todo PATCH que monta `UPDATE ... SET` usa lista de colunas permitidas ou o helper único, e um teste com chave injetada falha se uma coluna não permitida for aceita
  5. Um teste varre `app.routes` e falha se uma rota mutável de tabela versionada não exigir `If-Match`
**Plans**: 6/6 plans complete

Plans:
- [x] 04-01-PLAN.md — Helper `montar_set` + `ColunaNaoPermitida` e os PATCH de categorias, compromissos, metas e itens com teste de chave injetada (DEBT-03)
- [x] 04-02-PLAN.md — Teste closed-world que varre as rotas (`iter_route_contexts`) e exige `If-Match` nas 26 rotas registradas, com exceções documentadas e backlog (DEBT-04, TEST-05)
- [x] 04-03-PLAN.md — Retrato de segredos lazy e fail-closed (`segredos.py`); `auth` e `cripto` deixam de resolver segredos no import (DEBT-01)
- [x] 04-04-PLAN.md — Os 6 sítios restantes de `UPDATE ... SET` (lote, contas, regras, transferências, variáveis), schema e guarda por AST (DEBT-03)
- [x] 04-05-PLAN.md — `inicializar()` explícito: `import app.main` sem efeitos, `lifespan`/`desktop.py`/`android.py` chamam o boot, guarda do desktop tardia e VAPID lazy (DEBT-01)
- [x] 04-06-PLAN.md — Testes de desktop independentes de ordem e comportamentais, `pytest-randomly` pinado com hash e CI em três passos (DEBT-02, TEST-05)

### Phase 5: Endurecimento de Autenticação e API
**Goal**: Contas, segredos e respostas do backend não permitem que um token roubado, um atacante ou o provedor de IA exponham ou tranquem os dados do dono
**Depends on**: Phase 4
**Requirements**: SEC-01, SEC-02, SEC-03, SEC-04, SEC-06, SEC-07
**Success Criteria** (what must be TRUE):
  1. Desativar o MFA sem senha ou fator vigente além do TOTP é recusado, e há teste do fluxo `/auth/mfa/*`
  2. Um atacante que esgota o limite por IP de `/auth/login` não impede o dono de entrar de outro IP, e o 429 traz `Retry-After`
  3. Subir o backend sem `FINCONTROL_ENV` em ambiente de produção falha com mensagem clara
  4. Após a migration aditiva `024`, `totp_secret` fica cifrado em repouso, o login com MFA de uma conta existente continua funcionando e o teste de migração usa cópia de banco
  5. Erros do provedor de IA chegam ao cliente como mensagens fixas e o detalhe aparece só no log do servidor
  6. `/api/auth/status` e `/api/auth/webauthn/status` não revelam se há conta ou passkey, e o feed `/calendar/{token}.ics` devolve 429 acima do limite
**Plans**: 8/8 plans complete

Plans:
- [x] 05-01-PLAN.md — `FINCONTROL_ENV` obrigatório: `segredos.ambiente()`, recusa no boot, conftest/README/.env.example/apk-teste em `dev` explícito (SEC-03)
- [x] 05-02-PLAN.md — Erros da IA com mensagem fixa e detalhe sanitizado só no log (12 rotas) + feed `.ics` limitado a 10/min (SEC-06, SEC-07)
- [x] 05-03-PLAN.md — `totp_secret` cifrado em repouso: `totp_segredo.py`, backfill no boot, `setup_user`, falha fechada com chave trocada e 503 com recuperação por modo (SEC-04)
- [x] 05-04-PLAN.md — Passkey opaca: `login/begin` uniforme com id-isca, `webauthn/status` constante e Login sem `temPasskey` (SEC-07)
- [x] 05-05-PLAN.md — Teto de login só por IP, desativar MFA com senha + TOTP (backend) e status/login opacos em produção (SEC-01, SEC-02, SEC-07)
- [x] 05-06-PLAN.md — Migration `024` com gatilhos que impedem recriar o TOTP em texto plano (SEC-04)
- [x] 05-07-PLAN.md — Config pede a senha atual ao desativar o MFA e `mfaAlterar` a envia (SEC-01)
- [x] 05-08-PLAN.md — Documentação (pré-deploy da chave Fernet, rollback, recuperação do 2FA por modo, CHANGELOG) e bateria final da fase (SEC-01..04, 06, 07)

### Phase 6: Cadeia de Deploy, Release e Sidecar
**Goal**: Nenhum deploy, build de release ou sidecar desktop consegue sair inseguro, adulterado ou com versão inconsistente
**Depends on**: Phase 4
**Requirements**: SEC-05, SEC-08, SEC-09, SEC-10, SEC-11, SEC-12
**Success Criteria** (what must be TRUE):
  1. `deploy/preflight.sh` falha sem `FINCONTROL_BACKUP_PUBKEY` e `deploy/deploy.sh` instala com `pip install --require-hashes -r requirements.lock`
  2. O repositório tem `dependabot.yml` cobrindo actions, cargo, npm e pip
  3. `TAURI_SIGNING_PRIVATE_KEY` só está no ambiente do passo do `tauri build`; `pip install` e PyInstaller do sidecar rodam sem a chave
  4. `tauri build` usa `--locked`, o job `release` falha quando a tag difere de `VERSION` ou `Cargo.toml`, e `latest-json.mjs` falha quando uma plataforma se repete
  5. O sidecar no Windows liga a porta com `SO_EXCLUSIVEADDRUSE` e a prova de `/api/health` amarra a porta ao nonce
**Plans**: 6/6 plans executed (verification deferred)

Plans:
- [x] 06-01-PLAN.md — Preflight exige a chave `age` e deploy instala o lock com `--require-hashes`; README/.env.example com backup+restore antes do deploy (SEC-05, SEC-08)
- [x] 06-02-PLAN.md — `dependabot.yml` nos 4 ecossistemas e trava por teste do escopo da chave de assinatura no `release.yml` (SEC-09, SEC-10)
- [x] 06-03-PLAN.md — `tauri build --locked`, `versao.sh` sincronizando o `Cargo.lock`, portão tag×VERSION travado e `latest-json.mjs` falhando em plataforma repetida (SEC-11)
- [x] 06-04-PLAN.md — Sidecar Python: `criar_socket` com bind exclusivo no Windows, `Server.run(sockets=[...])` e prova HMAC com `{porta}:{nonce}` (SEC-12)
- [x] 06-05-PLAN.md — Verificadores Rust/Kotlin/smoke da prova com porta, recusa do protocolo antigo e 2º bind falhando; verificação humana do APK `local` (SEC-12)
- [x] 06-06-PLAN.md — CHANGELOG/AGENTS/README/TAREFAS e bateria final da fase com `06-VALIDATION.md` (SEC-05, SEC-08..SEC-12)

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 (3 e 4 são independentes entre si; 5 e 6 só dependem de 4)

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Higiene de Planejamento e Gates de Qualidade | 3/3 | Complete    | 2026-12-19 |
| 2. Rede de Testes | 8/8 | Complete    | 2026-12-19 |
| 3. Bugs Conhecidos do Cliente | 4/4 | Executed (verification deferred) | - |
| 4. Refatoração do Backend | 6/6 | Complete    | 2026-12-20 |
| 5. Endurecimento de Autenticação e API | 8/8 | Complete    | 2026-12-20 |
| 6. Cadeia de Deploy, Release e Sidecar | 6/6 | Executed (verification deferred) | - |
