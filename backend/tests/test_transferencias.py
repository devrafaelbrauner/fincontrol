"""Transferências entre contas (migration 022).

O que este arquivo protege:

* a transferência NÃO é despesa nem receita: nenhuma listagem de variáveis,
  dashboard ou busca vê o dinheiro mover — ela existe numa tabela própria;
* as pontas: origem == destino é 422 (legível, antes do CHECK), conta
  inexistente é 400, conta arquivada é 422 — as três antes de qualquer escrita;
* quitação: transferência com destino em cartão aparece em `fatura.pagamentos`
  na janela da fatura e NÃO toca o `subtotal_cents` (só compras);
* filtro `?conta_id=` acha a linha pelos dois lados (origem OU destino);
* If-Match vencido no PATCH dá 409 com a versão atual (padrão 013/018);
* a FK sem ON DELETE: excluir conta com transferências dá 409, não apaga em
  silêncio o histórico do outro lado.
"""

import pytest
from app.db import connect

from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()


def criar_conta(autenticado, banco, nome, **extra):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": banco, "nome": nome, **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def transf(autenticado, valor, data, origem, destino, **extra):
    r = autenticado.post("/api/transferencias", json={
        "data": data, "valor_cents": valor,
        "conta_origem_id": origem, "conta_destino_id": destino, **extra,
    })
    return r


def comp_atual() -> str:
    from datetime import date
    return date.today().strftime("%Y-%m")


# ---------- CRUD ----------

def test_crud_lista_edita_exclui(db, autenticado):
    origem = criar_conta(autenticado, "Nubank", "Corrente")
    destino = criar_conta(autenticado, "Itaú", "Poupança")
    r = transf(autenticado, 25_000, "2026-11-03", origem, destino, descricao="reserva")
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    itens = autenticado.get("/api/transferencias").json()["itens"]
    assert len(itens) == 1
    linha = itens[0]
    # os dois nomes vêm prontos: a listagem não pode vir com id órfão na tela
    assert linha["origem_nome"] == "Nubank — Corrente"
    assert linha["destino_nome"] == "Itaú — Poupança"
    assert linha["descricao"] == "reserva" and linha["versao"] == 1

    r = autenticado.patch(f"/api/transferencias/{tid}", json={"valor_cents": 30_000},
                          headers={"If-Match": "1"})
    assert r.status_code == 200, r.text
    linha = autenticado.get("/api/transferencias").json()["itens"][0]
    assert linha["valor_cents"] == 30_000 and linha["versao"] == 2

    assert autenticado.delete(f"/api/transferencias/{tid}",
                              headers={"If-Match": "2"}).status_code == 200
    assert autenticado.get("/api/transferencias").json()["itens"] == []


def test_origem_igual_destino_e_422(db, autenticado):
    conta = criar_conta(autenticado, "Nubank", "Única")
    r = transf(autenticado, 1_000, "2026-11-03", conta, conta)
    assert r.status_code == 422
    assert "mesma conta" in r.json()["detail"].lower()


def test_valor_zero_ou_negativo_e_422(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    assert transf(autenticado, 0, "2026-11-03", a, b).status_code == 422
    assert transf(autenticado, -100, "2026-11-03", a, b).status_code == 422


def test_conta_inexistente_e_400_e_arquivada_e_422(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    r = transf(autenticado, 1_000, "2026-11-03", a, 999_999)
    assert r.status_code == 400 and "destino" in r.json()["detail"]

    arq = criar_conta(autenticado, "Santander", "Arquivada")
    autenticado.patch(f"/api/contas-bancarias/{arq}", json={"ativa": False})
    r = transf(autenticado, 1_000, "2026-11-03", a, arq)
    assert r.status_code == 422 and "arquivada" in r.json()["detail"]
    # origem arquivada: mesma recusa, o outro lado da mesa
    r = transf(autenticado, 1_000, "2026-11-03", arq, a)
    assert r.status_code == 422


def test_destino_cartao_aceita_qualquer_origem_sem_regras_de_compra(db, autenticado):
    """Quitação não é compra: a regra cartão × forma NÃO se aplica ao destino."""
    corrente = criar_conta(autenticado, "Nubank", "Corrente")
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    assert transf(autenticado, 80_000, "2026-11-05", corrente, cartao).status_code == 201


# ---------- não é despesa nem receita ----------

def test_transferencia_nao_aparece_em_despesa_receita_busca(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    transf(autenticado, 50_000, "2026-11-04", a, b, descricao="aluguel dividido")

    assert autenticado.get("/api/variaveis?de=2026-11-01&ate=2026-11-30").json()["total_cents"] == 0
    d = autenticado.get("/api/dashboard/2026-11").json()
    assert d["variaveis_cents"] == 0 and d["entradas_cents"] == 0 and d["saldo_cents"] == 0
    # nem um centavo da movimentação vira gasto na reconciliação
    r = autenticado.get("/api/contas-bancarias/reconciliacao/2026-11").json()
    assert r["detalhe"]["variaveis_cents"] == 0
    # busca de texto não devolve a linha como lançamento
    itens = autenticado.get("/api/busca?q=aluguel+dividido").json()["itens"]
    assert [i for i in itens if i["tipo"] == "variavel"] == []


# ---------- filtros ----------

def test_filtro_conta_acha_pelos_dois_lados_e_periodo(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    c = criar_conta(autenticado, "Santander", "C")
    transf(autenticado, 1_000, "2026-11-02", a, b)
    transf(autenticado, 2_000, "2026-11-20", b, c)
    transf(autenticado, 3_000, "2026-12-01", a, c)

    por_b = autenticado.get(f"/api/transferencias?conta_id={b}").json()["itens"]
    assert {t["valor_cents"] for t in por_b} == {1_000, 2_000}  # saiu dela E entrou nela

    novembro = autenticado.get("/api/transferencias?de=2026-11-01&ate=2026-11-30").json()["itens"]
    assert {t["valor_cents"] for t in novembro} == {1_000, 2_000}


# ---------- quitação na fatura ----------

def test_quitacao_aparece_em_fatura_pagamentos_sem_mexer_no_subtotal(db, autenticado):
    comp = comp_atual()
    corrente = criar_conta(autenticado, "Nubank", "Corrente")
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    # dia 5 está dentro da janela de qualquer competência com fechamento 15
    r = autenticado.post("/api/variaveis", json={
        "descricao": "Notebook", "valor_cents": 90_000,
        "data": f"{comp}-05", "forma_pagamento": "credito", "conta_id": cartao,
    })
    assert r.status_code == 201, r.text
    transf(autenticado, 40_000, f"{comp}-06", corrente, cartao, descricao="paguei parte da fatura")

    f = autenticado.get(f"/api/contas-bancarias/{cartao}/fatura?competencia={comp}").json()
    assert f["subtotal_cents"] == 90_000                     # só compras, como antes
    assert [p["valor_cents"] for p in f["pagamentos"]] == [40_000]
    assert f["pagamentos_cents"] == 40_000
    assert f["pagamentos"][0]["origem_nome"] == "Nubank — Corrente"
    assert f["pagamentos"][0]["descricao"] == "paguei parte da fatura"


def test_pagamento_fora_da_janela_nao_aparece(db, autenticado):
    comp = comp_atual()
    corrente = criar_conta(autenticado, "Nubank", "Corrente")
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    transf(autenticado, 10_000, f"{comp}-25", corrente, cartao)  # depois do fechamento
    f = autenticado.get(f"/api/contas-bancarias/{cartao}/fatura?competencia={comp}").json()
    assert f["pagamentos"] == [] and f["pagamentos_cents"] == 0
    # e na competência seguinte ele aparece — a janela é a régua, dos dois lados
    from app.util import somar_meses
    f2 = autenticado.get(
        f"/api/contas-bancarias/{cartao}/fatura?competencia={somar_meses(comp, 1)}").json()
    assert f2["pagamentos_cents"] == 10_000


# ---------- versão ----------

def test_patch_com_versao_vencida_e_409(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    tid = transf(autenticado, 1_000, "2026-11-02", a, b).json()["id"]
    autenticado.patch(f"/api/transferencias/{tid}", json={"valor_cents": 2_000},
                      headers={"If-Match": "1"})
    r = autenticado.patch(f"/api/transferencias/{tid}", json={"valor_cents": 3_000},
                          headers={"If-Match": "1"})
    assert r.status_code == 409
    assert r.json()["atualizado_em"] == 2  # a versão atual, como nos outros 409


def test_patch_valida_estado_final(db, autenticado):
    """Trocar só o destino para a conta que já é a origem é o mesmo 422 do POST."""
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    tid = transf(autenticado, 1_000, "2026-11-02", a, b).json()["id"]
    r = autenticado.patch(f"/api/transferencias/{tid}", json={"conta_destino_id": a})
    assert r.status_code == 422
    assert "mesma conta" in r.json()["detail"].lower()


# ---------- FK das pontas ----------

def test_excluir_conta_com_transferencia_e_409(db, autenticado):
    a = criar_conta(autenticado, "Nubank", "A")
    b = criar_conta(autenticado, "Itaú", "B")
    transf(autenticado, 1_000, "2026-11-02", a, b)
    r = autenticado.delete(f"/api/contas-bancarias/{a}", headers={"If-Match": "1"})
    assert r.status_code == 409
    assert "transferências" in r.json()["detail"]
