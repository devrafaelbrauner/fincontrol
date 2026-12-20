# Deploy — FinControl (VPS + Caddy)

Arquitetura: **Caddy** (HTTPS automático) → **uvicorn** (systemd) → SQLite/uploads em disco.
Frontend é buildado para `frontend/dist/` e servido pelo Caddy (mesmo host → sem CORS).

Modelo de operação: **root orquestra** (systemctl/caddy/deploy.sh); o código pertence ao
usuário de sistema **`fincontrol`**, e todo git/pip/npm roda como ele (`sudo -u fincontrol`).

## Pré-requisitos

- VPS com Debian/Ubuntu, Python 3.12+, **Node ≥ 20.19, ≥ 22.13 ou ≥ 24** (exigência do
  Vite 7 e do ESLint 10 — o `Node 20+` genérico não basta: 20.0–20.18 quebram o build, e o
  ESLint 10 exige 22.13 ou mais recente na linha 22), `git`,
  `sqlite3` (CLI, para backup),
  e **Caddy** instalado (https://caddyserver.com/docs/install).
- **`age`** (obrigatório): `apt install age`. O backup é sempre cifrado e o
  `deploy/preflight.sh check` recusa o deploy sem o binário e sem a chave pública (passo 4).
- `rclone` se quiser backup offsite (recomendado): `apt install rclone` + `rclone config`.
- Um subdomínio (ex. `fincontrol.seudominio.com`) com **registro A** apontando para o IP da VPS.
- **Firewall**: `ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable`.
- **Swap** (VPS pequena): o build do Vite/tsc pode estourar a RAM de uma CX22 sem swap —
  `fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`
  (persistir em `/etc/fstab`). Alternativa: buildar o `dist/` fora e enviar por rsync.

## Provisionamento inicial (uma vez, como root)

```bash
# 1. Usuário de serviço (sem home automático — o clone cria o diretório)
useradd --system --shell /usr/sbin/nologin --home-dir /opt/fincontrol -M fincontrol

# 2. Deploy key (o repositório é PRIVADO — https sem credencial falha)
install -d -o fincontrol -g fincontrol -m 700 /opt/fincontrol-ssh
sudo -u fincontrol ssh-keygen -t ed25519 -N "" -f /opt/fincontrol-ssh/id_ed25519
cat /opt/fincontrol-ssh/id_ed25519.pub
#   → cole em GitHub > repo > Settings > Deploy keys (somente leitura)

# 3. Clone como fincontrol (diretório destino não pode existir antes)
sudo -u fincontrol GIT_SSH_COMMAND="ssh -i /opt/fincontrol-ssh/id_ed25519 -o StrictHostKeyChecking=accept-new" \
  git clone git@github.com:devrafaelbrauner/fincontrol.git /opt/fincontrol
# Persiste a chave para os git pull futuros:
sudo -u fincontrol git -C /opt/fincontrol config core.sshCommand \
  "ssh -i /opt/fincontrol-ssh/id_ed25519 -o StrictHostKeyChecking=accept-new"
# O Caddy (usuário caddy) precisa LER o dist — sem isto: 403 em tudo.
chmod 755 /opt/fincontrol

# 4. Ambiente do backend
cd /opt/fincontrol/backend
# Diretório de dados (SQLite + uploads) — precisa existir ANTES do serviço subir,
# porque o systemd monta ReadWritePaths sobre ele (ProtectSystem=strict).
sudo -u fincontrol mkdir -p /opt/fincontrol/backend/data/uploads
chmod 750 /opt/fincontrol/backend/data
sudo -u fincontrol cp ../deploy/.env.example .env
chmod 600 .env                            # contém SECRET_KEY e FERNET_KEY
# Gere segredos fortes prontos para colar (SECRET_KEY + FERNET_KEY):
/opt/fincontrol/deploy/preflight.sh gen
# Chave do backup (age) — OBRIGATÓRIA. O preflight roda ANTES do `git pull` (deploy.sh) e
# recusa o deploy sem FINCONTROL_BACKUP_PUBKEY válida no backend/.env da VPS. Gere o par
# NUMA MÁQUINA SUA (não na VPS) e leve só a linha pública:
#   age-keygen -o ~/.fincontrol-keys/backup.age     # imprime "Public key: age1..."
# Cole essa linha em .env como FINCONTROL_BACKUP_PUBKEY=age1... (SEM aspas) e guarde a
# chave PRIVADA fora da VPS: só a pública cifra, e restaurar exige a privada.
nano .env    # FINCONTROL_ENV=production, SECRET_KEY, FERNET_KEY, COOKIE_SECURE=1, BACKUP_PUBKEY
# PRÉ-DEPLOY desta versão (migration 024, `totp_secret_enc`):
#  - FINCONTROL_ENV precisa estar definido (production): sem ele o backend recusa subir.
#  - A semente do TOTP passa a ficar CIFRADA com a FINCONTROL_FERNET_KEY e o texto
#    plano é apagado no primeiro boot (o backfill roda no startup, DEPOIS do backup
#    do deploy.sh). Logo, a chave passa a ser necessária para ENTRAR: ela precisa ser
#    estável e ter backup junto do banco. Chave perdida ou trocada = login 503
#    ("MFA indisponível"); a recuperação, no servidor, é `python -m app.setup_user`
#    (redefine senha e 2FA).
#  - ROLLBACK para um build anterior à 024: o build antigo enxergaria o MFA como
#    desativado. Restaure o backup de pré-deploy (banco + uploads) antes de voltar.
#  - Backups e `pre-migracao-*.db` anteriores a esta versão ainda guardam a semente do
#    2FA em texto plano: guarde-os como sensíveis e apague os que não precisar.
sudo -u fincontrol python3 -m venv .venv
sudo -u fincontrol .venv/bin/pip install --require-hashes -r requirements.lock
# Valide o .env antes de prosseguir (produção recusa subir com defaults):
/opt/fincontrol/deploy/preflight.sh check

# 5. Senha (e 2FA) do usuário único — CARREGUE o .env antes: sem ele o setup
# gravaria num banco diferente do que o serviço usa (FINCONTROL_DATA).
#
# ESTE PASSO VEM ANTES DO 6 E DO 7, e a ordem é de segurança, não de estilo:
# sem conta, ninguém consegue entrar: o /api/auth/cadastro web é bloqueado em
# produção (403) e a conta só nasce via setup_user. Mesmo cuidado ao restaurar
# backup ou trocar FINCONTROL_DATA: banco vazio no ar = instância sem dono.
# Em produção o status público da conta é constante (não revela se há dono),
# então NÃO confira por HTTP. Depois do setup_user, confirme que o log do serviço
# (`journalctl -u fincontrol`) NÃO tem o aviso "NENHUMA CONTA CONFIGURADA" e que o
# login entra.
sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.setup_user'

# 6. Serviço systemd
cp /opt/fincontrol/deploy/fincontrol.service /etc/systemd/system/
# ATENÇÃO: se mudar FINCONTROL_DATA no .env, ajuste ReadWritePaths na unit.
systemctl daemon-reload
systemctl enable --now fincontrol

# 7. Caddy — domínio, build e contato ACME num arquivo só
# Fonte de verdade única: o serviço do Caddy lê por EnvironmentFile, e o
# deploy/deploy.sh carrega o MESMO arquivo antes de rodar `caddy validate`.
# Com Environment= inline, o validate rodado pelo root veria as variáveis
# vazias — e o Caddyfile sem domínio vira um bloco global inválido, o que
# fazia todo deploy abortar sem recarregar o Caddy.
install -d -m 755 /etc/fincontrol
tee /etc/fincontrol/caddy.env >/dev/null <<'EOF'
FINCONTROL_DOMAIN=fincontrol.seudominio.com
FINCONTROL_FRONTEND_DIST=/opt/fincontrol/frontend/dist
FINCONTROL_ACME_EMAIL=voce@exemplo.com
EOF
chmod 644 /etc/fincontrol/caddy.env    # sem segredo; o usuário caddy precisa ler

mkdir -p /etc/systemd/system/caddy.service.d
tee /etc/systemd/system/caddy.service.d/fincontrol.conf >/dev/null <<'EOF'
[Service]
EnvironmentFile=/etc/fincontrol/caddy.env
EOF
cp /opt/fincontrol/deploy/Caddyfile /etc/caddy/Caddyfile

# Confirme que o DNS já resolve ANTES de subir: o Let's Encrypt limita 5 falhas
# de validação por hora, e reiniciar às cegas queima essa cota.
dig +short fincontrol.seudominio.com @1.1.1.1

# O validate precisa do mesmo ambiente do serviço (o shell não o herda):
set -a; . /etc/fincontrol/caddy.env; set +a
caddy validate --config /etc/caddy/Caddyfile
systemctl daemon-reload && systemctl restart caddy
journalctl -u caddy -f     # acompanhe até "certificate obtained"

# 8. Primeiro build do frontend
cd /opt/fincontrol/frontend
sudo -u fincontrol -H npm ci --include=dev && sudo -u fincontrol -H npm run build

# 9. Backup diário (obrigatório antes de usar de verdade)
cp /opt/fincontrol/deploy/fincontrol-backup.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now fincontrol-backup.timer
# Offsite: configure o rclone (rclone config) e defina no backend/.env:
#   FINCONTROL_BACKUP_REMOTE=b2:seu-bucket/fincontrol
# (FINCONTROL_BACKUP_PUBKEY já foi definida no passo 4: é obrigatória em todo deploy.)
/opt/fincontrol/deploy/backup.sh          # primeiro backup manual, valida o fluxo

# TESTE OBRIGATÓRIO de backup + restore, ANTES do primeiro deploy.sh: um backup que nunca
# foi restaurado não é backup. A chave PRIVADA nunca vai para a VPS: copie o `.age` mais
# recente para a SUA máquina (onde está a privada) e restaure numa pasta temporária:
ls -1d /var/backups/fincontrol/*/ | tail -1          # na VPS: pasta do último backup
#   scp root@vps:/var/backups/fincontrol/<pasta>/fincontrol.db.age .
age -d -i ~/.fincontrol-keys/backup.age -o /tmp/restore-teste.db fincontrol.db.age
sqlite3 /tmp/restore-teste.db "PRAGMA integrity_check"    # precisa imprimir: ok
rm -f /tmp/restore-teste.db
```

> **Atenção — primeira atualização depois desta mudança:** o `preflight.sh check` roda
> **antes** do `git pull` dentro do `deploy.sh`. Quem já tem uma VPS no ar precisa colocar
> `FINCONTROL_BACKUP_PUBKEY` no `backend/.env` e instalar o `age` **antes** de rodar o
> próximo `./deploy/deploy.sh`; sem isso o deploy aborta logo no início (sem `git pull`,
> sem build, sem reiniciar nada), listando o que falta.

Acesse `https://fincontrol.seudominio.com` — o Caddy emite o certificado automaticamente.

## Atualizações (um comando, como root)

```bash
cd /opt/fincontrol && ./deploy/deploy.sh
```

Valida o `.env` (inclui a chave `age` do backup), faz `git pull` (como `fincontrol`),
instala as dependências do backend **só com hashes verificados**
(`pip install --require-hashes -r requirements.lock`, Python 3.12), builda o
frontend, faz **backup do banco**, reinicia o backend (migrations rodam no startup),
valida e recarrega o Caddy e testa o `/api/health`.

## Backup e restauração

- **Diário automático**: `fincontrol-backup.timer` (03h30) → `deploy/backup.sh`:
  `sqlite3 .backup` com timestamp + `integrity_check` + `uploads.tar.gz`, retenção
  local de 14 dias em `/var/backups/fincontrol`, e `rclone copy` para o offsite se
  `FINCONTROL_BACKUP_REMOTE` estiver no `.env`. `FINCONTROL_BACKUP_PUBKEY` (chave pública
  `age`) é **obrigatória** em todo deploy (o `preflight.sh check` a exige): só o snapshot
  cifrado (`.age`) sobe; sem a chave o script faz o backup local, recusa o envio e sai com
  erro (nunca envia em claro). A chave se gera com `age-keygen` (só a pública fica na
  VPS). Para restaurar, `age -d -i <chave-privada> -o <saida> <arquivo>.age`.
- **Restauração** (testar 1x/trimestre): `systemctl stop fincontrol`, copiar o
  `fincontrol.db` do backup para `$FINCONTROL_DATA`, extrair `uploads.tar.gz` no
  mesmo lugar, `systemctl start fincontrol`. Restaurar o banco restaura o TOTP
  cifrado: a `FINCONTROL_FERNET_KEY` precisa ser a **mesma da época do backup**.

## Ícones e splash (regenerar sob demanda)

Os PNGs gerados estão versionados. Para regenerar a partir de `frontend/assets/`
(logo.svg/splash.png), rode sob demanda — o pacote não fica em devDependencies
porque a cadeia dele (tar/sharp antigos) concentrava as vulnerabilidades do npm audit:

```bash
cd frontend && npx @capacitor/assets generate --ios --android --pwa
```

## Apps Capacitor apontando para a VPS

A URL da API entra **em build time** e fica congelada no bundle: um deploy
atualiza o web, e **não** atualiza os celulares. Rebuildar é parte de trocar de
domínio.

```bash
cd frontend && VITE_API_BASE=https://fincontrol.seudominio.com npm run ios
cd frontend && VITE_API_BASE=https://fincontrol.seudominio.com npm run android
```

Os dois scripts recusam uma base que não sirva num aparelho de verdade —
ausente, vazia, `http://` ou apontando para `localhost`/`127.0.0.1`. Foi assim
que um bundle saiu apontando para `http://127.0.0.1:8001`, que num iPhone é o
loopback do próprio telefone: nada funcionava, e nada avisava. Para o teste em
rede local (abaixo), `FINCONTROL_BUILD_LOCAL=1` libera a checagem.

**CORS não precisa de configuração**: `capacitor://localhost` (iOS) e
`https://localhost` (Android) são sempre aceitas pelo backend. Não confunda as
duas — cada plataforma tem a sua, e são os defaults do Capacitor 8 (nenhum
`iosScheme`/`androidScheme` no `capacitor.config.ts`).

### APK de release (o app de verdade)

```bash
cd frontend && npm run apk:release
```

Faz o build acima já apontado para a VPS, compila a variante release, **confere
a assinatura e o `usesCleartextTraffic` no APK pronto** e copia o resultado para
`~/Downloads/Android/fincontrol.apk`. Instale com `adb install -r <apk>` — o
`-r` instala por cima e preserva a sessão; `adb uninstall` antes obriga a logar
de novo.

> `./gradlew assembleNuvemRelease` sozinho **não** serve, apesar de ser o comando
> óbvio: sem `signingConfig` ele entrega `app-nuvem-release-unsigned.apk`, e o
> Android recusa instalar APK sem assinatura. O build agora aborta com essa
> explicação em vez de produzir o arquivo inútil. (O `assembleRelease` sem sabor
> compila também o sabor `local`, que pede o `python3.13` do Chaquopy.)

**A keystore mora fora do repositório**, em `~/.fincontrol-keys/`
(`fincontrol-release.jks` + `keystore.properties` + `keystore-password.txt`),
criada na primeira execução do script e reutilizada para sempre. Aponte
`FINCONTROL_KEYSTORE_PROPERTIES` para outro lugar se precisar buildar em outra
máquina.

**Faça backup dela.** O Android identifica o app pela assinatura: com uma chave
diferente, atualizar por cima passa a ser recusado
(`INSTALL_FAILED_UPDATE_INCOMPATIBLE`) e só instala depois de desinstalar. Aqui
isso custa refazer o login e nada mais — o FinControl não guarda dado financeiro
no aparelho, o servidor é a fonte de verdade —, mas não há como recuperar a
chave depois de perdida.

O `versionCode` vive em `android/gradle.properties` e o script o incrementa a
cada execução; o `versionName` vem do `version` do `package.json`. **Commite o
`gradle.properties` depois de distribuir um APK**, senão o build seguinte repete
o número e a instalação por cima é recusada.

### Teste na rede local (APK debug)

**Contra o backend em HTTP**, precisa de duas permissões que
o build de produção não tem — e nenhuma delas é ligada por padrão:

```bash
cd frontend && npm run apk:teste
```

O script descobre o IP desta máquina, monta o bundle com ele, compila o APK
debug (a variante que libera tráfego em texto claro) e imprime o comando do
backend. Fazer isso à mão tem duas armadilhas silenciosas, e as duas já
custaram um APK que não funcionava:

1. **O IP fica congelado no bundle.** Trocar de rede — ou o DHCP renovar —
   invalida o APK sem nada avisar: o app só fica girando.
2. **O backend padrão sobe em `--host 127.0.0.1`**, que aceita conexão só da
   própria máquina. Mesmo com o IP certo no APK, o celular não alcança.

Por isso o script termina imprimindo o comando do backend, já com o bind certo,
a porta certa e as chaves preenchidas — **use o que ele imprime**, e não uma
cópia daqui, que envelhece. O porquê de cada chave sai junto no mesmo texto; em
resumo, o `FINCONTROL_SECRET_KEY` é sorteado porque o default do repositório é
público e em `0.0.0.0` qualquer um na rede forjaria um JWT, e o
`FINCONTROL_FERNET_KEY` vai fixo junto porque, sem ele, o sorteio tornaria
ilegível a chave do OpenRouter guardada no banco.

Se você usar outra porta, passe a MESMA nos dois lados:
`FINCONTROL_PORTA=8010 npm run apk:teste`. Divergir aqui produz o mesmo "app só
fica girando", agora por porta e não por IP.

Isso expõe o backend de desenvolvimento à rede local — use só na sua rede,
encerre quando terminar, e não deixe rodando assim.

O `usesCleartextTraffic` vive em `app/src/debug/AndroidManifest.xml`, sobrepondo o
`false` do manifesto principal só na variante debug; e o `allowMixedContent` depende
da variável acima. Assim o release sai seguro por construção, em vez de depender de
alguém lembrar de desfazer a permissão antes de distribuir. O `apk:release` já
confere isso sozinho no APK pronto, e aborta se vier `true`; à mão seria:

```bash
# deve responder "false" para o release
"$ANDROID_HOME"/build-tools/*/aapt2 dump xmltree \
  --file AndroidManifest.xml app/build/outputs/apk/nuvem/release/app-nuvem-release.apk \
  | grep -i cleartext
```

## Notas

- **Push (opcional):** gere as chaves com
  `sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.gerar_vapid'`,
  cole as `FINCONTROL_VAPID_*` no `.env` **com um `FINCONTROL_VAPID_SUBJECT=mailto:` real**
  (o Apple Web Push rejeita subject inválido) e `systemctl restart fincontrol`.
  Sem elas, o push fica desabilitado e o calendário assinado segue como lembrete principal.
- **Lembretes automáticos:** com as chaves VAPID no `.env`, o backend sobe um agendador
  interno que roda todo dia às 8h (`FINCONTROL_LEMBRETE_HORA`) e no start — avisa sobre
  contas a vencer, vencendo hoje e em atraso, e no dia 1 manda o resumo do mês fechado
  com insights de IA. Não precisa de cron nem timer: é uma tarefa asyncio no próprio
  processo (o `ExecStart` roda um worker só — se um dia virar `--workers N`, cada worker
  ligaria o seu, e aí o job precisa sair para um systemd timer chamando
  `POST /api/push/lembretes`). Para conferir sem esperar: **Configurações** →
  "Ver lembretes de hoje" / "Enviar agora".
- **Feed `.ics`:** é público por design (token secreto na URL) — o Caddy encaminha
  `/calendar/*` ao backend. Trate a URL como senha; regenere pelo app se vazar.
- **Cookie de refresh:** exige HTTPS (`FINCONTROL_COOKIE_SECURE=1`) — por isso o Caddy
  na frente é obrigatório em produção.
- **ACME/Let's Encrypt:** o contato sai de `FINCONTROL_ACME_EMAIL` em
  `/etc/fincontrol/caddy.env` (passo 7) — é por ele que o Let's Encrypt avisa se a
  renovação automática travar. Não adicione o `email` direto no `/etc/caddy/Caddyfile`:
  o `deploy.sh` compara esse arquivo com o versionado e abortaria todo deploy.
