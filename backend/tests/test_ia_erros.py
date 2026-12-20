"""Erros do provedor de IA nunca chegam ao cliente: o 502 traz mensagem fixa por rota.

O texto da exceção do provedor (corpo de erro, fragmento de chave, resposta do
modelo) só pode aparecer no log do servidor. O provedor é falsificado com uma
sentinela: se ela surgir em `r.text`, a rota repassou a exceção.
"""

import logging

import pytest

from app import openrouter
from app.db import connect
from app.routers import ia

SENTINELA = "SENTINELA-INTERNA detalhe do provedor"


@pytest.fixture
def provedor_falho(monkeypatch):
    def falha(*_a, **_k):
        raise openrouter.OpenRouterError(SENTINELA)

    monkeypatch.setattr(openrouter, "chamar", falha)
    monkeypatch.setattr(openrouter, "chamar_json", falha)
    # `openrouter.categorizar` engole OpenRouterError de propósito (sugestão
    # opcional → None), então a falha precisa ser injetada nele para alcançar o handler.
    monkeypatch.setattr(openrouter, "categorizar", falha)


@pytest.fixture
def categoria_variavel():
    """`categorizar` devolve 200 sem chamar o provedor quando não há categoria variável."""
    db = connect()
    cur = db.execute("INSERT INTO categorias (nome, tipo) VALUES ('Erros IA', 'variavel')")
    db.commit()
    yield cur.lastrowid
    db.execute("DELETE FROM categorias WHERE id = ?", (cur.lastrowid,))
    db.commit()
    db.close()


def test_categorizar_502_tem_mensagem_fixa_e_detalhe_so_no_log(autenticado, categoria_variavel, provedor_falho, caplog):
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = autenticado.post("/api/ia/categorizar", json={"descricao": "DESCRICAO-PRIVADA-XYZ"})

    assert r.status_code == 502
    assert r.json()["detail"] == ia._MENSAGENS_IA["categorizar"]
    assert "SENTINELA-INTERNA" not in r.text
    assert "SENTINELA-INTERNA" in caplog.text
    assert "DESCRICAO-PRIVADA-XYZ" not in caplog.text
