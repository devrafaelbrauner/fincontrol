# FinControl

## What This Is

App pessoal de finanças (single-user, UI e domínio em pt-BR): contas fixas, variáveis, entradas, metas, compromissos, anexos, importação, lembretes/calendário `.ics` e IA via OpenRouter. Um backend FastAPI + SQLite e um bundle React/TypeScript atendem quatro cascas: PWA web (VPS), desktop Tauri 2 (macOS/Windows, backend embutido como sidecar), Capacitor iOS/Android (servidor remoto) e Android `local` (backend embutido via Chaquopy). Versão atual: 1.2.1.

## Core Value

Os dados financeiros do dono ficam corretos, disponíveis e protegidos em todas as plataformas — nenhuma mudança deve perder, corromper ou expor esses dados.

## Requirements

### Validated

<!-- Inferido do mapa do código (.planning/codebase/ARCHITECTURE.md, STACK.md) e do CHANGELOG. -->

- ✓ Cadastro e lançamento de contas fixas, variáveis, entradas, transferências, categorias, contas bancárias, metas, compromissos e regras de automação — existing
- ✓ Valores em centavos (INTEGER) e controle de conflito por versão de linha (If-Match) — existing
- ✓ Autenticação por senha (Argon2) + TOTP, JWT access/refresh com rotação, passkeys (WebAuthn) no modo servidor — existing
- ✓ Lock biométrico na abertura e no resume, tokens no cofre do aparelho (Keychain/Credential Manager/Keystore) — 1.2.0
- ✓ Offline-first no cliente: cache de GET, fila de escrita offline, service worker — existing
- ✓ Anexos, importação de extratos, feed de calendário `.ics`, lembretes agendados e IA (extração/categorização/insights) — existing
- ✓ Desktop Tauri (macOS/Windows) com backend sidecar local e auto-updater assinado — 1.2.0
- ✓ Android com backend embutido (sabor `local`) e sabor `nuvem` — existing
- ✓ Deploy na VPS (Caddy + systemd), backup cifrado offsite com `age`, CI com testes e scanners (semgrep, gitleaks) — existing
- ✓ PLAN-01/02: planejamento reconciliado com o `git log`; `pipeline/` removido — v1
- ✓ DEBT-05/06: `ruff` (backend) e ESLint (frontend) na CI; imports de `main.py` no topo — v1
- ✓ TEST-01..04, TEST-06: `main.test.tsx` próprio, testes de páginas e `AddTransacaoModal`, `/auth/login` com limiter ligado (429 + `Retry-After`), testes diretos de `cripto`/`setup_user`/`gerar_vapid`/`dashboard`/`ics`, importador com OFX/CSV reais e limites — v1
- ✓ BUG-01..03: id atômico na fila offline (IndexedDB v3), itens `permanente` visíveis e descartáveis, 429 retentável com `Retry-After`, Visão geral coerente com mês zerado — v1
- ✓ DEBT-01..04, TEST-05: `import app.main` sem efeitos (`inicializar()` explícito, segredos lazy), helper `montar_set` com colunas permitidas, `If-Match` garantido por varredura de rotas, testes independentes de ordem (`pytest-randomly`) — v1
- ✓ SEC-01..04, 06, 07: desativar MFA exige senha + TOTP, teto de login só por IP, `FINCONTROL_ENV` obrigatório, `totp_secret` cifrado em repouso (migration `024`), erros da IA com mensagem fixa, status de auth opaco e feed `.ics` limitado — v1
- ✓ SEC-05, 08..12: preflight exige a chave `age`, deploy com `--require-hashes`, `dependabot.yml` (4 ecossistemas), chave do updater só no passo do `tauri build`, `--locked` e portão tag × versão, porta exclusiva do sidecar com prova HMAC `porta:nonce` — v1

### Active

<!-- Próximo marco ainda não definido (/gsd:new-milestone). Candidatos abaixo. -->

- [ ] Mesclar o PR #112 (entrega do marco v1) na `main`
- [ ] Configurar o secret `RELEASES_PAT` antes de qualquer release real (o job `release` falhou só em publicar no repositório de releases)
- [ ] Deploy real na VPS: gerar chave `age`, `FINCONTROL_BACKUP_PUBKEY`, backup + restore e `deploy.sh --require-hashes` (hoje coberto só por replays)
- [ ] Provar o APK `local` em aparelho Android (prova HMAC `porta:nonce` só testada por leitura/vetor de referência)
- [ ] Observar o Dependabot em execução após o merge; regenerar locks para o gate "Locks em dia"
- [ ] Fechar as dívidas aceitas: `VALIDATION.md` em draft das fases 1–5, `/analisar` do importador sem teto de linhas, `expose_headers` do CORS para `Retry-After`, texto enganoso do `AvisoSair`
- [ ] Backlog fora do v1: performance, acabamento de UI, plataformas nativas, atualização de dependências, decisão de produto da conta fixa retroativa (PROD-01)

### Out of Scope

- Features novas — este marco é só de endurecimento
- Performance (paginação, índices, I/O de rede segurando SQLite) — fica no backlog
- Acabamento de UI (i18n de validação, vírgula em percentuais, layouts) — fica no backlog
- Plataformas nativas (casca Rust/Kotlin, Android local, tamanho do sidecar, assinatura de código) — fica no backlog
- Atualização de dependências (Capacitor 8.4.3, deepmerge, crate zip, cryptography no Android) — fica no backlog, salvo o que um item de segurança exigir
- Itens que dependem de decisão de produto ou de teste em aparelho real (ex.: passkey no nativo, conferir `sessionStorage` em aparelho) — fora do marco
- Backup/importação em zip (PR #97) e CSP estrita do Tauri (PR #92), ainda drafts — só entram se um item de segurança acima exigir (nenhum exigiu no v1)

## Context

- Brownfield: código mapeado em `.planning/codebase/` (STACK, ARCHITECTURE, STRUCTURE, CONVENTIONS, TESTING, INTEGRATIONS, CONCERNS), mapa de 2026-12-19.
- Fontes de escopo: `.planning/codebase/CONCERNS.md` e `MELHORIAS.md` (backlog com muitos itens `[ ]` abertos e achados não bloqueantes de runs anteriores).
- `TAREFAS_PENDENTES.md` está defasado em relação ao git (PRs #99–#104 mesclados; drafts #92, #96, #97 não estão no código).
- Backend: FastAPI, `sqlite3` cru sem ORM, migrations SQL próprias (001–023), Python 3.12 na CI. Frontend: Vite + React + TS strict, testes com vitest (~193) e pytest (~515, contagem estimada).
- Não existe lint nem formatter no repo; só `tsc --noEmit` e semgrep.
- O Android e o desktop não rodam na CI (só testes Python no host), então parte das provas exige aparelho.

## Current State

v1 "Endurecimento" concluído em 2026-12-23: 6 fases, 29 planos, 29/29 requisitos, auditoria `passed`. Sem features novas; só segurança, bugs, testes e dívida técnica. Escopo ~240 arquivos e ~33,6 mil linhas adicionadas desde a 1.2.1 (inclui planejamento e testes). Dívida aceita registrada em `.planning/milestones/v1-MILESTONE-AUDIT.md` e em `TAREFAS_PENDENTES.md`: provas que exigem aparelho/VPS reais (APK `local`, deploy com `age`, Dependabot em execução), `RELEASES_PAT` ausente e `VALIDATION.md` em draft nas fases 1–5.

## Next Milestone Goals

- Mesclar o PR #112 e fechar o que depende de ambiente real: `RELEASES_PAT`, VPS com `age`, APK `local` em aparelho, Dependabot.
- Quitar a dívida aceita (VALIDATION.md das fases 1–5, teto do `/analisar`, `expose_headers`).
- Definir com `/gsd:new-milestone` se o próximo marco volta ao backlog (performance, UI, plataformas nativas, dependências) ou abre features.

## Constraints

- **Compatibilidade**: manter os quatro caminhos de execução do backend (VPS, desktop sidecar, Android embutido, Capacitor remoto) funcionando — correções não podem quebrar um modo que a CI não cobre
- **Dados**: sem perda de dados nem migração destrutiva; migrations só aditivas e testadas com cópia de banco real/descartável
- **Escopo**: o marco v1 (sem features novas) terminou. O marco atual é o painel de vida pessoal, conforme `docs/superpowers/specs/2026-12-25-painel-de-vida-design.md`
- **Idioma**: UI e domínio em pt-BR
- **Segurança de release**: assinatura de código (Developer ID/Authenticode) está fora do marco; qualquer tag pública depende de fechar os itens de release listados

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Próximo marco = endurecimento antes de features | Reduzir risco e dívida antes de crescer a superfície | ✓ Good — 29/29 requisitos entregues sem feature nova |
| Frentes do marco: segurança, bugs, testes, dívida técnica | Escolha do dono; performance, UI, plataformas nativas e dependências ficam no backlog | ✓ Good |
| Itens que dependem de decisão de produto/aparelho ficam fora | Evitar bloquear o marco em decisões ou testes em hardware | ✓ Good — o que sobrou de prova em hardware virou dívida aceita explícita |
| Rede de testes antes dos refactors (fase 2 antes de 3–6) | Refactors do backend e mudanças de auth precisam de testes que falhem | ✓ Good |
| `inicializar()` explícito e segredos lazy/fail-closed | `import app.main` sem efeitos; os 4 modos chamam o boot | ✓ Good |
| `montar_set` com colunas permitidas + varredura de `app.routes` para `If-Match` | Trocar convenção silenciosa por guarda automática | ✓ Good |
| `totp_secret` cifrado com a chave Fernet + migration `024` com gatilhos | Sem TOTP em texto plano; exige a chave no pré-deploy | ✓ Good |
| Teto de login só por IP; desativar MFA exige senha + TOTP | Atacante não tranca o dono; token roubado não desliga o MFA | ✓ Good |
| Id da fila offline atômico (`autoIncrement`, IndexedDB v3) | Duplicação entre abas só apareceu em E2E real | ✓ Good |
| Prova HMAC do sidecar amarra `porta:nonce` + bind exclusivo no Windows | Impedir outro processo de ocupar a porta | ⚠️ Revisit — falta prova em aparelho/Windows real |
| Tag do milestone `milestone-v1` (não `v1`) | Tags `v*` disparam `release.yml` | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-23 after v1 milestone*
