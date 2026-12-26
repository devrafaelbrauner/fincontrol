"""Próximos vencimentos: contas fixas e compromissos em aberto, sem gravar nada."""

from datetime import date, timedelta

import pytest

from app.db import connect
from app.util import hoje
from app.vencimentos import proximos
from .conftest import limpar_movimento

HOJE = date(2026, 1, 5)


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()


def cria_conta(db, nome, dia, valor_cents=10000):
    cur = db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents) VALUES (?, ?, ?)",
        (nome, dia, valor_cents),
    )
    db.commit()
    return cur.lastrowid


def cria_lancamento(db, conta_id, competencia, valor_cents=10000, data_pagamento=None):
    db.execute(
        """INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento)
           VALUES (?, ?, ?, ?)""",
        (conta_id, competencia, valor_cents, data_pagamento),
    )
    db.commit()


def cria_compromisso(db, nome, data_limite, total_cents=None, pago_cents=0):
    cid = db.execute(
        "INSERT INTO compromissos (nome, valor_total_cents, data_limite) VALUES (?, ?, ?)",
        (nome, total_cents, data_limite),
    ).lastrowid
    if pago_cents:
        db.execute(
            """INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id)
               VALUES (?, ?, ?, ?)""",
            (nome, pago_cents, "2026-01-02", cid),
        )
    db.commit()
    return cid


def nomes(resposta):
    return [i["nome"] for i in resposta["itens"]]


def test_janela_inclui_hoje_e_o_ultimo_dia(db):
    cria_conta(db, "Hoje", dia=5)
    cria_conta(db, "Ultimo", dia=12)
    cria_conta(db, "Fora", dia=13)

    r = proximos(db, HOJE, 7)

    assert r["itens"] == [
        {"tipo": "fixa", "nome": "Hoje", "valor_cents": 10000,
         "vencimento": "2026-01-05", "status": "pendente"},
        {"tipo": "fixa", "nome": "Ultimo", "valor_cents": 10000,
         "vencimento": "2026-01-12", "status": "pendente"},
    ]


def test_virada_de_mes_sem_gravar(db):
    cria_conta(db, "Internet", dia=2)

    def contar():
        return db.execute("SELECT COUNT(*) FROM lancamentos_fixos").fetchone()[0]

    antes, escritas = contar(), db.total_changes
    r = proximos(db, date(2026, 1, 28), 7)

    assert [i["vencimento"] for i in r["itens"] if i["status"] == "pendente"] == ["2026-02-02"]
    assert contar() == antes
    assert db.total_changes == escritas


def test_janela_maxima_alcanca_dois_meses_a_frente(db):
    cria_conta(db, "Internet", dia=2)

    r = proximos(db, date(2026, 1, 31), 31)  # até 03/03

    assert [i["vencimento"] for i in r["itens"] if i["status"] == "pendente"] == [
        "2026-02-02", "2026-03-02",
    ]


def test_valor_editado_vale_mais_que_o_estimado(db):
    conta = cria_conta(db, "Luz", dia=10, valor_cents=10000)
    cria_lancamento(db, conta, "2026-01", valor_cents=12345)

    r = proximos(db, HOJE, 7)

    assert [i["valor_cents"] for i in r["itens"]] == [12345]
    assert r["falta_pagar_mes_cents"] == 12345


def test_paga_nao_aparece(db):
    conta = cria_conta(db, "Paga", dia=10)
    cria_lancamento(db, conta, "2026-01", data_pagamento="2026-01-03")
    cria_compromisso(db, "Quitado", "2026-01-10", total_cents=5000, pago_cents=5000)

    assert proximos(db, HOJE, 7) == {"itens": [], "falta_pagar_mes_cents": 0}


def test_atraso_do_mes_anterior(db):
    antiga = cria_conta(db, "Antiga", dia=20)
    cria_lancamento(db, antiga, "2025-12")
    cria_conta(db, "Nova", dia=20)

    r = proximos(db, HOJE, 7)

    assert r["itens"] == [
        {"tipo": "fixa", "nome": "Antiga", "valor_cents": 10000,
         "vencimento": "2025-12-20", "status": "atrasado"},
    ]


def test_atraso_com_mais_de_60_dias_fica_fora(db):
    hoje_ = date(2026, 1, 31)
    conta = cria_conta(db, "Velha", dia=1)
    cria_lancamento(db, conta, "2025-12")  # 61 dias atrás
    cria_lancamento(db, conta, "2026-01", data_pagamento="2026-01-01")
    cria_compromisso(db, "Dentro", (hoje_ - timedelta(days=60)).isoformat(), total_cents=100)
    cria_compromisso(db, "Fora", (hoje_ - timedelta(days=61)).isoformat(), total_cents=100)

    r = proximos(db, hoje_, 0)

    assert nomes(r) == ["Dentro"]


def test_compromisso_parcial_mostra_o_que_falta(db):
    cria_compromisso(db, "IPVA", "2026-01-10", total_cents=120000, pago_cents=40000)

    r = proximos(db, HOJE, 7)

    assert r["itens"] == [
        {"tipo": "compromisso", "nome": "IPVA", "valor_cents": 80000,
         "vencimento": "2026-01-10", "status": "pendente"},
    ]
    assert r["falta_pagar_mes_cents"] == 80000


def test_compromisso_sem_valor(db):
    cria_compromisso(db, "Dentista", "2026-01-10")
    cria_conta(db, "Luz", dia=10, valor_cents=7000)

    r = proximos(db, HOJE, 7)

    assert [(i["nome"], i["valor_cents"]) for i in r["itens"]] == [("Dentista", None), ("Luz", 7000)]
    assert r["falta_pagar_mes_cents"] == 7000


def test_falta_pagar_conta_o_mes_inteiro(db):
    cria_conta(db, "Cartao", dia=25, valor_cents=30000)
    cria_compromisso(db, "Atrasado", "2026-01-02", total_cents=500)
    cria_compromisso(db, "Fevereiro", "2026-02-01", total_cents=900)

    r = proximos(db, HOJE, 7)

    assert nomes(r) == ["Atrasado"]
    assert r["falta_pagar_mes_cents"] == 30500


def test_ordem(db):
    cria_conta(db, "Zelador", dia=8)
    cria_compromisso(db, "Aluguel", "2026-01-08", total_cents=100)
    cria_conta(db, "Mercado", dia=6)

    assert nomes(proximos(db, HOJE, 7)) == ["Mercado", "Aluguel", "Zelador"]


def test_rota_valida_dias(db, autenticado):
    assert autenticado.get("/api/vencimentos?dias=32").status_code == 422
    assert autenticado.get("/api/vencimentos?dias=-1").status_code == 422

    cria_compromisso(db, "No limite", (hoje() + timedelta(days=7)).isoformat(), total_cents=100)
    cria_compromisso(db, "Depois", (hoje() + timedelta(days=8)).isoformat(), total_cents=100)
    padrao = autenticado.get("/api/vencimentos")

    assert padrao.status_code == 200, padrao.text
    assert nomes(padrao.json()) == ["No limite"]
    assert padrao.json() == autenticado.get("/api/vencimentos?dias=7").json()
