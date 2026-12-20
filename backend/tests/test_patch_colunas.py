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
