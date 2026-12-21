---
milestone: v1
milestone_name: "Endurecimento"
audited: 2026-12-21T12:00:00Z
audited_head: 0624b2f72d2fe66f14b742aad8091b0283c584e5
status: passed
scores:
  requirements: 29/29   # 29 satisfied; 0 partial, 0 unsatisfied, 0 orphaned (SEC-12 partial -> satisfied)
  phases: 6/6           # 6 VERIFICATION.md com status passed
  integration: 15/15    # conexoes entre fases verificadas; 0 BROKEN, avisos nao bloqueantes (ver abaixo)
  flows: 5/5            # completos; trechos de ambiente real ficam como divida aceita
gaps:  # Critical blockers
  requirements: []
  integration: []
  flows: []
tech_debt:
  - phase: accepted-human-verification
    items:
      - "APK `local` em aparelho Android: RuntimeBackend.saudavel confere HMAC `$porta:$nonce` so por leitura e vetor de referencia (aceito como divida, TAREFAS_PENDENTES.md)"
      - "Deploy real numa VPS (age, FINCONTROL_BACKUP_PUBKEY, backup+restore, deploy.sh --require-hashes): coberto por scripts/replays, nao por VPS real (aceito)"
      - "Dependabot no GitHub apos o merge: schema valido, 4 ecossistemas nao observados em execucao; PR de pip falha o gate 'Locks em dia' ate regenerar locks (aceito)"
      - "RELEASES_PAT ausente: o job `release` do run 50734487868 falhou so em 'Publicar no repositorio publico de releases' (nada publicado); configurar o secret antes de um release real"
  - phase: 01-higiene-de-planejamento-e-gates-de-qualidade
    items:
      - "01-VALIDATION.md em status draft (Nyquist NOT-VALIDATED): /gsd:validate-phase 1"
  - phase: 02-rede-de-testes
    items:
      - "02-VALIDATION.md em draft"
      - "`/analisar` do importador sem teto de linhas (so /confirmar tem MAX_LINHAS)"
  - phase: 03-bugs-conhecidos-do-cliente
    items:
      - "03-VALIDATION.md em draft"
      - "Retry-After do 429 nao e legivel cross-origin (CORSMiddleware sem expose_headers): apps nativos usam o padrao de 60 s; vale tambem para o 429 de /auth/login"
      - "`atualizarItem` (leitura-depois-escrita de status) documentado em fila.ts como risco residual"
      - "Sem teste para o guarda RESULTADO_OUTRA_ABA em sincronizar() (api.test.ts cobre o drain; a identidade do resultado neutro que evita agendarRetry so e exercitada via travaEntreAbas.test.ts)"
      - "AvisoSair: se a outra aba segura a trava, `sincronizar()` devolve o resultado neutro e, com a fila ainda cheia, o modal diz 'o servidor devolveu erro' (texto enganoso; nao ha perda nem logout, so mensagem)"
  - phase: 04-refatoracao-do-backend
    items:
      - "04-VALIDATION.md em draft"
  - phase: 05-endurecimento-de-autenticacao-e-api
    items:
      - "05-VALIDATION.md em draft"
      - "Sem balde global de login: IPs rotativos geram N x 5 verificacoes Argon2/min (risco aceito no CONTEXT)"
      - "Backups anteriores a migration 024 mantem o TOTP em texto plano (documentado)"
      - "login/begin em producao devolve 500 se FINCONTROL_WEBAUTHN_RP_ID nao estiver definido (anterior a fase)"
  - phase: 06-cadeia-de-deploy-release-e-sidecar
    items:
      - "release.yml instala o sidecar com `pip install -r backend/requirements-desktop.txt` (sem lock/hash; pyinstaller>=6,<7): lacuna na cadeia de suprimentos do binario assinado"
      - "RuntimeBackend.kt sem teste automatizado"
      - "min-release-age do npm ignorado pelo npm 10; wheels-android.yml:93 SC2035 (info) pre-existente"
  - phase: milestone-bookkeeping
    items:
      - ".planning/state.json nao rastreado; STATE.md/ROADMAP.md podem ser fechados por /gsd:complete-milestone"
delivered_risk_note: see delivery_risk
deferred_human_verification: []   # os 3 itens da fase 6 e as UATs da fase 3 foram resolvidos (3: UAT 3/3) ou aceitos como divida (acima)
delivery_risk:
  - "Nada das 6 fases esta na origin/main ainda. PRs #106..#110 e #112 sao cumulativos (cada gsd/phase-N contem a N-1) com base `main`: squash do #106 seguido de #107 conflita em tudo. Mesclar SO o #112 (contem as fases 1-6) e fechar #106-#110 (ou mesclar em ordem com merge commit, sem squash)."
  - "Primeiro deploy/release depois do merge: preflight exige `age` + chave publica antes do git pull; backend recusa subir sem FINCONTROL_ENV na VPS; desktop e APK `local` precisam ser regerados juntos (protocolo de prova mudou); VERSION segue 1.2.1 e a guarda exige tag == VERSION == espelhos, entao release novo precisa de `scripts/versao.sh patch|minor` antes da tag; secret RELEASES_PAT precisa existir."
nyquist:
  compliant_phases: [6]
  partial_phases: []
  not_validated_phases: [1, 2, 3, 4, 5]
  missing_phases: []
  overall: "NOT-VALIDATED (fases 1-5 com VALIDATION.md em draft; fase 6 validated). Divida aceita, nao bloqueia"
---

# Milestone v1 (Endurecimento) — Re-audit

**Status: `passed`** — 0 gaps criticos, 0 requisitos nao satisfeitos, 0 orfaos. A divida abaixo foi aceita explicitamente e nao bloqueia.
**HEAD auditado:** `0624b2f` (delta desde o audit anterior `36e7dd0`). **Data:** 2026-12-21.

Mudancas desde o audit de `36e7dd0` (status `tech_debt`, 28/29): (1) fase 3 ganhou a trava entre abas (`travaEntreAbas.ts`, `drenarEntreAbas` em `api.ts`) apos duplicacao achada em E2E real; UAT 3/3 e 03-VERIFICATION `passed`; (2) fase 6 teve o smoke do sidecar no Windows real aprovado (run Actions **50734487868**, tag `v1.2.1-rc.1`, ja apagada) e 06-VERIFICATION `passed` 9/9, com 3 itens humanos aceitos como divida; (3) bookkeeping (checkboxes, `requirements-completed`) fechado.

## 1. Fases (VERIFICATION.md)

| Fase | Status | Score | Observacoes |
|------|--------|-------|-------------|
| 1 Higiene e gates | passed | 4/4 | |
| 2 Rede de testes | passed | 5/5 | |
| 3 Bugs do cliente | passed | 4/4 | UAT 3/3; trava entre abas verificada em E2E real |
| 4 Refatoracao do backend | passed | 5/5 | |
| 5 Auth e API | passed | 6/6 | |
| 6 Deploy/release/sidecar | passed | 9/9 | SEC-12 provado no Windows real (run 50734487868); 3 itens humanos aceitos como divida |

## 2. Requisitos (29/29)

Fontes: checkbox/tabela do REQUIREMENTS.md, tabela de requisitos das VERIFICATION.md e `requirements-completed` dos SUMMARYs (atualizados na limpeza do audit anterior). Todos os 29 mapeados, nenhum orfao.

| REQ | Fase | Final |
|-----|------|-------|
| PLAN-01, PLAN-02, DEBT-05, DEBT-06 | 1 | satisfied |
| TEST-01..04, TEST-06 | 2 | satisfied |
| BUG-01, BUG-02, BUG-03 | 3 | satisfied (BUG-01 reforcado pela trava entre abas; UAT 3/3) |
| DEBT-01..04, TEST-05 | 4 | satisfied |
| SEC-01..04, SEC-06, SEC-07 | 5 | satisfied |
| SEC-05, SEC-08..SEC-11 | 6 | satisfied |
| **SEC-12** | 6 | **satisfied** (era partial): VERIFICATION truth 8 e 9 ✓; log do passo "Smoke do backend" no Windows real: `guarda ok: prova HMAC de porta:nonce confere, 2º bind recusado, 401 sem token e 200 com token` e `sidecar ok: /api/health 200 com prova, token exigido e saida 0 com o EOF`. APK no aparelho = divida aceita |

Divergencias entre as 3 fontes: nenhuma restante; SEC-12 virou `[x]`/Complete em REQUIREMENTS.md neste commit.

## 3. Integracao entre fases

As 14 conexoes do audit anterior nao foram tocadas pelo delta (que e so frontend/offline + docs; nenhum arquivo de backend, workflow ou tauri mudou): permanecem WIRED. Itens re-verificados: #8 (Retry-After sem `expose_headers`) segue WARNING; #13 (par SEC-12) agora com evidencia de runtime Windows real.

Nova conexao verificada:

| # | Conexao | Status | Evidencia |
|---|---------|--------|-----------|
| 15 | Fila offline (fase 3, BUG-01/02) ↔ trava entre abas ↔ OfflineBar/AvisoSair/main | WIRED | `drenarFila` (sincronizador.ts) tem **um unico chamador**, `sincronizar()` em api.ts:442, que o envolve em `drenarEntreAbas`; nao ha outro caminho que leia/envie a fila. Todos os gatilhos passam por `sincronizar()`: `main.tsx:27,42,124,192` (online, foreground, boot), retry de 429 (`api.ts:417`), `OfflineBar.tsx:75` ("manter minha"), `AvisoSair.tsx:117`. A trava usa `ifAvailable` (nao espera, nao toca na fila), e `drenar` le a fila so depois de concedida; solta em resolve/reject. Sem `navigator.locks` (`gerenteDoNavegador()` -> null) cai direto em `drenar()` (comportamento anterior), coberto em `travaEntreAbas.test.ts`. `RESULTADO_OUTRA_ABA` e congelado e comparado por identidade: nao agenda `agendarRetry` nem toca `naoAntesDe`. Single-flight por aba (`sincronizacaoEmVoo`) preservado. `descartar`/`reativar`/`contar` da OfflineBar nao drenam |

Avisos nao bloqueantes (ver tech_debt): (a) AvisoSair mostra texto de "erro do servidor" se a fila continua cheia porque a outra aba segura a trava (sem perda, sem logout: so sai com fila vazia); (b) guarda `RESULTADO_OUTRA_ABA` em `sincronizar()` sem teste dedicado.

## 4. Fluxos E2E (5/5)

| Fluxo | Resultado | Observacao |
|-------|-----------|------------|
| Primeiro acesso em dev | COMPLETO | audit anterior; backend inalterado |
| Login + MFA com TOTP cifrado | COMPLETO | idem |
| Escrita offline → sync → 429 → retry | COMPLETO | agora tambem com 2 abas: trava evita envio em dobro (E2E real na fase 3, UAT 3/3) |
| Boot desktop com scrub de segredos e prova de health | COMPLETO | agora com Windows real (run 50734487868) |
| Preflight/deploy da VPS | COMPLETO (scripts) | VPS real = divida aceita |

## 5. Suites completas (executadas nesta auditoria, HEAD 0624b2f)

| Suite | Comando | Resultado |
|-------|---------|-----------|
| Backend, ordem fixa | `/tmp/fcvenv12/bin/python -m pytest -q -p no:randomly` (em `backend/`) | **1076 passed, 1 skipped** (64 s) |
| Backend, ordem aleatoria | `/tmp/fcvenv12r/bin/python -m pytest -q -p randomly -p no:cacheprovider --randomly-seed=1` | **1076 passed, 1 skipped** (63 s) |
| Frontend | `npx vitest run` | **28 arquivos, 338 passed** (era 27/332: +`travaEntreAbas.test.ts`, +testes em `api.test.ts`) |
| Lint/tipos | `npm run lint` (eslint --max-warnings 0); `npx tsc -b --noEmit`; `npx tsc --noEmit` | limpos, sem saida de erro |

O delta nao altera backend; contagem identica ao audit anterior. `tsc -b` gerou `tsconfig.tsbuildinfo` (removido; nada rastreado alterado).

## 6. Nyquist

Fases 1-5: VALIDATION.md em `draft` (NOT-VALIDATED); fase 6: `validated`. Divida aceita; nao bloqueia `passed`.

## 7. Divida consolidada e recomendacao

Divida aceita (nao bloqueia): APK local, VPS, Dependabot, RELEASES_PAT ausente, VALIDATION.md draft das fases 1-5, Retry-After sem CORS expose_headers, sidecar sem lock/hashes, RuntimeBackend.kt sem teste, teste do guarda RESULTADO_OUTRA_ABA, mensagem do AvisoSair com a trava ocupada, `/analisar` sem teto de linhas.

Proximos passos: `/gsd:complete-milestone`; entrega: mesclar apenas o #112 e fechar #106-#110; configurar `RELEASES_PAT`, rodar `versao.sh` e tagear; `age` + chave publica antes do primeiro deploy.
