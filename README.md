# FinControl

App pessoal de finanças (contas fixas, variáveis, entradas, metas, anexos e IA) que começa a virar um painel de vida: no modo servidor, a tela inicial também mostra os lembretes do dia.
Plano completo em [PLANO.md](PLANO.md).

## Stack

- **Backend:** FastAPI + SQLite (`backend/`)
- **Frontend:** React + TypeScript + Vite, PWA (`frontend/`)
- **Apps:** Capacitor (iOS/Android) + Tauri 2 (macOS, `frontend/src-tauri/`)

## Apps nativos

Caminho diário no Mac: o app **Tauri** (não o uvicorn local):

```bash
cd frontend
npm install
VITE_API_BASE=https://seu-dominio npm run macos   # build + bundle .app/.dmg
VITE_API_BASE=http://localhost:8000 npm run macos:dev  # dev contra o backend local
```

O Tauri é só cliente (o backend mora na VPS, via `VITE_API_BASE`); o wrapper
AppKit antigo em `macos/` ficou como fallback experimental — ver
[`macos/README.md`](macos/README.md).

### Recuperação do 2FA (chave de criptografia perdida ou trocada)

A semente do 2FA (TOTP) fica cifrada com a chave Fernet. No desktop essa chave só
vive no cofre do sistema (se a entrada some, o app gera outra em silêncio) e no
Android, no AndroidKeyStore (some junto com o app). Sintoma: o login, com a senha
certa, responde 503 "MFA indisponível".

- **Servidor/VPS:** `python -m app.setup_user` (redefine senha e 2FA), ou restaurar o
  banco junto com a chave Fernet **da época** do backup.
- **Desktop e Android:** o app empacotado não tem CLI. Com o app **fechado**,
  restaure a cópia mais nova de `<pasta de dados>/backups/pre-migracao-*.db` sobre o
  `fincontrol.db` da pasta de dados, apagando antes `fincontrol.db-wal` e
  `fincontrol.db-shm`, se existirem (para o SQLite não misturar um WAL antigo com o
  banco restaurado). O boot seguinte recifra o TOTP com a chave atual do cofre. Isso
  perde o que foi lançado depois da cópia, e ela só existe enquanto estiver entre as 5
  mais novas (é criada só quando uma versão traz migration).
- **Desktop, avançado:** a partir do código-fonte da **mesma** versão,
  `FINCONTROL_DATA=<pasta de dados> FINCONTROL_ENV=dev python -m app.setup_user`,
  respondendo "n" ao 2FA (redefine a senha e desativa o 2FA sem precisar da chave
  perdida). **Não** responda "S": o novo segredo seria cifrado com a chave do ambiente
  do script e o login seguiria em 503.
- **Sem cópia e sem o código-fonte**, o 2FA não é recuperável: o único recomeço é
  apagar o banco da pasta de dados (perde os dados).

## Rodando em desenvolvimento

### Backend (porta 8000)

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FINCONTROL_ENV=dev .venv/bin/python -m app.setup_user     # define senha e 2FA (primeira vez)
FINCONTROL_ENV=dev .venv/bin/uvicorn app.main:app --reload
```

Em desenvolvimento `FINCONTROL_ENV=dev` é obrigatório: sem a variável, o backend recusa subir
(só o app desktop/Android, que são modos embutidos, dispensam).

### Frontend (porta 5173, com proxy para /api)

```bash
cd frontend
npm install
npm run dev
```

Acesse http://localhost:5173 e faça login com a senha definida no setup.

## Produção (resumo — ver PLANO.md §2 e §5)

> Guia completo de deploy (provisionamento + atualização em um comando) em **[deploy/README.md](deploy/README.md)**.
> Artefatos prontos em `deploy/`: `Caddyfile`, `fincontrol.service`, `.env.example`, `deploy.sh`.

- VPS com Caddy (HTTPS automático) → `uvicorn app.main:app`
- `FINCONTROL_SECRET_KEY` obrigatória no ambiente (assina os JWT)
- `FINCONTROL_FERNET_KEY` **obrigatória em produção** (criptografa a chave do OpenRouter; o app recusa subir sem ela — a derivação a partir do SECRET_KEY vale só em dev)
- `FINCONTROL_COOKIE_SECURE=1` em produção (marca o cookie de refresh como Secure — só HTTPS)
- `FINCONTROL_CORS_ORIGINS` opcional (origens extras separadas por vírgula; dispensável se o frontend é servido no mesmo host)
- `FINCONTROL_DATA` opcional (diretório do SQLite; padrão `backend/data/`)
- Frontend: `npm run build` → servir `frontend/dist/` pelo Caddy
- Backup diário do SQLite + `uploads/` para fora da VPS

**Auth:** access token JWT curto (30 min) via `Authorization: Bearer` + refresh token
em cookie httpOnly (30 dias, rota `/api/auth/refresh`, rotacionado a cada uso).
`POST /api/auth/logout` encerra a sessão **deste aparelho**; `?todos=1` invalida todos os refresh tokens (aparelho perdido). Login tem rate limit (5/min por IP).

A rotação do refresh token tem uma **janela de graça de 30s** (`auth.JANELA_GRACA_SEGUNDOS`): reapresentar um token recém-rotacionado devolve o sucessor já emitido, em vez de acusar vazamento. Fora dela, reuso continua revogando todas as sessões.

**Push (opcional, Fase 4):** gere as chaves com `.venv/bin/python -m app.gerar_vapid` e
exporte `FINCONTROL_VAPID_PUBLIC` / `FINCONTROL_VAPID_PRIVATE` / `FINCONTROL_VAPID_SUBJECT`
(mailto:). Sem elas, o push fica desabilitado e o calendário assinado segue como
lembrete principal. iOS exige a PWA instalada na tela inicial (≥ 16.4).

**Lembretes automáticos:** com as chaves VAPID presentes, o app sobe um agendador
interno (tarefa asyncio, sem cron) que roda no start e todo dia às 8h — hora local
configurável em `FINCONTROL_LEMBRETE_HORA`, e `FINCONTROL_AGENDADOR=0` desliga tudo.
O que ele notifica (`backend/app/lembretes.py`):

- contas fixas em aberto, com a antecedência de cada conta (`lembrete_dias_antes`),
  no dia do vencimento e uma vez quando passam a estar atrasadas — contas do mesmo
  dia viram uma notificação só, não uma por conta;
- no dia 1, o resumo do mês fechado com os insights de IA, que ficam guardados no
  mesmo cache que o Dashboard lê (sem chave de IA, ou se a chamada falhar, o resumo
  numérico vai do mesmo jeito).

Cada aviso é registrado em `lembretes_enviados` — é isso que impede repetição quando
o job roda mais de uma vez no dia (restart do backend, execução manual). Para conferir
sem esperar o horário: **Configurações** → "Ver lembretes de hoje" (prévia, não consome
o aviso) e "Enviar agora".

## Estrutura

```
backend/app/
├── main.py            # app FastAPI, CORS, routers
├── db.py              # conexão SQLite (WAL) + runner de migrations
├── auth.py            # login (senha + TOTP) e JWT
├── setup_user.py      # cria/redefine usuário: python -m app.setup_user
├── util.py            # competência, vencimento, geração on-access
├── lembretes.py       # job diário de push (vencimentos + resumo mensal)
├── migrations/        # SQL versionado (001_inicial.sql, ...)
├── routers/           # categorias, contas_fixas, variaveis, entradas, metas, dashboard
└── tests/             # pytest — rotação de sessão e anti-replay de TOTP

frontend/src/
├── App.tsx            # rotas + layout (abas)
├── api.ts             # fetch com JWT, helpers de dinheiro (centavos ↔ BRL)
└── pages/             # Login, Dashboard, ContasFixas, Variaveis, Entradas, Metas
```

## Testes

```bash
cd backend && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q      # sessões/auth (rodam num banco temporário)

cd frontend && npm test                   # vitest
```

## Versionamento

O número vive em [`VERSION`](VERSION), na raiz, e é a **única fonte**. Todo o
resto é espelho: `frontend/package.json` (de onde o Gradle tira o `versionName`
do APK), o `MARKETING_VERSION` do projeto Xcode, o `Cargo.toml` **e o `Cargo.lock`** da
casca Tauri (o `tauri build --locked` quebra se o lock ficar na versão antiga) e o
`FastAPI(version=...)`, que lê o arquivo em tempo de execução. `backend/tests/test_versao.py` falha se algum
deles divergir — foi assim que se descobriu que o iOS dizia `1.0` enquanto o
resto dizia `0.1.0`.

O esquema é [SemVer](https://semver.org/lang/pt-BR/), e num app single-user o que
cada dígito significa é isto:

| Dígito | Sobe quando |
|---|---|
| **MAJOR** | o dado ou a API mudam de forma que exige atenção — uma migration que não volta atrás, um endpoint que sai, um formato de exportação diferente |
| **MINOR** | entra funcionalidade, de forma compatível |
| **PATCH** | correção ou ajuste visual, sem mexer na forma dos dados |

Redesenho visual sozinho é PATCH: incomoda, mas não quebra nada de quem integra
nem invalida dado guardado.

### Para lançar

```bash
./scripts/versao.sh                 # confere (não escreve nada)
./scripts/versao.sh minor           # sobe e sincroniza os espelhos
```

Depois, à mão — o script não faz de propósito, porque cada um exige uma decisão:

1. Descrever a versão em [`CHANGELOG.md`](CHANGELOG.md). O teste exige a seção.
2. Subir `fincontrolVersionCode` em `frontend/android/gradle.properties` **se for
   distribuir APK**. É um inteiro à parte do SemVer, e é ele que o Android usa
   para decidir o que é atualização: repetir o número faz a instalação por cima
   ser recusada.
3. `cd backend && .venv/bin/python -m pytest tests/test_versao.py`
4. Commitar, marcar a tag **anotada** e empurrar:

```bash
git commit -am "Versão 1.1.0"
git tag -a v1.1.0 -m "Versão 1.1.0"
git push && git push origin v1.1.0
```

A tag é anotada (`-a`), não leve: ela carrega autor e data, aparece em
`git describe` e é o que o GitHub usa para montar a release.

#### Validar o release antes de uma tag pública (`-rc`)

O smoke do executável do backend no Windows (prova HMAC de `{porta}:{nonce}`, 401/200
e o 2º bind recusado na porta do sidecar) e o handshake novo só rodam numa tag, no
`release.yml`. Para validá-los antes de uma versão pública, empurre uma tag de
pré-release `vX.Y.Z-rc.N` (por exemplo `v1.2.3-rc.1`): o job `guarda` compara só o
número base (`X.Y.Z`) com o `VERSION`, e a release sai marcada como pré-release.
Confira o job `build` do `windows-latest` antes de tagar a versão final.

Desktop e APK `local` falam o mesmo protocolo de prontidão: regere os dois juntos
(`bash frontend/scripts/apk-local.sh debug` para o APK) e abra o APK num aparelho; o
estado deve chegar a `pronto`.

## Fases

- **Fases 0–3:** ✅ fundação, MVP, anexos, metas, calendário `.ics`, IA (OpenRouter).
- **Fase 4:** ✅ insights mensais de IA + push notifications (PWA instalada), com
  lembretes disparados sozinhos pelo agendador. Tauri/Capacitor ficam de fora
  enquanto a PWA bastar.
