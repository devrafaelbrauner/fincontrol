"""Busca global: texto, período e/ou faixa de valor sobre gastos variáveis,
entradas, contas fixas, compromissos e lembretes — de qualquer tela, numa chamada só."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import MODO_DESKTOP
from ..db import get_db
from ..util import normalizar_busca, validar_data

router = APIRouter(prefix="/busca", tags=["busca"])


def _validar_data(rotulo: str, valor: str) -> None:
    """Mesma regra dos campos gravados (util.validar_data), com a mensagem
    apontando qual parâmetro veio torto. Aqui é 400 e não o 422 do schema porque
    são parâmetros de query, tratados à mão para poder nomear o rótulo."""
    try:
        validar_data(valor)
    except ValueError:
        raise HTTPException(400, f"'{rotulo}' deve ser uma data YYYY-MM-DD válida")

# Teto de linhas devolvidas (após juntar as fontes). A UI mostra os mais
# recentes; quem precisa de tudo refina o filtro.
LIMITE = 50


def _like(q: str) -> str:
    """Padrão LIKE normalizado, com curingas do usuário neutralizados.

    Normaliza ANTES de escapar: a normalização não toca em `\\`, `%` nem `_`
    (são ASCII sem acento), mas fazer na ordem inversa deixaria o escape à mercê
    dela. A coluna recebe o mesmo `norm()` no SQL — os dois lados têm de estar
    na mesma forma, senão a comparação continua sensível a acento.
    """
    escapado = normalizar_busca(q).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


@router.get("")
def buscar(
    q: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    valor_min: int | None = Query(None, ge=0),
    valor_max: int | None = Query(None, ge=0),
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    q = (q or "").strip() or None
    if not any((q, de, ate, valor_min is not None, valor_max is not None)):
        raise HTTPException(400, "Informe ao menos um critério: texto, período ou valor")
    for rotulo, valor in (("de", de), ("ate", ate)):
        if valor:
            _validar_data(rotulo, valor)

    def clausulas(col_texto: str, col_data: str, col_valor: str) -> tuple[str, list]:
        where, params = ["1=1"], []
        if q:
            where.append(f"norm({col_texto}) LIKE ? ESCAPE '\\'")
            params.append(_like(q))
        if de:
            where.append(f"{col_data} >= ?")
            params.append(de)
        if ate:
            where.append(f"{col_data} <= ?")
            params.append(ate)
        if valor_min is not None:
            where.append(f"{col_valor} >= ?")
            params.append(valor_min)
        if valor_max is not None:
            where.append(f"{col_valor} <= ?")
            params.append(valor_max)
        return " AND ".join(where), params

    itens = []

    w, p = clausulas("l.descricao", "l.data", "l.valor_cents")
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — {w} vem de clausulas(): colunas literais e "?"; os valores vão em p; `desdobrado = 0` (migration 022) tira o contêiner da lista — os filhos aparecem por valor próprio
    for r in db.execute(
        # `versao` sai junto para o POST /lote poder conferir edição otimista
        # (mesmo papel do If-Match nos PATCH: a tela lê, o lote devolve).
        # `pai_id`/`descricao do pai` alimentam o prefixo ↳ e o desfazer na tela.
        f"""SELECT l.id, l.descricao, l.valor_cents, l.data, l.categoria_id, l.forma_pagamento, l.versao,
                   l.pai_id, pp.descricao AS pai_descricao,
                   c.nome AS categoria
            FROM lancamentos_variaveis l
            LEFT JOIN categorias c ON c.id = l.categoria_id
            LEFT JOIN lancamentos_variaveis pp ON pp.id = l.pai_id
            WHERE l.desdobrado = 0 AND {w} ORDER BY l.data DESC, l.id DESC LIMIT ?""",
        (*p, LIMITE + 1),
    ):
        itens.append({"tipo": "variavel", **dict(r)})

    w, p = clausulas("e.descricao", "e.data", "e.valor_cents")
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — {w} vem de clausulas(): colunas literais e "?"; os valores vão em p
    for r in db.execute(
        f"""SELECT e.id, e.descricao, e.valor_cents, e.data, e.categoria_id, e.versao, c.nome AS categoria
            FROM entradas e LEFT JOIN categorias c ON c.id = e.categoria_id
            WHERE {w} ORDER BY e.data DESC, e.id DESC LIMIT ?""",
        (*p, LIMITE + 1),
    ):
        itens.append({"tipo": "entrada", **dict(r)})

    # Contas fixas: o "quando" de um lançamento é o vencimento (dia da conta na
    # competência), que não existe como coluna — é calculado NO SQL, igual ao
    # util.vencimento (dia clampado ao último do mês), para o corte por data
    # acontecer ANTES do LIMIT. Refinar depois do LIMIT descartaria matches
    # válidos que nem chegaram a sair do banco — e ainda mentiria no `truncado`.
    where_f, params_f = ["1=1"], []
    if q:
        where_f.append("norm(cf.nome) LIKE ? ESCAPE '\\'")
        params_f.append(_like(q))
    if valor_min is not None:
        where_f.append("l.valor_cents >= ?")
        params_f.append(valor_min)
    if valor_max is not None:
        where_f.append("l.valor_cents <= ?")
        params_f.append(valor_max)
    where_data, params_data = ["1=1"], []
    if de:
        where_data.append("data >= ?")
        params_data.append(de)
    if ate:
        where_data.append("data <= ?")
        params_data.append(ate)
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where_f/where_data são cláusulas fixas com "?"; os valores vão nos parâmetros
    for r in db.execute(
        f"""SELECT * FROM (
              SELECT l.id, cf.nome AS descricao, l.valor_cents, l.competencia,
                     l.data_pagamento, cf.categoria_id, c.nome AS categoria,
                     l.competencia || '-' || printf('%02d', MIN(cf.dia_vencimento,
                         CAST(strftime('%d', date(l.competencia || '-01', '+1 month', '-1 day')) AS INTEGER))) AS data
              FROM lancamentos_fixos l
              JOIN contas_fixas cf ON cf.id = l.conta_fixa_id
              LEFT JOIN categorias c ON c.id = cf.categoria_id
              WHERE {' AND '.join(where_f)}
            )
            WHERE {' AND '.join(where_data)}
            ORDER BY data DESC, id DESC LIMIT ?""",
        (*params_f, *params_data, LIMITE + 1),
    ):
        itens.append({
            "tipo": "fixa",
            "id": r["id"],
            "descricao": r["descricao"],
            "valor_cents": r["valor_cents"],
            "data": r["data"],
            "competencia": r["competencia"],
            "pago": r["data_pagamento"] is not None,
            "categoria_id": r["categoria_id"],
            "categoria": r["categoria"],
        })

    # Compromissos: o "quando" é a data limite, e o texto procurado cobre o nome
    # E o credor — quem lembra "devo alguma coisa ao João" não lembra do rótulo
    # que deu ao compromisso.
    where_c, params_c = ["1=1"], []
    if q:
        where_c.append("(norm(c.nome) LIKE ? ESCAPE '\\' OR norm(COALESCE(c.credor, '')) LIKE ? ESCAPE '\\')")
        params_c += [_like(q), _like(q)]
    if de:
        where_c.append("c.data_limite >= ?")
        params_c.append(de)
    if ate:
        where_c.append("c.data_limite <= ?")
        params_c.append(ate)
    # A faixa de valor casa com o que FALTA quitar, que é o número vivo do
    # compromisso — o total já pago não é mais uma quantia a procurar.
    having = []
    if valor_min is not None:
        having.append("falta_cents >= ?")
        params_c.append(valor_min)
    if valor_max is not None:
        having.append("falta_cents <= ?")
        params_c.append(valor_max)
    sql_having = f"HAVING {' AND '.join(having)}" if having else ""
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where_c/sql_having são cláusulas fixas com "?"; os valores vão em params_c
    for r in db.execute(
        f"""SELECT c.id, c.nome, c.credor, c.data_limite, c.valor_total_cents, cat.nome AS categoria,
                   c.categoria_id,
                   c.valor_total_cents - COALESCE(SUM(l.valor_cents), 0) AS falta_cents
            FROM compromissos c
            LEFT JOIN lancamentos_variaveis l ON l.compromisso_id = c.id
            LEFT JOIN categorias cat ON cat.id = c.categoria_id
            WHERE {' AND '.join(where_c)}
            GROUP BY c.id {sql_having}
            ORDER BY c.data_limite DESC, c.id DESC LIMIT ?""",
        (*params_c, LIMITE + 1),
    ):
        itens.append({
            "tipo": "compromisso",
            "id": r["id"],
            "descricao": r["nome"],
            "credor": r["credor"],
            "valor_cents": r["falta_cents"],
            "valor_total_cents": r["valor_total_cents"],
            "data": r["data_limite"],
            # Sem valor total não há como afirmar que quitou — e `None <= 0` seria
            # TypeError, derrubando a busca inteira por causa de um item.
            "quitado": r["falta_cents"] is not None and r["falta_cents"] <= 0,
            "categoria_id": r["categoria_id"],
            "categoria": r["categoria"],
        })

    # Lembretes não têm valor: qualquer faixa os exclui. No modo embutido não há
    # lembretes (ROTAS_SO_SERVIDOR), então a busca também não os mostra.
    if not MODO_DESKTOP and valor_min is None and valor_max is None:
        where_l, params_l = ["1=1"], []
        if q:
            where_l.append("(norm(titulo) LIKE ? ESCAPE '\\' OR norm(COALESCE(nota, '')) LIKE ? ESCAPE '\\')")
            params_l += [_like(q), _like(q)]
        if de:
            where_l.append("data >= ?")
            params_l.append(de)
        if ate:
            where_l.append("data <= ?")
            params_l.append(ate)
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where_l são cláusulas fixas com "?"; os valores vão em params_l
        for r in db.execute(
            f"""SELECT id, titulo, data, concluido_em FROM lembretes
                WHERE {' AND '.join(where_l)} ORDER BY data DESC, id DESC LIMIT ?""",
            (*params_l, LIMITE + 1),
        ):
            itens.append({
                "tipo": "lembrete",
                "id": r["id"],
                "descricao": r["titulo"],
                "valor_cents": None,
                "data": r["data"],
                "concluido": r["concluido_em"] is not None,
            })

    # A chave é uma tupla porque `data` pode ser None: compromisso sem prazo
    # (migration 014) ou lembrete sem data, e comparar None com None
    # — ou com uma string — levanta TypeError, derrubando a busca inteira.
    # O primeiro elemento agrupa (com reverse=True, `False` vem depois), então os
    # sem data caem no fim; o segundo ordena os datados entre si.
    itens.sort(key=lambda i: (i["data"] is not None, i["data"] or ""), reverse=True)
    truncado = len(itens) > LIMITE
    return {"itens": itens[:LIMITE], "truncado": truncado}
