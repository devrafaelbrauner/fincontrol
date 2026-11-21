"""POST /api/lote: edição em lote fail-closed (tudo-ou-nada) de variáveis e entradas."""

import pytest

from app.db import connect


@pytest.fixture
def ids(autenticado):
    """Dois gastos variáveis e duas entradas, cada uma numa categoria própria.

    As categorias vêm por POST /categorias — o mesmo caminho que a UI usa — e o
    conftest NÃO limpa `categorias` entre testes, então o fixture limpa as suas
    (nome `lote-` é exclusivo daqui) antes e depois."""
    def varrer():
        conn = connect()
        conn.execute("DELETE FROM categorias WHERE nome LIKE 'lote-%'")
        conn.commit()
        conn.close()

    varrer()
    cat_a = autenticado.post("/api/categorias", json={"nome": "lote-a", "tipo": "variavel"}).json()["id"]
    cat_b = autenticado.post("/api/categorias", json={"nome": "lote-b", "tipo": "variavel"}).json()["id"]

    def novo(caminho, **corpo):
        r = autenticado.post(caminho, json=corpo)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    v1 = novo("/api/variaveis", descricao="V1", valor_cents=10_00, data="2026-08-01", categoria_id=cat_a)
    v2 = novo("/api/variaveis", descricao="V2", valor_cents=20_00, data="2026-08-02", categoria_id=cat_a)
    e1 = novo("/api/entradas", descricao="E1", valor_cents=30_00, data="2026-08-03", categoria_id=cat_a)
    e2 = novo("/api/entradas", descricao="E2", valor_cents=40_00, data="2026-08-04", categoria_id=cat_a)
    yield {"cat_a": cat_a, "cat_b": cat_b, "v1": v1, "v2": v2, "e1": e1, "e2": e2}

    # Filhas primeiro: com FK ligada, a categoria só sai depois dos lançamentos.
    conn = connect()
    conn.execute("DELETE FROM lancamentos_variaveis WHERE id IN (?, ?)", (v1, v2))
    conn.execute("DELETE FROM entradas WHERE id IN (?, ?)", (e1, e2))
    conn.execute("DELETE FROM categorias WHERE nome LIKE 'lote-%'")
    conn.commit()
    conn.close()


def linha(tabela, id_):
    conn = connect()
    try:
        return dict(conn.execute(f"SELECT * FROM {tabela} WHERE id = ?", (id_,)).fetchone())
    finally:
        conn.close()


def lote(cliente, itens, alteracoes):
    return cliente.post("/api/lote", json={"itens": itens, "alteracoes": alteracoes})


def test_variaveis_aplica_categoria_data_e_forma(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]}, {"tabela": "variavel", "id": ids["v2"]}],
             {"categoria_id": ids["cat_b"], "data": "2026-09-15", "forma_pagamento": "pix"})
    assert r.status_code == 200, r.text
    assert r.json() == {"alterados": 2}
    for id_ in (ids["v1"], ids["v2"]):
        l = linha("lancamentos_variaveis", id_)
        assert (l["categoria_id"], l["data"], l["forma_pagamento"]) == (ids["cat_b"], "2026-09-15", "pix")


def test_entradas_aplica_categoria_e_data(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "entrada", "id": ids["e1"]}, {"tabela": "entrada", "id": ids["e2"]}],
             {"categoria_id": ids["cat_b"], "data": "2026-09-01"})
    assert r.status_code == 200, r.text
    assert r.json() == {"alterados": 2}
    for id_ in (ids["e1"], ids["e2"]):
        l = linha("entradas", id_)
        assert (l["categoria_id"], l["data"]) == (ids["cat_b"], "2026-09-01")


def test_lote_misto(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]}, {"tabela": "entrada", "id": ids["e1"]}],
             {"data": "2026-10-10"})
    assert r.status_code == 200, r.text
    assert r.json() == {"alterados": 2}
    assert linha("lancamentos_variaveis", ids["v1"])["data"] == "2026-10-10"
    assert linha("entradas", ids["e1"])["data"] == "2026-10-10"
    # Quem ficou fora do lote não mudou:
    assert linha("lancamentos_variaveis", ids["v2"])["data"] == "2026-08-02"


def test_id_inexistente_rollback_total(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]},
              {"tabela": "variavel", "id": 999_999},
              {"tabela": "entrada", "id": 888_888}],
             {"data": "2026-11-11"})
    assert r.status_code == 404, r.text
    corpo = r.json()
    # A resposta lista QUAIS ids falharam — não é um erro genérico.
    assert corpo["nao_encontrados"] == ["variavel #999999", "entrada #888888"]
    assert "variavel #999999" in corpo["detail"] and "entrada #888888" in corpo["detail"]
    # O item válido do mesmo lote NÃO foi tocado (fail-closed, não "aplica os que der"):
    l = linha("lancamentos_variaveis", ids["v1"])
    assert l["data"] == "2026-08-01"
    assert l["versao"] == 1


def test_categoria_inexistente_rollback(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]}, {"tabela": "entrada", "id": ids["e1"]}],
             {"categoria_id": 777_777})
    assert r.status_code == 422, r.text
    assert r.json()["categoria_id"] == 777_777
    assert linha("lancamentos_variaveis", ids["v1"])["categoria_id"] == ids["cat_a"]
    assert linha("entradas", ids["e1"])["categoria_id"] == ids["cat_a"]


@pytest.mark.parametrize("itens, alteracoes", [
    ([{"tabela": "variavel", "id": 1}], {}),                                     # nada para alterar
    ([{"tabela": "variavel", "id": 1}], {"data": None}),                         # data nula não é "limpar"
    ([{"tabela": "fixa", "id": 1}], {"data": "2026-01-01"}),                     # tabela fora da lista
    ([{"tabela": "variavel", "id": 1}], {"data": "15/08/2026"}),                 # data fora de YYYY-MM-DD
    ([{"tabela": "variavel", "id": 1}], {"data": "2026-13-45"}),                 # formato certo, calendário errado
    ([{"tabela": "variavel", "id": 1}], {"forma_pagamento": "cheque"}),          # forma inexistente
    ([], {"data": "2026-01-01"}),                                                # lote vazio
    ([{"tabela": "variavel", "id": n} for n in range(1, 502)], {"data": "2026-01-01"}),  # 501 > teto
])
def test_payload_invalido_422(autenticado, ids, itens, alteracoes):
    r = lote(autenticado, itens, alteracoes)
    assert r.status_code == 422, r.text


def test_item_repetido_422(autenticado, ids):
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]}, {"tabela": "variavel", "id": ids["v1"]}],
             {"data": "2026-09-09"})
    assert r.status_code == 422, r.text


def test_forma_de_pagamento_em_entrada_e_recusada(autenticado, ids):
    # entradas não têm a coluna: melhor recusar o lote inteiro do que aplicar
    # a metade em silêncio.
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"]}, {"tabela": "entrada", "id": ids["e1"]}],
             {"forma_pagamento": "pix"})
    assert r.status_code == 422, r.text
    assert r.json()["inativeis"] == ["entrada #" + str(ids["e1"])]
    assert linha("lancamentos_variaveis", ids["v1"])["forma_pagamento"] is None


def test_atualiza_atualizado_em_e_versao(autenticado, ids):
    conn = connect()
    conn.execute("UPDATE lancamentos_variaveis SET atualizado_em = '2000-01-01 00:00:00' WHERE id = ?",
                 (ids["v1"],))
    conn.commit()
    conn.close()

    r = lote(autenticado, [{"tabela": "variavel", "id": ids["v1"]}], {"data": "2026-09-09"})
    assert r.status_code == 200, r.text

    l = linha("lancamentos_variaveis", ids["v1"])
    assert l["versao"] == 2  # PATCH incrementa 1 por escrita; o lote faz o mesmo
    assert l["atualizado_em"] > "2000-01-01 00:00:00"


def test_versao_vencida_gera_conflito_sem_aplicar_nada(autenticado, ids):
    # "Outro aparelho" edita v1 pelo PATCH individual, que incrementa a versão:
    r = autenticado.patch(f"/api/variaveis/{ids['v1']}", json={"descricao": "V1 por outro aparelho"},
                          headers={"If-Match": "1"})
    assert r.status_code == 200, r.text

    # O lote, lido antes dessa edição (versao 1 nos dois itens), é recusado
    # INTEIRO — inclusive o v2, que estava quieto:
    r = lote(autenticado,
             [{"tabela": "variavel", "id": ids["v1"], "versao": 1},
              {"tabela": "variavel", "id": ids["v2"], "versao": 1}],
             {"categoria_id": ids["cat_b"]})
    assert r.status_code == 409, r.text
    corpo = r.json()
    assert corpo["conflitos"] == [{"item": "variavel #" + str(ids["v1"]),
                                   "versao_lida": 1, "versao_atual": 2}]
    assert linha("lancamentos_variaveis", ids["v1"])["categoria_id"] == ids["cat_a"]
    assert linha("lancamentos_variaveis", ids["v2"])["categoria_id"] == ids["cat_a"]

    # Refeita a leitura (versão atual) o lote passa:
    r = lote(autenticado, [{"tabela": "variavel", "id": ids["v1"], "versao": 2}], {"categoria_id": ids["cat_b"]})
    assert r.status_code == 200, r.text
    assert linha("lancamentos_variaveis", ids["v1"])["categoria_id"] == ids["cat_b"]


def test_categoria_null_limpa_e_preserva_o_restante(autenticado, ids):
    # `data` omitida preserva o valor; `categoria_id: null` explicito limpa
    # (mesma semântica exclude_unset do VariavelPatch).
    r = lote(autenticado, [{"tabela": "variavel", "id": ids["v1"]}], {"categoria_id": None})
    assert r.status_code == 200, r.text
    l = linha("lancamentos_variaveis", ids["v1"])
    assert l["categoria_id"] is None
    assert l["data"] == "2026-08-01"


def test_busca_devolve_versao_para_o_lote_da_ui(autenticado, ids):
    # A tela monta o If-Match do lote a partir do `versao` que a busca devolve.
    r = autenticado.get("/api/busca", params={"q": "V1"})
    assert r.status_code == 200, r.text
    item = next(i for i in r.json()["itens"] if i["tipo"] == "variavel" and i["id"] == ids["v1"])
    assert item["versao"] == 1


def test_exige_autenticacao(cliente, ids):
    # `autenticado` (via `ids`) e `cliente` são a MESMA instância de TestClient:
    # sem tirar o header, o pedido sairia autenticado de qualquer jeito.
    token = cliente.headers.pop("Authorization", None)
    try:
        r = cliente.post("/api/lote", json={"itens": [{"tabela": "variavel", "id": 1}],
                                            "alteracoes": {"data": "2026-01-01"}})
    finally:
        if token:
            cliente.headers["Authorization"] = token
    assert r.status_code in (401, 403)
