"""CRUD de regras de automação + simulador (`POST /testar`).

A validação de `quando`/`acoes` mora em `app/regras.py` (o motor usa as mesmas
regras ao ler o banco) e vira 422 com frase legível aqui — o 422 padrão do
pydantic apontaria "list_type" para algo que é um operador escrito errado.

Sem `If-Match`/versão: regras são poucas e editadas numa tela só; a ordem é
trocada por valor explícito (`ordem`), não por deslocamento, então dois
aparelhos reordenando ao mesmo tempo se resolvem no último save.
"""

import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..regras import aplicar_regras, validar_acoes, validar_quando
from ..util import DataFiltro, montar_set

router = APIRouter(prefix="/regras", tags=["regras"])


class RegraIn(BaseModel):
    nome: str
    ativa: bool = True
    # Ausente = entra no fim da fila (max+1); presente = posição pedida.
    ordem: int | None = None
    quando: list
    acoes: dict


class RegraPatch(BaseModel):
    nome: str | None = None
    ativa: bool | None = None
    ordem: int | None = None
    quando: list | None = None
    acoes: dict | None = None


class TestarIn(BaseModel):
    descricao: str = ""
    valor_cents: int | None = Field(default=None, ge=0)
    data: DataFiltro = None
    forma_pagamento: Literal["pix", "credito", "debito", "dinheiro", "boleto"] | None = None


def _regra_dict(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["ativa"] = bool(d["ativa"])
    # Sai como JSON de verdade, não a string crua: a UI lê condições sem parse extra.
    d["quando"] = json.loads(d["quando"])
    d["acoes"] = json.loads(d["acoes"])
    return d


def _validar(quando, acoes, db: sqlite3.Connection):
    try:
        q = validar_quando(quando) if quando is not None else None
        a = validar_acoes(acoes, db) if acoes is not None else None
    except ValueError as e:
        raise HTTPException(422, str(e))
    return q, a


@router.get("")
def listar(db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Todas as regras (inclusive as inativas — a tela precisa mostrá-las)."""
    return [
        _regra_dict(r)
        for r in db.execute("SELECT * FROM regras ORDER BY ordem, id")
    ]


@router.post("", status_code=201)
def criar(body: RegraIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    if not body.nome.strip():
        raise HTTPException(422, "nome da regra não pode ser vazio")
    quando, acoes = _validar(body.quando, body.acoes, db)
    ordem = body.ordem
    if ordem is None:
        # Sem posição pedida, entra por último — "subir/descer" resolve o resto.
        atual = db.execute("SELECT MAX(ordem) m FROM regras").fetchone()["m"]
        ordem = 0 if atual is None else atual + 1
    cur = db.execute(
        "INSERT INTO regras (nome, ativa, ordem, quando, acoes) VALUES (?, ?, ?, ?, ?)",
        (body.nome.strip(), int(body.ativa), ordem, json.dumps(quando), json.dumps(acoes)),
    )
    r = db.execute("SELECT * FROM regras WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _regra_dict(r)


# O SET do UPDATE é interpolado: o nome da coluna nunca pode vir de fora. A lista
# fecha isso na origem e montar_set recusa (em vez de ignorar) qualquer outra chave.
COLUNAS_EDITAVEIS = frozenset({"nome", "ativa", "ordem", "quando", "acoes"})


@router.patch("/{regra_id}")
def editar(regra_id: int, body: RegraPatch, db: sqlite3.Connection = Depends(get_db, scope="function")):
    if not db.execute("SELECT 1 FROM regras WHERE id = ?", (regra_id,)).fetchone():
        raise HTTPException(404, "Regra não encontrada")
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    if "nome" in campos:
        if not campos["nome"] or not campos["nome"].strip():
            raise HTTPException(422, "nome da regra não pode ser vazio")
        campos["nome"] = campos["nome"].strip()
    quando, acoes = _validar(campos.get("quando"), campos.get("acoes"), db)
    if quando is not None:
        campos["quando"] = json.dumps(quando)
    if acoes is not None:
        campos["acoes"] = json.dumps(acoes)
    if "ativa" in campos:
        campos["ativa"] = 1 if campos["ativa"] else 0
    sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
    db.execute(f"UPDATE regras SET {sets}, atualizado_em = CURRENT_TIMESTAMP WHERE id = ?", (*valores, regra_id))
    r = db.execute("SELECT * FROM regras WHERE id = ?", (regra_id,)).fetchone()
    return _regra_dict(r)


@router.delete("/{regra_id}")
def excluir(regra_id: int, db: sqlite3.Connection = Depends(get_db, scope="function")):
    cur = db.execute("DELETE FROM regras WHERE id = ?", (regra_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Regra não encontrada")
    return {"ok": True}


@router.post("/testar")
def testar(body: TestarIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Simula o motor sobre um lançamento que ainda não existe.

    Mostra o efeito REAL da fila ordenada (regra cedo pode trocar a descricao e
    mudar o que a regra tarde vê) — é por isso que roda o `aplicar_regras` de
    verdade em vez de testar cada regra isolada.
    """
    candidato = {
        "descricao": body.descricao,
        "valor_cents": body.valor_cents,
        "data": body.data,
        "forma_pagamento": body.forma_pagamento,
    }
    resultado, aplicadas = aplicar_regras(db, candidato)
    regras = [
        dict(db.execute("SELECT id, nome FROM regras WHERE id = ?", (i,)).fetchone())
        for i in aplicadas
    ]
    return {"candidato": resultado, "regras_aplicadas": aplicadas, "regras": regras}
