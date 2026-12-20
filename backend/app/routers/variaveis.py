import sqlite3
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..regras import aplicar_regras
from ..util import DataFiltro, DataISO, brl, conferir_versao, montar_set, somar_meses, vencimento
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
    #
    # `desdobrado = 0` (migration 022): o pai desdobrado virou contêiner e some
    # da lista; os FILHOS aparecem como linhas normais — por isso NÃO se filtra
    # `pai_id IS NULL`, filho tem valor próprio e deve ser contado.
    # `pai_descricao` vem no JOIN para a UI pintar o badge de origem do filho.
    itens = [
        dict(r)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — sql_where são cláusulas fixas com "?"; os valores vão em params
        for r in db.execute(
            f"""SELECT l.*, p.parcelas AS parcelas_total, p.versao AS parcelamento_versao,
                       c.nome AS conta_nome, pp.descricao AS pai_descricao
                FROM lancamentos_variaveis l
                LEFT JOIN parcelamentos p ON p.id = l.parcelamento_id
                LEFT JOIN contas_bancarias c ON c.id = l.conta_id
                LEFT JOIN lancamentos_variaveis pp ON pp.id = l.pai_id
                WHERE l.desdobrado = 0 AND {sql_where} ORDER BY l.data DESC, l.id DESC""",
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
    # Opcional (migration 022): a mesma conta do cabeçalho e de todas as
    # parcelas. Parcela é compra como qualquer outra — sem este campo, a
    # compra em N× no cartão ficava de fora da fatura por construção.
    conta_id: int | None = None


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

    A conferência da conta roda DEPOIS das regras, com a forma final — mesma
    razão do POST comum: se a automação reescrevesse a forma, é o resultado
    que tem de ser coerente com o cartão.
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
    conferir_conta_lancamento(db, body.conta_id, candidato["forma_pagamento"])

    try:
        cur = db.execute(
            """INSERT INTO parcelamentos (descricao, categoria_id, valor_parcela_cents, parcelas, primeira_data, forma_pagamento, conta_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"], body.parcelas,
             body.primeira_data, candidato["forma_pagamento"], body.conta_id),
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
                   (descricao, categoria_id, valor_cents, data, forma_pagamento, anexo_id, parcelamento_id, parcela_num, conta_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (candidato["descricao"], candidato["categoria_id"], candidato["valor_cents"], data_n,
                 candidato["forma_pagamento"], body.anexo_id if n == 0 else None, parcelamento_id, n + 1,
                 body.conta_id),
            )
            ids.append(cur.lastrowid)
    except sqlite3.IntegrityError:
        # FK de categoria/anexo/conta inexistente: erro do chamador, não do servidor.
        # O get_db não comita em exceção — nada fica pela metade.
        raise HTTPException(400, "categoria_id, anexo_id ou conta_id inexistente")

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


# O SET do UPDATE é interpolado: o nome da coluna nunca pode vir de fora. A lista
# fecha isso na origem e montar_set recusa (em vez de ignorar) qualquer outra chave.
COLUNAS_EDITAVEIS = frozenset({
    "anexo_id", "categoria_id", "descricao", "valor_cents", "data",
    "forma_pagamento", "conta_id",
})


@router.patch("/{lancamento_id}")
def editar(lancamento_id: int, body: VariavelPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "lancamentos_variaveis", lancamento_id, if_match)
    campos = body.model_dump(exclude_unset=True)  # atualização parcial (anexo e/ou categoria)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    atual = db.execute(
        "SELECT desdobrado, conta_id, forma_pagamento FROM lancamentos_variaveis WHERE id = ?",
        (lancamento_id,),
    ).fetchone()
    if atual is None:
        raise HTTPException(404, "Lançamento não encontrado")
    if atual["desdobrado"]:
        # Migration 022: o pai é contêiner — editá-lo mudaria o valor que o
        # "desfazer" restaura, e a linha nem aparece nas listas para ser
        # editada de propósito. O caminho é a parcela, ou desfazer primeiro.
        raise HTTPException(422, "Este lançamento está desdobrado — edite as parcelas na lista "
                                 "ou desfaça o desdobramento antes de mexer nele")
    # Conta e forma se olham na diagonal: trocar a conta de um 'pix' existente
    # para um cartão é a mesma contradição de mandar as duas no corpo. Daí
    # conferir os valores FINAIS (o do corpo quando enviado, o gravado quando
    # não) — o que entra no banco é o estado resultante, não o pedido.
    if "conta_id" in campos or "forma_pagamento" in campos:
        conferir_conta_lancamento(
            db, campos.get("conta_id", atual["conta_id"]),
            campos.get("forma_pagamento", atual["forma_pagamento"]),
        )
    sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
    try:
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
        cur = db.execute(
            f"UPDATE lancamentos_variaveis SET {sets}, atualizado_em = CURRENT_TIMESTAMP, "
            f"versao = versao + 1 WHERE id = ?",
            (*valores, lancamento_id),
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
    linha = db.execute("SELECT desdobrado FROM lancamentos_variaveis WHERE id = ?", (lancamento_id,)).fetchone()
    if linha and linha["desdobrado"]:
        # Excluir o contêiner apagaria os filhos em cascata (FK da migration
        # 022) — metade do mês somindo por causa de uma linha que nem aparece
        # na lista. O caminho honesto é desfazer, e então excluir.
        raise HTTPException(409, "Este lançamento está desdobrado — desfaça o desdobramento "
                                 "(as parcelas somem e o original volta) e então exclua o original, "
                                 "ou exclua cada parcela individualmente")
    cur = db.execute("DELETE FROM lancamentos_variaveis WHERE id = ?", (lancamento_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Lançamento não encontrado")
    return {"ok": True}


# ---------- desdobramento (migration 022) ----------

class ParcelaIn(BaseModel):
    descricao: str | None = None
    valor_cents: int = Field(ge=0)
    categoria_id: int | None = None
    data: DataISO | None = None


class DesdobrarIn(BaseModel):
    # 2..10: com 1 não há desdobramento; acima de 10 a lista vira a compra
    # parcelada que já existe em /parcelado — split é "este recibo tinha
    # três coisas diferentes", não "divida em 40 pedaços".
    parcelas: list[ParcelaIn] = Field(min_length=2, max_length=10)


@router.post("/{lancamento_id}/desdobrar", status_code=201)
def desdobrar(lancamento_id: int, body: DesdobrarIn, db: sqlite3.Connection = Depends(get_db, scope="function"),
              if_match: str | None = Header(default=None, alias="If-Match")):
    """Divide um lançamento em parcelas autônomas que somam exatamente o valor dele.

    O pai vira contêiner (`desdobrado = 1`): some de toda listagem e agregação
    de despesas, mas continua guardando o valor histórico — é isso que o
    "desfazer" restaura sem recálculo (ver a docstring da migration 022).

    Os filhos nascem como lançamentos comuns, herdando do pai o que a parcela
    não especificar (categoria, forma, conta e data) — desdobrar um gasto do
    cartão sem escolha por linha não pode empurrar as parcelas para fora da
    fatura. A soma é conferida AQUI, no valor do pai lido agora: divergência
    é 422 com a diferença em reais, porque o mais provável é dedo torto na
    última casa decimal.

    Depois de criado, SEM re-sincronização: editar/apagar filho não mexe no
    valor do pai (decisão documentada na migration).
    """
    conferir_versao(db, "lancamentos_variaveis", lancamento_id, if_match)
    pai = db.execute("SELECT * FROM lancamentos_variaveis WHERE id = ?", (lancamento_id,)).fetchone()
    if pai is None:
        raise HTTPException(404, "Lançamento não encontrado")
    if pai["desdobrado"]:
        raise HTTPException(409, "Este lançamento já está desdobrado — desfaça o desdobramento antes de refazer")
    if pai["pai_id"] is not None:
        raise HTTPException(422, "Parcela de um desdobramento não pode ser desdobrada — desdobre o lançamento original")
    soma = sum(p.valor_cents for p in body.parcelas)
    if soma != pai["valor_cents"]:
        diferenca = soma - pai["valor_cents"]
        raise HTTPException(
            422, f"A soma das parcelas ({brl(soma)}) não bate com o valor do lançamento "
                 f"({brl(pai['valor_cents'])}): {'sobram' if diferenca > 0 else 'faltam'} "
                 f"{brl(abs(diferenca))}"
        )
    try:
        filhos = []
        for parcela in body.parcelas:
            descricao = (parcela.descricao or "").strip() or pai["descricao"]
            cur = db.execute(
                """INSERT INTO lancamentos_variaveis
                   (descricao, categoria_id, valor_cents, data, forma_pagamento, conta_id, pai_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (descricao,
                 parcela.categoria_id if parcela.categoria_id is not None else pai["categoria_id"],
                 parcela.valor_cents, parcela.data or pai["data"], pai["forma_pagamento"],
                 pai["conta_id"], lancamento_id),
            )
            filhos.append(cur.lastrowid)
    except sqlite3.IntegrityError:
        raise HTTPException(400, "categoria_id inexistente")
    db.execute(
        "UPDATE lancamentos_variaveis SET desdobrado = 1, atualizado_em = CURRENT_TIMESTAMP, "
        "versao = versao + 1 WHERE id = ?",
        (lancamento_id,),
    )
    return {"ok": True, "filhos": filhos, "soma_cents": soma}


@router.post("/{lancamento_id}/desfazer-desdobramento")
def desfazer_desdobramento(lancamento_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
                           if_match: str | None = Header(default=None, alias="If-Match")):
    """Apaga as parcelas que restarem e devolve o lançamento original à lista.

    O `lancamento_id` é o do PAI (a UI chama a partir do menu de um filho,
    que é a única porta visível para ele: o pai sumiu das listas).

    O valor restaurado é o que o pai SEMPRE guardou, não a soma dos filhos —
    se alguém editou parcelas no meio, desfazer não "devolve" dinheiro que
    deixou de existir nem apaga gasto extra que apareceu: re-sincronizar é o
    que a migration 022 recusou explicitamente.
    """
    conferir_versao(db, "lancamentos_variaveis", lancamento_id, if_match)
    pai = db.execute("SELECT desdobrado FROM lancamentos_variaveis WHERE id = ?", (lancamento_id,)).fetchone()
    if pai is None:
        raise HTTPException(404, "Lançamento não encontrado")
    if not pai["desdobrado"]:
        raise HTTPException(409, "Este lançamento não está desdobrado — o desdobramento já foi desfeito")
    removidos = db.execute("DELETE FROM lancamentos_variaveis WHERE pai_id = ?", (lancamento_id,)).rowcount
    db.execute(
        "UPDATE lancamentos_variaveis SET desdobrado = 0, atualizado_em = CURRENT_TIMESTAMP, "
        "versao = versao + 1 WHERE id = ?",
        (lancamento_id,),
    )
    return {"ok": True, "filhos_removidos": removidos}
