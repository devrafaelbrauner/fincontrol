# Changelog

Todas as mudanças relevantes do FinControl. O formato segue
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e a numeração segue
[SemVer](https://semver.org/lang/pt-BR/) — o que cada dígito significa aqui está
descrito em [`README.md`](README.md#versionamento).

## [Não lançado]

Correções do code review (auth, If-Match da IA, offline, nativo).

### Segurança

- `/api/integracao/*` passa a responder 404 no endereço público (`deploy/Caddyfile`, antes do `@backend`): a integração com o Jarvis só vale de dentro da VPS, por `127.0.0.1:8000`, e um token vazado não funciona de fora. A regra `fincontrol-token-integracao` do gitleaks barra um token `fcint_` commitado. Na VPS, copie o `deploy/Caddyfile` para `/etc/caddy/Caddyfile` antes de rodar o `deploy.sh` (ver `docs/integracao-jarvis.md`).
- Cadastrar passkey passa a exigir a senha atual e, com MFA ativo, o código do app autenticador (`POST /api/auth/webauthn/register/begin`, 5 por minuto; falha é 403). Antes bastava a sessão, e uma sessão roubada podia cadastrar uma passkey, que substitui senha e TOTP. Passkeys já cadastradas não mudam: confira a lista em Configurações e remova as que não reconhecer.
- A primeira ativação do MFA passa a exigir a senha atual (`/api/auth/mfa/iniciar` e `/mfa/confirmar`, 403), e remover uma passkey exige a mesma prova do cadastro (senha e, com MFA ativo, o código; 5 por minuto). Antes, uma sessão roubada podia ligar o MFA do atacante e apagar as passkeys, trancando o dono fora.
- Código TOTP só é aceito com 6 dígitos ASCII, em todas as rotas. Antes, o mesmo código em dígitos de largura total escapava do anti-replay.

### Adicionado

- Integração com o Jarvis (`docs/integracao-jarvis.md`, contrato em `docs/contratos/integracao-v1.json`): `GET /api/integracao/v1/vencimentos` e `POST /api/integracao/v1/pagamentos` (conta fixa ou compromisso, uma vez por `Idempotency-Key`, o mesmo lançamento que o app cria), fechadas a um token restrito e revogável (`python -m app.token_integracao`, migração `026`, só aditiva).
- A competência (`AAAA-MM`) deixa de aceitar quebra de linha no fim em todas as rotas que a recebem (antes `2026-06\n` passava e, na integração, gravava um lançamento "pago" fantasma). A integração também devolve 422 para id acima de 2^63-1 (antes 500) e não paga um mês fechado que a leitura não lista.
- `FINCONTROL_AVISOS_VENCIMENTO=0` desliga só os avisos de conta fixa e de compromisso (job diário, "Enviar agora" e a prévia de `GET /api/push/lembretes`, que ganha `avisos_vencimento_ativos`, com o mesmo significado do campo de `GET /api/integracao/v1/vencimentos` (o FinControl avisa de fato: agendador, variável e ao menos um aparelho inscrito), e `variavel_avisos_vencimento_ligada`, só o que a variável diz); orçamento e resumo do mês seguem. Padrão: ligado.
- `python -m app.exportar_lembretes_pessoais --saida <arquivo>` gera, só lendo o banco, o arquivo `0600` dos lembretes pessoais abertos para o Jarvis importar; recusa mais de 500.
- `deploy/Caddyfile` ganha a linha `import /etc/caddy/sites/*.caddy` (site do Jarvis na mesma VPS; pasta ausente não é erro).
- O APK do sabor `local` (release) passa a ser assinado com a mesma chave de release do `nuvem`, para poder ser atualizado por cima. Quem tinha a versão assinada com a chave de debug precisa desinstalá-la uma vez (apaga os dados dela).
- Painel de vida, etapa 1A (só no modo servidor; no desktop e no Android com backend embutido as rotas novas dão 404 e o app segue como antes). **Os lembretes aparecem na tela, mas ainda não notificam**: nada avisa no celular.
  - Tela **Hoje** em `/`: lembretes de hoje e atrasados e as contas que vencem nos próximos 7 dias, com "Falta pagar no mês".
  - **Lembretes** próprios (`/lembretes`, `/api/lembretes`, migration `025`, só aditiva): com ou sem data e hora, repetição diária, semanal, mensal ou anual, concluir e reabrir, e criação sem internet.
  - **Vencimentos** (`/api/vencimentos`): contas fixas e compromissos em aberto, inclusive atrasados; só lê, não gera lançamentos.
  - Botão "Adicionar" (lembrete ou transação) e lembretes na busca.
- O resumo financeiro que ficava em `/` passa para `/financas` no modo servidor.

- `.github/dependabot.yml`: atualização semanal e agrupada das dependências de GitHub Actions, cargo, npm e pip (PRs só abertos; cada um passa pelos gates de `Testes` e `Security`). Em pip, o Dependabot só atualiza os `requirements*.txt`: o PR precisa regenerar `requirements.lock` e `requirements-dev.lock` (`uv pip compile --universal --python-version 3.12 --generate-hashes`) antes de passar.
- Teste que trava o escopo da chave de assinatura do updater: ela só pode aparecer no `env` dos passos `tauri build` do `release.yml`.

- Ao clicar em "Sair" (e em "Sair de todos os aparelhos") com alterações offline na fila, o app avisa antes: diálogo com a quantidade e as ações "Sincronizar agora", "Sair e descartar" e "Cancelar". Conta também edições em conflito e alterações recusadas pelo servidor (4xx); depois de sincronizar, o logout automático só ocorre com a fila zerada (PR #99).
- CI: `cargo-audit` sobre o `Cargo.lock` do Tauri (exceções justificadas em `frontend/src-tauri/.cargo/audit.toml`; fora das checks obrigatórias) e locks com hash `backend/requirements.lock` e `requirements-dev.lock` (`uv pip compile --universal`), instalados com `--require-hashes` no job `backend` do `Testes`, com passo que falha se o lock divergir do `.txt` (PR #100).

- CI: novo workflow `Testes` (push em `main` e PRs): pytest do backend, `tsc` + vitest + `vite build` do frontend e `cargo test` da casca Tauri (windows-latest). Antes, nenhum teste rodava no GitHub. Execuções antigas do mesmo ref são canceladas, menos as da `main` (PR #91).

- Transferências entre contas + desdobramento de lançamentos + conta no parcelado (migration 022). **Transferências**: tabela `transferencias` (origem/destino com FK sem `ON DELETE`, `CHECK` de ponta≠ponta, `versao` padrão 013/018) e `GET/POST/PATCH/DELETE /transferencias` — lista com filtro por período e por `conta_id` (vale ser origem OU destino); origem==destino é 422, conta inexistente 400, arquivada 422; **não é despesa nem receita** — nada dela entra em categorias, orçamentos, dashboard ou busca. Destino cartão = quitação: `GET /contas-bancarias/{id}/fatura` ganha campos ADITIVOS `pagamentos`/`pagamentos_cents` (transferências para o cartão na mesma janela; `subtotal_cents` continua só compras). **Desdobramento**: `POST /variaveis/{id}/desdobrar` (2..10 parcelas somando EXATAMENTE o valor do pai, senão 422 com a diferença) transforma o lançamento em contêiner (`desdobrado = 1`, some de toda listagem/agregação: `/variaveis`, dashboard, análises, orçamentos, reconciliação, busca, fatura, resumos de IA/push) e cria filhos que são lançamentos normais (herdam categoria/forma/conta/data quando a parcela não especifica; SEM re-sincronizar — o pai guarda o valor histórico). `POST /variaveis/{id}/desfazer-desdobramento` apaga os filhos e restaura o pai (409 se já desfeito); PATCH no pai é 422, DELETE do pai é 409 (desfazer primeiro), `/lote` aceita filho e recusa pai com 422. **Parcelado + conta**: `POST /variaveis/parcelado` aceita `conta_id` com as mesmas regras da criação comum (conferência roda depois das regras de automação); cabeçalho (`parcelamentos.conta_id`) e parcelas recebem a mesma conta. UI: Recursos ganha botão "Transferir" por conta (modal valor/data/destino/descrição), seção "Últimas transferências" com edição/exclusão e a seção "Pagamentos" no modal da fatura; Variáveis mostra filho com `↳` + badge do pai, modal de desdobrar com soma em tempo real (botão só habilita quando bate) e "Desfazer desdobramento" no menu dos filhos.

- Importador OFX/CSV determinístico com dedupe (migration 023): novo `POST /api/importar/analisar` (multipart; detecta OFX pelo conteúdo — SGML 1.x sem tags fechadas e XML 2.x — ou lê CSV pt-BR com separador `;`/vírgula decimal/`R$`/parênteses contábil e datas DD/MM/AAAA, mapeamento de colunas por nome ou índice) devolve as linhas com regras de automação JÁ aplicadas (mostra a categoria resultante, não grava nada) e `duplicada`/`motivo_dup` por `origem_hash` — sha256 de `alvo|data|valor|descrição normalizada|conta`, calculado sobre a linha do ARQUIVO (FITID não entra; regra que renomeia a descrição não move o hash). Dedupe contra o banco E dentro do próprio arquivo (segunda ocorrência marcada 'arquivo'). `POST /api/importar/confirmar` re-checa o dedupe (o que virou duplicado entre analisar e confirmar é PULADO, não inserido), reaplica as regras por defesa, insere em lote tudo-ou-nada com `origem_hash` e conta conferida por `conferir_conta_lancamento` (forma fica NULL em importação — nada de inventar 'crédito' em cartão) e grava o lote em `importacoes`; `GET /api/importar/historico` lista as últimas 20. UI: Importar ganha aba "Planilha / OFX" ao lado do fluxo de IA — solta o arquivo, tela de mapeamento para CSV com preview do cabeçalho, tabela com duplicadas já desmarcadas e badge 'duplicada: banco/arquivo', categoria definida por regra com tooltip, seletor de conta (o mesmo `ContaSelect` das telas de lançamento) e histórico a um clique. Arquivo > 10 MB é 413; lixo binário é 422 'arquivo ilegável' legível, nunca traceback; linha com data/valor inválidos chega marcada 'ignorar' e não entra no confirmar.

- Contas como estrutura + cartão com fatura (migration 021): conta bancária ganha `tipo` (`corrente`/`poupanca`/`cartao`/`dinheiro`/`outro`; corrente é o default de quem já tinha contas) e, só para cartão, `fechamento_dia`/`vencimento_dia` (1–31, validados no router porque a regra é contextual, não de coluna). Lançamentos variáveis e entradas ganham `conta_id` opcional — NULL para todo o histórico, sem backfill inventado; FK sem `ON DELETE`: excluir conta com lançamentos dá 409 explicando, arquivar segue sendo o caminho. `POST/PATCH /variaveis` e `POST/PATCH /entradas` aceitam `conta_id`; conta inexistente é 400 como as outras FK; compra em cartão com forma `pix`/`dinheiro`/`débito` é 422 (a conferência roda DEPOIS das regras de automação, no estado final). Listagens de variáveis e entradas trazem `conta_nome` aditivo (o `nome` da conta arquivada também chega); `/contas-bancarias` traz `tipo`/`fechamento_dia`/`vencimento_dia`. Novo `GET /contas-bancarias/{id}/fatura?competencia=AAAA-MM` (só cartão; 422 fora disso): janela = dia de fechamento do mês anterior +1 até o fechamento da competência, com clamp de dia 31 em mês curto, compras vinculadas na janela com categoria, subtotal e vencimento — tudo derivado, nada gravado; pagamento de fatura (transferências) é a entrega seguinte. UI: Recursos ganha tipo no cadastro, badge de tipo e botão "Fatura" com seletor de mês; Transação (variável/entrada) e as tabelas de Variáveis e Entradas ganham seletor de conta (limpar = desvincular). Dashboard/Análises/reconciliação: cálculo intacto.

- Rollover nos orçamentos (migration 020, estilo envelope do Actual Budget): categoria com "herdar sobra" liga o `rollover` por PUT, e o `GET /orcamentos?competencia=` passa a devolver também `rollover`, `sobra_anterior_cents` e `disponivel_cents` = limite + sobra dos meses ANTERIORES em que a categoria teve orçamento (meses antes do `criado_em` não contam; sobra negativa é carregada e o disponível pode ficar negativo, como no Actual; o gasto histórico usa a mesma contagem da listagem). PUT sem o campo não mexe na flag (retrocompatível, nada removido do GET). Análises: checkbox "herdar sobra (rollover)" no formulário e a linha mostra "Disponível: R$ X (inclui sobra R$ Y)"; Dashboard e barra do mês passam a correr contra o disponível. Push de orçamento continua julgando contra o LIMITE (rollover muda a régua da tela, não o alarme).

- Desktop (etapa 2): backend embutido como executável local (`backend/app/desktop.py`, PyInstaller onedir sem UPX via `backend/desktop.spec`). Recebe os segredos e o token numa linha JSON no stdin (nunca no env, argv ou log), escuta só em `127.0.0.1`, sai quando o stdin fecha e copia o banco para `backups/pre-migracao-<versão>-<carimbo>.db` (guarda 5) antes de migração pendente.
- `release.yml`: Python 3.12 + PyInstaller geram o backend antes do `tauri build`, com smoke do `/api/health` e da saída no EOF do stdin.
- `.gitattributes`: `frontend/index.html` sempre em LF, para o hash do script inline da CSP valer em checkout Windows.
- Desktop (etapa 4): a tela do app fala com o backend embutido. Abre em "Abrindo o FinControl…" (`TelaBackend`) até o backend ficar pronto; se ele falhar (ou o endereço não puder ser lido), mostra o motivo, "Tentar de novo" e "Abrir pasta de dados". Reinício do backend com o app aberto vira a barra offline e volta sozinho. Sem tela de servidor, passkey, push, "Sair de todos os aparelhos" e assinatura `.ics`; Configurações ganha "Pasta de dados"; anexo abre no app padrão do sistema (`POST /api/anexos/{id}/abrir`). Sem PWA (manifest e registro) no `vite build --mode desktop`.
- Android (spike S0 do programa `docs/runs/android-local/`): sabor `local` do APK (`com.rafaelbrauner.fincontrol.local`, instala ao lado do de hoje) com o `backend/` embutido pelo Chaquopy 17.2 (Python 3.13, só arm64-v8a, páginas de 16 KB). `backend/app/android.py` sobe o FastAPI em `127.0.0.1:<porta sorteada>` com token por processo e prova HMAC no `/api/health`; cleartext só para `127.0.0.1`. Dependências próprias em `backend/requirements-android.txt` (sem webauthn/pywebpush, `cryptography==42.0.8` com as exceções do pip-audit documentadas) e wheels do pydantic-core 2.50.2 geradas pelo `wheels-android.yml` (cibuildwheel), versionadas com `SHA256SUMS`. `apk-local.sh` gera e instala o sabor novo. Por enquanto é só prova técnica: a tela ainda não usa esse backend (fatias S1a/S1b).
- Android (S1a, casca do sabor `local`): a casca Kotlin (`RuntimeBackend`) sorteia o token por processo, sobe o backend e só o marca `pronto` depois de conferir a prova HMAC; o plugin Capacitor `BackendLocal` (`estado`, evento `estado`, `info` só em `pronto`, `reiniciar`, `pastaDeDados`) existe só no `local`. O APK passa a mostrar a versão real (`VERSION` empacotado ao lado de `app/`).
- Android (S1b, front no modo local): o sabor `local` abre pela `TelaBackend` e fala com o backend do próprio aparelho, pelo mesmo caminho de boot do desktop (`TelaBackend` → sessão → Bloqueio → App). O modo é decidido em tempo de execução (`isAndroidLocal()` = Android com o plugin `BackendLocal`), então um `dist/` só serve web, iOS, `nuvem`, `local` e desktop. `backendLocal.ts` ganhou um adaptador de casca Tauri × Capacitor com o mesmo núcleo. No Android não há "Abrir pasta de dados".
- Android (S2, offline + ciclo de vida): o sabor `local` funciona sem rede. Em modo avião entra, cria, edita, exclui e reabre com o dado lá, e 20 force-stops no meio de escritas não quebraram o banco. No boot, o backend roda `PRAGMA quick_check` e copia o banco antes de migração pendente; banco corrompido vira `falhou` com o motivo, sem tocar no arquivo. O que é de servidor (passkey, push, servidor, `.ics`, banner de versão) some da tela e dá 404 no backend do aparelho. Config › Dados mostra a pasta de dados, e o cadastro diz que os dados ficam no aparelho. O anexo abre no app padrão pelo FileProvider do sabor `local`, que expõe só `uploads/` e `exportacoes/`.

### Alterado

- Android: o APK de hoje vira o sabor `nuvem` (mesmo `applicationId`, assinatura e conteúdo); `apk-release.sh`/`apk-teste.sh` usam `assembleNuvemRelease`/`assembleNuvemDebug`. O backend só importa as rotas de passkey (webauthn) fora do modo desktop/Android; a VPS segue igual.
- Service worker: o registro sai do plugin do Vite (`injectRegister: false`) e passa ao `main.tsx`, que registra só fora do backend local (web, iOS e `nuvem` como antes) e desregistra sobras no `local`.
- Desativar o MFA passa a exigir a senha atual além do código TOTP (Configurações pede a senha antes de desativar). Senha errada é recusada antes de o código ser avaliado.
- `FINCONTROL_ENV` é obrigatório: sem ele o backend recusa subir. Desenvolvimento usa `FINCONTROL_ENV=dev` explícito (inclusive em `python -m app.setup_user`); produção usa `FINCONTROL_ENV=production`; o desktop e o Android são modos embutidos e não precisam definir. O wrapper experimental do macOS (`macos/`) passa `FINCONTROL_ENV=dev` por padrão ao backend que ele sobe.
- Com `FINCONTROL_ENV=production`, o status público da conta (`GET /api/auth/status`) responde sempre `{"configurado":true}` e o login sem conta devolve o mesmo 401 genérico de senha errada; a criação de conta pela interface só existe em dev/local (produção usa `python -m app.setup_user`). Isto vale **só** com `FINCONTROL_ENV=production`: em dev, desktop, Android e qualquer outro valor (por exemplo `staging`) o status segue honesto — é ele que sustenta o fluxo de criar a conta — e o login sem conta continua 503 informativo. Por isso, em produção `/api/auth/status` não prova que há conta: confira o log do serviço (aviso "NENHUMA CONTA CONFIGURADA") ou rode `python -m app.setup_user`.
- Passkey: `GET /api/auth/webauthn/status` é constante (`{"cadastrado":true}`) e `login/begin` responde igual com e sem passkey cadastrada; o botão "Entrar com passkey" aparece sempre e a isca cai no formulário de senha. Isto substitui o contrato descrito na entrada de passkeys de uma versão anterior (em que `status` informava se havia credencial).

### Segurança

- **ATENÇÃO — antes do próximo `deploy.sh` na VPS que já existe:** o `preflight.sh check` agora recusa o deploy sem `FINCONTROL_BACKUP_PUBKEY` válida, e ele roda **antes** do `git pull`. Por isso a primeira atualização depois desta mudança falha até a VPS ter o `age` instalado e a chave pública (sem aspas) no `backend/.env`. Siga o passo do [`deploy/README.md`](deploy/README.md): instalar `age`, gerar a chave, definir `FINCONTROL_BACKUP_PUBKEY` no `backend/.env` e testar um backup + restore. O deploy também passa a instalar com `pip install --require-hashes -r requirements.lock`.
- Release: `tauri build` roda com `--locked`; `scripts/versao.sh` passa a sincronizar e conferir também o `frontend/src-tauri/Cargo.lock` (sem isso o build `--locked` quebra); `latest.json` falha quando uma plataforma aparece duas vezes (o MSI é preferido ao NSIS).
- Desktop (Windows): o backend embutido liga a porta com `SO_EXCLUSIVEADDRUSE` (outro processo do mesmo usuário não consegue mais tomar ou compartilhar a porta; nos demais sistemas segue `SO_REUSEADDR`), e a prova de prontidão do `/api/health` passa a ser `HMAC-SHA256(token, "{porta}:{nonce}")`, o que amarra a resposta à porta. A casca Rust, o APK `local` e o smoke do `release.yml` recusam o protocolo antigo. **O app desktop e o APK `local` precisam ser regerados juntos** (o APK com `bash frontend/scripts/apk-local.sh`); uma tag só com um dos dois não deve sair. Risco residual: a janela entre a escolha da porta e o bind (perder a corrida vira nova tentativa).
- **TOTP cifrado em repouso** (migration `024`): a semente do 2FA deixa de ficar em texto plano em `config` (`totp_secret`) e passa a `totp_secret_enc`, cifrada com a `FINCONTROL_FERNET_KEY`. Gatilhos impedem recriar o texto plano e o backfill no boot só apaga o texto plano depois de conferir que a cópia cifrada decifra. **Pré-deploy:** a `FINCONTROL_FERNET_KEY` passa a ser necessária para entrar — tenha backup dela junto do banco antes de subir esta versão; ela precisa ser estável. Chave perdida ou trocada = login 503 ("MFA indisponível"); a volta depende do modo: VPS, `python -m app.setup_user`; desktop e Android não têm CLI — restaure a cópia `pre-migracao-*.db` (veja "Recuperação do 2FA" no `README.md`) e, sem cópia, o 2FA não é recuperável. **Rollback:** depois da 024 um build antigo enxerga o MFA como desativado; para voltar, restaure o backup de pré-deploy (VPS: `deploy/backup.sh`; desktop e Android: `pre-migracao-*.db`). Backups e cópias `pre-migracao-*.db` feitos **antes** desta versão continuam guardando a semente do 2FA em texto plano: trate-os como sensíveis e apague os que não precisar.
- Login: o teto passa a ser só por IP (5/min); some o balde global de 30/min, com que um atacante esgotava a cota e trancava o dono fora.
- Erros do provedor de IA chegam ao app como mensagens fixas; o detalhe vai só ao log do servidor, com `sk-…` redigido.
- Feed de calendário `.ics` limitado a 10 requisições por minuto por IP.
- Dependências com alertas novos que reprovavam o workflow `Security` em todo PR: `vite` 7.3.7 → 7.3.8 (GHSA-p4f5-76q4-ffq7, RCE no servidor de dev exposto na rede; o `npm audit --omit=dev` o conta por vir via `@tailwindcss/vite`) e `terser` → 5.51.4 (GHSA-6jpm-p5cq-9q44). No Tauri, `serde_json` 1.0.151 → 1.0.157 (RUSTSEC-2026-0649/0650/0659), `url` 2.5.8 → 2.5.9 e `cookie` 0.18.2 → 0.18.4; as exceções de `url` e `cookie` saem do `.cargo/audit.toml`, ficam só as do `zip` do updater.
- Troca ou desativação do 2FA: as sessões são revogadas e a sessão do aparelho atual é reemitida **só se o pedido trouxer o refresh da sessão atual**; um access roubado + código TOTP não obtém token. `/auth/mfa/iniciar|confirmar|desativar` têm 5/min por IP e `confirmar`/`desativar` passam a usar o anti-replay de TOTP; `_bump_refresh_version` é atômico (PR #104).
- Refresh token exige as claims `exp`, `type`, `ver` e `jti`. As origens dos apps (Capacitor, Tauri) deixam de receber `Access-Control-Allow-Credentials` (o app nativo manda `credentials: "omit"`): **publicar primeiro os builds novos do iOS e do APK `nuvem`, depois a VPS**. `/importar/analisar` e `/importar/confirmar` limitados a 10/min por IP. Os 3 falsos positivos de SQL do semgrep deixam de aparecer (PR #103).
- CI: o semgrep do `security.yml` (`returntocorp/semgrep-action`, que quebrava com `invalid rule severity value: MEDIUM` sem reprovar o job, ou seja, a SAST não rodava) foi trocado por `semgrep==1.187.0` via pipx (`p/owasp-top-ten --error`), com `pip-audit==2.10.1` e `timeout-minutes` (PR #100).

- Access token revogável: o JWT de acesso leva a versão de sessão (`ver` = `refresh_version`) e `require_auth` a confere, exigindo também `exp`, `type` e `ver`. `logout?todos=1`, reuso de refresh, `setup_user`, troca do autenticador 2FA e desativação do 2FA derrubam os access já emitidos (antes valiam até 30 min). Access sem `ver` é recusado e o cliente renova sozinho. Passkeys passam a exigir verificação do usuário (`userVerification: required`) no cadastro e no login (PR #93).
- Desktop: `cofre_ler`/`cofre_gravar`/`cofre_apagar` só aceitam `token` e `refresh_token`; antes, JS no WebView lia `backend_secret_key` e `backend_fernet_key` do backend embutido (PR #89).
- Desktop (Windows): o backend só sobe se o app conseguir prendê-lo a um Job Object; sem isso a tela do backend explica em português e não há reinícios em rajada (PR #94, decisão em aberto: `docs/runs/onda-1-2026-12/DECISIONS.md`).
- IA: os 8 endpoints pagos que não tinham teto (`categorizar`, `categorizar-lote`, `estrategia-meta`, `planejar-meta`, `interpretar`, `orientacao-compromisso`, `priorizar-compromissos`, `plano-compromisso`) ganham 10/min, como `perguntar`/`extrair`/`insights`. OFX 2.x passa a ser lido com `defusedxml` (DTD/entidades recusadas com 422). Migration que desliga FKs roda `PRAGMA foreign_key_check` antes do COMMIT. `deploy/backup.sh` exige `FINCONTROL_BACKUP_PUBKEY` quando há `FINCONTROL_BACKUP_REMOTE` (o envio em claro foi removido) (PR #90).
- `react-router-dom` 7.18.5 (corrige GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj e GHSA-mjj8-rxh9-q8f5); `npm audit --audit-level=high` volta a sair 0 (PR #87).
- `release.yml`: novo job `guarda` recusa release fora de tag `vX.Y.Z[-sufixo]` e quando a tag diverge de `VERSION`, `package.json`, Xcode ou `Cargo.toml` (PR #91).

- Android (S1a): `FINCONTROL_MODO=android` liga o modo desktop do backend e é o único modo em que a guarda aceita a Origin `https://localhost` (no desktop ela continua 403); Host, token e bind só em `127.0.0.1` valem igual. SECRET_KEY e Fernet são sorteados no 1º uso e guardados cifrados (AES-256-GCM, chave do AndroidKeyStore sem autenticação do usuário) fora de `files/`; chave sumida ou texto cifrado inválido dá `falhou`, nunca segredo novo. O logcat da casca não leva token, nonce, prova, segredo nem traceback. O build do `local` copia só `.py`, `migrations/*.sql` e `VERSION` e falha se uma wheel não bater com o `SHA256SUMS`.
- Android (S1b): `android.loggingBehavior: "none"` no `capacitor.config.ts`. Em build debug, o Capacitor gravava no logcat o resultado de toda chamada de plugin, inclusive o token do `info()` e o conteúdo do `SecureStorage`. No `local`, o token do backend fica só em memória; o JWT e o refresh ficam no Keystore (`SecureStorage`), como no desktop; localStorage, sessionStorage e IndexedDB não guardam sessão.
- Android (S2): `POST /api/anexos/{id}/abrir` no modo Android devolve `{caminho}` em vez de abrir no servidor, só para arquivo dentro de `uploads/`, com extensão aceita e login. A casca valida de novo (caminho canônico, sem link) e libera leitura só para aquele URI.
- Desktop (etapa 3a, `FINCONTROL_MODO=desktop`): guarda ASGI (`backend/app/desktop_guard.py`) em toda requisição — `Host` diferente de `127.0.0.1:<porta>` dá 400 `host_invalido`, `Origin` fora de `tauri://localhost`/`http://tauri.localhost` dá 403 `origem_invalida` (`http://localhost:1420` só com `FINCONTROL_DESKTOP_DEV=1`), e `X-FinControl-Token` ausente ou errado dá 401 `token_local` (`hmac.compare_digest`). Sem token de 64 hex, Fernet e `SECRET_KEY` ≥ 32, o backend desktop não sobe.
- Desktop: prova de prontidão sem entregar o token. `GET /api/health` com `X-FinControl-Nonce` (32 hex) devolve `HMAC-SHA256(token, nonce)` (esta forma foi substituída por `HMAC-SHA256(token, "{porta}:{nonce}")`, ver Segurança), e a casca só marca `pronto` se a prova confere; o health deixa de receber o token.
- Desktop: CORS só das origens Tauri, sem credenciais e com headers explícitos; sem cookie de refresh; `/docs`, `/redoc` e OpenAPI desligados; passkey, push, calendário e feed `.ics` não montados (404); o backend não serve o `frontend/dist`.
- Desktop: segredos saem do `os.environ` logo depois de o app importar (`cripto.py` resolve a chave Fernet uma vez, no import) e o `uvicorn` sobe com `proxy_headers=False` (`X-Forwarded-For` não fura mais o rate limit).
- Desktop: `POST /api/anexos/{id}/abrir` abre o anexo no app padrão do sistema, só com login, só dentro de `uploads/` e só com extensão aceita (204). A rota não existe fora do desktop.
- Desktop (etapa 4): o token local (`X-FinControl-Token`) e o JWT só saem para o backend local já pronto — antes disso a requisição nem é feita e cai no caminho offline; base e token ficam só em memória. Requisições com `credentials: "omit"`; 401 `token_local` relê o `backend_info` e repete uma vez, sem refresh nem logout. Service worker: o build desktop gera um `sw.js` autodestrutivo (`selfDestroying`, sem registro nem manifest), inofensivo porque nada o registra — mas ele não substitui o SW de um build anterior no WebView2 (a atualização falha); no Windows a limpeza é a pasta `Service Worker` do perfil apagada pelo `lib.rs` (ver Corrigido). O boot do desktop também desregistra o que encontrar.
- `release.yml`: o smoke do backend congelado confere a prova HMAC do health (com a porta), 401 sem token, 200 com token e que um 2º bind na porta do sidecar falha.
- Re-enrolment de MFA exige TOTP vigente ou senha se já houver `totp_secret`.
- `setup_user` bumpa `refresh_version` e apaga `refresh_tokens` após gravar senha/2FA.
- `refresh_token` no JSON só sai se a Origin estiver em `ORIGENS_NATIVAS` (`X-Client` sozinho não basta).
- Rate limit (10/min) em `POST /ia/perguntar`, `/extrair`, `/extrair-itens` e `/insights`.
- Subscribe de push recusa endpoint que não seja HTTPS de host conhecido (SSRF).
- Download de anexo confina o path com `resolve`/`is_relative_to`.
- POST de saldo usa `BEGIN IMMEDIATE` e relê o último saldo na transação.
- PATCH/DELETE de passkey inexistente devolve 404.
- Dependências atualizadas pelos alertas GHSA que o `npm audit` da CI apontou: `@capacitor/android` e `@capacitor/ios` 8.4.3 (com `capacitor-swift-pm` 8.4.3 no iOS), `vite` 7.3.7 e `source-map-js` 1.2.2.
- CI: as 17 actions de `release.yml` e `security.yml` fixadas pelo SHA do commit, com a tag em comentário (`@<sha> # v4`); o secret `VITE_API_BASE` sai do `env` do workflow e fica só nos passos `tauri build`.
- CI: a chave de assinatura do updater (`TAURI_SIGNING_PRIVATE_KEY` e a senha) sai do `env` do job `build` de `release.yml` e fica só nos dois passos `tauri build` — `npm ci`, actions de terceiros e `pip install` não a recebem mais.
- `frontend/.npmrc`: `min-release-age=7` — o npm ≥ 11.10 só instala versões publicadas há mais de 7 dias; o npm 10 da CI (Node 22) ignora a chave, e lá vale o lockfile.
- `.gitleaks.toml` na raiz: regras padrão do gitleaks + uma exceção só para o ID da chave pública do updater (`plugins.updater.pubkey` do `tauri.conf.json`), nesse arquivo e na regra `generic-api-key`.
- 26 supressões `nosemgrep` com motivo, cada uma só da regra citada: SQL com valores via `?` e fragmento fixo ou em allowlist (24), regra de Flask num helper FastAPI (`webauthn_routes.py`) e a activity launcher do Android, que tem de ser exportada. `scan.py security` sem achados (run `fincontrol-r12-scanner`).

### Corrigido

- Duas abas offline com a mesma fila não reenviam mais cada escrita em dobro quando a conexão volta: o replay da fila passa por uma trava entre abas (Web Locks) — só uma aba drena por vez, a outra espera o próximo gatilho; sem suporte a Web Locks, o comportamento é o anterior.
- Migração que desliga as FKs (rebuild de tabela, como a 016) confere só as tabelas que mexe e as filhas que apontam para elas, em vez do banco inteiro; órfão antigo e alheio deixa de derrubar o boot, e órfão criado pela migração continua desfazendo-a. Mensagem de falha em português e sem dados do usuário (PR #102).
- Passkeys: com o access vencido ou revogado, listar, remover e cadastrar passkey renovam a sessão e repetem a chamada uma vez, em vez de falhar com 401. O 429 devolve `{"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."}` com `Retry-After` (PR #101).
- Sessão vencida (refresh recusado) não descarta mais a fila de escritas offline: tokens e cache saem e a fila é reenviada depois do novo login. Troca de servidor continua descartando (PR #99).

- Fila de escrita offline: em IndexedDB real (navegador/WebView) todo `put` na loja `fila` falhava com `DataError` (loja com `keyPath: "id"`, registro `{chave, valor}`), então escrever offline nunca funcionou fora dos testes em memória. As duas lojas usam `keyPath: "chave"`, o banco sobe para a versão 2 e recria a `fila` na migração, sem tocar no cache. `onblocked` rejeita com mensagem clara (PR #95).
- Ao encerrar a sessão (sair, sair de todos, sessão expirada, troca de servidor) o app apaga o cache offline de leituras e a fila de escritas pendentes; antes eles sobreviviam e podiam aparecer para outra conta ou ser reenviados a outro servidor. Biometria cancelada / "Entrar com senha" apaga tokens e cache mas mantém a fila. A limpeza tem teto de 2 s para o redirecionamento ao `/login` sempre acontecer (PR #88).

- Banco: o commit passou a acontecer antes da resposta (`Depends(get_db, scope="function")` em todas as rotas, FastAPI ≥ 0.121). Antes, o cliente recebia 200 e o commit vinha depois: o processo morrer nesse meio perdia a escrita, e erro no commit não virava 500.
- Banco: cada migration roda numa transação junto com o registro em `schema_migrations` — erro ou app fechado no meio não deixa mais o banco pela metade (nem trava as aberturas seguintes), e o `PRAGMA foreign_keys=OFF` pedido pelo script vale de verdade (desligado antes do `BEGIN`, religado depois).
- If-Match: `categorizar-lote`, `estrategia_texto` e `orientacao_texto` incrementam `versao`.
- Boot nativo: falha do cofre mostra tela de erro em vez de `#root` vazio; ErrorBoundary nas rotas.
- Fila offline: 409 = conflito; 404 em DELETE = descarta; 400/422 = erro permanente.
- Mutação em id otimista (negativo) recusada; edição/exclusão escondidas em pendentes.
- Dashboard/Variáveis/Entradas ignoram resposta antiga ao trocar competência.
- `AnexoCampo` sem `capture="environment"` (picker nativo aceita PDF no iOS).
- Rota desconhecida redireciona para `/`; clique em notificação navega para `data.url`.
- Configurações: “Sair de todos os aparelhos” chama `POST /api/auth/logout?todos=1`.
- iOS: `NSFaceIDUsageDescription` e `NSCameraUsageDescription`; Android: `allowBackup=false`.
- Release desktop: `src-tauri/build.rs` (sem ele o build falhava com `OUT_DIR env var is not set`), `[lib] fincontrol_lib` no `Cargo.toml` e `Cargo.lock` atualizado.
- Desktop: `isTauri()` usa a detecção oficial do Tauri 2 (`window.__TAURI__` só existe com `withGlobalTauri`).
- CORS: `http://tauri.localhost` (origin do Tauri 2 no Windows) em `ORIGENS_NATIVAS`.
- `latest.json`: usa os pacotes do updater v2 (`.app.tar.gz`, `.msi`/`-setup.exe` + `.sig`) e falha se faltar Windows ou Mac arm64.
- `release.yml`: Mac só arm64 (`--bundles app,dmg`); tag com `-` publica como pré-release; publica `-setup.exe` em vez dos `.zip`.
- Desktop: reiniciar o backend duas vezes seguidas não deixa mais dois processos no mesmo banco; a geração nova espera o processo anterior sair (limite de 5 s) e geração obsoleta não sobe processo (`sidecar.rs`).
- Desktop (Windows): sem janela de console junto do app no release (`windows_subsystem = "windows"` fora de debug, `main.rs`).
- Desktop (Windows): o app não fica mais preso na interface velha ("Servidor do FinControl") num perfil do WebView2 com o `sw.js` de um build anterior. A cada abertura, antes de criar a janela, o `lib.rs` apaga só `EBWebView/Default/Service Worker` dos dados locais do app (melhor esforço; banco, anexos, IndexedDB e localStorage ficam).
- Desktop: a barra offline diz "O FinControl está reiniciando — mostrando dados salvos…" e "… aguardando o FinControl voltar." durante o reinício do backend local, em vez de "Sem conexão"; web e Capacitor sem mudança. Acabamento: o caminho da pasta de dados quebra sem cortar palavra, "Tentar de novo" vira "Tentando de novo…" durante o reinício e o título da falha fica equilibrado em duas linhas.
- Bloqueio biométrico (desktop e nativo): o login por senha (inclusive cadastro + "Pular por enquanto" e confirmação do MFA) não é mais seguido da tela "FinControl bloqueado", e o "Entrar com senha" do bloqueio deixa de voltar em laço. O login grava uma marca de uso único na `sessionStorage` (vale 30 s) que a carga seguinte consome; abertura a frio de verdade e resume após 5 min continuam trancando (run `fincontrol-r10-mac`).
- macOS: o prompt do Touch ID lê "FinControl está tentando desbloquear o FinControl." (o motivo ia no imperativo).
- Fora do macOS, o prompt da biometria volta a ser uma frase completa: "Desbloqueie o FinControl" no Windows Hello, no iOS e no Android, que mostram o motivo sozinho; no Mac segue "FinControl está tentando desbloquear o FinControl." (run `fincontrol-r11-achados`).
- Bloqueio biométrico: a tela do MFA esquecida no fundo por mais de 5 min depois do cadastro agora pede a biometria ao voltar (antes, "Pular por enquanto" abria o app sem ela); cadastro + "Pular" logo em seguida continua abrindo sem bloqueio.
- Desktop: o `backend.log` (e o `backend.log.1` da rotação) passa a ficar em `<pasta de dados>/logs/`, a pasta que "Abrir pasta de dados" mostra. Logs antigos ficam no lugar velho (`~/Library/Logs/...`, `%LOCALAPPDATA%\...\logs`). No Windows, a pasta de dados fica no perfil Roaming (`%APPDATA%`).
- Boot: `sessionStorage` indisponível não derruba mais a abertura; sem storage não há marca de login por senha, e a carga tranca se houver sessão e biometria.

### Drafts não mesclados (fora da main)

Os PRs #96 e #97 seguem como draft em branches `origin/nx/*` e não estão no código da `main`; o texto abaixo descreve o que eles trazem, não o que foi entregue.

- Backup em zip no backend (S4a / etapa 5 do desktop local, sem UI ainda): `POST /api/dados/exportar` gera um zip único com `manifest.json` (versão, migrations, contagens e somas por tabela, sha256 dos arquivos), `fincontrol.db` (cópia pela API de backup do SQLite) e `uploads/`; `POST /api/dados/importar/analisar` valida o zip num staging e devolve o relatório origem × destino sem tocar nos dados; `POST /api/dados/importar/aplicar` faz cópia prévia em `backups/pre-importacao-<carimbo>.db` e troca o banco de forma atômica. Ficam fora do zip senha, TOTP, sessões, passkeys, push, token do `.ics` e chave de IA; quem importa continua logado (PR #97).
- Android `local` (S3a parcial, PR #96, **não compilado**): `dataExtractionRules`/`fullBackupContent` tiram o cofre e a pasta de dados da cópia na nuvem e da transferência entre aparelhos; `TelaBackend` explica em português as falhas de banco do boot; `conferirWheelsLocal` também barra sdist em `wheels/`.
- Backup em zip (PR #97, draft): a comparação de schema deixa de normalizar o DDL e confere também as pragmas de tabela/índice/FK; `perfil_*` do zip não sobrevive; checagem de espaço (507), poda para as 3 últimas cópias prévias, 503 de escrita durante a troca, timeout de upload (408), limpeza de staging vencido, `sqlite_sequence` e `*_cents` validados.
- Android `local`: `abrirAnexo` com caminho malformado ou recusado pelo sistema recusa com código em vez de derrubar o app; sem app para abrir o anexo, `AnexoCampo` e `Importar` avisam (PR #96, não compilado).

## [1.2.1] — 2026-09-15

Correções de segurança: senha, first-claimer, backup cifrado e CI.

### Segurança

- **Senha mínima 6 → 12** (`backend/app/auth.py`, espelho em `Login.tsx`).
- **`POST /api/auth/cadastro` bloqueado em produção (403)** — a conta nasce
  só via `python -m app.setup_user`; fim da janela first-claimer em VPS
  nova/restaurada. Aviso de boot e `deploy/README` atualizados.
- **Backup com criptografia age opcional** (`FINCONTROL_BACKUP_PUBKEY`): com
  ela, o offsite recebe só `.age`; sem ela, aviso de backup em claro.
  Permissões 700/600 no destino; `preflight.sh check` exige `FERNET_KEY`
  válida (não só não-vazia).
- **Rate limit em `POST /api/anexos`** (10/min por IP) e feed `.ics` com
  `Cache-Control: private, no-store`.
- **CI de segurança** (`security.yml`): pip-audit + semgrep + npm audit +
  gitleaks; `release.yml` serializado por ref, chave de assinatura Tauri
  escopada ao job de build.
- **Dependência**: nanoid ≥ 3.3.18 (GHSA-2v37-7h3g-55p8); `npm audit` limpo.

## [1.2.0] — 2026-09-12

Confiabilidade dos dados: edição concorrente reconciliável, offline real com
fila e conflito visível, cofre do aparelho para os tokens, servidor escolhido em
runtime e distribuição assinada de macOS/Windows.

### Adicionado

- **`If-Match` em todas as tabelas mutáveis** (migration `018`): `versao` em
  `lancamentos_variaveis`, `lancamentos_fixos`, `entradas`, `metas`,
  `metas_itens`, `metas_aportes`, `categorias`, `orcamentos` e `parcelamentos`.
  PATCH/DELETE (e o `PUT` de orçamento) passam a aceitar `If-Match`; sem o
  cabeçalho seguem como antes. `test_concorrencia.py` cobre cada tabela. É a base
  da reconciliação do offline: dois aparelhos no mesmo id dão 409, nunca
  last-write-wins silencioso.
- **Offline com cache e fila** (IndexedDB, uma implementação para web/PWA/
  Capacitor/Tauri): GETs guardam o último snapshot e, sem rede, a tela mostra o
  dado salvo com o horário; escritas financeiras viram fila (`method`, `path`,
  `body`, `If-Match`) e são repetidas em `online`/foreground. 401 renova uma vez;
  409 vira **conflito** que não derruba o resto; 5xx volta como `erro` retentável.
  Banner de pendentes/conflitos com escolha "Atualizar dados" × "Manter minha
  edição". A escrita offline também é aplicada ao snapshot em cache (update
  otimista) nos recursos de forma conhecida. IA, anexos, passkeys, push e
  importação continuam online-only.
- **Cofre do aparelho + lock biométrico**: no nativo o access e o refresh saem do
  `localStorage` para o Keychain (macOS/iOS), Credential Manager (Windows) ou
  Keystore (Android); migração única lê o `refresh_token` antigo, grava no cofre e
  apaga. Gate de biometria na abertura a frio e no resume após 5 min (Touch ID /
  Windows Hello / Face ID), com fallback para senha + TOTP.
- **Servidor em runtime (nativo)**: `getApiBase()` resolve cofre > `VITE_API_BASE`
  > same-origin; campo "Servidor" em Configurações (trocar encerra a sessão) e
  tela de primeiro aviso quando não há default bakeado.
- **Updater assinado (Tauri)** e workflow `release.yml`: `macos-latest` gera
  `.dmg`, `windows-latest` gera `.msi` (NSIS como fallback), assinatura com a
  chave privada só em GitHub Secrets e publicação no repo público
  `devrafaelbrauner/fincontrol-releases`, com `latest.json` montado por
  `scripts/latest-json.mjs`. Banner de versão no Capacitor.

### Alterado

- `scripts/checar-api-base.mjs`: `VITE_API_BASE` ausente deixa de ser erro de
  build — o app pede o servidor na primeira abertura.
- `isNativo()` extraído para `plataforma.ts` (Capacitor **ou** `__TAURI__`),
  reexportado por `api.ts`.

## [1.1.0] — 2026-09-11

Acesso multiplataforma sem Python local: o Mac vira cliente Tauri como o
iPhone/Android já eram, a navegação vira hub e o login ganha passkeys.

### Adicionado

- **App macOS em Tauri 2** (`frontend/src-tauri/`, `npm run macos`): janela
  nativa servindo o bundle `frontend/dist`, cliente `X-Client: native` contra a
  VPS via `VITE_API_BASE` (obrigatório, checado em build). O wrapper AppKit em
  `macos/` fica como fallback experimental/rollback.
- **Hub**: `App.tsx` sem sidebar/bottom-nav/sheet "Mais" — chrome mínimo (logo,
  competência, busca, tema, sair + FAB) e grade de 12 atalhos no Dashboard
  **acima** do resumo financeiro. Rotas atuais permanecem; internas voltam → `/`.
- **Passkeys (WebAuthn)**: registro autenticado + login sem senha
  (`/api/auth/webauthn/{register,login}/{begin,finish}`, migration `017`,
  `webauthn>=3.0`), com `sign_count` anti-clonagem, desafio one-shot de 5 min e
  `rpId`/`origin` do host de produção (`GET /api/auth/webauthn/status` para o
  botão do login, sem criar desafio; hoje constante e com `login/begin` opaco —
  ver "Alterado" em [Não lançado]). Login web mostra "Entrar com passkey"
  primeiro (senha+TOTP em "Outra forma"); Configurações lista as credenciais.
- **Association nativa** (placeholders documentados até haver domínio/Team ID):
  AASA + `assetlinks.json` no Caddy, Associated Domains no iOS (entitlements),
  `intent-filter` com `autoVerify` no Android, mesmo `rpId` no Tauri.
- `tzdata` como dependência (Windows não tem base tz própria) e `tzdata`/`webauthn`
  no `requirements.txt`; `test_webauthn.py` e `isNativo()` cobertos no
  vitest; `versao.sh` + `test_versao.py` passam a sincronizar o `Cargo.toml`.

### Alterado

- `isNativo()` (Capacitor **ou** `__TAURI__`) no throw de `VITE_API_BASE` e no
  refresh single-flight; CORS inclui `tauri://localhost`,
  `https://tauri.localhost` e `:1420` (dev).
- `macos/README.md` e root `README.md`: caminho diário Mac = Tauri.

### Corrigido

- Login por passkey agora grava a sessão (`aplicarSessao`); sem isso o finish
  autenticava no servidor e o cliente voltava para o login.
- Em produção, `FINCONTROL_WEBAUTHN_RP_ID`/`ORIGIN` são obrigatórios (não derivam
  do header Host).
- `pytest` no Windows: `ZoneInfo("America/Sao_Paulo")` sem `tzdata` + leitura
  de migration sem `encoding="utf-8"` (cp1252 quebrava acentos).
- `vitest` sem DOM: `isNativo()` não toca em `window` inexistente.

## [1.0.0] — 2026-08-30

Primeira versão numerada. O aplicativo já estava em produção e em uso diário
antes disso; o que muda hoje é que passa a existir um número que diz **qual**
código está no ar.

### Adicionado

- Versionamento semântico com fonte única em [`VERSION`](VERSION). O
  `package.json`, o `MARKETING_VERSION` do Xcode e o `FastAPI(version=...)`
  deixam de ser cópias soltas e passam a ser espelhos conferidos por
  `backend/tests/test_versao.py`.
- `./scripts/versao.sh` para subir a versão e sincronizar os espelhos numa
  operação só.
- `GET /api/versao`, autenticado, para saber que versão está de pé num ambiente.

### Corrigido

- As cópias da versão **já estavam divergentes**: `package.json` e a API diziam
  `0.1.0` enquanto o projeto Xcode dizia `1.0`. Todas passam a dizer `1.0.0`.

---

## Antes do versionamento

O que segue não são versões — são os marcos do desenvolvimento entre 25/07 e
30/08 de 2026, reconstruídos a partir dos 67 PRs mergeados. Nenhum deles chegou
a ser publicado sob um número, e por isso ficam fora da lista acima. Cada marco
aponta os PRs que o compõem, para quem quiser o detalhe no histórico do git.

### Aplicativos e distribuição

- **APK Android de release assinado**, apontado para a VPS, com keystore fixa e
  `versionCode` próprio (#58, #64, #66). Antes disso houve um APK de teste
  separado, com pacote e nome distintos para conviver no mesmo aparelho (#43,
  #46).
- **Apps iOS/iPadOS via Capacitor**, incluindo a autenticação cross-origin que o
  WebView exige — o refresh token passa a trafegar no corpo quando o cliente se
  identifica como nativo (#12, #23, #38).
- **Wrapper macOS em AppKit** que sobe o backend sozinho, com anexos em janela
  própria (#13, #16, #17).

### Deploy

- VPS com Caddy (HTTPS), systemd e frontend estático servido same-origin (#5,
  #10, #19).
- Recusa de subir com segredo padrão ou sem chave de criptografia, ordem do CSP
  e variáveis de ambiente do Caddy (#47).

### Funcionalidades

- **Compromissos**: cadastro, acompanhamento e plano de quitação (#36, #40); na
  versão 1.0.0 passam a exigir só o nome (#57).
- **Orçamentos** em dois níveis, com parcela futura (#32, #35).
- **Compras parceladas**, com exclusão da série inteira (#29).
- **Metas** e sua leitura no painel (#24, #25).
- **Análises e histórico**, com comparativo entre meses e tendência por
  categoria (#28).
- **Busca global**, com acento e filtros de data (#30, #34).
- **Lembretes** por push e feed `.ics` assinável por token (#26).
- **Importação de documentos** e extração assistida por IA via OpenRouter (#8,
  #14).
- **Assistente** cuja conversa vira memória e mora no servidor (#65).
- **Contas bancárias**, categorias padrão e cadastro da conta (#15, #20).

### Sincronização entre aparelhos

- Corrida do `/refresh` que deslogava todos os aparelhos: resolvida dos dois
  lados, com single-flight no cliente e janela de graça no servidor (#37, #42).
- Edição concorrente passa a usar `If-Match` por linha, no lugar do
  last-write-wins silencioso (#42).

### Visual

Três direções sucessivas, cada uma substituindo a anterior por inteiro: Liquid
Glass (#9), Premium Flat (#18) e **Mono editorial** (#48–#56), a vigente —
IBM Plex Sans com JetBrains Mono nos números, fontes auto-hospedadas porque a CSP
de produção recusaria uma externa. Depois vieram o ajuste para telas pequenas e
as convenções do Material 3 no Android (#59), o tratamento dos gráficos (#60–#62)
e o login (#22, #27, #45, #63).

Na versão 1.0.0, os glifos de texto que faziam papel de ícone viraram SVG — eles
caíam fora dos subsets da fonte e sumiam justamente nos aparelhos Android (#57).

[Não lançado]: https://github.com/devrafaelbrauner/fincontrol/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/devrafaelbrauner/fincontrol/releases/tag/v1.0.0
