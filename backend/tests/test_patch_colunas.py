"""PATCH seguro: o nome da coluna nunca vem de fora.

Os PATCH montam o `UPDATE ... SET col = ?` por interpolação do nome da coluna.
`montar_set` fecha isso numa lista por tabela e RECUSA chave extra em vez de
ignorá-la em silêncio (o que escondia o erro). Aqui: o contrato do helper e, por
sítio, a injeção de uma coluna REAL (`versao`) — se o guard faltasse, a escrita
teria sucesso silencioso, o sinal mais forte de que o teste de fato barra.
"""

import pytest

from app.db import connect
from app.util import ColunaNaoPermitida, montar_set

from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()


# ---------- o helper ----------

def test_montar_set_preserva_ordem_e_valores():
    sets, valores = montar_set({"cor": "#aabbcc", "nome": "x"}, frozenset({"nome", "cor"}))
    assert sets == "cor = ?, nome = ?"
    assert valores == ("#aabbcc", "x")


def test_montar_set_vazio_devolve_vazio():
    assert montar_set({}, frozenset({"nome"})) == ("", ())


@pytest.mark.parametrize("chave", [
    "versao", "id", "atualizado_em", "nome = 'x', versao", "1=1; --",
])
def test_montar_set_recusa_chave_fora_da_lista(chave):
    campos = {"nome": "valido", chave: "SEGREDO-NO-VALOR"}
    with pytest.raises(ColunaNaoPermitida) as exc:
        montar_set(campos, frozenset({"nome"}))
    assert chave in str(exc.value)
    assert "SEGREDO-NO-VALOR" not in str(exc.value)


# ---------- injeção por sítio ----------

def _injetar_versao(monkeypatch, modelo):
    """Faz o `model_dump` do modelo devolver também a coluna real `versao`."""
    original = modelo.model_dump
    monkeypatch.setattr(modelo, "model_dump", lambda self, **kw: {**original(self, **kw), "versao": 999})


def _linha(db, tabela, id_):
    # tabela vem de literais dos testes abaixo, nunca de entrada
    return dict(db.execute(f"SELECT * FROM {tabela} WHERE id = ?", (id_,)).fetchone())


def test_categorias_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.categorias import CategoriaPatch

    cid = autenticado.post("/api/categorias", json={"nome": "patch-colunas-cat", "tipo": "variavel"}).json()["id"]
    antes = _linha(db, "categorias", cid)

    _injetar_versao(monkeypatch, CategoriaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/categorias/{cid}", json={"nome": "Novo nome"})

    depois = _linha(db, "categorias", cid)
    assert depois == antes
    db.execute("DELETE FROM categorias WHERE id = ?", (cid,))
    db.commit()


def test_compromissos_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.compromissos import CompromissoPatch

    cid = autenticado.post("/api/compromissos", json={"nome": "patch-colunas-comp"}).json()["id"]
    antes = _linha(db, "compromissos", cid)

    _injetar_versao(monkeypatch, CompromissoPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/compromissos/{cid}", json={"nome": "Novo nome"})

    assert _linha(db, "compromissos", cid) == antes


def _meta(autenticado):
    r = autenticado.post("/api/metas", json={"nome": "patch-colunas-meta", "valor_total_cents": 100_000,
                                             "prazo": "2027-12-31"})
    return r.json()["id"]


def test_meta_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.metas import MetaPatch

    mid = _meta(autenticado)
    antes = _linha(db, "metas", mid)

    _injetar_versao(monkeypatch, MetaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/metas/{mid}", json={"nome": "Novo nome"})

    assert _linha(db, "metas", mid) == antes


def test_item_de_meta_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.metas import ItemPatch

    mid = _meta(autenticado)
    iid = autenticado.post(f"/api/metas/{mid}/itens", json={"nome": "item", "valor_cents": 10}).json()["id"]
    antes = _linha(db, "metas_itens", iid)

    _injetar_versao(monkeypatch, ItemPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/metas/{mid}/itens/{iid}", json={"nome": "Novo nome"})

    assert _linha(db, "metas_itens", iid) == antes


def test_patch_legitimo_continua_funcionando(db, autenticado):
    cid = autenticado.post("/api/compromissos", json={"nome": "patch-colunas-ok"}).json()["id"]
    assert autenticado.patch(f"/api/compromissos/{cid}", json={"nome": "Outro"}).status_code == 200
    row = _linha(db, "compromissos", cid)
    assert row["nome"] == "Outro" and row["versao"] == 2

    mid = _meta(autenticado)
    assert autenticado.patch(f"/api/metas/{mid}", json={"ativa": False}).status_code == 200
    assert _linha(db, "metas", mid)["ativa"] == 0

    iid = autenticado.post(f"/api/metas/{mid}/itens", json={"nome": "i", "valor_cents": 1}).json()["id"]
    assert autenticado.patch(f"/api/metas/{mid}/itens/{iid}", json={"valor_cents": 7}).status_code == 200
    assert _linha(db, "metas_itens", iid)["valor_cents"] == 7


# ---------- as listas igualam o schema ----------

def _sitios():
    from app.routers import categorias, compromissos, metas

    return [
        ("categorias", categorias.COLUNAS_EDITAVEIS, categorias.CategoriaPatch),
        ("compromissos", compromissos.COLUNAS_EDITAVEIS, compromissos.CompromissoPatch),
        ("metas", metas.COLUNAS_EDITAVEIS_META, metas.MetaPatch),
        ("metas_itens", metas.COLUNAS_EDITAVEIS, metas.ItemPatch),
    ]


@pytest.mark.parametrize("indice", range(4))
def test_lista_permitida_igual_ao_schema_e_ao_modelo(db, indice):
    tabela, lista, modelo = _sitios()[indice]
    # a tabela vem da lista fixa acima, nunca de entrada
    colunas = {r["name"] for r in db.execute(f"PRAGMA table_info({tabela})")}
    assert lista <= colunas, f"{tabela}: colunas inexistentes na lista: {sorted(lista - colunas)}"
    assert lista >= set(modelo.model_fields), f"{tabela}: campo do modelo fora da lista"
    assert not lista & {"id", "versao", "atualizado_em", "criado_em"}
