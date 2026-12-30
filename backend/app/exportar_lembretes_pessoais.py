"""Exporta os lembretes pessoais ABERTOS para um arquivo que o Jarvis importa uma vez.

Uso, no servidor (pode ser de uma cópia do código, antes de qualquer implantação):

    cd backend && .venv/bin/python -m app.exportar_lembretes_pessoais --saida ~/lembretes.json

O arquivo carrega dado pessoal do dono (títulos e notas). Ele nasce com permissão 0600, o
comando recusa sobrescrever sem `--forcar` e imprime só contagens, nunca um título. Envie o
arquivo ao Jarvis pela tela de importação do Jarvis e APAGUE-O depois. É a única ponte: o
token de integração não tem escopo de lembretes e não existe rota para lê-los.

O banco é aberto SOMENTE LEITURA (`mode=ro`), sem rodar a inicialização do app nem as migrações
e sem ler nenhum arquivo de ambiente: migrar o banco de produção sem o backup do `deploy.sh` e
gravar o modo WAL é exatamente o que este comando não pode fazer. Só os abertos entram; dos concluídos
sai apenas a quantidade. Mais de 500 abertos é recusado sem gravar nada (é o teto do importador
do Jarvis; cortar em silêncio perderia lembretes). `--saida -` escreve o JSON na saída padrão,
só quando pedido.
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import db as _db

FORMATO = "fincontrol-lembretes-pessoais"
VERSAO = 1
MAX_ABERTOS = 500
COLUNAS = ("id", "titulo", "nota", "data", "hora", "repeticao", "dia_ancora", "criado_em")


class ErroDeExportacao(Exception):
    """Falha que o dono entende e corrige; a mensagem nunca carrega texto de lembrete."""


def montar(db: sqlite3.Connection, agora: datetime | None = None) -> dict:
    """O conteúdo do arquivo. Duas leituras numa só transação: abertos e contagem coerentes."""
    agora = agora or datetime.now(UTC)
    db.execute("BEGIN")
    try:
        abertos = db.execute(
            f"SELECT {', '.join(COLUNAS)} FROM lembretes WHERE concluido_em IS NULL "
            "ORDER BY COALESCE(data, '9999-12-31'), COALESCE(hora, ''), id"
        ).fetchall()
        concluidos = db.execute("SELECT COUNT(*) FROM lembretes WHERE concluido_em IS NOT NULL").fetchone()[0]
    finally:
        db.rollback()  # só leitura: nada a confirmar
    return {
        "formato": FORMATO,
        "versao": VERSAO,
        "gerado_em": agora.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "abertos": [dict(zip(COLUNAS, linha, strict=True)) for linha in abertos],
        "concluidos": {"quantidade": concluidos},
    }


def _abrir_somente_leitura(caminho: Path) -> sqlite3.Connection:
    caminho = caminho.resolve()
    if not caminho.is_file():
        raise ErroDeExportacao(f"Banco não encontrado em {caminho}. Confira FINCONTROL_DATA.")
    try:
        conn = sqlite3.connect(f"{caminho.as_uri()}?mode=ro", uri=True, timeout=5, isolation_level=None)
        conn.execute("PRAGMA query_only = ON")
    except sqlite3.Error as e:
        raise ErroDeExportacao(f"Não foi possível abrir o banco só para leitura: {e}.") from e
    return conn


def _texto(conteudo: dict) -> str:
    return json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n"


def escrever(caminho: str, conteudo: dict, forcar: bool = False) -> None:
    """Grava o JSON com 0600 desde a criação. `-` é a saída padrão.

    Sem `forcar` o arquivo é criado com O_EXCL (nunca segue um link nem sobrescreve). Com
    `forcar` o texto vai para um arquivo novo 0600 ao lado e o troca por rename: o antigo só
    some quando o novo está completo.
    """
    texto = _texto(conteudo)
    if caminho == "-":
        sys.stdout.write(texto)
        return
    destino = Path(caminho)
    if destino.is_dir():
        raise ErroDeExportacao(f"{destino} é uma pasta; informe o caminho de um arquivo.")
    if destino.exists() or destino.is_symlink():
        if not forcar:
            raise ErroDeExportacao(f"{destino} já existe; use --forcar para sobrescrever.")
        alvo = destino.with_name(f".{destino.name}.{os.getpid()}.tmp")
    else:
        alvo = destino
    try:
        fd = os.open(alvo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as e:
        raise ErroDeExportacao(f"{alvo} já existe; use --forcar para sobrescrever.") from e
    except OSError as e:
        raise ErroDeExportacao(f"Não foi possível criar {alvo}: {e.strerror}.") from e
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        if alvo != destino:
            os.replace(alvo, destino)
    except BaseException:
        alvo.unlink(missing_ok=True)
        raise


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m app.exportar_lembretes_pessoais",
        description="Gera o arquivo dos lembretes pessoais abertos para importar no Jarvis (só leitura do banco).",
    )
    p.add_argument("--saida", required=True, help="arquivo de saída (0600), ou - para a saída padrão")
    p.add_argument("--forcar", action="store_true", help="sobrescreve o arquivo de saída se ele existir")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    # Resumo na saída padrão; com `--saida -` o JSON ocupa a saída padrão e o resumo vai ao stderr.
    resumo = sys.stderr if args.saida == "-" else sys.stdout
    try:
        conn = _abrir_somente_leitura(_db.DB_PATH)
        try:
            tem_tabela = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'lembretes'"
            ).fetchone()
            if not tem_tabela:
                raise ErroDeExportacao(
                    "O banco ainda não tem a tabela de lembretes (migração 025). Nada foi gravado."
                )
            conteudo = montar(conn)
        except sqlite3.Error as e:
            raise ErroDeExportacao(f"Falha ao ler o banco: {e}.") from e
        finally:
            conn.close()
        abertos = len(conteudo["abertos"])
        if abertos > MAX_ABERTOS:
            raise ErroDeExportacao(
                f"Há {abertos} lembretes abertos e o limite do importador é {MAX_ABERTOS}. "
                "Nada foi gravado: conclua ou apague alguns no FinControl e rode de novo."
            )
        escrever(args.saida, conteudo, args.forcar)
    except ErroDeExportacao as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    destino = "a saída padrão" if args.saida == "-" else args.saida
    print(
        f"Exportados {abertos} lembretes abertos; {conteudo['concluidos']['quantidade']} concluídos ficaram de fora. "
        f"Gravado em {destino}.",
        file=resumo,
    )
    if args.saida != "-":
        print("O arquivo tem dado pessoal: envie-o ao Jarvis e apague-o depois.", file=resumo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
