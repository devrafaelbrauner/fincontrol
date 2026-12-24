# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1 — Endurecimento

**Shipped:** 2026-12-23
**Phases:** 6 | **Plans:** 35 (CLI) / 36 (contagem do ROADMAP; a fase 3 teve um plano extra) | **Sessions:** n/d

### What Was Built
- Gates de qualidade na CI (ruff e ESLint lint-only) e planejamento reconciliado com o `git log`.
- Rede de testes: boot do `main.tsx`, páginas e `AddTransacaoModal`, `/auth/login` com limiter ligado, módulos sem teste direto, importador com OFX/CSV reais.
- Fila offline sem colisão de ids entre abas (IndexedDB v3), itens `permanente` visíveis, 429 retentável, Visão geral coerente com mês zerado.
- Backend com boot explícito (`inicializar()`, segredos lazy), `montar_set` com colunas permitidas, `If-Match` garantido por varredura de rotas, testes independentes de ordem.
- Autenticação endurecida: MFA só desativa com senha + TOTP, teto de login por IP, `FINCONTROL_ENV` obrigatório, `totp_secret` cifrado (migration `024`), erros da IA fixos, status opacos.
- Cadeia de deploy/release/sidecar: preflight com chave `age`, `--require-hashes`, Dependabot, chave do updater isolada, `--locked`, portão tag × versão, porta exclusiva do sidecar com prova HMAC `porta:nonce`.

### What Worked
- Ordem por risco: rede de testes antes de refactor e de mudanças de auth deu base para as fases 4–6.
- Testes closed-world (varredura de `app.routes`, guarda por AST de `UPDATE`) trocam convenção silenciosa por falha automática.
- Auditoria de milestone com 29/29 requisitos e dívida aceita registrada, em vez de esconder o que não foi provado.
- Replays de scripts de deploy cobriram o que a CI não alcança.

### What Was Inefficient
- Na fase 4 um executor apagou uma edição alheia no working tree; foi preciso detectar e restaurar.
- A duplicação de escritas entre abas (fila offline) só apareceu em E2E real na fase 3; os testes unitários não a pegavam.
- Várias verificações ficaram defasadas e precisaram de re-verificação (fases 1, 2, 4 e 5).
- Uma tarefa rodou sem `isolated: true`, misturando mudanças no working tree.
- `RELEASES_PAT` ausente: o job `release` falhou só no passo de publicar; descoberto tarde.
- `VALIDATION.md` das fases 1–5 ficou em draft.

### Patterns Established
- Guardas automáticas (AST, varredura de rotas, espião em `conferir_versao`) para invariantes de segurança.
- Segredos lidos por retrato imutável (`segredos.py`), falha fechada.
- Tag do milestone `milestone-v1`, sem `v*`, porque `v*` dispara `release.yml`.
- Dívida aceita registrada na auditoria e em `TAREFAS_PENDENTES.md`.

### Key Lessons
1. Rodar E2E real com duas abas/processos para qualquer fila ou lock compartilhado; teste unitário não basta.
2. Executores em paralelo precisam de `isolated: true` e conferência do `git status` antes e depois.
3. Re-verificar quando o HEAD muda depois da verificação; registrar o HEAD auditado.
4. Checar secrets e pré-requisitos de release (`RELEASES_PAT`) antes da fase de release, não no primeiro run.
5. Provas que exigem aparelho/VPS reais entram no plano como itens humanos explícitos desde o início.

### Cost Observations
- Model mix: n/d
- Sessions: n/d
- Notable: 309 commits em 5 dias (2026-12-19 a 2026-12-23), ~33,6 mil linhas adicionadas fora de `.planning/`.

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1 | n/d | 6 | Primeiro marco GSD: testes antes de refactor, auditoria com dívida aceita |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1 | n/d | n/d | n/d |

### Top Lessons (Verified Across Milestones)

1. (A confirmar com o próximo marco.)
