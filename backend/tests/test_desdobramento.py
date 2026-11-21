"""Desdobramento de lançamentos (migration 022).

O que este arquivo protege:

* a invariante do desdobrar: soma das parcelas == valor do pai, senão 422 com
  a diferença legível; 2..10 parcelas;
* o pai desdobrado SOME de toda listagem e agregação (variáveis, dashboard,
  análises, orçamentos, busca, fatura) e os FILHOS entram como linhas normais
  — o total em centavos é o mesmo antes e depois, que é a prova de que nem
  duplicou nem sumiu dinheiro;
* desfazer restaura o pai com o valor histórico (mesmo se um filho mudou no
  meio: SEM re-sincronização) e 409 se já estiver desfeito;
* pai não é editável/excluível por fora (PATCH 422, DELETE 409) — o caminho
  é parcela a parcela ou desfazer;
* o lote aceita filho (edição comum) e recusa pai com 422 explicativo;
* herança: filhos nascem com categoria/forma/conta/data do pai quando a
  parcela não especifica — inclusive na fatura do cartão.
"""

from calendar import monthrange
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


def comp_atual() -> str:
    return date.today().strftime("%Y-%m")


def limite_mes(comp: str) -> str:
    """Último dia REAL do mês — '2026-11-31' não existe e o DataFiltro recusa."""
    return f"{comp}-{monthrange(int(comp[:4]), int(comp[5:7]))[1]:02d}"


def criar_categoria(autenticado, nome="Split Teste"):
    r = autenticado.post("/api/categorias", json={"nome": nome, "tipo": "variavel"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def lanc(autenticado, valor, data=None, **extra):
    corpo = {"descricao": extra.pop("descricao", "Compras diversas"),
             "valor_cents": valor, "data": data or f"{comp_atual()}-05", **extra}
    r = autenticado.post("/api/variaveis", json=corpo)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def desdobrar(autenticado, id_, parcelas, if_match=None):
    headers = {"If-Match": str(if_match)} if if_match is not None else {}
    return autenticado.post(f"/api/variaveis/{id_}/desdobrar",
                            json={"parcelas": parcelas}, headers=headers)


def totais(autenticado, comp):
    """Os quatro agregadores + a listagem, em centavos de variável.

    É a foto que tem de ser idêntica antes e depois de um desdobramento: a
    regra 'pai sai, filhos entram' só é segura se TODOS os lados baterem.
    """
    ini, fim = f"{comp}-01", limite_mes(comp)
    variaveis = autenticado.get(f"/api/variaveis?de={ini}&ate={fim}").json()
    dash = autenticado.get(f"/api/dashboard/{comp}").json()
    analises = autenticado.get("/api/analises/historico?meses=3").json()
    orcamentos = autenticado.get(f"/api/orcamentos?competencia={comp}").json()
    busca = autenticado.get(f"/api/busca?de={ini}&ate={fim}").json()
    return {
        "listagem_cents": variaveis["total_cents"],
        "listagem_ids": sorted(i["id"] for i in variaveis["itens"]),
        "dashboard_cents": dash["variaveis_cents"],
        "analises_cents": next(s["variaveis_cents"] for s in analises["serie"]
                               if s["competencia"] == comp),
        "orcamentos_cents": sum(o["gasto_cents"] for o in orcamentos),
        "busca_cents": sum(i["valor_cents"] for i in busca["itens"] if i["tipo"] == "variavel"),
    }


# ---------- desdobrar ----------

def test_soma_exata_filhos_entr_pai_sai_e_o_total_nao_muda(db, autenticado):
    comp = comp_atual()
    cat = criar_categoria(autenticado)
    id_pai = lanc(autenticado, 90_000, categoria_id=cat)
    autenticado.put(f"/api/orcamentos/{cat}", json={"limite_cents": 100_000})

    antes = totais(autenticado, comp)
    assert antes["listagem_cents"] == 90_000 and antes["listagem_ids"] == [id_pai]

    r = desdobrar(autenticado, id_pai, [
        {"valor_cents": 30_000, "descricao": "mercado"},
        {"valor_cents": 25_000, "descricao": "farmácia"},
        {"valor_cents": 35_000},  # sem descrição/herda tudo do pai
    ], if_match=1)
    assert r.status_code == 201, r.text
    filhos = r.json()["filhos"]
    assert len(filhos) == 3 and r.json()["soma_cents"] == 90_000

    depois = totais(autenticado, comp)
    assert depois["listagem_cents"] == depois["dashboard_cents"] == antes["listagem_cents"]
    assert depois["analises_cents"] == antes["analises_cents"]
    assert depois["orcamentos_cents"] == antes["orcamentos_cents"]
    assert depois["busca_cents"] == antes["busca_cents"]
    # o pai saiu da lista, os três filhos entraram
    assert depois["listagem_ids"] == sorted(filhos)


def test_soma_diferente_da_422_com_a_diferenca(db, autenticado):
    id_pai = lanc(autenticado, 90_000)
    r = desdobrar(autenticado, id_pai, [{"valor_cents": 50_000}, {"valor_cents": 30_000}])
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "R$ 100,00" in detail and "faltam" in detail
    # e nada aconteceu no banco: nem filhos, nem pai marcado
    itens = autenticado.get("/api/variaveis").json()["itens"]
    assert [i["id"] for i in itens] == [id_pai] and itens[0]["desdobrado"] == 0


def test_limites_de_parcelas_2_a_10(db, autenticado):
    id_pai = lanc(autenticado, 10_000)
    assert desdobrar(autenticado, id_pai, [{"valor_cents": 10_000}]).status_code == 422
    muitas = [{"valor_cents": 1_000}] * 11
    assert desdobrar(autenticado, id_pai, muitas).status_code == 422
    assert desdobrar(autenticado, id_pai, [{"valor_cents": 5_000}, {"valor_cents": 5_000}]).status_code == 201


def test_desdobrar_exige_versao_atual(db, autenticado):
    id_pai = lanc(autenticado, 10_000)
    autenticado.patch(f"/api/variaveis/{id_pai}", json={"descricao": "Feira"},
                      headers={"If-Match": "1"})  # versao 2
    r = desdobrar(autenticado, id_pai, [{"valor_cents": 5_000}, {"valor_cents": 5_000}], if_match=1)
    assert r.status_code == 409


def test_pai_ja_desdobrado_e_409_e_filho_nao_se_desdobra_422(db, autenticado):
    id_pai = lanc(autenticado, 30_000)
    parcelas = [{"valor_cents": 10_000}, {"valor_cents": 20_000}]
    assert desdobrar(autenticado, id_pai, parcelas).status_code == 201
    assert desdobrar(autenticado, id_pai, parcelas).status_code == 409
    filho = autenticado.get("/api/variaveis").json()["itens"][0]["id"]
    r = desdobrar(autenticado, filho, [{"valor_cents": 5_000}, {"valor_cents": 5_000}])
    assert r.status_code == 422


def test_filhos_herdam_categoria_forma_conta_e_data(db, autenticado):
    comp = comp_atual()
    cat = criar_categoria(autenticado, nome="Herdada")
    cartao = autenticado.post("/api/contas-bancarias", json={
        "banco": "Nubank", "nome": "Cartão", "tipo": "cartao",
        "fechamento_dia": 15, "vencimento_dia": 5}).json()["id"]
    id_pai = lanc(autenticado, 60_000, data=f"{comp}-04", categoria_id=cat,
                  forma_pagamento="credito", conta_id=cartao)
    r = desdobrar(autenticado, id_pai, [{"valor_cents": 20_000}, {"valor_cents": 40_000}])
    filhos = r.json()["filhos"]

    itens = {i["id"]: i for i in autenticado.get("/api/variaveis").json()["itens"]}
    for f in filhos:
        assert itens[f]["categoria_id"] == cat
        assert itens[f]["forma_pagamento"] == "credito"
        assert itens[f]["conta_id"] == cartao and itens[f]["conta_nome"] == "Cartão"
        assert itens[f]["data"] == f"{comp}-04"
        assert itens[f]["pai_id"] == id_pai and itens[f]["pai_descricao"] == "Compras diversas"

    # a fatura enxerga os filhos e não o contêiner — subtotal idêntico
    f = autenticado.get(f"/api/contas-bancarias/{cartao}/fatura?competencia={comp}").json()
    assert f["subtotal_cents"] == 60_000
    assert sorted(c["id"] for c in f["compras"]) == sorted(filhos)


def test_categoria_explicita_na_parcela_vence_a_do_pai(db, autenticado):
    cat_a, cat_b = criar_categoria(autenticado, "Spl A"), criar_categoria(autenticado, "Spl B")
    id_pai = lanc(autenticado, 40_000, categoria_id=cat_a)
    desdobrar(autenticado, id_pai, [
        {"valor_cents": 15_000, "categoria_id": cat_b},
        {"valor_cents": 25_000},
    ])
    itens = autenticado.get("/api/variaveis").json()["itens"]
    assert {i["categoria_id"] for i in itens} == {cat_a, cat_b}


# ---------- editar/excluir o pai ----------

def test_patch_no_pai_e_422(db, autenticado):
    id_pai = lanc(autenticado, 20_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 10_000}, {"valor_cents": 10_000}])
    r = autenticado.patch(f"/api/variaveis/{id_pai}", json={"valor_cents": 99_000},
                          headers={"If-Match": "2"})
    assert r.status_code == 422 and "desdobrado" in r.json()["detail"]


def test_delete_do_pai_e_409_e_do_filho_e_normal(db, autenticado):
    id_pai = lanc(autenticado, 20_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 10_000}, {"valor_cents": 10_000}])
    r = autenticado.delete(f"/api/variaveis/{id_pai}")
    assert r.status_code == 409 and "desfaça" in r.json()["detail"]

    filho = autenticado.get("/api/variaveis").json()["itens"][0]["id"]
    assert autenticado.delete(f"/api/variaveis/{filho}").status_code == 200
    restantes = autenticado.get("/api/variaveis").json()["itens"]
    assert len(restantes) == 1 and restantes[0]["valor_cents"] == 10_000


# ---------- desfazer ----------

def test_desfazer_restaura_pai_com_valor_original(db, autenticado):
    comp = comp_atual()
    id_pai = lanc(autenticado, 70_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 30_000}, {"valor_cents": 40_000}])
    r = autenticado.post(f"/api/variaveis/{id_pai}/desfazer-desdobramento")
    assert r.status_code == 200 and r.json()["filhos_removidos"] == 2

    itens = autenticado.get(f"/api/variaveis?de={comp}-01&ate={limite_mes(comp)}").json()
    assert [i["id"] for i in itens["itens"]] == [id_pai]
    assert itens["total_cents"] == 70_000 and itens["itens"][0]["desdobrado"] == 0


def test_desfazer_devolve_o_que_o_pai_guardava_nao_a_soma_atual(db, autenticado):
    """SEM re-sincronização: filho editado não muda o valor restaurado no pai."""
    id_pai = lanc(autenticado, 50_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 20_000}, {"valor_cents": 30_000}])
    filho = autenticado.get("/api/variaveis").json()["itens"][0]["id"]  # a de 30_000 (id DESC)
    autenticado.patch(f"/api/variaveis/{filho}", json={"valor_cents": 5_000})
    assert sum(i["valor_cents"] for i in autenticado.get("/api/variaveis").json()["itens"]) == 25_000

    autenticado.post(f"/api/variaveis/{id_pai}/desfazer-desdobramento")
    itens = autenticado.get("/api/variaveis").json()["itens"]
    assert len(itens) == 1 and itens[0]["id"] == id_pai
    assert itens[0]["valor_cents"] == 50_000  # o histórico do pai, intacto


def test_desfazer_duas_vezes_e_409(db, autenticado):
    id_pai = lanc(autenticado, 10_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 5_000}, {"valor_cents": 5_000}])
    assert autenticado.post(f"/api/variaveis/{id_pai}/desfazer-desdobramento").status_code == 200
    r = autenticado.post(f"/api/variaveis/{id_pai}/desfazer-desdobramento")
    assert r.status_code == 409
    # desfazer sem nunca ter desdobrado também é 409
    id_soberano = lanc(autenticado, 10_000, descricao="Soberano")
    assert autenticado.post(f"/api/variaveis/{id_soberano}/desfazer-desdobramento").status_code == 409


# ---------- lote ----------

def test_lote_aceita_filho_recusa_pai_com_422(db, autenticado):
    cat = criar_categoria(autenticado, "Lote Novo")
    id_pai = lanc(autenticado, 30_000)
    desdobrar(autenticado, id_pai, [{"valor_cents": 10_000}, {"valor_cents": 20_000}])
    filhos = [i["id"] for i in autenticado.get("/api/variaveis").json()["itens"]]

    r = autenticado.post("/api/lote", json={
        "itens": [{"tabela": "variavel", "id": f} for f in filhos],
        "alteracoes": {"categoria_id": cat},
    })
    assert r.status_code == 200, r.text
    assert r.json()["alterados"] == len(filhos)

    r = autenticado.post("/api/lote", json={
        "itens": [{"tabela": "variavel", "id": id_pai}],
        "alteracoes": {"categoria_id": cat},
    })
    assert r.status_code == 422 and r.json()["desdobrados"] == [f"variavel #{id_pai}"]
    # fail-closed de novo: nem o filho que estava junto foi tocado
    r = autenticado.post("/api/lote", json={
        "itens": [{"tabela": "variavel", "id": filhos[0]}, {"tabela": "variavel", "id": id_pai}],
        "alteracoes": {"categoria_id": cat},
    })
    assert r.status_code == 422
    itens = {i["id"]: i for i in autenticado.get("/api/variaveis").json()["itens"]}
    assert itens[filhos[0]]["categoria_id"] == cat  # o primeiro lote já tinha vale


# ---------- migration em banco que já tem lançamentos ----------

def test_022_em_banco_com_dados_nasce_com_desdobrado_zero(db, autenticado):
    id_pai = lanc(autenticado, 15_000)
    linha = db.execute("SELECT pai_id, desdobrado FROM lancamentos_variaveis WHERE id = ?",
                       (id_pai,)).fetchone()
    assert linha["pai_id"] is None and linha["desdobrado"] == 0
