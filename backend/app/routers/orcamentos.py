"""Orçamentos: limite mensal de gasto variável por categoria.

O gasto comparado ao limite é SÓ o variável — conta fixa é previsível por
natureza e entraria no orçamento como um "estouro" que não informa nada.
Os avisos push (chegando no limite aos 80%, estouro aos 100%) saem pelo job
diário (lembretes.py), com a mesma garantia de não repetição dos outros
lembretes — e contando só o que já saiu, ao contrário da barra na tela.

Com `rollover` ligado na categoria, o push continua comparando gasto contra o
LIMITE: herdar sobra muda quanto a tela diz que "pode gastar", não o momento
em que o dinheiro extra de meses antigos vale um alarme.
"""

import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db
from ..util import competencia_de, conferir_versao, hoje, validar_competencia

router = APIRouter(prefix="/orcamentos", tags=["orcamentos"])


class OrcamentoIn(BaseModel):
    limite_cents: int = Field(gt=0)
    # None = "não mexi no rollover" (PUT antigo, de antes da flag, continua
    # valendo); True/False liga e desliga a herança de sobra.
    rollover: bool | None = None


def gastos_do_mes(
    db: sqlite3.Connection, competencia: str, ate: str | None = None
) -> dict[int, int]:
    """Gasto variável por categoria na competência (só categorias com orçamento).

    `ate` corta no dia, e os dois consumidores querem coisas diferentes:

    - A **listagem** (barra na tela) não passa nada: a pergunta ali é quanto do
      limite já está comprometido, e uma parcela que vence dia 20 compromete o
      mês desde que a compra foi feita. Contar o mês inteiro é o certo.
    - O **job de push** passa hoje. Compra em N× é materializada com a data do
      mês de cada parcela, então sem o corte o job anunciaria "orçamento
      estourado" no dia 5 por dinheiro que só sai no dia 20 — falso alarme
      sobre algo que o usuário não pode mais evitar de qualquer forma.
    """
    where, params = "substr(l.data, 1, 7) = ?", [competencia]
    if ate:
        where += " AND l.data <= ?"
        params.append(ate)
    # `desdobrado = 0` (migration 022): o pai virou contêiner e o valor que ele
    # guardava mora agora nos filhos — contar os dois dobraria o gasto da
    # régua, e orçamento é justamente onde dobro é dinheiro falso na tela.
    return {
        r["categoria_id"]: r["t"]
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where são cláusulas fixas com "?"; competência e data vão em params
        for r in db.execute(
            f"""SELECT l.categoria_id, SUM(l.valor_cents) t
               FROM lancamentos_variaveis l
               JOIN orcamentos o ON o.categoria_id = l.categoria_id
               WHERE l.desdobrado = 0 AND {where}
               GROUP BY l.categoria_id""",
            params,
        )
    }


def _indice_mes(competencia: str) -> int:
    """'AAAA-MM' vira contagem corrida de meses — para subtrair distâncias."""
    return int(competencia[:4]) * 12 + int(competencia[5:7]) - 1


def sobras_acumuladas(db: sqlite3.Connection, competencia: str) -> dict[int, int]:
    """Sobra herdada dos meses ANTERIORES, por categoria com rollover=1.

    Regra (estilo Actual Budget, adaptado ao nosso "um limite por categoria,
    válido todo mês", que não tem orçamento por mês — só o `criado_em` diz
    quando a categoria passou a ter limite):

    - Conta os meses de `substr(criado_em,1,7)` (o mês em que o orçamento
      nasceu CONTA, porque nele o limite já existia) até o mês anterior à
      competência. Mês antes do orçamento não conta: não havia limite para
      sobrar. Mês com orçamento e gasto zero conta a sobra inteira (o limite).
    - Sobra do mês = limite_cents − gasto real do mês. O gasto usa EXATAMENTE
      a mesma contagem da listagem: `lancamentos_variaveis` agrupadas pelo
      prefixo 'AAAA-MM' da data, mês cheio (o job de push corta em hoje; a
      régua na tela, não — e é a régua da tela que o rollover prolonga).
    - Sobra negativa É carregada e o disponível pode ficar abaixo de zero:
      mês que estourou cria buraco no mês seguinte, e clampar em zero
      esconderia justamente o número que precisa ser visto.

    O `limite_cents` usado é o ATUAL em todos os meses históricos — o banco
    não guarda o limite que vigorava em cada mês, e reinventar histórico por
    fora da migration seria inventar dado.
    """
    rows = db.execute(
        "SELECT categoria_id, limite_cents, substr(criado_em, 1, 7) AS desde "
        "FROM orcamentos WHERE rollover = 1"
    ).fetchall()
    if not rows:
        return {}
    idx_comp = _indice_mes(competencia)
    sobras: dict[int, int] = {}
    for r in rows:
        idx_desde = _indice_mes(r["desde"])
        meses = max(idx_comp - idx_desde, 0)  # [desde, competência), em meses
        if meses == 0:
            sobras[r["categoria_id"]] = 0
            continue
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — cláusulas fixas com "?"
        gasto = db.execute(
            """SELECT COALESCE(SUM(l.valor_cents), 0) t
               FROM lancamentos_variaveis l
               JOIN orcamentos o ON o.categoria_id = l.categoria_id
               WHERE l.desdobrado = 0
                 AND l.categoria_id = ?
                 AND substr(l.data, 1, 7) >= ?
                 AND substr(l.data, 1, 7) < ?""",
            (r["categoria_id"], r["desde"], competencia),
        ).fetchone()
        sobras[r["categoria_id"]] = meses * r["limite_cents"] - gasto["t"]
    return sobras


@router.get("")
def listar(competencia: str | None = None, db: sqlite3.Connection = Depends(get_db, scope="function")):
    competencia = competencia or competencia_de(hoje())
    try:
        validar_competencia(competencia)
    except ValueError as e:
        raise HTTPException(400, str(e))
    gastos = gastos_do_mes(db, competencia)
    sobras = sobras_acumuladas(db, competencia)
    return [
        {
            "categoria_id": r["categoria_id"],
            "nome": r["nome"],
            "cor": r["cor"],
            "limite_cents": r["limite_cents"],
            "gasto_cents": gastos.get(r["categoria_id"], 0),
            "versao": r["versao"],
            "rollover": r["rollover"],
            "sobra_anterior_cents": sobras.get(r["categoria_id"], 0),
            # Sem rollover o disponível é o próprio limite: o campo existe em
            # toda linha para a tela ler só `disponivel_cents` e acertar.
            "disponivel_cents": r["limite_cents"] + sobras.get(r["categoria_id"], 0),
        }
        # Categoria desativada continua aparecendo enquanto tiver orçamento:
        # sumir da lista esconderia um limite ainda ativo no job de push.
        for r in db.execute(
            """SELECT o.categoria_id, o.limite_cents, o.versao, o.rollover, c.nome, c.cor
               FROM orcamentos o JOIN categorias c ON c.id = o.categoria_id
               ORDER BY c.nome"""
        )
    ]


@router.put("/{categoria_id}")
def definir(categoria_id: int, body: OrcamentoIn, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    cat = db.execute("SELECT tipo FROM categorias WHERE id = ?", (categoria_id,)).fetchone()
    if not cat:
        raise HTTPException(404, "Categoria não encontrada")
    if cat["tipo"] != "variavel":
        raise HTTPException(400, "Orçamento é só para categorias de gasto variável")
    conferir_versao(db, "orcamentos", categoria_id, if_match, coluna_id="categoria_id")
    if body.rollover is None:
        # PUT sem o campo (cliente antigo, ou edição só do limite): o upsert
        # não toca em `rollover` — ligar/desligar herança é decisão explícita.
        db.execute(
            """INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, ?)
               ON CONFLICT(categoria_id) DO UPDATE SET
                 limite_cents = excluded.limite_cents, atualizado_em = CURRENT_TIMESTAMP,
                 versao = orcamentos.versao + 1""",
            (categoria_id, body.limite_cents),
        )
    else:
        db.execute(
            """INSERT INTO orcamentos (categoria_id, limite_cents, rollover) VALUES (?, ?, ?)
               ON CONFLICT(categoria_id) DO UPDATE SET
                 limite_cents = excluded.limite_cents, rollover = excluded.rollover,
                 atualizado_em = CURRENT_TIMESTAMP,
                 versao = orcamentos.versao + 1""",
            (categoria_id, body.limite_cents, int(body.rollover)),
        )
    return {"ok": True}


@router.delete("/{categoria_id}")
def remover(categoria_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "orcamentos", categoria_id, if_match, coluna_id="categoria_id")
    cur = db.execute("DELETE FROM orcamentos WHERE categoria_id = ?", (categoria_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "Esta categoria não tem orçamento")
    return {"ok": True}
