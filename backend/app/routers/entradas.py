import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..regras import aplicar_regras
from ..util import DataFiltro, DataISO, conferir_versao

router = APIRouter(prefix="/entradas", tags=["entradas"])


class EntradaIn(BaseModel):
    descricao: str
    categoria_id: int | None = None
    valor_cents: int = Field(ge=0)
    data: DataISO
    recorrente: bool = False


@router.get("")
def listar(
    # Mesmo motivo de /variaveis: sem validar, data em formato errado não filtra
    # nada e a lista volta inteira parecendo filtrada.
    de: DataFiltro = None,
    ate: DataFiltro = None,
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    where, params = ["1=1"], []
    if de:
        where.append("data >= ?")
        params.append(de)
    if ate:
        where.append("data <= ?")
        params.append(ate)
    itens = [
        dict(r)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where são cláusulas fixas com "?"; as datas vão em params
        for r in db.execute(
            f"SELECT * FROM entradas WHERE {' AND '.join(where)} ORDER BY data DESC, id DESC", params
        )
    ]
    return {"itens": itens, "total_cents": sum(i["valor_cents"] for i in itens)}


@router.post("", status_code=201)
def criar(body: EntradaIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Cria a entrada depois de passar pelas regras de automação (a regra vence
    sobre a categoria enviada, como em /variaveis).

    `forma_pagamento` é o único campo que a ação pode escrever e a tabela de
    entradas não tem: entrada não é pago, é recebimento — a coluna não existe.
    A ação é aplicada ao candidato e simplesmente não chega ao INSERT.
    """
    candidato, aplicadas = aplicar_regras(db, {
        "descricao": body.descricao,
        "categoria_id": body.categoria_id,
        "valor_cents": body.valor_cents,
        "data": body.data,
        "forma_pagamento": None,
    })
    try:
        cur = db.execute(
            "INSERT INTO entradas (descricao, categoria_id, valor_cents, data, recorrente) VALUES (?, ?, ?, ?, ?)",
            (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"],
             candidato["data"], int(body.recorrente)),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "categoria_id inexistente")
    return {"id": cur.lastrowid, "regras_aplicadas": aplicadas}


@router.delete("/{entrada_id}")
def excluir(entrada_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "entradas", entrada_id, if_match)
    cur = db.execute("DELETE FROM entradas WHERE id = ?", (entrada_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Entrada não encontrada")
    return {"ok": True}
