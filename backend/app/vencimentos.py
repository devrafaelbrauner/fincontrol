"""Próximos vencimentos: o que está em aberto em contas fixas e compromissos.

**Só lê.** A projeção é a de `lembretes.pendencias`: os vencimentos saem de
`contas_fixas`, e `lancamentos_fixos` só diz o que foi pago ou teve o valor
editado. Gerar os lançamentos à frente congelaria o valor estimado do dia.
"""

import sqlite3
from datetime import date, datetime, timedelta, timezone

from .lembretes import DIAS_ATRASO_MAX
from .util import TZ, competencia_de, somar_meses, vencimento


def _dia_da_criacao(criado_em: str) -> date:
    """`criado_em` é CURRENT_TIMESTAMP (UTC); o dia vale no fuso de `hoje()`."""
    return datetime.fromisoformat(criado_em).replace(tzinfo=timezone.utc).astimezone(TZ).date()


def _fixas(db: sqlite3.Connection, hoje_: date, ate: date):
    atual = competencia_de(hoje_)
    comps = [somar_meses(atual, -1), atual]
    while comps[-1] < competencia_de(ate):
        comps.append(somar_meses(comps[-1], 1))

    lancamentos = {
        (r["conta_fixa_id"], r["competencia"]): r
        for r in db.execute(
            """SELECT conta_fixa_id, competencia, valor_cents, data_pagamento
               FROM lancamentos_fixos WHERE competencia >= ?""",
            (comps[0],),
        )
    }
    for c in db.execute(
        """SELECT id, nome, valor_estimado_cents, dia_vencimento, criado_em
           FROM contas_fixas WHERE ativa = 1"""
    ):
        criada = _dia_da_criacao(c["criado_em"])
        for comp in comps:
            lanc = lancamentos.get((c["id"], comp))
            if lanc and lanc["data_pagamento"]:
                continue
            venc = date.fromisoformat(vencimento(comp, c["dia_vencimento"]))
            # Mês já fechado só conta se o app chegou a gerá-lo e a conta já
            # existia no vencimento: abrir um mês passado gera lançamentos até
            # de conta recém-cadastrada, que não nasce em atraso.
            if comp < atual and (lanc is None or venc < criada):
                continue
            valor = lanc["valor_cents"] if lanc else c["valor_estimado_cents"]
            yield "fixa", c["nome"], valor, venc


def _compromissos(db: sqlite3.Connection):
    linhas = db.execute(
        """SELECT c.nome, c.valor_total_cents, c.data_limite,
                  COALESCE(SUM(l.valor_cents), 0) AS pago_cents
           FROM compromissos c
           LEFT JOIN lancamentos_variaveis l ON l.compromisso_id = c.id
           WHERE c.ativo = 1 AND c.data_limite IS NOT NULL GROUP BY c.id"""
    )
    for c in linhas:
        # Sem total não dá para afirmar que quitou: segue em aberto, sem valor.
        falta = None if c["valor_total_cents"] is None else c["valor_total_cents"] - c["pago_cents"]
        if falta is not None and falta <= 0:
            continue
        try:
            venc = date.fromisoformat(c["data_limite"])
        except ValueError:
            continue  # data corrompida não derruba a consulta inteira
        yield "compromisso", c["nome"], falta, venc


def proximos(db: sqlite3.Connection, hoje_: date, dias: int) -> dict:
    """Itens em aberto até `hoje_ + dias` (atrasados de até DIAS_ATRASO_MAX
    inclusive) e quanto falta pagar do que vence no mês de `hoje_`."""
    ate = hoje_ + timedelta(days=dias)
    desde = hoje_ - timedelta(days=DIAS_ATRASO_MAX)
    itens = []
    falta_pagar_mes = 0
    for tipo, nome, valor, venc in (*_fixas(db, hoje_, ate), *_compromissos(db)):
        if competencia_de(venc) == competencia_de(hoje_):
            falta_pagar_mes += valor or 0
        if desde <= venc <= ate:
            itens.append({
                "tipo": tipo,
                "nome": nome,
                "valor_cents": valor,
                "vencimento": venc.isoformat(),
                "status": "atrasado" if venc < hoje_ else "pendente",
            })
    itens.sort(key=lambda i: (i["vencimento"], i["nome"]))
    return {"itens": itens, "falta_pagar_mes_cents": falta_pagar_mes}
