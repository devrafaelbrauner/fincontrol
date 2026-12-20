---
milestone: v1
milestone_name: "Endurecimento"
audited: 2026-12-20T18:00:00Z
audited_head: 36e7dd017b261bb2dee64c224639b9f8be222d3e
status: tech_debt
scores:
  requirements: 28/29   # 28 satisfied, 1 partial (SEC-12: Windows real pendente); 0 unsatisfied, 0 orphaned
  phases: 4/6           # 4 passed; fases 3 e 6 com verificação humana adiada (nenhum gap de código)
  integration: 14/14    # conexões entre fases verificadas; 0 BROKEN, 5 avisos (ver abaixo)
  flows: 5/5            # completos em nível automatizado; trechos de ambiente real ficam nos itens humanos
gaps:  # Critical blockers
  requirements: []
  integration: []
  flows: []
tech_debt:
  - phase: 01-higiene-de-planejamento-e-gates-de-qualidade
    items:
      - "01-VALIDATION.md em status draft (Nyquist NOT-VALIDATED): rodar /gsd:validate-phase 1"
      - "SC3 ('passam na main'): a evidência de CI vem do PR #106; nada disso está na origin/main ainda (ver delivery_risk)"
  - phase: 02-rede-de-testes
    items:
      - "02-VALIDATION.md em draft (NOT-VALIDATED)"
      - "SUMMARY 02-06 e 02-07 sem `requirements-completed` (TEST-04): verificado manualmente, só bookkeeping"
      - "`/analisar` do importador sem teto de linhas (só /confirmar tem MAX_LINHAS); a fronteira de 10 MiB é provada com a constante monkeypatchada"
  - phase: 03-bugs-conhecidos-do-cliente
    items:
      - "03-VALIDATION.md em draft (NOT-VALIDATED)"
      - "Retry-After do 429 não é legível cross-origin (CORSMiddleware sem expose_headers; confirmado em execução: access-control-expose-headers ausente): apps nativos usam o padrão de 60 s. O mesmo vale para o 429 de /auth/login (SEC-02), que o cliente trata só como mensagem"
      - "`atualizarItem` (leitura-depois-escrita de status) documentado em fila.ts como risco residual"
  - phase: 04-refatoracao-do-backend
    items:
      - "04-VALIDATION.md em draft (NOT-VALIDATED)"
      - "SUMMARY 04-01 e 04-04 sem `requirements-completed` (DEBT-03): verificado manualmente por mutação (VERIFICATION)"
  - phase: 05-endurecimento-de-autenticacao-e-api
    items:
      - "05-VALIDATION.md em draft (NOT-VALIDATED)"
      - "SUMMARY 05-01..05-04 sem `requirements-completed` (SEC-03/04/06/07 só aparecem no 05-08): bookkeeping"
      - "Sem balde global de login: IPs rotativos geram N×5 verificações Argon2/min (risco aceito no CONTEXT)"
      - "Backups/cópias anteriores à migration 024 mantêm o TOTP em texto plano (documentado; no desktop/Android a cópia pre-migracao-*.db é o único caminho de recuperação)"
      - "login/begin em produção devolve 500 se FINCONTROL_WEBAUTHN_RP_ID não estiver definido (anterior à fase, uniforme com e sem conta)"
  - phase: 06-cadeia-de-deploy-release-e-sidecar
    items:
      - "SUMMARY 06-02, 06-04, 06-05, 06-06 sem `requirements-completed` (SEC-09, SEC-10, SEC-12): bookkeeping"
      - "release.yml instala o sidecar com `pip install -r backend/requirements-desktop.txt` (sem lock/hash; `pyinstaller>=6,<7`); o gate 'Locks em dia' e o SEC-08 só cobrem requirements*.lock da VPS e do CI. Lacuna adjacente à cadeia de suprimentos do binário assinado"
      - "Smoke do sidecar do release.yml só roda em tag: nunca executou no Windows real (testes locais cobrem o ramo Windows com fábrica de socket falsa; `cargo test --locked` no runner windows-latest passa no PR #112)"
      - "RuntimeBackend.kt (prova com porta) sem teste automatizado; conferido por leitura e pelo vetor de referência"
      - "PR do Dependabot em pip só atualiza requirements*.txt: o gate 'Locks em dia' falha o PR até os locks serem regenerados (registrado em TAREFAS_PENDENTES.md)"
      - "min-release-age do npm é ignorado pelo npm 10 (frontend/.npmrc); wheels-android.yml:93 acusa SC2035 (info) no actionlint, pré-existente"
  - phase: milestone-bookkeeping
    items:
      - "REQUIREMENTS.md: BUG-01..03 e SEC-05, SEC-08..SEC-12 ainda `[ ]` / Pending, embora verificados (fases 3 e 6 nunca passaram por phase.complete)"
      - "ROADMAP.md: fases 3 e 6 com `[ ]`, planos 03-0x/06-0x desmarcados e Progress '0/0 Not started'"
      - "STATE.md: 'Current focus: Phase 2', completed_phases 4, status verifying; `.planning/state.json` não rastreado"
deferred_human_verification:
  - phase: 3
    state: verification_deferred_human
    resume: "/gsd-verify-work 3"
    items:
      - "UAT 2: OfflineBar com item `permanente` (forçar 422 no replay) nos dois temas; bloco 'recusadas', Descartar → Sim, descartar / Cancelar, lista com rolagem acima de 40vh, alvos de 44px em touch, toast"
      - "UAT 3: upgrade IndexedDB v2→v3 com duas abas em navegador/WebView real (aba antiga fecha por onversionchange, nenhuma escrita sobrescrita, pendentes preservados)"
      - "(UAT 1, Visão geral zerada nos dois temas: já PASSOU)"
  - phase: 6
    state: verification_deferred_human
    resume: "/gsd-verify-work 6"
    items:
      - "Windows real: bump com scripts/versao.sh e tag de pré-release vX.Y.Z-rc.N para rodar o passo 'Smoke do backend' (health, prova HMAC porta:nonce, 2º bind recusado com WSAEACCES, 401/200, saída com EOF)"
      - "APK `local` num aparelho Android: backend embutido chega a `pronto` (RuntimeBackend.saudavel confere HMAC com $porta:$nonce)"
      - "Deploy real numa VPS: age instalado, FINCONTROL_BACKUP_PUBKEY no backend/.env, backup+restore testado, `deploy/deploy.sh` com --require-hashes em Python 3.12; sem a chave aborta antes do git pull"
      - "Dependabot no GitHub após o merge: 4 ecossistemas sem erro de configuração"
delivery_risk:
  - "Nenhuma das 6 fases está na origin/main. 201 commits locais à frente; origin/main = 873ac53 (#111). PRs abertos #106..#110 e #112 todos com base `main`, cumulativos (gsd/phase-N contém a N-1) e `gsd/phase-6` == main local (36e7dd0)."
  - "A premissa 'gsd/phase-1..5 predatam o merge do #111' NÃO se confirma hoje: `git merge-base --is-ancestor origin/main origin/gsd/phase-N` é verdadeiro para N=1..6, `behind 0` em todos, e os 6 PRs estão MERGEABLE/CLEAN com backend, frontend, tauri, secrets e cargo-audit verdes (Security incluso, que falhava antes do #111)."
  - "Risco real é a forma do merge: como cada PR é prefixo do seguinte com base na main, fazer squash do #106 e depois tentar #107 gera conflito em tudo; mesclar fora de ordem idem. Recomendado: mesclar só o #112 (que já contém as fases 1–6) e fechar #106–#110, ou mesclar em ordem com merge commit (sem squash)."
  - "#112 ainda se chama 'WIP até 06-06', embora o 06-06 esteja feito; atualizar título/descrição antes de mesclar."
  - "Mudanças com impacto operacional no primeiro deploy/release depois do merge: preflight exige `age` + chave pública na VPS antes do git pull; backend recusa subir sem FINCONTROL_ENV (VPS); app desktop e APK `local` precisam ser regerados juntos (protocolo de prova mudou); VERSION segue 1.2.1 e o guard exige tag == VERSION == espelhos, então um release novo precisa de `versao.sh patch|minor` antes da tag."
nyquist:
  compliant_phases: [6]
  partial_phases: []
  not_validated_phases: [1, 2, 3, 4, 5]
  missing_phases: []
  overall: "NOT-VALIDATED (fases 1–5 com VALIDATION.md em draft; fase 6 validated/compliant)"
---

# Milestone v1 (Endurecimento) — Audit

**Status recomendado: `tech_debt`** (sem bloqueios; itens de verificação humana adiados nas fases 3 e 6, mais dívida de bookkeeping e de entrega).
**HEAD auditado:** `36e7dd0` (main local == origin/gsd/phase-6). **Data:** 2026-12-20.

Nenhum requisito `unsatisfied` ou órfão, nenhuma conexão entre fases quebrada, nenhum fluxo interrompido. O que impede `passed` é: (1) dois estados `verification_deferred_human` reais (fases 3 e 6, com itens que só um navegador/Windows/Android/VPS reais respondem), (2) o bookkeeping do GSD desatualizado (checkboxes/ROADMAP/STATE), e (3) nada ter chegado à `origin/main` ainda.

## 1. Fases (VERIFICATION.md)

| Fase | Status | Score | Gaps | Observações |
|------|--------|-------|------|-------------|
| 1 Higiene e gates | passed | 4/4 | nenhum | CI do PR #106 verde (resolução humana registrada) |
| 2 Rede de testes | passed | 5/5 | nenhum | Mutações provam que os testes falham quando o comportamento muda |
| 3 Bugs do cliente | human_needed | 4/4 | nenhum | `03-UAT.md`: 1 passou, 2 e 3 pendentes; 3 itens humanos (aparência, IDB real) |
| 4 Refatoração do backend | passed (re-verificação) | 5/5 | fechado: vazamento de `compromissos` sob semente 7 | `-p no:randomly`, sementes 41/42 e 1–30 verdes |
| 5 Auth e API | passed | 6/6 | nenhum | Verificada com uvicorn real, banco pré-024 em cópia, 10 mutações detectadas |
| 6 Deploy/release/sidecar | human_needed | 8/9 | nenhum (1 `behavior_unverified`) | SEC-12: bind exclusivo no Windows só com fábrica falsa |

Anti-padrões: nenhum `TBD/FIXME/XXX/TODO/PLACEHOLDER` bloqueante em nenhuma VERIFICATION. Fases 3 e 6 ficaram sem `phase.complete`, por isso os checkboxes não foram marcados.

## 2. Requisitos — referência cruzada em 3 fontes

Fontes: (A) tabela de rastreabilidade/checkbox do `REQUIREMENTS.md`; (B) tabela de requisitos da `VERIFICATION.md`; (C) `requirements-completed` dos SUMMARYs (`gsd-tools query summary-extract`, união por requisito). Cobertura: 29/29 mapeados, 0 órfãos.

| REQ | Fase | A: checkbox | B: VERIFICATION | C: SUMMARY | Final |
|-----|------|-------------|-----------------|------------|-------|
| PLAN-01, PLAN-02 | 1 | [x] | satisfied | 01-01 | satisfied |
| DEBT-05, DEBT-06 | 1 | [x] | satisfied | 01-02/03 | satisfied |
| TEST-01, TEST-02, TEST-03, TEST-06 | 2 | [x] | satisfied | 02-01/02/03/04/05/08 | satisfied |
| TEST-04 | 2 | [x] | satisfied | **ausente** (02-06, 02-07 sem o campo) | satisfied (verificado manualmente; falta só o frontmatter) |
| BUG-01, BUG-02, BUG-03 | 3 | **[ ] Pending** | satisfied (fase `human_needed`) | 03-01..04 | satisfied; marcar checkbox; aparência/IDB real adiados |
| DEBT-01, DEBT-02, DEBT-04, TEST-05 | 4 | [x] | satisfied | 04-02/03/05/06 | satisfied |
| DEBT-03 | 4 | [x] | satisfied | **ausente** (04-01, 04-04) | satisfied (mutação A/B nos 10 sítios; falta frontmatter) |
| SEC-01, SEC-02, SEC-03, SEC-04, SEC-06, SEC-07 | 5 | [x] | satisfied | 05-05/06/07/08 | satisfied |
| SEC-05, SEC-08, SEC-11 | 6 | **[ ] Pending** | satisfied | 06-01, 06-03 | satisfied; marcar checkbox |
| SEC-09, SEC-10 | 6 | **[ ] Pending** | satisfied | **ausente** (06-02) | satisfied (schema + mutantes verificados; falta frontmatter e checkbox) |
| SEC-12 | 6 | **[ ] Pending** | NEEDS HUMAN (8/9, `behavior_unverified: 1`) | **ausente** (06-04, 06-05) | **partial**: Python/Rust/Kotlin/smoke wired e `cargo test` verde, bind exclusivo real no Windows e APK no aparelho pendentes |

Resultado do FAIL gate: nenhum `unsatisfied`/`orphaned`, portanto não força `gaps_found`. Divergências de checkbox: `[ ]` para trabalho verificado em BUG-01..03, SEC-05, SEC-08..SEC-12 (corrigir ao fechar as fases 3 e 6; SEC-12 só deve ser marcado após o item humano do Windows).

## 3. Integração entre fases (verificada em execução, não só por grep)

| # | Conexão | Status | Evidência |
|---|---------|--------|-----------|
| 1 | Fase 4 `inicializar()` ↔ `lifespan` (VPS), `desktop.main()`, `android.iniciar()` | WIRED | `inicializacao.py` lido; `test_boot_sem_efeitos`, `test_desktop_boot`, `test_android_boot` verdes |
| 2 | Fase 4 retrato de segredos (`segredos.py`) ↔ fase 5 `FINCONTROL_ENV` obrigatório | WIRED | `_validar_ambiente` recusa antes de `migrate()`; modo embutido isento; `test_segredos` e `test_boot_sem_efeitos` verdes; E2E em dev sobe com `FINCONTROL_ENV=dev` |
| 3 | Fase 5 backfill do TOTP cifrado (`inicializar` após `migrate`) ↔ boot desktop/Android | WIRED | `_cifrar_totp_legado()` roda dentro de `inicializar()`, depois do backup pré-migração e antes da limpeza do ambiente; `test_totp_cifrado` verde |
| 4 | Fase 5 `/auth/status` e `/auth/webauthn/status` opacos ↔ `Login.tsx`/`contaConfigurada` | WIRED | Front só usa `configurado` (constante `true` em produção), sem `temPasskey`; `Login.test.tsx` e `main.test.tsx` verdes; E2E dev: `configurado` false→true após cadastro |
| 5 | Fase 5 desativar MFA com senha ↔ `Config.tsx`/`mfaAlterar` | WIRED | E2E real: sem senha 403 "Confirme com a senha atual", senha errada 403, `mfaAlterar` envia `{codigo, senha}`; 403 não derruba a sessão |
| 6 | Fase 5 login 429 + `Retry-After` ↔ fase 3 429/`Retry-After` do `sincronizar()` | WIRED (independentes, sem conflito) | Login usa `postAuth`→`buscar` direto; o guarda `naoAntesDe`/timer vivem só em `executarDaFila`/`sincronizar` e só leem o header de itens da fila. Nenhuma rota de `ENFILEIRAVEIS` tem limiter, nem rotas `/auth` entram na fila (`podeEnfileirar`). Rajada real: 401×3 depois 429 com `retry-after: 60` |
| 7 | Fase 5 403 (`mfa/desativar`) ↔ drain da fila (401/403 = renovar e repetir) | WIRED (sem interação) | `/auth/mfa/*` não é enfileirável; nenhuma rota enfileirável ganhou 403 novo |
| 8 | Fase 3 `Retry-After` ↔ CORS do backend | WARNING | `access-control-expose-headers` ausente em execução: apps nativos caem no padrão de 60 s (já registrado em TAREFAS_PENDENTES; afeta também o 429 de login) |
| 9 | Fase 2 harness ↔ fases 4/5 (`limiter_ligado`, `conftest` com `FINCONTROL_ENV=dev` + `inicializar()`) | WIRED | Suíte completa verde em ordem fixa e aleatória; tabela de quem liga/desliga o limiter bate com os testes |
| 10 | Fase 1 gates de lint ↔ código das fases 2–6 | WIRED | `ruff check .` limpo (0.17.7), `eslint --max-warnings 0` limpo, `tsc --noEmit` limpo; `actionlint` limpo em release/testes/security (só `wheels-android.yml:93` SC2035 info pré-existente) |
| 11 | `testes.yml` coerente após edições da fase 6 | WIRED | Passos: locks em dia, `ruff`, `pytest` (aleatório), `pytest -p no:randomly`, `-k desktop`; frontend eslint/tsc/vitest/build; `cargo test --locked`. `uv pip compile` nas cópias: ambos os locks em dia |
| 12 | `release.yml` ↔ `versao.sh` ↔ `VERSION` | WIRED | `versao.sh` (sem argumento) confere package.json, Xcode, Cargo.toml e Cargo.lock = 1.2.1; `guarda` → `build` → `release` encadeados; `--locked` nas 3 invocações do `tauri build`; chave de assinatura só nos 2 passos `tauri build` |
| 13 | Par SEC-12 (Python `prova_de`, `sidecar.rs`, `RuntimeBackend.kt`, smoke do release) | WIRED (estático; runtime Windows/Android pendente) | Todos usam `HMAC-SHA256(token, "{porta}:{nonce}")` e o Rust recusa o protocolo antigo; `test_prova_porta_nonce`, `test_desktop_guard`, `test_segundo_bind_na_porta_do_sidecar_falha` (bind exclusivo real no macOS/Linux do host) verdes; CI do PR #112 com `cargo test --locked` no windows-latest verde |
| 14 | Fase 6 `desktop.main()` (bind antes de importar o app) ↔ fase 4 (`inicializar()` depois do backup, antes da limpeza) ↔ fase 5 (backfill TOTP) | WIRED | Ordem lida em `desktop.py`; porta ocupada sai com 4 sem criar banco (`test_porta_ocupada_sai_com_codigo_4`); smoke e boot desktop rodam sem `FINCONTROL_ENV` por serem modo embutido |

Verificações adicionais: preflight (fase 6) coerente com a fase 5 (`FINCONTROL_ENV=production`, Fernet, chave `age`), rodando antes do `git pull` em `deploy.sh`; `fincontrol.service` usa `--proxy-headers --forwarded-allow-ips 127.0.0.1`, então o teto de login "por IP" (fase 5) vê o IP real do cliente atrás do Caddy (sem isso o limite virava global e trancaria o dono); desktop/Android (`proxy_headers=False`) enxergam todos como 127.0.0.1, o que é aceitável para um único dono local.

**Avisos (não bloqueiam):** (8) Retry-After sem `expose_headers`; sidecar do release instalado sem lock/hash; smoke do release nunca executado (só em tag); PRs empilhados (ver `delivery_risk`); `RuntimeBackend.kt` sem teste automatizado.

## 4. Fluxos E2E

| Fluxo | Resultado | Como foi verificado |
|-------|-----------|--------------------|
| Primeiro acesso em dev | COMPLETO | uvicorn real, `FINCONTROL_ENV=dev`, dados descartáveis: status `configurado:false` → `POST /auth/cadastro` 201 + token → status `true` |
| Login + MFA com TOTP cifrado | COMPLETO | `mfa/iniciar` + `mfa/confirmar` com pyotp; banco guarda só `totp_secret_enc` (`gAAAAA…`) e o segredo em claro não aparece no arquivo `.db`; login sem código 401 `codigo_totp_necessario`; com código de outra janela 200 + token; desativar sem senha/senha errada 403. (Reuso do código do `confirmar` dá 401: proteção de replay funcionando) |
| Escrita offline → sync → 429 → retry | COMPLETO (automatizado) | `api.test.ts` (guarda, único timer, padrão de 60 s, item como `erro` nunca `permanente`), `offline.test.ts`, `banco.idb.test.ts` (fake-indexeddb), `OfflineBar.test.tsx`; falta só o motor IndexedDB real (item humano da fase 3) |
| Boot desktop com scrub de segredos e prova de health | COMPLETO (host) | `test_desktop_boot` (sidecar real por subprocesso: health+prova, 401/200, EOF em ≤3 s, segredos fora da saída e do app-data, porta ocupada = 4, 2º bind falha), `test_desktop_modo` (scrub de env), `test_android_boot`; Windows/APK reais pendentes (item humano da fase 6) |
| Preflight/deploy da VPS | COMPLETO (scripts) | `test_deploy_scripts` e `test_cadeia_release` verdes; replays da fase 6 (6 cenários de preflight, `pip install --require-hashes` em venv 3.12 novo); VPS real pendente |

## 5. Suítes completas (executadas nesta auditoria, HEAD 36e7dd0)

| Suíte | Comando | Resultado |
|-------|---------|-----------|
| Backend, ordem fixa | `/tmp/fcvenv12/bin/python -m pytest -q -p no:randomly` | **1076 passed, 1 skipped** (74 s) |
| Backend, ordem aleatória | `/tmp/fcvenv12r/bin/python -m pytest -q -p randomly -p no:cacheprovider --randomly-seed=20260` (pytest-randomly 5.1.0 ativo) | **1076 passed, 1 skipped** (74 s) |
| Backend, bateria de boot/release | `--randomly-seed=99` em `test_desktop_boot`, `test_android_boot`, `test_boot_sem_efeitos`, `test_segredos`, `test_totp_cifrado`, `test_prova_porta_nonce`, `test_desktop_guard`, `test_cadeia_release`, `test_deploy_scripts`, `test_release_versao`, `test_versao` | **271 passed** |
| Frontend | `npx vitest run` | **27 arquivos, 332 passed** |
| Lint/tipos | `ruff check .`; `npm run lint`; `npx tsc --noEmit`; `actionlint` (3 workflows) | todos limpos |

O skip é o mesmo em ambas as ordens (1 skipped). Nada foi alterado em arquivo rastreado; a E2E usou banco descartável em /tmp.

## 6. Nyquist

| Fase | VALIDATION.md | Classe | Ação |
|------|---------------|--------|------|
| 1–5 | existe, `status: draft`, `nyquist_compliant: false` | NOT-VALIDATED | `/gsd:validate-phase 1` … `5` (cobertura a reconciliar; não é falha de conformidade) |
| 6 | `status: validated`, `nyquist_compliant: true` | COMPLIANT | — |

## 7. Recomendação

`tech_debt`: aceitável concluir o marco depois de (a) fechar o bookkeeping e (b) decidir como mesclar, sem exigir fases de correção.

1. Fechar as verificações humanas adiadas quando houver os ambientes: `/gsd-verify-work 3` (UAT 2 e 3) e `/gsd-verify-work 6` (Windows rc, APK, VPS, Dependabot). SEC-12 e o checkbox de BUG-01 só devem virar "completo" depois disso (ou aceitar o adiamento explicitamente).
2. Atualizar `REQUIREMENTS.md` (BUG-01..03, SEC-05, SEC-08..11 já; SEC-12 após o Windows), `ROADMAP.md` (fases 3 e 6) e `STATE.md`; completar o `requirements-completed` dos 12 SUMMARYs sem o campo, ou aceitar a lacuna.
3. Entrega: mesclar o PR #112 (já contém tudo e está verde) e fechar #106–#110, ou mesclar em ordem com merge commit; retitular o #112. Depois, bump de versão, tag `-rc.N` para exercitar o smoke do Windows e só então o release final; no primeiro deploy, instalar `age` e a chave pública antes.
4. Dívida opcional (backlog): lock com hash para `requirements-desktop.txt`, `expose_headers=["Retry-After"]` no CORS, teto de linhas no `/analisar`, `/gsd:validate-phase` das fases 1–5.

## 8. Resolved by cleanup (2026-12-20)

Higiene de planejamento aplicada depois da auditoria; nenhum código, teste ou produção foi alterado.

**Sincronizado**
- `requirements-completed` adicionado aos 12 SUMMARYs que não tinham o campo: 02-06, 02-07 (TEST-04); 04-01, 04-04 (DEBT-03); 05-01 (SEC-03), 05-02 (SEC-06, SEC-07), 05-03 (SEC-04), 05-04 (SEC-07); 06-02 (SEC-09, SEC-10); 06-04, 06-05 (SEC-12); 06-06 (SEC-05, SEC-08..SEC-12). Todos passam em `summary-extract --fields requirements_completed`. SEC-12 aparece nos SUMMARYs 06-04/05/06 pelo código entregue, com comentário de que o requisito segue parcial.
- `REQUIREMENTS.md`: BUG-01, BUG-02, BUG-03, SEC-05, SEC-08, SEC-09, SEC-10 e SEC-11 em `[x]` / Complete (checklist e rastreabilidade). SEC-12 continua `[ ]`, status "Partial (verificacao humana pendente)".
- `ROADMAP.md`: fases 3 e 6 com plano 4/4 e 6/6, checkboxes dos planos marcados, status `Executed (verification deferred)`. As fases **não** foram marcadas como Complete.
- PR #112 retitulado para "security: fase 6 — deploy, release e sidecar" e comentado com a ordem de merge recomendada.

**Continua em aberto**
- Fase 3 (`verification_deferred_human`, retomar com `/gsd-verify-work 3`): UAT 2 (OfflineBar com item `permanente`, nos dois temas) e UAT 3 (upgrade IndexedDB v2→v3 com duas abas em navegador/WebView real). UAT 1 já passou.
- Fase 6 (`verification_deferred_human`, retomar com `/gsd-verify-work 6`): smoke do sidecar no Windows real via tag `vX.Y.Z-rc.N`; APK `local` em aparelho Android; deploy real numa VPS (age, `FINCONTROL_BACKUP_PUBKEY`, backup+restore, `--require-hashes`); conferência do Dependabot no GitHub após o merge.
- SEC-12: parcial até o item do Windows real (e o APK) ser verificado.
- `STATE.md` (não alterado de propósito) e `.planning/state.json` não rastreado.
- PRs empilhados #106..#110 e #112: mesclar só o #112 (contém as fases 1–6 e a origin/main) e fechar #106..#110, ou mesclar em ordem com merge commit (sem squash).
- Bump de `VERSION` (segue 1.2.1; release novo exige `scripts/versao.sh patch|minor` antes da tag).
- Dívida restante: `01..05-VALIDATION.md` em draft (Nyquist), lock com hash do `requirements-desktop.txt`, `expose_headers=["Retry-After"]`, teto de linhas no `/analisar`.
