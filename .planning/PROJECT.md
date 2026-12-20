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

### Active

<!-- Marco "Endurecimento": fechar pendências do MELHORIAS.md e do CONCERNS.md em 4 frentes. Sem features novas. -->

- [ ] **Segurança:** fechar os itens de Security Considerations do CONCERNS.md e os itens de segurança/CI/release do MELHORIAS.md (ex.: desativação de MFA sem senha, teto de login, rotas públicas com estado, mensagens de erro do provedor de IA, cadeia de suprimentos do deploy, chaves do updater na CI, tag × versão, `--locked` no `tauri build`, porta do sidecar no Windows, dados sensíveis em claro)
- [ ] **Bugs conhecidos:** corrigir os Known Bugs do CONCERNS.md (conta fixa retroativa, IDs colidindo na fila offline entre abas, itens `permanente` presos e invisíveis, lacunas do desfazer de sessão)
- [ ] **Testes:** fechar os Test Coverage Gaps (fluxos de UI, rate limit e 429, módulos de backend sem teste direto, testes dependentes de ordem/implementação, importador com arquivos reais)
- [ ] **Dívida técnica:** fechar a Tech Debt do CONCERNS.md (efeitos colaterais no import de `app.main`, `UPDATE` com f-string em 10 routers, padrão If-Match repetido, ausência de lint/formatter, imports duplicados, docs de planejamento defasadas)
- [ ] Reconciliar `TAREFAS_PENDENTES.md`, `MELHORIAS.md` e `pipeline/` com o `git log` antes de planejar (PRs #99–#104 já estão na `main`)

### Out of Scope

- Features novas — este marco é só de endurecimento
- Performance (paginação, índices, I/O de rede segurando SQLite) — fica no backlog
- Acabamento de UI (i18n de validação, vírgula em percentuais, layouts) — fica no backlog
- Plataformas nativas (casca Rust/Kotlin, Android local, tamanho do sidecar, assinatura de código) — fica no backlog
- Atualização de dependências (Capacitor 8.4.3, deepmerge, crate zip, cryptography no Android) — fica no backlog, salvo o que um item de segurança exigir
- Itens que dependem de decisão de produto ou de teste em aparelho real (ex.: passkey no nativo, conferir `sessionStorage` em aparelho) — fora do marco
- Backup/importação em zip (PR #97) e CSP estrita do Tauri (PR #92), ainda drafts — só entram se um item de segurança acima exigir

## Context

- Brownfield: código mapeado em `.planning/codebase/` (STACK, ARCHITECTURE, STRUCTURE, CONVENTIONS, TESTING, INTEGRATIONS, CONCERNS), mapa de 2026-12-19.
- Fontes de escopo: `.planning/codebase/CONCERNS.md` e `MELHORIAS.md` (backlog com muitos itens `[ ]` abertos e achados não bloqueantes de runs anteriores).
- `TAREFAS_PENDENTES.md` está defasado em relação ao git (PRs #99–#104 mesclados; drafts #92, #96, #97 não estão no código).
- Backend: FastAPI, `sqlite3` cru sem ORM, migrations SQL próprias (001–023), Python 3.12 na CI. Frontend: Vite + React + TS strict, testes com vitest (~193) e pytest (~515, contagem estimada).
- Não existe lint nem formatter no repo; só `tsc --noEmit` e semgrep.
- O Android e o desktop não rodam na CI (só testes Python no host), então parte das provas exige aparelho.

## Constraints

- **Compatibilidade**: manter os quatro caminhos de execução do backend (VPS, desktop sidecar, Android embutido, Capacitor remoto) funcionando — correções não podem quebrar um modo que a CI não cobre
- **Dados**: sem perda de dados nem migração destrutiva; migrations só aditivas e testadas com cópia de banco real/descartável
- **Escopo**: sem features novas; mudanças de comportamento só quando corrigem um item do CONCERNS.md/MELHORIAS.md
- **Idioma**: UI e domínio em pt-BR
- **Segurança de release**: assinatura de código (Developer ID/Authenticode) está fora do marco; qualquer tag pública depende de fechar os itens de release listados

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Próximo marco = endurecimento antes de features | Reduzir risco e dívida antes de crescer a superfície | — Pending |
| Frentes do marco: segurança, bugs, testes, dívida técnica | Escolha do dono; performance, UI, plataformas nativas e dependências ficam no backlog | — Pending |
| Itens que dependem de decisão de produto/aparelho ficam fora | Evitar bloquear o marco em decisões ou testes em hardware | — Pending |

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
*Last updated: 2026-12-19 after initialization*
