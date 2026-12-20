"""Transferências entre contas: dinheiro que muda de bolso sem virar despesa.

A migration 012 separou os dois eixos do app — estoque (saldo das contas) e
fluxo (lançamentos) — e apontou "transferência entre contas" como um dos
motivos pelos quais a variação de um saldo NÃO deveria virar lançamento. Esta
entrega registra a transferência como entidade própria: ela explica o movimento
de estoque sem entrar em categorias, orçamentos, dashboards ou análises, porque
nada aqui soma `transferencias` como despesa ou receita.

O caso que a 021 deixou pendente — o pagamento da fatura do cartão — mora no
destino: quando a conta de destino é um `cartao`, a transferência significa
"quitei esta fatura com dinheiro que saiu da origem", e o
`GET /contas-bancarias/{id}/fatura` passa a exibir tais transferências na seção
`pagamentos` (a entrega lê, não grava: nada aqui é calculado e guardado).

Versão de linha (`versao`) com If-Match nos PATCH/DELETE, padrão das
migrations 013/018 — duas edições no mesmo segundo não podem compartir número.
"""

import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from ..db import get_db
from ..util import DataFiltro, DataISO, conferir_versao, montar_set

router = APIRouter(prefix="/transferencias", tags=["transferencias"])


class TransferenciaIn(BaseModel):
    data: DataISO
    valor_cents: int
    conta_origem_id: int
    conta_destino_id: int
    descricao: str | None = None


class TransferenciaPatch(BaseModel):
    data: DataISO | None = None
    valor_cents: int | None = None
    conta_origem_id: int | None = None
    conta_destino_id: int | None = None
    descricao: str | None = None


def _conferir_conta(db: sqlite3.Connection, conta_id: int, rotulo: str) -> sqlite3.Row:
    """Conta da ponta da transferência: tem de existir e estar ativa.

    Inexistente é 400 com o rótulo do campo — a mesma família do
    `conta_id inexistente` dos lançamentos (FK do corpo, erro de quem chama).
    Arquivada é 422: existe, mas o dono a tirou de circulação, e mover dinheiro
    para dentro ou para fora de uma conta arquivada é dado que ele não quer
    ver nas telas. Reative ou escolha outra — o app não reativa por trás.
    """
    conta = db.execute(
        "SELECT id, banco, nome, tipo, ativa FROM contas_bancarias WHERE id = ?",
        (conta_id,),
    ).fetchone()
    if conta is None:
        raise HTTPException(400, f"Conta de {rotulo} inexistente (conta_{rotulo}_id = {conta_id})")
    if not conta["ativa"]:
        raise HTTPException(
            422, f"A conta '{conta['banco']} — {conta['nome']}' está arquivada — "
                 f"reative-a ou escolha outra conta para {rotulo}"
        )
    return conta


def _validar_pontas(db: sqlite3.Connection, origem_id: int, destino_id: int) -> None:
    if origem_id == destino_id:
        # O CHECK da migration 022 barra no banco; conferir aqui devolve 422
        # legível antes do INSERT (e é a mensagem que a tela mostra).
        raise HTTPException(422, "Destino e origem não podem ser a mesma conta — transferir para si mesmo não move nada")
    _conferir_conta(db, origem_id, "origem")
    # Destino cartão é a quitação de fatura: SEM validação extra de forma/tipo.
    # A regra 'cartão só aceita credito' da 021 vale para COMPRAS; aplicá-la
    # aqui recusaria justamente o pagamento que quita o cartão.
    _conferir_conta(db, destino_id, "destino")


@router.get("")
def listar(
    de: DataFiltro = None,
    ate: DataFiltro = None,
    # A transferência "pertence" às duas contas: o filtro por conta mostra tudo
    # em que ela entra, de um lado ou do outro — é assim que ela aparece no
    # extrato mental de quem olha qualquer uma das pontas.
    conta_id: int | None = None,
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    where, params = ["1=1"], []
    if de:
        where.append("t.data >= ?")
        params.append(de)
    if ate:
        where.append("t.data <= ?")
        params.append(ate)
    if conta_id is not None:
        where.append("(t.conta_origem_id = ? OR t.conta_destino_id = ?)")
        params += [conta_id, conta_id]
    sql_where = " AND ".join(where)
    itens = [
        dict(r)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — sql_where são cláusulas fixas com "?"; os valores vão em params
        for r in db.execute(
            f"""SELECT t.id, t.data, t.valor_cents, t.conta_origem_id, t.conta_destino_id,
                       t.descricao, t.criado_em, t.atualizado_em, t.versao,
                       co.banco || ' — ' || co.nome AS origem_nome,
                       cd.banco || ' — ' || cd.nome AS destino_nome,
                       cd.tipo AS destino_tipo
                FROM transferencias t
                JOIN contas_bancarias co ON co.id = t.conta_origem_id
                JOIN contas_bancarias cd ON cd.id = t.conta_destino_id
                WHERE {sql_where}
                ORDER BY t.data DESC, t.id DESC""",
            params,
        )
    ]
    return {"itens": itens}


@router.post("", status_code=201)
def criar(body: TransferenciaIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    if body.valor_cents <= 0:
        raise HTTPException(422, "Valor da transferência deve ser maior que zero")
    _validar_pontas(db, body.conta_origem_id, body.conta_destino_id)
    try:
        cur = db.execute(
            """INSERT INTO transferencias (data, valor_cents, conta_origem_id, conta_destino_id, descricao)
               VALUES (?, ?, ?, ?, ?)""",
            (body.data, body.valor_cents, body.conta_origem_id, body.conta_destino_id,
             (body.descricao or "").strip() or None),
        )
    except sqlite3.IntegrityError:
        # Corrida: a conta foi excluída entre a conferência e o INSERT (FK sem
        # ON DELETE) ou a linha nasceu com origem == destino por fora do schema.
        raise HTTPException(400, "Conta inexistente — recarregue a lista de contas")
    return {"id": cur.lastrowid}


# O SET do UPDATE é interpolado: o nome da coluna nunca pode vir de fora. A lista
# fecha isso na origem e montar_set recusa (em vez de ignorar) qualquer outra chave.
COLUNAS_EDITAVEIS = frozenset({
    "data", "valor_cents", "conta_origem_id", "conta_destino_id", "descricao",
})


@router.patch("/{transferencia_id}")
def editar(transferencia_id: int, body: TransferenciaPatch,
           db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    """Edita a transferência conferindo o estado FINAL, não o corpo.

    Mesma razão do PATCH de lançamentos: a contradição que importa é a da
    linha resultante — trocar só o destino para a conta que já é a origem dá
    422 mesmo com a origem ausente do corpo.
    """
    conferir_versao(db, "transferencias", transferencia_id, if_match)
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    atual = db.execute("SELECT * FROM transferencias WHERE id = ?", (transferencia_id,)).fetchone()
    if atual is None:
        raise HTTPException(404, "Transferência não encontrada")
    if "valor_cents" in campos and (campos["valor_cents"] is None or campos["valor_cents"] <= 0):
        raise HTTPException(422, "Valor da transferência deve ser maior que zero")
    _validar_pontas(
        db,
        campos.get("conta_origem_id", atual["conta_origem_id"]),
        campos.get("conta_destino_id", atual["conta_destino_id"]),
    )
    if "descricao" in campos and campos["descricao"] is not None:
        campos["descricao"] = campos["descricao"].strip() or None
    sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
    try:
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
        cur = db.execute(
            f"UPDATE transferencias SET {sets}, atualizado_em = CURRENT_TIMESTAMP, "
            f"versao = versao + 1 WHERE id = ?",
            (*valores, transferencia_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Conta inexistente — recarregue a lista de contas")
    if cur.rowcount == 0:
        raise HTTPException(404, "Transferência não encontrada")
    return {"ok": True}


@router.delete("/{transferencia_id}")
def excluir(transferencia_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "transferencias", transferencia_id, if_match)
    cur = db.execute("DELETE FROM transferencias WHERE id = ?", (transferencia_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Transferência não encontrada")
    return {"ok": True}
