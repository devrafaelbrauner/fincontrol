import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, StringConstraints

from ..db import get_db
from ..util import conferir_versao, montar_set

router = APIRouter(prefix="/categorias", tags=["categorias"])

# A cor entra em `background`/`fill` no frontend, então o campo era um vetor de
# injeção de CSS além de um jeito de escolher uma cor ilegível: aceitava
# qualquer string.
#
# Duas formas passam:
#   · `var(--chart-N)` — o que a cartela grava. É um TOKEN, não um valor, então
#     a categoria acompanha o tema (o claro tem degraus próprios, pensados para
#     o papel, e não o escuro clareado).
#   · `#rrggbb` — o que o antigo seletor livre gravava. Continua aceito para as
#     categorias que já existem não quebrarem ao serem renomeadas; a cartela
#     não oferece mais essa forma.
COR_RE = r"^(#[0-9a-fA-F]{6}|var\(--chart-[1-6]\))$"
Cor = Annotated[str, StringConstraints(pattern=COR_RE)]


class CategoriaIn(BaseModel):
    nome: str
    tipo: Literal["fixa", "variavel", "entrada"]
    cor: Cor | None = None


class CategoriaPatch(BaseModel):
    nome: str | None = None
    cor: Cor | None = None
    ativa: bool | None = None


# O SET do PATCH é montado por interpolação, então o nome da coluna nunca pode vir
# de fora: um campo novo no CategoriaPatch sem entrar aqui é recusado por montar_set.
COLUNAS_EDITAVEIS = frozenset({"nome", "cor", "ativa"})


@router.get("")
def listar(todas: bool = False, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """`todas=1` inclui as desativadas — para resolver nome/cor de lançamentos
    históricos (uma categoria desativada não pode virar "Sem categoria" nos
    gráficos); as listas de escolha continuam usando só as ativas."""
    where = "" if todas else "WHERE ativa = 1"
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where é texto fixo ("" ou "WHERE ativa = 1")
    return [dict(r) for r in db.execute(f"SELECT * FROM categorias {where} ORDER BY tipo, nome")]


@router.post("", status_code=201)
def criar(body: CategoriaIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    cur = db.execute(
        "INSERT INTO categorias (nome, tipo, cor) VALUES (?, ?, ?)",
        (body.nome, body.tipo, body.cor),
    )
    return {"id": cur.lastrowid, "nome": body.nome, "tipo": body.tipo, "cor": body.cor, "ativa": 1}


@router.patch("/{categoria_id}")
def editar(categoria_id: int, body: CategoriaPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "categorias", categoria_id, if_match)
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    if "ativa" in campos:
        campos["ativa"] = 1 if campos["ativa"] else 0
    sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
    cur = db.execute(
        f"UPDATE categorias SET {sets}, versao = versao + 1 WHERE id = ?", (*valores, categoria_id)
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Categoria não encontrada")
    return {"ok": True}
