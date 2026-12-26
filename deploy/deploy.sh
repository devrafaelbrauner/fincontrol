#!/usr/bin/env bash
# Deploy/atualização do FinControl em um comando.
# Uso (na VPS, como ROOT): cd /opt/fincontrol && ./deploy/deploy.sh
#
# Modelo de execução: root orquestra (systemctl, caddy); os passos que tocam o
# repositório (git/pip/npm) rodam como o usuário `fincontrol` via sudo -u, para
# o dono dos arquivos nunca variar entre execuções.
#
# Pressupõe o provisionamento inicial já feito (ver deploy/README.md):
# usuário fincontrol, /opt/fincontrol clonado via deploy key, backend/.env
# preenchido, serviço systemd `fincontrol` e o Caddy instalados.

set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

if [ "$(id -u)" -ne 0 ]; then
	echo "ERRO: rode como root (sudo). Os passos de repositório rodam como 'fincontrol' via sudo -u." >&2
	exit 1
fi

como_app() { sudo -u fincontrol -H "$@"; }

# O Caddyfile referencia {$FINCONTROL_DOMAIN}, {$FINCONTROL_FRONTEND_DIST} e
# {$FINCONTROL_ACME_EMAIL}. O serviço do Caddy recebe essas variáveis por
# EnvironmentFile, mas o shell do root NÃO herda o Environment= de um serviço —
# então, sem carregar o mesmo arquivo aqui, o `caddy validate` lá embaixo veria
# tudo vazio. E vazio não é inofensivo: a linha do site vira "{" sozinha, que o
# parser lê como BLOCO GLOBAL, o `encode` passa a ser opção global inválida, e
# todo deploy abortaria sem nunca recarregar o Caddy. Mesma fonte de verdade
# para os dois lados é o que impede esse desencontro de voltar.
CADDY_ENV="${FINCONTROL_CADDY_ENV:-/etc/fincontrol/caddy.env}"
if [ ! -f "$CADDY_ENV" ]; then
	echo "ERRO: $CADDY_ENV não existe. Crie-o com FINCONTROL_DOMAIN," >&2
	echo "      FINCONTROL_FRONTEND_DIST e FINCONTROL_ACME_EMAIL (ver deploy/README.md, passo 7)." >&2
	exit 1
fi
set -a; . "$CADDY_ENV"; set +a
: "${FINCONTROL_DOMAIN:?defina em $CADDY_ENV}"
: "${FINCONTROL_FRONTEND_DIST:?defina em $CADDY_ENV}"
: "${FINCONTROL_ACME_EMAIL:?defina em $CADDY_ENV}"

echo "==> Validando backend/.env (preflight)"
"$RAIZ/deploy/preflight.sh" check

echo "==> Atualizando código (git pull --ff-only)"
como_app git -C "$RAIZ" pull --ff-only

echo "==> Conferindo o hash CSP do script inline"
# Depois do pull, de propósito: rodando antes, esta checagem validava o
# index.html VELHO e deixava passar exatamente a mudança que veio no pull.
# Um index.html alterado sem atualizar o script-src passa despercebido: o app
# sobe, mas o navegador bloqueia o script do tema em silêncio.
"$RAIZ/deploy/csp-hash.sh" check

echo "==> Backend: venv + dependências"
cd "$RAIZ/backend"
[ -d .venv ] || como_app python3 -m venv .venv
como_app .venv/bin/pip install -q --upgrade pip
# requirements.lock é a fonte de instalação da VPS: gerado por `uv pip compile
# --generate-hashes` (Python 3.12, que a VPS precisa ter) e instalado com
# --require-hashes, então um pacote adulterado ou trocado no PyPI não entra.
como_app .venv/bin/pip install -q --require-hashes -r requirements.lock

echo "==> Frontend: build de produção"
cd "$RAIZ/frontend"
# --include=dev: vite/tsc são devDependencies; com NODE_ENV=production no
# ambiente o npm ci as pularia e o build morreria com "vite: not found".
como_app npm ci --no-audit --no-fund --include=dev
como_app npm run build

echo "==> Backup do banco antes de migrar"
# As migrations rodam no startup do app; um snapshot antes do restart garante
# rollback se uma migration nova corromper dados.
"$RAIZ/deploy/backup.sh" || { echo "FALHA no backup — abortando antes de migrar." >&2; exit 1; }

echo "==> Reiniciando backend"
systemctl restart fincontrol

# Readiness: se a migration ou os segredos falharem, o backend não sobe —
# aborta com log em vez de declarar sucesso com o site fora do ar.
sleep 2
if ! systemctl is-active --quiet fincontrol; then
	echo "FALHA: o backend não subiu após o restart. Últimas linhas do log:" >&2
	journalctl -u fincontrol -n 30 --no-pager >&2 || true
	exit 1
fi

echo "==> Conferindo /etc/caddy/Caddyfile contra o do repositório"
# O deploy nunca copiou o Caddyfile: mudanças de header, CSP ou limite de corpo
# ficavam só no repo e o site seguia servindo a config antiga, sem aviso.
if ! diff -q "$RAIZ/deploy/Caddyfile" /etc/caddy/Caddyfile >/dev/null 2>&1; then
	echo "    /etc/caddy/Caddyfile está diferente do versionado:" >&2
	diff -u /etc/caddy/Caddyfile "$RAIZ/deploy/Caddyfile" >&2 || true
	if [ "${FINCONTROL_CADDY_MANUAL:-0}" = "1" ]; then
		echo "    FINCONTROL_CADDY_MANUAL=1 — mantendo a config do servidor." >&2
	else
		echo "FALHA: aplique com 'cp $RAIZ/deploy/Caddyfile /etc/caddy/Caddyfile' e rode de novo," >&2
		echo "       ou exporte FINCONTROL_CADDY_MANUAL=1 se a divergência for intencional." >&2
		exit 1
	fi
fi

# Fora do else de propósito: o que importa é o arquivo que o Caddy REALMENTE
# serve. Dentro do else, o modo manual — justamente o caso em que a config do
# servidor diverge do repo — pulava a checagem que mais fazia falta ali.
CADDYFILE=/etc/caddy/Caddyfile "$RAIZ/deploy/csp-hash.sh" check

echo "==> Recarregando Caddy (config validada antes)"
if caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
	systemctl reload caddy || systemctl restart caddy
else
	echo "FALHA: /etc/caddy/Caddyfile inválido — Caddy NÃO foi recarregado (site segue no ar com a config antiga)." >&2
	caddy validate --config /etc/caddy/Caddyfile >&2 || true
	exit 1
fi

echo "==> Healthcheck fim-a-fim"
sleep 1
if curl -fsS -m 10 http://127.0.0.1:8000/api/health >/dev/null; then
	echo "    backend OK (127.0.0.1:8000)"
else
	echo "FALHA: /api/health não responde no backend." >&2
	exit 1
fi

echo "==> Pronto."
systemctl --no-pager --lines=0 status fincontrol | head -4
