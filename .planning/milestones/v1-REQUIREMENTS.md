# Requirements Archive: v1 Endurecimento

**Archived:** 2026-12-23
**Status:** SHIPPED

For current requirements, see `.planning/REQUIREMENTS.md`.

---

# Requirements: FinControl

**Defined:** 2026-12-19
**Core Value:** Os dados financeiros do dono ficam corretos, disponíveis e protegidos em todas as plataformas — nenhuma mudança deve perder, corromper ou expor esses dados.

## v1 Requirements

Marco "Endurecimento": sem features novas. Cada item vem do `CONCERNS.md` ou do `MELHORIAS.md`.

### Planning Hygiene

- [x] **PLAN-01**: Os checkboxes de `TAREFAS_PENDENTES.md` e `MELHORIAS.md` refletem o que está mesclado na `main` (PRs #99–#104 marcados como feitos; #92, #96 e #97 registrados como drafts fora do código)
- [x] **PLAN-02**: `pipeline/` é arquivado ou removido se não for mais usado, sem deixar referências quebradas em `PLANO.md`

### Security

- [x] **SEC-01**: Desativar o MFA exige a senha ou um fator vigente além do TOTP, e `/auth/mfa/*` tem teste do fluxo
- [x] **SEC-02**: O teto de login separa limite por IP do limite global, de modo que um atacante não tranque o dono, e há teste do 429 com `Retry-After`
- [x] **SEC-03**: O backend recusa subir inseguro quando `FINCONTROL_ENV` está ausente em ambiente de produção (o padrão "dev" implícito deixa de existir ou ganha checagem equivalente)
- [x] **SEC-04**: `totp_secret` é cifrado em repouso com a chave Fernet, com migração dos valores existentes sem perda
- [x] **SEC-05**: `deploy/preflight.sh` falha sem `FINCONTROL_BACKUP_PUBKEY`
- [x] **SEC-06**: Erros do provedor de IA chegam ao cliente como mensagens fixas; o detalhe vai só para o log do servidor
- [x] **SEC-07**: `GET /api/auth/status` e `GET /api/auth/webauthn/status` não revelam se há conta ou passkey cadastrada, e o feed `/calendar/{token}.ics` tem rate limit
- [x] **SEC-08**: `deploy/deploy.sh` instala as dependências com `pip install --require-hashes -r requirements.lock`
- [x] **SEC-09**: A CI tem `dependabot.yml` para actions, cargo, npm e pip
- [x] **SEC-10**: `TAURI_SIGNING_PRIVATE_KEY` existe só no passo do `tauri build`, e `pip install`/PyInstaller do sidecar rodam sem a chave no ambiente
- [x] **SEC-11**: O `tauri build` usa `--locked`; o job `release` falha se a tag não bater com `VERSION` e `Cargo.toml`; `latest-json.mjs` falha quando uma plataforma se repete
- [x] **SEC-12**: O sidecar no Windows liga a porta com `SO_EXCLUSIVEADDRUSE`, e a prova de `/api/health` amarra a porta ao nonce

### Known Bugs

- [x] **BUG-01**: Duas abas enfileirando escritas offline ao mesmo tempo nunca geram o mesmo `id` (id atômico na loja IndexedDB), com teste de concorrência
- [x] **BUG-02**: Itens `permanente` da fila offline aparecem na `OfflineBar` com a ação "Descartar", e um 429 vira erro retentável que respeita `Retry-After`
- [x] **BUG-03**: O texto da Visão geral com valores zerados faz sentido (sem "fecha o mês com economia" quando tudo é R$ 0,00)

### Tech Debt

- [x] **DEBT-01**: `import app.main` não migra o banco nem lê segredos; `migrate()` e a validação de ambiente rodam em `lifespan` ou `criar_app()`, e `desktop.py` e `android.py` chamam essa função explicitamente
- [x] **DEBT-02**: `test_desktop_modo.py` testa comportamento em vez de `inspect.getsource`
- [x] **DEBT-03**: Todos os PATCH que montam `UPDATE ... SET` usam lista de colunas permitidas ou um helper único, com teste de chave injetada
- [x] **DEBT-04**: Toda rota mutável de tabela versionada exige `If-Match`, garantido por um teste que varre `app.routes`
- [x] **DEBT-05**: `ruff` (backend) e um linter/formatter do frontend rodam na CI `testes.yml` e passam
- [x] **DEBT-06**: `main.py` não tem imports duplicados dentro de handlers

### Testing

- [x] **TEST-01**: Os testes de boot e de resume do `main.tsx` ficam num `main.test.tsx` próprio
- [x] **TEST-02**: Há testes das páginas principais e do `AddTransacaoModal` para os fluxos críticos (criar, editar, excluir)
- [x] **TEST-03**: O rate limit de `/auth/login` é exercitado com o limiter ligado, e `conftest.py` deixa claro quais testes o desligam
- [x] **TEST-04**: `cripto.py`, `setup_user.py`, `gerar_vapid.py`, `dashboard.py` e `ics.py` têm teste direto
- [x] **TEST-05**: Nenhum teste do backend depende da ordem dos testes (`test_desktop_modo.py`, `test_desktop_boot.py`), conferido rodando com `-p no:randomly`/`-k` isolado e em ordem aleatória
- [x] **TEST-06**: O importador é testado com OFX/CSV realistas e com os limites `MAX_LINHAS` e `LIMITE_ARQUIVO_BYTES`, e rejeita binário renomeado

## v2 Requirements

Fora deste marco; fica registrado no backlog.

### Product decisions

- **PROD-01**: Decidir se conta fixa nova é retroativa (hoje aparece em meses passados e "atrasada" no dia da criação)
- **PROD-02**: Login por passkey no nativo sem cair no bloqueio; manter o passo do MFA (QR) depois do bloqueio de resume

### Other fronts

- **PERF-01**: Paginação, índices e I/O de rede fora da conexão SQLite
- **UI-01**: Acabamento de UI (validação em pt-BR, vírgula nos percentuais, layouts, foco do Tab)
- **NATIVE-01**: Casca Rust/Kotlin, Android local, tamanho do sidecar, assinatura de código
- **DEPS-01**: Capacitor 8.4.3, alertas `deepmerge`, crate `zip` do updater, `cryptography` no Android
- **SEC-V2**: Dados financeiros cifrados em repouso (SQLCipher ou disco), CSP estrita do Tauri (PR #92), backup em zip (PR #97), ACL biométrica no cofre

## Out of Scope

| Feature | Reason |
|---------|--------|
| Features novas | O marco é só de endurecimento |
| Sincronização entre aparelhos, passkeys nativas, observabilidade | São features; ficam para um marco próprio |
| Testes em aparelho real (Tauri aberto, Android, iOS) | Dependem de hardware; ficam fora do marco |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| PLAN-01 | Phase 1 | Complete |
| PLAN-02 | Phase 1 | Complete |
| DEBT-05 | Phase 1 | Complete |
| DEBT-06 | Phase 1 | Complete |
| TEST-01 | Phase 2 | Complete |
| TEST-02 | Phase 2 | Complete |
| TEST-03 | Phase 2 | Complete |
| TEST-04 | Phase 2 | Complete |
| TEST-06 | Phase 2 | Complete |
| BUG-01 | Phase 3 | Complete |
| BUG-02 | Phase 3 | Complete |
| BUG-03 | Phase 3 | Complete |
| DEBT-01 | Phase 4 | Complete |
| DEBT-02 | Phase 4 | Complete |
| DEBT-03 | Phase 4 | Complete |
| DEBT-04 | Phase 4 | Complete |
| TEST-05 | Phase 4 | Complete |
| SEC-01 | Phase 5 | Complete |
| SEC-02 | Phase 5 | Complete |
| SEC-03 | Phase 5 | Complete |
| SEC-04 | Phase 5 | Complete |
| SEC-06 | Phase 5 | Complete |
| SEC-07 | Phase 5 | Complete |
| SEC-05 | Phase 6 | Complete |
| SEC-08 | Phase 6 | Complete |
| SEC-09 | Phase 6 | Complete |
| SEC-10 | Phase 6 | Complete |
| SEC-11 | Phase 6 | Complete |
| SEC-12 | Phase 6 | Complete |

**Coverage:**
- v1 requirements: 29 total
- Mapped to phases: 29
- Unmapped: 0

---
*Requirements defined: 2026-12-19*
*Last updated: 2026-12-21 after milestone re-audit (SEC-12 satisfeito: smoke Windows real, run 50734487868)*
