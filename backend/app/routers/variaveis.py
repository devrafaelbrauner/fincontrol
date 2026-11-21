import sqlite3
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..regras import aplicar_regras
from ..util import DataFiltro, DataISO, conferir_versao, somar_meses, vencimento
from .contas_bancarias import conferir_conta_lancamento

router = APIRouter(prefix="/variaveis", tags=["variaveis"])


class VariavelIn(BaseModel):
    descricao: str
    categoria_id: int | None = None
    valor_cents: int = Field(ge=0)
    data: DataISO
    forma_pagamento: Literal["pix", "credito", "debito", "dinheiro", "boleto"] | None = None
    anexo_id: int | None = None
    # Opcional (migration 021): de qual conta o gasto saiu. NULL = "não sei /
    # sem conta" — a resposta honesta para lançamento histórico ou para quem
    # não controla por conta.
    conta_id: int | None = None


class VariavelPatch(BaseModel):
    anexo_id: int | None = None
    categoria_id: int | None = None
    descricao: str | None = None
    valor_cents: int | None = Field(default=None, ge=0)
    data: DataISO | None = None
    forma_pagamento: Literal["pix", "credito", "debito", "dinheiro", "boleto"] | None = None
    conta_id: int | None = None


@router.get("")
def listar(
    # Validado no schema, como os campos gravados: um `de` fora do padrão não
    # dava erro — comparado como texto, '15/08/2026' < '2026-...', o WHERE
    # virava sempre verdadeiro e a resposta vinha SEM FILTRO, com cara de
    # filtrada. O 422 do schema nomeia o campo, que é o que a UI mostra.
    de: DataFiltro = None,
    ate: DataFiltro = None,
    categoria_id: int | None = None,
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    where, params = ["1=1"], []
    if de:
        where.append("l.data >= ?")
        params.append(de)
    if ate:
        where.append("l.data <= ?")
        params.append(ate)
    if categoria_id:
        where.append("l.categoria_id = ?")
        params.append(categoria_id)
    sql_where = " AND ".join(where)
    # parcelas_total junto: a UI mostra "3/10" sem uma requisição por linha.
    # `parcelamento_versao` é o If-Match do PATCH/DELETE /variaveis/parcelado/{id}:
    # cada parcela tem a própria versão, mas o grupo tem a dele.
    itens = [
        dict(r)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — sql_where são cláusulas fixas com "?"; os valores vão em params
        for r in db.execute(
            f"""SELECT l.*, p.parcelas AS parcelas_total, p.versao AS parcelamento_versao,
                       c.nome AS conta_nome
                FROM lancamentos_variaveis l
                LEFT JOIN parcelamentos p ON p.id = l.parcelamento_id
                LEFT JOIN contas_bancarias c ON c.id = l.conta_id
                WHERE {sql_where} ORDER BY l.data DESC, l.id DESC""",
            params,
        )
    ]
    return {"itens": itens, "total_cents": sum(i["valor_cents"] for i in itens)}


class ParceladoIn(BaseModel):
    descricao: str
    categoria_id: int | None = None
    # Convenção brasileira: informa-se o valor DA PARCELA ("10× de R$ 149,90"),
    # não o total — é o número que está no comprovante.
    valor_parcela_cents: int = Field(gt=0)
    parcelas: int = Field(ge=2, le=72)
    primeira_data: DataISO
    forma_pagamento: Literal["pix", "credito", "debito", "dinheiro", "boleto"] | None = "credito"
    anexo_id: int | None = None  # comprovante da compra — vai na 1ª parcela


@router.post("/parcelado", status_code=201)
def criar_parcelado(body: ParceladoIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Cria o parcelamento e TODAS as parcelas de uma vez, uma por mês.

    Materializar já — em vez de gerar on-access como as contas fixas — é
    deliberado: parcela tem valor travado no ato da compra (não há "estimado"
    para atualizar) e o total de meses é conhecido; com as linhas no banco, os
    meses futuros mostram o comprometimento sem nenhum código especial.

    As regras de automação rodam uma única vez, sobre a compra inteira (com a
    data da primeira parcela), e o resultado vale para o cabeçalho e todas as
    parcelas: categoria diferente entre parcelas da mesma compra é exatamente
    o que o endpoint de "recategorizar o parcelado" existe para evitar.
    """
    # O formato já foi checado no schema (DataISO) — aqui só se converte.
    primeira = date.fromisoformat(body.primeira_data)
    candidato, aplicadas = aplicar_regras(db, {
        "descricao": body.descricao,
        "categoria_id": body.categoria_id,
        "valor_cents": body.valor_parcela_cents,
        "data": body.primeira_data,
        "forma_pagamento": body.forma_pagamento,
    })

    try:
        cur = db.execute(
            """INSERT INTO parcelamentos (descricao, categoria_id, valor_parcela_cents, parcelas, primeira_data, forma_pagamento)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"], body.parcelas,
             body.primeira_data, candidato["forma_pagamento"]),
        )
        parcelamento_id = cur.lastrowid

        comp0 = f"{primeira.year:04d}-{primeira.month:02d}"
        ids = []
        for n in range(body.parcelas):
            # Mesmo dia da 1ª parcela nos meses seguintes; dia 31 encolhe para o
            # último dia do mês quando ele não existe (vencimento já faz isso).
            data_n = body.primeira_data if n == 0 else vencimento(somar_meses(comp0, n), primeira.day)
            cur = db.execute(
                """INSERT INTO lancamentos_variaveis
                   (descricao, categoria_id, valor_cents, data, forma_pagamento, anexo_id, parcelamento_id, parcela_num)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"], data_n,
                 candidato["forma_pagamento"], body.anexo_id if n == 0 else None, parcelamento_id, n + 1),
            )
            ids.append(cur.lastrowid)
    except sqlite3.IntegrityError:
        # FK de categoria/anexo inexistente: erro do chamador, não do servidor.
        # O get_db não comita em exceção — nada fica pela metade.
        raise HTTPException(400, "categoria_id ou anexo_id inexistente")

    return {
        "id": parcelamento_id,
        "lancamentos": ids,
        "total_cents": body.valor_parcela_cents * body.parcelas,
        "regras_aplicadas": aplicadas,
    }


class ParceladoPatch(BaseModel):
    categoria_id: int | None  # None = tirar a categoria de todas as parcelas


@router.patch("/parcelado/{parcelamento_id}")
def recategorizar_parcelado(parcelamento_id: int, body: ParceladoPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
                            if_match: str | None = Header(default=None, alias="If-Match")):
    """Muda a categoria da compra INTEIRA — todas as parcelas, passadas e
    futuras. Recategorizar só um mês é o PATCH comum do lançamento; sem este
    endpoint, a mesma compra ficaria com categorias diferentes entre os meses
    sem o usuário perceber."""
    conferir_versao(db, "parcelamentos", parcelamento_id, if_match)
    if not db.execute("SELECT 1 FROM parcelamentos WHERE id = ?", (parcelamento_id,)).fetchone():
        raise HTTPException(404, "Parcelamento não encontrado")
    try:
        db.execute(
            "UPDATE parcelamentos SET categoria_id = ?, versao = versao + 1 WHERE id = ?",
            (body.categoria_id, parcelamento_id),
        )
        cur = db.execute(
            "UPDATE lancamentos_variaveis SET categoria_id = ?, atualizado_em = CURRENT_TIMESTAMP, "
            "versao = versao + 1 WHERE parcelamento_id = ?",
            (body.categoria_id, parcelamento_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "categoria_id inexistente")
    return {"ok": True, "parcelas_atualizadas": cur.rowcount}


@router.delete("/parcelado/{parcelamento_id}")
def excluir_parcelado(parcelamento_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
                      if_match: str | None = Header(default=None, alias="If-Match")):
    """Exclui a compra parcelada inteira — todas as parcelas, passadas e futuras.
    Para tirar só um mês, exclua a parcela como um lançamento comum."""
    conferir_versao(db, "parcelamentos", parcelamento_id, if_match)
    removidas = db.execute(
        "DELETE FROM lancamentos_variaveis WHERE parcelamento_id = ?", (parcelamento_id,)
    ).rowcount
    cur = db.execute("DELETE FROM parcelamentos WHERE id = ?", (parcelamento_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Parcelamento não encontrado")
    return {"ok": True, "parcelas_removidas": removidas}


@router.post("", status_code=201)
def criar(body: VariavelIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Cria o lançamento depois de passar pelas regras de automação.

    A regra roda ANTES do INSERT e VENCE sobre a categoria enviada no corpo:
    é isso que faz "tudo que contém 'Uber' é Transporte" funcionar sem o
    usuário lembrar de escolher. PATCH e DELETE não passam por ela — editar
    manualmente é um ato consciente, e a regra o reescreveria por trás.
    """
    candidato, aplicadas = aplicar_regras(db, {
        "descricao": body.descricao,
        "categoria_id": body.categoria_id,
        "valor_cents": body.valor_cents,
        "data": body.data,
        "forma_pagamento": body.forma_pagamento,
    })
    # A conferência da conta roda DEPOIS das regras de propósito: se uma regra
    # reescreve a forma para 'pix' numa compra de cartão, é o resultado final que
    # tem de ser coerente — validar o corpo antes deixaria a contradição entrar
    # no banco pela porta da automação.
    conferir_conta_lancamento(db, body.conta_id, candidato["forma_pagamento"])
    try:
        cur = db.execute(
            """INSERT INTO lancamentos_variaveis (descricao, categoria_id, valor_cents, data, forma_pagamento, anexo_id, conta_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"],
             candidato["data"], candidato["forma_pagamento"], body.anexo_id, body.conta_id),
        )
    except sqlite3.IntegrityError:
        # Mesma regra do /parcelado: FK inexistente é erro do chamador, não 500.
        raise HTTPException(400, "categoria_id ou anexo_id inexistente")
    return {"id": cur.lastrowid, "regras_aplicadas": aplicadas}


@router.patch("/{lancamento_id}")
def editar(lancamento_id: int, body: VariavelPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "lancamentos_variaveis", lancamento_id, if_match)
    campos = body.model_dump(exclude_unset=True)  # atualização parcial (anexo e/ou categoria)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    # Conta e forma se olham na diagonal: trocar a conta de um 'pix' existente
    # para um cartão é a mesma contradição de mandar as duas no corpo. Daí
    # conferir os valores FINAIS (o do corpo quando enviado, o gravado quando
    # não) — o que entra no banco é o estado resultante, não o pedido.
    if "conta_id" in campos or "forma_pagamento" in campos:
        atual = db.execute(
            "SELECT conta_id, forma_pagamento FROM lancamentos_variaveis WHERE id = ?",
            (lancamento_id,),
        ).fetchone()
        if atual is None:
            raise HTTPException(404, "Lançamento não encontrado")
        conferir_conta_lancamento(
            db, campos.get("conta_id", atual["conta_id"]),
            campos.get("forma_pagamento", atual["forma_pagamento"]),
        )
    sets = ", ".join(f"{c} = ?" for c in campos)
    try:
        cur = db.execute(
            f"UPDATE lancamentos_variaveis SET {sets}, atualizado_em = CURRENT_TIMESTAMP, "
            f"versao = versao + 1 WHERE id = ?",
            (*campos.values(), lancamento_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "categoria_id ou anexo_id inexistente")
    if cur.rowcount == 0:
        raise HTTPException(404, "Lançamento não encontrado")
    return {"ok": True}


@router.delete("/{lancamento_id}")
def excluir(lancamento_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "lancamentos_variaveis", lancamento_id, if_match)
    cur = db.execute("DELETE FROM lancamentos_variaveis WHERE id = ?", (lancamento_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Lançamento não encontrado")
    return {"ok": True}
