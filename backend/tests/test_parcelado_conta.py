"""conta_id no parcelado (migration 022, Parte C).

O que este arquivo protege:

* `POST /variaveis/parcelado` aceita `conta_id` e aplica as MESMAS regras da
  criação comum (`conferir_conta_lancamento`) — inclusive a ordem: a
  conferência roda DEPOIS das regras de automação, sobre a forma final;
* cabeçalho e parcelas recebem a mesma conta — "de onde saiu essa compra em
  N×" é pergunta do grupo, não de um mês;
* parcelas entram na fatura do cartão (compras na janela, por mês).
"""

from datetime import date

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


def comp_atual() -> str:
    return date.today().strftime("%Y-%m")


def parcelado(autenticado, valor_parcela, parcelas, primeira_data, **extra):
    return autenticado.post("/api/variaveis/parcelado", json={
        "descricao": extra.pop("descricao", "TV 50 polegadas"),
        "valor_parcela_cents": valor_parcela,
        "parcelas": parcelas,
        "primeira_data": primeira_data,
        **extra,
    })


def test_parcelado_grava_conta_no_cabecalho_e_em_todas_as_parcelas(db, autenticado):
    comp = comp_atual()
    conta = criar_conta(autenticado, "Itaú", "Corrente")
    r = parcelado(autenticado, 15_000, 3, f"{comp}-10", conta_id=conta)
    assert r.status_code == 201, r.text
    pid, lancamentos = r.json()["id"], r.json()["lancamentos"]
    assert len(lancamentos) == 3

    assert db.execute("SELECT conta_id FROM parcelamentos WHERE id = ?",
                      (pid,)).fetchone()["conta_id"] == conta
    linhas = db.execute("SELECT conta_id FROM lancamentos_variaveis WHERE parcelamento_id = ?",
                        (pid,)).fetchall()
    assert [l["conta_id"] for l in linhas] == [conta, conta, conta]

    itens = autenticado.get("/api/variaveis").json()["itens"]
    assert all(i["conta_nome"] == "Corrente" for i in itens if i["parcelamento_id"] == pid)


def test_parcelado_contao_aceita_credito_e_enche_a_fatura(db, autenticado):
    comp = comp_atual()
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    r = parcelado(autenticado, 10_000, 2, f"{comp}-05", conta_id=cartao,
                  forma_pagamento="credito")
    assert r.status_code == 201, r.text

    f = autenticado.get(f"/api/contas-bancarias/{cartao}/fatura?competencia={comp}").json()
    compras = [c for c in f["compras"] if c["id"] in r.json()["lancamentos"]]
    assert len(compras) == 1 and compras[0]["valor_cents"] == 10_000
    assert f["subtotal_cents"] == 10_000


def test_parcelado_conta_cartao_com_pix_e_422_apos_regras(db, autenticado):
    """Mesma contradição do POST comum: cartão não aceita pix/dinheiro/débito."""
    comp = comp_atual()
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    r = parcelado(autenticado, 5_000, 2, f"{comp}-05", conta_id=cartao, forma_pagamento="pix")
    assert r.status_code == 422
    # nada ficou pela metade: nem grupo, nem parcela órfã
    assert db.execute("SELECT COUNT(*) c FROM parcelamentos").fetchone()["c"] == 0
    assert db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis").fetchone()["c"] == 0


def test_regra_de_automação_decide_a_forma_final_antes_da_conferencia(db, autenticado):
    """A regra roda primeiro; se ela reescreve a forma para 'pix', é o resultado
    que tem de ser coerente com o cartão — mesma decisão do POST comum."""
    comp = comp_atual()
    cartao = criar_conta(autenticado, "Nubank", "Cartão", tipo="cartao",
                         fechamento_dia=15, vencimento_dia=5)
    assert autenticado.post("/api/regras", json={
        "nome": "TV vai de pix",
        "quando": [{"campo": "descricao", "op": "contem", "valor": "TV 50"}],
        "acoes": {"forma_pagamento": "pix"},
    }).status_code == 201
    r = parcelado(autenticado, 8_000, 2, f"{comp}-05", conta_id=cartao)  # 'credito' no corpo
    assert r.status_code == 422  # a regra venceu e derrubou a coerência


def test_conta_inexistente_e_400(db, autenticado):
    comp = comp_atual()
    r = parcelado(autenticado, 5_000, 2, f"{comp}-05", conta_id=987_654)
    assert r.status_code == 400
    assert "conta_id" in r.json()["detail"]


def test_sem_conta_comporta_como_antes(db, autenticado):
    comp = comp_atual()
    r = parcelado(autenticado, 3_000, 2, f"{comp}-05")
    assert r.status_code == 201
    itens = autenticado.get("/api/variaveis").json()["itens"]
    assert all(i["conta_id"] is None for i in itens if i["parcelamento_id"] == r.json()["id"])
