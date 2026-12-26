"""Lembretes pessoais: uma lista de afazeres com data, hora e repetição opcionais.

Não confundir com `app/lembretes.py`, que são as notificações financeiras.

Concluir um lembrete que se repete cria a próxima ocorrência como OUTRA linha,
ligada à original por `gerado_de` (UNIQUE: nunca há duas próximas).
"""

import re
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from ..db import get_db
from ..recorrencia import REPETICOES, proxima_data
from ..util import agora_iso, conferir_versao, DataISO, hoje, montar_set

router = APIRouter(prefix="/lembretes", tags=["lembretes"])

RE_HORA = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class LembreteIn(BaseModel):
    titulo: str
    nota: str | None = None
    data: DataISO | None = None
    hora: str | None = None
    repeticao: str = "nenhuma"


class LembretePatch(BaseModel):
    titulo: str | None = None
    nota: str | None = None
    data: DataISO | None = None
    hora: str | None = None
    repeticao: str | None = None
    concluido: bool | None = None  # não é coluna: vira `concluido_em`


NAO_NULAVEIS = frozenset({"titulo", "repeticao", "concluido"})

# Ver `montar_set`: o nome da coluna entra no SQL por interpolação.
COLUNAS_EDITAVEIS = frozenset({"titulo", "nota", "data", "hora", "repeticao", "dia_ancora"})

COLUNAS_ITEM = "id, titulo, nota, data, hora, repeticao, concluido_em, versao"


def _validar(campos: dict) -> None:
    """Regras do estado FINAL da linha (no PATCH, a atual mais o que veio no corpo)."""
    if not campos["titulo"]:
        raise HTTPException(422, "Informe o título do lembrete")
    if campos["repeticao"] not in REPETICOES:
        raise HTTPException(422, f"A repetição deve ser uma de: {', '.join(REPETICOES)}")
    if campos["hora"] is not None:
        if not RE_HORA.fullmatch(campos["hora"]):
            raise HTTPException(422, "O horário deve estar no formato HH:MM")
        if campos["data"] is None:
            raise HTTPException(422, "Escolha uma data para usar um horário")
    if campos["repeticao"] != "nenhuma" and campos["data"] is None:
        raise HTTPException(422, "Escolha uma data para repetir o lembrete")


def _dia_ancora(data: str | None, repeticao: str) -> int | None:
    if data is None or repeticao not in ("mensal", "anual"):
        return None
    return date.fromisoformat(data).day


def _item(r: sqlite3.Row) -> dict:
    return dict(r) | {"concluido": r["concluido_em"] is not None}


def _concluir(db: sqlite3.Connection, lembrete_id: int) -> None:
    # O `concluido_em IS NULL` faz de concluir de novo um nada, sem escrita.
    cur = db.execute(
        "UPDATE lembretes SET concluido_em = ?, versao = versao + 1, atualizado_em = CURRENT_TIMESTAMP "
        "WHERE id = ? AND concluido_em IS NULL",
        (agora_iso(), lembrete_id),
    )
    if cur.rowcount == 0:
        return
    r = db.execute("SELECT * FROM lembretes WHERE id = ?", (lembrete_id,)).fetchone()
    if r["repeticao"] == "nenhuma":
        return
    proxima = proxima_data(date.fromisoformat(r["data"]), r["repeticao"], r["dia_ancora"], hoje())
    # OR IGNORE: se a próxima já existe (editada e preservada numa reabertura), fica ela.
    db.execute(
        """INSERT OR IGNORE INTO lembretes (titulo, nota, data, hora, repeticao, dia_ancora, gerado_de)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (r["titulo"], r["nota"], proxima.isoformat(), r["hora"], r["repeticao"], r["dia_ancora"], lembrete_id),
    )


def _reabrir(db: sqlite3.Connection, lembrete_id: int) -> None:
    cur = db.execute(
        "UPDATE lembretes SET concluido_em = NULL, versao = versao + 1, atualizado_em = CURRENT_TIMESTAMP "
        "WHERE id = ? AND concluido_em IS NOT NULL",
        (lembrete_id,),
    )
    if cur.rowcount == 0:
        return
    # Só some a próxima que ninguém tocou.
    db.execute(
        "DELETE FROM lembretes WHERE gerado_de = ? AND concluido_em IS NULL AND versao = 1",
        (lembrete_id,),
    )


@router.get("")
def listar(concluidos: bool = False, db: sqlite3.Connection = Depends(get_db, scope="function")):
    if concluidos:
        filtro = "WHERE concluido_em IS NOT NULL ORDER BY concluido_em DESC, id DESC LIMIT 100"
    else:
        # `x IS NULL` antes de `x`: no SQLite o NULL ordenaria na frente.
        filtro = "WHERE concluido_em IS NULL ORDER BY data IS NULL, data, hora IS NULL, hora, id"
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — COLUNAS_ITEM e filtro são texto fixo
    rows = db.execute(f"SELECT {COLUNAS_ITEM} FROM lembretes {filtro}").fetchall()
    return [_item(r) for r in rows]


@router.post("", status_code=201)
def criar(body: LembreteIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    campos = body.model_dump()
    campos["titulo"] = campos["titulo"].strip()
    campos["nota"] = (campos["nota"] or "").strip() or None
    _validar(campos)
    cur = db.execute(
        """INSERT INTO lembretes (titulo, nota, data, hora, repeticao, dia_ancora)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (campos["titulo"], campos["nota"], campos["data"], campos["hora"], campos["repeticao"],
         _dia_ancora(campos["data"], campos["repeticao"])),
    )
    return {"id": cur.lastrowid}


@router.patch("/{lembrete_id}")
def editar(lembrete_id: int, body: LembretePatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    # Lock de escrita ANTES de ler: versão e estado conferidos valem até o commit
    # (mesmo motivo do saldo em contas_bancarias.py).
    db.execute("BEGIN IMMEDIATE")
    conferir_versao(db, "lembretes", lembrete_id, if_match)
    atual = db.execute("SELECT * FROM lembretes WHERE id = ?", (lembrete_id,)).fetchone()
    if not atual:
        raise HTTPException(404, "Lembrete não encontrado")
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    nulos = sorted(c for c in campos if c in NAO_NULAVEIS and campos[c] is None)
    if nulos:
        raise HTTPException(422, f"Campo não pode ser nulo: {', '.join(nulos)}")
    concluido = campos.pop("concluido", None)

    if campos:
        if "titulo" in campos:
            campos["titulo"] = campos["titulo"].strip()
        if "nota" in campos:
            campos["nota"] = (campos["nota"] or "").strip() or None
        final = dict(atual) | campos
        _validar(final)
        # A tela reenvia todos os campos: só uma mudança de VALOR refaz a âncora,
        # senão salvar o 28/02 de uma série do dia 31 a passaria para o dia 28.
        if (final["data"], final["repeticao"]) != (atual["data"], atual["repeticao"]):
            campos["dia_ancora"] = _dia_ancora(final["data"], final["repeticao"])
        sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
        cur = db.execute(
            f"UPDATE lembretes SET {sets}, versao = versao + 1, atualizado_em = CURRENT_TIMESTAMP WHERE id = ?",
            (*valores, lembrete_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Lembrete não encontrado")

    if concluido is True:
        _concluir(db, lembrete_id)
    elif concluido is False:
        _reabrir(db, lembrete_id)
    return {"ok": True}


@router.delete("/{lembrete_id}")
def excluir(lembrete_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    db.execute("BEGIN IMMEDIATE")
    conferir_versao(db, "lembretes", lembrete_id, if_match)
    if db.execute("DELETE FROM lembretes WHERE id = ?", (lembrete_id,)).rowcount == 0:
        raise HTTPException(404, "Lembrete não encontrado")
    return {"ok": True}
