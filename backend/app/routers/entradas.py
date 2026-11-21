import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..regras import aplicar_regras
from ..util import DataFiltro, DataISO, conferir_versao
from .contas_bancarias import conferir_conta_lancamento

router = APIRouter(prefix="/entradas", tags=["entradas"])


class EntradaIn(BaseModel):
    descricao: str
    categoria_id: int | None = None
    valor_cents: int = Field(ge=0)
    data: DataISO
    recorrente: bool = False
    # Opcional (migration 021): em qual conta o dinheiro caiu. Sem regra de
    # forma — entrada não é pago, é recebimento — então vale conta de qualquer
    # tipo, inclusive cartão (cashback, estorno).
    conta_id: int | None = None


class EntradaPatch(BaseModel):
    conta_id: int | None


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
        where.append("e.data >= ?")
        params.append(de)
    if ate:
        where.append("e.data <= ?")
        params.append(ate)
    itens = [
        dict(r)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where são cláusulas fixas com "?"; as datas vão em params
        # `e.` nos aliases: com o JOIN do nome da conta, `data`/`id` são
        # ambíguos entre as duas tabelas — sem prefixo o SQLite nem monta a
        # consulta.
        for r in db.execute(
            f"""SELECT e.*, c.nome AS conta_nome
                FROM entradas e
                LEFT JOIN contas_bancarias c ON c.id = e.conta_id
                WHERE {' AND '.join(where)} ORDER BY e.data DESC, e.id DESC""",
            params,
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
    conferir_conta_lancamento(db, body.conta_id, None)
    try:
        cur = db.execute(
            "INSERT INTO entradas (descricao, categoria_id, valor_cents, data, recorrente, conta_id) VALUES (?, ?, ?, ?, ?, ?)",
            (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"],
             candidato["data"], int(body.recorrente), body.conta_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "categoria_id inexistente")
    return {"id": cur.lastrowid, "regras_aplicadas": aplicadas}


@router.patch("/{entrada_id}")
def editar(entrada_id: int, body: EntradaPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    """Vincula/desvincula a conta de uma entrada.

    O corpo é só `conta_id` de propósito, e não um patch genérico da tabela: o
    que abriu este endpoint foi a tela de conta, e descrição/valor/data já têm
    caminho (a edição existe onde sempre existiu). Um patch amplo aqui seria
    segunda porta para os mesmos campos, com outra validação — exatamente o
    tipo de divergência que o If-Match existe para caçar.
    """
    conferir_versao(db, "entradas", entrada_id, if_match)
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    conferir_conta_lancamento(db, campos.get("conta_id"), None)
    try:
        cur = db.execute(
            "UPDATE entradas SET conta_id = ?, atualizado_em = CURRENT_TIMESTAMP, "
            "versao = versao + 1 WHERE id = ?",
            (campos["conta_id"], entrada_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "conta_id inexistente")
    if cur.rowcount == 0:
        raise HTTPException(404, "Entrada não encontrada")
    return {"ok": True}


@router.delete("/{entrada_id}")
def excluir(entrada_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "entradas", entrada_id, if_match)
    cur = db.execute("DELETE FROM entradas WHERE id = ?", (entrada_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Entrada não encontrada")
    return {"ok": True}
