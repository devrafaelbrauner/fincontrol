#!/usr/bin/env bash
# Pré-deploy do FinControl: gera segredos e valida o backend/.env antes de subir.
#
# Uso:
#   ./deploy/preflight.sh gen      # imprime SECRET_KEY e FERNET_KEY novos para colar no .env
#   ./deploy/preflight.sh check    # valida o backend/.env (produção)
#   ./deploy/preflight.sh          # roda gen e check
#
# Não escreve no .env nem imprime segredos existentes — só gera novos e audita.

set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$RAIZ/backend/.env"

gerar() {
	echo "==> Segredos novos (cole no $ENV_FILE):"
	echo
	echo "FINCONTROL_SECRET_KEY=$(openssl rand -hex 32)"
	# Chave Fernet = 32 bytes em base64 url-safe.
	echo "FINCONTROL_FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')"
	echo
	echo "   (SECRET_KEY assina os JWT; FERNET_KEY cifra a chave do OpenRouter e o segredo do 2FA.)"
	echo "   Guarde-os: trocar a FERNET_KEY torna ilegíveis a chave do OpenRouter salva e o segredo do 2FA (login)."
	echo
	echo "==> Chave do backup (age) — obrigatória; o backup nunca sai em claro:"
	echo "   1. Numa máquina SUA (não na VPS): age-keygen -o ~/.fincontrol-keys/backup.age"
	echo "   2. Copie a linha '# public key: age1...' para o $ENV_FILE, SEM aspas:"
	echo "        FINCONTROL_BACKUP_PUBKEY=age1..."
	echo "   3. Guarde a chave PRIVADA fora da VPS: só a pública cifra, e restaurar exige a privada."
	echo "   4. Instale o binário na VPS (apt install age) e teste backup + restore antes do 1º deploy."
}

validar() {
	echo "==> Validando $ENV_FILE"
	if [ ! -f "$ENV_FILE" ]; then
		echo "   ERRO: $ENV_FILE não existe. Copie de deploy/.env.example e preencha." >&2
		exit 1
	fi

	# Lê valores sem exportar/imprimir.
	get() { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- || true; }

	local env secret fernet secure pubkey erros=0
	env="$(get FINCONTROL_ENV)"
	secret="$(get FINCONTROL_SECRET_KEY)"
	fernet="$(get FINCONTROL_FERNET_KEY)"
	secure="$(get FINCONTROL_COOKIE_SECURE)"
	pubkey="$(get FINCONTROL_BACKUP_PUBKEY)"
	# O backup.sh lê o .env com `source`, que remove aspas que envolvem o valor
	# inteiro; o get() acima não. Aceitar a mesma forma aqui evita travar um deploy
	# por uma linha que o backup entenderia.
	case "$pubkey" in
		\"*\") pubkey="${pubkey#\"}"; pubkey="${pubkey%\"}" ;;
		\'*\') pubkey="${pubkey#\'}"; pubkey="${pubkey%\'}" ;;
	esac

	if [ "$env" != "production" ]; then
		echo "   FALTA: FINCONTROL_ENV=production (achado: '${env:-vazio}')" >&2; erros=$((erros+1))
	fi
	if [ -z "$secret" ] || [ "$secret" = "troque-por-uma-chave-aleatoria-longa" ] || [ "${#secret}" -lt 32 ]; then
		echo "   FALTA: FINCONTROL_SECRET_KEY ausente, curta (<32) ou default. Rode: $0 gen" >&2; erros=$((erros+1))
	fi
	if [ -z "$fernet" ]; then
		echo "   FALTA: FINCONTROL_FERNET_KEY (obrigatória em produção). Rode: $0 gen" >&2; erros=$((erros+1))
	elif ! "$RAIZ/backend/.venv/bin/python" -c "import cryptography.fernet" 2>/dev/null && ! python3 -c "import cryptography.fernet" 2>/dev/null; then
		echo "   AVISO: biblioteca 'cryptography' não encontrada — pulando a validação do formato da FERNET_KEY." >&2
	elif ! FINCONTROL_FERNET_KEY="$fernet" python3 -c "from cryptography.fernet import Fernet; import os; Fernet(os.environ['FINCONTROL_FERNET_KEY'])" 2>/dev/null; then
		echo "   FALTA: FINCONTROL_FERNET_KEY inválida (precisa ser Fernet válida: 32 bytes em base64 url-safe). Rode: $0 gen" >&2; erros=$((erros+1))
	fi
	if [ -z "$pubkey" ]; then
		echo "   FALTA: FINCONTROL_BACKUP_PUBKEY (chave pública age, obrigatória: o backup nunca sai em claro). Rode: $0 gen" >&2; erros=$((erros+1))
	# Sem tamanho fixo: a chave clássica tem 62 caracteres, a pós-quântica (age 1.4+) ~1959.
	elif ! [[ "$pubkey" =~ ^age1[0-9a-z]+$ ]]; then
		echo "   FALTA: FINCONTROL_BACKUP_PUBKEY inválida (esperado age1..., sem aspas, a linha 'public key' do age-keygen). Rode: $0 gen" >&2; erros=$((erros+1))
	fi
	# Roda antes do git pull e do build: sem o binário, o backup.sh abortaria só
	# no meio do deploy, depois de o código novo já estar na máquina.
	if ! command -v age >/dev/null 2>&1; then
		echo "   FALTA: binário \`age\` não encontrado no PATH (apt install age): o backup não consegue cifrar." >&2; erros=$((erros+1))
	fi
	if [ "$secure" != "1" ]; then
		echo "   AVISO: FINCONTROL_COOKIE_SECURE não é 1 (será forçado como Secure em produção)." >&2
	fi

	if [ "$erros" -gt 0 ]; then
		echo "==> $erros problema(s) — corrija antes do deploy." >&2
		exit 1
	fi
	echo "   OK: .env pronto para produção."
}

case "${1:-tudo}" in
	gen) gerar ;;
	check) validar ;;
	tudo) gerar; echo; validar ;;
	*) echo "Uso: $0 [gen|check]" >&2; exit 2 ;;
esac
