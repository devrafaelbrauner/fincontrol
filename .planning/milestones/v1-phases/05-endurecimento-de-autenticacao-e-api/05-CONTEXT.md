# Phase 5: Endurecimento de Autenticação e API - Context

**Gathered:** 2026-12-20
**Status:** Ready for planning

<domain>
## Phase Boundary

Contas, segredos e respostas do backend não permitem que um token roubado, um atacante ou o provedor de IA exponham ou tranquem os dados do dono. Requisitos: SEC-01, SEC-02, SEC-03, SEC-04, SEC-06, SEC-07 (SEC-05 e SEC-08..12 são da fase 6). Backend, com ajustes mínimos de frontend onde o contrato muda (Config: senha ao desativar MFA; Login: status).

Critérios de sucesso do ROADMAP:
1. Desativar o MFA sem senha ou fator vigente além do TOTP é recusado, e há teste do fluxo `/auth/mfa/*`.
2. Um atacante que esgota o limite por IP de `/auth/login` não impede o dono de entrar de outro IP, e o 429 traz `Retry-After`.
3. Subir o backend sem `FINCONTROL_ENV` em ambiente de produção falha com mensagem clara.
4. Após a migration aditiva `024`, `totp_secret` fica cifrado em repouso, o login com MFA de uma conta existente continua funcionando e o teste de migração usa cópia de banco.
5. Erros do provedor de IA chegam ao cliente como mensagens fixas e o detalhe aparece só no log do servidor.
6. `/api/auth/status` e `/api/auth/webauthn/status` não revelam se há conta ou passkey, e o feed `/calendar/{token}.ics` devolve 429 acima do limite.

</domain>

<decisions>
## Implementation Decisions

### SEC-07: status sem revelar conta/passkey
- `/api/auth/status` e `/api/auth/webauthn/status` devolvem resposta idêntica com ou sem conta/passkey. O login do app passa a não depender desses booleanos: sempre mostra o formulário de senha e tenta passkey sem usar o booleano. Criar conta pela UI só em dev/local (produção usa `setup_user`). `POST /auth/webauthn/login/begin` deixa de devolver o 404 que revela ausência de passkey. Consumidores: `api.ts:186-198` (`contaConfigurada`), `passkeys.ts:110-116` (`temPasskey`), `Login.tsx:123-130,257-276`, e os testes que fixam os booleanos (`api.test.ts`, `Login.test.tsx`, `test_webauthn.py`). Desktop/Android locais usam `/auth/status` com o token do guard no boot; os boot tests precisam continuar passando. — **Reversibility:** medium — contrato de API e UX mudam juntos.

### SEC-04: totp_secret cifrado em repouso
- `config` é tabela chave/valor (`001_inicial.sql:91-94`); `totp_secret` e `totp_secret_pendente` ficam em texto plano e são lidos/escritos em `auth.py:397-407,539-548,578-583,622-656` e `setup_user.py:45-55`. Migration SQL aditiva `024` (nova chave/slot cifrado) + backfill Python idempotente no boot (`inicializar()`) que cifra com `cripto.criptografar`, confere a leitura (`descriptografar`) e só então apaga o texto plano; se a chave/validação falhar, não apaga nada e falha alto. O texto plano nunca é lido depois do backfill. Teste de migração usa **cópia de um banco** pré-024 com TOTP existente e prova que o login com MFA continua funcionando. — **Reversibility:** hard — depois de remover o texto plano a chave Fernet precisa continuar estável e com backup (documentar em deploy/README e AGENTS.md).

### SEC-01: desativar MFA
- `POST /api/auth/mfa/desativar` (`auth.py:643-656`) exige a senha atual **e** o TOTP vigente (o corpo já tem `senha` opcional em `CodigoBody`; UI em `Config.tsx:137-142,323-327` passa a pedir a senha). Testes do fluxo `/auth/mfa/*` (hoje `test_access_revogavel.py:144-238` cobre sessões, não a política). — **Reversibility:** medium (contrato de endpoint/UI).

### SEC-02: limite de login
- Remover o teto global `30/minute` de chave constante `"login"` (`auth.py:383-385`); manter `5/minute` por IP. 429 continua com `Retry-After` (handler `main.py:38-58`). Teste multi-IP (IP A esgota; IP B ainda entra) usando `limiter_ligado` da fase 2 (precisa de forma de simular IPs distintos, p.ex. `X-Forwarded-For`/client host do TestClient). — **Reversibility:** medium (limiar ajustável).

### SEC-03: FINCONTROL_ENV
- Ausente = recusa subir com mensagem clara (modos embutidos desktop/android já são estritos); desenvolvimento exige `FINCONTROL_ENV=dev` explícito (conftest/CI/dev docs passam a defini-lo). Hoje o default `"dev"` está em `auth.py:23` e `segredos.py:43`. VPS já define `production` (`deploy/.env.example:7`, `preflight.sh:34-55`). — **Reversibility:** medium.

### Decided autonomously
- [SEC-07 feed] `/calendar/{token}.ics`: limite 10/minuto por IP com o `limiter` compartilhado e o handler de 429 comum, teste de 429 + `Retry-After` — reversible: limiar ajustável.
- [SEC-06] `OpenRouterError`: detalhe só no log do servidor (`logging`, sem segredos nem corpo do prompt), cliente recebe mensagem fixa por rota; as 12 rotas de `ia.py` + `openrouter.py` (`texto[:300]`, exceção de rede, JSON, `resp.text[:300]`). Teste: provedor falho com texto sentinela não aparece na resposta e aparece no log — reversible.
- [escopo] Só SEC-01..04, 06, 07. SEC-05 e SEC-08..12 ficam para a fase 6. Sem UI-SPEC: mudanças de frontend são mínimas (um campo de senha e remoção de dependência de booleanos), reaproveitando componentes existentes.

### Claude's Discretion
Textos das mensagens fixas, forma de simular IPs nos testes, nome do slot cifrado e do backfill, como o frontend sinaliza "criar conta" em dev/local.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `cripto.criptografar/descriptografar/chave_mestra` (fase 4), `segredos.py` (`modo_estrito`), `inicializacao.py` (`inicializar()`: ponto do backfill), `auth.limiter` (SlowAPI), `limiter_ligado` e fixtures de login (fase 2), `montar_set` (fase 4), migrations SQL numeradas em `backend/app/migrations/` (último `023_importacoes.sql`), `test_contas_estrutura.py:49-113` como molde de teste de migração.

### Established Patterns
- Python 3.12 venv `/tmp/fcvenv12`, random-order venv `/tmp/fcvenv12r`; suíte 904 passed/1 skipped; ruff; frontend vitest/eslint/tsc.

### Integration Points
- Desktop/Android locais chamam `/auth/status` com token do guard; `deploy/preflight.sh` e `deploy.sh`; `.github/workflows/testes.yml`.

</code_context>

<specifics>
## Specific Ideas

Código e mensagens em português. Nenhuma mudança além dos contratos listados.

</specifics>

<deferred>
## Deferred Ideas

- SEC-05, SEC-08..12 (fase 6); códigos de recuperação/WebAuthn como fator de desativar MFA; contador global só de falhas; rate limit persistente/multi-worker.

</deferred>
