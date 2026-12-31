"""Token de integração (Jarvis): criar, listar e revogar pela linha de comando.

Uso, no servidor, como o usuário do serviço e carregando o `.env` (sem ele o comando recusa com
`FINCONTROL_ENV ausente`), de dentro de `backend`:

  sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao criar --nome jarvis --escopos leitura,pagar'
  sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao listar'
  sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao revogar --nome jarvis'

O token (`fcint_` + 32 bytes urlsafe) é mostrado UMA vez, na criação. No banco fica só o
SHA-256 dele, o prefixo e os escopos. Nenhuma rota HTTP chama este módulo: a credencial só
nasce, e só morre, por quem tem acesso ao servidor. Como em `setup_user.py`, o comando passa
por `inicializar()` e exige o mesmo ambiente do servidor.
"""

import argparse
import hashlib
import secrets
import sqlite3
import sys

from .db import connect
from .inicializacao import inicializar

PREFIXO_TOKEN = "fcint_"
ESCOPOS_VALIDOS = ("leitura", "pagar")
TAMANHO_PREFIXO_GRAVADO = 10
_NOME_MAX = 60


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def gerar_token() -> str:
    return PREFIXO_TOKEN + secrets.token_urlsafe(32)


def _validar_nome(nome: str) -> str:
    if not nome or nome != nome.strip() or len(nome) > _NOME_MAX:
        raise ValueError(f"O nome deve ter de 1 a {_NOME_MAX} caracteres, sem espaço nas pontas")
    return nome


def _validar_escopos(escopos: list[str]) -> str:
    if not escopos:
        raise ValueError("Informe ao menos um escopo")
    invalidos = sorted(set(escopos) - set(ESCOPOS_VALIDOS))
    if invalidos:
        raise ValueError(f"Escopo inválido: {', '.join(invalidos)}. Válidos: {', '.join(ESCOPOS_VALIDOS)}")
    return ",".join(sorted(set(escopos)))


def criar(db: sqlite3.Connection, nome: str, escopos: list[str]) -> str:
    """Grava o token novo e o devolve em claro (única vez em que ele existe fora do Jarvis)."""
    nome = _validar_nome(nome)
    escopos_txt = _validar_escopos(escopos)
    token = gerar_token()
    try:
        db.execute(
            "INSERT INTO tokens_integracao (nome, prefixo, hash_sha256, escopos) VALUES (?, ?, ?, ?)",
            (nome, token[:TAMANHO_PREFIXO_GRAVADO], hash_token(token), escopos_txt),
        )
    except sqlite3.IntegrityError:
        raise ValueError("Já existe um token com esse nome") from None
    return token


def listar(db: sqlite3.Connection) -> list[dict]:
    """Nunca devolve o hash nem o token."""
    return [dict(r) for r in db.execute(
        """SELECT id, nome, prefixo, escopos, criado_em, ultimo_uso_em, revogado_em
           FROM tokens_integracao ORDER BY id"""
    )]


def revogar(db: sqlite3.Connection, id_ou_nome: int | str) -> bool:
    """Idempotente: devolve False só se o token não existe; revogar de novo mantém o instante original."""
    coluna = "id" if isinstance(id_ou_nome, int) else "nome"
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — `coluna` é um de dois literais; o valor vai por "?"
    achou = db.execute(f"SELECT 1 FROM tokens_integracao WHERE {coluna} = ?", (id_ou_nome,)).fetchone()
    if not achou:
        return False
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — `coluna` é um de dois literais; o valor vai por "?"
    db.execute(
        f"UPDATE tokens_integracao SET revogado_em = CURRENT_TIMESTAMP WHERE {coluna} = ? AND revogado_em IS NULL",
        (id_ou_nome,),
    )
    return True


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m app.token_integracao", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="comando", required=True)
    c = sub.add_parser("criar", help="cria um token e o mostra uma única vez")
    c.add_argument("--nome", required=True)
    c.add_argument("--escopos", required=True, help="separados por vírgula: " + ", ".join(ESCOPOS_VALIDOS))
    sub.add_parser("listar", help="lista os tokens (sem o segredo)")
    r = sub.add_parser("revogar", help="revoga um token; vale na hora")
    alvo = r.add_mutually_exclusive_group(required=True)
    alvo.add_argument("--id", type=int)
    alvo.add_argument("--nome")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    inicializar()
    db = connect()
    try:
        if args.comando == "criar":
            try:
                token = criar(db, args.nome, [e.strip() for e in args.escopos.split(",") if e.strip()])
            except ValueError as e:
                print(f"Erro: {e}.", file=sys.stderr)
                return 1
            db.commit()
            print("Token criado. Guarde-o agora: ele não será mostrado de novo.")
            print(token)
        elif args.comando == "listar":
            for t in listar(db):
                estado = f"revogado em {t['revogado_em']}" if t["revogado_em"] else "ativo"
                uso = t["ultimo_uso_em"] or "nunca usado"
                print(f"{t['id']}\t{t['nome']}\t{t['prefixo']}…\t{t['escopos']}\t{estado}\t{uso}")
        else:
            if not revogar(db, args.id if args.id is not None else args.nome):
                print("Erro: token não encontrado.", file=sys.stderr)
                return 1
            db.commit()
            print("Token revogado.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
