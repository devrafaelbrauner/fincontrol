"""Próximos vencimentos: o que está em aberto em contas fixas e compromissos.

**Só lê.** A projeção é a de `lembretes.pendencias`: os vencimentos saem de
`contas_fixas`, e `lancamentos_fixos` só diz o que foi pago ou teve o valor
editado. Gerar os lançamentos à frente congelaria o valor estimado do dia.
"""

import sqlite3
from datetime import date, datetime, timedelta, timezone

from .lembretes import DIAS_ATRASO_MAX
from .util import TZ, competencia_de, somar_meses, vencimento


def dia_da_criacao(criado_em: str) -> date:
    """`criado_em` é CURRENT_TIMESTAMP (UTC); o dia vale no fuso de `hoje()`."""
    return datetime.fromisoformat(criado_em).replace(tzinfo=timezone.utc).astimezone(TZ).date()


def competencia_listada(comp: str, atual: str, venc: date, criada: date, tem_lancamento: bool) -> bool:
    """Uma conta fixa ainda não paga aparece nos vencimentos nesta competência?

    Mês já fechado só conta se o app chegou a gerá-lo e a conta já existia no vencimento: abrir um
    mês passado gera lançamentos até de conta recém-cadastrada, que não nasce em atraso. É a regra
    de `_fixas` (o que a leitura lista) e de quem paga: o pagamento nunca vai além do que a leitura mostra."""
    return not (comp < atual and (not tem_lancamento or venc < criada))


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
        """SELECT id, nome, valor_estimado_cents, dia_vencimento, criado_em, lembrete_dias_antes
           FROM contas_fixas WHERE ativa = 1"""
    ):
        criada = dia_da_criacao(c["criado_em"])
        for comp in comps:
            lanc = lancamentos.get((c["id"], comp))
            if lanc and lanc["data_pagamento"]:
                continue
            venc = date.fromisoformat(vencimento(comp, c["dia_vencimento"]))
            if not competencia_listada(comp, atual, venc, criada, lanc is not None):
                continue
            valor = lanc["valor_cents"] if lanc else c["valor_estimado_cents"]
            yield {
                "tipo": "fixa", "nome": c["nome"], "valor": valor, "venc": venc,
                "conta_fixa_id": c["id"], "competencia": comp, "lembrete_dias_antes": c["lembrete_dias_antes"],
            }


def _compromissos(db: sqlite3.Connection):
    linhas = db.execute(
        """SELECT c.id, c.nome, c.credor, c.valor_total_cents, c.data_limite, c.lembrete_dias_antes,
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
        yield {
            "tipo": "compromisso", "nome": c["nome"], "valor": falta, "venc": venc,
            "compromisso_id": c["id"], "credor": c["credor"], "valor_total_cents": c["valor_total_cents"],
            "lembrete_dias_antes": c["lembrete_dias_antes"], "parcial": c["pago_cents"] > 0,
        }


def _filtrar(db: sqlite3.Connection, hoje_: date, dias: int, atraso_dias: int) -> tuple[list[dict], int]:
    """Projeções dentro da janela e quanto falta pagar do que vence no mês de `hoje_`.

    O total do mês independe da janela: conta o mês inteiro, inclusive o que já passou dela."""
    ate = hoje_ + timedelta(days=dias)
    desde = hoje_ - timedelta(days=atraso_dias)
    itens = []
    falta_pagar_mes = 0
    for p in (*_fixas(db, hoje_, ate), *_compromissos(db)):
        if competencia_de(p["venc"]) == competencia_de(hoje_):
            falta_pagar_mes += p["valor"] or 0
        if desde <= p["venc"] <= ate:
            itens.append(p)
    return itens, falta_pagar_mes


def proximos(db: sqlite3.Connection, hoje_: date, dias: int) -> dict:
    """Itens em aberto até `hoje_ + dias` (atrasados de até DIAS_ATRASO_MAX
    inclusive) e quanto falta pagar do que vence no mês de `hoje_`."""
    projetados, falta_pagar_mes = _filtrar(db, hoje_, dias, DIAS_ATRASO_MAX)
    itens = [
        {
            "tipo": p["tipo"],
            "nome": p["nome"],
            "valor_cents": p["valor"],
            "vencimento": p["venc"].isoformat(),
            "status": "atrasado" if p["venc"] < hoje_ else "pendente",
        }
        for p in projetados
    ]
    itens.sort(key=lambda i: (i["vencimento"], i["nome"]))
    return {"itens": itens, "falta_pagar_mes_cents": falta_pagar_mes}


def proximos_detalhados(db: sqlite3.Connection, hoje_: date, dias: int, atraso_dias: int = DIAS_ATRASO_MAX) -> dict:
    """Os mesmos itens de `proximos`, com o que a integração precisa para agir sobre eles.

    `id` é estável: `fixa:<conta_fixa_id>:<AAAA-MM>` não muda quando o app gera o
    lançamento do mês, e `compromisso:<id>` é a chave da linha. Só lê."""
    projetados, falta_pagar_mes = _filtrar(db, hoje_, dias, atraso_dias)
    itens = []
    for p in projetados:
        fixa = p["tipo"] == "fixa"
        itens.append({
            "id": f"fixa:{p['conta_fixa_id']}:{p['competencia']}" if fixa else f"compromisso:{p['compromisso_id']}",
            "tipo": p["tipo"],
            "nome": p["nome"],
            "credor": None if fixa else p["credor"],
            "valor_cents": p["valor"],
            "valor_total_cents": None if fixa else p["valor_total_cents"],
            "vencimento": p["venc"].isoformat(),
            "status": "atrasado" if p["venc"] < hoje_ else "pendente",
            "lembrete_dias_antes": p["lembrete_dias_antes"],
            "parcial": False if fixa else p["parcial"],
        })
    itens.sort(key=lambda i: (i["vencimento"], i["nome"]))
    return {"itens": itens, "falta_pagar_mes_cents": falta_pagar_mes}
