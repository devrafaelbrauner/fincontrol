"""routers/dashboard.py: o saldo do mês e a lista do que ainda falta pagar.

Invariante: o saldo do mês é entradas menos fixas menos variáveis, e o dashboard
nunca lê o mês de outro teste. Por isso tudo aqui usa competências remotas
(2020-01, 2099-01): nada depende do mês real, e o `status` dos vencimentos
(que vem do relógio) fica determinístico (2020 já passou, 2099 não chegou).

O arranjo é SQL direto com parâmetros `?` e inteiros sem underscore: o SQLite
3.45 da máquina rejeita literais como 25_000 dentro de string SQL.
"""

import pytest

from app.db import connect

from .conftest import limpar_movimento

COMP = "2020-01"
FUTURA = "2099-01"


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


def dashboard(autenticado, comp: str) -> dict:
    r = autenticado.get(f"/api/dashboard/{comp}")
    assert r.status_code == 200, r.text
    return r.json()


def entrada(db, data: str, valor: int, descricao: str = "Salário") -> None:
    db.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES (?, ?, ?)", (descricao, valor, data))
    db.commit()


def variavel(db, data: str, valor: int, descricao: str = "Mercado", desdobrado: int = 0,
             compromisso_id: int | None = None) -> None:
    db.execute(
        "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, desdobrado, compromisso_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (descricao, valor, data, desdobrado, compromisso_id),
    )
    db.commit()


def conta_fixa(db, nome: str, valor: int, dia: int = 10) -> int:
    cur = db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents) VALUES (?, ?, ?)",
        (nome, dia, valor),
    )
    db.commit()
    return cur.lastrowid


def compromisso(db, nome: str, total: int | None, limite: str | None, credor: str | None = None,
                ativo: int = 1) -> int:
    cur = db.execute(
        "INSERT INTO compromissos (nome, credor, valor_total_cents, data_limite, ativo) VALUES (?, ?, ?, ?, ?)",
        (nome, credor, total, limite, ativo),
    )
    db.commit()
    return cur.lastrowid


# --- Task 1: autenticação, validação, totais -------------------------------


def test_dashboard_exige_login(cliente):
    r = cliente.get(f"/api/dashboard/{COMP}")
    assert r.status_code == 401
    assert r.json() == {"detail": "Não autenticado"}


@pytest.mark.parametrize("comp", ["2026-13", "2026-8"])
def test_competencia_invalida_e_400_com_a_mensagem(autenticado, comp):
    r = autenticado.get(f"/api/dashboard/{comp}")
    assert r.status_code == 400
    assert "Competência deve estar no formato YYYY-MM" in r.json()["detail"]


def test_mes_sem_movimento_devolve_zeros_e_lista_vazia(autenticado, db):
    d = dashboard(autenticado, COMP)
    assert d["competencia"] == COMP
    assert d["entradas_cents"] == 0
    assert d["fixas_cents"] == 0
    assert d["variaveis_cents"] == 0
    assert d["saldo_cents"] == 0
    assert d["proximos_vencimentos"] == []


def test_o_saldo_e_entradas_menos_fixas_menos_variaveis(autenticado, db):
    entrada(db, f"{COMP}-05", 500000)
    conta_fixa(db, "Aluguel", 100000)
    variavel(db, f"{COMP}-12", 150000)

    d = dashboard(autenticado, COMP)

    assert d["entradas_cents"] == 500000
    assert d["fixas_cents"] == 100000
    assert d["variaveis_cents"] == 150000
    assert d["saldo_cents"] == 250000


def test_lancamento_desdobrado_nao_entra_em_variaveis_cents(autenticado, db):
    variavel(db, f"{COMP}-03", 80000, "Fatura desdobrada", desdobrado=1)
    variavel(db, f"{COMP}-04", 20000, "Padaria")

    d = dashboard(autenticado, COMP)

    assert d["variaveis_cents"] == 20000
    assert d["saldo_cents"] == -20000


def test_gerar_o_dashboard_duas_vezes_nao_duplica_os_lancamentos_fixos(autenticado, db):
    conta_fixa(db, "Internet", 12000)

    primeira = dashboard(autenticado, COMP)
    segunda = dashboard(autenticado, COMP)

    assert primeira["fixas_cents"] == segunda["fixas_cents"] == 12000
    contagem = db.execute("SELECT COUNT(*) AS n FROM lancamentos_fixos WHERE competencia = ?", (COMP,)).fetchone()["n"]
    assert contagem == 1


def test_movimento_de_outro_mes_nao_vaza(autenticado, db):
    entrada(db, "2020-02-10", 99000)
    variavel(db, "2019-12-31", 5000)

    d = dashboard(autenticado, COMP)

    assert d["entradas_cents"] == 0
    assert d["variaveis_cents"] == 0
    assert dashboard(autenticado, "2020-02")["entradas_cents"] == 99000


# --- Task 2: próximos vencimentos ------------------------------------------


def test_conta_fixa_paga_nao_e_proximo_vencimento_mas_conta_em_fixas_cents(autenticado, db):
    paga = conta_fixa(db, "Luz", 20000, dia=5)
    conta_fixa(db, "Água", 8000, dia=7)
    db.execute(
        "INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento) VALUES (?, ?, ?, ?)",
        (paga, COMP, 20000, f"{COMP}-05"),
    )
    db.commit()

    d = dashboard(autenticado, COMP)

    assert d["fixas_cents"] == 28000
    assert [(p["tipo"], p["nome"]) for p in d["proximos_vencimentos"]] == [("fixa", "Água")]
    assert d["proximos_vencimentos"][0]["valor_cents"] == 8000
    assert d["proximos_vencimentos"][0]["vencimento"] == f"{COMP}-07"


def test_status_do_vencimento_vem_do_relogio(autenticado, db):
    conta_fixa(db, "Condomínio", 30000, dia=10)

    assert dashboard(autenticado, COMP)["proximos_vencimentos"][0]["status"] == "atrasado"
    assert dashboard(autenticado, FUTURA)["proximos_vencimentos"][0]["status"] == "pendente"


def test_compromisso_com_pagamento_parcial_mostra_o_que_falta_nao_o_total(autenticado, db):
    cid = compromisso(db, "IPVA", 100000, f"{COMP}-20", credor="Detran")
    variavel(db, f"{COMP}-02", 30000, "Parcela IPVA", compromisso_id=cid)

    prox = dashboard(autenticado, COMP)["proximos_vencimentos"]

    assert len(prox) == 1
    assert prox[0]["tipo"] == "compromisso"
    assert prox[0]["nome"] == "IPVA (Detran)"
    assert prox[0]["valor_cents"] == 70000
    assert prox[0]["vencimento"] == f"{COMP}-20"
    assert prox[0]["id"] == cid


def test_compromisso_quitado_some(autenticado, db):
    cid = compromisso(db, "Dívida", 50000, f"{COMP}-20")
    variavel(db, f"{COMP}-02", 20000, "Pagamento 1", compromisso_id=cid)
    variavel(db, f"{COMP}-03", 30000, "Pagamento 2", compromisso_id=cid)

    assert dashboard(autenticado, COMP)["proximos_vencimentos"] == []


def test_compromisso_sem_valor_aparece_com_valor_cents_nulo(autenticado, db):
    compromisso(db, "Conserto do carro", None, f"{COMP}-15")

    prox = dashboard(autenticado, COMP)["proximos_vencimentos"]

    assert [p["nome"] for p in prox] == ["Conserto do carro"]
    assert prox[0]["valor_cents"] is None


def test_compromisso_sem_data_limite_fica_de_fora(autenticado, db):
    compromisso(db, "Sem prazo", 40000, None)

    assert dashboard(autenticado, COMP)["proximos_vencimentos"] == []
    assert dashboard(autenticado, FUTURA)["proximos_vencimentos"] == []


def test_compromisso_inativo_nao_aparece(autenticado, db):
    compromisso(db, "Arquivado", 40000, f"{COMP}-15", ativo=0)

    assert dashboard(autenticado, COMP)["proximos_vencimentos"] == []


def test_compromisso_de_outro_mes_nao_aparece(autenticado, db):
    compromisso(db, "Mês seguinte", 40000, "2020-02-15")

    assert dashboard(autenticado, COMP)["proximos_vencimentos"] == []


def test_a_lista_vem_ordenada_por_vencimento_e_depois_por_nome(autenticado, db):
    conta_fixa(db, "Zeta fixa", 1000, dia=20)
    compromisso(db, "Beta", 2000, f"{COMP}-20")
    compromisso(db, "Alfa", 2000, f"{COMP}-20")
    compromisso(db, "Cedo", 3000, f"{COMP}-02")
    compromisso(db, "Tarde", 3000, f"{COMP}-28")

    prox = dashboard(autenticado, COMP)["proximos_vencimentos"]
    chaves = [(p["vencimento"], p["nome"]) for p in prox]

    assert len(chaves) == 5
    assert chaves == sorted(chaves)
    assert [n for _, n in chaves] == ["Cedo", "Alfa", "Beta", "Zeta fixa", "Tarde"]
