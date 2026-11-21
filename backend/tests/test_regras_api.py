"""API /api/regras: CRUD, validação legível (422), /testar e os hooks na criação
de variáveis/entradas — que é onde a regra VENCE a categoria enviada no corpo.
"""

import pytest

from app.db import connect

from .conftest import limpar_movimento


@pytest.fixture(autouse=True)
def _sem_regras():
    """Nada deste arquivo vaza para os testes que rodam depois (a suíte inteira
    compartilha um banco; uma regra ativa reescreveria lançamentos alheios)."""
    conn = connect()
    limpar_movimento(conn)
    conn.close()
    yield
    conn = connect()
    conn.execute("DELETE FROM regras")
    conn.commit()
    conn.close()


@pytest.fixture
def db():
    conn = connect()
    yield conn
    conn.close()


def cat(db, autenticado, nome, tipo="variavel") -> int:
    # Consulta antes de criar: categorias NÃO entram em limpar_movimento (a 004
    # semeia as padrão e outros arquivos dependem delas) e o POST duplicado dá
    # 500 (a rota não trata o UNIQUE), não 409.
    row = db.execute("SELECT id FROM categorias WHERE nome = ? AND tipo = ?", (nome, tipo)).fetchone()
    if row:
        return row["id"]
    r = autenticado.post("/api/categorias", json={"nome": nome, "tipo": tipo})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def corpo_regra(nome="contém mercado", quando=None, acoes=None, **extra):
    return {
        "nome": nome,
        "quando": quando if quando is not None else [{"campo": "descricao", "op": "contem", "valor": "mercado"}],
        "acoes": acoes if acoes is not None else {"descricao": "reescrita"},
        **extra,
    }


# ---------- CRUD ----------

def test_exige_login(cliente):
    assert cliente.get("/api/regras").status_code in (401, 403)


def test_crud_completo_e_listagem_por_ordem(db, autenticado):
    a = autenticado.post("/api/regras", json=corpo_regra("A primeira")).json()
    b = autenticado.post("/api/regras", json=corpo_regra("B segunda")).json()
    # Sem `ordem` pedida, cada uma entra no fim da fila:
    assert [r["nome"] for r in autenticado.get("/api/regras").json()] == ["A primeira", "B segunda"]
    assert b["ordem"] == a["ordem"] + 1
    assert a["ativa"] is True
    assert a["quando"] == [{"campo": "descricao", "op": "contem", "valor": "mercado"}]

    # Desligar e reordenar (o "subir/descer" da UI são dois PATCHes de ordem):
    assert autenticado.patch(f"/api/regras/{b['id']}", json={"ativa": False}).status_code == 200
    assert autenticado.patch(f"/api/regras/{b['id']}", json={"ordem": -1}).json()["ordem"] == -1
    lista = autenticado.get("/api/regras").json()
    assert [r["nome"] for r in lista] == ["B segunda", "A primeira"]
    assert lista[0]["ativa"] is False

    assert autenticado.delete(f"/api/regras/{a['id']}").status_code == 200
    assert autenticado.delete(f"/api/regras/{a['id']}").status_code == 404
    assert [r["nome"] for r in autenticado.get("/api/regras").json()] == ["B segunda"]


def test_patch_de_campos_simples(db, autenticado):
    r = autenticado.post("/api/regras", json=corpo_regra()).json()
    assert autenticado.patch(f"/api/regras/{r['id']}", json={}).status_code == 400
    assert autenticado.patch(f"/api/regras/{r['id']}", json={"nome": "Novo nome"}).json()["nome"] == "Novo nome"
    assert autenticado.patch(f"/api/regras/999999", json={"nome": "x"}).status_code == 404


# ---------- validação 422 ----------

def test_validacao_quando_com_mensagem_legivel(db, autenticado):
    g = cat(db, autenticado, "Mercado api")
    erros = [
        ([], "pelo menos uma condição"),
        ([{"campo": "valor_cents", "op": "contem", "valor": "5"}], "valor_cents"),
        ([{"campo": "descricao", "op": "maior_igual", "valor": 1}], "descricao"),
        ([{"campo": "forma_pagamento", "op": "igual", "valor": "cheque"}], "forma_pagamento"),
        ([{"campo": "data", "op": "igual", "valor": "01/02/2026"}], "AAAA"),
        ([{"campo": "nada", "op": "igual", "valor": "x"}], "campo"),
    ]
    for quando, trecho in erros:
        r = autenticado.post("/api/regras", json=corpo_regra(quando=quando, acoes={"categoria_id": g}))
        assert r.status_code == 422, quando
        assert trecho.lower() in r.json()["detail"].lower(), r.text

    # Ações:
    assert autenticado.post("/api/regras", json=corpo_regra(acoes={})).status_code == 422
    assert autenticado.post("/api/regras", json=corpo_regra(acoes={"categoria_id": 999999})).status_code == 422
    assert autenticado.post("/api/regras", json=corpo_regra(acoes={"valor_cents": 5})).status_code == 422
    # Nome vazio:
    assert autenticado.post("/api/regras", json=corpo_regra(nome="   ")).status_code == 422
    # E o que é válido entra:
    assert autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "valor_cents", "op": "maior_igual", "valor": 10_000}],
        acoes={"categoria_id": g, "forma_pagamento": "pix"})).status_code == 201


# ---------- hook na criação ----------

def _coluna_variavel(db, id_):
    return db.execute("SELECT categoria_id, descricao FROM lancamentos_variaveis WHERE id = ?", (id_,)).fetchone()


def test_hook_variavel_regra_vence_categoria_enviada(db, autenticado):
    lazer = cat(db, autenticado, "Lazer api")
    mercado = cat(db, autenticado, "Mercado api")
    r = autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": lazer}))
    regra_id = r.json()["id"]

    # Envia Mercado na cara; a regra manda Lazer. A regra vence (documentado no
    # docstring do endpoint e na UI de Regras).
    v = autenticado.post("/api/variaveis", json={
        "descricao": "IFTT assinatura", "valor_cents": 3500,
        "data": "2026-11-20", "categoria_id": mercado}).json()
    assert v["regras_aplicadas"] == [regra_id]
    linha = _coluna_variavel(db, v["id"])
    assert linha["categoria_id"] == lazer

    # Sem casamento, a categoria enviada segue a vida:
    v2 = autenticado.post("/api/variaveis", json={
        "descricao": "Farmácia", "valor_cents": 9000,
        "data": "2026-11-20", "categoria_id": mercado}).json()
    assert v2["regras_aplicadas"] == []
    assert _coluna_variavel(db, v2["id"])["categoria_id"] == mercado


def test_hook_nao_toca_patch(db, autenticado):
    """EDITAR é ato consciente: a regra não reescreve a correção manual."""
    lazer = cat(db, autenticado, "Lazer patch api")
    mercado = cat(db, autenticado, "Mercado patch api")
    autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": lazer}))
    v = autenticado.post("/api/variaveis", json={
        "descricao": "IFTT", "valor_cents": 3500, "data": "2026-11-20"}).json()
    assert _coluna_variavel(db, v["id"])["categoria_id"] == lazer

    autenticado.patch(f"/api/variaveis/{v['id']}", json={"categoria_id": mercado})
    assert _coluna_variavel(db, v["id"])["categoria_id"] == mercado


def test_hook_regra_inativa_ignorada(db, autenticado):
    lazer = cat(db, autenticado, "Lazer inativa api")
    r = autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": lazer})).json()
    autenticado.patch(f"/api/regras/{r['id']}", json={"ativa": False})
    v = autenticado.post("/api/variaveis", json={
        "descricao": "IFTT", "valor_cents": 3500, "data": "2026-11-20"}).json()
    assert v["regras_aplicadas"] == []
    assert _coluna_variavel(db, v["id"])["categoria_id"] is None


def test_hook_ordem_decide_a_ultima_vencedora(db, autenticado):
    a = cat(db, autenticado, "Categoria A ordem")
    b = cat(db, autenticado, "Categoria B ordem")
    r1 = autenticado.post("/api/regras", json=corpo_regra(
        "vem primeiro", quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": a})).json()
    r2 = autenticado.post("/api/regras", json=corpo_regra(
        "vem depois", quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": b})).json()

    v = autenticado.post("/api/variaveis", json={
        "descricao": "IFTT", "valor_cents": 100, "data": "2026-11-20"}).json()
    assert v["regras_aplicadas"] == [r1["id"], r2["id"]]
    assert _coluna_variavel(db, v["id"])["categoria_id"] == b

    # Inverte a fila e a vencedora muda — é isso que "subir/descer" significa.
    autenticado.patch(f"/api/regras/{r2['id']}", json={"ordem": r1["ordem"] - 1})
    v2 = autenticado.post("/api/variaveis", json={
        "descricao": "IFTT 2", "valor_cents": 100, "data": "2026-11-20"}).json()
    assert _coluna_variavel(db, v2["id"])["categoria_id"] == a


def test_hook_entrada(db, autenticado):
    sal = cat(db, autenticado, "Salário api", tipo="entrada")
    outros = cat(db, autenticado, "Outros api", tipo="entrada")
    r = autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "comeca_com", "valor": "pix via"}],
        acoes={"categoria_id": sal})).json()
    e = autenticado.post("/api/entradas", json={
        "descricao": "PIX via Nubank", "valor_cents": 500_000,
        "data": "2026-11-05", "categoria_id": outros}).json()
    assert e["regras_aplicadas"] == [r["id"]]
    linha = db.execute("SELECT categoria_id FROM entradas WHERE id = ?", (e["id"],)).fetchone()
    assert linha["categoria_id"] == sal


def test_hook_parcelado_aplica_uma_vez_para_a_compra_toda(db, autenticado):
    lazer = cat(db, autenticado, "Lazer parcelado api")
    p = autenticado.post("/api/variaveis/parcelado", json={
        "descricao": "Curso de inglês", "valor_parcela_cents": 14_990, "parcelas": 3,
        "primeira_data": "2026-11-10", "categoria_id": None})
    assert p.status_code == 201
    autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "contem", "valor": "curso"}],
        acoes={"categoria_id": lazer}))
    p2 = autenticado.post("/api/variaveis/parcelado", json={
        "descricao": "Curso de violão", "valor_parcela_cents": 9_990, "parcelas": 2,
        "primeira_data": "2026-11-10"}).json()
    assert p2["regras_aplicadas"]  # a regra pegou a compra
    cats = [row["categoria_id"] for row in db.execute(
        "SELECT categoria_id FROM lancamentos_variaveis WHERE parcelamento_id = ?", (p2["id"],))]
    assert cats == [lazer, lazer]
    cab = db.execute("SELECT categoria_id FROM parcelamentos WHERE id = ?", (p2["id"],)).fetchone()
    assert cab["categoria_id"] == lazer  # cabeçalho acompanha as parcelas


# ---------- /testar ----------

def test_testar_mostra_regras_e_candidato_resultante(db, autenticado):
    lazer = cat(db, autenticado, "Lazer testar api")
    r = autenticado.post("/api/regras", json=corpo_regra(
        "iftt vira lazer",
        quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": lazer})).json()
    autenticado.post("/api/regras", json=corpo_regra(
        "inativa nunca", quando=[{"campo": "descricao", "op": "igual", "valor": "iftt"}],
        acoes={"descricao": "X"}, ativa=False))

    resposta = autenticado.post("/api/regras/testar", json={
        "descricao": "IFTT mensal", "valor_cents": 3500, "data": "2026-11-20",
        "forma_pagamento": "pix"}).json()
    assert resposta["regras_aplicadas"] == [r["id"]]
    assert resposta["regras"] == [{"id": r["id"], "nome": "iftt vira lazer"}]
    assert resposta["candidato"]["categoria_id"] == lazer
    assert resposta["candidato"]["descricao"] == "IFTT mensal"  # nada que a regra mudou, fica

    # Nada casa:
    vazio = autenticado.post("/api/regras/testar", json={"descricao": "aluguel"}).json()
    assert vazio["regras_aplicadas"] == []
    assert vazio["candidato"]["descricao"] == "aluguel"


def test_testar_nao_escreve_nada(db, autenticado):
    cat(db, autenticado, "Lazer write api")
    autenticado.post("/api/regras", json=corpo_regra(
        quando=[{"campo": "descricao", "op": "contem", "valor": "iftt"}],
        acoes={"categoria_id": 1}))
    antes = db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis").fetchone()["c"]
    autenticado.post("/api/regras/testar", json={"descricao": "IFTT"})
    assert db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis").fetchone()["c"] == antes


def test_testar_valida_data(db, autenticado):
    assert autenticado.post("/api/regras/testar", json={"data": "Ontem"}).status_code == 422
